package fr.borismallach.conversations.ui.chat

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.withStyle
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.abs

private val CODE_BLOCK_REGEX = Regex("```(?:[a-zA-Z0-9_+-]+\\n)?([\\s\\S]*?)```")
private val INLINE_TOKEN_REGEX = Regex(
    "(https?://[^\\s<]+)|`([^`\\n]+)`|\\*\\*([^\\n*]+?)\\*\\*|\\*([^\\n*]+?)\\*|(?<![a-zA-Z0-9._-])@([a-zA-Z0-9._-]{3,24})",
)
private val JITSI_URL_REGEX = Regex("https?://[^\\s<]*/conv-[^\\s<]+")
private val SQLITE_FMT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss")
private val TIME_ONLY_FMT = DateTimeFormatter.ofPattern("HH:mm")
private val DATE_TIME_FMT = DateTimeFormatter.ofPattern("dd/MM HH:mm")

fun extractJitsiUrl(content: String): String? =
    JITSI_URL_REGEX.find(content)?.value

fun formatMessageAnnotated(
    content: String,
    accentColor: Color,
    codeBgColor: Color,
    mentionBgColor: Color,
): AnnotatedString = buildAnnotatedString {
    var cursor = 0
    for (block in CODE_BLOCK_REGEX.findAll(content)) {
        if (block.range.first > cursor) {
            appendInlineMarkdown(
                text = content.substring(cursor, block.range.first),
                accentColor = accentColor,
                codeBgColor = codeBgColor,
                mentionBgColor = mentionBgColor,
            )
        }
        val codeText = block.groupValues[1].trim('\n')
        withStyle(SpanStyle(fontFamily = FontFamily.Monospace, background = codeBgColor)) {
            append(codeText)
        }
        cursor = block.range.last + 1
    }
    if (cursor < content.length) {
        appendInlineMarkdown(
            text = content.substring(cursor),
            accentColor = accentColor,
            codeBgColor = codeBgColor,
            mentionBgColor = mentionBgColor,
        )
    }
}

private fun AnnotatedString.Builder.appendInlineMarkdown(
    text: String,
    accentColor: Color,
    codeBgColor: Color,
    mentionBgColor: Color,
) {
    var idx = 0
    for (m in INLINE_TOKEN_REGEX.findAll(text)) {
        if (m.range.first > idx) {
            append(text.substring(idx, m.range.first))
        }
        when {
            m.groups[1] != null -> {
                val url = m.groupValues[1]
                withLink(
                    LinkAnnotation.Url(
                        url = url,
                        styles = TextLinkStyles(
                            style = SpanStyle(
                                color = accentColor,
                                textDecoration = TextDecoration.Underline,
                            ),
                        ),
                    ),
                ) {
                    append(url)
                }
            }
            m.groups[2] != null -> {
                withStyle(SpanStyle(fontFamily = FontFamily.Monospace, background = codeBgColor)) {
                    append(" ${m.groupValues[2]} ")
                }
            }
            m.groups[3] != null -> {
                withStyle(SpanStyle(fontWeight = FontWeight.Bold)) {
                    append(m.groupValues[3])
                }
            }
            m.groups[4] != null -> {
                withStyle(SpanStyle(fontStyle = FontStyle.Italic)) {
                    append(m.groupValues[4])
                }
            }
            m.groups[5] != null -> {
                withStyle(
                    SpanStyle(
                        color = accentColor,
                        fontWeight = FontWeight.SemiBold,
                        background = mentionBgColor,
                    ),
                ) {
                    append("@${m.groupValues[5]}")
                }
            }
        }
        idx = m.range.last + 1
    }
    if (idx < text.length) {
        append(text.substring(idx))
    }
}

fun formatTimestamp(rawUtc: String, zone: ZoneId = ZoneId.systemDefault()): String {
    val cleaned = rawUtc.trim()
    if (cleaned.isEmpty()) return ""
    return runCatching {
        val utcDt = LocalDateTime.parse(cleaned.replace("T", " ").take(19), SQLITE_FMT)
        val local = utcDt.atZone(ZoneOffset.UTC).withZoneSameInstant(zone)
        val today = LocalDate.now(zone)
        if (local.toLocalDate() == today) {
            local.format(TIME_ONLY_FMT)
        } else {
            local.format(DATE_TIME_FMT)
        }
    }.getOrElse { cleaned.take(16) }
}

fun formatBytes(size: Long): String = when {
    size < 1024L -> "$size o"
    size < 1024L * 1024L -> "${size / 1024} Ko"
    else -> String.format(Locale.getDefault(), "%.1f Mo", size / (1024.0 * 1024.0))
}

fun userInitials(name: String): String {
    val parts = name.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
    return when {
        parts.isEmpty() -> "?"
        parts.size == 1 -> parts[0].take(2).uppercase()
        else -> "${parts[0].first()}${parts[1].first()}".uppercase()
    }
}

private val AVATAR_COLORS = listOf(
    Color(0xFF4F46E5),
    Color(0xFF0891B2),
    Color(0xFF059669),
    Color(0xFFD97706),
    Color(0xFFDB2777),
    Color(0xFF7C3AED),
    Color(0xFF2563EB),
)

fun avatarColorFor(name: String): Color =
    AVATAR_COLORS[abs(name.hashCode()) % AVATAR_COLORS.size]
