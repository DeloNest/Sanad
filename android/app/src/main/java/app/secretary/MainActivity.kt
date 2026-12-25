package app.secretary

import android.Manifest
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.os.Bundle
import android.provider.Settings
import android.util.Log
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.ChatBubbleOutline
import androidx.compose.material.icons.filled.ContentPaste
import androidx.compose.material.icons.filled.Dns
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.Key
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.QrCode
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material.icons.filled.SmartToy
import androidx.compose.material.icons.filled.SystemUpdate
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.lifecycleScope
import app.secretary.contacts.ContactsSyncManager
import app.secretary.core.network.PairingClient
import app.secretary.core.network.SanadConnectionHub
import app.secretary.core.network.SanadWebSocketClient
import app.secretary.core.network.ServerWsEvent
import app.secretary.core.network.SessionManager
import app.secretary.core.update.AppUpdateInfo
import app.secretary.core.update.AppUpdater
import app.secretary.gateway.RemoteInputGateway
import app.secretary.outbox.OutboxSyncWorker
import app.secretary.sensor.SmsSyncManager
import app.secretary.ui.ChatScreen
import app.secretary.ui.PoliciesScreen
import app.secretary.ui.SettingsScreen
import app.secretary.ui.theme.SanadTheme
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import com.google.zxing.BinaryBitmap
import com.google.zxing.MultiFormatReader
import com.google.zxing.RGBLuminanceSource
import com.google.zxing.common.HybridBinarizer
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import org.json.JSONObject

class MainActivity : FragmentActivity() {

    private val keystoreManager by lazy { app.secretary.core.security.AndroidKeystoreManager() }
    private var activeWsClient by mutableStateOf<SanadWebSocketClient?>(null)
    private var execCommandsJob: Job? = null
    private var isNotificationAccessGranted by mutableStateOf(false)
    private var isPairingBusy by mutableStateOf(false)
    private var pairingErrorMsg by mutableStateOf<String?>(null)

