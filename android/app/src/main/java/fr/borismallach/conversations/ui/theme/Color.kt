package fr.borismallach.conversations.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.ui.graphics.Color

@Immutable
data class ConversationsPalette(
    val bgMain: Color,
    val bgSidebar: Color,
    val bgSurface: Color,
    val bgElevated: Color,
    val bgInput: Color,
    val border: Color,
    val textMain: Color,
    val textMuted: Color,
    val accent: Color,
    val onAccent: Color,
    val accentSoft: Color,
    val danger: Color,
    val dangerSoft: Color,
    val warning: Color,
    val online: Color,
    val away: Color,
    val busy: Color,
    val offline: Color,
)

val DarkConversationsPalette = ConversationsPalette(
    bgMain = Color(0xFF09090B),
    bgSidebar = Color(0xFF111114),
    bgSurface = Color(0xFF18181B),
    bgElevated = Color(0xFF222227),
    bgInput = Color(0xFF111114),
    border = Color(0xFF27272A),
    textMain = Color(0xFFF4F4F5),
    textMuted = Color(0xFFA1A1AA),
    accent = Color(0xFF4F46E5),
    onAccent = Color(0xFFFFFFFF),
    accentSoft = Color(0x2E6366F1),
    danger = Color(0xFFFB7185),
    dangerSoft = Color(0x33F43F5E),
    warning = Color(0xFFFBBF24),
    online = Color(0xFF10B981),
    away = Color(0xFFF59E0B),
    busy = Color(0xFFEF4444),
    offline = Color(0xFF71717A),
)

val LightConversationsPalette = ConversationsPalette(
    bgMain = Color(0xFFF3F6F9),
    bgSidebar = Color(0xFFFFFFFF),
    bgSurface = Color(0xFFFFFFFF),
    bgElevated = Color(0xFFEEF2F6),
    bgInput = Color(0xFFF8FAFC),
    border = Color(0xFFCBD5E1),
    textMain = Color(0xFF111827),
    textMuted = Color(0xFF475569),
    accent = Color(0xFF166534),
    onAccent = Color(0xFFFFFFFF),
    accentSoft = Color(0x2416A34A),
    danger = Color(0xFFE11D48),
    dangerSoft = Color(0x26E11D48),
    warning = Color(0xFFD97706),
    online = Color(0xFF10B981),
    away = Color(0xFFD97706),
    busy = Color(0xFFDC2626),
    offline = Color(0xFF94A3B8),
)
