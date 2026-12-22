package app.secretary.core.network

import android.content.Context
import android.util.Log
import app.secretary.core.security.AndroidKeystoreManager
import kotlinx.coroutines.runBlocking
import okhttp3.Authenticator
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.Route
import java.util.concurrent.TimeUnit

/**
 * مساعد تجديد رمز الوصول تلقائياً عند 401 أو انتهاء صلاحية JWT (15 دقيقة).
 */
object TokenRefreshHelper {
    private const val TAG = "TokenRefreshHelper"
    private val refreshLock = Any()

    fun refreshAccessTokenBlocking(context: Context): String? {
        synchronized(refreshLock) {
            val serverUrl = SessionManager.getServerUrl(context).trimEnd('/')
            val deviceId = SessionManager.getDeviceId(context)
            val refreshToken = SessionManager.getRefreshToken(context)
            if (serverUrl.isBlank() || deviceId.isNullOrBlank() || refreshToken.isNullOrBlank()) {
                return null
            }
            return try {
                val client = PairingClient(
                    serverBaseUrl = serverUrl,
                    keystoreManager = AndroidKeystoreManager()
                )
                val res = runBlocking { client.refreshTokens(deviceId, refreshToken) }
                res.getOrNull()?.let { session ->
                    SessionManager.saveSession(
                        context = context,
                        serverUrl = serverUrl,
                        deviceId = session.deviceId,
                        accessToken = session.accessToken,
                        refreshToken = session.refreshToken
                    )
                    Log.i(TAG, "Access token refreshed successfully")
                    session.accessToken
                }
            } catch (e: Exception) {
                Log.e(TAG, "Failed to refresh access token", e)
                null
            }
        }
    }

    fun createAuthenticatedClient(context: Context): OkHttpClient {
        val appCtx = context.applicationContext
        return OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .authenticator(object : Authenticator {
                override fun authenticate(route: Route?, response: Response): Request? {
                    if (responseCount(response) >= 2) return null
                    val freshToken = refreshAccessTokenBlocking(appCtx) ?: return null
                    return response.request.newBuilder()
                        .header("Authorization", "Bearer $freshToken")
                        .build()
                }
            })
            .build()
    }

    private fun responseCount(response: Response): Int {
        var count = 1
        var prior = response.priorResponse
        while (prior != null) {
            count++
            prior = prior.priorResponse
        }
        return count
    }
}
