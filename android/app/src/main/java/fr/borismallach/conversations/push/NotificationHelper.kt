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
import androidx.core.content.ContextCompat
import fr.borismallach.conversations.MainActivity
import fr.borismallach.conversations.R
import fr.borismallach.conversations.data.model.UnifiedPushPayload
import kotlinx.serialization.json.Json

object ActiveChannelTracker {
    @Volatile
    var activeChannelId: Int? = null
}

object NotificationHelper {
    const val CHANNEL_ID_MESSAGES = "conversations_messages"
    const val CHANNEL_ID_MENTIONS = "conversations_mentions"
    const val EXTRA_SPACE_ID = "extra_space_id"
    const val EXTRA_CHANNEL_ID = "extra_channel_id"

    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
    }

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

    fun selectNotificationChannel(payload: UnifiedPushPayload): String {
        val isDm = payload.channelName.isBlank() && payload.sender.isNotBlank()
        return if (payload.mention || isDm) CHANNEL_ID_MENTIONS else CHANNEL_ID_MESSAGES
    }

    fun showPushNotification(context: Context, payload: UnifiedPushPayload): Boolean {
        if (!hasNotificationPermission(context)) return false
        ensureChannels(context)

        val channelId = selectNotificationChannel(payload)
        val openIntent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(EXTRA_SPACE_ID, payload.spaceId)
            putExtra(EXTRA_CHANNEL_ID, payload.channelId)
        }
        val notifId = if (payload.channelId > 0) payload.channelId else 10_000
        val pendingIntent = PendingIntent.getActivity(
            context,
            notifId,
            openIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val priority = if (channelId == CHANNEL_ID_MENTIONS) {
            NotificationCompat.PRIORITY_HIGH
        } else {
            NotificationCompat.PRIORITY_DEFAULT
        }

        val notification = NotificationCompat.Builder(context, channelId)
            .setSmallIcon(R.drawable.ic_stat_conversations)
            .setContentTitle(payload.title.ifBlank { "Conversations" })
            .setContentText(payload.body.ifBlank { "Nouveau message" })
            .setStyle(NotificationCompat.BigTextStyle().bigText(payload.body.ifBlank { "Nouveau message" }))
            .setCategory(NotificationCompat.CATEGORY_MESSAGE)
            .setPriority(priority)
            .setAutoCancel(true)
            .setContentIntent(pendingIntent)
            .build()

        return try {
            NotificationManagerCompat.from(context).notify(notifId, notification)
            true
        } catch (_: SecurityException) {
            false
        }
    }

    fun cancelChannelNotification(context: Context, channelId: Int) {
        if (channelId <= 0) return
        NotificationManagerCompat.from(context).cancel(channelId)
    }
}
