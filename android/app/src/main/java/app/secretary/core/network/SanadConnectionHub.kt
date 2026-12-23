package app.secretary.core.network

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * مركز اتصال WebSocket موحّد (Singleton) لمنع فتح اتصالين متنافسين بين الواجهة والخدمة الخلفية.
 */
object SanadConnectionHub {
    private val lock = Any()
    private var currentClient: SanadWebSocketClient? = null
    private var currentServerUrl: String? = null

    private val _activeClient = MutableStateFlow<SanadWebSocketClient?>(null)
    val activeClient: StateFlow<SanadWebSocketClient?> = _activeClient.asStateFlow()

    fun getOrConnect(
        context: Context,
        onDeviceRevoked: (() -> Unit)? = null
    ): SanadWebSocketClient? {
        synchronized(lock) {
            val appCtx = context.applicationContext
            val serverUrl = SessionManager.getServerUrl(appCtx).trimEnd('/')
            val token = SessionManager.getAccessToken(appCtx)
            if (serverUrl.isBlank() || token.isNullOrBlank()) {
                return null
            }

            val existing = currentClient
            if (existing != null && currentServerUrl == serverUrl) {
                if (existing.connectionStatus.value == ConnectionStatus.DISCONNECTED) {
                    existing.connect()
                }
                return existing
            }

            existing?.disconnect()
            val client = SanadWebSocketClient(
                serverUrl = serverUrl,
                initialToken = token,
                onTokenRefresh = { TokenRefreshHelper.refreshAccessTokenBlocking(appCtx) },
                onDeviceRevoked = {
                    disconnectAndClear(appCtx)
                    onDeviceRevoked?.invoke()
                }
            )
            currentClient = client
            currentServerUrl = serverUrl
            _activeClient.value = client
            client.connect()
            return client
        }
    }

    fun disconnectAndClear(context: Context? = null) {
        synchronized(lock) {
            currentClient?.disconnect()
            currentClient = null
            currentServerUrl = null
            _activeClient.value = null
            if (context != null) {
                SessionManager.clearSession(context.applicationContext)
            }
        }
    }
}
