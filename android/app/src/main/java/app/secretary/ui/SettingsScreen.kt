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
import app.secretary.ui.theme.StatusCritical
import app.secretary.ui.theme.StatusSuccess
import app.secretary.ui.theme.StatusWarning

@Composable
fun SettingsScreen(
    serverUrl: String,
    connectionStatus: ConnectionStatus,
    isNotificationAccessGranted: Boolean,
    onOpenNotificationSettings: () -> Unit,
    onSyncAll: () -> Unit,
    onUnpair: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    var showUnpairConfirm by remember { mutableStateOf(false) }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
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

        // بطاقة حالة الاتصال بالخادم
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(20.dp),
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
                    shape = RoundedCornerShape(50),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.surfaceVariant,
                        contentColor = MaterialTheme.colorScheme.onSurface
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
            shape = RoundedCornerShape(20.dp),
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Row(
                modifier = Modifier.padding(18.dp),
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
                        shape = RoundedCornerShape(50)
                    ) {
                        Text("تفعيل")
                    }
                }
            }
        }

        // التحديث عبر Obtainium
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(20.dp),
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
        ) {
            Row(
                modifier = Modifier.padding(18.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Icon(Icons.Default.SystemUpdate, contentDescription = null, tint = MaterialTheme.colorScheme.onSurface)
                Column(modifier = Modifier.weight(1f)) {
                    Text("التحديث التلقائي (Obtainium)", style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                    Text("الإصدار الحالي v2.3.0", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                OutlinedButton(
                    onClick = {
                        val repoUrl = "https://github.com/DeloNest/Sanad"
                        try {
                            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("obtainium://add/$repoUrl")))
                        } catch (_: Exception) {
                            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("$repoUrl/releases/latest")))
                        }
                    },
                    shape = RoundedCornerShape(50)
                ) {
                    Text("تحديث")
                }
            }
        }

        // إلغاء الاقتران
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(20.dp),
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
