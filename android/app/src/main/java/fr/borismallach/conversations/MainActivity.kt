package fr.borismallach.conversations

import android.content.Intent
import android.graphics.Color as AndroidColor
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import fr.borismallach.conversations.data.storage.SecureTokenStore
import fr.borismallach.conversations.ui.icons.AppIcons
import fr.borismallach.conversations.ui.theme.ConversationsTheme

class MainActivity : ComponentActivity() {
    private var pendingOidcCode by mutableStateOf<String?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        handleOidcIntent(intent)
        val tokenStore = SecureTokenStore(applicationContext)

        setContent {
            var darkTheme by remember { mutableStateOf(tokenStore.darkTheme) }

            LaunchedEffect(darkTheme) {
                val barStyle = if (darkTheme) {
                    SystemBarStyle.dark(AndroidColor.TRANSPARENT)
                } else {
                    SystemBarStyle.light(AndroidColor.TRANSPARENT, AndroidColor.TRANSPARENT)
                }
                enableEdgeToEdge(statusBarStyle = barStyle, navigationBarStyle = barStyle)
            }

            ConversationsTheme(darkTheme = darkTheme) {
                DesignSystemPreviewShell(
                    darkTheme = darkTheme,
                    onToggleTheme = {
                        darkTheme = !darkTheme
                        tokenStore.darkTheme = darkTheme
                    },
                )
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleOidcIntent(intent)
    }

    private fun handleOidcIntent(intent: Intent?) {
        val uri = intent?.data ?: return
        if (uri.scheme == "conversations" && uri.host == "auth") {
            pendingOidcCode = uri.getQueryParameter("code")
        }
    }
}

@Composable
private fun DesignSystemPreviewShell(
    darkTheme: Boolean,
    onToggleTheme: () -> Unit,
) {
    val p = ConversationsTheme.palette
    Surface(
        modifier = Modifier.fillMaxSize(),
        color = p.bgMain,
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .systemBarsPadding()
                .padding(20.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(p.bgSidebar)
                    .border(1.dp, p.border, RoundedCornerShape(16.dp))
                    .padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(40.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .background(p.accent),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(AppIcons.Shield, contentDescription = null, tint = p.onAccent, modifier = Modifier.size(20.dp))
                    }
                    Column {
                        Text("Conversations", style = androidx.compose.material3.MaterialTheme.typography.titleMedium, color = p.textMain)
                        Text("v${BuildConfig.VERSION_NAME} • Android natif", style = androidx.compose.material3.MaterialTheme.typography.bodySmall, color = p.textMuted)
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    listOf(AppIcons.Lock, AppIcons.Bell, AppIcons.Video, AppIcons.Mic, AppIcons.Poll, AppIcons.Settings).forEach { icon ->
                        Box(
                            modifier = Modifier
                                .size(36.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(p.bgElevated)
                                .border(1.dp, p.border, RoundedCornerShape(10.dp)),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(icon, contentDescription = null, tint = p.textMain, modifier = Modifier.size(18.dp))
                        }
                    }
                }

                Spacer(modifier = Modifier.height(4.dp))

                Button(
                    onClick = onToggleTheme,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = p.accent,
                        contentColor = p.onAccent,
                    ),
                ) {
                    Icon(AppIcons.ThemeHalf, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(modifier = Modifier.size(8.dp))
                    Text(if (darkTheme) "Thème : Sombre (passer en Clair)" else "Thème : Clair (passer en Sombre)")
                }
            }
        }
    }
}
