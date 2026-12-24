package fr.borismallach.conversations.push

import fr.borismallach.conversations.data.storage.SecureTokenStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import org.unifiedpush.android.connector.FailedReason
import org.unifiedpush.android.connector.PushService
import org.unifiedpush.android.connector.data.PushEndpoint
import org.unifiedpush.android.connector.data.PushMessage

class ConversationsPushService : PushService() {
    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onNewEndpoint(endpoint: PushEndpoint, instance: String) {
        val url = endpoint.url.trim()
        if (url.isEmpty()) return
        val p256dh = endpoint.pubKeySet?.pubKey?.trim().orEmpty()
        val auth = endpoint.pubKeySet?.auth?.trim().orEmpty()
        serviceScope.launch {
            UnifiedPushManager.syncEndpointWithBackend(
                context = applicationContext,
                endpoint = url,
                p256dh = p256dh,
                auth = auth,
            )
        }
    }

    override fun onMessage(message: PushMessage, instance: String) {
        val payload = NotificationHelper.parsePushPayload(message.content) ?: return
        val activeCh = ActiveChannelTracker.activeChannelId
        if (activeCh != null && payload.channelId > 0 && activeCh == payload.channelId) {
            return
        }
        val localDiscreet = runCatching {
            SecureTokenStore(applicationContext).discreetNotifications
        }.getOrDefault(false)
        NotificationHelper.showPushNotification(
            context = applicationContext,
            rawPayload = payload,
            localDiscreet = localDiscreet,
        )
    }

    override fun onRegistrationFailed(reason: FailedReason, instance: String) {
        val msg = when (reason.name) {
            "NETWORK" -> "Réseau indisponible pour le distributeur UnifiedPush."
            "ACTION_REQUIRED" -> "Action requise dans l'application distributeur (ex. ntfy / Sunup)."
            "VAPID_REQUIRED" -> "Ce distributeur exige une clé VAPID."
            "INTERNAL_ERROR" -> "Erreur interne du distributeur UnifiedPush."
            else -> "Échec UnifiedPush (${reason.name})."
        }
        UnifiedPushStatusBus.update {
            it.copy(
                isSyncing = false,
                statusMessage = null,
                errorMessage = msg,
            )
        }
    }

    override fun onUnregistered(instance: String) {
        serviceScope.launch {
            UnifiedPushManager.handleUnregistered(applicationContext)
        }
    }

    override fun onDestroy() {
        serviceScope.cancel()
        super.onDestroy()
    }
}
