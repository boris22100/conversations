package fr.borismallach.conversations.ui.chat

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import coil.ImageLoader
import coil.compose.AsyncImage
import coil.request.ImageRequest
import fr.borismallach.conversations.data.model.SpaceDto
import fr.borismallach.conversations.data.model.SpaceMemberDto
import fr.borismallach.conversations.data.model.TotpSetupResponse
import fr.borismallach.conversations.data.model.UserProfile
import fr.borismallach.conversations.ui.icons.AppIcons
import fr.borismallach.conversations.ui.theme.ConversationsTheme

@Composable
fun ProfileSettingsDialog(
    user: UserProfile,
    isSaving: Boolean,
    feedback: String?,
    totpSetup: TotpSetupResponse?,
    backupCodes: List<String>,
    imageLoader: ImageLoader,
    resolveUrl: (String) -> String,
    onPickAvatar: () -> Unit,
    onDeleteAvatar: () -> Unit,
    onSaveProfile: (displayName: String, bio: String, status: String, autoAway: Int, currentPwd: String, newPwd: String) -> Unit,
    onStartTotpSetup: () -> Unit,
    onVerifyTotp: (String, String) -> Unit,
    onDisableTotp: (String) -> Unit,
    screenSecurityEnabled: Boolean = false,
    onToggleScreenSecurity: (Boolean) -> Unit = {},
    biometricLockEnabled: Boolean = false,
    biometricAvailable: Boolean = false,
    onToggleBiometricLock: (Boolean) -> Unit = {},
    onDismiss: () -> Unit,
) {
    val p = ConversationsTheme.palette
    val context = LocalContext.current

    var displayName by remember(user.id, user.displayName) { mutableStateOf(user.displayName) }
    var bio by remember(user.id, user.bio) { mutableStateOf(user.bio) }
    var status by remember(user.id, user.status) { mutableStateOf(user.status) }
    var autoAwayText by remember(user.id, user.autoAwayMinutes) { mutableStateOf(user.autoAwayMinutes.toString()) }
    var currentPassword by remember { mutableStateOf("") }
    var newPassword by remember { mutableStateOf("") }
    var totpCodeInput by remember { mutableStateOf("") }
    var verifyTotpPwd by remember { mutableStateOf("") }
    var disableTotpPwd by remember { mutableStateOf("") }

    val statuses = listOf(
        Triple("online", "En ligne", p.online),
        Triple("away", "Absent", p.away),
        Triple("busy", "Occupé", p.busy),
        Triple("offline", "Invisible", p.offline),
    )

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = p.glassSurface,
        shape = RoundedCornerShape(24.dp),
        tonalElevation = 6.dp,
        titleContentColor = p.textMain,
        title = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(AppIcons.User, contentDescription = null, tint = p.accent, modifier = Modifier.size(18.dp))
                Text("Mon profil (@${user.username})", style = MaterialTheme.typography.titleMedium)
            }
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(max = 460.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (!feedback.isNullOrBlank()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(p.accentSoft)
                            .border(1.dp, p.accent.copy(alpha = 0.4f), RoundedCornerShape(10.dp))
                            .padding(9.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Icon(AppIcons.CheckCircle, contentDescription = null, tint = p.accent, modifier = Modifier.size(15.dp))
                        Text(feedback, style = MaterialTheme.typography.bodySmall, color = p.textMain)
                    }
                }

                // Avatar
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(56.dp)
                            .clip(RoundedCornerShape(14.dp))
                            .background(avatarColorFor(user.displayName.ifBlank { user.username }))
                            .border(1.dp, p.border, RoundedCornerShape(14.dp)),
                        contentAlignment = Alignment.Center,
                    ) {
                        if (user.avatarUrl.isNotBlank()) {
                            AsyncImage(
                                model = ImageRequest.Builder(context).data(resolveUrl(user.avatarUrl)).crossfade(true).build(),
                                imageLoader = imageLoader,
                                contentDescription = user.username,
                                contentScale = ContentScale.Crop,
                                modifier = Modifier.fillMaxSize(),
                            )
                        } else {
                            Text(
                                text = userInitials(user.displayName.ifBlank { user.username }),
                                style = MaterialTheme.typography.titleMedium,
                                color = Color.White,
                            )
                        }
                    }
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            OutlinedButton(
                                onClick = onPickAvatar,
                                enabled = !isSaving,
                                shape = RoundedCornerShape(10.dp),
                            ) {
                                Icon(AppIcons.ImageGallery, contentDescription = null, modifier = Modifier.size(14.dp))
                                Spacer(modifier = Modifier.width(6.dp))
                                Text("Photo", style = MaterialTheme.typography.labelMedium)
                            }
                            if (user.avatarUrl.isNotBlank()) {
                                IconButton(onClick = onDeleteAvatar, enabled = !isSaving) {
                                    Icon(AppIcons.Trash, contentDescription = "Supprimer l'avatar", tint = p.danger, modifier = Modifier.size(16.dp))
                                }
                            }
                        }
                        Text("WebP / JPG / PNG (max 5 Mo)", style = MaterialTheme.typography.labelSmall, color = p.textMuted)
                    }
                }

                // Statut de présence
                Text("Statut", style = MaterialTheme.typography.labelMedium, color = p.textMuted)
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    statuses.forEach { (key, label, dotColor) ->
                        val active = status == key
                        Row(
                            modifier = Modifier
                                .weight(1f)
                                .clip(RoundedCornerShape(10.dp))
                                .background(if (active) p.accentSoft else p.bgInput)
                                .border(1.dp, if (active) p.accent else p.border, RoundedCornerShape(10.dp))
                                .clickable { status = key }
                                .padding(horizontal = 4.dp, vertical = 7.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.Center,
                        ) {
                            Box(modifier = Modifier.size(7.dp).clip(CircleShape).background(dotColor))
                            Spacer(modifier = Modifier.width(4.dp))
                            Text(label, style = MaterialTheme.typography.labelSmall, color = p.textMain, maxLines = 1)
                        }
                    }
                }

                OutlinedTextField(
                    value = displayName,
                    onValueChange = { displayName = it },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    label = { Text("Nom affiché") },
                )

                OutlinedTextField(
                    value = bio,
                    onValueChange = { bio = it },
                    modifier = Modifier.fillMaxWidth(),
                    maxLines = 3,
                    shape = RoundedCornerShape(12.dp),
                    label = { Text("Bio") },
                )

                OutlinedTextField(
                    value = autoAwayText,
                    onValueChange = { v -> autoAwayText = v.filter { it.isDigit() }.take(3) },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    label = { Text("Inactivité auto (minutes, 0 = désactivé)") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                )

                HorizontalDivider(color = p.border)
                Text("Changer le mot de passe (optionnel)", style = MaterialTheme.typography.labelMedium, color = p.textMuted)
                OutlinedTextField(
                    value = currentPassword,
                    onValueChange = { currentPassword = it },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    label = { Text("Mot de passe actuel") },
                    visualTransformation = PasswordVisualTransformation(),
                )
                OutlinedTextField(
                    value = newPassword,
                    onValueChange = { newPassword = it },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    shape = RoundedCornerShape(12.dp),
                    label = { Text("Nouveau mot de passe") },
                    visualTransformation = PasswordVisualTransformation(),
                )

                Button(
                    onClick = {
                        onSaveProfile(
                            displayName,
                            bio,
                            status,
                            autoAwayText.toIntOrNull() ?: 10,
                            currentPassword,
                            newPassword,
                        )
                        currentPassword = ""
                        newPassword = ""
                    },
                    enabled = !isSaving,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
                ) {
                    if (isSaving) {
                        CircularProgressIndicator(modifier = Modifier.size(16.dp), color = p.onAccent, strokeWidth = 2.dp)
                    } else {
                        Text("Enregistrer le profil")
                    }
                }

                // Section 2FA TOTP
                HorizontalDivider(color = p.border)
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Icon(AppIcons.Shield, contentDescription = null, tint = p.accent, modifier = Modifier.size(16.dp))
                        Text("Double authentification (2FA)", style = MaterialTheme.typography.titleSmall, color = p.textMain)
                    }
                    Text(
                        text = if (user.totpEnabled) "Activé" else "Désactivé",
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.Bold,
                        color = if (user.totpEnabled) p.online else p.textMuted,
                    )
                }

                if (backupCodes.isNotEmpty()) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(p.bgInput)
                            .border(1.dp, p.warning.copy(alpha = 0.6f), RoundedCornerShape(12.dp))
                            .padding(10.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Text("Codes de secours (à conserver hors-ligne) :", style = MaterialTheme.typography.labelMedium, color = p.warning)
                        Text(
                            text = backupCodes.joinToString("  •  "),
                            style = MaterialTheme.typography.bodySmall,
                            fontFamily = FontFamily.Monospace,
                            color = p.textMain,
                        )
                        TextButton(
                            onClick = {
                                val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                cm.setPrimaryClip(ClipData.newPlainText("Codes de secours Conversations", backupCodes.joinToString("\n")))
                            },
                        ) {
                            Icon(AppIcons.Copy, contentDescription = null, modifier = Modifier.size(14.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Copier tous les codes")
                        }
                    }
                }

                if (!user.totpEnabled) {
                    if (totpSetup == null) {
                        OutlinedButton(
                            onClick = onStartTotpSetup,
                            enabled = !isSaving,
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(12.dp),
                        ) {
                            Icon(AppIcons.Key, contentDescription = null, modifier = Modifier.size(15.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Activer le 2FA TOTP")
                        }
                    } else {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .background(p.bgInput)
                                .border(1.dp, p.border, RoundedCornerShape(12.dp))
                                .padding(10.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text("Clé secrète TOTP :", style = MaterialTheme.typography.labelSmall, color = p.textMuted)
                            Text(
                                text = totpSetup.secret,
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                                color = p.textMain,
                            )
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                OutlinedButton(
                                    onClick = {
                                        val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                                        cm.setPrimaryClip(ClipData.newPlainText("Clé TOTP", totpSetup.secret))
                                    },
                                    shape = RoundedCornerShape(10.dp),
                                ) {
                                    Icon(AppIcons.Copy, contentDescription = null, modifier = Modifier.size(14.dp))
                                    Spacer(modifier = Modifier.width(4.dp))
                                    Text("Copier", style = MaterialTheme.typography.labelSmall)
                                }
                                if (totpSetup.otpauthUrl.isNotBlank()) {
                                    OutlinedButton(
                                        onClick = {
                                            runCatching {
                                                context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(totpSetup.otpauthUrl)))
                                            }
                                        },
                                        shape = RoundedCornerShape(10.dp),
                                    ) {
                                        Icon(AppIcons.ExternalLink, contentDescription = null, modifier = Modifier.size(14.dp))
                                        Spacer(modifier = Modifier.width(4.dp))
                                        Text("Appli 2FA", style = MaterialTheme.typography.labelSmall)
                                    }
                                }
                            }
                            OutlinedTextField(
                                value = totpCodeInput,
                                onValueChange = { totpCodeInput = it.filter { ch -> ch.isDigit() }.take(6) },
                                modifier = Modifier.fillMaxWidth(),
                                singleLine = true,
                                shape = RoundedCornerShape(10.dp),
                                label = { Text("Code à 6 chiffres") },
                                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                            )
                            OutlinedTextField(
                                value = verifyTotpPwd,
                                onValueChange = { verifyTotpPwd = it },
                                modifier = Modifier.fillMaxWidth(),
                                singleLine = true,
                                shape = RoundedCornerShape(10.dp),
                                label = { Text("Mot de passe pour activer le 2FA") },
                                visualTransformation = PasswordVisualTransformation(),
                            )
                            Button(
                                onClick = {
                                    onVerifyTotp(totpCodeInput, verifyTotpPwd)
                                    totpCodeInput = ""
                                    verifyTotpPwd = ""
                                },
                                enabled = !isSaving && totpCodeInput.length == 6 && verifyTotpPwd.isNotBlank(),
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(10.dp),
                                colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
                            ) {
                                Text("Confirmer et activer 2FA")
                            }
                        }
                    }
                } else {
                    OutlinedTextField(
                        value = disableTotpPwd,
                        onValueChange = { disableTotpPwd = it },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        shape = RoundedCornerShape(10.dp),
                        label = { Text("Mot de passe pour désactiver 2FA") },
                        visualTransformation = PasswordVisualTransformation(),
                    )
                    OutlinedButton(
                        onClick = {
                            onDisableTotp(disableTotpPwd)
                            disableTotpPwd = ""
                        },
                        enabled = !isSaving && disableTotpPwd.isNotBlank(),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(10.dp),
                    ) {
                        Text("Désactiver le 2FA", color = p.danger)
                    }
                }

                // Confidentialité de l'appareil (FLAG_SECURE)
                HorizontalDivider(color = p.border)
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
                    Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
                        Text("Protection écran (FLAG_SECURE)", style = MaterialTheme.typography.titleSmall, color = p.textMain)
                        Text(
                            "Masque l'aperçu dans le sélecteur d'applis et bloque les captures d'écran.",
                            style = MaterialTheme.typography.labelSmall,
                            color = p.textMuted,
                        )
                    }
                    Switch(
                        checked = screenSecurityEnabled,
                        onCheckedChange = onToggleScreenSecurity,
                    )
                }

                // A5 : verrouillage biométrique / verrou d'écran de l'appareil
                HorizontalDivider(color = p.border)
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
                    Column(modifier = Modifier.weight(1f).padding(end = 8.dp)) {
                        Text("Verrouillage de l'application", style = MaterialTheme.typography.titleSmall, color = p.textMain)
                        Text(
                            if (biometricAvailable) {
                                "Demande une authentification (empreinte/visage/code de l'appareil) à chaque retour sur l'app."
                            } else {
                                "Indisponible : aucun verrou biométrique ou code d'écran configuré sur cet appareil."
                            },
                            style = MaterialTheme.typography.labelSmall,
                            color = p.textMuted,
                        )
                    }
                    Switch(
                        checked = biometricLockEnabled,
                        onCheckedChange = onToggleBiometricLock,
                        enabled = biometricAvailable,
                    )
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) { Text("Fermer", color = p.textMuted) }
        },
    )
}

