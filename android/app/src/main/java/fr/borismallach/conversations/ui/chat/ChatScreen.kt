package fr.borismallach.conversations.ui.chat

import android.content.ClipData
import android.content.ClipboardManager
import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import androidx.core.content.ContextCompat
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDrawerState
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import coil.ImageLoader
import coil.compose.AsyncImage
import coil.request.ImageRequest
import fr.borismallach.conversations.BuildConfig
import android.os.Build
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import fr.borismallach.conversations.data.model.*
import fr.borismallach.conversations.push.ActiveChannelTracker
import fr.borismallach.conversations.push.NotificationHelper
import fr.borismallach.conversations.push.UnifiedPushManager
import fr.borismallach.conversations.push.UnifiedPushStatusBus
import fr.borismallach.conversations.security.openSafeExternalUrl
import fr.borismallach.conversations.ui.icons.AppIcons
import fr.borismallach.conversations.ui.theme.ConversationsTheme
import fr.borismallach.conversations.ui.theme.conversationsScreenBackground
import fr.borismallach.conversations.ui.theme.glassSurface
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatScreen(
    viewModel: ChatViewModel,
    darkTheme: Boolean,
    imageLoader: ImageLoader,
    resolveUrl: (String) -> String,
    onToggleTheme: () -> Unit,
    onDisableUnifiedPush: () -> Unit = {},
    onToggleDiscreetNotifications: (Boolean) -> Unit = {},
    screenSecurityEnabled: Boolean = false,
    onToggleScreenSecurity: (Boolean) -> Unit = {},
    biometricLockEnabled: Boolean = false,
    biometricAvailable: Boolean = false,
    onToggleBiometricLock: (Boolean) -> Unit = {},
    onChangeServer: () -> Unit,
    onLogout: () -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val p = ConversationsTheme.palette
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val drawerState = rememberDrawerState(initialValue = DrawerValue.Closed)
    val listState = rememberLazyListState()
    var actionTargetMessage by remember { mutableStateOf<MessageDto?>(null) }
    var notificationsModalOpen by remember { mutableStateOf(false) }
    var hasNotifPermission by remember { mutableStateOf(NotificationHelper.hasNotificationPermission(context)) }
    val pushStatus by UnifiedPushStatusBus.status.collectAsStateWithLifecycle()
    val lifecycleOwner = LocalLifecycleOwner.current

    val notifPermissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { granted ->
        hasNotifPermission = granted || NotificationHelper.hasNotificationPermission(context)
    }

    LaunchedEffect(state.currentChannelId) {
        val chId = state.currentChannelId
        ActiveChannelTracker.activeChannelId = chId
        if (chId != null && chId > 0) {
            NotificationHelper.cancelChannelNotification(context, chId)
        }
    }

    DisposableEffect(lifecycleOwner, state.currentChannelId) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> {
                    hasNotifPermission = NotificationHelper.hasNotificationPermission(context)
                    ActiveChannelTracker.activeChannelId = state.currentChannelId
                    state.currentChannelId?.let { NotificationHelper.cancelChannelNotification(context, it) }
                }
                Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_STOP -> {
                    ActiveChannelTracker.activeChannelId = null
                }
                else -> Unit
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose {
            lifecycleOwner.lifecycle.removeObserver(observer)
            ActiveChannelTracker.activeChannelId = null
        }
    }

    val pickPhotoLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.PickVisualMedia(),
    ) { uri ->
        if (uri != null) {
            scope.launch {
                readPickedUri(context, uri)
                    .map { f -> stripExifAndCompressImage(f) }
                    .onSuccess { f -> viewModel.uploadAttachment(f.filename, f.mimeType, f.bytes, isVoice = false) }
                    .onFailure { err -> viewModel.showError(err.localizedMessage ?: "Impossible de lire la photo.") }
            }
        }
    }

    val voicePlayer = remember(viewModel) {
        VoiceNotePlayer(
            cacheRootDir = context.cacheDir,
            scope = scope,
            downloadBytes = viewModel::downloadAttachmentBytes,
            onError = viewModel::showError,
            context = context,
        )
    }
    val voicePlaybackState by voicePlayer.state.collectAsStateWithLifecycle()

    val voiceRecorder = remember(context) {
        VoiceNoteRecorder(context = context, scope = scope)
    }
    val voiceRecordingState by voiceRecorder.state.collectAsStateWithLifecycle()

    DisposableEffect(voicePlayer, voiceRecorder) {
        onDispose {
            voicePlayer.release()
            voiceRecorder.cancel()
        }
    }

    val startVoiceRecording: () -> Unit = {
        voicePlayer.release()
        voiceRecorder.start().onFailure { err ->
            viewModel.showError("Micro indisponible : ${err.localizedMessage ?: "erreur"}")
        }
    }

    val recordAudioPermissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (granted) {
            startVoiceRecording()
        } else {
            viewModel.showError("Permission microphone refusée pour enregistrer un message vocal.")
        }
    }

    val requestOrStartRecording: () -> Unit = {
        val granted = ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.RECORD_AUDIO,
        ) == PackageManager.PERMISSION_GRANTED
        if (granted) {
            startVoiceRecording()
        } else {
            recordAudioPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    val pickUserAvatarLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.PickVisualMedia(),
    ) { uri ->
        if (uri != null) {
            scope.launch {
                readPickedUri(context, uri, maxBytes = 5L * 1024L * 1024L)
                    .onSuccess { f -> viewModel.uploadUserAvatar(f.filename, f.mimeType, f.bytes) }
                    .onFailure { err -> viewModel.showError(err.localizedMessage ?: "Image invalide.") }
            }
        }
    }

    val pickSpaceAvatarLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.PickVisualMedia(),
    ) { uri ->
        if (uri != null) {
            scope.launch {
                readPickedUri(context, uri, maxBytes = 5L * 1024L * 1024L)
                    .onSuccess { f -> viewModel.uploadCurrentSpaceAvatar(f.filename, f.mimeType, f.bytes) }
                    .onFailure { err -> viewModel.showError(err.localizedMessage ?: "Image invalide.") }
            }
        }
    }

    val pickFileLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument(),
    ) { uri ->
        if (uri != null) {
            scope.launch {
                readPickedUri(context, uri)
                    .map { f -> stripExifAndCompressImage(f) }
                    .onSuccess { f -> viewModel.uploadAttachment(f.filename, f.mimeType, f.bytes, isVoice = false) }
                    .onFailure { err -> viewModel.showError(err.localizedMessage ?: "Impossible de lire le fichier.") }
            }
        }
    }

    LaunchedEffect(Unit) {
        viewModel.start()
    }

    val lastMsgId = state.messages.lastOrNull()?.id
    LaunchedEffect(state.currentChannelId, lastMsgId) {
        if (state.messages.isNotEmpty()) {
            listState.scrollToItem(state.messages.lastIndex)
        }
    }

    LaunchedEffect(state.pendingJitsiUrl) {
        val url = state.pendingJitsiUrl ?: return@LaunchedEffect
        viewModel.consumePendingJitsiUrl()
        if (!openSafeExternalUrl(context, url)) {
            viewModel.showError("Lien visio bloqué : seule une URL HTTPS valide est autorisée.")
        }
    }

    BackHandler(enabled = drawerState.isOpen || state.searchOpen) {
        if (drawerState.isOpen) {
            scope.launch { drawerState.close() }
        } else if (state.searchOpen) {
            viewModel.setSearchOpen(false)
        }
    }

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet(
                modifier = Modifier.width(300.dp),
                drawerContainerColor = p.glassSurface,
                drawerContentColor = p.textMain,
            ) {
                SidebarContent(
                    state = state,
                    darkTheme = darkTheme,
                    imageLoader = imageLoader,
                    resolveUrl = resolveUrl,
                    onSelectSpace = { id -> viewModel.selectSpace(id) },
                    onSelectChannel = { id ->
                        viewModel.selectChannel(id)
                        scope.launch { drawerState.close() }
                    },
                    onOpenDm = { uid ->
                        viewModel.openOrCreateDm(uid)
                        scope.launch { drawerState.close() }
                    },
                    onOpenCreateChannel = {
                        viewModel.openCreateChannelDialog(true)
                        scope.launch { drawerState.close() }
                    },
                    onOpenCreateSpace = {
                        viewModel.openCreateSpaceDialog(true)
                        scope.launch { drawerState.close() }
                    },
                    onOpenSpaceSettings = {
                        viewModel.openSpaceSettingsModal(true)
                        scope.launch { drawerState.close() }
                    },
                    onOpenProfile = {
                        viewModel.openProfileModal(true)
                        scope.launch { drawerState.close() }
                    },
                    pushActive = pushStatus.isActive,
                    onOpenNotifications = {
                        hasNotifPermission = NotificationHelper.hasNotificationPermission(context)
                        notificationsModalOpen = true
                        scope.launch { drawerState.close() }
                    },
                    onToggleTheme = onToggleTheme,
                    onChangeServer = {
                        scope.launch { drawerState.close() }
                        onChangeServer()
                    },
                    onLogout = {
                        scope.launch { drawerState.close() }
                        onLogout()
                    },
                )
            }
        },
    ) {
        Scaffold(
            modifier = Modifier.conversationsScreenBackground(p),
            containerColor = Color.Transparent,
            topBar = {
                ChatTopBar(
                    channel = state.currentChannel,
                    wsState = state.wsState,
                    onOpenDrawer = { scope.launch { drawerState.open() } },
                    onToggleMute = viewModel::toggleCurrentChannelMute,
                    onOpenGallery = { viewModel.openMediaGallery(true) },
                    onOpenSearch = { viewModel.setSearchOpen(true) },
                    onStartJitsi = viewModel::startJitsi,
                )
            },
            bottomBar = {
                ChatComposerArea(
                    state = state,
                    onTextChange = viewModel::updateComposerText,
                    onInsertMention = viewModel::insertMention,
                    onCancelMode = viewModel::cancelComposerMode,
                    onPickPhoto = {
                        pickPhotoLauncher.launch(
                            PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly),
                        )
                    },
                    onPickFile = { pickFileLauncher.launch(arrayOf("*/*")) },
                    onOpenCreatePoll = { viewModel.openCreatePollDialog(true) },
                    isRecording = voiceRecordingState.isRecording,
                    recordingSec = voiceRecordingState.elapsedSec,
                    onStartRecording = requestOrStartRecording,
                    onCancelRecording = voiceRecorder::cancel,
                    onSendRecording = {
                        scope.launch {
                            voiceRecorder.stopAndRead()
                                .onSuccess { f -> viewModel.uploadAttachment(f.filename, f.mimeType, f.bytes, isVoice = true) }
                                .onFailure { err -> viewModel.showError(err.localizedMessage ?: "Enregistrement vocal annulé.") }
                        }
                    },
                    onSend = viewModel::sendComposer,
                )
            },
        ) { innerPadding ->
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding),
            ) {
                if (!state.errorBanner.isNullOrBlank()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(p.dangerSoft)
                            .padding(horizontal = 14.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text(
                            text = state.errorBanner!!,
                            style = MaterialTheme.typography.bodySmall,
                            color = p.danger,
                            modifier = Modifier.weight(1f),
                        )
                        IconButton(onClick = viewModel::clearError, modifier = Modifier.size(24.dp)) {
                            Icon(AppIcons.Close, contentDescription = "Fermer", tint = p.danger, modifier = Modifier.size(14.dp))
                        }
                    }
                }

                if (state.outbox.isNotEmpty() || !state.isOnline || state.wsState == WsConnectionState.DISCONNECTED) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(p.bgElevated)
                            .border(0.5.dp, p.border)
                            .padding(horizontal = 14.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Icon(AppIcons.Clock, contentDescription = null, tint = p.warning, modifier = Modifier.size(14.dp))
                        Text(
                            text = when {
                                state.outbox.isNotEmpty() ->
                                    "${state.outbox.size} message${if (state.outbox.size > 1) "s" else ""} en file d'attente (envoi auto dès le retour réseau)"
                                !state.isOnline ->
                                    "Mode hors-ligne — reconnexion automatique dès le retour réseau"
                                else ->
                                    "Reconnexion au flux temps réel en cours..."
                            },
                            style = MaterialTheme.typography.bodySmall,
                            color = p.textMuted,
                        )
                    }
                }

                if (state.pinnedMessages.isNotEmpty()) {
                    PinnedMessagesBar(
                        pins = state.pinnedMessages,
                        expanded = state.pinsExpanded,
                        onToggleExpand = viewModel::togglePinsExpanded,
                        onUnpin = viewModel::togglePin,
                        onJumpTo = { targetId ->
                            val idx = state.messages.indexOfFirst { it.id == targetId }
                            if (idx >= 0) {
                                scope.launch { listState.animateScrollToItem(idx) }
                            }
                        },
                    )
                }

                Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
                    when {
                        state.isLoadingMessages -> {
                            CircularProgressIndicator(
                                modifier = Modifier.align(Alignment.Center).size(26.dp),
                                color = p.accent,
                                strokeWidth = 2.dp,
                            )
                        }
                        state.currentChannel == null -> {
                            Text(
                                text = "Sélectionne un canal dans le menu.",
                                style = MaterialTheme.typography.bodySmall,
                                color = p.textMuted,
                                modifier = Modifier.align(Alignment.Center),
                            )
                        }
                        state.messages.isEmpty() -> {
                            Column(
                                modifier = Modifier.align(Alignment.Center).padding(24.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                                verticalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                Text(
                                    text = "Aucun message dans #${state.currentChannel!!.name}",
                                    style = MaterialTheme.typography.titleSmall,
                                    color = p.textMain,
                                )
                                Text(
                                    text = "Envoie le premier message ci-dessous.",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = p.textMuted,
                                )
                            }
                        }
                        else -> {
                            LazyColumn(
                                state = listState,
                                modifier = Modifier.fillMaxSize(),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                                verticalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                if (state.hasMoreMessages) {
                                    item(key = "load_more") {
                                        Box(
                                            modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                                            contentAlignment = Alignment.Center,
                                        ) {
                                            TextButton(
                                                onClick = viewModel::loadOlderMessages,
                                                enabled = !state.isLoadingMore,
                                            ) {
                                                if (state.isLoadingMore) {
                                                    CircularProgressIndicator(modifier = Modifier.size(14.dp), strokeWidth = 2.dp, color = p.accent)
                                                    Spacer(modifier = Modifier.width(8.dp))
                                                }
                                                Text("Charger les messages précédents", color = p.accent, style = MaterialTheme.typography.labelMedium)
                                            }
                                        }
                                    }
                                }

                                items(items = state.messages, key = { it.id }) { msg ->
                                    MessageItemRow(
                                        message = msg,
                                        currentUserId = state.currentUser.id,
                                        currentUserRole = state.currentUser.role,
                                        imageLoader = imageLoader,
                                        resolveUrl = resolveUrl,
                                        onLongPress = { actionTargetMessage = msg },
                                        onToggleReaction = { emoji -> viewModel.toggleReaction(msg.id, emoji) },
                                        onJumpToReply = { replyId ->
                                            val idx = state.messages.indexOfFirst { it.id == replyId }
                                            if (idx >= 0) scope.launch { listState.animateScrollToItem(idx) }
                                        },
                                        onOpenImage = { att -> viewModel.openLightbox(att) },
                                        onVotePoll = { pollId, optId -> viewModel.votePoll(pollId, optId) },
                                        onClosePoll = { pollId -> viewModel.closePoll(pollId) },
                                        voicePlayback = voicePlaybackState,
                                        onToggleVoicePlay = { att -> voicePlayer.togglePlay(att) },
                                        onSeekVoice = { attId, frac -> voicePlayer.seekToFraction(attId, frac) },
                                        onCycleVoiceSpeed = voicePlayer::cycleSpeed,
                                        onOpenAttachment = { att ->
                                            scope.launch {
                                                downloadAndOpenAttachment(context, att, viewModel.attachmentFileDownloader())
                                                    .onFailure { err -> viewModel.showError(err.localizedMessage ?: "Ouverture du fichier impossible.") }
                                            }
                                        },
                                        onOpenUrl = { url ->
                                            if (!openSafeExternalUrl(context, url)) {
                                                viewModel.showError("Lien externe bloqué : seul HTTPS est autorisé.")
                                            }
                                        },
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    val targetMsg = actionTargetMessage
    if (targetMsg != null) {
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { actionTargetMessage = null },
            sheetState = sheetState,
            containerColor = p.bgSidebar,
            contentColor = p.textMain,
        ) {
            MessageActionSheetContent(
                message = targetMsg,
                currentUser = state.currentUser,
                onReaction = { emoji ->
                    actionTargetMessage = null
                    viewModel.toggleReaction(targetMsg.id, emoji)
                },
                onReply = {
                    actionTargetMessage = null
                    viewModel.startReply(targetMsg)
                },
                onPin = {
                    actionTargetMessage = null
                    viewModel.togglePin(targetMsg.id)
                },
                onEdit = {
                    actionTargetMessage = null
                    viewModel.startEdit(targetMsg)
                },
                onCopy = {
                    val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                    cm.setPrimaryClip(ClipData.newPlainText("Message", targetMsg.content))
                    actionTargetMessage = null
                },
                onDelete = {
                    actionTargetMessage = null
                    viewModel.deleteMessage(targetMsg.id)
                },
            )
        }
    }

    if (state.searchOpen) {
        SearchMessagesDialog(
            query = state.searchQuery,
            results = state.searchResults,
            isSearching = state.isSearching,
            onQueryChange = viewModel::updateSearchQuery,
            onSearch = { viewModel.executeSearch() },
            onSelectResult = { result ->
                viewModel.setSearchOpen(false)
                viewModel.selectChannel(result.channelId)
            },
            onDismiss = { viewModel.setSearchOpen(false) },
        )
    }

    if (state.createChannelOpen) {
        CreateChannelDialog(
            users = state.users.filter { it.id != state.currentUser.id },
            isCreating = state.isCreatingChannel,
            onCreate = { name, isPrivate, memberIds -> viewModel.createChannel(name, isPrivate, memberIds) },
            onDismiss = { viewModel.openCreateChannelDialog(false) },
        )
    }

    if (state.profileModalOpen) {
        ProfileSettingsDialog(
            user = state.currentUser,
            isSaving = state.isSavingProfile,
            feedback = state.profileFeedback,
            totpSetup = state.totpSetupData,
            backupCodes = state.totpBackupCodes,
            imageLoader = imageLoader,
            resolveUrl = resolveUrl,
            onPickAvatar = {
                pickUserAvatarLauncher.launch(
                    PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly),
                )
            },
            onDeleteAvatar = viewModel::deleteUserAvatar,
            onSaveProfile = { name, bio, status, autoAway, curPwd, newPwd ->
                viewModel.saveProfile(name, bio, status, autoAway, curPwd, newPwd)
            },
            onStartTotpSetup = viewModel::startTotpSetup,
            onVerifyTotp = viewModel::verifyTotpSetup,
            onDisableTotp = viewModel::disableTotp,
            screenSecurityEnabled = screenSecurityEnabled,
            onToggleScreenSecurity = onToggleScreenSecurity,
            biometricLockEnabled = biometricLockEnabled,
            biometricAvailable = biometricAvailable,
            onToggleBiometricLock = onToggleBiometricLock,
            onDismiss = { viewModel.openProfileModal(false) },
        )
    }

    if (state.createSpaceOpen) {
        CreateOrJoinSpaceDialog(
            isSaving = state.isSavingSpace,
            onCreateSpace = { name, desc, icon -> viewModel.createSpace(name, desc, icon) },
            onJoinByInvite = { code -> viewModel.joinSpaceByInvite(code) },
            onDismiss = { viewModel.openCreateSpaceDialog(false) },
        )
    }

    val activeSpace = state.currentSpace
    if (state.spaceModalOpen && activeSpace != null) {
        SpaceSettingsDialog(
            space = activeSpace,
            currentUser = state.currentUser,
            members = state.spaceMembers,
            isSaving = state.isSavingSpace,
            feedback = state.spaceFeedback,
            imageLoader = imageLoader,
            resolveUrl = resolveUrl,
            onPickSpaceAvatar = {
                pickSpaceAvatarLauncher.launch(
                    PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly),
                )
            },
            onDeleteSpaceAvatar = viewModel::deleteCurrentSpaceAvatar,
            onSaveSpace = { name, desc, icon -> viewModel.updateCurrentSpace(name, desc, icon) },
            onAddMember = { uname, role -> viewModel.addSpaceMember(uname, role) },
            onChangeMemberRole = { uid, role -> viewModel.updateSpaceMemberRole(uid, role) },
            onRemoveMember = { uid -> viewModel.removeSpaceMember(uid) },
            onDeleteSpace = viewModel::deleteCurrentSpace,
            onDismiss = { viewModel.openSpaceSettingsModal(false) },
        )
    }


    if (notificationsModalOpen) {
        val distributors = remember(notificationsModalOpen) { UnifiedPushManager.listDistributors(context) }
        NotificationSettingsDialog(
            hasPermission = hasNotifPermission,
            distributors = distributors,
            pushStatus = pushStatus,
            onRequestPermission = {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    notifPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                } else {
                    hasNotifPermission = true
                }
            },
            onEnableDistributor = { pkg ->
                if (!hasNotifPermission && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                    notifPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                }
                UnifiedPushManager.enableWithDistributor(context, pkg)
            },
            onDisablePush = onDisableUnifiedPush,
            onToggleDiscreet = onToggleDiscreetNotifications,
            onTestLocalNotification = {
                val ch = state.currentChannel
                NotificationHelper.showPushNotification(
                    context = context,
                    rawPayload = UnifiedPushPayload(
                        title = "Test Conversations${ch?.let { " (#${it.name})" } ?: ""}",
                        body = "Les notifications UnifiedPush sont opérationnelles.",
                        channelId = ch?.id ?: 0,
                        spaceId = state.currentSpaceId,
                        channelName = ch?.name ?: "",
                        sender = "Conversations",
                        mention = true,
                    ),
                    localDiscreet = pushStatus.isDiscreet,
                )
            },
            onDismiss = { notificationsModalOpen = false },
        )
    }

}

@Composable
private fun SidebarContent(
    state: ChatUiState,
    darkTheme: Boolean,
    imageLoader: ImageLoader,
    resolveUrl: (String) -> String,
    onSelectSpace: (Int) -> Unit,
    onSelectChannel: (Int) -> Unit,
    onOpenDm: (Int) -> Unit,
    onOpenCreateChannel: () -> Unit,
    onOpenCreateSpace: () -> Unit,
    onOpenSpaceSettings: () -> Unit,
    onOpenProfile: () -> Unit,
    pushActive: Boolean,
    onOpenNotifications: () -> Unit,
    onToggleTheme: () -> Unit,
    onChangeServer: () -> Unit,
    onLogout: () -> Unit,
) {
    val p = ConversationsTheme.palette
    val context = LocalContext.current
    val wsDotColor = when (state.wsState) {
        WsConnectionState.CONNECTED -> p.online
        WsConnectionState.CONNECTING -> p.away
        WsConnectionState.DISCONNECTED -> p.busy
    }

    Column(
        modifier = Modifier
            .fillMaxHeight()
            .statusBarsPadding()
            .navigationBarsPadding(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Box(
                    modifier = Modifier
                        .size(26.dp)
                        .clip(RoundedCornerShape(8.dp))
                        .background(p.accent),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(AppIcons.Shield, contentDescription = null, tint = p.onAccent, modifier = Modifier.size(14.dp))
                }
                Text("conversations", style = MaterialTheme.typography.titleMedium, color = p.textMain)
                Text(
                    "v${BuildConfig.VERSION_NAME}",
                    style = MaterialTheme.typography.labelSmall,
                    fontFamily = FontFamily.Monospace,
                    color = p.textMuted,
                )
            }
            Box(modifier = Modifier.size(9.dp).clip(CircleShape).background(wsDotColor))
        }

        HorizontalDivider(color = p.border)

        Column(modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    text = (state.currentSpace?.name ?: "PRINCIPAL").uppercase(),
                    style = MaterialTheme.typography.labelSmall,
                    color = p.textMuted,
                    letterSpacing = 0.8.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Box(
                        modifier = Modifier
                            .size(22.dp)
                            .clip(RoundedCornerShape(6.dp))
                            .clickable(onClick = onOpenSpaceSettings),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(AppIcons.Settings, contentDescription = "Paramètres de l'espace", tint = p.textMuted, modifier = Modifier.size(13.dp))
                    }
                    Box(
                        modifier = Modifier
                            .size(22.dp)
                            .clip(RoundedCornerShape(6.dp))
                            .clickable(onClick = onOpenCreateSpace),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(AppIcons.Plus, contentDescription = "Créer ou rejoindre un espace", tint = p.textMuted, modifier = Modifier.size(13.dp))
                    }
                }
            }
            Spacer(modifier = Modifier.height(8.dp))
            Row(
                modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                state.spaces.forEach { sp ->
                    val isActive = sp.id == state.currentSpaceId
                    Box(modifier = Modifier.size(44.dp)) {
                        Box(
                            modifier = Modifier
                                .fillMaxSize()
                                .clip(RoundedCornerShape(14.dp))
                                .background(if (isActive) p.accent else p.bgElevated)
                                .border(
                                    width = 1.dp,
                                    color = if (isActive) Color.Transparent else p.border,
                                    shape = RoundedCornerShape(14.dp),
                                )
                                .clickable { onSelectSpace(sp.id) }
                                .padding(if (sp.avatarUrl.isNotBlank() && isActive) 2.dp else 0.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            if (sp.avatarUrl.isNotBlank()) {
                                AsyncImage(
                                    model = ImageRequest.Builder(context).data(resolveUrl(sp.avatarUrl)).crossfade(true).build(),
                                    imageLoader = imageLoader,
                                    contentDescription = sp.name,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.fillMaxSize().clip(RoundedCornerShape(12.dp)),
                                )
                            } else {
                                Text(
                                    text = sp.icon.trim().ifEmpty { sp.name.take(2).uppercase() },
                                    style = MaterialTheme.typography.titleSmall,
                                    color = if (isActive) p.onAccent else p.textMuted,
                                )
                            }
                        }
                        if (!isActive && sp.unreadCount > 0) {
                            Box(
                                modifier = Modifier
                                    .align(Alignment.TopEnd)
                                    .clip(CircleShape)
                                    .background(p.danger)
                                    .padding(horizontal = 5.dp, vertical = 1.dp),
                            ) {
                                Text(
                                    text = if (sp.unreadCount > 99) "99+" else sp.unreadCount.toString(),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = Color.White,
                                )
                            }
                        }
                    }
                }
            }
        }

        HorizontalDivider(color = p.border)

        Column(
            modifier = Modifier
                .weight(1f)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 10.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 6.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text("CANAUX", style = MaterialTheme.typography.labelSmall, color = p.textMuted, letterSpacing = 0.8.sp)
                Box(
                    modifier = Modifier
                        .size(22.dp)
                        .clip(RoundedCornerShape(6.dp))
                        .clickable(onClick = onOpenCreateChannel),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(AppIcons.Plus, contentDescription = "Créer un canal", tint = p.textMuted, modifier = Modifier.size(14.dp))
                }
            }

            state.publicAndPrivateChannels.forEach { ch ->
                val active = ch.id == state.currentChannelId
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(if (active) p.accentSoft else Color.Transparent)
                        .clickable { onSelectChannel(ch.id) }
                        .padding(horizontal = 10.dp, vertical = 9.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(
                        modifier = Modifier.weight(1f),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        if (ch.type == "private") {
                            Icon(
                                AppIcons.Lock,
                                contentDescription = "Privé",
                                tint = if (active) p.accent else p.textMuted,
                                modifier = Modifier.size(14.dp),
                            )
                        } else {
                            Text(
                                text = "#",
                                style = MaterialTheme.typography.titleSmall,
                                color = if (active) p.accent else p.textMuted,
                            )
                        }
                        Text(
                            text = ch.name,
                            style = MaterialTheme.typography.bodyMedium,
                            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                            color = if (active) p.textMain else p.textMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = false),
                        )
                        if (ch.muted) {
                            Icon(AppIcons.BellOff, contentDescription = "Sourdine", tint = p.textMuted, modifier = Modifier.size(13.dp))
                        }
                    }
                    if (ch.unreadCount > 0) {
                        Box(
                            modifier = Modifier
                                .clip(CircleShape)
                                .background(if (ch.muted) p.bgElevated else p.accent)
                                .padding(horizontal = 7.dp, vertical = 2.dp),
                        ) {
                            Text(
                                text = ch.unreadCount.toString(),
                                style = MaterialTheme.typography.labelSmall,
                                color = if (ch.muted) p.textMuted else p.onAccent,
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(10.dp))
            Text(
                text = "MESSAGES DIRECTS",
                style = MaterialTheme.typography.labelSmall,
                color = p.textMuted,
                letterSpacing = 0.8.sp,
                modifier = Modifier.padding(horizontal = 6.dp, vertical = 4.dp),
            )

            state.users.forEach { u ->
                val dm = state.dmChannels.find { it.dmUserId == u.id }
                val active = dm != null && dm.id == state.currentChannelId
                val presence = state.presenceMap[u.id] ?: u.effectiveStatus ?: u.status
                val statusColor = when (presence) {
                    "online" -> p.online
                    "away" -> p.away
                    "busy" -> p.busy
                    else -> p.offline
                }
                val isSelf = u.id == state.currentUser.id

                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(if (active) p.accentSoft else Color.Transparent)
                        .clickable {
                            if (dm != null) onSelectChannel(dm.id) else onOpenDm(u.id)
                        }
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(
                        modifier = Modifier.weight(1f),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Box(modifier = Modifier.size(28.dp)) {
                            AvatarSquare(
                                name = u.label,
                                avatarUrl = u.avatarUrl,
                                size = 28.dp,
                                cornerRadius = 9.dp,
                                imageLoader = imageLoader,
                                resolveUrl = resolveUrl,
                            )
                            Box(
                                modifier = Modifier
                                    .size(9.dp)
                                    .align(Alignment.BottomEnd)
                                    .clip(CircleShape)
                                    .background(statusColor)
                                    .border(1.5.dp, p.bgSidebar, CircleShape),
                            )
                        }
                        Text(
                            text = if (isSelf) "${u.label} (moi)" else u.label,
                            style = MaterialTheme.typography.bodyMedium,
                            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                            color = if (active) p.textMain else p.textMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    if ((dm?.unreadCount ?: 0) > 0) {
                        Box(
                            modifier = Modifier
                                .clip(CircleShape)
                                .background(p.accent)
                                .padding(horizontal = 7.dp, vertical = 2.dp),
                        ) {
                            Text(dm!!.unreadCount.toString(), style = MaterialTheme.typography.labelSmall, color = p.onAccent)
                        }
                    }
                }
            }
        }

        HorizontalDivider(color = p.border)

        Column(
            modifier = Modifier.fillMaxWidth().padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(p.bgElevated)
                    .border(1.dp, p.border, RoundedCornerShape(12.dp))
                    .clickable(onClick = onOpenNotifications)
                    .padding(horizontal = 12.dp, vertical = 9.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(AppIcons.Bell, contentDescription = null, tint = if (pushActive) p.online else p.textMain, modifier = Modifier.size(15.dp))
                    Text(
                        text = "Notifications push",
                        style = MaterialTheme.typography.bodySmall,
                        color = p.textMain,
                    )
                }
                Text(
                    text = if (pushActive) "Actif" else "Configurer",
                    style = MaterialTheme.typography.labelSmall,
                    color = if (pushActive) p.online else p.textMuted,
                )
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(p.bgElevated)
                    .border(1.dp, p.border, RoundedCornerShape(12.dp))
                    .clickable(onClick = onToggleTheme)
                    .padding(horizontal = 12.dp, vertical = 9.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(AppIcons.ThemeHalf, contentDescription = null, tint = p.textMain, modifier = Modifier.size(15.dp))
                    Text(
                        text = if (darkTheme) "Thème : Sombre" else "Thème : Clair",
                        style = MaterialTheme.typography.bodySmall,
                        color = p.textMain,
                    )
                }
                Text("Changer", style = MaterialTheme.typography.labelSmall, color = p.textMuted)
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(p.bgInput)
                    .border(1.dp, p.border, RoundedCornerShape(12.dp))
                    .padding(horizontal = 10.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Row(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(8.dp))
                        .clickable(onClick = onOpenProfile),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    AvatarSquare(
                        name = state.currentUser.displayName.ifBlank { state.currentUser.username },
                        avatarUrl = state.currentUser.avatarUrl,
                        size = 32.dp,
                        cornerRadius = 10.dp,
                        imageLoader = imageLoader,
                        resolveUrl = resolveUrl,
                    )
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = state.currentUser.displayName.ifBlank { state.currentUser.username },
                            style = MaterialTheme.typography.titleSmall,
                            color = p.textMain,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Text(
                            text = if (state.currentUser.role == "admin") "Administrateur" else "Membre",
                            style = MaterialTheme.typography.labelSmall,
                            color = p.textMuted,
                        )
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    Box(
                        modifier = Modifier
                            .size(30.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(p.bgElevated)
                            .clickable(onClick = onChangeServer),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(AppIcons.Server, contentDescription = "Changer de serveur", tint = p.textMuted, modifier = Modifier.size(15.dp))
                    }
                    Box(
                        modifier = Modifier
                            .size(30.dp)
                            .clip(RoundedCornerShape(8.dp))
                            .background(p.dangerSoft)
                            .clickable(onClick = onLogout),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(AppIcons.Logout, contentDescription = "Déconnexion", tint = p.danger, modifier = Modifier.size(15.dp))
                    }
                }
            }
        }
    }
}

@Composable
private fun ChatTopBar(
    channel: ChannelDto?,
    wsState: WsConnectionState,
    onOpenDrawer: () -> Unit,
    onToggleMute: () -> Unit,
    onOpenGallery: () -> Unit,
    onOpenSearch: () -> Unit,
    onStartJitsi: () -> Unit,
) {
    val p = ConversationsTheme.palette
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(p.glassSurface)
            .statusBarsPadding(),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 10.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(
                modifier = Modifier.weight(1f),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Box(
                    modifier = Modifier
                        .size(36.dp)
                        .clip(RoundedCornerShape(10.dp))
                        .background(p.bgInput)
                        .border(1.dp, p.border, RoundedCornerShape(10.dp))
                        .clickable(onClick = onOpenDrawer),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(AppIcons.Menu, contentDescription = "Ouvrir le menu", tint = p.textMain, modifier = Modifier.size(18.dp))
                }

                if (channel != null) {
                    when (channel.type) {
                        "private" -> Icon(AppIcons.Lock, contentDescription = null, tint = p.accent, modifier = Modifier.size(16.dp))
                        "dm" -> Text("@", style = MaterialTheme.typography.titleMedium, color = p.accent)
                        else -> Text("#", style = MaterialTheme.typography.titleMedium, color = p.accent)
                    }
                }
                Text(
                    text = channel?.name ?: "Conversations",
                    style = MaterialTheme.typography.titleMedium,
                    color = p.textMain,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                if (wsState != WsConnectionState.CONNECTED) {
                    Box(
                        modifier = Modifier
                            .size(7.dp)
                            .clip(CircleShape)
                            .background(if (wsState == WsConnectionState.CONNECTING) p.away else p.busy),
                    )
                }
            }

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                if (channel != null) {
                    Box(
                        modifier = Modifier
                            .size(34.dp)
                            .clip(CircleShape)
                            .background(p.bgInput)
                            .border(1.dp, p.border, CircleShape)
                            .clickable(onClick = onToggleMute),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            imageVector = if (channel.muted) AppIcons.BellOff else AppIcons.Bell,
                            contentDescription = "Notifications du canal",
                            tint = if (channel.muted) p.textMuted else p.textMain,
                            modifier = Modifier.size(16.dp),
                        )
                    }
                }

                if (channel != null) {
                    Box(
                        modifier = Modifier
                            .size(34.dp)
                            .clip(CircleShape)
                            .background(p.bgInput)
                            .border(1.dp, p.border, CircleShape)
                            .clickable(onClick = onOpenGallery),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(AppIcons.ImageGallery, contentDescription = "Médias du canal", tint = p.textMain, modifier = Modifier.size(16.dp))
                    }
                }

                Box(
                    modifier = Modifier
                        .size(34.dp)
                        .clip(CircleShape)
                        .background(p.bgInput)
                        .border(1.dp, p.border, CircleShape)
                        .clickable(onClick = onOpenSearch),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(AppIcons.Search, contentDescription = "Rechercher", tint = p.textMain, modifier = Modifier.size(16.dp))
                }

                if (channel != null) {
                    Row(
                        modifier = Modifier
                            .clip(CircleShape)
                            .background(p.accent)
                            .clickable(onClick = onStartJitsi)
                            .padding(horizontal = 10.dp, vertical = 7.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(5.dp),
                    ) {
                        Icon(AppIcons.Video, contentDescription = "Visio", tint = p.onAccent, modifier = Modifier.size(15.dp))
                        Text("Visio", style = MaterialTheme.typography.labelMedium, color = p.onAccent)
                    }
                }
            }
        }
        HorizontalDivider(color = p.border)
    }
}

@Composable
private fun PinnedMessagesBar(
    pins: List<MessageDto>,
    expanded: Boolean,
    onToggleExpand: () -> Unit,
    onUnpin: (Int) -> Unit,
    onJumpTo: (Int) -> Unit,
) {
    val p = ConversationsTheme.palette
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(p.glassSurface)
            .border(0.5.dp, p.border)
            .padding(horizontal = 12.dp, vertical = 6.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().clickable(onClick = onToggleExpand),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Icon(AppIcons.Pin, contentDescription = null, tint = p.warning, modifier = Modifier.size(14.dp))
                Text(
                    text = "${pins.size} message${if (pins.size > 1) "s" else ""} épinglé${if (pins.size > 1) "s" else ""}",
                    style = MaterialTheme.typography.labelMedium,
                    color = p.warning,
                    fontWeight = FontWeight.SemiBold,
                )
            }
            Icon(
                imageVector = if (expanded) AppIcons.ChevronUp else AppIcons.ChevronDown,
                contentDescription = null,
                tint = p.textMuted,
                modifier = Modifier.size(16.dp),
            )
        }

        if (expanded) {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                pins.take(5).forEach { m ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(p.bgInput)
                            .border(1.dp, p.border, RoundedCornerShape(10.dp))
                            .clickable { onJumpTo(m.id) }
                            .padding(horizontal = 10.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text(
                            text = "${m.username} : ${m.content.ifBlank { "Pièce jointe" }}",
                            style = MaterialTheme.typography.bodySmall,
                            color = p.textMain,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        IconButton(onClick = { onUnpin(m.id) }, modifier = Modifier.size(22.dp)) {
                            Icon(AppIcons.Close, contentDescription = "Désépingler", tint = p.textMuted, modifier = Modifier.size(13.dp))
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class, ExperimentalLayoutApi::class)
@Composable
private fun MessageItemRow(
    message: MessageDto,
    currentUserId: Int,
    currentUserRole: String,
    imageLoader: ImageLoader,
    resolveUrl: (String) -> String,
    onLongPress: () -> Unit,
    onToggleReaction: (String) -> Unit,
    onJumpToReply: (Int) -> Unit,
    onOpenImage: (AttachmentDto) -> Unit,
    onVotePoll: (Int, Int) -> Unit,
    onClosePoll: (Int) -> Unit,
    voicePlayback: VoicePlaybackState,
    onToggleVoicePlay: (AttachmentDto) -> Unit,
    onSeekVoice: (Int, Float) -> Unit,
    onCycleVoiceSpeed: () -> Unit,
    onOpenAttachment: (AttachmentDto) -> Unit = {},
    onOpenUrl: (String) -> Unit,
) {
    val p = ConversationsTheme.palette
    val context = LocalContext.current
    val jitsiUrl = remember(message.content) { extractJitsiUrl(message.content) }
    val formattedText = remember(message.content, p.accent, p.bgElevated, p.accentSoft) {
        formatMessageAnnotated(
            content = message.content,
            accentColor = p.accent,
            codeBgColor = p.bgElevated,
            mentionBgColor = p.accentSoft,
        )
    }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .combinedClickable(
                onClick = {},
                onLongClick = onLongPress,
            )
            .padding(horizontal = 6.dp, vertical = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.Top,
    ) {
        AvatarSquare(
            name = message.username,
            avatarUrl = message.avatarUrl,
            size = 36.dp,
            cornerRadius = 11.dp,
            isWebhook = message.isWebhook,
            imageLoader = imageLoader,
            resolveUrl = resolveUrl,
        )

        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Text(
                    text = message.username,
                    style = MaterialTheme.typography.titleSmall,
                    color = if (message.isWebhook) p.warning else p.accent,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                if (message.isWebhook) {
                    Box(
                        modifier = Modifier
                            .clip(CircleShape)
                            .background(p.warning.copy(alpha = 0.18f))
                            .border(0.5.dp, p.warning.copy(alpha = 0.5f), CircleShape)
                            .padding(horizontal = 6.dp, vertical = 1.dp),
                    ) {
                        Text("BOT", style = MaterialTheme.typography.labelSmall, color = p.warning, fontWeight = FontWeight.Bold)
                    }
                }
                Text(
                    text = formatTimestamp(message.createdAt),
                    style = MaterialTheme.typography.labelSmall,
                    color = p.textMuted,
                )
                if (!message.editedAt.isNullOrBlank()) {
                    Text("(modifié)", style = MaterialTheme.typography.labelSmall, fontStyle = FontStyle.Italic, color = p.textMuted)
                }
                if (message.pinned) {
                    Icon(AppIcons.Pin, contentDescription = "Épinglé", tint = p.warning, modifier = Modifier.size(12.dp))
                }
            }

            val reply = message.replyTo
            if (reply != null) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(topEnd = 10.dp, bottomEnd = 10.dp))
                        .background(p.bgInput)
                        .border(1.dp, p.border, RoundedCornerShape(topEnd = 10.dp, bottomEnd = 10.dp))
                        .clickable(enabled = !reply.deleted) { onJumpToReply(reply.id) }
                        .padding(horizontal = 10.dp, vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Icon(AppIcons.Reply, contentDescription = null, tint = p.accent, modifier = Modifier.size(13.dp))
                    if (reply.deleted) {
                        Text("Message supprimé", style = MaterialTheme.typography.bodySmall, fontStyle = FontStyle.Italic, color = p.textMuted)
                    } else {
                        Text(
                            text = "${reply.username} : ${reply.content.ifBlank { "Pièce jointe" }}",
                            style = MaterialTheme.typography.bodySmall,
                            color = p.textMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }

            if (message.content.isNotBlank() && message.poll == null) {
                Text(
                    text = formattedText,
                    style = MaterialTheme.typography.bodyMedium,
                    color = p.textMain,
                )
            }

            if (jitsiUrl != null) {
                Row(
                    modifier = Modifier
                        .clip(CircleShape)
                        .background(p.accent)
                        .clickable { onOpenUrl(jitsiUrl) }
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Icon(AppIcons.Video, contentDescription = null, tint = p.onAccent, modifier = Modifier.size(14.dp))
                    Text("Rejoindre la visio", style = MaterialTheme.typography.labelMedium, color = p.onAccent)
                    Icon(AppIcons.ExternalLink, contentDescription = null, tint = p.onAccent, modifier = Modifier.size(13.dp))
                }
            }

            message.attachments.forEach { att ->
                val url = resolveUrl("/api/files/${att.id}")
                when {
                    !att.isVoice && att.mimeType.startsWith("image/") -> {
                        AsyncImage(
                            model = ImageRequest.Builder(context).data(url).crossfade(true).build(),
                            imageLoader = imageLoader,
                            contentDescription = att.filename,
                            contentScale = ContentScale.Crop,
                            modifier = Modifier
                                .fillMaxWidth(0.85f)
                                .heightIn(min = 120.dp, max = 240.dp)
                                .clip(RoundedCornerShape(14.dp))
                                .border(1.dp, p.border, RoundedCornerShape(14.dp))
                                .clickable { onOpenImage(att) },
                        )
                    }
                    att.isVoice || att.mimeType.startsWith("audio/") -> {
                        VoiceNotePlayerCard(
                            attachment = att,
                            playback = voicePlayback,
                            onTogglePlay = { onToggleVoicePlay(att) },
                            onSeek = { frac -> onSeekVoice(att.id, frac) },
                            onCycleSpeed = onCycleVoiceSpeed,
                        )
                    }
                    else -> {
                        Row(
                            modifier = Modifier
                                .clip(RoundedCornerShape(12.dp))
                                .background(p.bgInput)
                                .border(1.dp, p.border, RoundedCornerShape(12.dp))
                                .clickable { onOpenAttachment(att) }
                                .padding(horizontal = 10.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Icon(AppIcons.FileDoc, contentDescription = null, tint = p.accent, modifier = Modifier.size(16.dp))
                            Text(
                                text = "${att.filename} (${formatBytes(att.size)})",
                                style = MaterialTheme.typography.bodySmall,
                                color = p.accent,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                    }
                }
            }

            val poll = message.poll
            if (poll != null) {
                InteractivePollCard(
                    poll = poll,
                    currentUserId = currentUserId,
                    currentUserRole = currentUserRole,
                    onVote = { optId -> onVotePoll(poll.id, optId) },
                    onClose = { onClosePoll(poll.id) },
                )
            }

            if (message.reactions.isNotEmpty()) {
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    message.reactions.forEach { (emoji, users) ->
                        val mine = users.any { it.userId == currentUserId }
                        Row(
                            modifier = Modifier
                                .clip(CircleShape)
                                .background(if (mine) p.accentSoft else p.bgInput)
                                .border(1.dp, if (mine) p.accent else p.border, CircleShape)
                                .clickable { onToggleReaction(emoji) }
                                .padding(horizontal = 8.dp, vertical = 3.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            Text(emoji, fontSize = 13.sp)
                            Text(
                                text = users.size.toString(),
                                style = MaterialTheme.typography.labelSmall,
                                color = if (mine) p.accent else p.textMuted,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ChatComposerArea(
    state: ChatUiState,
    onTextChange: (String) -> Unit,
    onInsertMention: (String) -> Unit,
    onCancelMode: () -> Unit,
    onPickPhoto: () -> Unit,
    onPickFile: () -> Unit,
    onOpenCreatePoll: () -> Unit,
    isRecording: Boolean,
    recordingSec: Int,
    onStartRecording: () -> Unit,
    onCancelRecording: () -> Unit,
    onSendRecording: () -> Unit,
    onSend: () -> Unit,
) {
    val p = ConversationsTheme.palette
    val mentionMatch = remember(state.composerText) {
        Regex("(?<![a-zA-Z0-9._-])@([a-zA-Z0-9._-]*)$").find(state.composerText)
    }
    val mentionCandidates = remember(mentionMatch?.value, state.users) {
        if (mentionMatch == null) emptyList()
        else {
            val prefix = mentionMatch.groupValues[1].lowercase()
            state.users.filter {
                it.username.lowercase().startsWith(prefix) || it.displayName.lowercase().startsWith(prefix)
            }.take(5)
        }
    }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(p.glassSurface)
            .imePadding()
            .navigationBarsPadding(),
    ) {
        HorizontalDivider(color = p.glassBorder)

        if (state.typingUsers.isNotEmpty()) {
            Text(
                text = "${state.typingUsers.joinToString(", ")} écrit...",
                style = MaterialTheme.typography.labelSmall,
                color = p.textMuted,
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 4.dp),
            )
        }

        if (mentionCandidates.isNotEmpty()) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .glassSurface(RoundedCornerShape(14.dp), p)
                    .padding(horizontal = 12.dp, vertical = 4.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                mentionCandidates.forEach { u ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(8.dp))
                            .clickable { onInsertMention(u.username) }
                            .padding(horizontal = 8.dp, vertical = 6.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("@${u.username}", style = MaterialTheme.typography.labelMedium, color = p.accent)
                        if (u.displayName.isNotBlank() && u.displayName != u.username) {
                            Text(u.displayName, style = MaterialTheme.typography.bodySmall, color = p.textMuted)
                        }
                    }
                }
            }
        }

        val reply = state.replyTo
        val editing = state.editingMessage
        if (reply != null || editing != null) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(p.bgElevated)
                    .padding(horizontal = 12.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Row(
                    modifier = Modifier.weight(1f),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Icon(
                        imageVector = if (editing != null) AppIcons.Edit else AppIcons.Reply,
                        contentDescription = null,
                        tint = p.accent,
                        modifier = Modifier.size(14.dp),
                    )
                    Text(
                        text = if (editing != null) "Modification du message" else "Réponse à ${reply!!.username} : ${reply.content.ifBlank { "Pièce jointe" }}",
                        style = MaterialTheme.typography.bodySmall,
                        color = p.textMain,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                IconButton(onClick = onCancelMode, modifier = Modifier.size(24.dp)) {
                    Icon(AppIcons.Close, contentDescription = "Annuler", tint = p.textMuted, modifier = Modifier.size(14.dp))
                }
            }
        }

        if (state.currentChannel != null && state.editingMessage == null) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(horizontal = 10.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(8.dp))
                        .background(p.bgInput)
                        .border(1.dp, p.border, RoundedCornerShape(8.dp))
                        .clickable(enabled = !state.isUploading, onClick = onPickPhoto)
                        .padding(horizontal = 9.dp, vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp),
                ) {
                    Icon(AppIcons.ImageGallery, contentDescription = "Photo", tint = p.textMuted, modifier = Modifier.size(14.dp))
                    Text("Photo", style = MaterialTheme.typography.labelSmall, color = p.textMuted)
                }
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(8.dp))
                        .background(p.bgInput)
                        .border(1.dp, p.border, RoundedCornerShape(8.dp))
                        .clickable(enabled = !state.isUploading, onClick = onPickFile)
                        .padding(horizontal = 9.dp, vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp),
                ) {
                    Icon(AppIcons.Paperclip, contentDescription = "Fichier", tint = p.textMuted, modifier = Modifier.size(14.dp))
                    Text("Fichier", style = MaterialTheme.typography.labelSmall, color = p.textMuted)
                }
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(8.dp))
                        .background(p.bgInput)
                        .border(1.dp, p.border, RoundedCornerShape(8.dp))
                        .clickable(enabled = !state.isUploading, onClick = onOpenCreatePoll)
                        .padding(horizontal = 9.dp, vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp),
                ) {
                    Icon(AppIcons.Poll, contentDescription = "Sondage", tint = p.textMuted, modifier = Modifier.size(14.dp))
                    Text("Sondage", style = MaterialTheme.typography.labelSmall, color = p.textMuted)
                }
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(8.dp))
                        .background(if (isRecording) p.dangerSoft else p.bgInput)
                        .border(1.dp, if (isRecording) p.danger else p.border, RoundedCornerShape(8.dp))
                        .clickable(enabled = !state.isUploading && !isRecording, onClick = onStartRecording)
                        .padding(horizontal = 9.dp, vertical = 5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp),
                ) {
                    Icon(AppIcons.Mic, contentDescription = "Note vocale", tint = if (isRecording) p.danger else p.textMuted, modifier = Modifier.size(14.dp))
                    Text("Vocal", style = MaterialTheme.typography.labelSmall, color = if (isRecording) p.danger else p.textMuted)
                }
                if (state.isUploading) {
                    Spacer(modifier = Modifier.weight(1f))
                    CircularProgressIndicator(modifier = Modifier.size(15.dp), color = p.accent, strokeWidth = 2.dp)
                }
            }
        }

        if (isRecording) {
            VoiceRecordingBar(
                elapsedSec = recordingSec,
                onCancel = onCancelRecording,
                onSend = onSendRecording,
            )
        } else Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 10.dp, vertical = 8.dp),
            verticalAlignment = Alignment.Bottom,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            OutlinedTextField(
                value = state.composerText,
                onValueChange = onTextChange,
                modifier = Modifier.weight(1f),
                enabled = state.currentChannel != null,
                maxLines = 4,
                shape = RoundedCornerShape(14.dp),
                placeholder = { Text("Écrire un message...", style = MaterialTheme.typography.bodyMedium) },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = { onSend() }),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = p.accent,
                    unfocusedBorderColor = p.border,
                    focusedContainerColor = p.bgInput,
                    unfocusedContainerColor = p.bgInput,
                    focusedTextColor = p.textMain,
                    unfocusedTextColor = p.textMain,
                    focusedPlaceholderColor = p.textMuted,
                    unfocusedPlaceholderColor = p.textMuted,
                    cursorColor = p.accent,
                ),
            )

            Box(
                modifier = Modifier
                    .size(48.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(if (state.composerText.isNotBlank()) p.accent else p.bgElevated)
                    .clickable(enabled = state.composerText.isNotBlank() && state.currentChannel != null, onClick = onSend),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = AppIcons.Send,
                    contentDescription = "Envoyer",
                    tint = if (state.composerText.isNotBlank()) p.onAccent else p.textMuted,
                    modifier = Modifier.size(18.dp),
                )
            }
        }
    }
}

