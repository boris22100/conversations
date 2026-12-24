package fr.borismallach.conversations.push

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.Person
import androidx.core.app.RemoteInput
import androidx.core.content.ContextCompat
import fr.borismallach.conversations.MainActivity
import fr.borismallach.conversations.R
import fr.borismallach.conversations.data.model.UnifiedPushPayload
import kotlinx.serialization.json.Json
import java.util.concurrent.ConcurrentHashMap

object ActiveChannelTracker {
    @Volatile
    var activeChannelId: Int? = null
}

data class StackedNotifMessage(
    val sender: String,
    val text: String,
    val timestampMs: Long,
    val isSelf: Boolean = false,
)

object NotificationHelper {
    const val CHANNEL_ID_MESSAGES = "conversations_messages"
    const val CHANNEL_ID_MENTIONS = "conversations_mentions"
    const val EXTRA_SPACE_ID = "extra_space_id"
    const val EXTRA_CHANNEL_ID = "extra_channel_id"
    const val KEY_TEXT_REPLY = "key_conversations_text_reply"
    const val ACTION_REPLY = "fr.borismallach.conversations.action.NOTIF_REPLY"
    const val ACTION_MARK_READ = "fr.borismallach.conversations.action.NOTIF_MARK_READ"

    private const val GROUP_KEY_MESSAGES = "fr.borismallach.conversations.GROUP_MESSAGES"
    private const val SUMMARY_NOTIFICATION_ID = 9_999
    private const val MAX_STACKED_PER_CHANNEL = 8

    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
    }

    private val channelHistory = ConcurrentHashMap<Int, MutableList<StackedNotifMessage>>()
    private val channelTitles = ConcurrentHashMap<Int, String>()

    fun ensureChannels(context: Context) {
        val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager ?: return

        val messagesChannel = NotificationChannel(
            CHANNEL_ID_MESSAGES,
            "Messages",
            NotificationManager.IMPORTANCE_DEFAULT,
        ).apply {
            description = "Nouveaux messages dans les canaux suivis"
        }

        val mentionsChannel = NotificationChannel(
            CHANNEL_ID_MENTIONS,
            "Mentions et messages directs",
            NotificationManager.IMPORTANCE_HIGH,
        ).apply {
            description = "Alertes prioritaires lors d'une @mention ou d'un message direct"
            enableVibration(true)
        }

        manager.createNotificationChannel(messagesChannel)
        manager.createNotificationChannel(mentionsChannel)
    }

    fun hasNotificationPermission(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return true
        return ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.POST_NOTIFICATIONS,
        ) == PackageManager.PERMISSION_GRANTED
    }

    fun parsePushPayload(rawBytes: ByteArray): UnifiedPushPayload? {
        val text = rawBytes.toString(Charsets.UTF_8).trim()
        if (text.isEmpty()) return null
        return runCatching {
            json.decodeFromString<UnifiedPushPayload>(text)
        }.getOrElse {
            UnifiedPushPayload(
                title = "Conversations",
                body = text.take(180),
                channelId = 0,
                spaceId = 1,
            )
        }
    }

    fun applyDiscreetPolicy(payload: UnifiedPushPayload, localDiscreet: Boolean): UnifiedPushPayload {
        if (!localDiscreet && !payload.discreet) return payload
        return payload.copy(
            title = "Conversations",
            body = if (payload.mention) "Nouvelle mention reçue" else "Nouveau message reçu",
            channelName = "",
            sender = "",
            discreet = true,
        )
    }

    fun selectNotificationChannel(payload: UnifiedPushPayload): String {
        val isDm = payload.channelName.isBlank() && payload.sender.isNotBlank()
        return if (payload.mention || isDm) CHANNEL_ID_MENTIONS else CHANNEL_ID_MESSAGES
    }

    internal fun recordMessageForStack(
        channelId: Int,
        entry: StackedNotifMessage,
        conversationTitle: String,
    ): List<StackedNotifMessage> {
        val list = channelHistory.computeIfAbsent(channelId) { mutableListOf() }
        synchronized(list) {
            list.add(entry)
            while (list.size > MAX_STACKED_PER_CHANNEL) {
                list.removeAt(0)
            }
            if (conversationTitle.isNotBlank()) {
                channelTitles[channelId] = conversationTitle
            }
            return list.toList()
        }
    }

    internal fun getStackedMessages(channelId: Int): List<StackedNotifMessage> {
        val list = channelHistory[channelId] ?: return emptyList()
        synchronized(list) { return list.toList() }
    }

    fun clearStackedHistory(channelId: Int) {
        channelHistory.remove(channelId)
        channelTitles.remove(channelId)
    }

    fun clearAllStackedHistory() {
        channelHistory.clear()
        channelTitles.clear()
    }

    fun showPushNotification(
        context: Context,
        rawPayload: UnifiedPushPayload,
        localDiscreet: Boolean = false,
    ): Boolean {
        if (!hasNotificationPermission(context)) return false
        ensureChannels(context)

        val payload = applyDiscreetPolicy(rawPayload, localDiscreet)
        val notifChannelId = selectNotificationChannel(rawPayload)
        val notifId = if (payload.channelId > 0) payload.channelId else 10_000

        val openIntent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(EXTRA_SPACE_ID, payload.spaceId)
            putExtra(EXTRA_CHANNEL_ID, payload.channelId)
        }
        val contentPendingIntent = PendingIntent.getActivity(
            context,
            notifId,
            openIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val priority = if (notifChannelId == CHANNEL_ID_MENTIONS) {
            NotificationCompat.PRIORITY_HIGH
        } else {
            NotificationCompat.PRIORITY_DEFAULT
        }

        val builder = NotificationCompat.Builder(context, notifChannelId)
            .setSmallIcon(R.drawable.ic_stat_conversations)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE)
            .setPriority(priority)
            .setAutoCancel(true)
            .setContentIntent(contentPendingIntent)
            .setGroup(GROUP_KEY_MESSAGES)

        if (payload.discreet) {
            builder
                .setContentTitle(payload.title)
                .setContentText(payload.body)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
        } else {
            val isGroup = payload.channelName.isNotBlank()
            val convTitle = if (isGroup) "#${payload.channelName}" else payload.sender.ifBlank { payload.title }
            val senderName = payload.sender.ifBlank { payload.title.ifBlank { "Conversations" } }
            val bodyText = payload.body.ifBlank { "Nouveau message" }

            val history = recordMessageForStack(
                channelId = notifId,
                entry = StackedNotifMessage(
                    sender = senderName,
                    text = bodyText,
                    timestampMs = System.currentTimeMillis(),
                ),
                conversationTitle = convTitle,
            )

            val selfPerson = Person.Builder().setName("Moi").build()
            val style = NotificationCompat.MessagingStyle(selfPerson)
                .setGroupConversation(isGroup)
            if (isGroup) {
                style.setConversationTitle(convTitle)
            }
            history.forEach { msg ->
                val person = if (msg.isSelf) {
                    selfPerson
                } else {
                    Person.Builder().setName(msg.sender).build()
                }
                style.addMessage(msg.text, msg.timestampMs, person)
            }

            builder
                .setContentTitle(payload.title.ifBlank { convTitle })
                .setContentText(bodyText)
                .setStyle(style)
        }

        if (payload.channelId > 0) {
            if (!payload.discreet) {
                val remoteInput = RemoteInput.Builder(KEY_TEXT_REPLY)
                    .setLabel("Répondre")
                    .build()
                val replyIntent = Intent(context, NotificationActionReceiver::class.java).apply {
                    action = ACTION_REPLY
                    putExtra(EXTRA_CHANNEL_ID, payload.channelId)
                    putExtra(EXTRA_SPACE_ID, payload.spaceId)
                }
                val replyPendingIntent = PendingIntent.getBroadcast(
                    context,
                    notifId * 10 + 1,
                    replyIntent,
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE,
                )
                val replyAction = NotificationCompat.Action.Builder(
                    R.drawable.ic_stat_conversations,
                    "Répondre",
                    replyPendingIntent,
                )
                    .addRemoteInput(remoteInput)
                    .setAllowGeneratedReplies(true)
                    .build()
                builder.addAction(replyAction)
            }

            val markReadIntent = Intent(context, NotificationActionReceiver::class.java).apply {
                action = ACTION_MARK_READ
                putExtra(EXTRA_CHANNEL_ID, payload.channelId)
                putExtra(EXTRA_SPACE_ID, payload.spaceId)
            }
            val markReadPendingIntent = PendingIntent.getBroadcast(
                context,
                notifId * 10 + 2,
                markReadIntent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            builder.addAction(
                R.drawable.ic_stat_conversations,
                "Marquer lu",
                markReadPendingIntent,
            )
        }

        return try {
            val nm = NotificationManagerCompat.from(context)
            nm.notify(notifId, builder.build())

            if (channelHistory.size >= 2) {
                val summary = NotificationCompat.Builder(context, CHANNEL_ID_MESSAGES)
                    .setSmallIcon(R.drawable.ic_stat_conversations)
                    .setContentTitle("Conversations")
                    .setContentText("${channelHistory.size} discussions non lues")
                    .setGroup(GROUP_KEY_MESSAGES)
                    .setGroupSummary(true)
                    .setAutoCancel(true)
                    .build()
                nm.notify(SUMMARY_NOTIFICATION_ID, summary)
            }
            true
        } catch (_: SecurityException) {
            false
        }
    }

    fun appendSelfReplyToNotification(context: Context, spaceId: Int, channelId: Int, replyText: String) {
        if (!hasNotificationPermission(context) || channelId <= 0) return
        val convTitle = channelTitles[channelId] ?: "Conversations"
        val isGroup = convTitle.startsWith("#")
        val history = recordMessageForStack(
            channelId = channelId,
            entry = StackedNotifMessage(
                sender = "Moi",
                text = replyText,
                timestampMs = System.currentTimeMillis(),
                isSelf = true,
            ),
            conversationTitle = convTitle,
        )

        val selfPerson = Person.Builder().setName("Moi").build()
        val style = NotificationCompat.MessagingStyle(selfPerson)
            .setGroupConversation(isGroup)
        if (isGroup) style.setConversationTitle(convTitle)
        history.forEach { msg ->
            val person = if (msg.isSelf) selfPerson else Person.Builder().setName(msg.sender).build()
            style.addMessage(msg.text, msg.timestampMs, person)
        }

        val openIntent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(EXTRA_SPACE_ID, spaceId)
            putExtra(EXTRA_CHANNEL_ID, channelId)
        }
        val contentPi = PendingIntent.getActivity(
            context,
            channelId,
            openIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val updated = NotificationCompat.Builder(context, CHANNEL_ID_MESSAGES)
            .setSmallIcon(R.drawable.ic_stat_conversations)
            .setStyle(style)
            .setSilent(true)
            .setAutoCancel(true)
            .setContentIntent(contentPi)
            .setGroup(GROUP_KEY_MESSAGES)
            .build()

        // Permission déjà vérifiée en tête de fonction ; SecurityException gérée
        // explicitement (retrait de POST_NOTIFICATIONS en cours d'exécution).
        try {
            NotificationManagerCompat.from(context).notify(channelId, updated)
        } catch (_: SecurityException) {
            // Notification impossible : on n'interrompt pas le traitement du message.
        }
    }

    fun cancelChannelNotification(context: Context, channelId: Int) {
        if (channelId <= 0) return
        clearStackedHistory(channelId)
        val nm = NotificationManagerCompat.from(context)
        nm.cancel(channelId)
        if (channelHistory.isEmpty()) {
            nm.cancel(SUMMARY_NOTIFICATION_ID)
        }
    }
}
