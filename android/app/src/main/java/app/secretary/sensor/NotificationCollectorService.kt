package app.secretary.sensor

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import app.secretary.core.network.SanadConnectionHub
import app.secretary.core.network.ServerWsEvent
import app.secretary.core.network.SessionManager
import app.secretary.core.network.TokenRefreshHelper
import app.secretary.gateway.RemoteInputGateway
import app.secretary.outbox.OutboxDbHelper
import app.secretary.outbox.OutboxSyncWorker
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

class NotificationCollectorService : NotificationListenerService() {

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var bgCollectJob: kotlinx.coroutines.Job? = null
    private val directHttpClient by lazy { TokenRefreshHelper.createAuthenticatedClient(applicationContext) }
    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    companion object {
        private const val TAG = "NotificationCollector"

        private val IGNORED_PACKAGES = setOf(
            "app.secretary",
            "android",
            "com.android.systemui"
        )
    }

    override fun onListenerConnected() {
        super.onListenerConnected()
        // فهرسة ورفع جميع الإشعارات النشطة فوراً عند اتصال الخدمة لضمان عدم فوات أي رسالة حية
        serviceScope.launch {
            try {
                activeNotifications?.forEach { sbn ->
                    processStatusBarNotification(sbn)
                }
            } catch (e: Exception) {
                Log.w(TAG, "Failed to sync active notifications on connect", e)
            }
            startBackgroundExecChannel()
        }
    }

    private fun startBackgroundExecChannel() {
        val client = SanadConnectionHub.getOrConnect(applicationContext) ?: return
        bgCollectJob?.cancel()
        bgCollectJob = serviceScope.launch {
            client.events.collect { event ->
                if (event is ServerWsEvent.ExecCommand) {
                    if (event.kind == "send_notification_reply" || event.kind == "propose_reply" || event.kind == "send_reply") {
                        val text = event.args.optString("text", "").ifBlank { event.args.optString("draft_text", "") }
                        val key = event.args.optString("thread_key", "")
                        val pkg = event.args.optString("app_package", "")
                        val sender = event.args.optString("sender_name", "")
                        val ok = RemoteInputGateway.sendReply(applicationContext, key, text, pkg, sender)
                        client.sendDeviceExecResult(
                            actionId = event.actionId,
                            version = event.version,
                            status = if (ok) "SENT_VERIFIED" else "FAILED",
                            detail = if (ok) "Dispatched via RemoteInput" else "انتهت صلاحية إشعار الرد في شريط النظام؛ جرّب الرد عبر متصفح سند الدائم."
                        )
                    }
                }
            }
        }
    }

    override fun onListenerDisconnected() {
        super.onListenerDisconnected()
        bgCollectJob?.cancel()
        bgCollectJob = null
    }

    override fun onNotificationRemoved(sbn: StatusBarNotification?) {
        super.onNotificationRemoved(sbn)
        if (sbn == null) return
        RemoteInputGateway.removeAction(sbn.key)
    }

    private fun registerReplyActionIfAny(sbn: StatusBarNotification, senderTitle: String = ""): Boolean {
        val notification = sbn.notification ?: return false
        val actions = notification.actions ?: return false
        for (action in actions) {
            if (action.remoteInputs != null && action.remoteInputs.isNotEmpty()) {
                RemoteInputGateway.registerAction(sbn.key, action, sbn.packageName, senderTitle)
                return true
            }
        }
        return false
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        super.onNotificationPosted(sbn)
        if (sbn == null) return
        processStatusBarNotification(sbn)
    }

