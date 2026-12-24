package fr.borismallach.conversations.ui.chat

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.os.Build
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import fr.borismallach.conversations.data.model.AttachmentDto
import fr.borismallach.conversations.ui.icons.AppIcons
import fr.borismallach.conversations.ui.theme.ConversationsTheme
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

val VOICE_PLAYBACK_SPEEDS = listOf(1.0f, 1.5f, 2.0f)

fun nextPlaybackSpeed(current: Float): Float {
    val idx = VOICE_PLAYBACK_SPEEDS.indexOfFirst { kotlin.math.abs(it - current) < 0.05f }
    return if (idx < 0) VOICE_PLAYBACK_SPEEDS.first() else VOICE_PLAYBACK_SPEEDS[(idx + 1) % VOICE_PLAYBACK_SPEEDS.size]
}

fun formatPlaybackSpeed(speed: Float): String = when {
    kotlin.math.abs(speed - 1.5f) < 0.05f -> "1.5x"
    kotlin.math.abs(speed - 2.0f) < 0.05f -> "2x"
    else -> "1x"
}

fun formatAudioDuration(durationMs: Int): String {
    val totalSec = (durationMs.coerceAtLeast(0)) / 1000
    val min = totalSec / 60
    val sec = totalSec % 60
    return String.format(Locale.US, "%d:%02d", min, sec)
}

fun buildVoiceFilename(timestampMs: Long = System.currentTimeMillis()): String {
    val fmt = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US)
    return "vocal-${fmt.format(Date(timestampMs))}.m4a"
}

data class VoicePlaybackState(
    val activeAttachmentId: Int? = null,
    val loadingAttachmentId: Int? = null,
    val isPlaying: Boolean = false,
    val positionMs: Int = 0,
    val durationMs: Int = 0,
    val speed: Float = 1.0f,
)

data class VoiceRecordingState(
    val isRecording: Boolean = false,
    val elapsedSec: Int = 0,
)

