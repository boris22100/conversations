package fr.borismallach.conversations.ui.chat

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.rememberTransformableState
import androidx.compose.foundation.gestures.transformable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import coil.ImageLoader
import coil.compose.AsyncImage
import coil.request.ImageRequest
import fr.borismallach.conversations.data.model.AttachmentDto
import fr.borismallach.conversations.data.model.ChannelMediaDto
import fr.borismallach.conversations.data.model.PollDto
import fr.borismallach.conversations.ui.icons.AppIcons
import fr.borismallach.conversations.ui.theme.ConversationsTheme
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

data class PickedUploadFile(
    val filename: String,
    val mimeType: String,
    val bytes: ByteArray,
)

suspend fun readPickedUri(
    context: Context,
    uri: Uri,
    maxBytes: Long = 25L * 1024L * 1024L,
): Result<PickedUploadFile> = withContext(Dispatchers.IO) {
    runCatching {
        val resolver = context.contentResolver
        val mime = resolver.getType(uri) ?: "application/octet-stream"
        var name = "fichier"
        resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                val nameIdx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (nameIdx >= 0) c.getString(nameIdx)?.takeIf { it.isNotBlank() }?.let { name = it }
                val sizeIdx = c.getColumnIndex(OpenableColumns.SIZE)
                if (sizeIdx >= 0 && !c.isNull(sizeIdx)) {
                    val sz = c.getLong(sizeIdx)
                    if (sz > maxBytes) error("Fichier trop volumineux (max ${maxBytes / (1024 * 1024)} Mo).")
                }
            }
        }
        val bytes = resolver.openInputStream(uri)?.use { input ->
            val buf = input.readBytes()
            if (buf.size.toLong() > maxBytes) error("Fichier trop volumineux (max ${maxBytes / (1024 * 1024)} Mo).")
            buf
        } ?: error("Impossible de lire le fichier sélectionné.")
        if (bytes.isEmpty()) error("Fichier vide.")
        PickedUploadFile(filename = name, mimeType = mime, bytes = bytes)
    }
}

@Composable
fun InteractivePollCard(
    poll: PollDto,
    currentUserId: Int,
    currentUserRole: String,
    onVote: (Int) -> Unit,
    onClose: () -> Unit,
) {
    val p = ConversationsTheme.palette
    val total = poll.computedTotalVotes
    val canClose = !poll.closed && (poll.createdBy == currentUserId || currentUserRole == "admin")

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(p.bgSurface)
            .border(1.dp, p.border, RoundedCornerShape(14.dp))
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(
                modifier = Modifier.weight(1f),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Icon(AppIcons.Poll, contentDescription = null, tint = p.accent, modifier = Modifier.size(16.dp))
                Text(
                    text = poll.question,
                    style = MaterialTheme.typography.titleSmall,
                    color = p.textMain,
                )
            }
            if (poll.closed) {
                Box(
                    modifier = Modifier
                        .clip(CircleShape)
                        .background(p.bgElevated)
                        .border(0.5.dp, p.border, CircleShape)
                        .padding(horizontal = 7.dp, vertical = 2.dp),
                ) {
                    Text("Clôturé", style = MaterialTheme.typography.labelSmall, color = p.textMuted)
                }
            }
        }

        poll.options.forEach { opt ->
            val isMine = opt.isVotedBy(currentUserId)
            val ratio = if (total > 0) (opt.votes.toFloat() / total.toFloat()).coerceIn(0f, 1f) else 0f
            val pct = (ratio * 100f).toInt()

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(p.bgInput)
                    .border(
                        width = 1.dp,
                        color = if (isMine) p.accent else p.border,
                        shape = RoundedCornerShape(10.dp),
                    )
                    .clickable(enabled = !poll.closed) { onVote(opt.id) },
            ) {
                if (ratio > 0f) {
                    Box(
                        modifier = Modifier
                            .matchParentSize(),
                    ) {
                        Box(
                            modifier = Modifier
                                .fillMaxHeight()
                                .fillMaxWidth(ratio)
                                .background(if (isMine) p.accent.copy(alpha = 0.25f) else p.bgElevated),
                        )
                    }
                }

                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(
                        modifier = Modifier.weight(1f),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        if (isMine) {
                            Icon(
                                AppIcons.CheckCircle,
                                contentDescription = "Voté",
                                tint = p.accent,
                                modifier = Modifier.size(14.dp),
                            )
                        }
                        Text(
                            text = opt.label,
                            style = MaterialTheme.typography.bodySmall,
                            fontWeight = if (isMine) FontWeight.SemiBold else FontWeight.Normal,
                            color = p.textMain,
                        )
                    }
                    Text(
                        text = "${opt.votes} ($pct%)",
                        style = MaterialTheme.typography.labelSmall,
                        color = if (isMine) p.accent else p.textMuted,
                    )
                }
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                text = buildString {
                    append("$total vote${if (total > 1) "s" else ""}")
                    if (poll.multiple) append(" • choix multiple")
                },
                style = MaterialTheme.typography.labelSmall,
                color = p.textMuted,
            )
            if (canClose) {
                Text(
                    text = "Clôturer",
                    style = MaterialTheme.typography.labelMedium,
                    color = p.danger,
                    modifier = Modifier
                        .clip(RoundedCornerShape(6.dp))
                        .clickable(onClick = onClose)
                        .padding(horizontal = 6.dp, vertical = 2.dp),
                )
            }
        }
    }
}

