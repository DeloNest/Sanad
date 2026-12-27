package app.secretary.ui

import android.Manifest
import android.content.pm.PackageManager
import android.net.Uri
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ArrowUpward
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import app.secretary.R
import app.secretary.core.audio.AudioRecordManager
import app.secretary.core.network.ConnectionStatus
import app.secretary.core.network.ConversationRepository
import app.secretary.core.network.ConversationStore
import app.secretary.core.network.FileUploadManager
import app.secretary.core.network.SanadWebSocketClient
import app.secretary.core.network.ServerWsEvent
import app.secretary.core.network.UploadedFileMeta
import app.secretary.ui.theme.StatusCritical
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch
import org.json.JSONObject

sealed interface ChatItem {
    data class UserMessage(val id: String, val text: String, val ts: String) : ChatItem
    data class AssistantMessage(val id: String, val text: String, val ts: String) : ChatItem
    data class HitlAction(
        val request: ServerWsEvent.ActionRequest,
        val status: String? = null,
        val detail: String? = null
    ) : ChatItem
    data class BriefingAttachment(val briefingId: String, val title: String, val renderedText: String, val isAcked: Boolean = false) : ChatItem
    data class FileAttachment(val fileId: String, val filename: String, val sizeBytes: Long, val mimeType: String) : ChatItem
}

/**
 * تحويل علامات Markdown الأساسية (**غامق**) إلى AnnotatedString نظيف بدون إظهار النجوم.
 */
private fun parseSimpleMarkdown(raw: String): AnnotatedString {
    val regex = Regex("""\*\*(.+?)\*\*""")
    return buildAnnotatedString {
        var lastIndex = 0
        for (match in regex.findAll(raw)) {
            if (match.range.first > lastIndex) {
                append(raw.substring(lastIndex, match.range.first))
            }
            withStyle(SpanStyle(fontWeight = FontWeight.Bold)) {
                append(match.groupValues[1])
            }
            lastIndex = match.range.last + 1
        }
        if (lastIndex < raw.length) {
            append(raw.substring(lastIndex))
        }
    }
}

