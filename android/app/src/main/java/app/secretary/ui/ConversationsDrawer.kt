package app.secretary.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.secretary.core.network.ConversationRepository
import app.secretary.core.network.ConversationStore
import app.secretary.core.network.ConversationSummary
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.time.Duration
import java.time.OffsetDateTime

private fun relativeTime(iso: String): String = runCatching {
    val t = OffsetDateTime.parse(iso)
    val d = Duration.between(t, OffsetDateTime.now())
    when {
        d.toMinutes() < 1 -> "الآن"
        d.toHours() < 1 -> "${d.toMinutes()} د"
        d.toDays() < 1 -> "${d.toHours()} س"
        d.toDays() < 7 -> "${d.toDays()} ي"
        else -> "${t.dayOfMonth}/${t.monthValue}"
    }
}.getOrDefault("")

private val SUGGESTED_CATEGORIES = listOf("عمل", "شخصي", "مشاريع", "سفر", "مالية", "دراسة")

@OptIn(ExperimentalFoundationApi::class, ExperimentalLayoutApi::class)
@Composable
fun ConversationsDrawerSection(
    repo: ConversationRepository,
    onOpen: (String?) -> Unit,
    modifier: Modifier = Modifier
) {
    val scope = rememberCoroutineScope()
    val activeId by ConversationStore.activeId.collectAsState()
    val revision by ConversationStore.revision.collectAsState()

    var items by remember { mutableStateOf<List<ConversationSummary>>(emptyList()) }
    var categories by remember { mutableStateOf<List<String>>(emptyList()) }
    var query by remember { mutableStateOf("") }
    var category by remember { mutableStateOf<String?>(null) }
    var archived by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }

    var menuFor by remember { mutableStateOf<String?>(null) }
    var renameTarget by remember { mutableStateOf<ConversationSummary?>(null) }
    var categoryTarget by remember { mutableStateOf<ConversationSummary?>(null) }
    var deleteTarget by remember { mutableStateOf<ConversationSummary?>(null) }

    suspend fun reload() {
        repo.list(query, category, archived)
            .onSuccess { items = it; error = null }
            .onFailure { error = it.message ?: "تعذر تحميل المحادثات" }
        repo.categories().onSuccess { categories = it }
        loading = false
    }

    LaunchedEffect(query, category, archived, revision) {
        if (query.isNotEmpty()) delay(250)
        reload()
    }

    fun act(block: suspend () -> Result<Unit>) {
        scope.launch {
            block().onFailure { error = it.message }
            reload()
        }
    }

    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            placeholder = { Text("ابحث في المحادثات", style = MaterialTheme.typography.bodySmall) },
            leadingIcon = { Icon(Icons.Default.Search, contentDescription = null, modifier = Modifier.size(16.dp)) },
            singleLine = true,
            shape = RoundedCornerShape(8.dp),
            modifier = Modifier.fillMaxWidth()
        )

        Row(
            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            FilterChip(selected = category == null && !archived, onClick = { category = null; archived = false }, label = { Text("الكل") })
            categories.forEach { c ->
                FilterChip(selected = category == c, onClick = { category = c; archived = false }, label = { Text(c) })
            }
            FilterChip(selected = archived, onClick = { archived = true; category = null }, label = { Text("المؤرشفة") })
        }

        error?.let {
            Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
        }

        when {
            loading -> Box(Modifier.fillMaxWidth().padding(24.dp), contentAlignment = Alignment.Center) {
                CircularProgressIndicator(Modifier.size(22.dp), strokeWidth = 2.dp)
            }
            items.isEmpty() -> Text(
                text = when {
                    query.isNotBlank() -> "لا توجد نتائج مطابقة."
                    archived -> "لا توجد محادثات مؤرشفة."
                    else -> "لا توجد محادثات بعد. ستُحفظ محادثاتك هنا تلقائياً."
                },
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.padding(8.dp)
            )
            else -> LazyColumn(modifier = Modifier.weight(1f, fill = false), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                items(items, key = { it.id }) { c ->
                    val selected = c.id == activeId
                    Box {
                        Surface(
                            color = if (selected) MaterialTheme.colorScheme.surface else androidx.compose.ui.graphics.Color.Transparent,
                            shape = RoundedCornerShape(8.dp),
                            border = if (selected) BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant) else null,
                            modifier = Modifier
                                .fillMaxWidth()
                                .combinedClickable(onClick = { onOpen(c.id) }, onLongClick = { menuFor = c.id })
                        ) {
                            Row(
                                modifier = Modifier.padding(start = 12.dp, end = 4.dp, top = 8.dp, bottom = 8.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        if (c.pinned) {
                                            Icon(Icons.Default.PushPin, contentDescription = "مثبتة", modifier = Modifier.size(12.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
                                            Spacer(Modifier.width(4.dp))
                                        }
                                        Text(c.title, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    }
                                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                                        Text(relativeTime(c.updatedAt), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        c.category?.let {
                                            Surface(
                                                shape = RoundedCornerShape(6.dp),
                                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                                                color = MaterialTheme.colorScheme.surface
                                            ) {
                                                Text(it, style = MaterialTheme.typography.labelSmall, modifier = Modifier.padding(horizontal = 6.dp, vertical = 1.dp))
                                            }
                                        }
                                    }
                                }
                                IconButton(onClick = { menuFor = c.id }, modifier = Modifier.size(32.dp)) {
                                    Icon(Icons.Default.MoreVert, contentDescription = "خيارات المحادثة", modifier = Modifier.size(18.dp))
                                }
                            }
                        }
                        DropdownMenu(expanded = menuFor == c.id, onDismissRequest = { menuFor = null }) {
                            DropdownMenuItem(text = { Text("إعادة التسمية") }, onClick = { menuFor = null; renameTarget = c })
                            DropdownMenuItem(text = { Text("تعيين تصنيف") }, onClick = { menuFor = null; categoryTarget = c })
                            DropdownMenuItem(
                                text = { Text(if (c.pinned) "إلغاء التثبيت" else "تثبيت في الأعلى") },
                                onClick = { menuFor = null; act { repo.setPinned(c.id, !c.pinned) } }
                            )
                            DropdownMenuItem(
                                text = { Text(if (c.archived) "إلغاء الأرشفة" else "أرشفة") },
                                onClick = {
                                    menuFor = null
                                    if (!c.archived && c.id == activeId) onOpen(null)
                                    act { repo.setArchived(c.id, !c.archived) }
                                }
                            )
                            DropdownMenuItem(
                                text = { Text("حذف", color = MaterialTheme.colorScheme.error) },
                                onClick = { menuFor = null; deleteTarget = c }
                            )
                        }
                    }
                }
            }
        }
    }

    renameTarget?.let { target ->
        var value by remember(target.id) { mutableStateOf(target.title) }
        AlertDialog(
            onDismissRequest = { renameTarget = null },
            title = { Text("إعادة تسمية المحادثة") },
            text = {
                OutlinedTextField(value = value, onValueChange = { if (it.length <= 120) value = it }, singleLine = true, modifier = Modifier.fillMaxWidth())
            },
            confirmButton = {
                TextButton(enabled = value.isNotBlank(), onClick = {
                    renameTarget = null
                    act { repo.rename(target.id, value.trim()) }
                }) { Text("حفظ") }
            },
            dismissButton = { TextButton(onClick = { renameTarget = null }) { Text("إلغاء") } }
        )
    }

    categoryTarget?.let { target ->
        var value by remember(target.id) { mutableStateOf(target.category.orEmpty()) }
        AlertDialog(
            onDismissRequest = { categoryTarget = null },
            title = { Text("تصنيف المحادثة") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    OutlinedTextField(
                        value = value,
                        onValueChange = { if (it.length <= 40) value = it },
                        placeholder = { Text("اسم التصنيف") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth()
                    )
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        (categories + SUGGESTED_CATEGORIES).distinct().forEach { s ->
                            AssistChip(onClick = { value = s }, label = { Text(s) })
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    categoryTarget = null
                    act { repo.setCategory(target.id, value.trim().ifBlank { null }) }
                }) { Text("حفظ") }
            },
            dismissButton = {
                Row {
                    if (target.category != null) {
                        TextButton(onClick = {
                            categoryTarget = null
                            act { repo.setCategory(target.id, null) }
                        }) { Text("إزالة") }
                    }
                    TextButton(onClick = { categoryTarget = null }) { Text("إلغاء") }
                }
            }
        )
    }

    deleteTarget?.let { target ->
        AlertDialog(
            onDismissRequest = { deleteTarget = null },
            title = { Text("حذف المحادثة") },
            text = { Text("سيتم حذف «${target.title}» وجميع رسائلها نهائياً من الخادم.") },
            confirmButton = {
                TextButton(onClick = {
                    deleteTarget = null
                    if (target.id == activeId) onOpen(null)
                    act { repo.delete(target.id) }
                }) { Text("حذف", color = MaterialTheme.colorScheme.error) }
            },
            dismissButton = { TextButton(onClick = { deleteTarget = null }) { Text("إلغاء") } }
        )
    }
}
