package fr.borismallach.conversations.ui.chat

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.core.content.FileProvider
import androidx.exifinterface.media.ExifInterface
import fr.borismallach.conversations.data.model.AttachmentDto
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File

private const val MAX_IMAGE_DIM = 2048
private const val JPEG_QUALITY = 85

fun sanitizeAttachmentFilename(raw: String, fallback: String = "fichier"): String {
    val cleaned = raw
        .replace(Regex("[\\\\/:*?\"<>|\\u0000-\\u001F\\u007F]"), "_")
        .trim()
        .trim('.')
    return if (cleaned.isEmpty() || cleaned.all { it == '_' || it == '.' }) fallback else cleaned.take(120)
}

fun calculateSampleSize(width: Int, height: Int, maxDim: Int = MAX_IMAGE_DIM): Int {
    if (width <= 0 || height <= 0 || maxDim <= 0) return 1
    var sample = 1
    var longest = maxOf(width, height)
    while (longest / sample > maxDim * 2) {
        sample *= 2
    }
    return sample
}

fun stripExifAndCompressImage(file: PickedUploadFile, maxDim: Int = MAX_IMAGE_DIM): PickedUploadFile {
    val mime = file.mimeType.lowercase()
    if (!mime.startsWith("image/") || mime == "image/gif" || mime == "image/svg+xml") {
        return file
    }

    return runCatching {
        val orientation = runCatching {
            ExifInterface(ByteArrayInputStream(file.bytes))
                .getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)
        }.getOrDefault(ExifInterface.ORIENTATION_NORMAL)

        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(file.bytes, 0, file.bytes.size, bounds)
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return@runCatching file

        val opts = BitmapFactory.Options().apply {
            inSampleSize = calculateSampleSize(bounds.outWidth, bounds.outHeight, maxDim)
        }
        val decoded = BitmapFactory.decodeByteArray(file.bytes, 0, file.bytes.size, opts)
            ?: return@runCatching file

        val matrix = Matrix().apply {
            when (orientation) {
                ExifInterface.ORIENTATION_ROTATE_90 -> postRotate(90f)
                ExifInterface.ORIENTATION_ROTATE_180 -> postRotate(180f)
                ExifInterface.ORIENTATION_ROTATE_270 -> postRotate(270f)
                ExifInterface.ORIENTATION_FLIP_HORIZONTAL -> postScale(-1f, 1f)
                ExifInterface.ORIENTATION_FLIP_VERTICAL -> postScale(1f, -1f)
            }
            val longest = maxOf(decoded.width, decoded.height)
            if (longest > maxDim) {
                val scale = maxDim.toFloat() / longest.toFloat()
                postScale(scale, scale)
            }
        }

        val transformed = Bitmap.createBitmap(decoded, 0, 0, decoded.width, decoded.height, matrix, true)
        if (transformed !== decoded) decoded.recycle()

        val out = ByteArrayOutputStream()
        val isPngWithAlpha = mime == "image/png" && transformed.hasAlpha()
        val format = if (isPngWithAlpha) Bitmap.CompressFormat.PNG else Bitmap.CompressFormat.JPEG
        transformed.compress(format, JPEG_QUALITY, out)
        transformed.recycle()

        val outBytes = out.toByteArray()
        val outMime = if (isPngWithAlpha) "image/png" else "image/jpeg"
        val baseName = file.filename.substringBeforeLast('.', file.filename)
        val outExt = if (isPngWithAlpha) "png" else "jpg"
        PickedUploadFile(
            filename = sanitizeAttachmentFilename("$baseName.$outExt", "photo.$outExt"),
            mimeType = outMime,
            bytes = outBytes,
        )
    }.getOrDefault(file)
}

