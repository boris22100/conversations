package fr.borismallach.conversations.ui.chat

import android.content.Intent
import android.os.Build
import android.provider.Settings
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import fr.borismallach.conversations.push.DistributorOption
import fr.borismallach.conversations.push.UnifiedPushUiStatus
import fr.borismallach.conversations.ui.icons.AppIcons
import fr.borismallach.conversations.ui.theme.ConversationsTheme

@Composable
fun NotificationSettingsDialog(
    hasPermission: Boolean,
    distributors: List<DistributorOption>,
    pushStatus: UnifiedPushUiStatus,
    onRequestPermission: () -> Unit,
    onEnableDistributor: (String) -> Unit,
    onDisablePush: () -> Unit,
    onToggleDiscreet: (Boolean) -> Unit,
    onTestLocalNotification: () -> Unit,
    onDismiss: () -> Unit,
) {
    val p = ConversationsTheme.palette
    val context = LocalContext.current
    var selectedPkg by remember(distributors, pushStatus.distributorPackage) {
        mutableStateOf(
            pushStatus.distributorPackage
                ?.takeIf { pkg -> distributors.any { it.packageName == pkg } }
                ?: distributors.firstOrNull()?.packageName,
        )
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = p.glassSurface,
        shape = RoundedCornerShape(24.dp),
        tonalElevation = 6.dp,
        titleContentColor = p.textMain,
        title = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(AppIcons.Bell, contentDescription = null, tint = p.accent, modifier = Modifier.size(18.dp))
                Text("Notifications (UnifiedPush)", style = MaterialTheme.typography.titleMedium)
            }
        },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(max = 440.dp)
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                // 1. Permission Android 13+ POST_NOTIFICATIONS
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(if (hasPermission) p.bgInput else p.dangerSoft)
                        .border(1.dp, if (hasPermission) p.border else p.danger.copy(alpha = 0.45f), RoundedCornerShape(12.dp))
                        .padding(10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = if (hasPermission) "Autorisation Android accordée" else "Autorisation requise",
                            style = MaterialTheme.typography.titleSmall,
                            color = if (hasPermission) p.textMain else p.danger,
                        )
                        Text(
                            text = if (hasPermission) "Canaux : Messages & Mentions" else "Autorise les notifications pour recevoir les alertes.",
                            style = MaterialTheme.typography.labelSmall,
                            color = p.textMuted,
                        )
                    }
                    if (!hasPermission) {
                        Button(
                            onClick = onRequestPermission,
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
                        ) {
                            Text("Autoriser", style = MaterialTheme.typography.labelSmall)
                        }
                    } else {
                        Icon(AppIcons.CheckCircle, contentDescription = null, tint = p.online, modifier = Modifier.size(18.dp))
                    }
                }

                // Messages de statut / erreur UnifiedPush
                if (!pushStatus.errorMessage.isNullOrBlank()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(p.dangerSoft)
                            .border(1.dp, p.danger.copy(alpha = 0.4f), RoundedCornerShape(10.dp))
                            .padding(9.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Icon(AppIcons.AlertCircle, contentDescription = null, tint = p.danger, modifier = Modifier.size(15.dp))
                        Text(pushStatus.errorMessage, style = MaterialTheme.typography.bodySmall, color = p.danger)
                    }
                } else if (!pushStatus.statusMessage.isNullOrBlank()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(p.accentSoft)
                            .border(1.dp, p.accent.copy(alpha = 0.35f), RoundedCornerShape(10.dp))
                            .padding(9.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Icon(AppIcons.CheckCircle, contentDescription = null, tint = p.accent, modifier = Modifier.size(15.dp))
                        Text(pushStatus.statusMessage, style = MaterialTheme.typography.bodySmall, color = p.textMain)
                    }
                }

                // 2. Sélection du distributeur UnifiedPush
                Text("Distributeur UnifiedPush", style = MaterialTheme.typography.labelMedium, color = p.textMuted)
                if (distributors.isEmpty()) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(p.bgInput)
                            .border(1.dp, p.border, RoundedCornerShape(12.dp))
                            .padding(12.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        Text(
                            text = "Aucun distributeur UnifiedPush détecté.",
                            style = MaterialTheme.typography.titleSmall,
                            color = p.textMain,
                        )
                        Text(
                            text = "Installe une appli compatible (ex. ntfy, Sunup ou NextPush) puis reviens ici pour activer les push temps réel sans Google.",
                            style = MaterialTheme.typography.bodySmall,
                            color = p.textMuted,
                        )
                    }
                } else {
                    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        distributors.forEach { dist ->
                            val isSelected = selectedPkg == dist.packageName
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(10.dp))
                                    .background(if (isSelected) p.accentSoft else p.bgInput)
                                    .border(1.dp, if (isSelected) p.accent else p.border, RoundedCornerShape(10.dp))
                                    .clickable { selectedPkg = dist.packageName }
                                    .padding(horizontal = 8.dp, vertical = 4.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                RadioButton(
                                    selected = isSelected,
                                    onClick = { selectedPkg = dist.packageName },
                                )
                                Column(modifier = Modifier.weight(1f)) {
                                    Text(dist.label, style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold, color = p.textMain)
                                    Text(dist.packageName, style = MaterialTheme.typography.labelSmall, color = p.textMuted, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                }
                            }
                        }
                    }

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Button(
                            onClick = { selectedPkg?.let(onEnableDistributor) },
                            enabled = !pushStatus.isSyncing && selectedPkg != null,
                            modifier = Modifier.weight(1f),
                            shape = RoundedCornerShape(10.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = p.onAccent),
                        ) {
                            if (pushStatus.isSyncing) {
                                CircularProgressIndicator(modifier = Modifier.size(15.dp), color = p.onAccent, strokeWidth = 2.dp)
                            } else {
                                Text(if (pushStatus.isActive) "Renouveler" else "Activer")
                            }
                        }
                        if (pushStatus.isActive || pushStatus.endpoint.isNotBlank()) {
                            OutlinedButton(
                                onClick = onDisablePush,
                                enabled = !pushStatus.isSyncing,
                                shape = RoundedCornerShape(10.dp),
                            ) {
                                Text("Désactiver", color = p.danger)
                            }
                        }
                    }
                }

                // Endpoint actif
                if (pushStatus.endpoint.isNotBlank()) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(p.bgInput)
                            .border(1.dp, p.border, RoundedCornerShape(10.dp))
                            .padding(9.dp),
                        verticalArrangement = Arrangement.spacedBy(3.dp),
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Box(modifier = Modifier.size(7.dp).clip(CircleShape).background(p.online))
                            Text(
                                text = if (pushStatus.isEncrypted) "Chiffrement E2E RFC 8291 actif" else "Endpoint enregistré (non chiffré)",
                                style = MaterialTheme.typography.labelSmall,
                                color = if (pushStatus.isEncrypted) p.online else p.textMuted,
                            )
                        }
                        Text(
                            text = pushStatus.endpoint,
                            style = MaterialTheme.typography.labelSmall,
                            fontFamily = FontFamily.Monospace,
                            color = p.textMain,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }

                // 3. Option Notifications discrètes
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
                        Text("Notifications discrètes", style = MaterialTheme.typography.titleSmall, color = p.textMain)
                        Text(
                            "Masque l'expéditeur et l'aperçu du message (côté serveur et sur l'écran verrouillé).",
                            style = MaterialTheme.typography.labelSmall,
                            color = p.textMuted,
                        )
                    }
                    Switch(
                        checked = pushStatus.isDiscreet,
                        enabled = !pushStatus.isSyncing,
                        onCheckedChange = onToggleDiscreet,
                    )
                }

                HorizontalDivider(color = p.border)

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    OutlinedButton(
                        onClick = onTestLocalNotification,
                        enabled = hasPermission,
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(10.dp),
                    ) {
                        Text("Tester notif", style = MaterialTheme.typography.labelSmall)
                    }
                    OutlinedButton(
                        onClick = {
                            val intent = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).apply {
                                putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName)
                            }
                            runCatching { context.startActivity(intent) }
                        },
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(10.dp),
                    ) {
                        Text("Réglages OS", style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
        },
        confirmButton = {
            TextButton(onClick = onDismiss) { Text("Fermer", color = p.textMuted) }
        },
    )
}
