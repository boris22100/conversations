package fr.borismallach.conversations.ui.chat

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import fr.borismallach.conversations.data.model.*
import fr.borismallach.conversations.data.network.ApiException
import fr.borismallach.conversations.data.network.ConversationsApiClient
import fr.borismallach.conversations.data.storage.SessionStorage
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.encodeToString
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.MapSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.io.File
import java.util.UUID

enum class WsConnectionState {
    CONNECTING,
    CONNECTED,
    DISCONNECTED,
}

data class ChatUiState(
    val currentUser: UserProfile,
    val spaces: List<SpaceDto> = emptyList(),
    val currentSpaceId: Int = 1,
    val channels: List<ChannelDto> = emptyList(),
    val users: List<UserSummaryDto> = emptyList(),
    val presenceMap: Map<Int, String> = emptyMap(),
    val currentChannelId: Int? = null,
    val messages: List<MessageDto> = emptyList(),
    val hasMoreMessages: Boolean = false,
    val isLoadingMessages: Boolean = false,
    val isLoadingMore: Boolean = false,
    val pinnedMessages: List<MessageDto> = emptyList(),
    val pinsExpanded: Boolean = false,
    val composerText: String = "",
    val replyTo: MessageDto? = null,
    val editingMessage: MessageDto? = null,
    val typingUsers: List<String> = emptyList(),
    val outbox: List<OutboxMessage> = emptyList(),
    val wsState: WsConnectionState = WsConnectionState.DISCONNECTED,
    val searchOpen: Boolean = false,
    val searchQuery: String = "",
    val searchResults: List<SearchResultDto> = emptyList(),
    val isSearching: Boolean = false,
    val createChannelOpen: Boolean = false,
    val isCreatingChannel: Boolean = false,
    val errorBanner: String? = null,
    val pendingJitsiUrl: String? = null,
    val isUploading: Boolean = false,
    val createPollOpen: Boolean = false,
    val isCreatingPoll: Boolean = false,
    val mediaGalleryOpen: Boolean = false,
    val mediaGalleryKind: String = "all",
    val mediaGalleryItems: List<ChannelMediaDto> = emptyList(),
    val isLoadingGallery: Boolean = false,
    val lightboxAttachment: AttachmentDto? = null,
    val profileModalOpen: Boolean = false,
    val isSavingProfile: Boolean = false,
    val profileFeedback: String? = null,
    val totpSetupData: TotpSetupResponse? = null,
    val totpBackupCodes: List<String> = emptyList(),
    val spaceModalOpen: Boolean = false,
    val createSpaceOpen: Boolean = false,
    val spaceMembers: List<SpaceMemberDto> = emptyList(),
    val isSavingSpace: Boolean = false,
    val spaceFeedback: String? = null,
    val isOnline: Boolean = true,
) {
    val currentSpace: SpaceDto? get() = spaces.find { it.id == currentSpaceId } ?: spaces.firstOrNull()
    val currentChannel: ChannelDto? get() = channels.find { it.id == currentChannelId }
    val publicAndPrivateChannels: List<ChannelDto> get() = channels.filter { it.type != "dm" }
    val dmChannels: List<ChannelDto> get() = channels.filter { it.type == "dm" }
}

