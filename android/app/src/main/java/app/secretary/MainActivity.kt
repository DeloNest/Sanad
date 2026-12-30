package app.secretary

import android.Manifest
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.util.Log
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Build
import androidx.compose.material.icons.filled.ContentPaste
import androidx.compose.material.icons.filled.Dns
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.Key
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.lifecycleScope
import app.secretary.contacts.ContactsSyncManager
import app.secretary.core.network.ConversationRepository
import app.secretary.core.network.ConversationStore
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
import app.secretary.ui.ConversationsDrawerSection
import app.secretary.ui.HostAdminScreen
import app.secretary.ui.PoliciesScreen
import app.secretary.ui.SettingsScreen
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import app.secretary.ui.theme.LocalSanadGlassChrome
import app.secretary.ui.theme.SanadFontChoice
import app.secretary.ui.theme.SanadGlassStyle
import app.secretary.ui.theme.SanadTheme
import app.secretary.ui.theme.SanadThemeMode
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
    private var pendingSharedText by mutableStateOf<String?>(null)
    private var pendingSharedUri by mutableStateOf<Uri?>(null)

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
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        runCatching { ConversationStore.init(this) }
        runCatching { OutboxSyncWorker.schedulePeriodicSync(this) }
        runCatching { checkNotificationAccess() }
        runCatching {
            if (SessionManager.hasSession(this)) {
                connectWithSavedSession()
            }
        }
        handleIncomingShareIntent(intent)

        setContent {
            var availableUpdate by remember { mutableStateOf<AppUpdateInfo?>(null) }
            var updateDownloadPct by remember { mutableStateOf<Int?>(null) }

            LaunchedEffect(Unit) {
                requestAppPermissions()
                runCatching {
                    AppUpdater.checkForUpdate(this@MainActivity).onSuccess { info ->
                        if (info.updateAvailable) availableUpdate = info
                    }
                }
            }

            val themePrefs = remember { getSharedPreferences("sanad_theme_prefs", MODE_PRIVATE) }
            var themeMode by remember {
                val saved = themePrefs.getString("theme_mode", null)
                val initial = if (saved != null) {
                    SanadThemeMode.fromPref(saved)
                } else if (themePrefs.getBoolean("dark_theme", true)) {
                    SanadThemeMode.DARK
                } else {
                    SanadThemeMode.LIGHT
                }
                mutableStateOf(initial)
            }
            var glassStyle by remember {
                mutableStateOf(SanadGlassStyle.fromPref(themePrefs.getString("glass_style", null)))
            }
            var fontChoice by remember {
                mutableStateOf(SanadFontChoice.fromPref(themePrefs.getString("font_choice", null)))
            }

            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
                SanadTheme(themeMode = themeMode, glassStyle = glassStyle, fontChoice = fontChoice) {
                    val glassChrome = LocalSanadGlassChrome.current
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .background(
                                Brush.linearGradient(
                                    colors = listOf(
                                        glassChrome.ambientStart,
                                        glassChrome.ambientMid,
                                        glassChrome.ambientEnd
                                    )
                                )
                            )
                    ) {
                    Surface(
                        modifier = Modifier.fillMaxSize(),
                        color = Color.Transparent
                    ) {
                        val bioPrefs = remember { getSharedPreferences("sanad_security_prefs", MODE_PRIVATE) }
                        var isBioUnlocked by remember { mutableStateOf(!bioPrefs.getBoolean("biometric_lock", false)) }

                        fun promptBioUnlock() {
                            val authenticators = BiometricManager.Authenticators.BIOMETRIC_STRONG or
                                BiometricManager.Authenticators.DEVICE_CREDENTIAL
                            val canAuth = runCatching {
                                BiometricManager.from(this@MainActivity).canAuthenticate(authenticators)
                            }.getOrDefault(BiometricManager.BIOMETRIC_ERROR_NO_HARDWARE)
                            if (canAuth != BiometricManager.BIOMETRIC_SUCCESS) {
                                isBioUnlocked = true
                                return
                            }
                            runCatching {
                                val prompt = BiometricPrompt(
                                    this@MainActivity,
                                    ContextCompat.getMainExecutor(this@MainActivity),
                                    object : BiometricPrompt.AuthenticationCallback() {
                                        override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                                            isBioUnlocked = true
                                        }
                                    }
                                )
                                val info = BiometricPrompt.PromptInfo.Builder()
                                    .setTitle("فتح تطبيق سند")
                                    .setSubtitle("تحقق بالبصمة أو رمز الجهاز للمتابعة")
                                    .setAllowedAuthenticators(authenticators)
                                    .build()
                                prompt.authenticate(info)
                            }.onFailure { isBioUnlocked = true }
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
                                        modifier = Modifier.size(64.dp).clip(RoundedCornerShape(12.dp))
                                    )
                                    Text("سند مقفل بالبصمة", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                                    Button(onClick = { promptBioUnlock() }, shape = RoundedCornerShape(8.dp)) {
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
                            val convRepo = remember(wsClient) {
                                ConversationRepository(wsClient.serverUrl) { wsClient.token }
                            }
                            val openConversation: (String?) -> Unit = { id ->
                                ConversationStore.setActive(this@MainActivity, id)
                                selectedTab = 0
                                uiScope.launch { drawerState.close() }
                            }

                            ModalNavigationDrawer(
                                drawerState = drawerState,
                                drawerContent = {
                                    ModalDrawerSheet(
                                        drawerContainerColor = MaterialTheme.colorScheme.surfaceVariant,
                                        drawerContentColor = MaterialTheme.colorScheme.onSurface,
                                        drawerShape = RoundedCornerShape(0.dp),
                                        modifier = Modifier.width(300.dp)
                                    ) {
                                        Column(
                                            modifier = Modifier
                                                .fillMaxSize()
                                                .statusBarsPadding()
                                                .navigationBarsPadding()
                                                .padding(horizontal = 14.dp, vertical = 14.dp),
                                            verticalArrangement = Arrangement.spacedBy(10.dp)
                                        ) {
                                            Row(
                                                modifier = Modifier.fillMaxWidth(),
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
                                                        modifier = Modifier.size(28.dp).clip(RoundedCornerShape(7.dp))
                                                    )
                                                    Text(
                                                        text = "سند",
                                                        style = MaterialTheme.typography.titleMedium,
                                                        fontWeight = FontWeight.Bold
                                                    )
                                                }
                                                Text(
                                                    text = "v${AppUpdater.getCurrentVersion(this@MainActivity)}",
                                                    style = MaterialTheme.typography.labelSmall,
                                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                                )
                                            }

                                            // زر محادثة جديدة مطابق للسايدبار في الويب (Zen Warm Stone)
                                            Button(
                                                onClick = { openConversation(null) },
                                                modifier = Modifier.fillMaxWidth().height(42.dp),
                                                shape = RoundedCornerShape(8.dp)
                                            ) {
                                                Icon(Icons.Default.Add, contentDescription = null, modifier = Modifier.size(18.dp))
                                                Spacer(Modifier.width(6.dp))
                                                Text("محادثة جديدة", style = MaterialTheme.typography.labelLarge)
                                            }

                                            ConversationsDrawerSection(
                                                repo = convRepo,
                                                onOpen = openConversation,
                                                modifier = Modifier.weight(1f)
                                            )

                                            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)

                                            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                                NavigationDrawerItem(
                                                    label = { Text("التطبيقات والربط", style = MaterialTheme.typography.bodyMedium) },
                                                    selected = selectedTab == 1,
                                                    onClick = {
                                                        selectedTab = 1
                                                        uiScope.launch { drawerState.close() }
                                                    },
                                                    icon = { Icon(Icons.Default.Shield, contentDescription = null, modifier = Modifier.size(18.dp)) },
                                                    shape = RoundedCornerShape(8.dp)
                                                )
                                                NavigationDrawerItem(
                                                    label = { Text("إدارة الخادم والتشخيص", style = MaterialTheme.typography.bodyMedium) },
                                                    selected = selectedTab == 3,
                                                    onClick = {
                                                        selectedTab = 3
                                                        uiScope.launch { drawerState.close() }
                                                    },
                                                    icon = { Icon(Icons.Default.Dns, contentDescription = null, modifier = Modifier.size(18.dp)) },
                                                    shape = RoundedCornerShape(8.dp)
                                                )
                                                NavigationDrawerItem(
                                                    label = { Text("الإعدادات", style = MaterialTheme.typography.bodyMedium) },
                                                    selected = selectedTab == 2,
                                                    onClick = {
                                                        selectedTab = 2
                                                        uiScope.launch { drawerState.close() }
                                                    },
                                                    icon = { Icon(Icons.Default.Settings, contentDescription = null, modifier = Modifier.size(18.dp)) },
                                                    shape = RoundedCornerShape(8.dp)
                                                )
                                            }
                                        }
                                    }
                                }
                            ) {
                                Box(
                                    modifier = Modifier
                                        .fillMaxSize()
                                        .background(Color.Transparent)
                                        .navigationBarsPadding()
                                        .imePadding()
                                ) {
                                    when (selectedTab) {
                                        0 -> ChatScreen(
                                            wsClient = wsClient,
                                            onOpenDrawer = { uiScope.launch { drawerState.open() } },
                                            onNewChat = { openConversation(null) },
                                            isNotificationAccessGranted = isNotificationAccessGranted,
                                            onOpenNotificationSettings = { openNotificationSettingsSafely() },
                                            pendingSharedText = pendingSharedText,
                                            onSharedTextConsumed = { pendingSharedText = null },
                                            pendingSharedUri = pendingSharedUri,
                                            onSharedUriConsumed = { pendingSharedUri = null }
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
                                            isDarkTheme = themeMode != SanadThemeMode.LIGHT,
                                            themeMode = themeMode,
                                            glassStyle = glassStyle,
                                            fontChoice = fontChoice,
                                            onBack = { selectedTab = 0 },
                                            onToggleDarkTheme = { enabled ->
                                                val next = if (enabled) SanadThemeMode.DARK else SanadThemeMode.LIGHT
                                                val nextStyle = if (enabled) SanadGlassStyle.VISION else SanadGlassStyle.LIGHT
                                                themeMode = next
                                                glassStyle = nextStyle
                                                themePrefs.edit()
                                                    .putBoolean("dark_theme", enabled)
                                                    .putString("theme_mode", next.prefValue)
                                                    .putString("glass_style", nextStyle.prefValue)
                                                    .apply()
                                            },
                                            onSelectThemeMode = { next ->
                                                themeMode = next
                                                themePrefs.edit()
                                                    .putString("theme_mode", next.prefValue)
                                                    .putBoolean("dark_theme", next != SanadThemeMode.LIGHT)
                                                    .apply()
                                            },
                                            onSelectGlassStyle = { nextStyle ->
                                                glassStyle = nextStyle
                                                themeMode = if (nextStyle == SanadGlassStyle.LIGHT) SanadThemeMode.LIGHT else SanadThemeMode.DARK
                                                themePrefs.edit()
                                                    .putString("glass_style", nextStyle.prefValue)
                                                    .putString("theme_mode", themeMode.prefValue)
                                                    .putBoolean("dark_theme", nextStyle != SanadGlassStyle.LIGHT)
                                                    .apply()
                                            },
                                            onSelectFontChoice = { next ->
                                                fontChoice = next
                                                themePrefs.edit().putString("font_choice", next.prefValue).apply()
                                            },
                                            onOpenNotificationSettings = { openNotificationSettingsSafely() },
                                            onSyncAll = { performFullSync() },
                                            onUnpair = {
                                                execCommandsJob?.cancel()
                                                SanadConnectionHub.disconnectAndClear(this@MainActivity)
                                                activeWsClient = null
                                                Toast.makeText(this@MainActivity, "تم فك ارتباط الجهاز", Toast.LENGTH_SHORT).show()
                                            }
                                        )
                                        3 -> HostAdminScreen(
                                            serverUrl = wsClient.serverUrl,
                                            token = wsClient.token,
                                            onBack = { selectedTab = 0 }
                                        )
                                    }
                                }
                            }
                        } else {
                            PairingScreen(
                                savedServerUrl = SessionManager.getServerUrl(this@MainActivity),
                                isBusy = isPairingBusy,
                                errorMessage = pairingErrorMsg,
                                onPair = { serverUrl, code -> performPairing(serverUrl, code) },
                                onOpenSpikes = {
                                    runCatching { startActivity(Intent(this@MainActivity, SpikeActivity::class.java)) }
                                }
                            )
                        }

                        val upd = availableUpdate
                        if (upd != null && !upd.apkDownloadUrl.isNullOrBlank()) {
                            val updScope = rememberCoroutineScope()
                            AlertDialog(
                                onDismissRequest = { if (updateDownloadPct == null) availableUpdate = null },
                                containerColor = MaterialTheme.colorScheme.surface,
                                shape = RoundedCornerShape(10.dp),
                                title = { Text("يتوفر تحديث جديد (v${upd.latestVersion})") },
                                text = {
                                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                        Text(
                                            text = if (updateDownloadPct != null) {
                                                "جاري تنزيل التحديث... ${updateDownloadPct}%"
                                            } else {
                                                "إصدارك الحالي v${upd.currentVersion}. يمكنك التحديث الآن مباشرة."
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
                                        shape = RoundedCornerShape(8.dp),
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
    }

    private fun openNotificationSettingsSafely() {
        runCatching {
            startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
        }.onFailure {
            Toast.makeText(this, "افتح إعدادات النظام -> الوصول للإشعارات -> سند", Toast.LENGTH_LONG).show()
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

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIncomingShareIntent(intent)
    }

    private fun handleIncomingShareIntent(intent: Intent?) {
        val widgetAction = intent?.getStringExtra(app.secretary.widget.SanadQuickWidgetProvider.EXTRA_WIDGET_ACTION)
        if (widgetAction == app.secretary.widget.SanadQuickWidgetProvider.ACTION_BRIEFING) {
            pendingSharedText = "عطني إيجاز اليوم المختصر: الرسائل، البريد، والمواعيد"
            return
        }
        if (intent?.action != Intent.ACTION_SEND) return
        val mime = intent.type.orEmpty()
        if (mime.startsWith("text/")) {
            val shared = intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()
            if (!shared.isNullOrBlank()) {
                pendingSharedText = shared
            }
        } else {
            val uri: Uri? = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
            } else {
                @Suppress("DEPRECATION")
                intent.getParcelableExtra(Intent.EXTRA_STREAM)
            }
            if (uri != null) {
                pendingSharedUri = uri
            }
        }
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
                runCatching { ContactsSyncManager.syncDeviceContacts(this@MainActivity) }
                runCatching { SmsSyncManager.syncInboxSms(this@MainActivity, limit = 50) }
                runCatching { OutboxSyncWorker.enqueueImmediateSync(this@MainActivity) }
            } catch (t: Throwable) {
                Log.e("MainActivity", "FullSync error", t)
            }
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        execCommandsJob?.cancel()
    }
}

@Composable
fun PairingScreen(
    savedServerUrl: String,
    isBusy: Boolean = false,
    errorMessage: String? = null,
    onPair: (serverUrl: String, code: String) -> Unit,
    onOpenSpikes: () -> Unit
) {
    val context = LocalContext.current
    var serverUrl by remember { mutableStateOf(savedServerUrl.trim()) }
    var pairingCode by remember { mutableStateOf("") }
    var showAdvancedOptions by remember { mutableStateOf(false) }
    var rawQrInput by remember { mutableStateOf("") }

    fun handleScannedPayload(payload: String) {
        val clean = payload.trim()
        runCatching {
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
        }
        val codeOnly = clean.replace(" ", "").replace("-", "").uppercase()
        pairingCode = codeOnly
        if (serverUrl.isNotBlank()) {
            onPair(serverUrl, codeOnly)
        }
    }

    val gmsScanner = remember {
        runCatching {
            val options = GmsBarcodeScannerOptions.Builder()
                .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
                .build()
            GmsBarcodeScanning.getClient(context, options)
        }.getOrNull()
    }

    val galleryPickerLauncher = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            runCatching {
                val inputStream = context.contentResolver.openInputStream(uri)
                val bitmap = BitmapFactory.decodeStream(inputStream)
                inputStream?.close()
                if (bitmap != null) {
                    val intArray = IntArray(bitmap.width * bitmap.height)
                    bitmap.getPixels(intArray, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
                    val source = RGBLuminanceSource(bitmap.width, bitmap.height, intArray)
                    val binaryBitmap = BinaryBitmap(HybridBinarizer(source))
                    val text = MultiFormatReader().decode(binaryBitmap)?.text
                    if (!text.isNullOrBlank()) {
                        handleScannedPayload(text)
                    } else {
                        Toast.makeText(context, "لم يتم العثور على رمز QR صالح في الصورة", Toast.LENGTH_LONG).show()
                    }
                }
            }.onFailure { e ->
                Toast.makeText(context, "فشل فحص الصورة: ${e.message}", Toast.LENGTH_SHORT).show()
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .statusBarsPadding()
            .navigationBarsPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 24.dp, vertical = 28.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Spacer(modifier = Modifier.height(12.dp))
        Image(
            painter = painterResource(id = R.mipmap.ic_launcher),
            contentDescription = "سند",
            modifier = Modifier
                .size(56.dp)
                .clip(RoundedCornerShape(12.dp))
        )

        Spacer(modifier = Modifier.height(16.dp))

        Text(
            text = "ربط الهاتف بخادم سند",
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onBackground
        )

        Spacer(modifier = Modifier.height(6.dp))

        Text(
            text = "افتح لوحة خادم سند في المتصفح ثم امسح رمز QR أو أدخل عنوان الخادم والرمز يدوياً.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.Center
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
                shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.errorContainer
            ) {
                Text(
                    text = errorMessage,
                    color = MaterialTheme.colorScheme.onErrorContainer,
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.padding(12.dp)
                )
            }
        }

        Button(
            enabled = !isBusy,
            onClick = {
                if (gmsScanner != null) {
                    runCatching {
                        gmsScanner.startScan()
                            .addOnSuccessListener { barcode ->
                                val raw = barcode.rawValue ?: barcode.displayValue
                                if (!raw.isNullOrBlank()) handleScannedPayload(raw)
                            }
                            .addOnFailureListener {
                                galleryPickerLauncher.launch("image/*")
                            }
                    }.onFailure { galleryPickerLauncher.launch("image/*") }
                } else {
                    galleryPickerLauncher.launch("image/*")
                }
            },
            modifier = Modifier.fillMaxWidth().height(48.dp),
            shape = RoundedCornerShape(8.dp)
        ) {
            Icon(Icons.Default.QrCodeScanner, contentDescription = null, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(8.dp))
            Text("مسح رمز QR بالكاميرا", style = MaterialTheme.typography.labelLarge)
        }

        Spacer(modifier = Modifier.height(10.dp))

        OutlinedButton(
            onClick = { galleryPickerLauncher.launch("image/*") },
            modifier = Modifier.fillMaxWidth().height(44.dp),
            shape = RoundedCornerShape(8.dp)
        ) {
            Icon(Icons.Default.Image, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            Text("اختيار صورة الباركود من الاستوديو")
        }

        Spacer(modifier = Modifier.height(22.dp))

        Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            HorizontalDivider(modifier = Modifier.weight(1f), color = MaterialTheme.colorScheme.outlineVariant)
            Text(
                text = " أو الإدخال اليدوي ",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            HorizontalDivider(modifier = Modifier.weight(1f), color = MaterialTheme.colorScheme.outlineVariant)
        }

        Spacer(modifier = Modifier.height(18.dp))

        OutlinedTextField(
            value = serverUrl,
            onValueChange = { serverUrl = it },
            label = { Text("عنوان الخادم (Server URL)") },
            placeholder = { Text("http://192.168.1.10:8000") },
            leadingIcon = { Icon(Icons.Default.Dns, contentDescription = null, modifier = Modifier.size(18.dp)) },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            shape = RoundedCornerShape(8.dp)
        )

        Spacer(modifier = Modifier.height(12.dp))

        OutlinedTextField(
            value = pairingCode,
            onValueChange = { pairingCode = it.uppercase() },
            label = { Text("رمز الاقتران") },
            placeholder = { Text("4A8B9C1D2E3F4051") },
            leadingIcon = { Icon(Icons.Default.Key, contentDescription = null, modifier = Modifier.size(18.dp)) },
            trailingIcon = {
                IconButton(onClick = {
                    runCatching {
                        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                        val clip = clipboard.primaryClip
                        if (clip != null && clip.itemCount > 0) {
                            handleScannedPayload(clip.getItemAt(0).text?.toString() ?: "")
                        }
                    }
                }) {
                    Icon(Icons.Default.ContentPaste, contentDescription = "لصق", modifier = Modifier.size(18.dp))
                }
            },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            shape = RoundedCornerShape(8.dp)
        )

        Spacer(modifier = Modifier.height(16.dp))

        FilledTonalButton(
            onClick = { onPair(serverUrl, pairingCode) },
            modifier = Modifier.fillMaxWidth().height(46.dp),
            shape = RoundedCornerShape(8.dp),
            enabled = !isBusy && serverUrl.isNotBlank() && pairingCode.isNotBlank()
        ) {
            Icon(Icons.Default.Link, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            Text("إتمام الاقتران وحفظ الجلسة", style = MaterialTheme.typography.labelLarge)
        }

        Spacer(modifier = Modifier.height(20.dp))

        TextButton(onClick = { showAdvancedOptions = !showAdvancedOptions }) {
            Text(
                text = if (showAdvancedOptions) "إخفاء الخيارات المتقدمة" else "خيارات متقدمة ولصق QR",
                style = MaterialTheme.typography.labelMedium
            )
        }

        AnimatedVisibility(visible = showAdvancedOptions) {
            Column(
                modifier = Modifier.fillMaxWidth().padding(top = 8.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                OutlinedTextField(
                    value = rawQrInput,
                    onValueChange = {
                        rawQrInput = it
                        if (it.contains("code") || it.length > 20) handleScannedPayload(it)
                    },
                    label = { Text("لصق محتوى رمز QR (JSON)") },
                    modifier = Modifier.fillMaxWidth(),
                    maxLines = 3,
                    shape = RoundedCornerShape(8.dp)
                )
                OutlinedButton(
                    onClick = onOpenSpikes,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(8.dp)
                ) {
                    Icon(Icons.Default.Build, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(8.dp))
                    Text("أدوات القياس والتجارب الميدانية")
                }
            }
        }
    }
}