@Composable
private fun MessageActionSheetContent(
    message: MessageDto,
    currentUser: UserProfile,
    onReaction: (String) -> Unit,
    onReply: () -> Unit,
    onPin: () -> Unit,
    onEdit: () -> Unit,
    onCopy: () -> Unit,
    onDelete: () -> Unit,
) {
    val p = ConversationsTheme.palette
    val canEdit = message.userId == currentUser.id && !message.isWebhook && message.poll == null
    val canDelete = message.userId == currentUser.id || currentUser.role == "admin"

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .navigationBarsPadding()
            .padding(horizontal = 16.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceEvenly,
        ) {
            ChatViewModel.QUICK_REACTIONS.forEach { emoji ->
                Box(
                    modifier = Modifier
                        .size(42.dp)
                        .clip(CircleShape)
                        .background(p.bgElevated)
                        .border(1.dp, p.border, CircleShape)
                        .clickable { onReaction(emoji) },
                    contentAlignment = Alignment.Center,
                ) {
                    Text(emoji, fontSize = 18.sp)
                }
            }
        }

        HorizontalDivider(color = p.border)

        ActionSheetItem(icon = AppIcons.Reply, label = "Répondre", onClick = onReply)
        ActionSheetItem(icon = AppIcons.Pin, label = if (message.pinned) "Désépingler" else "Épingler", onClick = onPin)
        if (message.content.isNotBlank()) {
            ActionSheetItem(icon = AppIcons.Copy, label = "Copier le texte", onClick = onCopy)
        }
        if (canEdit) {
            ActionSheetItem(icon = AppIcons.Edit, label = "Modifier", onClick = onEdit)
        }
        if (canDelete) {
            ActionSheetItem(icon = AppIcons.Trash, label = "Supprimer", tint = p.danger, onClick = onDelete)
        }
    }
}

