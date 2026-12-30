package app.secretary.ui

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.speech.tts.TextToSpeech
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.material.icons.filled.AttachFile
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.filled.VolumeUp
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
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
import app.secretary.ui.theme.LocalSanadGlassChrome
import app.secretary.ui.theme.LocalSanadSemanticColors
import app.secretary.ui.theme.SanadSansFontFamily
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.util.Locale
import java.util.UUID

sealed interface ChatItem {
    val uiKey: String

    data class UserMessage(
        val id: String,
        val text: String,
        val ts: String,
        override val uiKey: String = "u_${UUID.randomUUID()}"
    ) : ChatItem

    data class AssistantMessage(
        val id: String,
        val text: String,
        val ts: String,
        override val uiKey: String = "a_${UUID.randomUUID()}"
    ) : ChatItem

    data class HitlAction(
        val request: ServerWsEvent.ActionRequest,
        val status: String? = null,
        val detail: String? = null,
        override val uiKey: String = "h_${request.actionId}"
    ) : ChatItem

    data class BriefingAttachment(
        val briefingId: String,
        val title: String,
        val renderedText: String,
        val isAcked: Boolean = false,
        override val uiKey: String = "b_${UUID.randomUUID()}"
    ) : ChatItem

    data class FileAttachment(
        val fileId: String,
        val filename: String,
        val sizeBytes: Long,
        val mimeType: String,
        override val uiKey: String = "f_${UUID.randomUUID()}"
    ) : ChatItem
}

private val TOOL_STAGE_LABELS = mapOf(
    "whatsapp_list_chats" to "جاري جلب محادثات واتساب المباشرة...",
    "whatsapp_read_messages" to "جاري قراءة رسائل واتساب...",
    "whatsapp_send_message" to "جاري تجهيز رسالة واتساب للاعتماد...",
    "email_list_recent" to "جاري فحص أحدث الإيميلات...",
    "email_search" to "جاري البحث في البريد...",
    "email_send" to "جاري تجهيز مسودة البريد...",
    "calendar_list" to "جاري قراءة مواعيد التقويم...",
    "calendar_create" to "جاري إضافة الموعد للتقويم...",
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
    "schedule_routine" to "جاري جدولة الروتين التلقائي...",
    "search_knowledge" to "جاري البحث في قاعدة المعرفة...",
    "mcp_list_tools" to "جاري استكشاف أدوات MCP...",
    "mcp_invoke_tool" to "جاري تشغيل أداة MCP...",
    "remember" to "جاري الحفظ في الذاكرة..."
)

