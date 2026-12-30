package app.secretary.ui

import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ArrowForward
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.graphics.Color
import app.secretary.ui.theme.LocalSanadGlassChrome
import app.secretary.ui.theme.SanadMonoFontFamily
import app.secretary.ui.theme.StatusCritical
import app.secretary.ui.theme.StatusSuccess
import app.secretary.ui.theme.StatusSuccessContainer
import app.secretary.ui.theme.StatusWarning
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

private data class HostModelRow(
    val profile: String,
    val model: String,
    val baseUrl: String,
    val status: String? = null,
    val ok: Boolean? = null
)

private data class HostMemoryRow(val id: String, val category: String, val content: String)

private data class HostApprovalRow(
    val id: String,
    val version: Int,
    val argsHash: String,
    val kind: String,
    val status: String,
    val recipient: String,
    val draft: String
)

private data class HostServiceRow(
    val id: String,
    val name: String,
    val subtitle: String,
    val connected: Boolean
)

private data class HostDoctorRow(
    val id: String,
    val name: String,
    val status: String,
    val detail: String
)

private data class HostRoutineRow(
    val id: String,
    val title: String,
    val schedule: String,
    val status: String
)

private class HostAdminApi(private val serverUrl: String, private val token: String) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(25, TimeUnit.SECONDS)
        .build()
    private val jsonType = "application/json; charset=utf-8".toMediaType()
    private fun base(path: String) = serverUrl.trimEnd('/') + path

    private fun req(path: String) = Request.Builder()
        .url(base(path))
        .addHeader("Authorization", "Bearer $token")
        .addHeader("Accept", "application/json")

    suspend fun getDoctor(): List<HostDoctorRow> = withContext(Dispatchers.IO) {
        val out = mutableListOf<HostDoctorRow>()
        runCatching {
            client.newCall(req("/v1/system/doctor").get().build()).execute().use { resp ->
                if (!resp.isSuccessful) return@use
                val arr = JSONObject(resp.body?.string() ?: "{}").optJSONArray("checks") ?: return@use
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    out.add(
                        HostDoctorRow(
                            id = o.optString("id", "$i"),
                            name = o.optString("name", ""),
                            status = o.optString("status", "warn"),
                            detail = o.optString("detail", "")
                        )
                    )
                }
            }
        }
        out
    }

    suspend fun getRoutines(): List<HostRoutineRow> = withContext(Dispatchers.IO) {
        val out = mutableListOf<HostRoutineRow>()
        runCatching {
            client.newCall(req("/v1/workspace/jobs").get().build()).execute().use { resp ->
                if (!resp.isSuccessful) return@use
                val arr = JSONArray(resp.body?.string() ?: "[]")
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    val payload = o.optJSONObject("payload") ?: JSONObject()
                    out.add(
                        HostRoutineRow(
                            id = o.optString("id", "$i"),
                            title = payload.optString("title").ifBlank { o.optString("kind", "مهمة") },
                            schedule = o.optString("next_run_at", "").take(16).replace("T", " "),
                            status = o.optString("status", "")
                        )
                    )
                }
            }
        }
        out
    }

    suspend fun runRoutineNow(id: String): Boolean = withContext(Dispatchers.IO) {
        runCatching {
            val body = "{}".toRequestBody(jsonType)
            client.newCall(req("/v1/workspace/jobs/$id/run-now").post(body).build()).execute().use { it.isSuccessful }
        }.getOrDefault(false)
    }

    suspend fun getModels(): List<HostModelRow> = withContext(Dispatchers.IO) {
        val out = mutableListOf<HostModelRow>()
        runCatching {
            client.newCall(req("/v1/web/models").get().build()).execute().use { resp ->
                if (!resp.isSuccessful) return@use
                val root = JSONObject(resp.body?.string() ?: "{}")
                val profiles = root.optJSONObject("config")?.optJSONObject("profiles") ?: return@use
                val keys = profiles.keys()
                while (keys.hasNext()) {
                    val pName = keys.next()
                    val chain = profiles.optJSONObject(pName)?.optJSONArray("chain") ?: continue
                    for (i in 0 until chain.length()) {
                        val e = chain.optJSONObject(i) ?: continue
                        out.add(HostModelRow(pName, e.optString("model"), e.optString("base_url")))
                    }
                }
            }
        }
        out
    }

    suspend fun testModel(baseUrl: String, model: String): Pair<Boolean, String> = withContext(Dispatchers.IO) {
        runCatching {
            val body = JSONObject().put("base_url", baseUrl).put("model", model).toString().toRequestBody(jsonType)
            client.newCall(req("/v1/web/models/test").post(body).build()).execute().use { resp ->
                val obj = JSONObject(resp.body?.string() ?: "{}")
                val ok = obj.optBoolean("ok", false)
                val label = if (ok) "متصل · ${obj.optInt("latency_ms")}ms" else "غير متصل"
                ok to label
            }
        }.getOrElse { false to "خطأ اتصال" }
    }

    suspend fun getMemories(): List<HostMemoryRow> = withContext(Dispatchers.IO) {
        val out = mutableListOf<HostMemoryRow>()
        runCatching {
            client.newCall(req("/v1/workspace/memories").get().build()).execute().use { resp ->
                if (!resp.isSuccessful) return@use
                val arr = JSONArray(resp.body?.string() ?: "[]")
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    out.add(HostMemoryRow(o.optString("id", "$i"), o.optString("category", "fact"), o.optString("content")))
                }
            }
        }
        out
    }

    suspend fun addMemory(content: String): Boolean = withContext(Dispatchers.IO) {
        runCatching {
            val body = JSONObject().put("category", "fact").put("content", content).toString().toRequestBody(jsonType)
            client.newCall(req("/v1/workspace/memories").post(body).build()).execute().use { it.isSuccessful }
        }.getOrDefault(false)
    }

    suspend fun deleteMemory(id: String): Boolean = withContext(Dispatchers.IO) {
        runCatching {
            client.newCall(req("/v1/workspace/memories/$id").delete().build()).execute().use { it.isSuccessful }
        }.getOrDefault(false)
    }

    suspend fun getApprovals(): List<HostApprovalRow> = withContext(Dispatchers.IO) {
        val out = mutableListOf<HostApprovalRow>()
        runCatching {
            client.newCall(req("/v1/workspace/approvals").get().build()).execute().use { resp ->
                if (!resp.isSuccessful) return@use
                val arr = JSONArray(resp.body?.string() ?: "[]")
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    val preview = o.optJSONObject("preview") ?: JSONObject()
                    val rec = preview.optJSONObject("recipient")?.optString("name") ?: preview.optString("title", "إجراء")
                    out.add(
                        HostApprovalRow(
                            id = o.optString("id", "$i"),
                            version = o.optInt("version", 1),
                            argsHash = o.optString("args_hash"),
                            kind = o.optString("kind"),
                            status = o.optString("status"),
                            recipient = rec,
                            draft = preview.optString("draft_text", "")
                        )
                    )
                }
            }
        }
        out
    }

    suspend fun decideApproval(row: HostApprovalRow, decision: String): Boolean = withContext(Dispatchers.IO) {
        runCatching {
            val body = JSONObject()
                .put("version", row.version)
                .put("args_hash", row.argsHash)
                .put("decision", decision)
                .toString()
                .toRequestBody(jsonType)
            client.newCall(req("/v1/workspace/approvals/${row.id}/decide").post(body).build()).execute().use { it.isSuccessful }
        }.getOrDefault(false)
    }

    suspend fun getServices(): List<HostServiceRow> = withContext(Dispatchers.IO) {
        val out = mutableListOf<HostServiceRow>()
        runCatching {
            client.newCall(req("/v1/channels/config").get().build()).execute().use { resp ->
                if (!resp.isSuccessful) return@use
                val cfg = JSONObject(resp.body?.string() ?: "{}")
                val wa = cfg.optJSONObject("whatsapp_direct")
                if (wa != null) {
                    val live = wa.optJSONObject("live")
                    val waConn = (live?.optBoolean("connected", false) == true) ||
                        (wa.optBoolean("enabled", false) && wa.optString("mode") == "cloud_api" && wa.optBoolean("has_cloud_token", false))
                    val phone = live?.optJSONObject("self")?.optString("phone").orEmpty()
                    val chatsCnt = live?.optInt("chats_count", 0) ?: 0
                    val sub = if (waConn && phone.isNotBlank()) {
                        "جسر مباشر متصل (+$phone · $chatsCnt محادثة)"
                    } else if (waConn) {
                        "قناة واتساب الرسمية متصلة"
                    } else {
                        "غير متصل — فعّله وامسح QR من لوحة الويب"
                    }
                    out.add(HostServiceRow("whatsapp_direct", "WhatsApp (مباشر)", sub, waConn))
                }
                val tg = cfg.optJSONObject("telegram_business")
                if (tg != null) {
                    val tgConn = tg.optBoolean("enabled", false) && tg.optBoolean("has_bot_token", false)
                    out.add(
                        HostServiceRow(
                            "telegram_direct",
                            "Telegram Bot API",
                            if (tgConn) "متصل عبر البوت الرسمي" else "غير مربوط بعد",
                            tgConn
                        )
                    )
                }
            }
        }
        runCatching {
            client.newCall(req("/v1/browser/services").get().build()).execute().use { resp ->
                if (!resp.isSuccessful) return@use
                val arr = JSONArray(resp.body?.string() ?: "[]")
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    val sid = o.optString("id")
                    if (sid == "whatsapp" || sid == "telegram") continue
                    out.add(
                        HostServiceRow(
                            id = sid,
                            name = o.optString("name"),
                            subtitle = o.optString("subtitle"),
                            connected = o.optBoolean("connected", false)
                        )
                    )
                }
            }
        }
        out
    }

    suspend fun getKillSwitch(): Boolean = withContext(Dispatchers.IO) {
        runCatching {
            client.newCall(req("/v1/security/kill-switch").get().build()).execute().use { resp ->
                JSONObject(resp.body?.string() ?: "{}").optBoolean("active", false)
            }
        }.getOrDefault(false)
    }

    suspend fun setKillSwitch(active: Boolean): Boolean = withContext(Dispatchers.IO) {
        runCatching {
            val body = JSONObject().put("active", active).toString().toRequestBody(jsonType)
            client.newCall(req("/v1/security/kill-switch").post(body).build()).execute().use { it.isSuccessful }
        }.getOrDefault(false)
    }
}

