package fr.borismallach.conversations.ui.auth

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
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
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
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import fr.borismallach.conversations.BuildConfig
import fr.borismallach.conversations.ui.icons.AppIcons
import fr.borismallach.conversations.ui.theme.ConversationsTheme
import fr.borismallach.conversations.ui.theme.conversationsScreenBackground
import fr.borismallach.conversations.ui.theme.glassSurface

@Composable
fun AuthCardScaffold(
    darkTheme: Boolean,
    onToggleTheme: () -> Unit,
    content: @Composable () -> Unit,
) {
    val p = ConversationsTheme.palette
    Surface(
        modifier = Modifier.fillMaxSize().conversationsScreenBackground(p),
        color = Color.Transparent,
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .systemBarsPadding()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(30.dp)
                            .clip(RoundedCornerShape(9.dp))
                            .background(p.accent),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(
                            AppIcons.Shield,
                            contentDescription = null,
                            tint = p.onAccent,
                            modifier = Modifier.size(16.dp),
                        )
                    }
                    Text(
                        text = "conversations",
                        style = MaterialTheme.typography.titleMedium,
                        color = p.textMain,
                    )
                    Text(
                        text = "v${BuildConfig.VERSION_NAME}",
                        style = MaterialTheme.typography.labelSmall,
                        fontFamily = FontFamily.Monospace,
                        color = p.textMuted,
                    )
                }

                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .background(p.bgElevated)
                        .border(1.dp, p.border, RoundedCornerShape(10.dp))
                        .clickable(onClick = onToggleTheme)
                        .padding(horizontal = 10.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Icon(
                        AppIcons.ThemeHalf,
                        contentDescription = "Changer de thème",
                        tint = p.textMain,
                        modifier = Modifier.size(14.dp),
                    )
                    Text(
                        text = if (darkTheme) "Sombre" else "Clair",
                        style = MaterialTheme.typography.labelMedium,
                        color = p.textMain,
                    )
                }
            }

            Spacer(modifier = Modifier.height(20.dp))

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .glassSurface(RoundedCornerShape(24.dp), p, elevated = true)
                    .padding(24.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                content()
            }

            Spacer(modifier = Modifier.height(20.dp))
        }
    }
}

@Composable
fun BootingScreen() {
    val p = ConversationsTheme.palette
    Surface(
        modifier = Modifier.fillMaxSize().conversationsScreenBackground(p),
        color = Color.Transparent,
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .systemBarsPadding(),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Box(
                modifier = Modifier
                    .size(48.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(p.accent),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    AppIcons.Shield,
                    contentDescription = null,
                    tint = p.onAccent,
                    modifier = Modifier.size(24.dp),
                )
            }
            Spacer(modifier = Modifier.height(16.dp))
            CircularProgressIndicator(
                modifier = Modifier.size(24.dp),
                color = p.accent,
                strokeWidth = 2.dp,
            )
            Spacer(modifier = Modifier.height(10.dp))
            Text(
                text = "Vérification de la session...",
                style = MaterialTheme.typography.bodySmall,
                color = p.textMuted,
            )
        }
    }
}