class ChatViewModel(
    private val apiClient: ConversationsApiClient,
    private val storage: SessionStorage,
    currentUser: UserProfile,
    private val autoConnectWs: Boolean = true,
    private val onSessionExpired: () -> Unit = {},
    private val onTokenRotated: (String) -> Unit = {},
    private val onUserUpdated: (UserProfile) -> Unit = {},
    private val onScheduleOutboxWork: () -> Unit = {},
    private val backgroundGraceMs: Long = 15_000L,
) : ViewModel() {

    private val _uiState = MutableStateFlow(
        ChatUiState(
            currentUser = currentUser,
            currentSpaceId = storage.lastSpaceId.coerceAtLeast(1),
            outbox = loadOutbox(),
        ),
    )
    val uiState: StateFlow<ChatUiState> = _uiState.asStateFlow()

    private var webSocket: WebSocket? = null
    private var reconnectJob: Job? = null
    private var heartbeatJob: Job? = null
    private var reconnectAttempt: Int = 0
    private var latestSyncId: Int = 0
    private var initialSyncDone: Boolean = false
    private var lastTypingSentMs: Long = 0L
    private var stopped: Boolean = false
    private var started: Boolean = false
    private var isInForeground: Boolean = true
    private var wasBackgrounded: Boolean = false
    private var backgroundDisconnectJob: Job? = null
    private var isFlushingOutbox: Boolean = false

    fun start(): Job = viewModelScope.launch {
        if (started) return@launch
        started = true
        stopped = false
        loadWorkspace(selectInitialChannel = true).join()
        if (autoConnectWs) {
            connectWebSocket()
        }
    }

    fun onAppBackground() {
        isInForeground = false
        wasBackgrounded = true
        if (_uiState.value.wsState == WsConnectionState.CONNECTED) {
            sendActivityState(away = true)
        }
        backgroundDisconnectJob?.cancel()
        backgroundDisconnectJob = viewModelScope.launch {
            delay(backgroundGraceMs)
            if (!isInForeground && !stopped) {
                pauseWebSocketForBackground()
            }
        }
    }

    fun onAppForeground() {
        isInForeground = true
        backgroundDisconnectJob?.cancel()
        backgroundDisconnectJob = null
        reloadOutboxFromStorage()
        val returningFromBg = wasBackgrounded
        wasBackgrounded = false
        if (!started || stopped) return

        reconnectAttempt = 0
        val needsWorkspace = _uiState.value.spaces.isEmpty()
        if (needsWorkspace) {
            viewModelScope.launch {
                loadWorkspace(selectInitialChannel = true).join()
                if (autoConnectWs && isInForeground && _uiState.value.wsState == WsConnectionState.DISCONNECTED) {
                    connectWebSocket()
                }
                flushOutbox()
            }
            return
        }

        if (_uiState.value.wsState == WsConnectionState.CONNECTED) {
            if (returningFromBg) {
                sendActivityState(away = false)
                viewModelScope.launch {
                    syncMissedEvents()
                    flushOutbox()
                }
            }
        } else if (autoConnectWs && _uiState.value.wsState == WsConnectionState.DISCONNECTED) {
            connectWebSocket()
        } else if (returningFromBg) {
            viewModelScope.launch { flushOutbox() }
        }
    }

    fun onConnectivityChanged(online: Boolean) {
        _uiState.update { it.copy(isOnline = online) }
    }

    fun onNetworkAvailable() {
        _uiState.update { it.copy(isOnline = true) }
        reloadOutboxFromStorage()
        if (!started || stopped) return
        reconnectAttempt = 0
        if (_uiState.value.outbox.isNotEmpty()) {
            onScheduleOutboxWork()
        }
        if (!isInForeground) return

        if (_uiState.value.spaces.isEmpty()) {
            viewModelScope.launch {
                loadWorkspace(selectInitialChannel = true).join()
                if (autoConnectWs && isInForeground && _uiState.value.wsState != WsConnectionState.CONNECTED) {
                    connectWebSocket()
                }
                flushOutbox()
            }
            return
        }

        if (autoConnectWs && _uiState.value.wsState != WsConnectionState.CONNECTED) {
            connectWebSocket()
        } else {
            viewModelScope.launch {
                syncMissedEvents()
                flushOutbox()
            }
        }
    }

    private fun pauseWebSocketForBackground() {
        reconnectJob?.cancel()
        heartbeatJob?.cancel()
        webSocket?.close(1000, "background")
        webSocket = null
        _uiState.update { it.copy(wsState = WsConnectionState.DISCONNECTED) }
    }

    private fun sendActivityState(away: Boolean) {
        sendWsJson(
            buildJsonObject {
                put("type", "activity")
                put("away", away)
            },
        )
    }

    fun disconnect() {
        stopped = true
        backgroundDisconnectJob?.cancel()
        reconnectJob?.cancel()
        heartbeatJob?.cancel()
        webSocket?.close(1000, "logout")
        webSocket = null
        _uiState.update { it.copy(wsState = WsConnectionState.DISCONNECTED) }
    }

    override fun onCleared() {
        disconnect()
        super.onCleared()
    }

    fun showError(message: String) {
        _uiState.update { it.copy(errorBanner = message) }
    }

    suspend fun downloadAttachmentBytes(attachmentId: Int): ByteArray =
        apiClient.downloadBytes("/api/files/$attachmentId")

    /**
     * A1 : téléchargement en streaming (pièces jointes) — le corps est écrit
     * directement dans le fichier cible avec un plafond de taille.
     */
    fun attachmentFileDownloader(): suspend (attachmentId: Int, target: File, maxBytes: Long) -> Long =
        { attachmentId, target, maxBytes ->
            apiClient.downloadToFile("/api/files/$attachmentId", target, maxBytes)
        }

    fun clearError() {
        _uiState.update { it.copy(errorBanner = null) }
    }

    fun consumePendingJitsiUrl() {
        _uiState.update { it.copy(pendingJitsiUrl = null) }
    }

    fun loadWorkspace(selectInitialChannel: Boolean = false): Job = viewModelScope.launch {
        try {
            val spaces = apiClient.getSpaces()
            val savedSpace = _uiState.value.currentSpaceId
            val activeSpaceId = spaces.find { it.id == savedSpace }?.id ?: spaces.firstOrNull()?.id ?: 1
            storage.lastSpaceId = activeSpaceId

            val channels = apiClient.getChannels(activeSpaceId)
            val users = runCatching { apiClient.getUsers(activeSpaceId) }.getOrDefault(emptyList())
            val initPresence = buildMap<Int, String> {
                users.forEach { u -> put(u.id, u.effectiveStatus ?: u.status) }
            }

            _uiState.update { cur ->
                cur.copy(
                    spaces = spaces,
                    currentSpaceId = activeSpaceId,
                    channels = channels,
                    users = users,
                    presenceMap = cur.presenceMap + initPresence,
                    errorBanner = null,
                )
            }

            if (selectInitialChannel || _uiState.value.currentChannelId == null || channels.none { it.id == _uiState.value.currentChannelId }) {
                val targetChannel = channels.find { it.id == storage.lastChannelId }
                    ?: channels.firstOrNull { it.type != "dm" }
                    ?: channels.firstOrNull()
                if (targetChannel != null) {
                    selectChannel(targetChannel.id).join()
                } else {
                    _uiState.update { it.copy(currentChannelId = null, messages = emptyList(), pinnedMessages = emptyList()) }
                }
            }

            if (!initialSyncDone) {
                initialSyncDone = true
                runCatching { apiClient.syncMessages(afterId = 0) }.onSuccess { sync ->
                    latestSyncId = maxOf(latestSyncId, sync.latestId)
                    mergePresenceStrings(sync.statuses)
                }
            }
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    fun openNotificationTarget(spaceId: Int, channelId: Int): Job = viewModelScope.launch {
        if (channelId <= 0) return@launch
        val safeSpace = spaceId.coerceAtLeast(1)
        storage.lastSpaceId = safeSpace
        storage.lastChannelId = channelId
        if (!started) {
            _uiState.update { it.copy(currentSpaceId = safeSpace) }
            return@launch
        }
        if (_uiState.value.currentSpaceId != safeSpace || _uiState.value.channels.none { it.id == channelId }) {
            _uiState.update {
                it.copy(
                    currentSpaceId = safeSpace,
                    currentChannelId = null,
                    messages = emptyList(),
                    pinnedMessages = emptyList(),
                )
            }
            loadWorkspace(selectInitialChannel = true).join()
        } else {
            selectChannel(channelId).join()
        }
    }

    fun selectSpace(spaceId: Int): Job = viewModelScope.launch {
        if (_uiState.value.currentSpaceId == spaceId) return@launch
        storage.lastSpaceId = spaceId
        _uiState.update {
            it.copy(
                currentSpaceId = spaceId,
                currentChannelId = null,
                messages = emptyList(),
                pinnedMessages = emptyList(),
                replyTo = null,
                editingMessage = null,
                typingUsers = emptyList(),
                errorBanner = null,
            )
        }
        loadWorkspace(selectInitialChannel = true).join()
    }

    fun selectChannel(channelId: Int): Job = viewModelScope.launch {
        storage.lastChannelId = channelId
        _uiState.update {
            it.copy(
                currentChannelId = channelId,
                isLoadingMessages = true,
                replyTo = null,
                editingMessage = null,
                typingUsers = emptyList(),
                pinsExpanded = false,
                errorBanner = null,
            )
        }
        try {
            val page = apiClient.getMessagesPage(channelId, limit = 50, beforeId = null)
            val pins = runCatching { apiClient.getPinnedMessages(channelId) }.getOrDefault(emptyList())
            val maxId = page.items.maxOfOrNull { it.id } ?: 0
            if (maxId > latestSyncId) latestSyncId = maxId

            _uiState.update { cur ->
                cur.copy(
                    messages = page.items,
                    hasMoreMessages = page.hasMore,
                    isLoadingMessages = false,
                    pinnedMessages = pins,
                    channels = cur.channels.map { ch ->
                        if (ch.id == channelId) ch.copy(unreadCount = 0) else ch
                    },
                )
            }
            runCatching { apiClient.markChannelRead(channelId, maxId.takeIf { it > 0 }) }
            refreshSpacesSilently()
        } catch (e: Exception) {
            _uiState.update { it.copy(isLoadingMessages = false) }
            handleApiError(e)
        }
    }

    fun loadOlderMessages(): Job = viewModelScope.launch {
        val state = _uiState.value
        val chId = state.currentChannelId ?: return@launch
        if (!state.hasMoreMessages || state.isLoadingMore) return@launch
        val oldestId = state.messages.firstOrNull()?.id ?: return@launch

        _uiState.update { it.copy(isLoadingMore = true) }
        try {
            val page = apiClient.getMessagesPage(chId, limit = 50, beforeId = oldestId)
            _uiState.update { cur ->
                val existingIds = cur.messages.map { it.id }.toHashSet()
                val older = page.items.filterNot { it.id in existingIds }
                cur.copy(
                    messages = older + cur.messages,
                    hasMoreMessages = page.hasMore,
                    isLoadingMore = false,
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isLoadingMore = false) }
            handleApiError(e)
        }
    }

    fun openOrCreateDm(targetUserId: Int): Job = viewModelScope.launch {
        val spaceId = _uiState.value.currentSpaceId
        try {
            val dm = apiClient.getOrCreateDm(targetUserId, spaceId)
            val channels = runCatching { apiClient.getChannels(spaceId) }.getOrNull()
            if (channels != null) {
                _uiState.update { it.copy(channels = channels) }
            }
            selectChannel(dm.id).join()
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    fun openCreateChannelDialog(open: Boolean) {
        _uiState.update { it.copy(createChannelOpen = open, errorBanner = null) }
    }

    fun createChannel(name: String, isPrivate: Boolean, memberIds: List<Int>): Job = viewModelScope.launch {
        val trimmed = name.trim()
        if (trimmed.isEmpty()) return@launch
        _uiState.update { it.copy(isCreatingChannel = true, errorBanner = null) }
        try {
            val created = apiClient.createChannel(
                ChannelCreateRequest(
                    name = trimmed,
                    type = if (isPrivate) "private" else "public",
                    memberIds = if (isPrivate) memberIds else emptyList(),
                    spaceId = _uiState.value.currentSpaceId,
                ),
            )
            val channels = apiClient.getChannels(_uiState.value.currentSpaceId)
            _uiState.update {
                it.copy(
                    channels = channels,
                    createChannelOpen = false,
                    isCreatingChannel = false,
                )
            }
            selectChannel(created.id).join()
        } catch (e: Exception) {
            _uiState.update { it.copy(isCreatingChannel = false) }
            handleApiError(e)
        }
    }

    fun toggleCurrentChannelMute(): Job = viewModelScope.launch {
        val ch = _uiState.value.currentChannel ?: return@launch
        val nextMuted = !ch.muted
        try {
            val resp = apiClient.toggleMuteChannel(ch.id, nextMuted)
            _uiState.update { cur ->
                cur.copy(
                    channels = cur.channels.map { c ->
                        if (c.id == ch.id) c.copy(muted = resp.muted) else c
                    },
                )
            }
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    fun startJitsi(): Job = viewModelScope.launch {
        val chId = _uiState.value.currentChannelId ?: return@launch
        try {
            val resp = apiClient.startJitsi(chId)
            _uiState.update { it.copy(pendingJitsiUrl = resp.url) }
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    fun togglePinsExpanded() {
        _uiState.update { it.copy(pinsExpanded = !it.pinsExpanded) }
    }

    fun updateComposerText(value: String) {
        _uiState.update { it.copy(composerText = value) }
        val now = System.currentTimeMillis()
        val chId = _uiState.value.currentChannelId
        if (value.isNotBlank() && chId != null && _uiState.value.editingMessage == null && now - lastTypingSentMs > 2500L) {
            lastTypingSentMs = now
            sendWsJson(
                buildJsonObject {
                    put("type", "typing")
                    put("channel_id", chId)
                },
            )
        }
    }

    fun insertMention(username: String) {
        val cur = _uiState.value.composerText
        val replaced = cur.replace(Regex("(?<![a-zA-Z0-9._-])@[a-zA-Z0-9._-]*$"), "@$username ")
        _uiState.update { it.copy(composerText = replaced) }
    }

    fun startReply(message: MessageDto) {
        _uiState.update { it.copy(replyTo = message, editingMessage = null) }
    }

    fun startEdit(message: MessageDto) {
        _uiState.update {
            it.copy(
                editingMessage = message,
                replyTo = null,
                composerText = message.content,
            )
        }
    }

    fun cancelComposerMode() {
        val wasEditing = _uiState.value.editingMessage != null
        _uiState.update {
            it.copy(
                replyTo = null,
                editingMessage = null,
                composerText = if (wasEditing) "" else it.composerText,
            )
        }
    }

    fun sendComposer(): Job = viewModelScope.launch {
        val state = _uiState.value
        val text = state.composerText.trim()
        if (text.isEmpty()) return@launch

        val editing = state.editingMessage
        if (editing != null) {
            try {
                val res = apiClient.editMessage(editing.id, text)
                _uiState.update { cur ->
                    cur.copy(
                        composerText = "",
                        editingMessage = null,
                        messages = cur.messages.map { m ->
                            if (m.id == editing.id) m.copy(content = res.content, editedAt = res.editedAt ?: m.editedAt) else m
                        },
                    )
                }
            } catch (e: Exception) {
                handleApiError(e)
            }
            return@launch
        }

        val chId = state.currentChannelId ?: return@launch
        val replyId = state.replyTo?.id
        val sent = sendMessageOverWs(chId, text, replyId)
        if (!sent) {
            enqueueOutbox(
                OutboxMessage(
                    id = UUID.randomUUID().toString(),
                    channelId = chId,
                    content = text,
                    replyToId = replyId,
                    createdMs = System.currentTimeMillis(),
                ),
            )
        }
        _uiState.update { it.copy(composerText = "", replyTo = null) }
    }

    fun toggleReaction(messageId: Int, emoji: String): Job = viewModelScope.launch {
        try {
            val res = apiClient.toggleReaction(messageId, emoji)
            _uiState.update { cur ->
                cur.copy(
                    messages = cur.messages.map { m ->
                        if (m.id == messageId) m.copy(reactions = res.reactions) else m
                    },
                )
            }
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    fun togglePin(messageId: Int): Job = viewModelScope.launch {
        try {
            val res = apiClient.togglePin(messageId)
            val chId = _uiState.value.currentChannelId
            _uiState.update { cur ->
                cur.copy(
                    messages = cur.messages.map { m ->
                        if (m.id == messageId) m.copy(pinned = res.pinned) else m
                    },
                )
            }
            if (chId != null) {
                val pins = runCatching { apiClient.getPinnedMessages(chId) }.getOrNull()
                if (pins != null) {
                    _uiState.update { it.copy(pinnedMessages = pins) }
                }
            }
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    fun deleteMessage(messageId: Int): Job = viewModelScope.launch {
        try {
            apiClient.deleteMessage(messageId)
            applyMessageDeleted(messageId)
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    // --- Médias, Visionneuse & Sondages (Lot 5A) ---
    fun uploadAttachment(
        filename: String,
        mimeType: String,
        bytes: ByteArray,
        isVoice: Boolean = false,
    ): Job = viewModelScope.launch {
        val chId = _uiState.value.currentChannelId ?: return@launch
        if (bytes.isEmpty()) return@launch
        val caption = if (isVoice) "" else _uiState.value.composerText.trim()
        _uiState.update { it.copy(isUploading = true, errorBanner = null) }
        try {
            val created = apiClient.uploadChannelFile(
                channelId = chId,
                filename = filename,
                mimeType = mimeType,
                bytes = bytes,
                content = caption,
                isVoice = isVoice,
            )
            _uiState.update { cur ->
                val exists = cur.messages.any { it.id == created.id }
                cur.copy(
                    isUploading = false,
                    composerText = if (isVoice) cur.composerText else "",
                    messages = if (exists || cur.currentChannelId != created.channelId) cur.messages else cur.messages + created,
                )
            }
            if (created.id > latestSyncId) latestSyncId = created.id
        } catch (e: Exception) {
            _uiState.update { it.copy(isUploading = false) }
            handleApiError(e)
        }
    }

    fun openLightbox(attachment: AttachmentDto?) {
        _uiState.update { it.copy(lightboxAttachment = attachment) }
    }

    fun openMediaGallery(open: Boolean) {
        _uiState.update {
            it.copy(
                mediaGalleryOpen = open,
                mediaGalleryKind = if (open) "all" else it.mediaGalleryKind,
                mediaGalleryItems = if (open) it.mediaGalleryItems else emptyList(),
            )
        }
        if (open) loadMediaGallery("all")
    }

    fun loadMediaGallery(kind: String = _uiState.value.mediaGalleryKind): Job = viewModelScope.launch {
        val chId = _uiState.value.currentChannelId ?: return@launch
        _uiState.update { it.copy(mediaGalleryKind = kind, isLoadingGallery = true, errorBanner = null) }
        try {
            val items = apiClient.getChannelMedia(chId, kind = kind, limit = 80)
            _uiState.update { it.copy(mediaGalleryItems = items, isLoadingGallery = false) }
        } catch (e: Exception) {
            _uiState.update { it.copy(isLoadingGallery = false) }
            handleApiError(e)
        }
    }

    fun openCreatePollDialog(open: Boolean) {
        _uiState.update { it.copy(createPollOpen = open, errorBanner = null) }
    }

    fun createPoll(question: String, options: List<String>, multiple: Boolean): Job = viewModelScope.launch {
        val chId = _uiState.value.currentChannelId ?: return@launch
        val cleanQ = question.trim()
        val cleanOpts = options.map { it.trim() }.filter { it.isNotEmpty() }.distinctBy { it.lowercase() }
        if (cleanQ.isEmpty() || cleanOpts.size < 2) {
            _uiState.update { it.copy(errorBanner = "Un sondage nécessite une question et au moins 2 options distinctes.") }
            return@launch
        }
        _uiState.update { it.copy(isCreatingPoll = true, errorBanner = null) }
        try {
            val created = apiClient.createPoll(chId, PollCreateRequest(cleanQ, cleanOpts, multiple))
            _uiState.update { cur ->
                val exists = cur.messages.any { it.id == created.id }
                cur.copy(
                    isCreatingPoll = false,
                    createPollOpen = false,
                    messages = if (exists || cur.currentChannelId != created.channelId) cur.messages else cur.messages + created,
                )
            }
            if (created.id > latestSyncId) latestSyncId = created.id
        } catch (e: Exception) {
            _uiState.update { it.copy(isCreatingPoll = false) }
            handleApiError(e)
        }
    }

    fun votePoll(pollId: Int, optionId: Int): Job = viewModelScope.launch {
        try {
            val res = apiClient.votePoll(pollId, optionId)
            val updatedPoll = res.poll ?: return@launch
            _uiState.update { cur ->
                cur.copy(
                    messages = cur.messages.map { m ->
                        if (m.poll?.id == pollId) m.copy(poll = updatedPoll) else m
                    },
                )
            }
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    fun closePoll(pollId: Int): Job = viewModelScope.launch {
        try {
            val res = apiClient.closePoll(pollId)
            val updatedPoll = res.poll ?: return@launch
            _uiState.update { cur ->
                cur.copy(
                    messages = cur.messages.map { m ->
                        if (m.poll?.id == pollId) m.copy(poll = updatedPoll) else m
                    },
                )
            }
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    // --- Profil, Avatar & 2FA TOTP (Lot 5C) ---
    fun openProfileModal(open: Boolean) {
        _uiState.update {
            it.copy(
                profileModalOpen = open,
                profileFeedback = null,
                totpSetupData = if (open) it.totpSetupData else null,
                totpBackupCodes = if (open) it.totpBackupCodes else emptyList(),
            )
        }
    }

    private fun applyRotatedTokenIfPresent(newToken: String?) {
        if (newToken.isNullOrBlank()) return
        onTokenRotated(newToken)
        if (autoConnectWs && !stopped) {
            reconnectJob?.cancel()
            heartbeatJob?.cancel()
            webSocket?.close(1000, "token_rotated")
            webSocket = null
            connectWebSocket()
        }
    }

    fun saveProfile(
        displayName: String,
        bio: String,
        status: String,
        autoAwayMinutes: Int,
        currentPassword: String = "",
        newPassword: String = "",
    ): Job = viewModelScope.launch {
        val curUser = _uiState.value.currentUser
        _uiState.update { it.copy(isSavingProfile = true, profileFeedback = null, errorBanner = null) }
        try {
            val res = apiClient.updateProfile(
                ProfileUpdateRequest(
                    displayName = displayName.trim(),
                    bio = bio.trim(),
                    status = status,
                    autoAwayMinutes = autoAwayMinutes.coerceIn(0, 240),
                    vipUserIds = curUser.vipUserIds,
                    currentPassword = currentPassword.takeIf { newPassword.isNotBlank() },
                    newPassword = newPassword.takeIf { it.isNotBlank() },
                ),
            )
            applyRotatedTokenIfPresent(res.accessToken)
            val updated = curUser.copy(
                displayName = res.displayName,
                bio = res.bio,
                status = res.status,
                autoAwayMinutes = res.autoAwayMinutes,
                vipUserIds = res.vipUserIds,
            )
            onUserUpdated(updated)
            _uiState.update { cur ->
                cur.copy(
                    currentUser = updated,
                    presenceMap = cur.presenceMap + (updated.id to updated.status),
                    isSavingProfile = false,
                    profileFeedback = if (newPassword.isNotBlank()) "Profil et mot de passe mis à jour." else "Profil mis à jour.",
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingProfile = false) }
            handleApiError(e)
        }
    }

    fun uploadUserAvatar(filename: String, mimeType: String, bytes: ByteArray): Job = viewModelScope.launch {
        if (bytes.isEmpty()) return@launch
        _uiState.update { it.copy(isSavingProfile = true, profileFeedback = null, errorBanner = null) }
        try {
            val updated = apiClient.uploadUserAvatar(filename, mimeType, bytes)
            onUserUpdated(updated)
            _uiState.update {
                it.copy(
                    currentUser = updated,
                    isSavingProfile = false,
                    profileFeedback = "Photo de profil mise à jour.",
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingProfile = false) }
            handleApiError(e)
        }
    }

    fun deleteUserAvatar(): Job = viewModelScope.launch {
        _uiState.update { it.copy(isSavingProfile = true, profileFeedback = null, errorBanner = null) }
        try {
            val updated = apiClient.deleteUserAvatar()
            onUserUpdated(updated)
            _uiState.update {
                it.copy(
                    currentUser = updated,
                    isSavingProfile = false,
                    profileFeedback = "Photo de profil supprimée.",
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingProfile = false) }
            handleApiError(e)
        }
    }

    fun startTotpSetup(): Job = viewModelScope.launch {
        _uiState.update { it.copy(isSavingProfile = true, profileFeedback = null, errorBanner = null) }
        try {
            val setup = apiClient.setup2fa()
            _uiState.update {
                it.copy(
                    isSavingProfile = false,
                    totpSetupData = setup,
                    totpBackupCodes = emptyList(),
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingProfile = false) }
            handleApiError(e)
        }
    }

    fun verifyTotpSetup(code: String, password: String): Job = viewModelScope.launch {
        val cleaned = code.replace(" ", "").trim()
        if (cleaned.isEmpty() || password.isBlank()) return@launch
        _uiState.update { it.copy(isSavingProfile = true, profileFeedback = null, errorBanner = null) }
        try {
            val res = apiClient.verify2fa(cleaned, password)
            applyRotatedTokenIfPresent(res.accessToken)
            val updated = _uiState.value.currentUser.copy(totpEnabled = res.totpEnabled)
            onUserUpdated(updated)
            _uiState.update {
                it.copy(
                    currentUser = updated,
                    isSavingProfile = false,
                    totpSetupData = null,
                    totpBackupCodes = res.backupCodes,
                    profileFeedback = "Double authentification activée. Sauvegarde tes codes de secours.",
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingProfile = false) }
            handleApiError(e)
        }
    }

    fun disableTotp(password: String): Job = viewModelScope.launch {
        if (password.isEmpty()) return@launch
        _uiState.update { it.copy(isSavingProfile = true, profileFeedback = null, errorBanner = null) }
        try {
            val res = apiClient.disable2fa(password)
            applyRotatedTokenIfPresent(res.accessToken)
            val updated = _uiState.value.currentUser.copy(totpEnabled = res.totpEnabled)
            onUserUpdated(updated)
            _uiState.update {
                it.copy(
                    currentUser = updated,
                    isSavingProfile = false,
                    totpSetupData = null,
                    totpBackupCodes = emptyList(),
                    profileFeedback = "Double authentification désactivée.",
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingProfile = false) }
            handleApiError(e)
        }
    }

    // --- Espaces : Création, Invitation, Paramètres, Avatar WebP & Membres (Lot 5C) ---
    fun openCreateSpaceDialog(open: Boolean) {
        _uiState.update { it.copy(createSpaceOpen = open, spaceFeedback = null, errorBanner = null) }
    }

    fun createSpace(name: String, description: String, icon: String): Job = viewModelScope.launch {
        val cleanName = name.trim()
        if (cleanName.isEmpty()) return@launch
        _uiState.update { it.copy(isSavingSpace = true, spaceFeedback = null, errorBanner = null) }
        try {
            val created = apiClient.createSpace(SpaceCreateRequest(cleanName, description.trim(), icon.trim()))
            _uiState.update { cur ->
                cur.copy(
                    spaces = cur.spaces + created,
                    createSpaceOpen = false,
                    isSavingSpace = false,
                )
            }
            selectSpace(created.id).join()
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingSpace = false) }
            handleApiError(e)
        }
    }

    fun joinSpaceByInvite(code: String): Job = viewModelScope.launch {
        val cleaned = code.trim()
        if (cleaned.isEmpty()) return@launch
        _uiState.update { it.copy(isSavingSpace = true, spaceFeedback = null, errorBanner = null) }
        try {
            val res = apiClient.joinSpaceByInvite(cleaned)
            val targetId = res.space?.id
            _uiState.update { it.copy(createSpaceOpen = false, isSavingSpace = false) }
            if (targetId != null && targetId != _uiState.value.currentSpaceId) {
                selectSpace(targetId).join()
            } else {
                loadWorkspace(selectInitialChannel = false).join()
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingSpace = false) }
            handleApiError(e)
        }
    }

    fun openSpaceSettingsModal(open: Boolean) {
        _uiState.update {
            it.copy(
                spaceModalOpen = open,
                spaceFeedback = null,
                errorBanner = null,
            )
        }
        if (open) {
            loadSpaceMembers(_uiState.value.currentSpaceId)
        }
    }

    fun loadSpaceMembers(spaceId: Int = _uiState.value.currentSpaceId): Job = viewModelScope.launch {
        try {
            val members = apiClient.getSpaceMembers(spaceId)
            _uiState.update { it.copy(spaceMembers = members) }
        } catch (e: Exception) {
            handleApiError(e)
        }
    }

    fun updateCurrentSpace(name: String, description: String, icon: String): Job = viewModelScope.launch {
        val spId = _uiState.value.currentSpaceId
        val cleanName = name.trim()
        if (cleanName.isEmpty()) return@launch
        _uiState.update { it.copy(isSavingSpace = true, spaceFeedback = null, errorBanner = null) }
        try {
            val res = apiClient.updateSpace(spId, SpaceUpdateRequest(cleanName, description.trim(), icon.trim()))
            _uiState.update { cur ->
                cur.copy(
                    spaces = cur.spaces.map { sp ->
                        if (sp.id == spId) {
                            sp.copy(name = res.name, description = res.description, icon = res.icon, avatarUrl = res.avatarUrl)
                        } else sp
                    },
                    isSavingSpace = false,
                    spaceFeedback = "Espace mis à jour.",
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingSpace = false) }
            handleApiError(e)
        }
    }

    fun uploadCurrentSpaceAvatar(filename: String, mimeType: String, bytes: ByteArray): Job = viewModelScope.launch {
        val spId = _uiState.value.currentSpaceId
        if (bytes.isEmpty()) return@launch
        _uiState.update { it.copy(isSavingSpace = true, spaceFeedback = null, errorBanner = null) }
        try {
            val res = apiClient.uploadSpaceAvatar(spId, filename, mimeType, bytes)
            _uiState.update { cur ->
                cur.copy(
                    spaces = cur.spaces.map { sp -> if (sp.id == spId) sp.copy(avatarUrl = res.avatarUrl) else sp },
                    isSavingSpace = false,
                    spaceFeedback = "Image d'espace mise à jour.",
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingSpace = false) }
            handleApiError(e)
        }
    }

    fun deleteCurrentSpaceAvatar(): Job = viewModelScope.launch {
        val spId = _uiState.value.currentSpaceId
        _uiState.update { it.copy(isSavingSpace = true, spaceFeedback = null, errorBanner = null) }
        try {
            apiClient.deleteSpaceAvatar(spId)
            _uiState.update { cur ->
                cur.copy(
                    spaces = cur.spaces.map { sp -> if (sp.id == spId) sp.copy(avatarUrl = "") else sp },
                    isSavingSpace = false,
                    spaceFeedback = "Image d'espace supprimée.",
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingSpace = false) }
            handleApiError(e)
        }
    }

    fun addSpaceMember(username: String, role: String = "member"): Job = viewModelScope.launch {
        val spId = _uiState.value.currentSpaceId
        val cleaned = username.trim().lstripAt()
        if (cleaned.isEmpty()) return@launch
        _uiState.update { it.copy(isSavingSpace = true, spaceFeedback = null, errorBanner = null) }
        try {
            apiClient.addSpaceMember(spId, cleaned, role)
            val members = apiClient.getSpaceMembers(spId)
            val users = runCatching { apiClient.getUsers(spId) }.getOrDefault(_uiState.value.users)
            _uiState.update { cur ->
                cur.copy(
                    spaceMembers = members,
                    users = users,
                    spaces = cur.spaces.map { sp -> if (sp.id == spId) sp.copy(memberCount = members.size) else sp },
                    isSavingSpace = false,
                    spaceFeedback = "@$cleaned ajouté à l'espace.",
                )
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingSpace = false) }
            handleApiError(e)
        }
    }

    fun updateSpaceMemberRole(targetUserId: Int, role: String): Job = viewModelScope.launch {
        val spId = _uiState.value.currentSpaceId
        _uiState.update { it.copy(isSavingSpace = true, spaceFeedback = null, errorBanner = null) }
        try {
            apiClient.updateSpaceMemberRole(spId, targetUserId, role)
            val members = apiClient.getSpaceMembers(spId)
            _uiState.update { it.copy(spaceMembers = members, isSavingSpace = false, spaceFeedback = "Rôle mis à jour.") }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingSpace = false) }
            handleApiError(e)
        }
    }

    fun removeSpaceMember(targetUserId: Int): Job = viewModelScope.launch {
        val spId = _uiState.value.currentSpaceId
        val isSelf = targetUserId == _uiState.value.currentUser.id
        _uiState.update { it.copy(isSavingSpace = true, spaceFeedback = null, errorBanner = null) }
        try {
            apiClient.removeSpaceMember(spId, targetUserId)
            if (isSelf) {
                _uiState.update { it.copy(spaceModalOpen = false, isSavingSpace = false) }
                selectSpace(1).join()
            } else {
                val members = apiClient.getSpaceMembers(spId)
                _uiState.update { cur ->
                    cur.copy(
                        spaceMembers = members,
                        spaces = cur.spaces.map { sp -> if (sp.id == spId) sp.copy(memberCount = members.size) else sp },
                        isSavingSpace = false,
                        spaceFeedback = "Membre retiré.",
                    )
                }
            }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingSpace = false) }
            handleApiError(e)
        }
    }

    fun deleteCurrentSpace(): Job = viewModelScope.launch {
        val spId = _uiState.value.currentSpaceId
        if (spId == 1) return@launch
        _uiState.update { it.copy(isSavingSpace = true, spaceFeedback = null, errorBanner = null) }
        try {
            apiClient.deleteSpace(spId)
            _uiState.update { cur ->
                cur.copy(
                    spaces = cur.spaces.filterNot { it.id == spId },
                    spaceModalOpen = false,
                    isSavingSpace = false,
                )
            }
            selectSpace(1).join()
        } catch (e: Exception) {
            _uiState.update { it.copy(isSavingSpace = false) }
            handleApiError(e)
        }
    }

    private fun String.lstripAt(): String = if (startsWith("@")) substring(1) else this

    fun setSearchOpen(open: Boolean) {
        _uiState.update {
            it.copy(
                searchOpen = open,
                searchQuery = if (open) it.searchQuery else "",
                searchResults = if (open) it.searchResults else emptyList(),
            )
        }
    }

    fun updateSearchQuery(query: String) {
        _uiState.update { it.copy(searchQuery = query) }
    }

    fun executeSearch(query: String = _uiState.value.searchQuery): Job = viewModelScope.launch {
        val cleaned = query.trim()
        if (cleaned.isEmpty()) {
            _uiState.update { it.copy(searchResults = emptyList(), isSearching = false) }
            return@launch
        }
        _uiState.update { it.copy(isSearching = true, errorBanner = null) }
        try {
            val res = apiClient.searchMessages(query = cleaned, spaceId = _uiState.value.currentSpaceId)
            _uiState.update { it.copy(searchResults = res.items, isSearching = false) }
        } catch (e: Exception) {
            _uiState.update { it.copy(isSearching = false) }
            handleApiError(e)
        }
    }

    private fun connectWebSocket() {
        if (stopped) return
        webSocket?.cancel()
        _uiState.update { it.copy(wsState = WsConnectionState.CONNECTING) }
        try {
            webSocket = apiClient.openWebSocket(
                object : WebSocketListener() {
                    override fun onOpen(ws: WebSocket, response: Response) {
                        reconnectAttempt = 0
                        _uiState.update { it.copy(wsState = WsConnectionState.CONNECTED, isOnline = true) }
                        sendActivityState(away = !isInForeground)
                        startHeartbeat()
                        viewModelScope.launch {
                            if (_uiState.value.spaces.isEmpty()) {
                                loadWorkspace(selectInitialChannel = true).join()
                            } else {
                                syncMissedEvents()
                            }
                            flushOutbox()
                        }
                    }

                    override fun onMessage(ws: WebSocket, text: String) {
                        viewModelScope.launch { handleWsEvent(text) }
                    }

                    override fun onClosing(ws: WebSocket, code: Int, reason: String) {
                        ws.close(1000, null)
                        if (code == 1008) {
                            stopped = true
                            viewModelScope.launch { onSessionExpired() }
                        }
                    }

                    override fun onClosed(ws: WebSocket, code: Int, reason: String) {
                        onSocketDropped(authRejected = code == 1008)
                    }

                    override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
                        onSocketDropped(authRejected = response?.code == 401)
                    }
                },
            )
        } catch (_: Exception) {
            onSocketDropped(authRejected = false)
        }
    }

    private fun startHeartbeat() {
        heartbeatJob?.cancel()
        heartbeatJob = viewModelScope.launch {
            while (!stopped && _uiState.value.wsState == WsConnectionState.CONNECTED) {
                delay(25_000L)
                sendWsJson(
                    buildJsonObject {
                        put("type", "ping")
                        put("ts", System.currentTimeMillis())
                    },
                )
            }
        }
    }

    private fun onSocketDropped(authRejected: Boolean) {
        heartbeatJob?.cancel()
        webSocket = null
        _uiState.update { it.copy(wsState = WsConnectionState.DISCONNECTED) }
        if (authRejected) {
            stopped = true
            viewModelScope.launch { onSessionExpired() }
            return
        }
        if (stopped || !isInForeground) return
        reconnectJob?.cancel()
        reconnectJob = viewModelScope.launch {
            val backoffMs = (1500L shl reconnectAttempt.coerceAtMost(4)).coerceAtMost(30_000L)
            reconnectAttempt += 1
            delay(backoffMs)
            if (!stopped && isInForeground) connectWebSocket()
        }
    }

    private suspend fun syncMissedEvents() {
        if (latestSyncId <= 0) return
        var cursor = latestSyncId
        var guard = 0
        while (guard < 5) {
            guard += 1
            val sync = runCatching { apiClient.syncMessages(afterId = cursor, limit = 100) }.getOrNull() ?: break
            mergePresenceStrings(sync.statuses)
            sync.messages.forEach { applyIncomingMessage(it, fromSync = true) }
            if (sync.latestId > cursor) {
                cursor = sync.latestId
                latestSyncId = maxOf(latestSyncId, cursor)
            }
            if (!sync.hasMore) break
        }
        refreshSpacesSilently()
    }

    internal fun handleWsEvent(rawText: String) {
        val root = runCatching { apiClient.json.parseToJsonElement(rawText).jsonObject }.getOrNull() ?: return
        val type = root["type"]?.jsonPrimitive?.contentOrNull ?: return

        when (type) {
            "pong" -> Unit
            "error" -> {
                val detail = root["detail"]?.jsonPrimitive?.contentOrNull
                if (!detail.isNullOrBlank()) {
                    _uiState.update { it.copy(errorBanner = detail) }
                }
            }
            "presence" -> {
                val statusesObj = root["statuses"] as? JsonObject
                if (statusesObj != null) {
                    val mapped = buildMap<String, String> {
                        statusesObj.forEach { (k, v) ->
                            v.jsonPrimitive.contentOrNull?.let { put(k, it) }
                        }
                    }
                    mergePresenceStrings(mapped)
                } else {
                    val uid = root["user_id"]?.jsonPrimitive?.intOrNull
                    val st = root["status"]?.jsonPrimitive?.contentOrNull
                    if (uid != null && st != null) {
                        _uiState.update { cur -> cur.copy(presenceMap = cur.presenceMap + (uid to st)) }
                    }
                }
            }
            "message" -> {
                val msgEl = root["message"] ?: return
                val msg = runCatching { apiClient.json.decodeFromJsonElement<MessageDto>(msgEl) }.getOrNull() ?: return
                applyIncomingMessage(msg, fromSync = false)
            }
            "message_edited" -> {
                val msgId = root["message_id"]?.jsonPrimitive?.intOrNull ?: return
                val content = root["content"]?.jsonPrimitive?.contentOrNull ?: return
                val editedAt = root["edited_at"]?.jsonPrimitive?.contentOrNull
                _uiState.update { cur ->
                    cur.copy(
                        messages = cur.messages.map { m ->
                            if (m.id == msgId) m.copy(content = content, editedAt = editedAt ?: m.editedAt) else m
                        },
                    )
                }
            }
            "message_deleted" -> {
                val msgId = root["message_id"]?.jsonPrimitive?.intOrNull ?: return
                applyMessageDeleted(msgId)
            }
            "pin_update" -> {
                val msgId = root["message_id"]?.jsonPrimitive?.intOrNull ?: return
                val pinned = root["pinned"]?.jsonPrimitive?.booleanOrNull ?: return
                val chId = root["channel_id"]?.jsonPrimitive?.intOrNull
                _uiState.update { cur ->
                    cur.copy(
                        messages = cur.messages.map { m -> if (m.id == msgId) m.copy(pinned = pinned) else m },
                    )
                }
                if (chId != null && chId == _uiState.value.currentChannelId) {
                    viewModelScope.launch {
                        runCatching { apiClient.getPinnedMessages(chId) }.onSuccess { pins ->
                            _uiState.update { it.copy(pinnedMessages = pins) }
                        }
                    }
                }
            }
            "reaction_update" -> {
                val msgId = root["message_id"]?.jsonPrimitive?.intOrNull ?: return
                val reactEl = root["reactions"] ?: return
                val parsed = runCatching {
                    apiClient.json.decodeFromJsonElement(
                        MapSerializer(String.serializer(), ListSerializer(ReactionUserDto.serializer())),
                        reactEl,
                    )
                }.getOrNull() ?: return
                _uiState.update { cur ->
                    cur.copy(
                        messages = cur.messages.map { m -> if (m.id == msgId) m.copy(reactions = parsed) else m },
                    )
                }
            }
            "poll_update" -> {
                val msgId = root["message_id"]?.jsonPrimitive?.intOrNull ?: return
                val pollEl = root["poll"] ?: return
                val updatedPoll = runCatching {
                    apiClient.json.decodeFromJsonElement<PollDto>(pollEl)
                }.getOrNull() ?: return
                _uiState.update { cur ->
                    cur.copy(
                        messages = cur.messages.map { m -> if (m.id == msgId) m.copy(poll = updatedPoll) else m },
                    )
                }
            }
            "typing" -> {
                val chId = root["channel_id"]?.jsonPrimitive?.intOrNull ?: return
                val uname = root["username"]?.jsonPrimitive?.contentOrNull ?: return
                val meName = _uiState.value.currentUser.displayName.ifBlank { _uiState.value.currentUser.username }
                if (chId != _uiState.value.currentChannelId || uname == meName || uname == _uiState.value.currentUser.username) return
                _uiState.update { cur ->
                    if (uname in cur.typingUsers) cur else cur.copy(typingUsers = cur.typingUsers + uname)
                }
                viewModelScope.launch {
                    delay(3500L)
                    _uiState.update { cur -> cur.copy(typingUsers = cur.typingUsers.filterNot { it == uname }) }
                }
            }
            "channel_created", "channels_refresh" -> {
                viewModelScope.launch {
                    val spId = _uiState.value.currentSpaceId
                    runCatching { apiClient.getChannels(spId) }.onSuccess { chs ->
                        _uiState.update { it.copy(channels = chs) }
                    }
                }
            }
        }
    }

    private fun applyIncomingMessage(msg: MessageDto, fromSync: Boolean) {
        if (msg.id > latestSyncId) latestSyncId = msg.id
        val state = _uiState.value
        val isActiveChannel = msg.channelId == state.currentChannelId
        val isOwn = msg.userId == state.currentUser.id

        if (isActiveChannel) {
            _uiState.update { cur ->
                val exists = cur.messages.any { it.id == msg.id }
                val nextMessages = if (exists) cur.messages else cur.messages + msg
                cur.copy(
                    messages = nextMessages,
                    typingUsers = cur.typingUsers.filterNot { it == msg.username },
                )
            }
            if (!fromSync && !isOwn) {
                viewModelScope.launch { runCatching { apiClient.markChannelRead(msg.channelId, msg.id) } }
            }
        } else if (!isOwn) {
            _uiState.update { cur ->
                cur.copy(
                    channels = cur.channels.map { ch ->
                        if (ch.id == msg.channelId) ch.copy(unreadCount = ch.unreadCount + 1) else ch
                    },
                )
            }
            if (!fromSync) {
                viewModelScope.launch { refreshSpacesSilently() }
            }
        }
    }

    private fun applyMessageDeleted(messageId: Int) {
        _uiState.update { cur ->
            cur.copy(
                messages = cur.messages
                    .filterNot { it.id == messageId }
                    .map { m ->
                        if (m.replyTo?.id == messageId) {
                            m.copy(replyTo = m.replyTo.copy(deleted = true, content = ""))
                        } else {
                            m
                        }
                    },
                pinnedMessages = cur.pinnedMessages.filterNot { it.id == messageId },
            )
        }
    }

    private fun mergePresenceStrings(raw: Map<String, String>) {
        if (raw.isEmpty()) return
        val converted = buildMap<Int, String> {
            raw.forEach { (k, v) -> k.toIntOrNull()?.let { put(it, v) } }
        }
        if (converted.isNotEmpty()) {
            _uiState.update { cur -> cur.copy(presenceMap = cur.presenceMap + converted) }
        }
    }

    private suspend fun refreshSpacesSilently() {
        runCatching { apiClient.getSpaces() }.onSuccess { spaces ->
            _uiState.update { it.copy(spaces = spaces) }
        }
    }

    private fun sendMessageOverWs(channelId: Int, content: String, replyToId: Int?): Boolean {
        if (_uiState.value.wsState != WsConnectionState.CONNECTED) return false
        return sendWsJson(
            buildJsonObject {
                put("type", "message")
                put("channel_id", channelId)
                put("content", content)
                if (replyToId != null) put("reply_to_id", replyToId)
            },
        )
    }

    private fun sendWsJson(obj: JsonObject): Boolean {
        val ws = webSocket ?: return false
        return runCatching { ws.send(obj.toString()) }.getOrDefault(false)
    }

    private fun loadOutbox(): List<OutboxMessage> =
        runCatching { apiClient.json.decodeFromString<List<OutboxMessage>>(storage.outboxJson) }
            .getOrDefault(emptyList())

    private fun persistOutbox(items: List<OutboxMessage>) {
        storage.outboxJson = apiClient.json.encodeToString(items)
        _uiState.update { it.copy(outbox = items) }
    }

    private fun reloadOutboxFromStorage() {
        val disk = loadOutbox()
        if (disk != _uiState.value.outbox) {
            _uiState.update { it.copy(outbox = disk) }
        }
    }

    private fun enqueueOutbox(item: OutboxMessage) {
        val next = (loadOutbox() + item).takeLast(50)
        persistOutbox(next)
        onScheduleOutboxWork()
    }

    internal suspend fun flushOutbox() {
        if (isFlushingOutbox) return
        val current = loadOutbox()
        if (current != _uiState.value.outbox) {
            _uiState.update { it.copy(outbox = current) }
        }
        if (current.isEmpty()) return

        isFlushingOutbox = true
        try {
            val remaining = current.toMutableList()
            for (item in current) {
                try {
                    val created = apiClient.sendMessageRest(
                        channelId = item.channelId,
                        content = item.content,
                        replyToId = item.replyToId,
                        clientMsgId = item.id,
                    )
                    remaining.removeAll { it.id == item.id }
                    persistOutbox(remaining.toList())
                    applyIncomingMessage(created, fromSync = true)
                } catch (e: ApiException) {
                    when (e.statusCode) {
                        401 -> {
                            onSessionExpired()
                            break
                        }
                        400, 403, 404 -> {
                            remaining.removeAll { it.id == item.id }
                            persistOutbox(remaining.toList())
                            _uiState.update { it.copy(errorBanner = "Message en attente ignoré : ${e.message}") }
                        }
                        else -> {
                            onScheduleOutboxWork()
                            break
                        }
                    }
                } catch (_: Exception) {
                    onScheduleOutboxWork()
                    break
                }
            }
        } finally {
            isFlushingOutbox = false
        }
    }

    private fun handleApiError(e: Exception) {
        if (e is ApiException && e.statusCode == 401) {
            onSessionExpired()
            return
        }
        val msg = when (e) {
            is ApiException -> e.message
            else -> e.localizedMessage?.takeIf { it.isNotBlank() } ?: "Erreur réseau."
        }
        _uiState.update { it.copy(errorBanner = msg) }
    }

    companion object {
        val QUICK_REACTIONS = listOf("👍", "❤️", "😂", "🔥", "👀", "✅")

        fun factory(
            apiClient: ConversationsApiClient,
            storage: SessionStorage,
            currentUser: UserProfile,
            onSessionExpired: () -> Unit,
            onTokenRotated: (String) -> Unit = {},
            onUserUpdated: (UserProfile) -> Unit = {},
            onScheduleOutboxWork: () -> Unit = {},
        ): ViewModelProvider.Factory = object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST")
            override fun <T : ViewModel> create(modelClass: Class<T>): T =
                ChatViewModel(
                    apiClient = apiClient,
                    storage = storage,
                    currentUser = currentUser,
                    autoConnectWs = true,
                    onSessionExpired = onSessionExpired,
                    onTokenRotated = onTokenRotated,
                    onUserUpdated = onUserUpdated,
                    onScheduleOutboxWork = onScheduleOutboxWork,
                ) as T
        }
    }
}
