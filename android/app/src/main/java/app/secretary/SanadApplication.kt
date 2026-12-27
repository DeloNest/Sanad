package app.secretary

import android.app.Application
import android.content.Context
import android.os.Build
import android.util.Log
import java.io.File
import java.io.PrintWriter
import java.io.StringWriter
import java.time.Instant

/**
 * نقطة تهيئة التطبيق الموحّدة مع مسجّل أعطال آمن لتسهيل التشخيص ومنع الأعطال الصامتة.
 */
class SanadApplication : Application() {

    companion object {
        private const val CRASH_FILE = "last_crash.txt"

        fun readLastCrash(context: Context): String? {
            return runCatching {
                val f = File(context.applicationContext.filesDir, CRASH_FILE)
                if (f.isFile && f.length() > 0L) f.readText(Charsets.UTF_8) else null
            }.getOrNull()
        }

        fun clearLastCrash(context: Context) {
            runCatching {
                File(context.applicationContext.filesDir, CRASH_FILE).delete()
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, throwable ->
            runCatching {
                val sw = StringWriter()
                throwable.printStackTrace(PrintWriter(sw))
                val report = buildString {
                    appendLine("Time: ${Instant.now()}")
                    appendLine("Device: ${Build.MANUFACTURER} ${Build.MODEL} (SDK ${Build.VERSION.SDK_INT})")
                    appendLine("Thread: ${thread.name}")
                    appendLine(sw.toString().take(6000))
                }
                File(filesDir, CRASH_FILE).writeText(report, Charsets.UTF_8)
                Log.e("SanadCrash", report)
            }
            previous?.uncaughtException(thread, throwable)
        }
    }
}