@Composable
fun CreateOrJoinSpaceDialog(
    isSaving: Boolean,
    onCreateSpace: (name: String, description: String, icon: String) -> Unit,
    onJoinByInvite: (code: String) -> Unit,
    onDismiss: () -> Unit,
) {
    val p = ConversationsTheme.palette
    var tab by remember { mutableStateOf(0) } // 0 = Créer, 1 = Rejoindre
    var name by remember { mutableStateOf("") }
    var description by remember { mutableStateOf("") }
    var icon by remember { mutableStateOf("") }
    var inviteCode by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = p.glassSurface,
        shape = RoundedCornerShape(24.dp),
        tonalElevation = 6.dp,
        titleContentColor = p.textMain,
        title = { Text("Espaces", style = MaterialTheme.typography.titleMedium) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(p.bgElevated)
                        .padding(3.dp),
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    listOf("Créer un espace", "Rejoindre (code)").forEachIndexed { idx, label ->
                        val sel = tab == idx
                        Box(
                            modifier = Modifier
                                .weight(1f)
                                .clip(RoundedCornerShape(8.dp))
                                .background(if (sel) p.bgSidebar else Color.Transparent)
                                .clickable { tab = idx }
                                .padding(vertical = 7.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            Text(
                                text = label,
                                style = MaterialTheme.typography.labelSmall,
                                color = if (sel) p.textMain else p.textMuted,
                            )
                        }
                    }
                }

                if (tab == 0) {
                    OutlinedTextField(
                        value = name,
                        onValueChange = { name = it },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        shape = RoundedCornerShape(12.dp),
                        label = { Text("Nom de l'espace") },
                        placeholder = { Text("Équipe Infra") },
                    )
                    OutlinedTextField(
                        value = description,
                        onValueChange = { description = it },
                        modifier = Modifier.fillMaxWidth(),
                        maxLines = 2,
                        shape = RoundedCornerShape(12.dp),
                        label = { Text("Description (optionnel)") },
                    )
                    OutlinedTextField(
                        value = icon,
                        onValueChange = { icon = it.take(8) },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        shape = RoundedCornerShape(12.dp),
                        label = { Text("Emoji ou sigle court (optionnel)") },
                    )
                } else {
                    OutlinedTextField(
                        value = inviteCode,
                        onValueChange = { inviteCode = it },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        shape = RoundedCornerShape(12.dp),
                        label = { Text("Code d'invitation") },
                    )
                }
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    if (tab == 0) onCreateSpace(name, description, icon) else onJoinByInvite(inviteCode)
                },
                enabled = !isSaving && (if (tab == 0) name.isNotBlank() else inviteCode.isNotBlank()),
                colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
            ) {
                Text(if (tab == 0) "Créer" else "Rejoindre")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Annuler", color = p.textMuted) }
        },
    )
}