class VoiceNotePlayer(
    private val cacheRootDir: File,
    private val scope: CoroutineScope,
    private val downloadBytes: suspend (Int) -> ByteArray,
    private val onError: (String) -> Unit,
    context: Context? = null,
) {
    private val audioManager = context?.applicationContext?.getSystemService(Context.AUDIO_SERVICE) as? AudioManager
    private var focusRequest: AudioFocusRequest? = null

    private fun requestAudioFocus() {
        val am = audioManager ?: return
        val req = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build(),
            )
            .setOnAudioFocusChangeListener { change ->
                if (change == AudioManager.AUDIOFOCUS_LOSS || change == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT) {
                    player?.takeIf { runCatching { it.isPlaying }.getOrDefault(false) }?.let { mp ->
                        runCatching { mp.pause() }
                        progressJob?.cancel()
                        _state.update { it.copy(isPlaying = false) }
                    }
                }
            }
            .build()
        focusRequest = req
        runCatching { am.requestAudioFocus(req) }
    }

    private fun abandonAudioFocus() {
        val am = audioManager ?: return
        focusRequest?.let { req -> runCatching { am.abandonAudioFocusRequest(req) } }
        focusRequest = null
    }
    private val _state = MutableStateFlow(VoicePlaybackState())
    val state: StateFlow<VoicePlaybackState> = _state.asStateFlow()

    private var player: MediaPlayer? = null
    private var progressJob: Job? = null

    fun togglePlay(attachment: AttachmentDto) {
        val cur = _state.value
        if (cur.loadingAttachmentId == attachment.id) return

        val mp = player
        if (cur.activeAttachmentId == attachment.id && mp != null) {
            if (cur.isPlaying) {
                runCatching { mp.pause() }
                progressJob?.cancel()
                _state.update { it.copy(isPlaying = false) }
            } else {
                runCatching {
                    requestAudioFocus()
                    mp.start()
                    applySpeedSafely(mp, _state.value.speed)
                }
                _state.update { it.copy(isPlaying = true) }
                startProgressTicker()
            }
            return
        }

        stopAndRelease(resetSpeed = false)
        _state.update {
            it.copy(
                activeAttachmentId = attachment.id,
                loadingAttachmentId = attachment.id,
                isPlaying = false,
                positionMs = 0,
                durationMs = 0,
            )
        }

        scope.launch {
            val cached = runCatching { ensureCachedFile(attachment) }.getOrElse { err ->
                _state.update { it.copy(activeAttachmentId = null, loadingAttachmentId = null) }
                onError(err.localizedMessage ?: "Impossible de charger le message vocal.")
                return@launch
            }

            try {
                val newPlayer = MediaPlayer().apply {
                    setDataSource(cached.absolutePath)
                    prepare()
                    setOnCompletionListener {
                        progressJob?.cancel()
                        runCatching { seekTo(0) }
                        _state.update { st -> st.copy(isPlaying = false, positionMs = 0) }
                    }
                }
                player = newPlayer
                val dur = newPlayer.duration.coerceAtLeast(0)
                requestAudioFocus()
                newPlayer.start()
                applySpeedSafely(newPlayer, _state.value.speed)
                _state.update {
                    it.copy(
                        activeAttachmentId = attachment.id,
                        loadingAttachmentId = null,
                        isPlaying = true,
                        positionMs = 0,
                        durationMs = dur,
                    )
                }
                startProgressTicker()
            } catch (e: Exception) {
                stopAndRelease(resetSpeed = false)
                onError("Lecture audio impossible : ${e.localizedMessage ?: "format non supporté"}")
            }
        }
    }

    fun seekToFraction(attachmentId: Int, fraction: Float) {
        val cur = _state.value
        val mp = player ?: return
        if (cur.activeAttachmentId != attachmentId || cur.durationMs <= 0) return
        val target = (fraction.coerceIn(0f, 1f) * cur.durationMs).toInt()
        runCatching { mp.seekTo(target) }
        _state.update { it.copy(positionMs = target) }
    }

    fun cycleSpeed() {
        val next = nextPlaybackSpeed(_state.value.speed)
        _state.update { it.copy(speed = next) }
        val mp = player
        if (mp != null && _state.value.isPlaying) {
            applySpeedSafely(mp, next)
        }
    }

    fun release() {
        stopAndRelease(resetSpeed = true)
    }

    private fun stopAndRelease(resetSpeed: Boolean) {
        progressJob?.cancel()
        progressJob = null
        abandonAudioFocus()
        player?.let { mp ->
            runCatching { if (mp.isPlaying) mp.stop() }
            runCatching { mp.release() }
        }
        player = null
        _state.update { cur ->
            VoicePlaybackState(speed = if (resetSpeed) 1.0f else cur.speed)
        }
    }

    private fun startProgressTicker() {
        progressJob?.cancel()
        progressJob = scope.launch {
            while (_state.value.isPlaying) {
                val mp = player ?: break
                val pos = runCatching { mp.currentPosition }.getOrDefault(0)
                _state.update { it.copy(positionMs = pos) }
                delay(150L)
            }
        }
    }

    private fun applySpeedSafely(mp: MediaPlayer, speed: Float) {
        runCatching {
            mp.playbackParams = mp.playbackParams.setSpeed(speed)
        }
    }

    private suspend fun ensureCachedFile(attachment: AttachmentDto): File = withContext(Dispatchers.IO) {
        val dir = File(cacheRootDir, "voice_cache").apply { mkdirs() }
        val ext = attachment.filename.substringAfterLast('.', "bin").take(8).filter { it.isLetterOrDigit() }.ifEmpty { "bin" }
        val target = File(dir, "voice_${attachment.id}.$ext")
        if (target.isFile && target.length() > 0L) return@withContext target
        val bytes = downloadBytes(attachment.id)
        if (bytes.isEmpty()) error("Fichier vocal vide.")
        target.writeBytes(bytes)
        target
    }
}

