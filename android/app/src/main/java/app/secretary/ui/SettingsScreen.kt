package app.secretary.ui

import android.content.Intent
import android.net.Uri
import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.LinkOff
import androidx.compose.material.icons.filled.NotificationsActive
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material.icons.filled.SystemUpdate
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import app.secretary.core.network.ConnectionStatus
import app.secretary.core.update.AppUpdateInfo
import app.secretary.core.update.AppUpdater
import app.secretary.ui.theme.StatusCritical
import app.secretary.ui.theme.StatusSuccess
import app.secretary.ui.theme.StatusWarning
import kotlinx.coroutines.launch

@Composable
fun SettingsScreen(
    serverUrl: String,
    connectionStatus: ConnectionStatus,
    isNotificationAccessGranted: Boolean,
    isDarkTheme: Boolean = true,
    onToggleDarkTheme: (Boolean) -> Unit = {},
    onOpenNotificationSettings: () -> Unit,
    onSyncAll: () -> Unit,
    onUnpair: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var showUnpairConfirm by remember { mutableStateOf(false) }
    val currentVersion = remember { AppUpdater.getCurrentVersion(context) }
    var updateInfo by remember { mutableStateOf<AppUpdateInfo?>(null) }
    var checkingUpdate by remember { mutableStateOf(false) }
    var downloadProgress by remember { mutableStateOf<Int?>(null) }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .statusBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 20.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        Text(
            text = "الإعدادات",
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onBackground
        )

        // بطاقة المظهر (الوضع الداكن / الفاتح — Zen Inspired)
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.medium,
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("الوضع الداكن", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Text(
                        if (isDarkTheme) "مفعّل — التبديل إلى الوضع الفاتح الهادئ" else "الوضع الفاتح مفعّل — التبديل إلى الوضع الداكن",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Switch(
                    checked = isDarkTheme,
                    onCheckedChange = onToggleDarkTheme
                )
            }
        }

        // بطاقة استثناء تحسين البطارية لضمان الإشعارات الحية 24/7
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.medium,
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("العمل الحي في الخلفية", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Text(
                        "استثناء سند من تحسين البطارية لقراءة الإشعارات فور وصولها بدون تأخير",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                OutlinedButton(
                    onClick = {
                        try {
                            context.startActivity(android.content.Intent(android.provider.Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                        } catch (_: Throwable) {
                            Toast.makeText(context, "افتح إعدادات البطارية للتطبيق واختر (غير مقيد)", Toast.LENGTH_LONG).show()
                        }
                    },
                    shape = MaterialTheme.shapes.medium
                ) {
                    Text("إعداد")
                }
            }
        }

        // بطاقة قفل التطبيق بالبصمة
        val bioPrefs = remember { context.getSharedPreferences("sanad_security_prefs", android.content.Context.MODE_PRIVATE) }
        var bioEnabled by remember { mutableStateOf(bioPrefs.getBoolean("biometric_lock", false)) }
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.medium,
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("قفل التطبيق بالبصمة", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Text(
                        "تأمين الدخول السريع بالبصمة أو الوجه عند فتح سند",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Switch(
                    checked = bioEnabled,
                    onCheckedChange = { checked ->
                        bioEnabled = checked
                        bioPrefs.edit().putBoolean("biometric_lock", checked).apply()
                        Toast.makeText(context, if (checked) "تم تفعيل القفل بالبصمة" else "تم إيقاف القفل بالبصمة", Toast.LENGTH_SHORT).show()
                    }
                )
            }
        }

        // بطاقة حالة الاتصال بالخادم
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.medium,
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Column(modifier = Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "الخادم المرتبط (Host)",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold
                    )
                    val (dotColor, statusText) = when (connectionStatus) {
                        ConnectionStatus.CONNECTED -> StatusSuccess to "متصل"
                        ConnectionStatus.CONNECTING -> StatusWarning to "جاري الاتصال..."
                        ConnectionStatus.DISCONNECTED -> StatusCritical to "غير متصل"
                    }
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Box(modifier = Modifier.size(8.dp).clip(CircleShape).background(dotColor))
                        Text(text = statusText, style = MaterialTheme.typography.labelMedium, color = dotColor)
                    }
                }
                Text(
                    text = serverUrl,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Button(
                    onClick = {
                        onSyncAll()
                        Toast.makeText(context, "جاري مزامنة الرسائل وجهات الاتصال...", Toast.LENGTH_SHORT).show()
                    },
                    modifier = Modifier.fillMaxWidth(),
                    shape = MaterialTheme.shapes.medium,
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.secondaryContainer,
                        contentColor = MaterialTheme.colorScheme.onSecondaryContainer
                    )
                ) {
                    Icon(Icons.Default.Sync, contentDescription = null, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(8.dp))
                    Text("مزامنة فورية مع الخادم")
                }
            }
        }

        // بطاقة صلاحية الإشعارات والرد المباشر
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.medium,
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Row(
                modifier = Modifier.padding(16.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Icon(
                    imageVector = if (isNotificationAccessGranted) Icons.Default.CheckCircle else Icons.Default.Warning,
                    contentDescription = null,
                    tint = if (isNotificationAccessGranted) StatusSuccess else StatusWarning
                )
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "الوصول للإشعارات والرد المباشر",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text(
                        text = if (isNotificationAccessGranted) "مفعّل — يمكن الرد عبر RemoteInput" else "غير مفعّل — يلزم التفعيل لقراءة الإشعارات والرد",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                if (!isNotificationAccessGranted) {
                    Button(
                        onClick = onOpenNotificationSettings,
                        shape = MaterialTheme.shapes.medium
                    ) {
                        Text("تفعيل")
                    }
                }
            }
        }

        // التحديث التلقائي المدمج داخل التطبيق (بدون الحاجة لـ Obtainium)
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.medium,
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Icon(Icons.Default.SystemUpdate, contentDescription = null, tint = MaterialTheme.colorScheme.onSurface)
                    Column(modifier = Modifier.weight(1f)) {
                        Text("التحديث التلقائي المباشر", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                        val sub = when {
                            downloadProgress != null -> "جاري تنزيل التحديث... ${downloadProgress}%"
                            updateInfo?.updateAvailable == true -> "يتوفر إصدار جديد v${updateInfo?.latestVersion}"
                            updateInfo != null -> "أنت على أحدث إصدار (v$currentVersion)"
                            else -> "الإصدار الحالي v$currentVersion"
                        }
                        Text(sub, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    if (updateInfo?.updateAvailable == true && !updateInfo?.apkDownloadUrl.isNullOrBlank()) {
                        Button(
                            enabled = downloadProgress == null,
                            onClick = {
                                val url = updateInfo?.apkDownloadUrl ?: return@Button
                                downloadProgress = 0
                                scope.launch {
                                    val res = AppUpdater.downloadAndInstall(context, url) { pct ->
                                        downloadProgress = pct
                                    }
                                    downloadProgress = null
                                    res.onFailure { err ->
                                        Toast.makeText(context, err.message ?: "تعذر التحديث", Toast.LENGTH_LONG).show()
                                    }
                                }
                            },
                            shape = MaterialTheme.shapes.medium
                        ) {
                            Text("تحديث الآن")
                        }
                    } else {
                        OutlinedButton(
                            enabled = !checkingUpdate && downloadProgress == null,
                            onClick = {
                                checkingUpdate = true
                                scope.launch {
                                    val res = AppUpdater.checkForUpdate(context)
                                    checkingUpdate = false
                                    res.onSuccess { info ->
                                        updateInfo = info
                                        if (!info.updateAvailable) {
                                            Toast.makeText(context, "التطبيق محدّث على آخر إصدار", Toast.LENGTH_SHORT).show()
                                        }
                                    }.onFailure { err ->
                                        Toast.makeText(context, "تعذر فحص التحديثات: ${err.message}", Toast.LENGTH_SHORT).show()
                                    }
                                }
                            },
                            shape = MaterialTheme.shapes.medium
                        ) {
                            Text(if (checkingUpdate) "جاري الفحص..." else "فحص")
                        }
                    }
                }
                if (downloadProgress != null) {
                    LinearProgressIndicator(
                        progress = { (downloadProgress ?: 0) / 100f },
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            }
        }

        // إلغاء الاقتران
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = MaterialTheme.shapes.medium,
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Row(
                modifier = Modifier.padding(18.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Icon(Icons.Default.LinkOff, contentDescription = null, tint = StatusCritical)
                Column(modifier = Modifier.weight(1f)) {
                    Text("فك ارتباط الجهاز", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                    Text("تبقى جلستك محفوظة دائماً حتى تختار فك الارتباط أو الإلغاء من الخادم", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                TextButton(
                    onClick = { showUnpairConfirm = true },
                    colors = ButtonDefaults.textButtonColors(contentColor = StatusCritical)
                ) {
                    Text("خروج")
                }
            }
        }
    }

    if (showUnpairConfirm) {
        AlertDialog(
            onDismissRequest = { showUnpairConfirm = false },
            containerColor = MaterialTheme.colorScheme.surface,
            title = { Text("تأكيد فك الارتباط") },
            text = { Text("هل تريد تسجيل الخروج وفك ارتباط هذا الهاتف بالخادم؟") },
            confirmButton = {
                Button(
                    onClick = {
                        showUnpairConfirm = false
                        onUnpair()
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = StatusCritical)
                ) { Text("فك الارتباط") }
            },
            dismissButton = {
                TextButton(onClick = { showUnpairConfirm = false }) { Text("إلغاء") }
            }
        )
    }
}