// M14 : allowlist stricte des MIME ouvrables via ACTION_VIEW. Un fichier dont le
// type n'est pas explicitement autorisé (text/html, XML, scripts, types inconnus
// ou MIME générique) ne peut pas être confié à une application externe.
private val SAFE_VIEW_MIME_PREFIXES = listOf("image/", "audio/", "video/")
private val SAFE_VIEW_MIME_EXACT = setOf(
    "text/plain",
    "text/csv",
    "text/markdown",
    "application/pdf",
    "application/json",
    "application/zip",
    "application/x-7z-compressed",
    "application/x-tar",
    "application/vnd.rar",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/vnd.oasis.opendocument.text",
    "application/vnd.oasis.opendocument.spreadsheet",
    "application/vnd.oasis.opendocument.presentation",
)

fun isSafeToView(mime: String): Boolean {
    val clean = mime.trim().lowercase().substringBefore(';').trim()
    if (clean.isBlank() || clean == "*/*") return false
    // Le SVG est actif (scripts intégrés) : explicitement exclu malgré le préfixe image/.
    if (clean == "image/svg+xml") return false
    return clean in SAFE_VIEW_MIME_EXACT || SAFE_VIEW_MIME_PREFIXES.any { clean.startsWith(it) }
}

/**
 * A1 : plafond de téléchargement des pièces jointes — le corps est copié en
 * streaming vers le fichier de cache, jamais chargé intégralement en mémoire.
 */
const val MAX_DOWNLOAD_BYTES: Long = 100L * 1024L * 1024L

suspend fun downloadAndOpenAttachment(
    context: Context,
    attachment: AttachmentDto,
    downloadTo: suspend (attachmentId: Int, target: File, maxBytes: Long) -> Long,
): Result<Unit> = withContext(Dispatchers.IO) {
    runCatching {
        val dir = File(context.cacheDir, "shared_attachments").apply { mkdirs() }
        val safeName = sanitizeAttachmentFilename(attachment.filename, "piece_jointe_${attachment.id}")
        val target = File(dir, "${attachment.id}_$safeName")
        if (!target.isFile || target.length() == 0L) {
            val written = downloadTo(attachment.id, target, MAX_DOWNLOAD_BYTES)
            if (written <= 0L) error("Pièce jointe vide.")
        }

        val contentUri = FileProvider.getUriForFile(
            context,
            "${context.packageName}.fileprovider",
            target,
        )
        val mime = attachment.mimeType.ifBlank { "" }
        if (!isSafeToView(mime)) {
            error("Type de fichier non autorisé à l'ouverture (${mime.ifBlank { "inconnu" }}).")
        }
        val viewIntent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(contentUri, mime)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        withContext(Dispatchers.Main) {
            context.startActivity(Intent.createChooser(viewIntent, attachment.filename).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            })
        }
    }
}

suspend fun saveImageToGallery(
    context: Context,
    attachment: AttachmentDto,
    downloadBytes: suspend (Int) -> ByteArray,
): Result<Unit> = withContext(Dispatchers.IO) {
    runCatching {
        val bytes = downloadBytes(attachment.id)
        if (bytes.isEmpty()) error("Image vide.")
        val safeName = sanitizeAttachmentFilename(attachment.filename, "image_${attachment.id}.jpg")
        val mime = attachment.mimeType.ifBlank { "image/jpeg" }
        val resolver = context.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.Images.Media.DISPLAY_NAME, safeName)
            put(MediaStore.Images.Media.MIME_TYPE, mime)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                put(MediaStore.Images.Media.RELATIVE_PATH, "${Environment.DIRECTORY_PICTURES}/Conversations")
                put(MediaStore.Images.Media.IS_PENDING, 1)
            }
        }
        val uri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, values)
            ?: error("Impossible de créer l'image dans la galerie.")
        resolver.openOutputStream(uri)?.use { it.write(bytes) }
            ?: error("Écriture dans la galerie impossible.")
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            values.clear()
            values.put(MediaStore.Images.Media.IS_PENDING, 0)
            resolver.update(uri, values, null, null)
        }
    }
}