@Composable
private fun ActionSheetItem(
    icon: ImageVector,
    label: String,
    tint: Color = ConversationsTheme.palette.textMain,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Icon(icon, contentDescription = null, tint = tint, modifier = Modifier.size(18.dp))
        Text(label, style = MaterialTheme.typography.bodyMedium, color = tint)
    }
}

@Composable
private fun SearchMessagesDialog(
    query: String,
    results: List<SearchResultDto>,
    isSearching: Boolean,
    onQueryChange: (String) -> Unit,
    onSearch: () -> Unit,
    onSelectResult: (SearchResultDto) -> Unit,
    onDismiss: () -> Unit,
) {
    val p = ConversationsTheme.palette
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = p.bgSidebar,
        titleContentColor = p.textMain,
        title = { Text("Rechercher dans l'espace", style = MaterialTheme.typography.titleMedium) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    OutlinedTextField(
                        value = query,
                        onValueChange = onQueryChange,
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                        shape = RoundedCornerShape(12.dp),
                        placeholder = { Text("Mots-clés...") },
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                        keyboardActions = KeyboardActions(onSearch = { onSearch() }),
                    )
                    Button(
                        onClick = onSearch,
                        enabled = !isSearching && query.isNotBlank(),
                        shape = RoundedCornerShape(12.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
                    ) {
                        Icon(AppIcons.Search, contentDescription = "Chercher", modifier = Modifier.size(16.dp))
                    }
                }

                if (isSearching) {
                    Box(modifier = Modifier.fillMaxWidth().padding(12.dp), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator(modifier = Modifier.size(20.dp), color = p.accent, strokeWidth = 2.dp)
                    }
                } else if (results.isEmpty() && query.isNotBlank()) {
                    Text("Aucun résultat.", style = MaterialTheme.typography.bodySmall, color = p.textMuted)
                } else {
                    Column(
                        modifier = Modifier.heightIn(max = 280.dp).verticalScroll(rememberScrollState()),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        results.forEach { item ->
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(10.dp))
                                    .background(p.bgInput)
                                    .border(1.dp, p.border, RoundedCornerShape(10.dp))
                                    .clickable { onSelectResult(item) }
                                    .padding(10.dp),
                                verticalArrangement = Arrangement.spacedBy(3.dp),
                            ) {
                                Row(horizontalArrangement = Arrangement.SpaceBetween, modifier = Modifier.fillMaxWidth()) {
                                    Text("#${item.channelName} • ${item.username}", style = MaterialTheme.typography.labelMedium, color = p.accent)
                                    Text(formatTimestamp(item.createdAt), style = MaterialTheme.typography.labelSmall, color = p.textMuted)
                                }
                                Text(item.content, style = MaterialTheme.typography.bodySmall, color = p.textMain, maxLines = 2, overflow = TextOverflow.Ellipsis)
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

@Composable
private fun CreateChannelDialog(
    users: List<UserSummaryDto>,
    isCreating: Boolean,
    onCreate: (String, Boolean, List<Int>) -> Unit,
    onDismiss: () -> Unit,
) {
    val p = ConversationsTheme.palette
    var name by remember { mutableStateOf("") }
    var isPrivate by remember { mutableStateOf(false) }
    val selectedIds = remember { mutableStateListOf<Int>() }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = p.bgSidebar,
        titleContentColor = p.textMain,
        title = { Text("Nouveau canal", style = MaterialTheme.typography.titleMedium) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = name,
                    onValueChange = { name = it },
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    label = { Text("Nom du canal") },
                    placeholder = { Text("projet-mobile") },
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Icon(AppIcons.Lock, contentDescription = null, tint = p.textMuted, modifier = Modifier.size(15.dp))
                        Text("Canal privé", style = MaterialTheme.typography.bodyMedium, color = p.textMain)
                    }
                    Switch(checked = isPrivate, onCheckedChange = { isPrivate = it })
                }
                if (isPrivate && users.isNotEmpty()) {
                    Text("Membres invités", style = MaterialTheme.typography.labelMedium, color = p.textMuted)
                    Column(modifier = Modifier.heightIn(max = 160.dp).verticalScroll(rememberScrollState())) {
                        users.forEach { u ->
                            val checked = u.id in selectedIds
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable {
                                        if (checked) selectedIds.remove(u.id) else selectedIds.add(u.id)
                                    },
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Checkbox(
                                    checked = checked,
                                    onCheckedChange = { if (it) selectedIds.add(u.id) else selectedIds.remove(u.id) },
                                )
                                Text(u.label, style = MaterialTheme.typography.bodySmall, color = p.textMain)
                            }
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { onCreate(name, isPrivate, selectedIds.toList()) },
                enabled = name.isNotBlank() && !isCreating,
                colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
            ) {
                Text("Créer")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Annuler", color = p.textMuted) }
        },
    )
}

@Composable
private fun AvatarSquare(
    name: String,
    avatarUrl: String,
    size: Dp,
    cornerRadius: Dp,
    isWebhook: Boolean = false,
    imageLoader: ImageLoader,
    resolveUrl: (String) -> String,
) {
    val p = ConversationsTheme.palette
    val context = LocalContext.current
    val fallbackBg = if (isWebhook) Color(0xFFB45309) else avatarColorFor(name)
    Box(
        modifier = Modifier
            .size(size)
            .clip(RoundedCornerShape(cornerRadius))
            .background(fallbackBg)
            .border(0.5.dp, p.border, RoundedCornerShape(cornerRadius)),
        contentAlignment = Alignment.Center,
    ) {
        if (avatarUrl.isNotBlank()) {
            AsyncImage(
                model = ImageRequest.Builder(context).data(resolveUrl(avatarUrl)).crossfade(true).build(),
                imageLoader = imageLoader,
                contentDescription = name,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Text(
                text = userInitials(name),
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.Bold,
                color = Color.White,
            )
        }
    }
}
