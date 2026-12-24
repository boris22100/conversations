package fr.borismallach.conversations.sync

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import fr.borismallach.conversations.data.model.OutboxMessage
import fr.borismallach.conversations.data.network.ApiException
import fr.borismallach.conversations.data.network.ConversationsApiClient
import fr.borismallach.conversations.data.storage.SecureTokenStore
import kotlinx.serialization.encodeToString
import java.io.IOException
import java.util.concurrent.TimeUnit

object OutboxWorkScheduler {
    private const val WORK_NAME = "conversations_outbox_flush"

    fun enqueue(context: Context) {
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED)
            .build()
        val req = OneTimeWorkRequestBuilder<OutboxFlushWorker>()
            .setConstraints(constraints)
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 15, TimeUnit.SECONDS)
            .build()
        WorkManager.getInstance(context.applicationContext)
            .enqueueUniqueWork(WORK_NAME, ExistingWorkPolicy.REPLACE, req)
    }
}

class OutboxFlushWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val store = SecureTokenStore(applicationContext)
        val baseUrl = store.serverUrl.trim().trimEnd('/')
        val token = store.getAccessToken()
        if (baseUrl.isBlank() || token.isNullOrBlank()) {
            return Result.success()
        }

        val client = ConversationsApiClient(
            baseUrlProvider = { baseUrl },
            tokenProvider = { token },
        )
        val queue = runCatching {
            client.json.decodeFromString<List<OutboxMessage>>(store.outboxJson)
        }.getOrDefault(emptyList())

        if (queue.isEmpty()) return Result.success()

        val remaining = queue.toMutableList()
        var needsRetry = false

        for (item in queue) {
            try {
                client.sendMessageRest(
                    channelId = item.channelId,
                    content = item.content,
                    replyToId = item.replyToId,
                    clientMsgId = item.id,
                )
                remaining.removeAll { it.id == item.id }
                store.outboxJson = client.json.encodeToString(remaining)
            } catch (e: ApiException) {
                when (e.statusCode) {
                    401 -> return Result.failure()
                    400, 403, 404 -> {
                        remaining.removeAll { it.id == item.id }
                        store.outboxJson = client.json.encodeToString(remaining)
                    }
                    else -> {
                        needsRetry = true
                        break
                    }
                }
            } catch (_: IOException) {
                needsRetry = true
                break
            } catch (_: Exception) {
                needsRetry = true
                break
            }
        }

        return if (needsRetry && remaining.isNotEmpty()) Result.retry() else Result.success()
    }
}
