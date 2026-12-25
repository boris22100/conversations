package fr.borismallach.conversations.ui.auth

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import fr.borismallach.conversations.ui.icons.AppIcons
import fr.borismallach.conversations.ui.theme.ConversationsTheme
import fr.borismallach.conversations.ui.theme.conversationsScreenBackground

/**
 * A5 : écran de verrouillage affiché tant que l'utilisateur ne s'est pas
 * authentifié (biométrie ou verrou d'écran de l'appareil). Aucune donnée de
 * messagerie n'est composée sous cet écran.
 */
@Composable
fun BiometricLockScreen(
    darkTheme: Boolean,
    hintMessage: String? = null,
    onUnlockRequest: () -> Unit,
) {
    val p = ConversationsTheme.palette
    Column(
        modifier = Modifier
            .fillMaxSize()
            .conversationsScreenBackground(p)
            .padding(24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Icon(
            imageVector = AppIcons.Lock,
            contentDescription = null,
            tint = p.accent,
            modifier = Modifier.size(48.dp),
        )
        Spacer(Modifier.height(16.dp))
        Text(
            "Conversations est verrouillé",
            style = MaterialTheme.typography.titleMedium,
            color = p.textMain,
            textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(8.dp))
        Text(
            hintMessage ?: "Authentifiez-vous pour accéder à vos messages.",
            style = MaterialTheme.typography.bodyMedium,
            color = p.textMuted,
            textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(24.dp))
        Button(onClick = onUnlockRequest) {
            Text("Déverrouiller")
        }
    }
}
