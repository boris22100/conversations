package fr.borismallach.conversations.push

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.core.app.RemoteInput
import fr.borismallach.conversations.data.model.OutboxMessage
import fr.borismallach.conversations.data.network.ConversationsApiClient
import fr.borismallach.conversations.data.storage.SecureTokenStore
import fr.borismallach.conversations.sync.OutboxWorkScheduler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.serialization.encodeToString
import java.util.UUID

class NotificationActionReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent?) {
        val action = intent?.action ?: return
        val channelId = intent.getIntExtra(NotificationHelper.EXTRA_CHANNEL_ID, 0)
        val spaceId = intent.getIntExtra(NotificationHelper.EXTRA_SPACE_ID, 1).coerceAtLeast(1)
        if (channelId <= 0) return

        val appCtx = context.applicationContext
        val pendingResult = goAsync()

        CoroutineScope(SupervisorJob() + Dispatchers.IO).launch {
            try {
                val store = SecureTokenStore(appCtx)
                val baseUrl = store.serverUrl.trim().trimEnd('/')
                val token = store.getAccessToken()
                if (baseUrl.isBlank() || token.isNullOrBlank()) {
                    NotificationHelper.cancelChannelNotification(appCtx, channelId)
                    return@launch
                }

                val client = ConversationsApiClient(
                    baseUrlProvider = { baseUrl },
                    tokenProvider = { token },
                )

                when (action) {
                    NotificationHelper.ACTION_MARK_READ -> {
                        runCatching { client.markChannelRead(channelId) }
                        NotificationHelper.cancelChannelNotification(appCtx, channelId)
                    }

                    NotificationHelper.ACTION_REPLY -> {
                        val replyText = RemoteInput.getResultsFromIntent(intent)
                            ?.getCharSequence(NotificationHelper.KEY_TEXT_REPLY)
                            ?.toString()
                            ?.trim()
                            .orEmpty()
                        if (replyText.isEmpty()) return@launch

                        val clientMsgId = UUID.randomUUID().toString()
                        val sent = runCatching {
                            client.sendMessageRest(
                                channelId = channelId,
                                content = replyText,
                                clientMsgId = clientMsgId,
                            )
                        }.isSuccess

                        if (!sent) {
                            val current = runCatching {
                                client.json.decodeFromString<List<OutboxMessage>>(store.outboxJson)
                            }.getOrDefault(emptyList())
                            val updated = (current + OutboxMessage(
                                id = clientMsgId,
                                channelId = channelId,
                                content = replyText,
                                createdMs = System.currentTimeMillis(),
                            )).takeLast(50)
                            store.outboxJson = client.json.encodeToString(updated)
                            OutboxWorkScheduler.enqueue(appCtx)
                        }

                        NotificationHelper.appendSelfReplyToNotification(
                            context = appCtx,
                            spaceId = spaceId,
                            channelId = channelId,
                            replyText = if (sent) replyText else "$replyText (en attente)",
                        )
                    }
                }
            } finally {
                pendingResult.finish()
            }
        }
    }
}