@Composable
fun SpaceSettingsDialog(
    space: SpaceDto,
    currentUser: UserProfile,
    members: List<SpaceMemberDto>,
    isSaving: Boolean,
    feedback: String?,
    imageLoader: ImageLoader,
    resolveUrl: (String) -> String,
    onPickSpaceAvatar: () -> Unit,
    onDeleteSpaceAvatar: () -> Unit,
    onSaveSpace: (name: String, description: String, icon: String) -> Unit,
    onAddMember: (username: String, role: String) -> Unit,
    onChangeMemberRole: (userId: Int, role: String) -> Unit,
    onRemoveMember: (userId: Int) -> Unit,
    onDeleteSpace: () -> Unit,
    onDismiss: () -> Unit,
) {
    val p = ConversationsTheme.palette
    val context = LocalContext.current
    val canManage = space.myRole == "owner" || space.myRole == "admin" || currentUser.role == "admin"

    var name by remember(space.id, space.name) { mutableStateOf(space.name) }
    var description by remember(space.id, space.description) { mutableStateOf(space.description) }
    var icon by remember(space.id, space.icon) { mutableStateOf(space.icon) }
    var newMemberUsername by remember { mutableStateOf("") }
    var confirmDelete by remember { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = p.glassSurface,
        shape = RoundedCornerShape(24.dp),
        tonalElevation = 6.dp,
        titleContentColor = p.textMain,
        title = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(AppIcons.Settings, contentDescription = null, tint = p.accent, modifier = Modifier.size(18.dp))
                Text("Espace : ${space.name}", style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(max = 460.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                if (!feedback.isNullOrBlank()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(p.accentSoft)
                            .border(1.dp, p.accent.copy(alpha = 0.4f), RoundedCornerShape(10.dp))
                            .padding(9.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Icon(AppIcons.CheckCircle, contentDescription = null, tint = p.accent, modifier = Modifier.size(15.dp))
                        Text(feedback, style = MaterialTheme.typography.bodySmall, color = p.textMain)
                    }
                }

                // Image d'espace WebP
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(54.dp)
                            .clip(RoundedCornerShape(14.dp))
                            .background(p.accent)
                            .border(1.dp, p.border, RoundedCornerShape(14.dp)),
                        contentAlignment = Alignment.Center,
                    ) {
                        if (space.avatarUrl.isNotBlank()) {
                            AsyncImage(
                                model = ImageRequest.Builder(context).data(resolveUrl(space.avatarUrl)).crossfade(true).build(),
                                imageLoader = imageLoader,
                                contentDescription = space.name,
                                contentScale = ContentScale.Crop,
                                modifier = Modifier.fillMaxSize(),
                            )
                        } else {
                            Text(
                                text = space.icon.trim().ifEmpty { space.name.take(2).uppercase() },
                                style = MaterialTheme.typography.titleMedium,
                                color = p.onAccent,
                            )
                        }
                    }

                    if (canManage) {
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            OutlinedButton(
                                onClick = onPickSpaceAvatar,
                                enabled = !isSaving,
                                shape = RoundedCornerShape(10.dp),
                            ) {
                                Icon(AppIcons.ImageGallery, contentDescription = null, modifier = Modifier.size(14.dp))
                                Spacer(modifier = Modifier.width(6.dp))
                                Text("Image", style = MaterialTheme.typography.labelMedium)
                            }
                            if (space.avatarUrl.isNotBlank()) {
                                IconButton(onClick = onDeleteSpaceAvatar, enabled = !isSaving) {
                                    Icon(AppIcons.Trash, contentDescription = "Supprimer l'image", tint = p.danger, modifier = Modifier.size(16.dp))
                                }
                            }
                        }
                    } else {
                        Column {
                            Text(space.name, style = MaterialTheme.typography.titleSmall, color = p.textMain)
                            if (space.description.isNotBlank()) {
                                Text(space.description, style = MaterialTheme.typography.bodySmall, color = p.textMuted)
                            }
                        }
                    }
                }

                if (canManage) {
                    OutlinedTextField(
                        value = name,
                        onValueChange = { name = it },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        shape = RoundedCornerShape(12.dp),
                        label = { Text("Nom de l'espace") },
                    )
                    OutlinedTextField(
                        value = description,
                        onValueChange = { description = it },
                        modifier = Modifier.fillMaxWidth(),
                        maxLines = 2,
                        shape = RoundedCornerShape(12.dp),
                        label = { Text("Description") },
                    )
                    OutlinedTextField(
                        value = icon,
                        onValueChange = { icon = it.take(8) },
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true,
                        shape = RoundedCornerShape(12.dp),
                        label = { Text("Emoji ou sigle") },
                    )
                    Button(
                        onClick = { onSaveSpace(name, description, icon) },
                        enabled = !isSaving && name.isNotBlank(),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
                    ) {
                        Text("Enregistrer les modifications")
                    }
                }

                // Membres
                HorizontalDivider(color = p.border)
                Text("Membres (${members.size})", style = MaterialTheme.typography.labelMedium, color = p.textMuted)

                if (canManage) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        OutlinedTextField(
                            value = newMemberUsername,
                            onValueChange = { newMemberUsername = it },
                            modifier = Modifier.weight(1f),
                            singleLine = true,
                            shape = RoundedCornerShape(10.dp),
                            placeholder = { Text("Ajouter @utilisateur") },
                        )
                        Button(
                            onClick = {
                                onAddMember(newMemberUsername, "member")
                                newMemberUsername = ""
                            },
                            enabled = !isSaving && newMemberUsername.isNotBlank(),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
                        ) {
                            Icon(AppIcons.Plus, contentDescription = "Ajouter", modifier = Modifier.size(16.dp))
                        }
                    }
                }

                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    members.forEach { m ->
                        val isSelf = m.id == currentUser.id
                        val nextRole = if (m.spaceRole == "admin") "member" else "admin"
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(10.dp))
                                .background(p.bgInput)
                                .border(1.dp, p.border, RoundedCornerShape(10.dp))
                                .padding(horizontal = 10.dp, vertical = 7.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = if (isSelf) "${m.label} (moi)" else m.label,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = p.textMain,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Text(
                                    text = "@${m.username} • ${m.spaceRole}",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = p.textMuted,
                                )
                            }
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                if (canManage && !isSelf && m.spaceRole != "owner") {
                                    Text(
                                        text = if (m.spaceRole == "admin") "Membre" else "Admin",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = p.accent,
                                        modifier = Modifier
                                            .clip(RoundedCornerShape(6.dp))
                                            .background(p.accentSoft)
                                            .clickable(enabled = !isSaving) { onChangeMemberRole(m.id, nextRole) }
                                            .padding(horizontal = 6.dp, vertical = 3.dp),
                                    )
                                }
                                if ((canManage && !isSelf && m.spaceRole != "owner") || (isSelf && space.id != 1)) {
                                    IconButton(
                                        onClick = { onRemoveMember(m.id) },
                                        enabled = !isSaving,
                                        modifier = Modifier.size(26.dp),
                                    ) {
                                        Icon(AppIcons.Close, contentDescription = "Retirer", tint = p.danger, modifier = Modifier.size(14.dp))
                                    }
                                }
                            }
                        }
                    }
                }

                // Suppression d'espace (hors Principal)
                if (canManage && space.id != 1) {
                    HorizontalDivider(color = p.border)
                    if (!confirmDelete) {
                        OutlinedButton(
                            onClick = { confirmDelete = true },
                            enabled = !isSaving,
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(10.dp),
                        ) {
                            Icon(AppIcons.Trash, contentDescription = null, tint = p.danger, modifier = Modifier.size(15.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Supprimer cet espace", color = p.danger)
                        }
                    } else {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            OutlinedButton(
                                onClick = { confirmDelete = false },
                                modifier = Modifier.weight(1f),
                            ) { Text("Annuler") }
                            Button(
                                onClick = onDeleteSpace,
                                enabled = !isSaving,
                                modifier = Modifier.weight(1f),
                                colors = ButtonDefaults.buttonColors(containerColor = p.danger, contentColor = Color.White),
                            ) { Text("Confirmer") }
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
