package fr.borismallach.conversations.ui.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import fr.borismallach.conversations.data.model.AuthRequest
import fr.borismallach.conversations.data.model.AuthResponse
import fr.borismallach.conversations.data.model.SpaceDto
import fr.borismallach.conversations.data.model.UserProfile
import fr.borismallach.conversations.data.network.ApiException
import fr.borismallach.conversations.data.network.ConversationsApiClient
import fr.borismallach.conversations.data.storage.SessionStorage
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.encodeToString

enum class AppRoute {
    BOOTING,
    SERVER_SELECT,
    AUTH,
    TWO_FACTOR,
    AUTHENTICATED,
}

enum class AuthTab {
    LOGIN,
    REGISTER,
}

data class AuthUiState(
    val route: AppRoute = AppRoute.BOOTING,
    val darkTheme: Boolean = true,
    val serverInput: String = "",
    val activeServerUrl: String = "",
    val savedServers: List<String> = emptyList(),
    val authTab: AuthTab = AuthTab.LOGIN,
    val needsSetup: Boolean = false,
    val oidcEnabled: Boolean = false,
    val oidcProviderName: String = "SSO",
    val username: String = "",
    val password: String = "",
    val inviteCode: String = "",
    val totpCode: String = "",
    val useBackupCode: Boolean = false,
    val currentUser: UserProfile? = null,
    val spaces: List<SpaceDto> = emptyList(),
    val isLoading: Boolean = false,
    val errorMessage: String? = null,
    val infoMessage: String? = null,
    val offlineBootstrap: Boolean = false,
    val screenSecurityEnabled: Boolean = false,
    val biometricLockEnabled: Boolean = false,
)

