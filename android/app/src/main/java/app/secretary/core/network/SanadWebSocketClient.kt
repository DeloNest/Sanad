package app.secretary.core.network

import android.os.Handler
import android.os.Looper
import android.util.Log
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.UUID
import java.util.concurrent.TimeUnit

enum class ConnectionStatus {
    DISCONNECTED,
    CONNECTING,
    CONNECTED
}

data class ActionRecipient(
    val name: String,
    val phone: String? = null
)

data class ThreadMessage(
    val who: String,
    val text: String,
    val ts: String
)

data class ActionPreview(
    val title: String,
    val app: String,
    val recipient: ActionRecipient?,
    val threadContext: List<ThreadMessage>,
    val draftText: String,
    val warnings: List<String>
)

sealed interface ServerWsEvent {
    data class Welcome(val missedCount: Int) : ServerWsEvent
    data class Pong(val serverTime: String) : ServerWsEvent
    data class AssistantDelta(val taskId: String?, val delta: String) : ServerWsEvent
    data class AssistantMessage(val text: String, val ttsOk: Boolean, val conversationId: String? = null, val messageId: String? = null) : ServerWsEvent
    data class MessageAck(val conversationId: String?, val clientMsgId: String?, val taskId: String?) : ServerWsEvent
    data class AgentStatus(val stage: String, val tool: String?) : ServerWsEvent
    data class ActionRequest(
        val actionId: String,
        val version: Int,
        val kind: String,
        val executor: String,
        val riskTier: Int,
        val argsHash: String,
        val expiresAt: String,
        val requiresBiometric: Boolean,
        val preview: ActionPreview
    ) : ServerWsEvent
    data class ActionUpdate(
        val actionId: String,
        val version: Int,
        val status: String,
        val detail: String?
    ) : ServerWsEvent
    data class ExecCommand(
        val actionId: String,
        val version: Int,
        val kind: String,
        val args: JSONObject
    ) : ServerWsEvent
    data class Error(val code: String, val message: String) : ServerWsEvent
    data class BriefingReady(
        val briefingId: String,
        val kind: String,
        val title: String,
        val renderedText: String
    ) : ServerWsEvent
    data class ReminderAlert(
        val jobId: String,
        val title: String,
        val notes: String?,
        val dueTime: String
    ) : ServerWsEvent
}

