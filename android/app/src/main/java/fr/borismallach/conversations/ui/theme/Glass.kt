package fr.borismallach.conversations.ui.theme

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/**
 * Effet « verre » : surface translucide en dégradé vertical (reflet en haut),
 * liseré lumineux 1 dp et ombre douce. Contrairement à un vrai flou (Modifier.blur),
 * cette approche n'a aucun coût GPU supplémentaire et reste fluide dans les listes.
 */
fun Modifier.glassSurface(
    shape: Shape,
    palette: ConversationsPalette,
    elevated: Boolean = false,
    shadowElevation: Dp = if (elevated) 12.dp else 4.dp,
): Modifier {
    val brush = Brush.verticalGradient(listOf(palette.glassSheen, palette.glassSurface))
    return this
        .shadow(shadowElevation, shape, clip = false, ambientColor = Color.Black, spotColor = Color.Black)
        .clip(shape)
        .background(brush)
        .border(1.dp, palette.glassBorder, shape)
}

/** Variante « carte flottante » pour dialogues et panneaux proéminents. */
fun Modifier.glassCard(
    shape: Shape,
    palette: ConversationsPalette,
): Modifier = glassSurface(shape, palette, elevated = true)

/** Dégradé de fond d'écran discret, en remplacement du fond plat bgMain. */
fun Modifier.conversationsScreenBackground(palette: ConversationsPalette): Modifier =
    background(Brush.verticalGradient(listOf(palette.scrimTop, palette.scrimBottom)))