class VoiceNoteRecorder(
    private val context: Context,
    private val scope: CoroutineScope,
) {
    private val _state = MutableStateFlow(VoiceRecordingState())
    val state: StateFlow<VoiceRecordingState> = _state.asStateFlow()

    private var recorder: MediaRecorder? = null
    private var outputFile: File? = null
    private var timerJob: Job? = null

    fun start(): Result<Unit> = runCatching {
        cancel()
        val file = File(context.cacheDir, buildVoiceFilename())
        val rec = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            MediaRecorder(context)
        } else {
            @Suppress("DEPRECATION")
            MediaRecorder()
        }
        rec.apply {
            setAudioSource(MediaRecorder.AudioSource.MIC)
            setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            setAudioSamplingRate(44100)
            setAudioEncodingBitRate(96000)
            setMaxDuration(300_000)
            setOutputFile(file.absolutePath)
            prepare()
            start()
        }
        recorder = rec
        outputFile = file
        _state.value = VoiceRecordingState(isRecording = true, elapsedSec = 0)
        timerJob = scope.launch {
            val startMs = System.currentTimeMillis()
            while (_state.value.isRecording) {
                delay(250L)
                val sec = ((System.currentTimeMillis() - startMs) / 1000L).toInt()
                _state.update { it.copy(elapsedSec = sec) }
            }
        }
    }.onFailure {
        cancel()
    }

    fun cancel() {
        timerJob?.cancel()
        timerJob = null
        recorder?.let { r ->
            runCatching { r.stop() }
            runCatching { r.reset() }
            runCatching { r.release() }
        }
        recorder = null
        outputFile?.let { runCatching { it.delete() } }
        outputFile = null
        _state.value = VoiceRecordingState(isRecording = false, elapsedSec = 0)
    }

    suspend fun stopAndRead(): Result<PickedUploadFile> = withContext(Dispatchers.IO) {
        val file = outputFile
        val rec = recorder
        timerJob?.cancel()
        timerJob = null
        recorder = null
        outputFile = null
        _state.value = VoiceRecordingState(isRecording = false, elapsedSec = 0)

        runCatching {
            if (rec == null || file == null) error("Aucun enregistrement actif.")
            runCatching { rec.stop() }.onFailure {
                runCatching { rec.release() }
                runCatching { file.delete() }
                error("Enregistrement trop court.")
            }
            runCatching { rec.reset() }
            runCatching { rec.release() }
            val bytes = file.readBytes()
            runCatching { file.delete() }
            if (bytes.size < 256) error("Enregistrement vocal vide ou trop court.")
            PickedUploadFile(
                filename = file.name,
                mimeType = "audio/mp4",
                bytes = bytes,
            )
        }
    }
}

