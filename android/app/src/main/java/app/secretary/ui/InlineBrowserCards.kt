package app.secretary.ui

import android.graphics.BitmapFactory
import android.util.Base64
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Public
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import app.secretary.ui.theme.StatusCritical
import app.secretary.ui.theme.StatusSuccess
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class SignInMarker(
    val serviceId: String,
    val serviceName: String,
    val reason: String,
    val resumePrompt: String
)

data class MiniBrowserMarker(
    val url: String,
    val title: String,
    val reason: String
)

data class ParsedAssistantReply(
    val cleanText: String,
    val signIn: SignInMarker? = null,
    val miniBrowser: MiniBrowserMarker? = null
)

private val SIGNIN_REGEX = Regex("""\[\[SANAD_SIGNIN:(\{.*?\})\]\]""")
private val BROWSER_REGEX = Regex("""\[\[SANAD_BROWSER:(\{.*?\})\]\]""")

fun parseAssistantReplyMarkers(raw: String): ParsedAssistantReply {
    var text = raw
    var signIn: SignInMarker? = null
    var miniBrowser: MiniBrowserMarker? = null

    SIGNIN_REGEX.find(text)?.let { match ->
        runCatching {
            val obj = JSONObject(match.groupValues[1])
            signIn = SignInMarker(
                serviceId = obj.optString("service_id", ""),
                serviceName = obj.optString("service_name", obj.optString("service_id", "")),
                reason = obj.optString("reason", ""),
                resumePrompt = obj.optString("resume_prompt", "")
            )
        }
        text = text.replace(match.value, "").trim()
    }

    BROWSER_REGEX.find(text)?.let { match ->
        runCatching {
            val obj = JSONObject(match.groupValues[1])
            miniBrowser = MiniBrowserMarker(
                url = obj.optString("url", ""),
                title = obj.optString("title", "المتصفح الحي"),
                reason = obj.optString("reason", "")
            )
        }
        text = text.replace(match.value, "").trim()
    }

    return ParsedAssistantReply(cleanText = text, signIn = signIn, miniBrowser = miniBrowser)
}

private val browserHttpClient: OkHttpClient by lazy {
    OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(25, TimeUnit.SECONDS)
        .build()
}

private suspend fun browserApiCall(
    serverUrl: String,
    token: String,
    method: String,
    path: String,
    jsonBody: JSONObject? = null
): Result<JSONObject> = withContext(Dispatchers.IO) {
    runCatching {
        val base = serverUrl.trimEnd('/')
        val builder = Request.Builder()
            .url("$base$path")
            .header("Authorization", "Bearer $token")
        if (method == "POST") {
            val bodyStr = (jsonBody ?: JSONObject()).toString()
            builder.post(bodyStr.toRequestBody("application/json; charset=utf-8".toMediaType()))
        } else {
            builder.get()
        }
        browserHttpClient.newCall(builder.build()).execute().use { resp ->
            val raw = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                val detail = runCatching { JSONObject(raw).optString("detail") }.getOrNull()
                throw IllegalStateException(detail?.ifBlank { null } ?: "خطأ من الخادم (${resp.code})")
            }
            if (raw.isBlank()) JSONObject() else JSONObject(raw)
        }
    }
}

private fun decodeBase64Bitmap(b64: String): ImageBitmap? {
    if (b64.isBlank()) return null
    return runCatching {
        val bytes = Base64.decode(b64, Base64.DEFAULT)
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
    }.getOrNull()
}

