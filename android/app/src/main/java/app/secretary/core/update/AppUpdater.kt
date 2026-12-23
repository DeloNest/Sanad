package app.secretary.core.update

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.TimeUnit

data class AppUpdateInfo(
    val currentVersion: String,
    val latestVersion: String,
    val updateAvailable: Boolean,
    val apkDownloadUrl: String?,
    val releaseUrl: String
)

/**
 * نظام التحديث التلقائي المدمج داخل تطبيق سند (بدون الحاجة لـ Obtainium).
 * يفحص GitHub Releases لـ DeloNest/Sanad ويحمّل Sanad.apk ويثبّته مباشرة عبر FileProvider.
 */
object AppUpdater {
    private const val GITHUB_LATEST_API = "https://api.github.com/repos/DeloNest/Sanad/releases/latest"
    private const val GITHUB_RELEASES_URL = "https://github.com/DeloNest/Sanad/releases/latest"

    private val httpClient = OkHttpClient.Builder()
        .connectTimeout(12, TimeUnit.SECONDS)
        .readTimeout(45, TimeUnit.SECONDS)
        .followRedirects(true)
        .build()

    fun getCurrentVersion(context: Context): String {
        return try {
            val info = context.packageManager.getPackageInfo(context.packageName, 0)
            info.versionName ?: "2.5.0"
        } catch (_: Exception) {
            "2.5.0"
        }
    }

    private fun isNewer(latest: String, current: String): Boolean {
        val lParts = latest.removePrefix("v").split(".").map { it.toIntOrNull() ?: 0 }
        val cParts = current.removePrefix("v").split(".").map { it.toIntOrNull() ?: 0 }
        val maxLen = maxOf(lParts.size, cParts.size)
        for (i in 0 until maxLen) {
            val lv = lParts.getOrElse(i) { 0 }
            val cv = cParts.getOrElse(i) { 0 }
            if (lv != cv) return lv > cv
        }
        return false
    }

    suspend fun checkForUpdate(context: Context): Result<AppUpdateInfo> = withContext(Dispatchers.IO) {
        try {
            val current = getCurrentVersion(context)
            val req = Request.Builder()
                .url(GITHUB_LATEST_API)
                .header("Accept", "application/vnd.github+json")
                .header("User-Agent", "Sanad-Android/$current")
                .build()

            httpClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) {
                    return@withContext Result.failure(Exception("HTTP ${resp.code}"))
                }
                val json = JSONObject(resp.body?.string() ?: "{}")
                val tag = json.optString("tag_name", "").removePrefix("v").trim()
                val htmlUrl = json.optString("html_url", GITHUB_RELEASES_URL)
                val assets = json.optJSONArray("assets")
                var apkUrl: String? = null
                if (assets != null) {
                    for (i in 0 until assets.length()) {
                        val a = assets.getJSONObject(i)
                        val name = a.optString("name", "")
                        if (name.equals("Sanad.apk", ignoreCase = true) || name.endsWith(".apk", ignoreCase = true)) {
                            apkUrl = a.optString("browser_download_url", "")
                            if (name.equals("Sanad.apk", ignoreCase = true)) break
                        }
                    }
                }
                Result.success(
                    AppUpdateInfo(
                        currentVersion = current,
                        latestVersion = tag.ifBlank { current },
                        updateAvailable = tag.isNotBlank() && isNewer(tag, current) && !apkUrl.isNullOrBlank(),
                        apkDownloadUrl = apkUrl,
                        releaseUrl = htmlUrl
                    )
                )
            }
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    suspend fun downloadAndInstall(
        context: Context,
        apkUrl: String,
        onProgress: (Int) -> Unit
    ): Result<Unit> = withContext(Dispatchers.IO) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && !context.packageManager.canRequestPackageInstalls()) {
                withContext(Dispatchers.Main) {
                    val permIntent = Intent(
                        Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:${context.packageName}")
                    ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    context.startActivity(permIntent)
                }
                return@withContext Result.failure(Exception("يرجى تفعيل إذن «التثبيت من هذا المصدر» ثم الضغط على تحديث مرة أخرى"))
            }

            val updatesDir = File(context.cacheDir, "updates").apply { mkdirs() }
            val apkFile = File(updatesDir, "Sanad.apk")

            val req = Request.Builder().url(apkUrl).build()
            httpClient.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) {
                    return@withContext Result.failure(Exception("فشل تنزيل التحديث (${resp.code})"))
                }
                val body = resp.body ?: return@withContext Result.failure(Exception("ملف التحديث فارغ"))
                val total = body.contentLength()
                var downloaded = 0L

                body.byteStream().use { input ->
                    FileOutputStream(apkFile).use { output ->
                        val buffer = ByteArray(16 * 1024)
                        while (true) {
                            val read = input.read(buffer)
                            if (read == -1) break
                            output.write(buffer, 0, read)
                            downloaded += read
                            if (total > 0) {
                                val pct = ((downloaded * 100) / total).toInt().coerceIn(0, 100)
                                withContext(Dispatchers.Main) { onProgress(pct) }
                            }
                        }
                    }
                }
            }

            withContext(Dispatchers.Main) {
                onProgress(100)
                val contentUri = FileProvider.getUriForFile(
                    context,
                    "${context.packageName}.fileprovider",
                    apkFile
                )
                val installIntent = Intent(Intent.ACTION_VIEW).apply {
                    setDataAndType(contentUri, "application/vnd.android.package-archive")
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                context.startActivity(installIntent)
            }
            Result.success(Unit)
        } catch (e: Exception) {
            Result.failure(e)
        }
    }
}
