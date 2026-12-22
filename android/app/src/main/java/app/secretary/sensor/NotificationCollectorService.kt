package app.secretary.sensor

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import app.secretary.core.network.SanadWebSocketClient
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
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

class NotificationCollectorService : NotificationListenerService() {

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var bgWsClient: SanadWebSocketClient? = null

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
        // إعادة فهرسة الإشعارات النشطة لتمكين RemoteInput بعد إعادة تشغيل الخدمة
        serviceScope.launch {
            try {
                activeNotifications?.forEach { sbn ->
                    registerReplyActionIfAny(sbn)
                }
            } catch (e: Exception) {
                Log.w(TAG, "Failed to re-index active notifications", e)
            }
            startBackgroundExecChannel()
        }
    }

    private fun startBackgroundExecChannel() {
        val serverUrl = SessionManager.getServerUrl(applicationContext).trimEnd('/')
        val token = SessionManager.getAccessToken(applicationContext)
        if (serverUrl.isBlank() || token.isNullOrBlank()) return
        bgWsClient?.disconnect()
        val client = SanadWebSocketClient(
            serverUrl = serverUrl,
            initialToken = token,
            onTokenRefresh = { TokenRefreshHelper.refreshAccessTokenBlocking(applicationContext) }
        )
        bgWsClient = client
        client.connect()
        serviceScope.launch {
            client.events.collect { event ->
                if (event is ServerWsEvent.ExecCommand) {
                    if (event.kind == "send_notification_reply" || event.kind == "propose_reply" || event.kind == "send_reply") {
                        val text = event.args.optString("text", "").ifBlank { event.args.optString("draft_text", "") }
                        val key = event.args.optString("thread_key", "")
                        val ok = RemoteInputGateway.sendReply(applicationContext, key, text)
                        client.sendDeviceExecResult(
                            actionId = event.actionId,
                            version = event.version,
                            status = if (ok) "SENT_VERIFIED" else "FAILED",
                            detail = if (ok) "Dispatched via background RemoteInput" else "Action key not found"
                        )
                    }
                }
            }
        }
    }

    override fun onListenerDisconnected() {
        super.onListenerDisconnected()
        bgWsClient?.disconnect()
        bgWsClient = null
    }

    override fun onNotificationRemoved(sbn: StatusBarNotification?) {
        super.onNotificationRemoved(sbn)
        if (sbn == null) return
        RemoteInputGateway.removeAction(sbn.key)
    }

    private fun registerReplyActionIfAny(sbn: StatusBarNotification): Boolean {
        val notification = sbn.notification ?: return false
        val actions = notification.actions ?: return false
        for (action in actions) {
            if (action.remoteInputs != null && action.remoteInputs.isNotEmpty()) {
                RemoteInputGateway.registerAction(sbn.key, action)
                return true
            }
        }
        return false
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        super.onNotificationPosted(sbn)
        if (sbn == null) return

        val pkg = sbn.packageName
        if (IGNORED_PACKAGES.contains(pkg)) return

        val notification = sbn.notification ?: return
        // استبعاد إشعارات الملخص الجماعي والإشعارات المستمرة (مثل مشغل الموسيقى والـ VPN)
        if ((notification.flags and Notification.FLAG_GROUP_SUMMARY) != 0) return
        if ((notification.flags and Notification.FLAG_ONGOING_EVENT) != 0) return

        val extras = notification.extras ?: return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.trim() ?: ""
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString()?.trim() ?: ""
        val bigText = extras.getCharSequence(Notification.EXTRA_BIG_TEXT)?.toString()?.trim()
        val conversationTitle = extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)?.toString()?.trim()
        val isGroup = extras.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION, false)

        val content = if (!bigText.isNullOrEmpty()) bigText else text
        if (content.isEmpty() && title.isEmpty()) return

        // استخدام sbn.key الفريد لمنع اختلاط المحادثات عند اشتراكها في نفس id مع tag مختلف
        val threadKey = sbn.key
        val replyCapable = registerReplyActionIfAny(sbn)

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

        // كتابة SQLite في خيط خلفي IO (عدم حجب الـ Main Thread)
        serviceScope.launch {
            try {
                val db = OutboxDbHelper.getInstance(applicationContext)
                val rowId = db.enqueueEvent("notification", externalId, payload)
                if (rowId != -1L) {
                    Log.d(TAG, "Enqueued notification from $pkg")
                    OutboxSyncWorker.enqueueImmediateSync(applicationContext)
                }
            } catch (e: Exception) {
                Log.e(TAG, "Failed to enqueue notification event", e)
            }
        }
    }
}