    private fun processStatusBarNotification(sbn: StatusBarNotification) {
        val pkg = sbn.packageName
        if (IGNORED_PACKAGES.contains(pkg)) return

        val notification = sbn.notification ?: return
        // استبعاد إشعارات الملخص الجماعي والإشعارات المستمرة (مثل مشغل الموسيقى والـ VPN)
        if ((notification.flags and Notification.FLAG_GROUP_SUMMARY) != 0) return
        if ((notification.flags and Notification.FLAG_ONGOING_EVENT) != 0) return

        val extras = notification.extras ?: return
        var title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.trim() ?: ""
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString()?.trim() ?: ""
        val bigText = extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString()?.trim()
        val conversationTitle = extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)?.toString()?.trim()
        val isGroup = extras.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION, false)

        // استخراج أحدث رسالة حقيقية من MessagingStyle (مهم لواتساب وتيليجرام عند تجميع عدة رسائل)
        var messagingContent: String? = null
        try {
            val msgs = extras.getParcelableArray(Notification.EXTRA_MESSAGES)
            if (!msgs.isNullOrEmpty()) {
                val lastBundle = msgs.last() as? android.os.Bundle
                val msgText = lastBundle?.getCharSequence("text")?.toString()?.trim()
                val msgSender = lastBundle?.getCharSequence("sender")?.toString()?.trim()
                if (!msgText.isNullOrEmpty()) {
                    messagingContent = msgText
                }
                if (title.isBlank() && !msgSender.isNullOrBlank()) {
                    title = msgSender
                }
            }
        } catch (_: Throwable) {}

        val content = when {
            !messagingContent.isNullOrEmpty() -> messagingContent
            !bigText.isNullOrEmpty() -> bigText
            else -> text
        }
        if (content.isEmpty() && title.isEmpty()) return

        // استخدام sbn.key الفريد لمنع اختلاط المحادثات عند اشتراكها في نفس id مع tag مختلف
        val threadKey = sbn.key
        val replyCapable = registerReplyActionIfAny(sbn, title)

        val df = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.US)
        df.timeZone = TimeZone.getTimeZone("UTC")
        val occurredAt = df.format(Date(sbn.postTime))
        val externalId = "$pkg:${sbn.id}:${sbn.postTime}"

        val payload = JSONObject().apply {
            put("source", "notification")
            put("external_id", externalId)
            put("thread_key", threadKey)
            put("app_package", pkg)
            put("sender_name", title)
            put("is_group", isGroup)
            if (!conversationTitle.isNullOrEmpty()) {
                put("context_title", conversationTitle)
            }
            put("content", content)
            put("reply_capable", replyCapable)
            put("occurred_at", occurredAt)
        }

        // إرسال حي وفوري للخادم (< 200ms) بدل انتظار WorkManager، مع Fallback إلى Outbox عند انقطاع الشبكة
        serviceScope.launch {
            val sentImmediately = sendEventImmediately(payload)
            if (!sentImmediately) {
                try {
                    val db = OutboxDbHelper.getInstance(applicationContext)
                    val rowId = db.enqueueEvent("notification", externalId, payload)
                    if (rowId != -1L) {
                        Log.d(TAG, "Queued notification fallback in outbox from $pkg")
                        OutboxSyncWorker.enqueueImmediateSync(applicationContext)
                    }
                } catch (e: Exception) {
                    Log.e(TAG, "Failed to enqueue notification event", e)
                }
            }
        }
    }

    private fun sendEventImmediately(eventPayload: JSONObject): Boolean {
        val serverUrl = SessionManager.getServerUrl(applicationContext).trimEnd('/')
        val token = SessionManager.getAccessToken(applicationContext)
        if (serverUrl.isBlank() || token.isNullOrBlank()) return false
        return try {
            val arr = JSONArray().apply { put(eventPayload) }
            val req = Request.Builder()
                .url("$serverUrl/v1/ingest/events")
                .header("Authorization", "Bearer $token")
                .post(arr.toString().toRequestBody(jsonMediaType))
                .build()
            directHttpClient.newCall(req).execute().use { resp ->
                if (resp.isSuccessful) {
                    Log.i(TAG, "Real-time notification delivered immediately to host")
                    true
                } else {
                    Log.w(TAG, "Immediate ingest failed (${resp.code}), falling back to outbox")
                    false
                }
            }
        } catch (e: Exception) {
            Log.w(TAG, "Immediate ingest network error, falling back to outbox: ${e.message}")
            false
        }
    }
}