@Composable
fun VoiceNotePlayerCard(
    attachment: AttachmentDto,
    playback: VoicePlaybackState,
    onTogglePlay: () -> Unit,
    onSeek: (Float) -> Unit,
    onCycleSpeed: () -> Unit,
) {
    val p = ConversationsTheme.palette
    val isActive = playback.activeAttachmentId == attachment.id
    val isLoading = playback.loadingAttachmentId == attachment.id
    val isPlaying = isActive && playback.isPlaying
    val progress = if (isActive && playback.durationMs > 0) {
        (playback.positionMs.toFloat() / playback.durationMs.toFloat()).coerceIn(0f, 1f)
    } else {
        0f
    }

    Row(
        modifier = Modifier
            .fillMaxWidth(0.92f)
            .clip(RoundedCornerShape(14.dp))
            .background(p.bgInput)
            .border(1.dp, if (isActive) p.accent.copy(alpha = 0.6f) else p.border, RoundedCornerShape(14.dp))
            .padding(horizontal = 10.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Box(
            modifier = Modifier
                .size(34.dp)
                .clip(CircleShape)
                .background(p.accent)
                .clickable(enabled = !isLoading, onClick = onTogglePlay),
            contentAlignment = Alignment.Center,
        ) {
            if (isLoading) {
                CircularProgressIndicator(
                    modifier = Modifier.size(16.dp),
                    color = p.onAccent,
                    strokeWidth = 2.dp,
                )
            } else {
                Icon(
                    imageVector = if (isPlaying) AppIcons.Pause else AppIcons.Play,
                    contentDescription = if (isPlaying) "Pause" else "Lire",
                    tint = p.onAccent,
                    modifier = Modifier.size(15.dp),
                )
            }
        }

        Column(
            modifier = Modifier.weight(1f),
            verticalArrangement = Arrangement.spacedBy(5.dp),
        ) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(14.dp)
                    .pointerInput(attachment.id, isActive, playback.durationMs) {
                        detectTapGestures { offset ->
                            if (isActive && size.width > 0) {
                                onSeek((offset.x / size.width.toFloat()).coerceIn(0f, 1f))
                            }
                        }
                    },
                contentAlignment = Alignment.CenterStart,
            ) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(5.dp)
                        .clip(CircleShape)
                        .background(p.bgElevated),
                ) {
                    Box(
                        modifier = Modifier
                            .fillMaxHeight()
                            .fillMaxWidth(progress)
                            .clip(CircleShape)
                            .background(p.accent),
                    )
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = if (isActive && playback.durationMs > 0) {
                        "${formatAudioDuration(playback.positionMs)} / ${formatAudioDuration(playback.durationMs)}"
                    } else {
                        "Note vocale • ${formatBytes(attachment.size)}"
                    },
                    style = MaterialTheme.typography.labelSmall,
                    fontFamily = FontFamily.Monospace,
                    color = p.textMuted,
                )
            }
        }

        Box(
            modifier = Modifier
                .clip(RoundedCornerShape(8.dp))
                .background(if (isActive) p.accentSoft else p.bgElevated)
                .border(1.dp, if (isActive) p.accent else p.border, RoundedCornerShape(8.dp))
                .clickable(onClick = onCycleSpeed)
                .padding(horizontal = 8.dp, vertical = 4.dp),
        ) {
            Text(
                text = formatPlaybackSpeed(playback.speed),
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.SemiBold,
                fontFamily = FontFamily.Monospace,
                color = if (isActive) p.accent else p.textMuted,
            )
        }
    }
}

@Composable
fun VoiceRecordingBar(
    elapsedSec: Int,
    onCancel: () -> Unit,
    onSend: () -> Unit,
) {
    val p = ConversationsTheme.palette
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 10.dp, vertical = 10.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(p.dangerSoft)
            .border(1.dp, p.danger.copy(alpha = 0.5f), RoundedCornerShape(14.dp))
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(10.dp)
                    .clip(CircleShape)
                    .background(p.danger),
            )
            Text(
                text = "Enregistrement ${formatAudioDuration(elapsedSec * 1000)}",
                style = MaterialTheme.typography.labelMedium,
                fontFamily = FontFamily.Monospace,
                fontWeight = FontWeight.SemiBold,
                color = p.danger,
            )
        }

        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(p.bgSidebar)
                    .border(1.dp, p.border, RoundedCornerShape(10.dp))
                    .clickable(onClick = onCancel),
                contentAlignment = Alignment.Center,
            ) {
                Icon(AppIcons.Trash, contentDescription = "Annuler l'enregistrement", tint = p.danger, modifier = Modifier.size(16.dp))
            }

            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(p.accent)
                    .clickable(onClick = onSend),
                contentAlignment = Alignment.Center,
            ) {
                Icon(AppIcons.Send, contentDescription = "Envoyer la note vocale", tint = p.onAccent, modifier = Modifier.size(16.dp))
            }
        }
    }
}
