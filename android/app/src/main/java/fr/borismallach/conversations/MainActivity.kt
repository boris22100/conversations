package fr.borismallach.conversations

import android.content.Intent
import android.graphics.Color as AndroidColor
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.graphics.toArgb
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import fr.borismallach.conversations.data.storage.SecureTokenStore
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

class MainActivity : ComponentActivity() {
    private val tokenStore by lazy { SecureTokenStore(applicationContext) }

    private val authViewModel: AuthViewModel by viewModels {
        AuthViewModel.factory(tokenStore)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (savedInstanceState == null) {
            handleOidcIntent(intent)
        }

        setContent {
            val uiState by authViewModel.uiState.collectAsStateWithLifecycle()
            val imageLoader = remember(authViewModel) {
                authViewModel.apiClient.createAuthenticatedImageLoader(applicationContext)
            }

            LaunchedEffect(Unit) {
                authViewModel.bootstrap()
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
                                    onSessionExpired = { authViewModel.logout() },
                                    onTokenRotated = { newTok -> authViewModel.updateSessionToken(newTok) },
                                    onUserUpdated = { updated -> authViewModel.updateCurrentUser(updated) },
                                ),
                            )
                            ChatScreen(
                                viewModel = chatViewModel,
                                darkTheme = uiState.darkTheme,
                                imageLoader = imageLoader,
                                resolveUrl = authViewModel.apiClient::resolveUrl,
                                onToggleTheme = authViewModel::toggleTheme,
                                onChangeServer = {
                                    chatViewModel.disconnect()
                                    authViewModel.goToServerSelect()
                                },
                                onLogout = {
                                    chatViewModel.disconnect()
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
        handleOidcIntent(intent)
    }

    private fun handleOidcIntent(intent: Intent?) {
        val uri = intent?.data ?: return
        val isCallback = uri.scheme == "conversations" &&
            uri.host == "auth" &&
            uri.path?.startsWith("/callback") == true
        if (!isCallback) return
        val code = uri.getQueryParameter("code")
        val error = uri.getQueryParameter("error")
        intent.data = null
        if (!code.isNullOrBlank() || !error.isNullOrBlank()) {
            authViewModel.onOidcCallback(code = code, error = error)
        }
    }
}