    private val permissionsLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { permissions ->
        val smsGranted = permissions[Manifest.permission.READ_SMS] == true ||
                permissions[Manifest.permission.RECEIVE_SMS] == true
        val contactsGranted = permissions[Manifest.permission.READ_CONTACTS] == true

        if (smsGranted || contactsGranted) {
            performFullSync()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        app.secretary.core.network.ConversationStore.init(this)

        try {
            // جدولة المزامنة الدورية لصندوق الوارد
            OutboxSyncWorker.schedulePeriodicSync(this)
        } catch (_: Throwable) {}

        try {
            // فحص صلاحية قراءة الإشعارات
            checkNotificationAccess()
        } catch (_: Throwable) {}

        try {
            // اتصال تلقائي إذا كانت هناك جلسة مقترنة مسبقاً
            if (SessionManager.hasSession(this)) {
                connectWithSavedSession()
            }
        } catch (_: Throwable) {}

        setContent {
            var availableUpdate by remember { mutableStateOf<AppUpdateInfo?>(null) }
            var updateDownloadPct by remember { mutableStateOf<Int?>(null) }

            // طلب الصلاحيات وفحص التحديث التلقائي المدمج بصمت عند فتح التطبيق
            LaunchedEffect(Unit) {
                requestAppPermissions()
                AppUpdater.checkForUpdate(this@MainActivity).onSuccess { info ->
                    if (info.updateAvailable) {
                        availableUpdate = info
                    }
                }
            }

            val themePrefs = remember { getSharedPreferences("sanad_theme_prefs", MODE_PRIVATE) }
            var isDarkTheme by remember { mutableStateOf(themePrefs.getBoolean("dark_theme", true)) }

            // توحيد نسق الواجهة RTL باللغة العربية لكامل التطبيق
            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
                SanadTheme(darkTheme = isDarkTheme) {
                    Surface(
                        modifier = Modifier.fillMaxSize(),
                        color = MaterialTheme.colorScheme.background
                    ) {
                        val bioPrefs = remember { getSharedPreferences("sanad_security_prefs", MODE_PRIVATE) }
                        var isBioUnlocked by remember { mutableStateOf(!bioPrefs.getBoolean("biometric_lock", false)) }

                        fun promptBioUnlock() {
                            val prompt = androidx.biometric.BiometricPrompt(
                                this@MainActivity,
                                ContextCompat.getMainExecutor(this@MainActivity),
                                object : androidx.biometric.BiometricPrompt.AuthenticationCallback() {
                                    override fun onAuthenticationSucceeded(result: androidx.biometric.BiometricPrompt.AuthenticationResult) {
                                        isBioUnlocked = true
                                    }
                                }
                            )
                            val info = androidx.biometric.BiometricPrompt.PromptInfo.Builder()
                                .setTitle("فتح تطبيق سند")
                                .setSubtitle("تحقق بالبصمة أو الوجه للمتابعة")
                                .setAllowedAuthenticators(
                                    androidx.biometric.BiometricManager.Authenticators.BIOMETRIC_STRONG or
                                        androidx.biometric.BiometricManager.Authenticators.DEVICE_CREDENTIAL
                                )
                                .build()
                            prompt.authenticate(info)
                        }

                        LaunchedEffect(isBioUnlocked) {
                            if (!isBioUnlocked) promptBioUnlock()
                        }

                        if (!isBioUnlocked) {
                            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                                Column(
                                    horizontalAlignment = Alignment.CenterHorizontally,
                                    verticalArrangement = Arrangement.spacedBy(16.dp)
                                ) {
                                    Image(
                                        painter = painterResource(id = R.mipmap.ic_launcher),
                                        contentDescription = "سند",
                                        modifier = Modifier.size(72.dp).clip(RoundedCornerShape(20.dp))
                                    )
                                    Text("سند مقفل بالبصمة", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                                    Button(onClick = { promptBioUnlock() }, shape = RoundedCornerShape(50)) {
                                        Text("فتح بالبصمة")
                                    }
                                }
                            }
                            return@Surface
                        }

                        var selectedTab by remember { mutableIntStateOf(0) }
                        val wsClient = activeWsClient

                        if (wsClient != null) {
                            val connStatus by wsClient.connectionStatus.collectAsState()
                            val drawerState = rememberDrawerState(DrawerValue.Closed)
                            val uiScope = rememberCoroutineScope()
                            val imeVisible = WindowInsets.ime.getBottom(androidx.compose.ui.platform.LocalDensity.current) > 0
                            val convRepo = remember(wsClient) {
                                app.secretary.core.network.ConversationRepository(wsClient.serverUrl) { wsClient.token }
                            }
                            val openConversation: (String?) -> Unit = { id ->
                                app.secretary.core.network.ConversationStore.setActive(this@MainActivity, id)
                                selectedTab = 0
                                uiScope.launch { drawerState.close() }
                            }

                            ModalNavigationDrawer(
                                drawerState = drawerState,
                                drawerContent = {
                                    ModalDrawerSheet(
                                        drawerContainerColor = MaterialTheme.colorScheme.surface,
                                        drawerContentColor = MaterialTheme.colorScheme.onSurface,
                                        modifier = Modifier.width(290.dp)
                                    ) {
                                        Column(
                                            modifier = Modifier
                                                .fillMaxSize()
                                                .statusBarsPadding()
                                                .navigationBarsPadding()
                                                .padding(horizontal = 16.dp, vertical = 14.dp),
                                            verticalArrangement = Arrangement.spacedBy(8.dp)
                                        ) {
                                            Row(
                                                modifier = Modifier.fillMaxWidth().padding(bottom = 12.dp),
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.SpaceBetween
                                            ) {
                                                Row(
                                                    verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                                                ) {
                                                    Image(
                                                        painter = painterResource(id = R.mipmap.ic_launcher),
                                                        contentDescription = null,
                                                        modifier = Modifier.size(34.dp).clip(RoundedCornerShape(10.dp))
                                                    )
                                                    Text(
                                                        text = "سند",
                                                        style = MaterialTheme.typography.titleMedium,
                                                        fontWeight = FontWeight.Bold
                                                    )
                                                }
                                                Surface(
                                                    onClick = { openConversation(null) },
                                                    shape = CircleShape,
                                                    color = MaterialTheme.colorScheme.surfaceVariant,
                                                    modifier = Modifier.size(36.dp)
                                                ) {
                                                    Box(contentAlignment = Alignment.Center) {
                                                        Icon(Icons.Default.Add, contentDescription = "محادثة جديدة", modifier = Modifier.size(18.dp))
                                                    }
                                                }
                                            }

                                            app.secretary.ui.ConversationsDrawerSection(
                                                repo = convRepo,
                                                onOpen = openConversation,
                                                modifier = Modifier.weight(1f)
                                            )

                                            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                                            NavigationDrawerItem(
                                                label = { Text("التطبيقات والإشعارات") },
                                                selected = selectedTab == 1,
                                                onClick = {
                                                    selectedTab = 1
                                                    uiScope.launch { drawerState.close() }
                                                },
                                                icon = { Icon(Icons.Default.Shield, contentDescription = null) },
                                                shape = RoundedCornerShape(16.dp)
                                            )
                                            NavigationDrawerItem(
                                                label = { Text("إدارة الخادم (النماذج والذاكرة)") },
                                                selected = selectedTab == 3,
                                                onClick = {
                                                    selectedTab = 3
                                                    uiScope.launch { drawerState.close() }
                                                },
                                                icon = { Icon(Icons.Default.Dns, contentDescription = null) },
                                                shape = RoundedCornerShape(16.dp)
                                            )

                                            NavigationDrawerItem(
                                                label = { Text("الإعدادات والخادم") },
                                                selected = selectedTab == 2,
                                                onClick = {
                                                    selectedTab = 2
                                                    uiScope.launch { drawerState.close() }
                                                },
                                                icon = { Icon(Icons.Default.Settings, contentDescription = null) },
                                                shape = RoundedCornerShape(16.dp)
                                            )
                                        }
                                    }
                                }
                            ) {
                                Column(
                                    modifier = Modifier
                                        .fillMaxSize()
                                        .background(MaterialTheme.colorScheme.background)
                                        .navigationBarsPadding()
                                        .imePadding()
                                ) {
                                    Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
                                        when (selectedTab) {
                                            0 -> ChatScreen(
                                                wsClient = wsClient,
                                                onOpenDrawer = { uiScope.launch { drawerState.open() } },
                                                onSyncAll = { performFullSync() },
                                                isNotificationAccessGranted = isNotificationAccessGranted,
                                                onOpenNotificationSettings = {
                                                    startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
                                                }
                                            )
                                            1 -> PoliciesScreen(
                                                serverUrl = SessionManager.getServerUrl(this@MainActivity),
                                                token = wsClient.token,
                                                onBack = { selectedTab = 0 }
                                            )
                                            2 -> SettingsScreen(
                                                serverUrl = wsClient.serverUrl,
                                                connectionStatus = connStatus,
                                                isNotificationAccessGranted = isNotificationAccessGranted,
                                                isDarkTheme = isDarkTheme,
                                                onToggleDarkTheme = { enabled ->
                                                    isDarkTheme = enabled
                                                    themePrefs.edit().putBoolean("dark_theme", enabled).apply()
                                                },
                                                onOpenNotificationSettings = {
                                                    startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
                                                },
                                                onSyncAll = { performFullSync() },
                                                onUnpair = {
                                                    execCommandsJob?.cancel()
                                                    SanadConnectionHub.disconnectAndClear(this@MainActivity)
                                                    activeWsClient = null
                                                    Toast.makeText(this@MainActivity, "تم فك ارتباط الجهاز", Toast.LENGTH_SHORT).show()
                                                }
                                            )
                                            3 -> app.secretary.ui.HostAdminScreen(
                                                serverUrl = wsClient.serverUrl,
                                                token = wsClient.token,
                                                onBack = { selectedTab = 0 }
                                            )
                                        }
                                    }

                                    // شريط تنقل سفلي عائم (مثل Cue بهوية Obsidian) يختفي تلقائياً عند ظهور الكيبورد
                                    if (!imeVisible) {
                                        Box(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .padding(horizontal = 24.dp, vertical = 10.dp),
                                            contentAlignment = Alignment.Center
                                        ) {
                                            Surface(
                                                shape = RoundedCornerShape(32.dp),
                                                color = MaterialTheme.colorScheme.surface,
                                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                                            ) {
                                                Row(
                                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                                    verticalAlignment = Alignment.CenterVertically
                                                ) {
                                                    listOf(
                                                        Triple(0, Icons.Default.ChatBubbleOutline, "المحادثة"),
                                                        Triple(1, Icons.Default.Shield, "التطبيقات"),
                                                        Triple(2, Icons.Default.Settings, "الإعدادات")
                                                    ).forEach { (idx, icon, desc) ->
                                                        val active = selectedTab == idx
                                                        Surface(
                                                            onClick = { selectedTab = idx },
                                                            shape = RoundedCornerShape(24.dp),
                                                            color = if (active) MaterialTheme.colorScheme.primaryContainer else androidx.compose.ui.graphics.Color.Transparent
                                                        ) {
                                                            Row(
                                                                modifier = Modifier.padding(horizontal = 18.dp, vertical = 10.dp),
                                                                verticalAlignment = Alignment.CenterVertically,
                                                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                                                            ) {
                                                                Icon(
                                                                    imageVector = icon,
                                                                    contentDescription = desc,
                                                                    tint = if (active) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurfaceVariant,
                                                                    modifier = Modifier.size(20.dp)
                                                                )
                                                                if (active) {
                                                                    Text(
                                                                        text = desc,
                                                                        style = MaterialTheme.typography.labelMedium,
                                                                        color = MaterialTheme.colorScheme.onPrimaryContainer,
                                                                        fontWeight = FontWeight.SemiBold
                                                                    )
                                                                }
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        } else {
                            PairingScreen(
                                savedServerUrl = SessionManager.getServerUrl(this),
                                isBusy = isPairingBusy,
                                errorMessage = pairingErrorMsg,
                                onPair = { serverUrl, code ->
                                    performPairing(serverUrl, code)
                                },
                                onOpenSpikes = {
                                    startActivity(Intent(this, SpikeActivity::class.java))
                                }
                            )
                        }

                        // نافذة التحديث التلقائي المدمج داخل التطبيق عند توفر إصدار أحدث
                        val upd = availableUpdate
                        if (upd != null && !upd.apkDownloadUrl.isNullOrBlank()) {
                            val updScope = rememberCoroutineScope()
                            AlertDialog(
                                onDismissRequest = { if (updateDownloadPct == null) availableUpdate = null },
                                containerColor = MaterialTheme.colorScheme.surface,
                                title = { Text("يتوفر تحديث جديد (v${upd.latestVersion})") },
                                text = {
                                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                        Text(
                                            text = if (updateDownloadPct != null) {
                                                "جاري تنزيل التحديث... ${updateDownloadPct}%"
                                            } else {
                                                "إصدارك الحالي v${upd.currentVersion}. يمكنك التحديث الآن مباشرة بضغطة واحدة."
                                            }
                                        )
                                        if (updateDownloadPct != null) {
                                            LinearProgressIndicator(
                                                progress = { (updateDownloadPct ?: 0) / 100f },
                                                modifier = Modifier.fillMaxWidth()
                                            )
                                        }
                                    }
                                },
                                confirmButton = {
                                    Button(
                                        enabled = updateDownloadPct == null,
                                        onClick = {
                                            updateDownloadPct = 0
                                            updScope.launch {
                                                val res = AppUpdater.downloadAndInstall(this@MainActivity, upd.apkDownloadUrl) { pct ->
                                                    updateDownloadPct = pct
                                                }
                                                updateDownloadPct = null
                                                res.onSuccess {
                                                    availableUpdate = null
                                                }.onFailure { err ->
                                                    Toast.makeText(this@MainActivity, err.message ?: "تعذر التحديث", Toast.LENGTH_LONG).show()
                                                }
                                            }
                                        }
                                    ) { Text("تحديث الآن") }
                                },
                                dismissButton = {
                                    if (updateDownloadPct == null) {
                                        TextButton(onClick = { availableUpdate = null }) { Text("لاحقاً") }
                                    }
                                }
                            )
                        }
                    }
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        checkNotificationAccess()
    }

    private fun checkNotificationAccess() {
        try {
            val enabledListeners = androidx.core.app.NotificationManagerCompat.getEnabledListenerPackages(this)
            isNotificationAccessGranted = enabledListeners.contains(packageName)
        } catch (_: Throwable) {
            try {
                val flat = Settings.Secure.getString(contentResolver, "enabled_notification_listeners")
                isNotificationAccessGranted = flat != null && flat.contains(packageName)
            } catch (_: Throwable) {
                isNotificationAccessGranted = false
            }
        }
    }

    private fun requestAppPermissions() {
        try {
            val needed = mutableListOf<String>()

            val perms = arrayOf(
                Manifest.permission.READ_SMS,
                Manifest.permission.RECEIVE_SMS,
                Manifest.permission.READ_CONTACTS,
                Manifest.permission.POST_NOTIFICATIONS,
                Manifest.permission.RECORD_AUDIO,
                Manifest.permission.READ_PHONE_STATE
            )

            for (p in perms) {
                if (ContextCompat.checkSelfPermission(this, p) != PackageManager.PERMISSION_GRANTED) {
                    needed.add(p)
                }
            }

            if (needed.isNotEmpty()) {
                permissionsLauncher.launch(needed.toTypedArray())
            }
        } catch (_: Throwable) {}
    }

    private fun connectWithSavedSession() {
        val wsClient = SanadConnectionHub.getOrConnect(
            context = this,
            onDeviceRevoked = {
                runOnUiThread {
                    activeWsClient = null
                    Toast.makeText(this, "تم إلغاء صلاحية هذا الجهاز من الخادم", Toast.LENGTH_LONG).show()
                }
            }
        ) ?: return
        activeWsClient = wsClient
        listenForExecCommands(wsClient)
        performFullSync()
    }

    private fun performPairing(serverUrl: String, code: String) {
        if (isPairingBusy) return
        val cleanUrl = serverUrl.trim().trimEnd('/')
        val cleanCode = code.trim().uppercase()
        if (cleanUrl.isBlank() || cleanCode.isBlank()) {
            pairingErrorMsg = "يرجى التأكد من عنوان الخادم ورمز الاقتران"
            return
        }
        isPairingBusy = true
        pairingErrorMsg = null
        lifecycleScope.launch {
            val pairingClient = PairingClient(
                serverBaseUrl = cleanUrl,
                keystoreManager = keystoreManager
            )

            val result = pairingClient.pair(code = cleanCode)
            isPairingBusy = false
            result.onSuccess { session ->
                pairingErrorMsg = null
                Toast.makeText(this@MainActivity, "تم الاقتران وحفظ الجلسة بنجاح", Toast.LENGTH_SHORT).show()
                SessionManager.saveSession(
                    this@MainActivity,
                    serverUrl = cleanUrl,
                    deviceId = session.deviceId,
                    accessToken = session.accessToken,
                    refreshToken = session.refreshToken
                )

                performFullSync()

                val wsClient = SanadConnectionHub.getOrConnect(
                    context = this@MainActivity,
                    onDeviceRevoked = {
                        runOnUiThread {
                            activeWsClient = null
                            Toast.makeText(this@MainActivity, "تم إلغاء صلاحية هذا الجهاز من الخادم", Toast.LENGTH_LONG).show()
                        }
                    }
                )
                if (wsClient != null) {
                    activeWsClient = wsClient
                    listenForExecCommands(wsClient)
                }
            }.onFailure { error ->
                pairingErrorMsg = "تعذر الاتصال بالخادم ($cleanUrl): ${error.message}"
                Toast.makeText(this@MainActivity, pairingErrorMsg, Toast.LENGTH_LONG).show()
            }
        }
    }

    private fun listenForExecCommands(wsClient: SanadWebSocketClient) {
        execCommandsJob?.cancel()
        execCommandsJob = lifecycleScope.launch {
            wsClient.events.collect { event ->
                if (event is ServerWsEvent.ExecCommand) {
                    if (event.kind == "send_notification_reply" || event.kind == "propose_reply" || event.kind == "send_reply") {
                        val text = event.args.optString("text", "").ifBlank { event.args.optString("draft_text", "") }
                        val key = event.args.optString("thread_key", "")
                        val success = RemoteInputGateway.sendReply(this@MainActivity, key, text)
                        wsClient.sendDeviceExecResult(
                            actionId = event.actionId,
                            version = event.version,
                            status = if (success) "SENT_VERIFIED" else "FAILED",
                            detail = if (success) "Dispatched via RemoteInput" else "Action key not found in active notifications"
                        )
                    }
                }
            }
        }
    }

    fun performFullSync() {
        lifecycleScope.launch {
            try {
                // 1. مزامنة جهات الاتصال
                try {
                    ContactsSyncManager.syncDeviceContacts(this@MainActivity)
                } catch (_: Throwable) {}

                // 2. مزامنة الرسائل النصية القصيرة (SMS Inbox)
                try {
                    val smsResult = SmsSyncManager.syncInboxSms(this@MainActivity, limit = 50)
                    smsResult.onSuccess { count ->
                        if (count > 0) {
                            Toast.makeText(this@MainActivity, "تم تجهيز $count رسالة للمزامنة مع سند", Toast.LENGTH_SHORT).show()
                        }
                    }
                } catch (_: Throwable) {}

                // 3. إرسال الدفعة فوراً للخادم
                try {
                    OutboxSyncWorker.enqueueImmediateSync(this@MainActivity)
                } catch (_: Throwable) {}
            } catch (t: Throwable) {
                Log.e("MainActivity", "FullSync error", t)
            }
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        execCommandsJob?.cancel()
        // نبقي الاتصال الحي في SanadConnectionHub يعمل للخدمة الخلفية حتى بعد إغلاق الواجهة
    }
}

/**
 * شاشة الاقتران والترحيب الرئيسية عند الإعداد أو إعادة الربط.
 * مصممة وفق أحدث معايير Material 3 بأسلوب واضح ومريح.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PairingScreen(
    savedServerUrl: String,
    isBusy: Boolean = false,
    errorMessage: String? = null,
    onPair: (serverUrl: String, code: String) -> Unit,
    onOpenSpikes: () -> Unit
) {
    val context = LocalContext.current
    val defaultUrl = savedServerUrl.trim()
    var serverUrl by remember { mutableStateOf(defaultUrl) }
    var pairingCode by remember { mutableStateOf("") }
    var showAdvancedOptions by remember { mutableStateOf(false) }
    var rawQrInput by remember { mutableStateOf("") }

    fun handleScannedPayload(payload: String) {
        val clean = payload.trim()
        try {
            val json = JSONObject(clean)
            val parsedUrl = json.optString("server_url", "")
            val parsedCode = json.optString("code", "")
            if (parsedCode.isNotBlank()) {
                val targetUrl = if (parsedUrl.isNotBlank()) parsedUrl else serverUrl
                pairingCode = parsedCode.uppercase()
                serverUrl = targetUrl
                onPair(targetUrl, parsedCode.uppercase())
                return
            }
        } catch (_: Exception) {}

        val codeOnly = clean.replace(" ", "").replace("-", "").uppercase()
        pairingCode = codeOnly
        if (serverUrl.isNotBlank()) {
            onPair(serverUrl, codeOnly)
        }
    }

    val gmsScanner = remember {
        try {
            val options = GmsBarcodeScannerOptions.Builder()
                .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
                .build()
            GmsBarcodeScanning.getClient(context, options)
        } catch (_: Throwable) {
            null
        }
    }

    val galleryPickerLauncher = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            try {
                val inputStream = context.contentResolver.openInputStream(uri)
                val bitmap = BitmapFactory.decodeStream(inputStream)
                inputStream?.close()
                if (bitmap != null) {
                    val intArray = IntArray(bitmap.width * bitmap.height)
                    bitmap.getPixels(intArray, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
                    val source = RGBLuminanceSource(bitmap.width, bitmap.height, intArray)
                    val binaryBitmap = BinaryBitmap(HybridBinarizer(source))
                    val result = MultiFormatReader().decode(binaryBitmap)
                    val text = result?.text
                    if (!text.isNullOrBlank()) {
                        Toast.makeText(context, "تم مسح الرمز من الصورة بنجاح!", Toast.LENGTH_SHORT).show()
                        handleScannedPayload(text)
                    } else {
                        Toast.makeText(context, "لم يتم العثور على رمز QR صالح في الصورة", Toast.LENGTH_LONG).show()
                    }
                } else {
                    Toast.makeText(context, "تعذر قراءة ملف الصورة", Toast.LENGTH_SHORT).show()
                }
            } catch (e: Exception) {
                Toast.makeText(context, "فشل فحص الصورة: ${e.message}", Toast.LENGTH_SHORT).show()
            }
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = "سند — ربط الهاتف",
                        style = MaterialTheme.typography.titleLarge,
                        fontWeight = FontWeight.Bold
                    )
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.surface
                )
            )
        }
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .verticalScroll(rememberScrollState())
                .padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Surface(
                shape = CircleShape,
                color = MaterialTheme.colorScheme.primaryContainer,
                modifier = Modifier.size(72.dp)
            ) {
                Box(contentAlignment = Alignment.Center) {
                    Icon(
                        imageVector = Icons.Default.SmartToy,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.onPrimaryContainer,
                        modifier = Modifier.size(36.dp)
                    )
                }
            }

            Spacer(modifier = Modifier.height(16.dp))

            Text(
                text = "ربط الهاتف بسيرفر سند",
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
            )

            Spacer(modifier = Modifier.height(8.dp))

            Text(
                text = "افتح صفحة السيرفر في المتصفح وصوّر رمز الباركود المعروض، أو أدخل رمز الاقتران يدوياً.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center
            )

            Spacer(modifier = Modifier.height(24.dp))

            if (isBusy) {
                LinearProgressIndicator(
                    modifier = Modifier.fillMaxWidth().padding(bottom = 14.dp),
                    color = MaterialTheme.colorScheme.primary
                )
            }
            if (!errorMessage.isNullOrBlank()) {
                Surface(
                    modifier = Modifier.fillMaxWidth().padding(bottom = 14.dp),
                    shape = androidx.compose.foundation.shape.RoundedCornerShape(14.dp),
                    color = MaterialTheme.colorScheme.errorContainer
                ) {
                    Text(
                        text = errorMessage,
                        color = MaterialTheme.colorScheme.onErrorContainer,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(14.dp)
                    )
                }
            }

            // زر مسح الباركود بالكاميرا (الأساسي والموصى به)
            Button(
                enabled = !isBusy,
                onClick = {
                    if (gmsScanner != null) {
                        try {
                            gmsScanner.startScan()
                                .addOnSuccessListener { barcode ->
                                    val raw = barcode.rawValue ?: barcode.displayValue
                                    if (!raw.isNullOrBlank()) {
                                        handleScannedPayload(raw)
                                    }
                                }
                                .addOnFailureListener { e ->
                                    Toast.makeText(context, "تعذر تشغيل الماسح: ${e.message}، يمكنك اختيار صورة الرمز من المعرض", Toast.LENGTH_LONG).show()
                                }
                        } catch (t: Throwable) {
                            Toast.makeText(context, "خطأ في خدمات Google Play: ${t.message}، يرجى اختيار الصورة من الاستوديو", Toast.LENGTH_LONG).show()
                            galleryPickerLauncher.launch("image/*")
                        }
                    } else {
                        Toast.makeText(context, "الماسح السريع غير متاح على هذا الجهاز، يرجى اختيار صورة الرمز من المعرض", Toast.LENGTH_LONG).show()
                        galleryPickerLauncher.launch("image/*")
                    }
                },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(54.dp),
                shape = MaterialTheme.shapes.medium
            ) {
                Icon(
                    imageVector = Icons.Default.QrCodeScanner,
                    contentDescription = null,
                    modifier = Modifier.size(24.dp)
                )
                Spacer(modifier = Modifier.width(10.dp))
                Text(
                    text = "مسح رمز الباركود (QR) بالكاميرا",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold
                )
            }

            Spacer(modifier = Modifier.height(12.dp))

            // زر بديل لاختيار صورة الباركود من المعرض
            OutlinedButton(
                onClick = {
                    galleryPickerLauncher.launch("image/*")
                },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(48.dp),
                shape = MaterialTheme.shapes.medium
            ) {
                Icon(
                    imageVector = Icons.Default.Image,
                    contentDescription = null,
                    modifier = Modifier.size(20.dp)
                )
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = "اختيار صورة الباركود من الاستوديو",
                    style = MaterialTheme.typography.bodyMedium
                )
            }

            Spacer(modifier = Modifier.height(24.dp))

            // فاصل أو إدخال يدوي
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                HorizontalDivider(modifier = Modifier.weight(1f))
                Text(
                    text = " أو الإدخال اليدوي ",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                HorizontalDivider(modifier = Modifier.weight(1f))
            }

            Spacer(modifier = Modifier.height(20.dp))

            // حقل عنوان السيرفر
            OutlinedTextField(
                value = serverUrl,
                onValueChange = { serverUrl = it },
                label = { Text("عنوان الخادم (Server URL)") },
                placeholder = { Text("http://192.168.1.10:8000") },
                leadingIcon = {
                    Icon(
                        imageVector = Icons.Default.Dns,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary
                    )
                },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                shape = MaterialTheme.shapes.medium
            )

            Spacer(modifier = Modifier.height(14.dp))

            // حقل رمز الاقتران
            OutlinedTextField(
                value = pairingCode,
                onValueChange = { pairingCode = it.uppercase() },
                label = { Text("رمز الاقتران (16 حرفاً أو رقماً)") },
                placeholder = { Text("مثال: 4A8B9C1D2E3F4051") },
                leadingIcon = {
                    Icon(
                        imageVector = Icons.Default.Key,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary
                    )
                },
                trailingIcon = {
                    IconButton(onClick = {
                        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        val clip = clipboard.primaryClip
                        if (clip != null && clip.itemCount > 0) {
                            val pasted = clip.getItemAt(0).text?.toString() ?: ""
                            handleScannedPayload(pasted)
                        }
                    }) {
                        Icon(
                            imageVector = Icons.Default.ContentPaste,
                            contentDescription = "لصق من الحافظة",
                            tint = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                shape = MaterialTheme.shapes.medium
            )

            Spacer(modifier = Modifier.height(20.dp))

            FilledTonalButton(
                onClick = {
                    if (serverUrl.isBlank() || pairingCode.isBlank()) {
                        Toast.makeText(context, "يرجى إدخال عنوان السيرفر ورمز الاقتران", Toast.LENGTH_SHORT).show()
                    } else {
                        onPair(serverUrl, pairingCode)
                    }
                },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(50.dp),
                shape = MaterialTheme.shapes.medium,
                enabled = serverUrl.isNotBlank() && pairingCode.isNotBlank()
            ) {
                Icon(imageVector = Icons.Default.Link, contentDescription = null)
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = "إتمام الاقتران وحفظ الجلسة",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold
                )
            }

            Spacer(modifier = Modifier.height(24.dp))

            TextButton(onClick = { showAdvancedOptions = !showAdvancedOptions }) {
                Text(
                    text = if (showAdvancedOptions) "إخفاء الخيارات المتقدمة ▲" else "خيارات متقدمة ولصق كود QR يدوي ▼",
                    style = MaterialTheme.typography.labelLarge
                )
            }

            AnimatedVisibility(visible = showAdvancedOptions) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 12.dp)
                ) {
                    OutlinedTextField(
                        value = rawQrInput,
                        onValueChange = {
                            rawQrInput = it
                            if (it.contains("code") || it.length > 20) {
                                handleScannedPayload(it)
                            }
                        },
                        label = { Text("لصق محتوى رمز QR المباشر (JSON)") },
                        placeholder = { Text("{\"server_url\":\"...\",\"code\":\"...\"}") },
                        modifier = Modifier.fillMaxWidth(),
                        maxLines = 3,
                        shape = MaterialTheme.shapes.small
                    )

                    Spacer(modifier = Modifier.height(12.dp))

                    OutlinedButton(
                        onClick = onOpenSpikes,
                        modifier = Modifier.fillMaxWidth(),
                        shape = MaterialTheme.shapes.small
                    ) {
                        Icon(imageVector = Icons.Default.Build, contentDescription = null)
                        Spacer(modifier = Modifier.width(8.dp))
                        Text("لوحة القياس والتجارب الميدانية (Spikes)")
                    }
                }
            }
        }
    }
}

@Composable
fun ServerInfoDialog(
    serverUrl: String,
    onDismiss: () -> Unit,
    onDisconnect: () -> Unit,
    onUnpair: () -> Unit
) {
    val context = LocalContext.current
    val currentVersion = "2.0.0"
    val repoUrl = "https://github.com/DeloNest/Sanad"

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Text(text = "معلومات اتصال السيرفر والتحديثات", fontWeight = FontWeight.Bold)
        },
        text = {
            Column {
                Text(text = "أنت مقترن حالياً بالخادم المنزلي:", style = MaterialTheme.typography.bodyMedium)
                Spacer(modifier = Modifier.height(6.dp))
                Surface(
                    color = MaterialTheme.colorScheme.surfaceVariant,
                    shape = MaterialTheme.shapes.small,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = serverUrl,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(10.dp)
                    )
                }
                Spacer(modifier = Modifier.height(10.dp))
                Text(
                    text = "إصدار التطبيق الحالي: v$currentVersion",
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.primary
                )
                Spacer(modifier = Modifier.height(8.dp))
                OutlinedButton(
                    onClick = {
                        val obtainiumUri = android.net.Uri.parse("obtainium://add/$repoUrl")
                        val webUri = android.net.Uri.parse("$repoUrl/releases")
                        try {
                            val intent = Intent(Intent.ACTION_VIEW, obtainiumUri)
                            context.startActivity(intent)
                        } catch (_: Throwable) {
                            try {
                                val webIntent = Intent(Intent.ACTION_VIEW, webUri)
                                context.startActivity(webIntent)
                            } catch (_: Throwable) {}
                        }
                    },
                    modifier = Modifier.fillMaxWidth(),
                    shape = MaterialTheme.shapes.small
                ) {
                    Icon(
                        imageVector = Icons.Default.SystemUpdate,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text("إدارة التحديثات عبر Obtainium")
                }
                Spacer(modifier = Modifier.height(12.dp))
                Text(
                    text = "• قطع الاتصال: يوقف اتصال الـ WebSocket المؤقت.\n• إلغاء الاقتران: يحذف الجلسة والمفاتيح ويتطلب إعادة المسح.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) {
                Text("إغلاق")
            }
        },
        dismissButton = {
            Row {
                TextButton(onClick = onDisconnect) {
                    Text("قطع الاتصال")
                }
                Spacer(modifier = Modifier.width(4.dp))
                TextButton(
                    onClick = onUnpair,
                    colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error)
                ) {
                    Text("إلغاء الاقتران")
                }
            }
        }
    )
}