@Composable
fun ChatScreen(
    wsClient: SanadWebSocketClient,
    onOpenDrawer: () -> Unit,
    onSyncAll: () -> Unit,
    isNotificationAccessGranted: Boolean,
    onOpenNotificationSettings: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val coroutineScope = rememberCoroutineScope()
    val listState = rememberLazyListState()
    val connectionStatus by wsClient.connectionStatus.collectAsState()
    val activeConvId by ConversationStore.activeId.collectAsState()
    val convRepo = remember(wsClient) { ConversationRepository(wsClient.serverUrl) { wsClient.token } }
    var inputText by remember { mutableStateOf("") }
    val chatItems = remember { mutableStateListOf<ChatItem>() }
    var isLoadingHistory by remember { mutableStateOf(false) }
    var agentStageText by remember { mutableStateOf<String?>(null) }
    var streamingText by remember { mutableStateOf("") }
    var skipNextHistoryReloadForId by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(activeConvId, wsClient) {
        if (activeConvId != null && activeConvId == skipNextHistoryReloadForId) {
            skipNextHistoryReloadForId = null
            return@LaunchedEffect
        }
        agentStageText = null
        if (activeConvId == null) {
            chatItems.clear()
            return@LaunchedEffect
        }
        isLoadingHistory = true
        convRepo.messages(activeConvId!!).onSuccess { stored ->
            chatItems.clear()
            stored.forEach { m ->
                when (m.role) {
                    "user" -> chatItems.add(ChatItem.UserMessage(m.id, m.content, ""))
                    else -> chatItems.add(ChatItem.AssistantMessage(m.id, m.content, ""))
                }
            }
        }.onFailure { err ->
            Toast.makeText(context, err.message ?: "تعذر تحميل المحادثة", Toast.LENGTH_SHORT).show()
        }
        isLoadingHistory = false
    }

    var pendingAttachment by remember { mutableStateOf<UploadedFileMeta?>(null) }
    var isUploadingFile by remember { mutableStateOf(false) }

    val audioManager = remember { AudioRecordManager(context) }
    var isRecording by remember { mutableStateOf(false) }
    var isTranscribing by remember { mutableStateOf(false) }

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            isRecording = audioManager.startRecording()
        } else {
            Toast.makeText(context, "يلزم إذن الميكروفون للتسجيل الصوتي", Toast.LENGTH_SHORT).show()
        }
    }

    val filePickerLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.GetContent()
    ) { uri: Uri? ->
        if (uri != null) {
            isUploadingFile = true
            coroutineScope.launch {
                val res = FileUploadManager.uploadFile(
                    context = context,
                    serverUrl = wsClient.serverUrl,
                    token = wsClient.token,
                    uri = uri
                )
                isUploadingFile = false
                res.onSuccess { meta ->
                    pendingAttachment = meta
                }.onFailure { err ->
                    Toast.makeText(context, "فشل رفع الملف: ${err.message}", Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    LaunchedEffect(chatItems.size, streamingText.length) {
        if (chatItems.isNotEmpty() || streamingText.isNotEmpty()) {
            val targetIdx = (chatItems.size + (if (streamingText.isNotEmpty()) 1 else 0) - 1).coerceAtLeast(0)
            listState.animateScrollToItem(targetIdx)
        }
    }

    LaunchedEffect(wsClient) {
        wsClient.events.collectLatest { event ->
            when (event) {
                is ServerWsEvent.MessageAck -> {
                    val cid = event.conversationId
                    if (!cid.isNullOrBlank() && ConversationStore.activeId.value == null) {
                        skipNextHistoryReloadForId = cid
                        ConversationStore.setActive(context, cid)
                    }
                    ConversationStore.bump()
                }
                is ServerWsEvent.AgentStatus -> {
                    val toolLabels = mapOf(
                        "whatsapp_list_chats" to "جاري جلب محادثات واتساب المباشرة...",
                        "whatsapp_read_messages" to "جاري قراءة رسائل واتساب...",
                        "whatsapp_send_message" to "جاري تجهيز رسالة واتساب للاعتماد...",
                        "email_list_recent" to "جاري فحص أحدث الإيميلات...",
                        "email_search" to "جاري البحث في البريد...",
                        "email_send" to "جاري تجهيز مسودة البريد...",
                        "browser_open" to "جاري فتح الصفحة في متصفح سند...",
                        "browser_read" to "جاري قراءة الصفحة...",
                        "browser_interact" to "جاري التفاعل مع الصفحة...",
                        "browser_send_message" to "جاري تجهيز الرسالة...",
                        "browser_show_live" to "جاري تجهيز المتصفح المصغّر...",
                        "request_service_signin" to "جاري تجهيز بطاقة تسجيل الدخول...",
                        "web_search" to "جاري البحث في الإنترنت...",
                        "jobs_search" to "جاري البحث عن الوظائف ومطابقتها...",
                        "jobs_news" to "جاري جلب أخبار الوظائف...",
                        "linkedin_apply_assist" to "جاري تجهيز التقديم على LinkedIn...",
                        "search_inbox" to "جاري البحث في الإشعارات...",
                        "get_recent_messages" to "جاري جلب أحدث الرسائل...",
                        "propose_reply" to "جاري تجهيز مسودة الرد...",
                        "generate_document" to "جاري إنشاء المستند...",
                        "remember" to "جاري الحفظ في الذاكرة..."
                    )
                    agentStageText = when (event.stage) {
                        "thinking" -> "جاري التفكير..."
                        "tool_call" -> toolLabels[event.tool] ?: if (!event.tool.isNullOrBlank()) "جاري التنفيذ..." else "جاري العمل..."
                        "done", "cancelled" -> null
                        else -> null
                    }
                    if (event.stage == "cancelled") {
                        streamingText = ""
                    }
                }
                is ServerWsEvent.AssistantDelta -> {
                    agentStageText = null
                    streamingText += event.delta
                }
                is ServerWsEvent.AssistantMessage -> {
                    agentStageText = null
                    streamingText = ""
                    val currentCid = ConversationStore.activeId.value
                    if (event.conversationId != null && currentCid == null) {
                        skipNextHistoryReloadForId = event.conversationId
                        ConversationStore.setActive(context, event.conversationId)
                    }
                    if (event.conversationId == null || currentCid == null || event.conversationId == currentCid) {
                        chatItems.add(
                            ChatItem.AssistantMessage(
                                id = event.messageId ?: System.currentTimeMillis().toString(),
                                text = event.text,
                                ts = "الآن"
                            )
                        )
                        val fileRegex = Regex("""/v1/files/(fil_[a-f0-9]+|file_[a-f0-9]+)/download""")
                        val match = fileRegex.find(event.text)
                        if (match != null) {
                            val fileId = match.groupValues[1]
                            val filename = when {
                                event.text.contains(".docx") -> "$fileId.docx"
                                event.text.contains(".xlsx") -> "$fileId.xlsx"
                                event.text.contains(".pptx") -> "$fileId.pptx"
                                event.text.contains(".pdf") -> "$fileId.pdf"
                                else -> "$fileId.bin"
                            }
                            chatItems.add(ChatItem.FileAttachment(fileId, filename, 0L, "application/octet-stream"))
                        }
                    }
                    ConversationStore.bump()
                }
                is ServerWsEvent.ActionRequest -> {
                    chatItems.add(ChatItem.HitlAction(request = event))
                }
                is ServerWsEvent.ActionUpdate -> {
                    val idx = chatItems.indexOfFirst { it is ChatItem.HitlAction && it.request.actionId == event.actionId }
                    if (idx != -1) {
                        val cur = chatItems[idx] as ChatItem.HitlAction
                        chatItems[idx] = cur.copy(status = event.status, detail = event.detail ?: cur.detail)
                    }
                }
                is ServerWsEvent.BriefingReady -> {
                    chatItems.add(ChatItem.BriefingAttachment(event.briefingId, event.title, event.renderedText))
                }
                is ServerWsEvent.ReminderAlert -> {
                    val txt = "تذكير: ${event.title}" + (if (!event.notes.isNullOrBlank()) "\n${event.notes}" else "")
                    chatItems.add(ChatItem.AssistantMessage(System.currentTimeMillis().toString(), txt, "الآن"))
                }
                is ServerWsEvent.Error -> {
                    agentStageText = null
                    streamingText = ""
                    Toast.makeText(context, event.message, Toast.LENGTH_LONG).show()
                }
                else -> Unit
            }
        }
    }

    fun authenticateWithBiometrics(onSuccess: () -> Unit) {
        val activity = context as? FragmentActivity ?: run { onSuccess(); return }
        val prompt = BiometricPrompt(
            activity,
            ContextCompat.getMainExecutor(activity),
            object : BiometricPrompt.AuthenticationCallback() {
                override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) = onSuccess()
                override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                    Toast.makeText(context, "فشل التحقق الحيوي: $errString", Toast.LENGTH_SHORT).show()
                }
            }
        )
        val info = BiometricPrompt.PromptInfo.Builder()
            .setTitle("تأكيد العملية الحساسة")
            .setSubtitle("يتطلب الإجراء بصمة حيوية صريحة")
            .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG or BiometricManager.Authenticators.DEVICE_CREDENTIAL)
            .build()
        prompt.authenticate(info)
    }

    fun handleSendMessage() {
        val text = inputText.trim()
        val currentAtt = pendingAttachment
        if (text.isEmpty() && currentAtt == null) return

        val attachmentsList = if (currentAtt != null) {
            listOf(
                JSONObject().apply {
                    put("file_id", currentAtt.fileId)
                    put("filename", currentAtt.filename)
                    put("size_bytes", currentAtt.sizeBytes)
                    put("mime_type", currentAtt.mimeType)
                    if (!currentAtt.extractedText.isNullOrEmpty()) {
                        put("extracted_text", currentAtt.extractedText)
                    }
                }
            )
        } else emptyList()

        val displayText = when {
            text.isNotEmpty() && currentAtt != null -> "$text\n[${currentAtt.filename}]"
            currentAtt != null -> "[مرفق: ${currentAtt.filename}]"
            else -> text
        }
        chatItems.add(ChatItem.UserMessage(System.currentTimeMillis().toString(), displayText, "الآن"))
        agentStageText = "جاري الإرسال..."
        val sent = wsClient.sendUserMessage(
            text = text,
            attachments = attachmentsList,
            conversationId = ConversationStore.activeId.value
        )
        if (!sent) {
            agentStageText = null
            Toast.makeText(context, "غير متصل بالخادم حالياً، جاري إعادة المحاولة...", Toast.LENGTH_SHORT).show()
        }
        inputText = ""
        pendingAttachment = null
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .statusBarsPadding()
    ) {
        // هيدر علوي فائق النظافة (مثل Cue بهوية Obsidian: زر قائمة يمين، شعار سند وسط، مزامنة يسار)
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Surface(
                onClick = onOpenDrawer,
                shape = CircleShape,
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                modifier = Modifier.size(42.dp)
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        imageVector = Icons.Default.Menu,
                        contentDescription = "القائمة",
                        tint = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.size(20.dp)
                    )
                }
            }

            Image(
                painter = painterResource(id = R.mipmap.ic_launcher),
                contentDescription = "سند",
                modifier = Modifier
                    .size(38.dp)
                    .clip(RoundedCornerShape(11.dp))
            )

            Surface(
                onClick = {
                    onSyncAll()
                    Toast.makeText(context, "جاري المزامنة...", Toast.LENGTH_SHORT).show()
                },
                shape = CircleShape,
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                modifier = Modifier.size(42.dp)
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        imageVector = Icons.Default.Sync,
                        contentDescription = "مزامنة",
                        tint = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.size(19.dp)
                    )
                }
            }
        }

        // تنبيه هادئ فقط عند فقدان الاتصال أو عدم تفعيل صلاحية الإشعارات
        AnimatedVisibility(visible = connectionStatus == ConnectionStatus.DISCONNECTED) {
            Surface(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp),
                shape = RoundedCornerShape(14.dp),
                color = MaterialTheme.colorScheme.errorContainer
            ) {
                Text(
                    text = "جاري إعادة الاتصال بالخادم...",
                    color = MaterialTheme.colorScheme.onErrorContainer,
                    style = MaterialTheme.typography.labelMedium,
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp)
                )
            }
        }

        AnimatedVisibility(visible = !isNotificationAccessGranted) {
            Surface(
                onClick = onOpenNotificationSettings,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp),
                shape = RoundedCornerShape(14.dp),
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text(
                        text = "فعّل صلاحية الإشعارات لقراءة الرسائل والرد المباشر",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.weight(1f)
                    )
                    Text(
                        text = "تفعيل",
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
        }

        // منطقة الرسائل: المُرسِل (المستخدم) يمين، والمستقبِل (المساعد) يسار
        LazyColumn(
            state = listState,
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth(),
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            if (isLoadingHistory) {
                item {
                    Box(
                        modifier = Modifier.fillParentMaxHeight(0.6f).fillMaxWidth(),
                        contentAlignment = Alignment.Center
                    ) {
                        CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(28.dp))
                    }
                }
            } else if (chatItems.isEmpty()) {
                item {
                    Box(
                        modifier = Modifier
                            .fillParentMaxHeight(0.7f)
                            .fillMaxWidth(),
                        contentAlignment = Alignment.Center
                    ) {
                        Column(
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Text(
                                text = "بماذا أساعدك الآن؟",
                                style = MaterialTheme.typography.titleLarge,
                                fontWeight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.onBackground
                            )
                            Text(
                                text = "اسألني عن آخر رسائلك أو اطلب صياغة رد",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                textAlign = TextAlign.Center
                            )
                        }
                    }
                }
            }

            items(chatItems, key = { item ->
                when (item) {
                    is ChatItem.UserMessage -> "u_${item.id}"
                    is ChatItem.AssistantMessage -> "a_${item.id}"
                    is ChatItem.HitlAction -> "h_${item.request.actionId}"
                    is ChatItem.BriefingAttachment -> "b_${item.briefingId}"
                    is ChatItem.FileAttachment -> "f_${item.fileId}"
                }
            }) { item ->
                when (item) {
                    // رسالة المستخدم: يمين (Arrangement.Start في RTL)
                    is ChatItem.UserMessage -> {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.Start
                        ) {
                            Surface(
                                shape = RoundedCornerShape(
                                    topStart = 22.dp,
                                    topEnd = 6.dp,
                                    bottomStart = 22.dp,
                                    bottomEnd = 22.dp
                                ),
                                color = MaterialTheme.colorScheme.surfaceVariant,
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                                modifier = Modifier.widthIn(max = 300.dp)
                            ) {
                                Text(
                                    text = item.text,
                                    color = MaterialTheme.colorScheme.onSurface,
                                    style = MaterialTheme.typography.bodyLarge.copy(lineHeight = 24.sp),
                                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp)
                                )
                            }
                        }
                    }

                    // رد المساعد: يسار (Arrangement.End في RTL) مع تنسيق Markdown وبطاقات تسجيل الدخول/المتصفح المصغّر
                    is ChatItem.AssistantMessage -> {
                        val parsed = remember(item.text) { parseAssistantReplyMarkers(item.text) }
                        Column(modifier = Modifier.fillMaxWidth()) {
                            if (parsed.cleanText.isNotBlank()) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.End
                                ) {
                                    Surface(
                                        shape = RoundedCornerShape(
                                            topStart = 6.dp,
                                            topEnd = 22.dp,
                                            bottomStart = 22.dp,
                                            bottomEnd = 22.dp
                                        ),
                                        color = MaterialTheme.colorScheme.surface,
                                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                                        modifier = Modifier.widthIn(max = 320.dp)
                                    ) {
                                        Text(
                                            text = parseSimpleMarkdown(parsed.cleanText),
                                            color = MaterialTheme.colorScheme.onSurface,
                                            style = MaterialTheme.typography.bodyLarge.copy(lineHeight = 25.sp),
                                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 13.dp)
                                        )
                                    }
                                }
                            }
                            parsed.signIn?.let { signIn ->
                                InlineSignInCardAndroid(
                                    marker = signIn,
                                    serverUrl = wsClient.serverUrl,
                                    token = wsClient.token,
                                    onSignedInResume = { resumePrompt ->
                                        chatItems.add(ChatItem.UserMessage(System.currentTimeMillis().toString(), resumePrompt, "الآن"))
                                        agentStageText = "جاري المتابعة..."
                                        wsClient.sendUserMessage(
                                            text = resumePrompt,
                                            conversationId = ConversationStore.activeId.value
                                        )
                                    }
                                )
                            }
                            parsed.miniBrowser?.let { browserMarker ->
                                InlineMiniBrowserCardAndroid(
                                    serverUrl = wsClient.serverUrl,
                                    token = wsClient.token,
                                    initialUrl = browserMarker.url,
                                    title = browserMarker.title,
                                    reason = browserMarker.reason
                                )
                            }
                        }
                    }

                    is ChatItem.HitlAction -> {
                        HitlCard(
                            actionRequest = item.request,
                            currentStatus = item.status,
                            statusDetail = item.detail,
                            onApprove = { actionId, version, argsHash, editedText ->
                                val sendDecision = { bioOk: Boolean ->
                                    wsClient.sendActionDecision(
                                        actionId = actionId,
                                        version = version,
                                        argsHash = argsHash,
                                        decision = "APPROVE",
                                        editedText = editedText,
                                        biometricOk = bioOk
                                    )
                                }
                                if (item.request.requiresBiometric) {
                                    authenticateWithBiometrics { sendDecision(true) }
                                } else {
                                    sendDecision(false)
                                }
                            },
                            onReject = { actionId, version, argsHash ->
                                wsClient.sendActionDecision(
                                    actionId = actionId,
                                    version = version,
                                    argsHash = argsHash,
                                    decision = "REJECT"
                                )
                            }
                        )
                    }

                    is ChatItem.BriefingAttachment -> {
                        BriefingCard(
                            briefingId = item.briefingId,
                            title = item.title,
                            renderedText = item.renderedText,
                            serverUrl = wsClient.serverUrl,
                            token = wsClient.token,
                            initialAcked = item.isAcked
                        )
                    }

                    is ChatItem.FileAttachment -> {
                        FileBubble(
                            fileId = item.fileId,
                            filename = item.filename,
                            sizeBytes = item.sizeBytes,
                            mimeType = item.mimeType,
                            serverUrl = wsClient.serverUrl,
                            token = wsClient.token
                        )
                    }
                }
            }

            // عرض البث الحي لكلمة بكلمة فور وصولها من الخادم
            if (streamingText.isNotEmpty()) {
                item(key = "streaming_assistant_live") {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.End
                    ) {
                        Surface(
                            shape = RoundedCornerShape(
                                topStart = 6.dp,
                                topEnd = 22.dp,
                                bottomStart = 22.dp,
                                bottomEnd = 22.dp
                            ),
                            color = MaterialTheme.colorScheme.surface,
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                            modifier = Modifier.widthIn(max = 320.dp)
                        ) {
                            Text(
                                text = parseSimpleMarkdown(streamingText),
                                color = MaterialTheme.colorScheme.onSurface,
                                style = MaterialTheme.typography.bodyLarge.copy(lineHeight = 25.sp),
                                modifier = Modifier.padding(horizontal = 16.dp, vertical = 13.dp)
                            )
                        }
                    }
                }
            }
        }

        AnimatedVisibility(visible = agentStageText != null) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(14.dp))
                Text(
                    text = agentStageText ?: "",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }

        // شريط المرفق المعلق قبل الإرسال
        AnimatedVisibility(visible = pendingAttachment != null || isUploadingFile) {
            Surface(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp),
                shape = RoundedCornerShape(16.dp),
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Icon(Icons.Default.Description, contentDescription = null, modifier = Modifier.size(18.dp))
                        Text(
                            text = if (isUploadingFile) "جاري رفع المرفق..." else (pendingAttachment?.filename ?: ""),
                            style = MaterialTheme.typography.labelMedium
                        )
                    }
                    if (!isUploadingFile) {
                        IconButton(onClick = { pendingAttachment = null }, modifier = Modifier.size(28.dp)) {
                            Icon(Icons.Default.Close, contentDescription = "إزالة", modifier = Modifier.size(16.dp))
                        }
                    }
                }
            }
        }

        // حقل الإدخال العائم الأنيق (يرتفع تلقائياً فوق الكيبورد!)
        Surface(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 14.dp, vertical = 10.dp),
            shape = RoundedCornerShape(28.dp),
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 8.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton(
                    onClick = { filePickerLauncher.launch("*/*") },
                    modifier = Modifier.size(40.dp)
                ) {
                    Icon(
                        imageVector = Icons.Default.Add,
                        contentDescription = "إرفاق ملف",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }

                Box(
                    modifier = Modifier
                        .weight(1f)
                        .padding(horizontal = 6.dp, vertical = 8.dp),
                    contentAlignment = Alignment.CenterStart
                ) {
                    if (inputText.isEmpty()) {
                        Text(
                            text = if (isRecording) "جاري الاستماع..." else if (isTranscribing) "جاري التحويل لنص..." else "اكتب رسالتك...",
                            style = MaterialTheme.typography.bodyLarge,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    BasicTextField(
                        value = inputText,
                        onValueChange = { inputText = it },
                        textStyle = TextStyle(
                            color = MaterialTheme.colorScheme.onSurface,
                            fontSize = 15.sp,
                            lineHeight = 22.sp
                        ),
                        cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                        maxLines = 4,
                        modifier = Modifier.fillMaxWidth()
                    )
                }

                IconButton(
                    onClick = {
                        if (isRecording) {
                            isRecording = false
                            val file = audioManager.stopRecording()
                            if (file != null) {
                                isTranscribing = true
                                coroutineScope.launch {
                                    val res = audioManager.uploadAndTranscribe(wsClient.serverUrl, wsClient.token, file)
                                    isTranscribing = false
                                    res.onSuccess { txt ->
                                        if (txt.isNotBlank()) {
                                            inputText = if (inputText.isBlank()) txt else "$inputText $txt"
                                        }
                                    }.onFailure {
                                        Toast.makeText(context, "تعذر تحويل الصوت لنص", Toast.LENGTH_SHORT).show()
                                    }
                                }
                            }
                        } else {
                            if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                                isRecording = audioManager.startRecording()
                            } else {
                                permissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                            }
                        }
                    },
                    modifier = Modifier.size(40.dp)
                ) {
                    Icon(
                        imageVector = if (isRecording) Icons.Default.Stop else Icons.Default.Mic,
                        contentDescription = "صوت",
                        tint = if (isRecording) StatusCritical else MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }

                Spacer(Modifier.width(4.dp))

                val isGenerating = agentStageText != null || streamingText.isNotEmpty()
                Surface(
                    onClick = {
                        if (isGenerating) {
                            wsClient.sendCancel()
                            agentStageText = null
                            streamingText = ""
                        } else {
                            handleSendMessage()
                        }
                    },
                    enabled = isGenerating || inputText.isNotBlank() || pendingAttachment != null,
                    shape = CircleShape,
                    color = if (isGenerating) {
                        StatusCritical
                    } else if (inputText.isNotBlank() || pendingAttachment != null) {
                        MaterialTheme.colorScheme.primary
                    } else {
                        MaterialTheme.colorScheme.surfaceVariant
                    },
                    modifier = Modifier.size(40.dp)
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(
                            imageVector = if (isGenerating) Icons.Default.Stop else Icons.Default.ArrowUpward,
                            contentDescription = if (isGenerating) "إيقاف" else "إرسال",
                            tint = if (isGenerating || inputText.isNotBlank() || pendingAttachment != null) {
                                MaterialTheme.colorScheme.onPrimary
                            } else {
                                MaterialTheme.colorScheme.onSurfaceVariant
                            },
                            modifier = Modifier.size(20.dp)
                        )
                    }
                }
            }
        }
    }
}