@Composable
fun HostAdminScreen(
    serverUrl: String,
    token: String,
    onBack: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val api = remember(serverUrl, token) { HostAdminApi(serverUrl, token) }
    var tab by remember { mutableIntStateOf(0) }
    var doctor by remember { mutableStateOf<List<HostDoctorRow>>(emptyList()) }
    var routines by remember { mutableStateOf<List<HostRoutineRow>>(emptyList()) }
    var models by remember { mutableStateOf<List<HostModelRow>>(emptyList()) }
    var memories by remember { mutableStateOf<List<HostMemoryRow>>(emptyList()) }
    var approvals by remember { mutableStateOf<List<HostApprovalRow>>(emptyList()) }
    var services by remember { mutableStateOf<List<HostServiceRow>>(emptyList()) }
    var killSwitch by remember { mutableStateOf(false) }
    var newMemoryText by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(true) }

    fun reloadAll() {
        scope.launch {
            loading = true
            doctor = api.getDoctor()
            routines = api.getRoutines()
            models = api.getModels()
            memories = api.getMemories()
            approvals = api.getApprovals()
            services = api.getServices()
            killSwitch = api.getKillSwitch()
            loading = false
        }
    }

    val glassChrome = LocalSanadGlassChrome.current
    LaunchedEffect(serverUrl, token) { reloadAll() }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(Color.Transparent)
            .statusBarsPadding()
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(54.dp)
                .padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onBack) {
                    Icon(Icons.Default.ArrowForward, contentDescription = "رجوع")
                }
                Text("إدارة الخادم", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
            }
            IconButton(onClick = { reloadAll() }) {
                Icon(Icons.Default.Refresh, contentDescription = "تحديث")
            }
        }
        HorizontalDivider(thickness = 0.5.dp, color = MaterialTheme.colorScheme.outlineVariant)

        Column(
            modifier = Modifier
                .weight(1f)
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            // الإيقاف الطارئ
            Surface(
                shape = RoundedCornerShape(18.dp),
                color = glassChrome.cardFill,
                border = BorderStroke(1.dp, if (killSwitch) StatusCritical else glassChrome.cardBorder)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(Modifier.weight(1f)) {
                        Text("الإيقاف الطارئ للوكيل", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                        Text(
                            if (killSwitch) "الوكيل متوقف حالياً" else "الوكيل يعمل بشكل طبيعي",
                            style = MaterialTheme.typography.bodySmall,
                            color = if (killSwitch) StatusCritical else MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    Switch(
                        checked = killSwitch,
                        onCheckedChange = { checked ->
                            scope.launch {
                                if (api.setKillSwitch(checked)) {
                                    killSwitch = checked
                                    Toast.makeText(context, if (checked) "تم تفعيل الإيقاف الطارئ" else "تم استئناف الوكيل", Toast.LENGTH_SHORT).show()
                                }
                            }
                        }
                    )
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                listOf("التشخيص", "النماذج", "الروتين", "الخدمات", "الذاكرة", "الموافقات").forEachIndexed { idx, label ->
                    FilterChip(
                        selected = tab == idx,
                        onClick = { tab = idx },
                        shape = RoundedCornerShape(8.dp),
                        label = { Text(label) }
                    )
                }
            }

            if (loading) {
                Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(26.dp))
                }
            } else {
                when (tab) {
                    0 -> LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(doctor, key = { it.id }) { check ->
                            val dotColor = when (check.status) {
                                "ok" -> StatusSuccess
                                "error" -> StatusCritical
                                else -> StatusWarning
                            }
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxWidth().padding(12.dp),
                                    verticalAlignment = Alignment.Top,
                                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                                ) {
                                    Box(modifier = Modifier.padding(top = 6.dp).size(8.dp).background(dotColor, CircleShape))
                                    Column(Modifier.weight(1f)) {
                                        Text(check.name, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                                        Text(check.detail, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    }
                                }
                            }
                        }
                    }

                    1 -> LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(models, key = { "${it.profile}_${it.baseUrl}_${it.model}" }) { row ->
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxWidth().padding(12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.weight(1f)) {
                                        Box(
                                            modifier = Modifier.size(8.dp).background(
                                                when (row.ok) {
                                                    true -> StatusSuccess
                                                    false -> StatusCritical
                                                    null -> MaterialTheme.colorScheme.outline
                                                },
                                                CircleShape
                                            )
                                        )
                                        Column {
                                            Text(row.model, style = MaterialTheme.typography.titleSmall.copy(fontFamily = SanadMonoFontFamily), fontWeight = FontWeight.SemiBold)
                                            Text(row.profile, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        }
                                    }
                                    OutlinedButton(
                                        onClick = {
                                            scope.launch {
                                                val (ok, label) = api.testModel(row.baseUrl, row.model)
                                                models = models.map {
                                                    if (it.profile == row.profile && it.model == row.model) it.copy(ok = ok, status = label) else it
                                                }
                                            }
                                        },
                                        shape = RoundedCornerShape(8.dp),
                                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
                                    ) {
                                        Text(row.status ?: "فحص", style = MaterialTheme.typography.labelSmall)
                                    }
                                }
                            }
                        }
                    }

                    2 -> LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (routines.isEmpty()) {
                            item {
                                Text("لا توجد مهام أو روتينات مجدولة حالياً.", color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(8.dp))
                            }
                        } else {
                            items(routines, key = { it.id }) { job ->
                                Surface(
                                    shape = RoundedCornerShape(8.dp),
                                    color = MaterialTheme.colorScheme.surface,
                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                                ) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth().padding(12.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.SpaceBetween
                                    ) {
                                        Column(Modifier.weight(1f)) {
                                            Text(job.title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                                            Text("${job.status} · ${job.schedule}", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        }
                                        OutlinedButton(
                                            onClick = {
                                                scope.launch {
                                                    if (api.runRoutineNow(job.id)) {
                                                        Toast.makeText(context, "تم تشغيل الروتين الآن", Toast.LENGTH_SHORT).show()
                                                        reloadAll()
                                                    }
                                                }
                                            },
                                            shape = RoundedCornerShape(8.dp),
                                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp)
                                        ) {
                                            Icon(Icons.Default.PlayArrow, contentDescription = null, modifier = Modifier.size(15.dp))
                                            Spacer(Modifier.width(4.dp))
                                            Text("تشغيل", style = MaterialTheme.typography.labelSmall)
                                        }
                                    }
                                }
                            }
                        }
                    }

                    3 -> LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(services, key = { it.id }) { svc ->
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxWidth().padding(12.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Column(Modifier.weight(1f)) {
                                        Text(svc.name, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                                        Text(svc.subtitle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    }
                                    Surface(
                                        shape = RoundedCornerShape(6.dp),
                                        color = if (svc.connected) StatusSuccessContainer else MaterialTheme.colorScheme.surfaceVariant
                                    ) {
                                        Text(
                                            text = if (svc.connected) "متصل" else "غير متصل",
                                            style = MaterialTheme.typography.labelSmall,
                                            color = if (svc.connected) StatusSuccess else MaterialTheme.colorScheme.onSurfaceVariant,
                                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                                        )
                                    }
                                }
                            }
                        }
                    }

                    4 -> Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedTextField(
                                value = newMemoryText,
                                onValueChange = { newMemoryText = it },
                                placeholder = { Text("أضف معلومة جديدة لذاكرة سند...") },
                                singleLine = true,
                                modifier = Modifier.weight(1f),
                                shape = RoundedCornerShape(8.dp)
                            )
                            IconButton(onClick = {
                                val txt = newMemoryText.trim()
                                if (txt.length >= 2) {
                                    scope.launch {
                                        if (api.addMemory(txt)) {
                                            newMemoryText = ""
                                            memories = api.getMemories()
                                        }
                                    }
                                }
                            }) {
                                Icon(Icons.Default.Add, contentDescription = "إضافة")
                            }
                        }
                        LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            items(memories, key = { it.id }) { m ->
                                Surface(
                                    shape = RoundedCornerShape(8.dp),
                                    color = MaterialTheme.colorScheme.surface,
                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                                ) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth().padding(12.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.SpaceBetween
                                    ) {
                                        Text(m.content, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                                        IconButton(onClick = {
                                            scope.launch {
                                                if (api.deleteMemory(m.id)) memories = api.getMemories()
                                            }
                                        }) {
                                            Icon(Icons.Default.Delete, contentDescription = "حذف", tint = StatusCritical)
                                        }
                                    }
                                }
                            }
                        }
                    }

                    5 -> LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        val pending = approvals.filter { it.status == "PENDING_APPROVAL" }
                        if (pending.isEmpty()) {
                            item {
                                Text("لا توجد موافقات معلّقة حالياً.", color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(8.dp))
                            }
                        } else {
                            items(pending, key = { it.id }) { a ->
                                Surface(
                                    shape = RoundedCornerShape(8.dp),
                                    color = MaterialTheme.colorScheme.surface,
                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                                ) {
                                    Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Text(a.recipient, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.Bold)
                                        if (a.draft.isNotBlank()) {
                                            Text(a.draft, style = MaterialTheme.typography.bodyMedium)
                                        }
                                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                            Button(shape = RoundedCornerShape(8.dp), onClick = {
                                                scope.launch {
                                                    if (api.decideApproval(a, "APPROVE")) {
                                                        Toast.makeText(context, "تم الاعتماد", Toast.LENGTH_SHORT).show()
                                                        reloadAll()
                                                    }
                                                }
                                            }) { Text("اعتماد") }
                                            OutlinedButton(shape = RoundedCornerShape(8.dp), onClick = {
                                                scope.launch {
                                                    if (api.decideApproval(a, "REJECT")) {
                                                        Toast.makeText(context, "تم الرفض", Toast.LENGTH_SHORT).show()
                                                        reloadAll()
                                                    }
                                                }
                                            }) { Text("رفض") }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
