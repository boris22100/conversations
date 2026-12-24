package fr.borismallach.conversations.security

import android.content.Context
import android.content.Intent
import android.net.Uri
import coil.ImageLoader
import coil.annotation.ExperimentalCoilApi
import java.io.File
import java.net.URI

fun isSafeHttpsUrl(rawUrl: String?): Boolean {
    val trimmed = rawUrl?.trim().orEmpty()
    if (trimmed.isEmpty() || trimmed.length > 2048) return false
    if (trimmed.any { it.isISOControl() || it.isWhitespace() }) return false
    val uri = runCatching { URI(trimmed) }.getOrNull() ?: return false
    if (!uri.scheme.equals("https", ignoreCase = true)) return false
    val host = uri.host?.trim().orEmpty()
    if (host.isEmpty()) return false
    if (!uri.rawUserInfo.isNullOrEmpty()) return false
    return true
}

fun openSafeExternalUrl(context: Context, rawUrl: String): Boolean {
    if (!isSafeHttpsUrl(rawUrl)) return false
    return runCatching {
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(rawUrl.trim())).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        context.startActivity(intent)
        true
    }.getOrDefault(false)
}

@OptIn(ExperimentalCoilApi::class)
fun purgeLocalMediaCaches(cacheRootDir: File, imageLoader: ImageLoader? = null) {
    listOf("voice_cache", "shared_attachments", "image_cache").forEach { dirName ->
        runCatching { File(cacheRootDir, dirName).deleteRecursively() }
    }
    runCatching { imageLoader?.memoryCache?.clear() }
    runCatching { imageLoader?.diskCache?.clear() }
}