@Composable
fun ChatScreen(
    wsClient: SanadWebSocketClient,
    onOpenDrawer: () -> Unit,
    onNewChat: () -> Unit,
    isNotificationAccessGranted: Boolean,
    onOpenNotificationSettings: () -> Unit,
    pendingSharedText: String? = null,
    onSharedTextConsumed: () -> Unit = {},
    pendingSharedUri: Uri? = null,
    onSharedUriConsumed: () -> Unit = {},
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
    var activeTaskId by remember { mutableStateOf<String?>(null) }
    var skipNextHistoryReloadForId by remember { mutableStateOf<String?>(null) }
    var speakingMsgId by remember { mutableStateOf<String?>(null) }
    val ttsHolder = remember { arrayOfNulls<TextToSpeech>(1) }
    DisposableEffect(context) {
        val tts = TextToSpeech(context) { status ->
            if (status == TextToSpeech.SUCCESS) {
                ttsHolder[0]?.language = Locale("ar", "SA")
            }
        }
        ttsHolder[0] = tts
        onDispose {
            ttsHolder[0]?.stop()
            ttsHolder[0]?.shutdown()
            ttsHolder[0] = null
        }
    }

    val isBusy = agentStageText != null || streamingText.isNotEmpty()

    LaunchedEffect(activeConvId, wsClient) {
        if (activeConvId != null && activeConvId == skipNextHistoryReloadForId) {
            skipNextHistoryReloadForId = null
            return@LaunchedEffect
        }
        agentStageText = null
        streamingText = ""
        activeTaskId = null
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

    LaunchedEffect(pendingSharedText) {
        if (!pendingSharedText.isNullOrBlank()) {
            inputText = if (inputText.isBlank()) pendingSharedText else "$inputText\n$pendingSharedText"
            onSharedTextConsumed()
        }
    }

    LaunchedEffect(pendingSharedUri, wsClient) {
        val uri = pendingSharedUri ?: return@LaunchedEffect
        isUploadingFile = true
        val res = FileUploadManager.uploadFile(
            context = context,
            serverUrl = wsClient.serverUrl,
            token = wsClient.token,
            uri = uri
        )
        isUploadingFile = false
        res.onSuccess { meta ->
            pendingAttachment = meta
            Toast.makeText(context, "تم تجهيز الملف المشارك: ${meta.filename}", Toast.LENGTH_SHORT).show()
        }.onFailure { err ->
            Toast.makeText(context, "تعذر رفع الملف المشارك: ${err.message}", Toast.LENGTH_LONG).show()
        }
        onSharedUriConsumed()
    }

    LaunchedEffect(chatItems.size, streamingText.length) {
        val count = chatItems.size + (if (streamingText.isNotEmpty()) 1 else 0)
        if (count > 0) {
            runCatching { listState.animateScrollToItem((count - 1).coerceAtLeast(0)) }
        }
    }

    // نستخدم collect وليس collectLatest حتى لا تلغي دفعات البث السريع أحداث HITL أو الرسائل النهائية
    LaunchedEffect(wsClient) {
        wsClient.events.collect { event ->
            when (event) {
                is ServerWsEvent.MessageAck -> {
                    activeTaskId = event.taskId
                    val cid = event.conversationId
                    if (!cid.isNullOrBlank() && ConversationStore.activeId.value == null) {
                        skipNextHistoryReloadForId = cid
                        ConversationStore.setActive(context, cid)
                    }
                    ConversationStore.bump()
                }

                is ServerWsEvent.AgentStatus -> {
                    agentStageText = when (event.stage) {
                        "thinking" -> "جاري التفكير..."
                        "tool_call" -> TOOL_STAGE_LABELS[event.tool] ?: "جاري التنفيذ..."
                        "done", "cancelled" -> null
                        else -> null
                    }
                    if (event.stage == "cancelled" || event.stage == "done") {
                        if (event.stage == "cancelled") streamingText = ""
                        activeTaskId = null
                    }
                }

                is ServerWsEvent.AssistantDelta -> {
                    agentStageText = null
                    streamingText += event.delta
                }

                is ServerWsEvent.AssistantMessage -> {
                    agentStageText = null
                    streamingText = ""
                    activeTaskId = null
                    val currentCid = ConversationStore.activeId.value
                    if (event.conversationId != null && currentCid == null) {
                        skipNextHistoryReloadForId = event.conversationId
                        ConversationStore.setActive(context, event.conversationId)
                    }
                    if (event.conversationId == null || currentCid == null || event.conversationId == currentCid) {
                        val msgId = event.messageId ?: UUID.randomUUID().toString()
                        val alreadyExists = event.messageId != null &&
                            chatItems.any { it is ChatItem.AssistantMessage && it.id == event.messageId }
                        if (!alreadyExists) {
                            chatItems.add(ChatItem.AssistantMessage(id = msgId, text = event.text, ts = "الآن"))
                        }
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
                            if (chatItems.none { it is ChatItem.FileAttachment && it.fileId == fileId }) {
                                chatItems.add(ChatItem.FileAttachment(fileId, filename, 0L, "application/octet-stream"))
                            }
                        }
                    }
                    ConversationStore.bump()
                }

                is ServerWsEvent.ActionRequest -> {
                    // منع تكرار مفاتيح LazyColumn عند إعادة إرسال الأحداث بعد انقطاع الشبكة
                    val existingIdx = chatItems.indexOfFirst {
                        it is ChatItem.HitlAction && it.request.actionId == event.actionId
                    }
                    if (existingIdx == -1) {
                        chatItems.add(ChatItem.HitlAction(request = event))
                    } else {
                        val cur = chatItems[existingIdx] as ChatItem.HitlAction
                        chatItems[existingIdx] = cur.copy(request = event)
                    }
                }

                is ServerWsEvent.ActionUpdate -> {
                    val idx = chatItems.indexOfFirst {
                        it is ChatItem.HitlAction && it.request.actionId == event.actionId
                    }
                    if (idx != -1) {
                        val cur = chatItems[idx] as ChatItem.HitlAction
                        chatItems[idx] = cur.copy(status = event.status, detail = event.detail ?: cur.detail)
                    }
                }

                is ServerWsEvent.BriefingReady -> {
                    if (chatItems.none { it is ChatItem.BriefingAttachment && it.briefingId == event.briefingId }) {
                        chatItems.add(ChatItem.BriefingAttachment(event.briefingId, event.title, event.renderedText))
                    }
                }

                is ServerWsEvent.ReminderAlert -> {
                    val txt = "**تذكير:** ${event.title}" + (if (!event.notes.isNullOrBlank()) "\n${event.notes}" else "")
                    chatItems.add(ChatItem.AssistantMessage(UUID.randomUUID().toString(), txt, "الآن"))
                }

                is ServerWsEvent.Error -> {
                    agentStageText = null
                    streamingText = ""
                    activeTaskId = null
                    Toast.makeText(context, event.message, Toast.LENGTH_LONG).show()
                }

                else -> Unit
            }
        }
    }

    fun authenticateWithBiometrics(onSuccess: () -> Unit) {
        val activity = context as? FragmentActivity ?: run { onSuccess(); return }
        if (activity.isFinishing || activity.isDestroyed) return
        val authenticators = BiometricManager.Authenticators.BIOMETRIC_STRONG or
            BiometricManager.Authenticators.DEVICE_CREDENTIAL
        val canAuth = runCatching {
            BiometricManager.from(activity).canAuthenticate(authenticators)
        }.getOrDefault(BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE)
        if (canAuth != BiometricManager.BIOMETRIC_SUCCESS) {
            onSuccess()
            return
        }
        runCatching {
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
                .setSubtitle("يتطلب هذا الإجراء تحققاً حيوياً صريحاً")
                .setAllowedAuthenticators(authenticators)
                .build()
            prompt.authenticate(info)
        }.onFailure {
            onSuccess()
        }
    }

    fun sendTextNow(overrideText: String? = null) {
        val text = (overrideText ?: inputText).trim()
        val currentAtt = if (overrideText == null) pendingAttachment else null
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
        chatItems.add(ChatItem.UserMessage(UUID.randomUUID().toString(), displayText, "الآن"))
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
        if (overrideText == null) {
            inputText = ""
            pendingAttachment = null
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(Color.Transparent)
            .statusBarsPadding()
    ) {
        // شريط علوي هادئ ونظيف (هوية Smoked Glass)
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(54.dp)
                .padding(horizontal = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            IconButton(onClick = onOpenDrawer, modifier = Modifier.size(40.dp)) {
                Icon(
                    imageVector = Icons.Default.Menu,
                    contentDescription = "القائمة والمحادثات",
                    tint = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.size(21.dp)
                )
            }

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Image(
                    painter = painterResource(id = R.mipmap.ic_launcher),
                    contentDescription = "سند",
                    modifier = Modifier
                        .size(24.dp)
                        .clip(RoundedCornerShape(6.dp))
                )
                Text(
                    text = "سند",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onBackground
                )
                val semantics = LocalSanadSemanticColors.current
                val dotColor = when (connectionStatus) {
                    ConnectionStatus.CONNECTED -> semantics.success
                    ConnectionStatus.CONNECTING -> semantics.warning
                    ConnectionStatus.DISCONNECTED -> semantics.critical
                }
                Box(
                    modifier = Modifier
                        .size(7.dp)
                        .clip(CircleShape)
                        .background(dotColor)
                )
            }

            IconButton(onClick = onNewChat, modifier = Modifier.size(40.dp)) {
                Icon(
                    imageVector = Icons.Default.Add,
                    contentDescription = "محادثة جديدة",
                    tint = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.size(21.dp)
                )
            }
        }
        HorizontalDivider(thickness = 0.5.dp, color = MaterialTheme.colorScheme.outlineVariant)

        // تنبيهات الحالة الهادئة فقط عند الحاجة
        AnimatedVisibility(visible = connectionStatus == ConnectionStatus.DISCONNECTED) {
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 6.dp),
                shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.errorContainer
            ) {
                Text(
                    text = "انقطع الاتصال بالخادم — جاري إعادة المحاولة تلقائياً...",
                    color = MaterialTheme.colorScheme.onErrorContainer,
                    style = MaterialTheme.typography.labelMedium,
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)
                )
            }
        }

        AnimatedVisibility(visible = !isNotificationAccessGranted) {
            Surface(
                onClick = onOpenNotificationSettings,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 6.dp),
                shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text(
                        text = "فعّل الوصول للإشعارات لقراءة الرسائل والرد المباشر",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.weight(1f)
                    )
                    Text(
                        text = "تفعيل",
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
        }

        // منطقة المحادثة التحريرية (أسلوب Claude Mobile / Zen Inspired — بلا فقاعات مصطنعة للردود)
        LazyColumn(
            state = listState,
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth(),
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(18.dp)
        ) {
            if (isLoadingHistory) {
                item(key = "loading_history") {
                    Box(
                        modifier = Modifier
                            .fillParentMaxHeight(0.55f)
                            .fillMaxWidth(),
                        contentAlignment = Alignment.Center
                    ) {
                        CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(26.dp))
                    }
                }
            } else if (chatItems.isEmpty() && streamingText.isEmpty()) {
                item(key = "empty_welcome") {
                    Column(
                        modifier = Modifier
                            .fillParentMaxHeight(0.75f)
                            .fillMaxWidth()
                            .padding(horizontal = 4.dp),
                        verticalArrangement = Arrangement.Center
                    ) {
                        Text(
                            text = "بماذا أساعدك الآن؟",
                            style = MaterialTheme.typography.headlineMedium,
                            fontWeight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.onBackground
                        )
                        Spacer(modifier = Modifier.height(6.dp))
                        Text(
                            text = "رسائلك، بريدك، تقويمك، ومهامك المتصلة بالخادم في مكان واحد.",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Spacer(modifier = Modifier.height(20.dp))
                        val starters = listOf(
                            "الإيجاز اليومي" to "عطني إيجاز اليوم المختصر: الرسائل، البريد، والمواعيد",
                            "ملخص آخر الرسائل والإيميلات" to "وش آخر الرسائل المهمة في واتساب والبريد اليوم؟",
                            "مواعيد اليوم والتقويم" to "وش مواعيدي المجدولة خلال الأيام القادمة؟",
                            "بحث سريع في الويب" to "عطني ملخص أهم أخبار التقنية اليوم باختصار"
                        )
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            starters.forEach { (title, prompt) ->
                                Surface(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clickable { sendTextNow(prompt) },
                                    shape = RoundedCornerShape(8.dp),
                                    color = MaterialTheme.colorScheme.surface,
                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                                ) {
                                    Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 11.dp)) {
                                        Text(
                                            text = title,
                                            style = MaterialTheme.typography.titleSmall,
                                            fontWeight = FontWeight.SemiBold,
                                            color = MaterialTheme.colorScheme.onSurface
                                        )
                                        Text(
                                            text = prompt,
                                            style = MaterialTheme.typography.bodySmall,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }

            items(chatItems, key = { it.uiKey }) { item ->
                when (item) {
                    // رسالة المستخدم: بطاقة هادئة محاذية لليمين (Start في RTL) بزاوية 8dp
                    is ChatItem.UserMessage -> {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.Start
                        ) {
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                                modifier = Modifier.widthIn(max = 310.dp)
                            ) {
                                Text(
                                    text = item.text,
                                    color = MaterialTheme.colorScheme.onSurface,
                                    style = MaterialTheme.typography.bodyLarge.copy(lineHeight = 24.sp),
                                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp)
                                )
                            }
                        }
                    }

                    // رد سند: نص تحريري مفتوح بكامل العرض (بلا فقاعة ضيقة) مع Markdown كامل + زر نسخ هادئ
                    is ChatItem.AssistantMessage -> {
                        val parsed = remember(item.text) { parseAssistantReplyMarkers(item.text) }
                        Column(
                            modifier = Modifier.fillMaxWidth(),
                            verticalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            if (parsed.cleanText.isNotBlank()) {
                                MarkdownText(markdown = parsed.cleanText)
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.Start
                                ) {
                                    TextButton(
                                        onClick = {
                                            runCatching {
                                                val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                                cm.setPrimaryClip(ClipData.newPlainText("sanad_reply", parsed.cleanText))
                                                Toast.makeText(context, "تم نسخ الرد", Toast.LENGTH_SHORT).show()
                                            }
                                        },
                                        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 2.dp),
                                        modifier = Modifier.height(28.dp)
                                    ) {
                                        Icon(
                                            imageVector = Icons.Default.ContentCopy,
                                            contentDescription = "نسخ",
                                            modifier = Modifier.size(13.dp),
                                            tint = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                        Spacer(Modifier.width(4.dp))
                                        Text(
                                            text = "نسخ",
                                            style = MaterialTheme.typography.labelSmall,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                    }
                                    Spacer(Modifier.width(4.dp))
                                    TextButton(
                                        onClick = {
                                            val tts = ttsHolder[0] ?: return@TextButton
                                            if (speakingMsgId == item.id) {
                                                tts.stop()
                                                speakingMsgId = null
                                            } else {
                                                val clean = parsed.cleanText
                                                    .replace(Regex("[#*`_~>\\[\\]()]"), " ")
                                                    .replace(Regex("\\s+"), " ")
                                                    .trim()
                                                if (clean.isNotEmpty()) {
                                                    val isAr = clean.any { it in '\u0600'..'\u06FF' }
                                                    tts.language = if (isAr) Locale("ar", "SA") else Locale.US
                                                    speakingMsgId = item.id
                                                    tts.speak(clean.take(1200), TextToSpeech.QUEUE_FLUSH, null, item.id)
                                                }
                                            }
                                        },
                                        contentPadding = PaddingValues(horizontal = 6.dp, vertical = 2.dp),
                                        modifier = Modifier.height(28.dp)
                                    ) {
                                        Icon(
                                            imageVector = if (speakingMsgId == item.id) Icons.Default.Stop else Icons.Default.VolumeUp,
                                            contentDescription = if (speakingMsgId == item.id) "إيقاف" else "استماع",
                                            modifier = Modifier.size(13.dp),
                                            tint = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                        Spacer(Modifier.width(4.dp))
                                        Text(
                                            text = if (speakingMsgId == item.id) "إيقاف" else "استماع",
                                            style = MaterialTheme.typography.labelSmall,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                    }
                                }
                            }
                            parsed.signIn?.let { signIn ->
                                InlineSignInCardAndroid(
                                    marker = signIn,
                                    serverUrl = wsClient.serverUrl,
                                    token = wsClient.token,
                                    onSignedInResume = { resumePrompt -> sendTextNow(resumePrompt) }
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

            if (streamingText.isNotEmpty()) {
                item(key = "streaming_assistant_live") {
                    MarkdownText(markdown = streamingText)
                }
            }

            if (agentStageText != null) {
                item(key = "agent_stage_indicator") {
                    Row(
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
            }
        }

        // شريط المرفق المعلق
        AnimatedVisibility(visible = pendingAttachment != null || isUploadingFile) {
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 14.dp, vertical = 4.dp),
                shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.surface,
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Icon(Icons.Default.Description, contentDescription = null, modifier = Modifier.size(16.dp))
                        Text(
                            text = if (isUploadingFile) "جاري رفع المرفق..." else (pendingAttachment?.filename ?: ""),
                            style = MaterialTheme.typography.labelMedium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    if (!isUploadingFile) {
                        IconButton(onClick = { pendingAttachment = null }, modifier = Modifier.size(28.dp)) {
                            Icon(Icons.Default.Close, contentDescription = "إزالة", modifier = Modifier.size(15.dp))
                        }
                    }
                }
            }
        }

        // صندوق الإدخال الزجاجي النظيف (Smoked Glass Composer)
        Surface(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 14.dp, vertical = 10.dp),
            shape = RoundedCornerShape(22.dp),
            color = LocalSanadGlassChrome.current.cardFill,
            border = BorderStroke(1.dp, LocalSanadGlassChrome.current.cardBorder)
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 12.dp, vertical = 8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 2.dp, vertical = 4.dp),
                    contentAlignment = Alignment.CenterStart
                ) {
                    if (inputText.isEmpty()) {
                        Text(
                            text = when {
                                isRecording -> "جاري الاستماع..."
                                isTranscribing -> "جاري تحويل الصوت لنص..."
                                else -> "اكتب رسالتك لسند..."
                            },
                            style = MaterialTheme.typography.bodyLarge,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    BasicTextField(
                        value = inputText,
                        onValueChange = { inputText = it },
                        textStyle = TextStyle(
                            fontFamily = SanadSansFontFamily,
                            color = MaterialTheme.colorScheme.onSurface,
                            fontSize = 15.sp,
                            lineHeight = 23.sp
                        ),
                        cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                        maxLines = 5,
                        modifier = Modifier.fillMaxWidth()
                    )
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(2.dp)
                    ) {
                        IconButton(
                            onClick = {
                                runCatching { filePickerLauncher.launch("*/*") }
                                    .onFailure { Toast.makeText(context, "تعذر فتح منتقي الملفات", Toast.LENGTH_SHORT).show() }
                            },
                            modifier = Modifier.size(36.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Default.AttachFile,
                                contentDescription = "إرفاق ملف",
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.size(19.dp)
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
                                            }.onFailure { err ->
                                                Toast.makeText(context, "فشل التحويل الصوتي: ${err.message}", Toast.LENGTH_SHORT).show()
                                            }
                                        }
                                    }
                                } else {
                                    val hasPerm = ContextCompat.checkSelfPermission(
                                        context, Manifest.permission.RECORD_AUDIO
                                    ) == PackageManager.PERMISSION_GRANTED
                                    if (hasPerm) {
                                        isRecording = audioManager.startRecording()
                                    } else {
                                        permissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                                    }
                                }
                            },
                            modifier = Modifier.size(36.dp)
                        ) {
                            Icon(
                                imageVector = if (isRecording) Icons.Default.Stop else Icons.Default.Mic,
                                contentDescription = if (isRecording) "إيقاف التسجيل" else "إملاء صوتي",
                                tint = if (isRecording) LocalSanadSemanticColors.current.critical else MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.size(19.dp)
                            )
                        }
                    }

                    if (isBusy) {
                        Surface(
                            onClick = {
                                wsClient.sendCancel(activeTaskId)
                                agentStageText = null
                                streamingText = ""
                                activeTaskId = null
                            },
                            shape = RoundedCornerShape(8.dp),
                            color = MaterialTheme.colorScheme.error,
                            modifier = Modifier.size(36.dp)
                        ) {
                            Box(contentAlignment = Alignment.Center) {
                                Icon(
                                    imageVector = Icons.Default.Stop,
                                    contentDescription = "إيقاف الرد",
                                    tint = MaterialTheme.colorScheme.onError,
                                    modifier = Modifier.size(18.dp)
                                )
                            }
                        }
                    } else {
                        val canSend = inputText.isNotBlank() || pendingAttachment != null
                        Surface(
                            onClick = { if (canSend) sendTextNow() },
                            shape = RoundedCornerShape(8.dp),
                            color = if (canSend) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant,
                            modifier = Modifier.size(36.dp)
                        ) {
                            Box(contentAlignment = Alignment.Center) {
                                Icon(
                                    imageVector = Icons.Default.ArrowUpward,
                                    contentDescription = "إرسال",
                                    tint = if (canSend) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant,
                                    modifier = Modifier.size(18.dp)
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}
