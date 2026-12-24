package fr.borismallach.conversations

import android.content.Intent
import android.graphics.Color as AndroidColor
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.toArgb
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.ProcessLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import fr.borismallach.conversations.data.network.NetworkMonitor
import fr.borismallach.conversations.data.storage.SecureTokenStore
import fr.borismallach.conversations.push.NotificationHelper
import fr.borismallach.conversations.push.UnifiedPushManager
import fr.borismallach.conversations.security.purgeLocalMediaCaches
import fr.borismallach.conversations.sync.OutboxWorkScheduler
import fr.borismallach.conversations.ui.auth.AppRoute
import fr.borismallach.conversations.ui.auth.AuthCredentialsScreen
import fr.borismallach.conversations.ui.auth.AuthViewModel
import fr.borismallach.conversations.ui.auth.BootingScreen
import fr.borismallach.conversations.ui.auth.ServerSelectScreen
import fr.borismallach.conversations.ui.auth.TwoFactorScreen
import fr.borismallach.conversations.ui.auth.launchOidcCustomTab
import fr.borismallach.conversations.ui.chat.ChatScreen
import fr.borismallach.conversations.ui.chat.ChatViewModel
import fr.borismallach.conversations.ui.theme.ConversationsTheme
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val tokenStore by lazy { SecureTokenStore(applicationContext) }

    private val authViewModel: AuthViewModel by viewModels {
        AuthViewModel.factory(tokenStore)
    }

    private var pendingNotificationTarget by mutableStateOf<Pair<Int, Int>?>(null)
    private var pendingSharedText by mutableStateOf<String?>(null)
    private var pendingSharedUris by mutableStateOf<List<android.net.Uri>>(emptyList())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        NotificationHelper.ensureChannels(applicationContext)
        if (savedInstanceState == null) {
            handleIncomingIntent(intent)
        }

        setContent {
            val uiState by authViewModel.uiState.collectAsStateWithLifecycle()
            val scope = rememberCoroutineScope()
            val imageLoader = remember(authViewModel) {
                authViewModel.apiClient.createAuthenticatedImageLoader(applicationContext)
            }

            LaunchedEffect(Unit) {
                authViewModel.bootstrap()
            }

            LaunchedEffect(uiState.screenSecurityEnabled) {
                if (uiState.screenSecurityEnabled) {
                    window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
                } else {
                    window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
                }
            }

            LaunchedEffect(uiState.darkTheme) {
                val barStyle = if (uiState.darkTheme) {
                    SystemBarStyle.dark(AndroidColor.TRANSPARENT)
                } else {
                    SystemBarStyle.light(AndroidColor.TRANSPARENT, AndroidColor.TRANSPARENT)
                }
                enableEdgeToEdge(statusBarStyle = barStyle, navigationBarStyle = barStyle)
            }

            ConversationsTheme(darkTheme = uiState.darkTheme) {
                val toolbarArgb = ConversationsTheme.palette.bgSidebar.toArgb()

                when (uiState.route) {
                    AppRoute.BOOTING -> BootingScreen()

                    AppRoute.SERVER_SELECT -> ServerSelectScreen(
                        state = uiState,
                        onToggleTheme = authViewModel::toggleTheme,
                        onServerInputChange = authViewModel::updateServerInput,
                        onSubmitServer = authViewModel::submitServer,
                        onForgetServer = authViewModel::forgetServer,
                    )

                    AppRoute.AUTH -> AuthCredentialsScreen(
                        state = uiState,
                        onToggleTheme = authViewModel::toggleTheme,
                        onChangeServer = authViewModel::goToServerSelect,
                        onSelectTab = authViewModel::selectAuthTab,
                        onUsernameChange = authViewModel::updateUsername,
                        onPasswordChange = authViewModel::updatePassword,
                        onInviteCodeChange = authViewModel::updateInviteCode,
                        onSubmitLogin = authViewModel::submitLogin,
                        onSubmitRegister = authViewModel::submitRegister,
                        onStartOidc = {
                            val ok = launchOidcCustomTab(
                                context = this@MainActivity,
                                url = authViewModel.oidcLoginUrl(),
                                toolbarColorArgb = toolbarArgb,
                            )
                            if (!ok) {
                                authViewModel.showError("Aucun navigateur compatible trouvé pour ouvrir le SSO.")
                            }
                        },
                    )

                    AppRoute.TWO_FACTOR -> TwoFactorScreen(
                        state = uiState,
                        onToggleTheme = authViewModel::toggleTheme,
                        onCodeChange = authViewModel::updateTotpCode,
                        onToggleBackupMode = authViewModel::toggleBackupCodeMode,
                        onSubmit = authViewModel::submitTwoFactor,
                        onCancel = authViewModel::cancelTwoFactor,
                    )

                    AppRoute.AUTHENTICATED -> {
                        val currentUser = uiState.currentUser
                        if (currentUser != null) {
                            val chatViewModel: ChatViewModel = viewModel(
                                key = "${uiState.activeServerUrl}:${currentUser.id}",
                                factory = ChatViewModel.factory(
                                    apiClient = authViewModel.apiClient,
                                    storage = tokenStore,
                                    currentUser = currentUser,
                                    onSessionExpired = {
                                        NotificationHelper.clearAllStackedHistory()
                                        purgeLocalMediaCaches(applicationContext.cacheDir, imageLoader)
                                        authViewModel.logout()
                                    },
                                    onTokenRotated = { newTok -> authViewModel.updateSessionToken(newTok) },
                                    onUserUpdated = { updated -> authViewModel.updateCurrentUser(updated) },
                                    onScheduleOutboxWork = { OutboxWorkScheduler.enqueue(applicationContext) },
                                ),
                            )

                            // Cycle de vie global de l'app (ne coupe pas le WS sur rotation d'écran)
                            DisposableEffect(chatViewModel) {
                                val processLifecycle = ProcessLifecycleOwner.get().lifecycle
                                val observer = LifecycleEventObserver { _, event ->
                                    when (event) {
                                        Lifecycle.Event.ON_START -> chatViewModel.onAppForeground()
                                        Lifecycle.Event.ON_STOP -> chatViewModel.onAppBackground()
                                        else -> Unit
                                    }
                                }
                                processLifecycle.addObserver(observer)

                                val netMonitor = NetworkMonitor(
                                    context = applicationContext,
                                    onNetworkBecameAvailable = { chatViewModel.onNetworkAvailable() },
                                    onConnectivityChanged = { online -> chatViewModel.onConnectivityChanged(online) },
                                )
                                netMonitor.start()

                                onDispose {
                                    processLifecycle.removeObserver(observer)
                                    netMonitor.stop()
                                }
                            }

                            LaunchedEffect(uiState.activeServerUrl, currentUser.id) {
                                UnifiedPushManager.refreshIfConfigured(
                                    context = applicationContext,
                                    storage = tokenStore,
                                    apiClient = authViewModel.apiClient,
                                )
                            }

                            val notifTarget = pendingNotificationTarget
                            LaunchedEffect(notifTarget, chatViewModel) {
                                if (notifTarget != null) {
                                    pendingNotificationTarget = null
                                    chatViewModel.openNotificationTarget(notifTarget.first, notifTarget.second)
                                }
                            }

                            val sharedTxt = pendingSharedText
                            LaunchedEffect(sharedTxt, chatViewModel) {
                                if (!sharedTxt.isNullOrBlank()) {
                                    pendingSharedText = null
                                    chatViewModel.updateComposerText(sharedTxt)
                                }
                            }

                            val sharedUris = pendingSharedUris
                            LaunchedEffect(sharedUris, chatViewModel) {
                                if (sharedUris.isNotEmpty()) {
                                    pendingSharedUris = emptyList()
                                    sharedUris.forEach { uri ->
                                        fr.borismallach.conversations.ui.chat.readPickedUri(applicationContext, uri)
                                            .map { f -> fr.borismallach.conversations.ui.chat.stripExifAndCompressImage(f) }
                                            .onSuccess { f -> chatViewModel.uploadAttachment(f.filename, f.mimeType, f.bytes, isVoice = false) }
                                            .onFailure { err -> chatViewModel.showError(err.localizedMessage ?: "Partage impossible.") }
                                    }
                                }
                            }

                            ChatScreen(
                                viewModel = chatViewModel,
                                darkTheme = uiState.darkTheme,
                                imageLoader = imageLoader,
                                resolveUrl = authViewModel.apiClient::resolveUrl,
                                onToggleTheme = authViewModel::toggleTheme,
                                onDisableUnifiedPush = {
                                    scope.launch {
                                        UnifiedPushManager.disable(
                                            context = applicationContext,
                                            storage = tokenStore,
                                            apiClient = authViewModel.apiClient,
                                        )
                                    }
                                },
                                onToggleDiscreetNotifications = { enabled ->
                                    scope.launch {
                                        UnifiedPushManager.setDiscreetMode(
                                            context = applicationContext,
                                            storage = tokenStore,
                                            apiClient = authViewModel.apiClient,
                                            discreet = enabled,
                                        )
                                    }
                                },
                                screenSecurityEnabled = uiState.screenSecurityEnabled,
                                onToggleScreenSecurity = authViewModel::setScreenSecurity,
                                onChangeServer = {
                                    chatViewModel.disconnect()
                                    NotificationHelper.clearAllStackedHistory()
                                    purgeLocalMediaCaches(applicationContext.cacheDir, imageLoader)
                                    authViewModel.goToServerSelect()
                                },
                                onLogout = {
                                    chatViewModel.disconnect()
                                    NotificationHelper.clearAllStackedHistory()
                                    purgeLocalMediaCaches(applicationContext.cacheDir, imageLoader)
                                    authViewModel.logout()
                                },
                            )
                        } else {
                            BootingScreen()
                        }
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIncomingIntent(intent)
    }

    private fun handleIncomingIntent(intent: Intent?) {
        if (intent == null) return

        when (intent.action) {
            Intent.ACTION_SEND -> {
                val txt = intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()
                val streamUri = if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU) {
                    intent.getParcelableExtra(Intent.EXTRA_STREAM, android.net.Uri::class.java)
                } else {
                    @Suppress("DEPRECATION")
                    intent.getParcelableExtra(Intent.EXTRA_STREAM)
                }
                if (!txt.isNullOrBlank()) pendingSharedText = txt
                if (streamUri != null) pendingSharedUris = listOf(streamUri)
                if (!txt.isNullOrBlank() || streamUri != null) return
            }
            Intent.ACTION_SEND_MULTIPLE -> {
                val uris = if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU) {
                    intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM, android.net.Uri::class.java)
                } else {
                    @Suppress("DEPRECATION")
                    intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM)
                }
                if (!uris.isNullOrEmpty()) {
                    pendingSharedUris = uris.filterNotNull().take(10)
                    return
                }
            }
        }

        val notifChannelId = intent.getIntExtra(NotificationHelper.EXTRA_CHANNEL_ID, 0)
        if (notifChannelId > 0) {
            val notifSpaceId = intent.getIntExtra(NotificationHelper.EXTRA_SPACE_ID, 1).coerceAtLeast(1)
            pendingNotificationTarget = notifSpaceId to notifChannelId
            intent.removeExtra(NotificationHelper.EXTRA_CHANNEL_ID)
            intent.removeExtra(NotificationHelper.EXTRA_SPACE_ID)
            return
        }

        val uri = intent.data ?: return
        // Callback OIDC : scheme custom (repli) ou App Links HTTPS vérifié (recommandé).
        val isCustomSchemeCallback = uri.scheme == "conversations" &&
            uri.host == "auth" &&
            uri.path?.startsWith("/callback") == true
        val isAppLinksCallback = uri.scheme == "https" &&
            uri.host?.isNotEmpty() == true &&
            uri.path?.startsWith("/auth/callback") == true
        if (!isCustomSchemeCallback && !isAppLinksCallback) return
        val code = uri.getQueryParameter("code")
        val error = uri.getQueryParameter("error")
        intent.data = null
        if (!code.isNullOrBlank() || !error.isNullOrBlank()) {
            authViewModel.onOidcCallback(code = code, error = error)
        }
    }
}