@Composable
fun ServerSelectScreen(
    state: AuthUiState,
    onToggleTheme: () -> Unit,
    onServerInputChange: (String) -> Unit,
    onSubmitServer: (String) -> Unit,
    onForgetServer: (String) -> Unit,
) {
    val p = ConversationsTheme.palette
    AuthCardScaffold(darkTheme = state.darkTheme, onToggleTheme = onToggleTheme) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(p.bgElevated)
                    .border(1.dp, p.border, RoundedCornerShape(10.dp)),
                contentAlignment = Alignment.Center,
            ) {
                Icon(AppIcons.Server, contentDescription = null, tint = p.accent, modifier = Modifier.size(18.dp))
            }
            Column {
                Text("Serveur Conversations", style = MaterialTheme.typography.titleMedium, color = p.textMain)
                Text("Connecte-toi à ton instance auto-hébergée (HTTPS)", style = MaterialTheme.typography.bodySmall, color = p.textMuted)
            }
        }

        FeedbackBanners(errorMessage = state.errorMessage, infoMessage = state.infoMessage)

        OutlinedTextField(
            value = state.serverInput,
            onValueChange = onServerInputChange,
            modifier = Modifier.fillMaxWidth(),
            enabled = !state.isLoading,
            singleLine = true,
            shape = RoundedCornerShape(12.dp),
            label = { Text("Adresse du serveur") },
            placeholder = { Text("chat.exemple.fr") },
            leadingIcon = {
                Icon(AppIcons.Globe, contentDescription = null, tint = p.textMuted, modifier = Modifier.size(18.dp))
            },
            keyboardOptions = KeyboardOptions(
                keyboardType = KeyboardType.Uri,
                imeAction = ImeAction.Go,
                capitalization = KeyboardCapitalization.None,
            ),
            keyboardActions = KeyboardActions(onGo = { onSubmitServer(state.serverInput) }),
            colors = conversationsTextFieldColors(),
        )

        PrimaryActionButton(
            text = "Continuer",
            loading = state.isLoading,
            onClick = { onSubmitServer(state.serverInput) },
        )

        if (state.savedServers.isNotEmpty()) {
            HorizontalDivider(color = p.border)
            Text(
                text = "Instances récentes",
                style = MaterialTheme.typography.labelMedium,
                color = p.textMuted,
            )
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                state.savedServers.forEach { url ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(p.bgElevated)
                            .border(1.dp, p.border, RoundedCornerShape(12.dp))
                            .clickable(enabled = !state.isLoading) { onSubmitServer(url) }
                            .padding(start = 12.dp, end = 4.dp, top = 6.dp, bottom = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Row(
                            modifier = Modifier.weight(1f),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Icon(AppIcons.Server, contentDescription = null, tint = p.textMuted, modifier = Modifier.size(16.dp))
                            Text(
                                text = url.removePrefix("https://"),
                                style = MaterialTheme.typography.bodySmall,
                                color = p.textMain,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        IconButton(
                            onClick = { onForgetServer(url) },
                            enabled = !state.isLoading,
                            modifier = Modifier.size(32.dp),
                        ) {
                            Icon(
                                AppIcons.Close,
                                contentDescription = "Oublier $url",
                                tint = p.textMuted,
                                modifier = Modifier.size(14.dp),
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun AuthCredentialsScreen(
    state: AuthUiState,
    onToggleTheme: () -> Unit,
    onChangeServer: () -> Unit,
    onSelectTab: (AuthTab) -> Unit,
    onUsernameChange: (String) -> Unit,
    onPasswordChange: (String) -> Unit,
    onInviteCodeChange: (String) -> Unit,
    onSubmitLogin: () -> Unit,
    onSubmitRegister: () -> Unit,
    onStartOidc: () -> Unit,
) {
    val p = ConversationsTheme.palette
    var passwordVisible by remember { mutableStateOf(false) }

    AuthCardScaffold(darkTheme = state.darkTheme, onToggleTheme = onToggleTheme) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(10.dp))
                .background(p.bgElevated)
                .border(1.dp, p.border, RoundedCornerShape(10.dp))
                .padding(horizontal = 10.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(
                modifier = Modifier.weight(1f),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Icon(AppIcons.Server, contentDescription = null, tint = p.accent, modifier = Modifier.size(15.dp))
                Text(
                    text = state.activeServerUrl.removePrefix("https://"),
                    style = MaterialTheme.typography.bodySmall,
                    color = p.textMain,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Text(
                text = "Changer",
                style = MaterialTheme.typography.labelMedium,
                color = p.accent,
                modifier = Modifier
                    .clickable(enabled = !state.isLoading, onClick = onChangeServer)
                    .padding(horizontal = 6.dp, vertical = 2.dp),
            )
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(p.bgElevated)
                .border(1.dp, p.border, RoundedCornerShape(12.dp))
                .padding(4.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            TabPill(
                label = "Connexion",
                selected = state.authTab == AuthTab.LOGIN,
                modifier = Modifier.weight(1f),
                onClick = { onSelectTab(AuthTab.LOGIN) },
            )
            TabPill(
                label = if (state.needsSetup) "Créer admin" else "Inscription",
                selected = state.authTab == AuthTab.REGISTER,
                modifier = Modifier.weight(1f),
                onClick = { onSelectTab(AuthTab.REGISTER) },
            )
        }

        FeedbackBanners(errorMessage = state.errorMessage, infoMessage = state.infoMessage)

        OutlinedTextField(
            value = state.username,
            onValueChange = onUsernameChange,
            modifier = Modifier.fillMaxWidth(),
            enabled = !state.isLoading,
            singleLine = true,
            shape = RoundedCornerShape(12.dp),
            label = { Text("Nom d'utilisateur") },
            leadingIcon = {
                Icon(AppIcons.User, contentDescription = null, tint = p.textMuted, modifier = Modifier.size(18.dp))
            },
            keyboardOptions = KeyboardOptions(
                keyboardType = KeyboardType.Text,
                imeAction = ImeAction.Next,
                capitalization = KeyboardCapitalization.None,
            ),
            colors = conversationsTextFieldColors(),
        )

        OutlinedTextField(
            value = state.password,
            onValueChange = onPasswordChange,
            modifier = Modifier.fillMaxWidth(),
            enabled = !state.isLoading,
            singleLine = true,
            shape = RoundedCornerShape(12.dp),
            label = { Text("Mot de passe") },
            leadingIcon = {
                Icon(AppIcons.Lock, contentDescription = null, tint = p.textMuted, modifier = Modifier.size(18.dp))
            },
            trailingIcon = {
                IconButton(onClick = { passwordVisible = !passwordVisible }) {
                    Icon(
                        if (passwordVisible) AppIcons.EyeOff else AppIcons.Eye,
                        contentDescription = if (passwordVisible) "Masquer le mot de passe" else "Afficher le mot de passe",
                        tint = p.textMuted,
                        modifier = Modifier.size(18.dp),
                    )
                }
            },
            visualTransformation = if (passwordVisible) VisualTransformation.None else PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(
                keyboardType = KeyboardType.Password,
                imeAction = if (state.authTab == AuthTab.REGISTER && !state.needsSetup) ImeAction.Next else ImeAction.Done,
            ),
            keyboardActions = KeyboardActions(
                onDone = {
                    if (state.authTab == AuthTab.LOGIN) onSubmitLogin() else onSubmitRegister()
                },
            ),
            colors = conversationsTextFieldColors(),
        )

        if (state.authTab == AuthTab.REGISTER && !state.needsSetup) {
            OutlinedTextField(
                value = state.inviteCode,
                onValueChange = onInviteCodeChange,
                modifier = Modifier.fillMaxWidth(),
                enabled = !state.isLoading,
                singleLine = true,
                shape = RoundedCornerShape(12.dp),
                label = { Text("Code d'invitation") },
                leadingIcon = {
                    Icon(AppIcons.Key, contentDescription = null, tint = p.textMuted, modifier = Modifier.size(18.dp))
                },
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.Ascii,
                    imeAction = ImeAction.Done,
                    capitalization = KeyboardCapitalization.None,
                ),
                keyboardActions = KeyboardActions(onDone = { onSubmitRegister() }),
                colors = conversationsTextFieldColors(),
            )
        }

        PrimaryActionButton(
            text = when {
                state.authTab == AuthTab.LOGIN -> "Se connecter"
                state.needsSetup -> "Initialiser le compte admin"
                else -> "Créer le compte"
            },
            loading = state.isLoading,
            onClick = {
                if (state.authTab == AuthTab.LOGIN) onSubmitLogin() else onSubmitRegister()
            },
        )

        if (state.oidcEnabled && state.authTab == AuthTab.LOGIN) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                HorizontalDivider(modifier = Modifier.weight(1f), color = p.border)
                Text("ou", style = MaterialTheme.typography.labelSmall, color = p.textMuted)
                HorizontalDivider(modifier = Modifier.weight(1f), color = p.border)
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(46.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(p.bgElevated)
                    .border(1.dp, p.border, RoundedCornerShape(12.dp))
                    .clickable(enabled = !state.isLoading, onClick = onStartOidc)
                    .padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.Center,
            ) {
                Icon(AppIcons.ExternalLink, contentDescription = null, tint = p.textMain, modifier = Modifier.size(16.dp))
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = "Continuer avec ${state.oidcProviderName}",
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = FontWeight.SemiBold,
                    color = p.textMain,
                )
            }
        }
    }
}

@Composable
fun TwoFactorScreen(
    state: AuthUiState,
    onToggleTheme: () -> Unit,
    onCodeChange: (String) -> Unit,
    onToggleBackupMode: () -> Unit,
    onSubmit: () -> Unit,
    onCancel: () -> Unit,
) {
    val p = ConversationsTheme.palette
    AuthCardScaffold(darkTheme = state.darkTheme, onToggleTheme = onToggleTheme) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(p.bgElevated)
                    .border(1.dp, p.border, RoundedCornerShape(10.dp)),
                contentAlignment = Alignment.Center,
            ) {
                Icon(AppIcons.Shield, contentDescription = null, tint = p.accent, modifier = Modifier.size(18.dp))
            }
            Column {
                Text("Double authentification", style = MaterialTheme.typography.titleMedium, color = p.textMain)
                Text("Compte : @${state.username}", style = MaterialTheme.typography.bodySmall, color = p.textMuted)
            }
        }

        Text(
            text = if (state.useBackupCode) {
                "Saisis un de tes codes de secours à usage unique."
            } else {
                "Ouvre ton application d'authentification et saisis le code à 6 chiffres."
            },
            style = MaterialTheme.typography.bodySmall,
            color = p.textMuted,
        )

        FeedbackBanners(errorMessage = state.errorMessage, infoMessage = state.infoMessage)

        OutlinedTextField(
            value = state.totpCode,
            onValueChange = onCodeChange,
            modifier = Modifier.fillMaxWidth(),
            enabled = !state.isLoading,
            singleLine = true,
            shape = RoundedCornerShape(12.dp),
            label = { Text(if (state.useBackupCode) "Code de secours" else "Code TOTP (6 chiffres)") },
            leadingIcon = {
                Icon(AppIcons.Key, contentDescription = null, tint = p.textMuted, modifier = Modifier.size(18.dp))
            },
            keyboardOptions = KeyboardOptions(
                keyboardType = if (state.useBackupCode) KeyboardType.Ascii else KeyboardType.Number,
                imeAction = ImeAction.Done,
                capitalization = KeyboardCapitalization.None,
            ),
            keyboardActions = KeyboardActions(onDone = { onSubmit() }),
            colors = conversationsTextFieldColors(),
        )

        PrimaryActionButton(
            text = "Vérifier",
            loading = state.isLoading,
            onClick = onSubmit,
        )

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onCancel, enabled = !state.isLoading) {
                Icon(AppIcons.ArrowLeft, contentDescription = null, tint = p.textMuted, modifier = Modifier.size(14.dp))
                Spacer(modifier = Modifier.width(6.dp))
                Text("Retour", color = p.textMuted, style = MaterialTheme.typography.labelMedium)
            }
            TextButton(onClick = onToggleBackupMode, enabled = !state.isLoading) {
                Text(
                    text = if (state.useBackupCode) "Utiliser un code TOTP" else "Code de secours",
                    color = p.accent,
                    style = MaterialTheme.typography.labelMedium,
                )
            }
        }
    }
}

