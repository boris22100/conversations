package fr.borismallach.conversations.push

import android.content.Context
import android.os.Build
import fr.borismallach.conversations.data.network.ConversationsApiClient
import fr.borismallach.conversations.data.storage.SecureTokenStore
import fr.borismallach.conversations.data.storage.SessionStorage
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import org.unifiedpush.android.connector.UnifiedPush

data class DistributorOption(
    val packageName: String,
    val label: String,
)

data class UnifiedPushUiStatus(
    val distributorPackage: String? = null,
    val endpoint: String = "",
    val isEncrypted: Boolean = false,
    val isDiscreet: Boolean = false,
    val isSyncing: Boolean = false,
    val statusMessage: String? = null,
    val errorMessage: String? = null,
) {
    val isActive: Boolean get() = endpoint.isNotBlank() && !distributorPackage.isNullOrBlank()
}

object UnifiedPushStatusBus {
    private val _status = MutableStateFlow(UnifiedPushUiStatus())
    val status: StateFlow<UnifiedPushUiStatus> = _status.asStateFlow()

    fun update(transform: (UnifiedPushUiStatus) -> UnifiedPushUiStatus) {
        _status.update(transform)
    }
}

object UnifiedPushManager {
    fun deviceLabel(): String {
        val m = Build.MANUFACTURER.orEmpty().trim()
        val model = Build.MODEL.orEmpty().trim()
        val combined = when {
            model.startsWith(m, ignoreCase = true) -> model
            m.isNotEmpty() && model.isNotEmpty() -> "$m $model"
            else -> model.ifEmpty { m.ifEmpty { "Android" } }
        }
        return combined.take(60)
    }

    fun listDistributors(context: Context): List<DistributorOption> {
        val pm = context.packageManager
        return runCatching { UnifiedPush.getDistributors(context) }
            .getOrDefault(emptyList())
            .distinct()
            .map { pkg ->
                val label = runCatching {
                    val info = pm.getApplicationInfo(pkg, 0)
                    pm.getApplicationLabel(info).toString()
                }.getOrDefault(pkg)
                DistributorOption(packageName = pkg, label = label)
            }
            .sortedBy { it.label.lowercase() }
    }

    fun getSelectedDistributor(context: Context): String? =
        runCatching {
            UnifiedPush.getAckDistributor(context) ?: UnifiedPush.getSavedDistributor(context)
        }.getOrNull()

    fun refreshUiStatus(context: Context, storage: SessionStorage) {
        val dist = getSelectedDistributor(context)
        val hasKeys = storage.unifiedPushP256dh.isNotBlank() && storage.unifiedPushAuth.isNotBlank()
        UnifiedPushStatusBus.update {
            it.copy(
                distributorPackage = dist,
                endpoint = storage.unifiedPushEndpoint,
                isEncrypted = hasKeys,
                isDiscreet = storage.discreetNotifications,
            )
        }
    }

    fun enableWithDistributor(context: Context, distributorPackage: String) {
        NotificationHelper.ensureChannels(context)
        UnifiedPushStatusBus.update {
            it.copy(
                distributorPackage = distributorPackage,
                isSyncing = true,
                errorMessage = null,
                statusMessage = "Enregistrement auprès du distributeur...",
            )
        }
        UnifiedPush.saveDistributor(context, distributorPackage)
        UnifiedPush.register(
            context = context,
            messageForDistributor = "Conversations",
        )
    }

    suspend fun setDiscreetMode(
        context: Context,
        storage: SessionStorage,
        apiClient: ConversationsApiClient,
        discreet: Boolean,
    ) {
        storage.discreetNotifications = discreet
        UnifiedPushStatusBus.update { it.copy(isDiscreet = discreet, errorMessage = null) }
        val ep = storage.unifiedPushEndpoint
        if (ep.isNotBlank()) {
            UnifiedPushStatusBus.update { it.copy(isSyncing = true) }
            runCatching {
                apiClient.registerUnifiedPush(
                    endpoint = ep,
                    deviceLabel = deviceLabel(),
                    p256dh = storage.unifiedPushP256dh,
                    auth = storage.unifiedPushAuth,
                    discreet = discreet,
                )
            }.onSuccess {
                UnifiedPushStatusBus.update {
                    it.copy(
                        isSyncing = false,
                        statusMessage = if (discreet) "Mode notifications discrètes activé." else "Aperçu complet des notifications réactivé.",
                    )
                }
            }.onFailure { err ->
                UnifiedPushStatusBus.update {
                    it.copy(
                        isSyncing = false,
                        errorMessage = "Synchronisation serveur : ${err.localizedMessage ?: "échec"}",
                    )
                }
            }
        }
    }