@Composable
fun CreatePollDialog(
    isCreating: Boolean,
    onCreate: (String, List<String>, Boolean) -> Unit,
    onDismiss: () -> Unit,
) {
    val p = ConversationsTheme.palette
    var question by remember { mutableStateOf("") }
    var multiple by remember { mutableStateOf(false) }
    val options = remember { mutableStateListOf("", "") }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = p.glassSurface,
        shape = RoundedCornerShape(24.dp),
        tonalElevation = 6.dp,
        titleContentColor = p.textMain,
        title = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(AppIcons.Poll, contentDescription = null, tint = p.accent, modifier = Modifier.size(18.dp))
                Text("Nouveau sondage", style = MaterialTheme.typography.titleMedium)
            }
        },
        text = {
            Column(
                modifier = Modifier.heightIn(max = 380.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                OutlinedTextField(
                    value = question,
                    onValueChange = { question = it },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    label = { Text("Question") },
                    placeholder = { Text("On mange où ce midi ?") },
                )

                Text("Options (2 à 8)", style = MaterialTheme.typography.labelMedium, color = p.textMuted)
                options.forEachIndexed { idx, value ->
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        OutlinedTextField(
                            value = value,
                            onValueChange = { options[idx] = it },
                            modifier = Modifier.weight(1f),
                            singleLine = true,
                            shape = RoundedCornerShape(10.dp),
                            placeholder = { Text("Option ${idx + 1}") },
                        )
                        if (options.size > 2) {
                            IconButton(
                                onClick = { options.removeAt(idx) },
                                modifier = Modifier.size(32.dp),
                            ) {
                                Icon(AppIcons.Close, contentDescription = "Retirer", tint = p.textMuted, modifier = Modifier.size(15.dp))
                            }
                        }
                    }
                }

                if (options.size < 8) {
                    TextButton(onClick = { options.add("") }) {
                        Icon(AppIcons.Plus, contentDescription = null, tint = p.accent, modifier = Modifier.size(15.dp))
                        Spacer(modifier = Modifier.width(6.dp))
                        Text("Ajouter une option", color = p.accent, style = MaterialTheme.typography.labelMedium)
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Text("Autoriser plusieurs choix", style = MaterialTheme.typography.bodySmall, color = p.textMain)
                    Switch(checked = multiple, onCheckedChange = { multiple = it })
                }
            }
        },
        confirmButton = {
            val validCount = options.map { it.trim() }.filter { it.isNotEmpty() }.distinctBy { it.lowercase() }.size
            Button(
                onClick = { onCreate(question, options.toList(), multiple) },
                enabled = !isCreating && question.isNotBlank() && validCount >= 2,
                colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
            ) {
                Text("Publier")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Annuler", color = p.textMuted) }
        },
    )
}