@Composable
private fun TabPill(
    label: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    val p = ConversationsTheme.palette
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(9.dp))
            .background(if (selected) p.bgSidebar else Color.Transparent)
            .border(
                width = if (selected) 1.dp else 0.dp,
                color = if (selected) p.border else Color.Transparent,
                shape = RoundedCornerShape(9.dp),
            )
            .clickable(onClick = onClick)
            .padding(vertical = 8.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
            color = if (selected) p.textMain else p.textMuted,
        )
    }
}

@Composable
private fun FeedbackBanners(
    errorMessage: String?,
    infoMessage: String?,
) {
    val p = ConversationsTheme.palette
    if (!errorMessage.isNullOrBlank()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(p.dangerSoft)
                .border(1.dp, p.danger.copy(alpha = 0.4f), RoundedCornerShape(12.dp))
                .padding(10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Icon(AppIcons.AlertCircle, contentDescription = null, tint = p.danger, modifier = Modifier.size(16.dp))
            Text(errorMessage, style = MaterialTheme.typography.bodySmall, color = p.danger)
        }
    }
    if (!infoMessage.isNullOrBlank()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(p.accentSoft)
                .border(1.dp, p.accent.copy(alpha = 0.35f), RoundedCornerShape(12.dp))
                .padding(10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Icon(AppIcons.CheckCircle, contentDescription = null, tint = p.accent, modifier = Modifier.size(16.dp))
            Text(infoMessage, style = MaterialTheme.typography.bodySmall, color = p.textMain)
        }
    }
}