    suspend fun refreshIfConfigured(
        context: Context,
        storage: SessionStorage,
        apiClient: ConversationsApiClient,
    ) {
        val ackDist = runCatching { UnifiedPush.getAckDistributor(context) }.getOrNull()
        refreshUiStatus(context, storage)
        if (!ackDist.isNullOrBlank()) {
            runCatching {
                UnifiedPush.register(
                    context = context,
                    messageForDistributor = "Conversations",
                )
            }
            val savedEp = storage.unifiedPushEndpoint
            if (savedEp.isNotBlank()) {
                runCatching {
                    apiClient.registerUnifiedPush(
                        endpoint = savedEp,
                        deviceLabel = deviceLabel(),
                        p256dh = storage.unifiedPushP256dh,
                        auth = storage.unifiedPushAuth,
                        discreet = storage.discreetNotifications,
                    )
                }
            }
        }
    }

    suspend fun disable(
        context: Context,
        storage: SessionStorage,
        apiClient: ConversationsApiClient,
    ) {
        UnifiedPushStatusBus.update { it.copy(isSyncing = true, errorMessage = null, statusMessage = null) }
        val oldEp = storage.unifiedPushEndpoint
        if (oldEp.isNotBlank()) {
            runCatching { apiClient.unregisterUnifiedPush(oldEp) }
        }
        runCatching { UnifiedPush.unregister(context) }
        storage.unifiedPushEndpoint = ""
        storage.unifiedPushP256dh = ""
        storage.unifiedPushAuth = ""
        UnifiedPushStatusBus.update {
            UnifiedPushUiStatus(
                distributorPackage = null,
                endpoint = "",
                isEncrypted = false,
                isDiscreet = storage.discreetNotifications,
                isSyncing = false,
                statusMessage = "Notifications UnifiedPush désactivées.",
                errorMessage = null,
            )
        }
    }

    suspend fun syncEndpointWithBackend(
        context: Context,
        endpoint: String,
        p256dh: String = "",
        auth: String = "",
    ) {
        val store = SecureTokenStore(context.applicationContext)
        store.unifiedPushEndpoint = endpoint
        store.unifiedPushP256dh = p256dh
        store.unifiedPushAuth = auth
        val dist = getSelectedDistributor(context)
        val encrypted = p256dh.isNotBlank() && auth.isNotBlank()
        val discreet = store.discreetNotifications
        val serverUrl = store.serverUrl
        val token = store.getAccessToken()

        if (serverUrl.isBlank() || token.isNullOrBlank()) {
            UnifiedPushStatusBus.update {
                it.copy(
                    distributorPackage = dist,
                    endpoint = endpoint,
                    isEncrypted = encrypted,
                    isDiscreet = discreet,
                    isSyncing = false,
                    statusMessage = "Endpoint prêt (sera synchronisé à la connexion).",
                    errorMessage = null,
                )
            }
            return
        }

        val client = ConversationsApiClient(
            baseUrlProvider = { serverUrl },
            tokenProvider = { token },
        )
        runCatching {
            client.registerUnifiedPush(
                endpoint = endpoint,
                deviceLabel = deviceLabel(),
                p256dh = p256dh,
                auth = auth,
                discreet = discreet,
            )
        }.onSuccess {
            UnifiedPushStatusBus.update {
                it.copy(
                    distributorPackage = dist,
                    endpoint = endpoint,
                    isEncrypted = encrypted,
                    isDiscreet = discreet,
                    isSyncing = false,
                    statusMessage = if (encrypted) {
                        "Notifications UnifiedPush actives (chiffrées RFC 8291)."
                    } else {
                        "Notifications UnifiedPush actives."
                    },
                    errorMessage = null,
                )
            }
        }.onFailure { err ->
            UnifiedPushStatusBus.update {
                it.copy(
                    distributorPackage = dist,
                    endpoint = endpoint,
                    isEncrypted = encrypted,
                    isDiscreet = discreet,
                    isSyncing = false,
                    statusMessage = null,
                    errorMessage = "Serveur : ${err.localizedMessage ?: "échec d'enregistrement UnifiedPush"}",
                )
            }
        }
    }

    suspend fun handleUnregistered(context: Context) {
        val store = SecureTokenStore(context.applicationContext)
        val oldEp = store.unifiedPushEndpoint
        store.unifiedPushEndpoint = ""
        store.unifiedPushP256dh = ""
        store.unifiedPushAuth = ""
        val serverUrl = store.serverUrl
        val token = store.getAccessToken()
        if (oldEp.isNotBlank() && serverUrl.isNotBlank() && !token.isNullOrBlank()) {
            val client = ConversationsApiClient(
                baseUrlProvider = { serverUrl },
                tokenProvider = { token },
            )
            runCatching { client.unregisterUnifiedPush(oldEp) }
        }
        UnifiedPushStatusBus.update {
            UnifiedPushUiStatus(
                distributorPackage = null,
                endpoint = "",
                isEncrypted = false,
                isDiscreet = store.discreetNotifications,
                isSyncing = false,
                statusMessage = "Distributeur désinscrit.",
                errorMessage = null,
            )
        }
    }
}