@Composable
fun InlineMiniBrowserCardAndroid(
    serverUrl: String,
    token: String,
    initialUrl: String,
    title: String,
    reason: String,
    onCompleted: (() -> Unit)? = null,
    completeButtonLabel: String? = null
) {
    val scope = rememberCoroutineScope()
    var active by remember { mutableStateOf(true) }
    var currentUrl by remember { mutableStateOf(initialUrl) }
    var frameBitmap by remember { mutableStateOf<ImageBitmap?>(null) }
    var errorMsg by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var typeInput by remember { mutableStateOf("") }
    var imgSize by remember { mutableStateOf(IntSize.Zero) }

    fun applyFrame(obj: JSONObject) {
        val u = obj.optString("url", "")
        if (u.isNotBlank()) currentUrl = u
        val b64 = obj.optString("image_b64", "")
        decodeBase64Bitmap(b64)?.let { frameBitmap = it }
    }

    LaunchedEffect(active, serverUrl, token) {
        while (isActive && active) {
            browserApiCall(serverUrl, token, "GET", "/v1/browser/frame")
                .onSuccess { obj ->
                    errorMsg = null
                    applyFrame(obj)
                }
                .onFailure { err ->
                    errorMsg = err.message
                }
            delay(2000)
        }
    }

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 8.dp),
        shape = MaterialTheme.shapes.medium,
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
    ) {
        Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.weight(1f)
                ) {
                    Icon(
                        imageVector = Icons.Default.Public,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(16.dp)
                    )
                    Column {
                        Text(
                            text = title.ifBlank { "المتصفح الحي" },
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = FontWeight.SemiBold
                        )
                        if (reason.isNotBlank()) {
                            Text(
                                text = reason,
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }
                Row {
                    IconButton(
                        onClick = {
                            scope.launch {
                                busy = true
                                browserApiCall(
                                    serverUrl, token, "POST", "/v1/browser/live-interact",
                                    JSONObject().put("action", "reload")
                                ).onSuccess { applyFrame(it) }.onFailure { errorMsg = it.message }
                                busy = false
                            }
                        },
                        modifier = Modifier.size(32.dp)
                    ) {
                        Icon(Icons.Default.Refresh, contentDescription = "تحديث", modifier = Modifier.size(16.dp))
                    }
                    IconButton(
                        onClick = { active = !active },
                        modifier = Modifier.size(32.dp)
                    ) {
                        Icon(Icons.Default.Close, contentDescription = "إيقاف المعاينة", modifier = Modifier.size(16.dp))
                    }
                }
            }

            if (errorMsg != null) {
                Text(
                    text = errorMsg ?: "",
                    style = MaterialTheme.typography.bodySmall,
                    color = StatusCritical
                )
            }

            if (active) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .aspectRatio(16f / 10f)
                        .clip(RoundedCornerShape(8.dp))
                        .background(MaterialTheme.colorScheme.surfaceVariant)
                        .onSizeChanged { imgSize = it }
                        .pointerInput(serverUrl, token) {
                            detectTapGestures { offset ->
                                if (imgSize.width > 0 && imgSize.height > 0) {
                                    val xr = (offset.x / imgSize.width.toFloat()).coerceIn(0f, 1f)
                                    val yr = (offset.y / imgSize.height.toFloat()).coerceIn(0f, 1f)
                                    scope.launch {
                                        busy = true
                                        browserApiCall(
                                            serverUrl, token, "POST", "/v1/browser/live-interact",
                                            JSONObject()
                                                .put("action", "click_xy")
                                                .put("x_ratio", xr.toDouble())
                                                .put("y_ratio", yr.toDouble())
                                        ).onSuccess { applyFrame(it) }.onFailure { errorMsg = it.message }
                                        busy = false
                                    }
                                }
                            }
                        },
                    contentAlignment = Alignment.Center
                ) {
                    val bmp = frameBitmap
                    if (bmp != null) {
                        Image(
                            bitmap = bmp,
                            contentDescription = "عرض حي لمتصفح سند",
                            contentScale = ContentScale.FillBounds,
                            modifier = Modifier.fillMaxSize()
                        )
                    } else {
                        CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(22.dp))
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    OutlinedTextField(
                        value = typeInput,
                        onValueChange = { typeInput = it },
                        placeholder = { Text("اكتب داخل المتصفح...", style = MaterialTheme.typography.bodySmall) },
                        singleLine = true,
                        modifier = Modifier.weight(1f),
                        textStyle = MaterialTheme.typography.bodySmall
                    )
                    Button(
                        onClick = {
                            val txt = typeInput
                            if (txt.isNotBlank()) {
                                typeInput = ""
                                scope.launch {
                                    busy = true
                                    browserApiCall(
                                        serverUrl, token, "POST", "/v1/browser/live-interact",
                                        JSONObject()
                                            .put("action", "type")
                                            .put("text", txt)
                                            .put("key", "Enter")
                                    ).onSuccess { applyFrame(it) }.onFailure { errorMsg = it.message }
                                    busy = false
                                }
                            }
                        },
                        enabled = !busy && typeInput.isNotBlank(),
                        shape = MaterialTheme.shapes.small
                    ) {
                        Text("إرسال", style = MaterialTheme.typography.labelMedium)
                    }
                }

                if (onCompleted != null) {
                    Button(
                        onClick = onCompleted,
                        enabled = !busy,
                        modifier = Modifier.fillMaxWidth(),
                        shape = MaterialTheme.shapes.small
                    ) {
                        Icon(Icons.Default.Check, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(6.dp))
                        Text(completeButtonLabel ?: "تم الدخول — حفظ الجلسة")
                    }
                }
            }
        }
    }
}