class AuthViewModel(
    private val storage: SessionStorage,
    private val allowCleartextForTests: Boolean = false,
) : ViewModel() {
    internal var clockMs: () -> Long = { System.currentTimeMillis() }
    private var oidcFlowExpiresAtMs: Long = 0L

    @Volatile
    private var currentBaseUrl: String = storage.serverUrl

    @Volatile
    private var currentToken: String? = storage.getAccessToken()

    private var bootstrapped = false

    val apiClient: ConversationsApiClient = ConversationsApiClient(
        baseUrlProvider = { currentBaseUrl },
        tokenProvider = { currentToken },
        allowCleartextForTests = allowCleartextForTests,
    )

    private val _uiState = MutableStateFlow(
        AuthUiState(
            darkTheme = storage.darkTheme,
            screenSecurityEnabled = storage.screenSecurityEnabled,
            biometricLockEnabled = storage.biometricLockEnabled,
            serverInput = storage.serverUrl,
            activeServerUrl = storage.serverUrl,
            savedServers = storage.getSavedServers(),
        ),
    )
    val uiState: StateFlow<AuthUiState> = _uiState.asStateFlow()

    fun bootstrap(): Job = viewModelScope.launch {
        if (bootstrapped) return@launch
        bootstrapped = true

        val savedUrl = storage.serverUrl.trim().trimEnd('/')
        val savedServers = storage.getSavedServers()
        val savedToken = storage.getAccessToken()

        if (savedUrl.isBlank()) {
            _uiState.update {
                it.copy(
                    route = AppRoute.SERVER_SELECT,
                    savedServers = savedServers,
                    isLoading = false,
                )
            }
            return@launch
        }

        currentBaseUrl = savedUrl
        currentToken = savedToken
        _uiState.update {
            it.copy(
                activeServerUrl = savedUrl,
                serverInput = savedUrl,
                savedServers = savedServers,
                isLoading = true,
                errorMessage = null,
            )
        }

        if (savedToken.isNullOrBlank()) {
            val (setupNeeded, oidcOk, oidcName) = probeServerCapabilities(savedUrl)
            _uiState.update {
                it.copy(
                    route = AppRoute.AUTH,
                    needsSetup = setupNeeded,
                    oidcEnabled = oidcOk,
                    oidcProviderName = oidcName,
                    authTab = if (setupNeeded) AuthTab.REGISTER else AuthTab.LOGIN,
                    isLoading = false,
                )
            }
            return@launch
        }

        try {
            val me = apiClient.getMe()
            persistCachedUser(me)
            val spaces = runCatching { apiClient.getSpaces() }.getOrDefault(emptyList())
            _uiState.update {
                it.copy(
                    route = AppRoute.AUTHENTICATED,
                    currentUser = me,
                    spaces = spaces,
                    isLoading = false,
                    offlineBootstrap = false,
                    errorMessage = null,
                )
            }
        } catch (e: ApiException) {
            if (e.statusCode == 401) {
                storage.clearAccessToken()
                storage.cachedUserJson = ""
                currentToken = null
                val (setupNeeded, oidcOk, oidcName) = probeServerCapabilities(savedUrl)
                _uiState.update {
                    it.copy(
                        route = AppRoute.AUTH,
                        needsSetup = setupNeeded,
                        oidcEnabled = oidcOk,
                        oidcProviderName = oidcName,
                        authTab = if (setupNeeded) AuthTab.REGISTER else AuthTab.LOGIN,
                        isLoading = false,
                        offlineBootstrap = false,
                        errorMessage = "Ta session a expiré. Reconnecte-toi.",
                    )
                }
            } else {
                val cached = loadCachedUser()
                if (cached != null) {
                    _uiState.update {
                        it.copy(
                            route = AppRoute.AUTHENTICATED,
                            currentUser = cached,
                            spaces = emptyList(),
                            isLoading = false,
                            offlineBootstrap = true,
                            errorMessage = null,
                        )
                    }
                } else {
                    _uiState.update {
                        it.copy(
                            route = AppRoute.AUTH,
                            isLoading = false,
                            errorMessage = e.message,
                        )
                    }
                }
            }
        } catch (e: Exception) {
            val cached = loadCachedUser()
            if (cached != null) {
                _uiState.update {
                    it.copy(
                        route = AppRoute.AUTHENTICATED,
                        currentUser = cached,
                        spaces = emptyList(),
                        isLoading = false,
                        offlineBootstrap = true,
                        errorMessage = null,
                    )
                }
            } else {
                _uiState.update {
                    it.copy(
                        route = AppRoute.AUTH,
                        isLoading = false,
                        errorMessage = formatNetworkError(e),
                    )
                }
            }
        }
    }

    fun toggleTheme() {
        val next = !_uiState.value.darkTheme
        storage.darkTheme = next
        _uiState.update { it.copy(darkTheme = next) }
    }

    fun updateServerInput(value: String) {
        _uiState.update { it.copy(serverInput = value, errorMessage = null) }
    }

    fun updateUsername(value: String) {
        _uiState.update { it.copy(username = value, errorMessage = null) }
    }

    fun updatePassword(value: String) {
        _uiState.update { it.copy(password = value, errorMessage = null) }
    }

    fun updateInviteCode(value: String) {
        _uiState.update { it.copy(inviteCode = value, errorMessage = null) }
    }

    fun updateTotpCode(value: String) {
        _uiState.update { it.copy(totpCode = value, errorMessage = null) }
    }

    fun toggleBackupCodeMode() {
        _uiState.update {
            it.copy(
                useBackupCode = !it.useBackupCode,
                totpCode = "",
                errorMessage = null,
            )
        }
    }

    fun selectAuthTab(tab: AuthTab) {
        _uiState.update { it.copy(authTab = tab, errorMessage = null, infoMessage = null) }
    }

    fun showError(message: String) {
        _uiState.update { it.copy(errorMessage = message, isLoading = false) }
    }

    fun goToServerSelect() {
        _uiState.update {
            it.copy(
                route = AppRoute.SERVER_SELECT,
                serverInput = it.activeServerUrl.ifBlank { it.serverInput },
                password = "",
                totpCode = "",
                useBackupCode = false,
                errorMessage = null,
                infoMessage = null,
            )
        }
    }

    fun forgetServer(url: String) {
        storage.forgetServer(url)
        val remaining = storage.getSavedServers()
        val clearedActive = _uiState.value.activeServerUrl == url.trim().trimEnd('/')
        if (clearedActive) {
            currentBaseUrl = ""
            currentToken = null
        }
        _uiState.update {
            it.copy(
                savedServers = remaining,
                activeServerUrl = if (clearedActive) "" else it.activeServerUrl,
                serverInput = if (clearedActive) "" else it.serverInput,
                errorMessage = null,
            )
        }
    }

    fun submitServer(rawUrl: String = _uiState.value.serverInput): Job = viewModelScope.launch {
        val normalized = try {
            ConversationsApiClient.normalizeBaseUrl(rawUrl, allowHttp = allowCleartextForTests)
        } catch (e: IllegalArgumentException) {
            _uiState.update { it.copy(errorMessage = e.message ?: "Adresse serveur invalide.") }
            return@launch
        }

        _uiState.update {
            it.copy(
                serverInput = normalized,
                isLoading = true,
                errorMessage = null,
                infoMessage = null,
            )
        }

        val probe = ConversationsApiClient(
            baseUrlProvider = { normalized },
            tokenProvider = { null },
            allowCleartextForTests = allowCleartextForTests,
        )

        val setupStatus = try {
            probe.getSetupStatus()
        } catch (e: Exception) {
            _uiState.update {
                it.copy(
                    isLoading = false,
                    errorMessage = "Impossible de joindre ce serveur Conversations : ${formatNetworkError(e)}",
                )
            }
            return@launch
        }

        val oidcCfg = runCatching { probe.getOidcConfig() }.getOrNull()

        val previousUrl = storage.serverUrl.trim().trimEnd('/')
        if (previousUrl.isNotBlank() && previousUrl != normalized) {
            storage.clearAccessToken()
            storage.cachedUserJson = ""
            storage.outboxJson = "[]"
            storage.unifiedPushEndpoint = ""
            storage.unifiedPushP256dh = ""
            storage.unifiedPushAuth = ""
            currentToken = null
        }

        storage.rememberServer(normalized)
        currentBaseUrl = normalized

        _uiState.update {
            it.copy(
                route = AppRoute.AUTH,
                activeServerUrl = normalized,
                serverInput = normalized,
                savedServers = storage.getSavedServers(),
                needsSetup = setupStatus.needsSetup,
                oidcEnabled = oidcCfg?.enabled == true,
                oidcProviderName = oidcCfg?.providerName?.ifBlank { "SSO" } ?: "SSO",
                authTab = if (setupStatus.needsSetup) AuthTab.REGISTER else AuthTab.LOGIN,
                password = "",
                totpCode = "",
                useBackupCode = false,
                isLoading = false,
                errorMessage = null,
                infoMessage = if (setupStatus.needsSetup) {
                    "Première configuration détectée : crée le compte administrateur."
                } else {
                    null
                },
            )
        }
    }

    fun submitLogin(): Job = viewModelScope.launch {
        val state = _uiState.value
        val uname = state.username.trim()
        val pwd = state.password
        if (uname.isBlank() || pwd.isEmpty()) {
            _uiState.update { it.copy(errorMessage = "Nom d'utilisateur et mot de passe requis.") }
            return@launch
        }

        _uiState.update { it.copy(isLoading = true, errorMessage = null, infoMessage = null) }
        try {
            val resp = apiClient.login(AuthRequest(username = uname, password = pwd))
            if (resp.requires2fa) {
                _uiState.update {
                    it.copy(
                        route = AppRoute.TWO_FACTOR,
                        username = resp.username.ifBlank { uname },
                        totpCode = "",
                        useBackupCode = false,
                        isLoading = false,
                        errorMessage = null,
                    )
                }
                return@launch
            }
            finishAuthResponse(resp)
        } catch (e: Exception) {
            _uiState.update { it.copy(isLoading = false, errorMessage = formatNetworkError(e)) }
        }
    }

    fun submitTwoFactor(): Job = viewModelScope.launch {
        val state = _uiState.value
        val cleanedCode = state.totpCode.replace(" ", "").trim()
        if (cleanedCode.isBlank()) {
            _uiState.update { it.copy(errorMessage = "Saisis ton code de vérification.") }
            return@launch
        }

        _uiState.update { it.copy(isLoading = true, errorMessage = null) }
        try {
            val resp = apiClient.login(
                AuthRequest(
                    username = state.username.trim(),
                    password = state.password,
                    totpCode = cleanedCode,
                ),
            )
            if (resp.requires2fa) {
                _uiState.update {
                    it.copy(
                        isLoading = false,
                        errorMessage = "Code 2FA ou code de secours invalide.",
                    )
                }
                return@launch
            }
            finishAuthResponse(resp)
        } catch (e: Exception) {
            _uiState.update { it.copy(isLoading = false, errorMessage = formatNetworkError(e)) }
        }
    }

    fun cancelTwoFactor() {
        _uiState.update {
            it.copy(
                route = AppRoute.AUTH,
                authTab = AuthTab.LOGIN,
                totpCode = "",
                useBackupCode = false,
                errorMessage = null,
            )
        }
    }

    fun submitRegister(): Job = viewModelScope.launch {
        val state = _uiState.value
        val uname = state.username.trim()
        val pwd = state.password
        val invite = state.inviteCode.trim()

        if (uname.length < 3) {
            _uiState.update { it.copy(errorMessage = "Le nom d'utilisateur doit contenir au moins 3 caractères.") }
            return@launch
        }
        if (pwd.length < 8) {
            _uiState.update { it.copy(errorMessage = "Le mot de passe doit contenir au moins 8 caractères.") }
            return@launch
        }
        if (!state.needsSetup && invite.isBlank()) {
            _uiState.update { it.copy(errorMessage = "Un code d'invitation est requis pour créer un compte.") }
            return@launch
        }

        _uiState.update { it.copy(isLoading = true, errorMessage = null, infoMessage = null) }
        try {
            val resp = apiClient.register(
                AuthRequest(
                    username = uname,
                    password = pwd,
                    inviteCode = invite,
                ),
            )
            finishAuthResponse(resp)
        } catch (e: Exception) {
            _uiState.update { it.copy(isLoading = false, errorMessage = formatNetworkError(e)) }
        }
    }

    fun oidcLoginUrl(): String {
        oidcFlowExpiresAtMs = clockMs() + OIDC_CALLBACK_TTL_MS
        return apiClient.oidcLoginUrl()
    }

    fun onOidcCallback(code: String?, error: String?): Job = viewModelScope.launch {
        val now = clockMs()
        val initiated = oidcFlowExpiresAtMs > 0L && now <= oidcFlowExpiresAtMs
        oidcFlowExpiresAtMs = 0L
        if (!initiated) {
            _uiState.update {
                it.copy(
                    isLoading = false,
                    errorMessage = "Callback SSO ignoré : aucune connexion SSO en cours ou délai expiré.",
                )
            }
            return@launch
        }
        val targetServer = currentBaseUrl.ifBlank { storage.serverUrl }
        if (targetServer.isBlank()) {
            _uiState.update {
                it.copy(
                    route = AppRoute.SERVER_SELECT,
                    errorMessage = "Sélectionne d'abord un serveur avant de te connecter en SSO.",
                    isLoading = false,
                )
            }
            return@launch
        }
        currentBaseUrl = targetServer

        if (!error.isNullOrBlank()) {
            _uiState.update {
                it.copy(
                    route = AppRoute.AUTH,
                    activeServerUrl = targetServer,
                    isLoading = false,
                    errorMessage = oidcErrorMessage(error),
                )
            }
            return@launch
        }

        val cleanCode = code?.trim().orEmpty()
        if (cleanCode.isEmpty()) return@launch

        _uiState.update {
            it.copy(
                route = AppRoute.AUTH,
                activeServerUrl = targetServer,
                isLoading = true,
                errorMessage = null,
                infoMessage = "Finalisation de la connexion SSO...",
            )
        }

        try {
            val exchanged = apiClient.exchangeOidcCode(cleanCode)
            storage.saveAccessToken(exchanged.accessToken)
            persistCachedUser(exchanged.user)
            currentToken = exchanged.accessToken
            val spaces = runCatching { apiClient.getSpaces() }.getOrDefault(emptyList())
            _uiState.update {
                it.copy(
                    route = AppRoute.AUTHENTICATED,
                    currentUser = exchanged.user,
                    spaces = spaces,
                    password = "",
                    totpCode = "",
                    inviteCode = "",
                    useBackupCode = false,
                    needsSetup = false,
                    isLoading = false,
                    errorMessage = null,
                    infoMessage = null,
                )
            }
        } catch (e: Exception) {
            _uiState.update {
                it.copy(
                    route = AppRoute.AUTH,
                    isLoading = false,
                    infoMessage = null,
                    errorMessage = formatNetworkError(e),
                )
            }
        }
    }

    fun updateSessionToken(newToken: String) {
        val cleaned = newToken.trim()
        if (cleaned.isEmpty()) return
        storage.saveAccessToken(cleaned)
        currentToken = cleaned
    }

    fun updateCurrentUser(user: UserProfile) {
        persistCachedUser(user)
        _uiState.update { it.copy(currentUser = user) }
    }

    private fun persistCachedUser(user: UserProfile) {
        runCatching { storage.cachedUserJson = apiClient.json.encodeToString(user) }
    }

    private fun loadCachedUser(): UserProfile? {
        val raw = storage.cachedUserJson
        if (raw.isBlank()) return null
        return runCatching { apiClient.json.decodeFromString<UserProfile>(raw) }.getOrNull()
    }

    fun setScreenSecurity(enabled: Boolean) {
        storage.screenSecurityEnabled = enabled
        _uiState.update { it.copy(screenSecurityEnabled = enabled) }
    }

    /** A5 : verrouillage local biométrique/verrou d'écran (réglage utilisateur). */
    fun setBiometricLock(enabled: Boolean) {
        storage.biometricLockEnabled = enabled
        _uiState.update { it.copy(biometricLockEnabled = enabled) }
    }

    fun logout(): Job = viewModelScope.launch {
        _uiState.update { it.copy(isLoading = true, errorMessage = null) }
        val upEndpoint = storage.unifiedPushEndpoint
        if (upEndpoint.isNotBlank()) {
            runCatching { apiClient.unregisterUnifiedPush(upEndpoint) }
            storage.unifiedPushEndpoint = ""
            storage.unifiedPushP256dh = ""
            storage.unifiedPushAuth = ""
        }
        runCatching { apiClient.logout() }
        storage.clearAccessToken()
        storage.cachedUserJson = ""
        storage.outboxJson = "[]" 
        currentToken = null
        val savedUrl = currentBaseUrl
        val (setupNeeded, oidcOk, oidcName) = if (savedUrl.isNotBlank()) {
            probeServerCapabilities(savedUrl)
        } else {
            Triple(false, false, "SSO")
        }
        _uiState.update {
            it.copy(
                route = if (savedUrl.isNotBlank()) AppRoute.AUTH else AppRoute.SERVER_SELECT,
                authTab = if (setupNeeded) AuthTab.REGISTER else AuthTab.LOGIN,
                needsSetup = setupNeeded,
                oidcEnabled = oidcOk,
                oidcProviderName = oidcName,
                currentUser = null,
                spaces = emptyList(),
                password = "",
                totpCode = "",
                inviteCode = "",
                useBackupCode = false,
                isLoading = false,
                errorMessage = null,
                infoMessage = "Déconnecté.",
            )
        }
    }

    private suspend fun finishAuthResponse(resp: AuthResponse) {
        val token = resp.accessToken
        if (token.isNullOrBlank()) {
            _uiState.update {
                it.copy(
                    isLoading = false,
                    errorMessage = "Ce serveur n'a pas renvoyé de jeton mobile (Conversations v1.3.0+ requis).",
                )
            }
            return
        }
        val profile = resp.toUserProfile()
        storage.saveAccessToken(token)
        persistCachedUser(profile)
        currentToken = token
        val spaces = runCatching { apiClient.getSpaces() }.getOrDefault(emptyList())
        _uiState.update {
            it.copy(
                route = AppRoute.AUTHENTICATED,
                currentUser = profile,
                offlineBootstrap = false,
                spaces = spaces,
                password = "",
                totpCode = "",
                inviteCode = "",
                useBackupCode = false,
                needsSetup = false,
                isLoading = false,
                errorMessage = null,
                infoMessage = null,
            )
        }
    }

    private suspend fun probeServerCapabilities(url: String): Triple<Boolean, Boolean, String> {
        val probe = ConversationsApiClient(
            baseUrlProvider = { url },
            tokenProvider = { null },
            allowCleartextForTests = allowCleartextForTests,
        )
        val setupNeeded = runCatching { probe.getSetupStatus().needsSetup }.getOrDefault(false)
        val oidcCfg = runCatching { probe.getOidcConfig() }.getOrNull()
        val oidcOk = oidcCfg?.enabled == true
        val oidcName = oidcCfg?.providerName?.ifBlank { "SSO" } ?: "SSO"
        return Triple(setupNeeded, oidcOk, oidcName)
    }

    private fun AuthResponse.toUserProfile(): UserProfile = UserProfile(
        id = id ?: 0,
        username = username,
        displayName = displayName,
        bio = bio,
        avatarUrl = avatarUrl,
        role = role,
        status = status,
        autoAwayMinutes = autoAwayMinutes,
        vipUserIds = vipUserIds,
        totpEnabled = totpEnabled,
    )

    companion object {
        private const val OIDC_CALLBACK_TTL_MS = 5L * 60L * 1000L
        fun oidcErrorMessage(code: String): String = when (code.trim().lowercase()) {
            "cancelled" -> "Connexion SSO annulée."
            "state_missing" -> "Session SSO introuvable. Réessaie."
            "state_expired" -> "Session SSO expirée. Réessaie."
            "state_mismatch" -> "Vérification de sécurité SSO échouée. Réessaie."
            "provision_disabled" -> "La création automatique de compte SSO est désactivée sur ce serveur."
            else -> "Échec de la connexion SSO ($code)."
        }

        private fun formatNetworkError(e: Exception): String = when (e) {
            is ApiException -> e.message
            is IllegalArgumentException -> e.message ?: "Paramètres invalides."
            else -> e.localizedMessage?.takeIf { it.isNotBlank() } ?: "Erreur réseau."
        }

        fun factory(storage: SessionStorage): ViewModelProvider.Factory =
            object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T =
                    AuthViewModel(storage) as T
            }
    }
}