class SanadWebSocketClient(
    val serverUrl: String,
    initialToken: String,
    private val onTokenRefresh: (() -> String?)? = null,
    private val onDeviceRevoked: (() -> Unit)? = null,
    private val okHttpClient: OkHttpClient = OkHttpClient.Builder()
        .pingInterval(25, TimeUnit.SECONDS)
        .build()
) {
    @Volatile
    var token: String = initialToken
        private set
    companion object {
        private const val TAG = "SanadWebSocket"
    }

    private var webSocket: WebSocket? = null
    private var pingJob: Job? = null
    private var reconnectJob: Job? = null
    private var manualDisconnect = false
    private var reconnectAttempt = 0
    private var lastSeq: Long = 0
    private val coroutineScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val _connectionStatus = MutableStateFlow(ConnectionStatus.DISCONNECTED)
    val connectionStatus: StateFlow<ConnectionStatus> = _connectionStatus.asStateFlow()

    private val _events = MutableSharedFlow<ServerWsEvent>(extraBufferCapacity = 64)
    val events: SharedFlow<ServerWsEvent> = _events.asSharedFlow()

    fun connect() {
        if (_connectionStatus.value == ConnectionStatus.CONNECTED || _connectionStatus.value == ConnectionStatus.CONNECTING) return
        manualDisconnect = false
        reconnectJob?.cancel()
        _connectionStatus.value = ConnectionStatus.CONNECTING

        val cleanBase = serverUrl.trim().trimEnd('/')
        if (cleanBase.isBlank()) {
            _connectionStatus.value = ConnectionStatus.DISCONNECTED
            return
        }

        val wsBase = if (cleanBase.startsWith("https://")) {
            cleanBase.replaceFirst("https://", "wss://")
        } else if (cleanBase.startsWith("http://")) {
            cleanBase.replaceFirst("http://", "ws://")
        } else {
            "ws://$cleanBase"
        }

        coroutineScope.launch {
            val wsUrl = resolveWebSocketUrl(cleanBase, wsBase)
            if (manualDisconnect) {
                _connectionStatus.value = ConnectionStatus.DISCONNECTED
                return@launch
            }
            val request = try {
                Request.Builder().url(wsUrl).build()
            } catch (e: Exception) {
                Log.e(TAG, "Invalid WebSocket URL: $wsUrl", e)
                _connectionStatus.value = ConnectionStatus.DISCONNECTED
                return@launch
            }
            webSocket = okHttpClient.newWebSocket(request, createWebSocketListener())
        }
    }

    private fun resolveWebSocketUrl(httpBase: String, wsBase: String): String {
        val baseUrl = if (httpBase.startsWith("http://") || httpBase.startsWith("https://")) httpBase else "http://$httpBase"
        val ticket = fetchWsTicket(baseUrl)
        return if (!ticket.isNullOrBlank()) {
            "$wsBase/v1/ws?ticket=$ticket"
        } else {
            "$wsBase/v1/ws?token=$token"
        }
    }

    private fun fetchWsTicket(httpBase: String): String? {
        return try {
            val req = Request.Builder()
                .url("$httpBase/v1/auth/ws-ticket")
                .header("Authorization", "Bearer $token")
                .post("{}".toRequestBody("application/json".toMediaType()))
                .build()
            okHttpClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return null
                val body = resp.body?.string() ?: return null
                JSONObject(body).optString("ticket").takeIf { it.isNotBlank() }
            }
        } catch (e: Exception) {
            Log.w(TAG, "WS ticket unavailable, falling back to token query param: ${e.message}")
            null
        }
    }

    private fun createWebSocketListener(): WebSocketListener = object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                Log.i(TAG, "WebSocket connected successfully")
                reconnectAttempt = 0
                _connectionStatus.value = ConnectionStatus.CONNECTED
                sendHello()
                startPingTimer()
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                try {
                    handleIncomingMessage(JSONObject(text))
                } catch (e: Exception) {
                    Log.e(TAG, "Error parsing message: $text", e)
                }
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                Log.w(TAG, "WebSocket closing code=$code reason=$reason")
                _connectionStatus.value = ConnectionStatus.DISCONNECTED
                stopPingTimer()
                if (code == 4001 || reason.contains("revoked", ignoreCase = true)) {
                    manualDisconnect = true
                    onDeviceRevoked?.invoke()
                } else if (code == 1008) {
                    refreshAndReconnect()
                } else {
                    scheduleReconnect()
                }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                Log.i(TAG, "WebSocket closed code=$code")
                _connectionStatus.value = ConnectionStatus.DISCONNECTED
                stopPingTimer()
                if (code == 4001 || reason.contains("revoked", ignoreCase = true)) {
                    manualDisconnect = true
                    onDeviceRevoked?.invoke()
                } else if (code == 1008) {
                    refreshAndReconnect()
                } else {
                    scheduleReconnect()
                }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                Log.e(TAG, "WebSocket connection failed: ${t.message}", t)
                _connectionStatus.value = ConnectionStatus.DISCONNECTED
                stopPingTimer()
                if (response?.code == 401 || response?.code == 403) {
                    refreshAndReconnect()
                } else {
                    scheduleReconnect()
                }
            }
        }

    private fun refreshAndReconnect() {
        if (manualDisconnect) return
        coroutineScope.launch {
            val fresh = onTokenRefresh?.invoke()
            if (!fresh.isNullOrBlank()) {
                token = fresh
                reconnectAttempt = 0
                connect()
            } else {
                scheduleReconnect()
            }
        }
    }

    private fun scheduleReconnect() {
        if (manualDisconnect) return
        if (reconnectJob?.isActive == true) return
        reconnectAttempt++
        val delayMs = (1000L * (1L shl reconnectAttempt.coerceAtMost(5))).coerceAtMost(30_000L)
        reconnectJob = coroutineScope.launch {
            delay(delayMs)
            if (!manualDisconnect && _connectionStatus.value == ConnectionStatus.DISCONNECTED) {
                connect()
            }
        }
    }

    fun disconnect() {
        manualDisconnect = true
        reconnectJob?.cancel()
        reconnectJob = null
        stopPingTimer()
        webSocket?.close(1000, "User disconnected")
        webSocket = null
        _connectionStatus.value = ConnectionStatus.DISCONNECTED
    }

    private fun startPingTimer() {
        pingJob?.cancel()
        pingJob = coroutineScope.launch {
            while (isActive) {
                delay(25_000)
                sendEnvelope("ping", JSONObject())
            }
        }
    }

    private fun stopPingTimer() {
        pingJob?.cancel()
        pingJob = null
    }

    private fun sendHello() {
        val payload = JSONObject().apply {
            put("last_seq", lastSeq)
            put("app_version", "4.0.0")
            put("capabilities", JSONArray().apply {
                put("hitl_v1")
                put("chat_v1")
                put("stream_v1")
            })
        }
        sendEnvelope("hello", payload)
    }

    fun sendUserMessage(
        text: String,
        clientMsgId: String = UUID.randomUUID().toString(),
        attachments: List<JSONObject> = emptyList(),
        conversationId: String? = null
    ): Boolean {
        val payload = JSONObject().apply {
            put("client_msg_id", clientMsgId)
            put("text", text)
            if (!conversationId.isNullOrBlank()) put("conversation_id", conversationId)
            if (attachments.isNotEmpty()) {
                val arr = JSONArray()
                attachments.forEach { arr.put(it) }
                put("attachments", arr)
            }
        }
        return sendEnvelope("user_message", payload)
    }

    fun sendCancel(taskId: String? = null): Boolean {
        val payload = JSONObject().apply {
            if (!taskId.isNullOrBlank()) put("task_id", taskId)
        }
        return sendEnvelope("cancel", payload)
    }

    fun sendActionDecision(
        actionId: String,
        version: Int,
        argsHash: String,
        decision: String,
        editedText: String? = null,
        biometricOk: Boolean = false
    ) {
        val payload = JSONObject().apply {
            put("action_id", actionId)
            put("version", version)
            put("args_hash", argsHash)
            put("decision", decision)
            if (editedText != null) {
                put("edited_text", editedText)
            }
            put("biometric_ok", biometricOk)
        }
        sendEnvelope("action_decision", payload)
    }

    fun sendDeviceExecResult(
        actionId: String,
        version: Int,
        status: String,
        detail: String? = null,
        fallbackUsed: Boolean = false
    ) {
        val payload = JSONObject().apply {
            put("action_id", actionId)
            put("version", version)
            put("status", status)
            if (detail != null) {
                put("detail", detail)
            }
            put("fallback_used", fallbackUsed)
        }
        sendEnvelope("device_exec_result", payload)
    }

    private fun sendAck(seq: Long) {
        val payload = JSONObject().apply {
            put("seq", seq)
        }
        sendEnvelope("ack", payload)
    }

    private fun sendEnvelope(type: String, payload: JSONObject): Boolean {
        return try {
            val envelope = JSONObject().apply {
                put("v", 1)
                put("type", type)
                put("id", UUID.randomUUID().toString())
                put("ts", java.time.Instant.now().toString())
                put("payload", payload)
            }
            webSocket?.send(envelope.toString()) ?: false
        } catch (e: Exception) {
            Log.e(TAG, "Failed to send WS envelope $type", e)
            false
        }
    }

    private fun handleIncomingMessage(json: JSONObject) {
        val type = json.optString("type", "")
        val seq = if (json.has("seq") && !json.isNull("seq")) {
            runCatching { json.getLong("seq") }.getOrNull()
        } else null
        val payload = json.optJSONObject("payload") ?: JSONObject()

        if (seq != null) {
            if (seq > lastSeq) {
                lastSeq = seq
            }
            sendAck(seq)
        }

        coroutineScope.launch {
            runCatching {
                when (type) {
                    "welcome" -> {
                        val missed = payload.optInt("missed_count", 0)
                        _events.emit(ServerWsEvent.Welcome(missed))
                    }
                    "pong" -> {
                        val serverTime = payload.optString("server_time")
                        _events.emit(ServerWsEvent.Pong(serverTime))
                    }
                    "assistant_delta" -> {
                        val delta = payload.optString("delta", "")
                        if (delta.isNotEmpty()) {
                            _events.emit(
                                ServerWsEvent.AssistantDelta(
                                    payload.optString("task_id").ifBlank { null },
                                    delta
                                )
                            )
                        }
                    }
                    "assistant_message" -> {
                        val text = payload.optString("text", "")
                        val ttsOk = payload.optBoolean("tts_ok", true)
                        _events.emit(
                            ServerWsEvent.AssistantMessage(
                                text,
                                ttsOk,
                                payload.optString("conversation_id").ifBlank { null },
                                payload.optString("message_id").ifBlank { null }
                            )
                        )
                    }
                    "message_ack" -> {
                        _events.emit(
                            ServerWsEvent.MessageAck(
                                payload.optString("conversation_id").ifBlank { null },
                                payload.optString("client_msg_id").ifBlank { null },
                                payload.optString("task_id").ifBlank { null }
                            )
                        )
                    }
                    "agent_status" -> {
                        _events.emit(
                            ServerWsEvent.AgentStatus(
                                payload.optString("stage", ""),
                                payload.optString("tool").ifBlank { null }
                            )
                        )
                    }
                    "action_request" -> {
                        val actionId = payload.optString("action_id", "")
                        if (actionId.isBlank()) return@runCatching
                        val version = payload.optInt("version", 1)
                        val kind = payload.optString("kind", "")
                        val executor = payload.optString("executor", "server")
                        val riskTier = payload.optInt("risk_tier", 2)
                        val argsHash = payload.optString("args_hash", "")
                        val expiresAt = payload.optString("expires_at", "")
                        val requiresBiometric = payload.optBoolean("requires_biometric", false)

                        val previewJson = payload.optJSONObject("preview") ?: JSONObject()
                        val title = previewJson.optString("title", "طلب اعتماد")
                        val app = previewJson.optString("app", "app.secretary")
                        val draftText = previewJson.optString("draft_text", "")

                        val recipientJson = previewJson.optJSONObject("recipient")
                        val recipient = if (recipientJson != null) {
                            ActionRecipient(
                                name = recipientJson.optString("name", "غير محدد"),
                                phone = recipientJson.optString("phone").ifBlank { null }
                            )
                        } else null

                        val warningsJson = previewJson.optJSONArray("warnings") ?: JSONArray()
                        val warnings = mutableListOf<String>()
                        for (i in 0 until warningsJson.length()) {
                            warnings.add(warningsJson.optString(i, ""))
                        }

                        val threadJson = previewJson.optJSONArray("thread_context") ?: JSONArray()
                        val threadContext = mutableListOf<ThreadMessage>()
                        for (i in 0 until threadJson.length()) {
                            val item = threadJson.optJSONObject(i) ?: continue
                            threadContext.add(
                                ThreadMessage(
                                    who = item.optString("who", ""),
                                    text = item.optString("text", ""),
                                    ts = item.optString("ts", "")
                                )
                            )
                        }

                        val preview = ActionPreview(
                            title = title,
                            app = app,
                            recipient = recipient,
                            threadContext = threadContext,
                            draftText = draftText,
                            warnings = warnings
                        )

                        _events.emit(
                            ServerWsEvent.ActionRequest(
                                actionId = actionId,
                                version = version,
                                kind = kind,
                                executor = executor,
                                riskTier = riskTier,
                                argsHash = argsHash,
                                expiresAt = expiresAt,
                                requiresBiometric = requiresBiometric,
                                preview = preview
                            )
                        )
                    }
                    "action_update" -> {
                        val actionId = payload.optString("action_id", "")
                        if (actionId.isBlank()) return@runCatching
                        val version = payload.optInt("version", 1)
                        val status = payload.optString("status", "")
                        val detail = payload.optString("detail").ifBlank { null }
                        _events.emit(ServerWsEvent.ActionUpdate(actionId, version, status, detail))
                    }
                    "exec_command" -> {
                        val actionId = payload.optString("action_id", "")
                        if (actionId.isBlank()) return@runCatching
                        val version = payload.optInt("version", 1)
                        val kind = payload.optString("kind", "")
                        val args = payload.optJSONObject("args") ?: JSONObject()
                        _events.emit(ServerWsEvent.ExecCommand(actionId, version, kind, args))
                    }
                    "error" -> {
                        val code = payload.optString("code", "UNKNOWN_ERROR")
                        val message = payload.optString("message", "حدث خطأ غير متوقع")
                        _events.emit(ServerWsEvent.Error(code, message))
                    }
                    "briefing_ready" -> {
                        val briefingId = payload.optString("id", UUID.randomUUID().toString())
                        val kind = payload.optString("kind", "morning")
                        val renderedText = payload.optString("rendered_text", "")
                        val title = if (kind == "morning") "الإيجاز الصباحي" else "ملخص المساء"
                        _events.emit(ServerWsEvent.BriefingReady(briefingId, kind, title, renderedText))
                    }
                    "reminder_alert" -> {
                        val jobId = payload.optString("job_id", "")
                        val title = payload.optString("title", "تذكير")
                        val notes = payload.optString("notes").ifBlank { null }
                        val dueTime = payload.optString("due_time", "")
                        _events.emit(ServerWsEvent.ReminderAlert(jobId, title, notes, dueTime))
                    }
                }
            }.onFailure { err ->
                Log.e(TAG, "Error handling WS event '$type'", err)
            }
        }
    }
}