@Composable
fun FullscreenImageViewerDialog(
    attachment: AttachmentDto,
    imageUrl: String,
    imageLoader: ImageLoader,
    onOpenExternal: () -> Unit,
    onDismiss: () -> Unit,
) {
    val context = LocalContext.current
    var scale by remember { mutableFloatStateOf(1f) }
    var offset by remember { mutableStateOf(Offset.Zero) }
    val transformState = rememberTransformableState { zoomChange, panChange, _ ->
        val nextScale = (scale * zoomChange).coerceIn(1f, 4f)
        scale = nextScale
        offset = if (nextScale > 1f) offset + panChange else Offset.Zero
    }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Color.Black.copy(alpha = 0.94f)),
        ) {
            AsyncImage(
                model = ImageRequest.Builder(context).data(imageUrl).crossfade(true).build(),
                imageLoader = imageLoader,
                contentDescription = attachment.filename,
                contentScale = ContentScale.Fit,
                modifier = Modifier
                    .fillMaxSize()
                    .graphicsLayer(
                        scaleX = scale,
                        scaleY = scale,
                        translationX = offset.x,
                        translationY = offset.y,
                    )
                    .transformable(state = transformState),
            )

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .align(Alignment.TopCenter)
                    .background(Color.Black.copy(alpha = 0.55f))
                    .statusBarsPadding()
                    .padding(horizontal = 12.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = attachment.filename,
                        style = MaterialTheme.typography.titleSmall,
                        color = Color.White,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(
                        text = formatBytes(attachment.size),
                        style = MaterialTheme.typography.labelSmall,
                        color = Color.White.copy(alpha = 0.72f),
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    IconButton(onClick = onOpenExternal) {
                        Icon(AppIcons.ExternalLink, contentDescription = "Ouvrir", tint = Color.White, modifier = Modifier.size(18.dp))
                    }
                    IconButton(onClick = onDismiss) {
                        Icon(AppIcons.Close, contentDescription = "Fermer", tint = Color.White, modifier = Modifier.size(20.dp))
                    }
                }
            }
        }
    }
}

@Composable
fun MediaGalleryDialog(
    selectedKind: String,
    items: List<ChannelMediaDto>,
    isLoading: Boolean,
    imageLoader: ImageLoader,
    resolveUrl: (String) -> String,
    onSelectKind: (String) -> Unit,
    onOpenImage: (AttachmentDto) -> Unit,
    onOpenFile: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    val p = ConversationsTheme.palette
    val context = LocalContext.current
    val filters = listOf("all" to "Tout", "images" to "Images", "files" to "Fichiers", "voice" to "Vocaux")

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = p.glassSurface,
        shape = RoundedCornerShape(24.dp),
        tonalElevation = 6.dp,
        titleContentColor = p.textMain,
        title = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(AppIcons.ImageGallery, contentDescription = null, tint = p.accent, modifier = Modifier.size(18.dp))
                Text("Médias du canal", style = MaterialTheme.typography.titleMedium)
            }
        },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    filters.forEach { (kindKey, label) ->
                        val active = kindKey == selectedKind
                        Box(
                            modifier = Modifier
                                .weight(1f)
                                .clip(RoundedCornerShape(8.dp))
                                .background(if (active) p.accent else p.bgElevated)
                                .clickable { onSelectKind(kindKey) }
                                .padding(vertical = 6.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            Text(
                                text = label,
                                style = MaterialTheme.typography.labelSmall,
                                color = if (active) p.onAccent else p.textMuted,
                            )
                        }
                    }
                }

                if (isLoading) {
                    Box(modifier = Modifier.fillMaxWidth().padding(20.dp), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator(modifier = Modifier.size(22.dp), color = p.accent, strokeWidth = 2.dp)
                    }
                } else if (items.isEmpty()) {
                    Text("Aucun média partagé dans ce canal.", style = MaterialTheme.typography.bodySmall, color = p.textMuted)
                } else {
                    Column(
                        modifier = Modifier.heightIn(max = 320.dp).verticalScroll(rememberScrollState()),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        items.forEach { m ->
                            val url = resolveUrl("/api/files/${m.id}")
                            val isImg = !m.isVoice && m.mimeType.startsWith("image/")
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(10.dp))
                                    .background(p.bgInput)
                                    .border(1.dp, p.border, RoundedCornerShape(10.dp))
                                    .clickable {
                                        if (isImg) onOpenImage(m.toAttachment()) else onOpenFile(url)
                                    }
                                    .padding(8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                if (isImg) {
                                    AsyncImage(
                                        model = ImageRequest.Builder(context).data(url).crossfade(true).build(),
                                        imageLoader = imageLoader,
                                        contentDescription = m.filename,
                                        contentScale = ContentScale.Crop,
                                        modifier = Modifier.size(44.dp).clip(RoundedCornerShape(8.dp)),
                                    )
                                } else {
                                    Box(
                                        modifier = Modifier
                                            .size(44.dp)
                                            .clip(RoundedCornerShape(8.dp))
                                            .background(p.bgElevated),
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        Icon(
                                            imageVector = if (m.isVoice) AppIcons.Mic else AppIcons.FileDoc,
                                            contentDescription = null,
                                            tint = p.accent,
                                            modifier = Modifier.size(18.dp),
                                        )
                                    }
                                }
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(m.filename, style = MaterialTheme.typography.bodySmall, color = p.textMain, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text(
                                        text = "${m.username} • ${formatBytes(m.size)} • ${formatTimestamp(m.createdAt)}",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = p.textMuted,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                    )
                                }
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) { Text("Fermer", color = p.textMuted) }
        },
    )
}