@Composable
private fun PrimaryActionButton(
    text: String,
    loading: Boolean,
    onClick: () -> Unit,
) {
    val p = ConversationsTheme.palette
    Button(
        onClick = onClick,
        enabled = !loading,
        modifier = Modifier
            .fillMaxWidth()
            .height(46.dp),
        shape = RoundedCornerShape(12.dp),
        colors = ButtonDefaults.buttonColors(
            containerColor = p.accent,
            contentColor = p.onAccent,
            disabledContainerColor = p.accent.copy(alpha = 0.55f),
            disabledContentColor = p.onAccent.copy(alpha = 0.85f),
        ),
    ) {
        if (loading) {
            CircularProgressIndicator(
                modifier = Modifier.size(18.dp),
                color = p.onAccent,
                strokeWidth = 2.dp,
            )
        } else {
            Text(text, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold)
            Spacer(modifier = Modifier.width(6.dp))
            Icon(AppIcons.ArrowRight, contentDescription = null, modifier = Modifier.size(15.dp))
        }
    }
}

@Composable
private fun conversationsTextFieldColors() = OutlinedTextFieldDefaults.colors(
    focusedBorderColor = ConversationsTheme.palette.accent,
    unfocusedBorderColor = ConversationsTheme.palette.border,
    disabledBorderColor = ConversationsTheme.palette.border.copy(alpha = 0.6f),
    focusedContainerColor = ConversationsTheme.palette.bgInput,
    unfocusedContainerColor = ConversationsTheme.palette.bgInput,
    disabledContainerColor = ConversationsTheme.palette.bgInput.copy(alpha = 0.6f),
    focusedTextColor = ConversationsTheme.palette.textMain,
    unfocusedTextColor = ConversationsTheme.palette.textMain,
    focusedLabelColor = ConversationsTheme.palette.accent,
    unfocusedLabelColor = ConversationsTheme.palette.textMuted,
    focusedPlaceholderColor = ConversationsTheme.palette.textMuted,
    unfocusedPlaceholderColor = ConversationsTheme.palette.textMuted,
    cursorColor = ConversationsTheme.palette.accent,
)
