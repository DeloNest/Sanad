package app.secretary.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowForward
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.LinkOff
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
import app.secretary.SanadApplication
import app.secretary.core.network.ConnectionStatus
import app.secretary.core.update.AppUpdateInfo
import app.secretary.core.update.AppUpdater
import androidx.compose.ui.graphics.Color
import app.secretary.ui.theme.LocalSanadGlassChrome
import app.secretary.ui.theme.SanadFontChoice
import app.secretary.ui.theme.SanadGlassStyle
import app.secretary.ui.theme.SanadMonoFontFamily
import app.secretary.ui.theme.SanadThemeMode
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
    themeMode: SanadThemeMode = if (isDarkTheme) SanadThemeMode.DARK else SanadThemeMode.LIGHT,
    glassStyle: SanadGlassStyle = SanadGlassStyle.VISION,
    fontChoice: SanadFontChoice = SanadFontChoice.CAIRO,
    onBack: () -> Unit = {},
    onToggleDarkTheme: (Boolean) -> Unit = {},
    onSelectThemeMode: (SanadThemeMode) -> Unit = { onToggleDarkTheme(it != SanadThemeMode.LIGHT) },
    onSelectGlassStyle: (SanadGlassStyle) -> Unit = {},
    onSelectFontChoice: (SanadFontChoice) -> Unit = {},
    onOpenNotificationSettings: () -> Unit,
    onSyncAll: () -> Unit,
    onUnpair: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val glassChrome = LocalSanadGlassChrome.current
    var showUnpairConfirm by remember { mutableStateOf(false) }
    val currentVersion = remember { AppUpdater.getCurrentVersion(context) }
    var updateInfo by remember { mutableStateOf<AppUpdateInfo?>(null) }
    var checkingUpdate by remember { mutableStateOf(false) }
    var downloadProgress by remember { mutableStateOf<Int?>(null) }
    var lastCrash by remember { mutableStateOf(SanadApplication.readLastCrash(context)) }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(Color.Transparent)
            .statusBarsPadding()
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(54.dp)
                .padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.Default.ArrowForward, contentDescription = "رجوع")
            }
            Text(
                text = "الإعدادات",
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onBackground
            )
        }
        HorizontalDivider(thickness = 0.5.dp, color = MaterialTheme.colorScheme.outlineVariant)

        Column(
            modifier = Modifier
                .weight(1f)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            // المظهر الزجاجي والخط العربي (Smoked Glass & Bento)
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = glassChrome.cardFill,
                border = BorderStroke(1.dp, glassChrome.cardBorder)
            ) {
                Column(
                    modifier = Modifier.fillMaxWidth().padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Column {
                        Text("المظهر الزجاجي (Smoked Glass)", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                        Text(
                            "اختر الزجاجي المدخّن أو أوبسيديان بينتو أو الزجاجي النهاري",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        listOf(
                            SanadGlassStyle.VISION to "مدخّن",
                            SanadGlassStyle.BENTO to "بينتو",
                            SanadGlassStyle.LIGHT to "نهاري"
                        ).forEach { (style, label) ->
                            val active = glassStyle == style
                            FilterChip(
                                selected = active,
                                onClick = {
                                    onSelectGlassStyle(style)
                                    onSelectThemeMode(if (style == SanadGlassStyle.LIGHT) SanadThemeMode.LIGHT else SanadThemeMode.DARK)
                                },
                                label = { Text(label, style = MaterialTheme.typography.labelMedium) },
                                modifier = Modifier.weight(1f)
                            )
                        }
                    }
                    HorizontalDivider(thickness = 0.5.dp, color = MaterialTheme.colorScheme.outlineVariant)
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("الخط العربي", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            listOf(
                                SanadFontChoice.CAIRO to "Cairo",
                                SanadFontChoice.IBM_PLEX to "IBM Plex"
                            ).forEach { (fc, label) ->
                                FilterChip(
                                    selected = fontChoice == fc,
                                    onClick = { onSelectFontChoice(fc) },
                                    label = { Text(label, style = MaterialTheme.typography.labelMedium) },
                                    modifier = Modifier.weight(1f)
                                )
                            }
                        }
                    }
                }
            }

            // قفل التطبيق بالبصمة
            val bioPrefs = remember { context.getSharedPreferences("sanad_security_prefs", Context.MODE_PRIVATE) }
            var bioEnabled by remember { mutableStateOf(bioPrefs.getBoolean("biometric_lock", false)) }
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = glassChrome.cardFill,
                border = BorderStroke(1.dp, glassChrome.cardBorder)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth().padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("قفل التطبيق بالبصمة", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                        Text(
                            "تأمين فتح سند بالبصمة أو رمز الجهاز",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    Switch(
                        checked = bioEnabled,
                        onCheckedChange = { checked ->
                            bioEnabled = checked
                            bioPrefs.edit().putBoolean("biometric_lock", checked).apply()
                        }
                    )
                }
            }

            // حالة الاتصال بالخادم
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = glassChrome.cardFill,
                border = BorderStroke(1.dp, glassChrome.cardBorder)
            ) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text("الخادم المرتبط (Host)", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                        val (dotColor, statusText) = when (connectionStatus) {
                            ConnectionStatus.CONNECTED -> StatusSuccess to "متصل"
                            ConnectionStatus.CONNECTING -> StatusWarning to "جاري الاتصال..."
                            ConnectionStatus.DISCONNECTED -> StatusCritical to "غير متصل"
                        }
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Box(modifier = Modifier.size(7.dp).clip(CircleShape).background(dotColor))
                            Text(text = statusText, style = MaterialTheme.typography.labelSmall, color = dotColor)
                        }
                    }
                    Text(
                        text = serverUrl,
                        style = MaterialTheme.typography.bodySmall.copy(fontFamily = SanadMonoFontFamily),
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    OutlinedButton(
                        onClick = {
                            onSyncAll()
                            Toast.makeText(context, "جاري مزامنة الرسائل وجهات الاتصال...", Toast.LENGTH_SHORT).show()
                        },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(8.dp)
                    ) {
                        Icon(Icons.Default.Sync, contentDescription = null, modifier = Modifier.size(16.dp))
                        Spacer(Modifier.width(8.dp))
                        Text("مزامنة فورية مع الخادم")
                    }
                }
            }

            // صلاحية الإشعارات والبطارية
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = glassChrome.cardFill,
                border = BorderStroke(1.dp, glassChrome.cardBorder)
            ) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Icon(
                            imageVector = if (isNotificationAccessGranted) Icons.Default.CheckCircle else Icons.Default.Warning,
                            contentDescription = null,
                            tint = if (isNotificationAccessGranted) StatusSuccess else StatusWarning,
                            modifier = Modifier.size(18.dp)
                        )
                        Column(modifier = Modifier.weight(1f)) {
                            Text("الوصول للإشعارات والرد المباشر", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                            Text(
                                if (isNotificationAccessGranted) "مفعّل — يلتقط الرسائل حياً" else "غير مفعّل — يلزم التفعيل لقراءة الإشعارات",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        if (!isNotificationAccessGranted) {
                            Button(onClick = onOpenNotificationSettings, shape = RoundedCornerShape(8.dp)) {
                                Text("تفعيل")
                            }
                        }
                    }
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text("العمل في الخلفية 24/7", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                            Text(
                                "استثناء سند من تحسين البطارية لمنع تأخر الإشعارات",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                        OutlinedButton(
                            onClick = {
                                runCatching {
                                    context.startActivity(android.content.Intent(android.provider.Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
                                }.onFailure {
                                    Toast.makeText(context, "افتح إعدادات البطارية للتطبيق واختر (غير مقيد)", Toast.LENGTH_LONG).show()
                                }
                            },
                            shape = RoundedCornerShape(8.dp)
                        ) {
                            Text("إعداد")
                        }
                    }
                }
            }

            // التحديث التلقائي المباشر
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = glassChrome.cardFill,
                border = BorderStroke(1.dp, glassChrome.cardBorder)
            ) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Icon(Icons.Default.SystemUpdate, contentDescription = null, modifier = Modifier.size(18.dp))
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
                                shape = RoundedCornerShape(8.dp),
                                onClick = {
                                    val url = updateInfo?.apkDownloadUrl ?: return@Button
                                    downloadProgress = 0
                                    scope.launch {
                                        val res = AppUpdater.downloadAndInstall(context, url) { pct -> downloadProgress = pct }
                                        downloadProgress = null
                                        res.onFailure { err ->
                                            Toast.makeText(context, err.message ?: "تعذر التحديث", Toast.LENGTH_LONG).show()
                                        }
                                    }
                                }
                            ) { Text("تحديث") }
                        } else {
                            OutlinedButton(
                                enabled = !checkingUpdate && downloadProgress == null,
                                shape = RoundedCornerShape(8.dp),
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
                                }
                            ) { Text(if (checkingUpdate) "فحص..." else "فحص") }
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

            // سجل الأعطال والتشخيص المحلي
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = glassChrome.cardFill,
                border = BorderStroke(1.dp, glassChrome.cardBorder)
            ) {
                Column(modifier = Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("سجل استقرار التطبيق", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                    if (lastCrash.isNullOrBlank()) {
                        Text(
                            "لا توجد أعطال مسجّلة. التطبيق يعمل باستقرار.",
                            style = MaterialTheme.typography.bodySmall,
                            color = StatusSuccess
                        )
                    } else {
                        Text(
                            text = lastCrash!!.take(400),
                            style = MaterialTheme.typography.bodySmall.copy(fontFamily = SanadMonoFontFamily),
                            color = StatusCritical
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(
                                onClick = {
                                    runCatching {
                                        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                        cm.setPrimaryClip(ClipData.newPlainText("sanad_crash", lastCrash))
                                        Toast.makeText(context, "تم نسخ سجل العطل", Toast.LENGTH_SHORT).show()
                                    }
                                },
                                shape = RoundedCornerShape(8.dp)
                            ) { Text("نسخ السجل") }
                            TextButton(onClick = {
                                SanadApplication.clearLastCrash(context)
                                lastCrash = null
                            }) { Text("مسح") }
                        }
                    }
                }
            }

            // فك الارتباط
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                color = glassChrome.cardFill,
                border = BorderStroke(1.dp, glassChrome.cardBorder)
            ) {
                Row(
                    modifier = Modifier.padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Icon(Icons.Default.LinkOff, contentDescription = null, tint = StatusCritical, modifier = Modifier.size(18.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text("فك ارتباط الجهاز", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                        Text(
                            "تسجيل الخروج وحذف مفاتيح الجلسة المحلية",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                    TextButton(
                        onClick = { showUnpairConfirm = true },
                        colors = ButtonDefaults.textButtonColors(contentColor = StatusCritical)
                    ) { Text("خروج") }
                }
            }
        }
    }

    if (showUnpairConfirm) {
        AlertDialog(
            onDismissRequest = { showUnpairConfirm = false },
            containerColor = MaterialTheme.colorScheme.surface,
            shape = RoundedCornerShape(10.dp),
            title = { Text("تأكيد فك الارتباط") },
            text = { Text("هل تريد تسجيل الخروج وفك ارتباط هذا الهاتف بالخادم؟") },
            confirmButton = {
                Button(
                    onClick = {
                        showUnpairConfirm = false
                        onUnpair()
                    },
                    shape = RoundedCornerShape(8.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = StatusCritical)
                ) { Text("فك الارتباط") }
            },
            dismissButton = {
                TextButton(onClick = { showUnpairConfirm = false }) { Text("إلغاء") }
            }
        )
    }
}
