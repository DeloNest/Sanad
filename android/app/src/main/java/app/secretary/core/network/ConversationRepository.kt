package app.secretary.core.network

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class ConversationSummary(
    val id: String,
    val title: String,
    val category: String?,
    val pinned: Boolean,
    val archived: Boolean,
    val updatedAt: String,
    val messageCount: Int
)

data class StoredMessage(
    val id: String,
    val role: String,
    val content: String,
    val createdAt: String
)

/**
 * Server-backed conversation sessions. The server is the source of truth; the
 * active conversation id is persisted locally so the app reopens where the user left off.
 */
object ConversationStore {
    private const val PREFS = "sanad_conversations"
    private const val KEY_ACTIVE = "active_conversation_id"

    private val _activeId = MutableStateFlow<String?>(null)
    val activeId: StateFlow<String?> = _activeId.asStateFlow()

    /** Incremented whenever the list should be reloaded (new message, rename, delete...). */
    private val _revision = MutableStateFlow(0)
    val revision: StateFlow<Int> = _revision.asStateFlow()

    private var loaded = false

    fun init(context: Context) {
        if (loaded) return
        loaded = true
        _activeId.value = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(KEY_ACTIVE, null)
    }

    fun setActive(context: Context, id: String?) {
        _activeId.value = id
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .apply { if (id == null) remove(KEY_ACTIVE) else putString(KEY_ACTIVE, id) }
            .apply()
    }

    fun bump() {
        _revision.value = _revision.value + 1
    }
}

class ConversationRepository(private val serverUrl: String, private val tokenProvider: () -> String) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .build()
    private val json = "application/json; charset=utf-8".toMediaType()
    private val base get() = serverUrl.trimEnd('/') + "/v1/conversations"

    private fun request(url: String) = Request.Builder()
        .url(url)
        .addHeader("Authorization", "Bearer ${tokenProvider()}")
        .addHeader("Accept", "application/json")

    private fun execute(req: Request): String {
        client.newCall(req).execute().use { resp ->
            val body = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                val detail = runCatching { JSONObject(body).optString("detail") }.getOrNull()
                throw IllegalStateException(
                    when (resp.code) {
                        401 -> "انتهت الجلسة، أعد الاتصال بالخادم"
                        404 -> "المحادثة غير موجودة"
                        else -> detail?.takeIf { it.isNotBlank() } ?: "خطأ من الخادم (${resp.code})"
                    }
                )
            }
            return body
        }
    }

    suspend fun list(query: String? = null, category: String? = null, archived: Boolean = false): Result<List<ConversationSummary>> =
        withContext(Dispatchers.IO) {
            runCatching {
                val url = base.toHttpUrl().newBuilder().apply {
                    if (!query.isNullOrBlank()) addQueryParameter("q", query.trim())
                    if (!category.isNullOrBlank()) addQueryParameter("category", category)
                    if (archived) addQueryParameter("archived", "true")
                }.build().toString()
                val arr = JSONArray(execute(request(url).get().build()))
                (0 until arr.length()).map { i ->
                    val o = arr.getJSONObject(i)
                    ConversationSummary(
                        id = o.getString("id"),
                        title = o.optString("title", "محادثة"),
                        category = o.optString("category").takeIf { !o.isNull("category") && it.isNotBlank() },
                        pinned = o.optBoolean("pinned"),
                        archived = o.optBoolean("archived"),
                        updatedAt = o.optString("updated_at"),
                        messageCount = o.optInt("message_count")
                    )
                }
            }
        }

    suspend fun categories(): Result<List<String>> = withContext(Dispatchers.IO) {
        runCatching {
            val arr = JSONArray(execute(request("$base/categories").get().build()))
            (0 until arr.length()).map { arr.getJSONObject(it).getString("name") }
        }
    }

    suspend fun messages(id: String): Result<List<StoredMessage>> = withContext(Dispatchers.IO) {
        runCatching {
            val arr = JSONArray(execute(request("$base/$id/messages").get().build()))
            (0 until arr.length()).map { i ->
                val o = arr.getJSONObject(i)
                StoredMessage(o.getString("id"), o.getString("role"), o.optString("content"), o.optString("created_at"))
            }
        }
    }

    suspend fun update(id: String, body: JSONObject): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            execute(request("$base/$id").patch(body.toString().toRequestBody(json)).build())
            Unit
        }
    }

    suspend fun rename(id: String, title: String) = update(id, JSONObject().put("title", title))
    suspend fun setCategory(id: String, category: String?) = update(
        id,
        if (category.isNullOrBlank()) JSONObject().put("clear_category", true) else JSONObject().put("category", category)
    )
    suspend fun setPinned(id: String, pinned: Boolean) = update(id, JSONObject().put("pinned", pinned))
    suspend fun setArchived(id: String, archived: Boolean) = update(id, JSONObject().put("archived", archived))

    suspend fun delete(id: String): Result<Unit> = withContext(Dispatchers.IO) {
        runCatching {
            execute(request("$base/$id").delete().build())
            Unit
        }
    }
}