@Composable
fun InlineSignInCardAndroid(
    marker: SignInMarker,
    serverUrl: String,
    token: String,
    onSignedInResume: (String) -> Unit
) {
    val scope = rememberCoroutineScope()
    var state by remember { mutableStateOf("idle") } // idle | opening | live | done | error
    var message by remember { mutableStateOf<String?>(null) }

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 8.dp),
        shape = MaterialTheme.shapes.medium,
        color = MaterialTheme.colorScheme.surface,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
    ) {
        Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(
                text = "ربط حساب ${marker.serviceName}",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold
            )
            if (marker.reason.isNotBlank()) {
                Text(
                    text = marker.reason,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            if (!message.isNullOrBlank()) {
                Text(
                    text = message!!,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (state == "error") StatusCritical else StatusSuccess
                )
            }

            when (state) {
                "done" -> {
                    Text(
                        text = "تم ربط ${marker.serviceName} وحفظ الجلسة بنجاح",
                        style = MaterialTheme.typography.labelMedium,
                        color = StatusSuccess,
                        fontWeight = FontWeight.SemiBold
                    )
                }
                "live" -> {
                    InlineMiniBrowserCardAndroid(
                        serverUrl = serverUrl,
                        token = token,
                        initialUrl = "",
                        title = "تسجيل الدخول — ${marker.serviceName}",
                        reason = "انقر أو امسح رمز QR ثم اضغط حفظ الجلسة",
                        completeButtonLabel = "تم تسجيل الدخول — حفظ الجلسة",
                        onCompleted = {
                            scope.launch {
                                browserApiCall(
                                    serverUrl, token, "POST",
                                    "/v1/browser/services/${marker.serviceId}/complete"
                                ).onSuccess {
                                    state = "done"
                                    message = null
                                    if (marker.resumePrompt.isNotBlank()) {
                                        onSignedInResume(marker.resumePrompt)
                                    }
                                }.onFailure { err ->
                                    state = "error"
                                    message = err.message
                                }
                            }
                        }
                    )
                }
                else -> {
                    Button(
                        onClick = {
                            state = "opening"
                            message = null
                            scope.launch {
                                browserApiCall(
                                    serverUrl, token, "POST",
                                    "/v1/browser/services/${marker.serviceId}/signin"
                                ).onSuccess { res ->
                                    state = "live"
                                    message = res.optString("message").ifBlank { null }
                                }.onFailure { err ->
                                    state = "error"
                                    message = err.message
                                }
                            }
                        },
                        enabled = state != "opening",
                        shape = MaterialTheme.shapes.small,
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text(
                            if (state == "opening") "جاري فتح المتصفح..." else "تسجيل الدخول إلى ${marker.serviceName}"
                        )
                    }
                }
            }
        }
    }
}
