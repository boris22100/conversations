package fr.borismallach.conversations.ui.icons

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.unit.dp

object AppIcons {
    private fun strokeIcon(
        name: String,
        vararg strokePaths: String,
        fillPaths: List<String> = emptyList(),
    ): ImageVector = ImageVector.Builder(
        name = name,
        defaultWidth = 24.dp,
        defaultHeight = 24.dp,
        viewportWidth = 24f,
        viewportHeight = 24f,
    ).apply {
        strokePaths.forEach { d ->
            addPath(
                pathData = PathParser().parsePathString(d).toNodes(),
                fill = null,
                stroke = SolidColor(Color.Black),
                strokeLineWidth = 1.8f,
                strokeLineCap = StrokeCap.Round,
                strokeLineJoin = StrokeJoin.Round,
            )
        }
        fillPaths.forEach { d ->
            addPath(
                pathData = PathParser().parsePathString(d).toNodes(),
                fill = SolidColor(Color.Black),
                stroke = null,
            )
        }
    }.build()

    val Lock: ImageVector by lazy {
        strokeIcon(
            "Lock",
            "M6,11 H18 A2,2 0 0,1 20,13 V19 A2,2 0 0,1 18,21 H6 A2,2 0 0,1 4,19 V13 A2,2 0 0,1 6,11 Z",
            "M8,11 V7 A4,4 0 0,1 16,7 V11",
        )
    }

    val Bell: ImageVector by lazy {
        strokeIcon(
            "Bell",
            "M18,8 A6,6 0 0,0 6,8 C6,15 3,17 3,17 H21 C21,17 18,15 18,8",
            "M13.73,21 A2,2 0 0,1 10.27,21",
        )
    }

    val BellOff: ImageVector by lazy {
        strokeIcon(
            "BellOff",
            "M8.7,3 A6,6 0 0,1 18,8 A21.3,21.3 0 0,0 18.6,13",
            "M17,17 H3 C3,17 6,15 6,8 A4.67,4.67 0 0,1 6.3,6.3",
            "M10.3,21 A1.94,1.94 0 0,0 13.7,21",
            "M2,2 L22,22",
        )
    }

    val Video: ImageVector by lazy {
        strokeIcon(
            "Video",
            "M4,6 H14 A2,2 0 0,1 16,8 V16 A2,2 0 0,1 14,18 H4 A2,2 0 0,1 2,16 V8 A2,2 0 0,1 4,6 Z",
            "M16,10 L22,7 V17 L16,14 Z",
        )
    }

    val ImageGallery: ImageVector by lazy {
        strokeIcon(
            "ImageGallery",
            "M5,4 H19 A2,2 0 0,1 21,6 V18 A2,2 0 0,1 19,20 H5 A2,2 0 0,1 3,18 V6 A2,2 0 0,1 5,4 Z",
            "M7.5,10 A1.5,1.5 0 1,0 10.5,10 A1.5,1.5 0 1,0 7.5,10",
            "M21,16 L16,11 L10,17 L8,15 L3,20",
        )
    }

    val Paperclip: ImageVector by lazy {
        strokeIcon(
            "Paperclip",
            "M21.44,11.05 L12.25,20.24 A6,6 0 0,1 3.76,11.75 L12.95,2.56 A4,4 0 0,1 18.61,8.22 L9.41,17.41 A2,2 0 0,1 6.59,14.59 L15.07,6.1",
        )
    }

    val Smile: ImageVector by lazy {
        strokeIcon(
            "Smile",
            "M2,12 A10,10 0 1,0 22,12 A10,10 0 1,0 2,12",
            "M8,14 C9.5,16 14.5,16 16,14",
            "M9,9 H9.01",
            "M15,9 H15.01",
        )
    }

    val Mic: ImageVector by lazy {
        strokeIcon(
            "Mic",
            "M12,2 A3,3 0 0,1 15,5 V11 A3,3 0 0,1 9,11 V5 A3,3 0 0,1 12,2 Z",
            "M5,10 V12 A7,7 0 0,0 19,12 V10",
            "M12,19 V22",
        )
    }

    val Poll: ImageVector by lazy {
        strokeIcon(
            "Poll",
            "M4,20 H20",
            "M7,10 H8 A1,1 0 0,1 9,11 V16 A1,1 0 0,1 8,17 H7 A1,1 0 0,1 6,16 V11 A1,1 0 0,1 7,10 Z",
            "M12,5 H13 A1,1 0 0,1 14,6 V16 A1,1 0 0,1 13,17 H12 A1,1 0 0,1 11,16 V6 A1,1 0 0,1 12,5 Z",
            "M17,13 H18 A1,1 0 0,1 19,14 V16 A1,1 0 0,1 18,17 H17 A1,1 0 0,1 16,16 V14 A1,1 0 0,1 17,13 Z",
        )
    }

    val Pin: ImageVector by lazy {
        strokeIcon(
            "Pin",
            "M12,17 V22",
            "M9,10.76 A2,2 0 0,1 7.89,12.55 L6.11,13.45 A2,2 0 0,0 5,15.24 V16 H19 V15.24 A2,2 0 0,0 17.89,13.45 L16.11,12.55 A2,2 0 0,1 15,10.76 V7 A1,1 0 0,1 16,6 A2,2 0 0,0 16,2 H8 A2,2 0 0,0 8,6 A1,1 0 0,1 9,7 Z",
        )
    }

    val Reply: ImageVector by lazy {
        strokeIcon(
            "Reply",
            "M9,14 L4,9 L9,4",
            "M4,9 H14.5 A5.5,5.5 0 0,1 14.5,20 H11",
        )
    }

    val Edit: ImageVector by lazy {
        strokeIcon(
            "Edit",
            "M12,20 H21",
            "M16.5,3.5 A2.12,2.12 0 1,1 19.5,6.5 L7,19 L3,20 L4,16 Z",
        )
    }

    val Trash: ImageVector by lazy {
        strokeIcon(
            "Trash",
            "M3,6 H21",
            "M8,6 V4 H16 V6",
            "M19,6 L18,20 A2,2 0 0,1 16,22 H8 A2,2 0 0,1 6,20 L5,6",
        )
    }

    val Settings: ImageVector by lazy {
        strokeIcon(
            "Settings",
            "M9,12 A3,3 0 1,0 15,12 A3,3 0 1,0 9,12",
            "M19.4,15 A1.65,1.65 0 0,0 19.73,16.82 L19.79,16.88 A2,2 0 1,1 16.96,19.71 L16.9,19.65 A1.65,1.65 0 0,0 15.08,19.32 A1.65,1.65 0 0,0 14.08,20.83 V21 A2,2 0 1,1 10.08,21 V20.91 A1.65,1.65 0 0,0 9,19.4 A1.65,1.65 0 0,0 7.18,19.73 L7.12,19.79 A2,2 0 1,1 4.29,16.96 L4.35,16.9 A1.65,1.65 0 0,0 4.68,15.08 A1.65,1.65 0 0,0 3.17,14.08 H3 A2,2 0 1,1 3,10.08 H3.09 A1.65,1.65 0 0,0 4.6,9 A1.65,1.65 0 0,0 4.27,7.18 L4.21,7.12 A2,2 0 1,1 7.04,4.29 L7.1,4.35 A1.65,1.65 0 0,0 8.92,4.68 H9 A1.65,1.65 0 0,0 10,3.17 V3 A2,2 0 1,1 14,3 V3.09 A1.65,1.65 0 0,0 15,4.6 A1.65,1.65 0 0,0 16.82,4.27 L16.88,4.21 A2,2 0 1,1 19.71,7.04 L19.65,7.1 A1.65,1.65 0 0,0 19.32,8.92 V9 C19.58,9.6 20.17,10 20.83,10 H21 A2,2 0 1,1 21,14 H20.91 A1.65,1.65 0 0,0 19.4,15 Z",
        )
    }

    val Logout: ImageVector by lazy {
        strokeIcon(
            "Logout",
            "M9,21 H5 A2,2 0 0,1 3,19 V5 A2,2 0 0,1 5,3 H9",
            "M16,17 L21,12 L16,7",
            "M21,12 H9",
        )
    }

    val Menu: ImageVector by lazy {
        strokeIcon("Menu", "M4,6 H20", "M4,12 H20", "M4,18 H20")
    }

    val User: ImageVector by lazy {
        strokeIcon(
            "User",
            "M8,7 A4,4 0 1,0 16,7 A4,4 0 1,0 8,7",
            "M20,21 A8,8 0 0,0 4,21",
        )
    }

    val Shield: ImageVector by lazy {
        strokeIcon(
            "Shield",
            "M12,3 L4,7 V12 C4,17 7.5,20.5 12,21 C16.5,20.5 20,17 20,12 V7 Z",
        )
    }

    val ThemeHalf: ImageVector by lazy {
        strokeIcon(
            "ThemeHalf",
            "M3,12 A9,9 0 1,0 21,12 A9,9 0 1,0 3,12",
            fillPaths = listOf("M12,3 A9,9 0 0,0 12,21 Z"),
        )
    }

    val FileDoc: ImageVector by lazy {
        strokeIcon(
            "FileDoc",
            "M14,2 H6 A2,2 0 0,0 4,4 V20 A2,2 0 0,0 6,22 H18 A2,2 0 0,0 20,20 V8 Z",
            "M14,2 V8 H20",
        )
    }

    val Clock: ImageVector by lazy {
        strokeIcon(
            "Clock",
            "M3,12 A9,9 0 1,0 21,12 A9,9 0 1,0 3,12",
            "M12,7 V12 L15,14",
        )
    }

    val ExternalLink: ImageVector by lazy {
        strokeIcon("ExternalLink", "M7,17 L17,7", "M7,7 H17 V17")
    }

    val Send: ImageVector by lazy {
        strokeIcon("Send", "M22,2 L11,13", "M22,2 L15,22 L11,13 L2,9 Z")
    }

    val Plus: ImageVector by lazy {
        strokeIcon("Plus", "M12,5 V19", "M5,12 H19")
    }

    val Search: ImageVector by lazy {
        strokeIcon(
            "Search",
            "M3,11 A8,8 0 1,0 19,11 A8,8 0 1,0 3,11",
            "M21,21 L16.65,16.65",
        )
    }

    val Close: ImageVector by lazy {
        strokeIcon("Close", "M18,6 L6,18", "M6,6 L18,18")
    }

    val Eye: ImageVector by lazy {
        strokeIcon(
            "Eye",
            "M2,12 C5,6 9,4 12,4 C15,4 19,6 22,12 C19,18 15,20 12,20 C9,20 5,18 2,12 Z",
            "M9,12 A3,3 0 1,0 15,12 A3,3 0 1,0 9,12",
        )
    }

    val EyeOff: ImageVector by lazy {
        strokeIcon(
            "EyeOff",
            "M10.73,5.08 A10.43,10.43 0 0,1 12,5 C19,5 22,12 22,12 A18.45,18.45 0 0,1 19.84,15.19",
            "M6.61,6.61 A13.52,13.52 0 0,0 2,12 C2,12 5,19 12,19 A9.74,9.74 0 0,0 17.39,17.39",
            "M9.9,9.9 A3,3 0 0,0 14.1,14.1",
            "M2,2 L22,22",
        )
    }

    val Server: ImageVector by lazy {
        strokeIcon(
            "Server",
            "M4,4 H20 A2,2 0 0,1 22,6 V8 A2,2 0 0,1 20,10 H4 A2,2 0 0,1 2,8 V6 A2,2 0 0,1 4,4 Z",
            "M4,14 H20 A2,2 0 0,1 22,16 V18 A2,2 0 0,1 20,20 H4 A2,2 0 0,1 2,18 V16 A2,2 0 0,1 4,14 Z",
            "M6,7 H6.01",
            "M6,17 H6.01",
        )
    }

    val ArrowLeft: ImageVector by lazy {
        strokeIcon("ArrowLeft", "M19,12 H5", "M12,19 L5,12 L12,5")
    }

    val ArrowRight: ImageVector by lazy {
        strokeIcon("ArrowRight", "M5,12 H19", "M12,5 L19,12 L12,19")
    }

    val Key: ImageVector by lazy {
        strokeIcon(
            "Key",
            "M3,12 A4,4 0 1,0 11,12 A4,4 0 1,0 3,12",
            "M11,12 H21",
            "M17,12 V15",
            "M20,12 V15",
        )
    }

    val AlertCircle: ImageVector by lazy {
        strokeIcon(
            "AlertCircle",
            "M2,12 A10,10 0 1,0 22,12 A10,10 0 1,0 2,12",
            "M12,8 V12",
            "M12,16 H12.01",
        )
    }

    val CheckCircle: ImageVector by lazy {
        strokeIcon(
            "CheckCircle",
            "M2,12 A10,10 0 1,0 22,12 A10,10 0 1,0 2,12",
            "M9,12 L11,14 L15,10",
        )
    }

    val Refresh: ImageVector by lazy {
        strokeIcon(
            "Refresh",
            "M21,12 A9,9 0 0,1 6.7,19.1",
            "M3,12 A9,9 0 0,1 17.3,4.9",
            "M17,2 V5.5 H13.5",
            "M7,22 V18.5 H10.5",
        )
    }

    val Globe: ImageVector by lazy {
        strokeIcon(
            "Globe",
            "M2,12 A10,10 0 1,0 22,12 A10,10 0 1,0 2,12",
            "M2,12 H22",
            "M12,2 A15.3,15.3 0 0,1 16,12 A15.3,15.3 0 0,1 12,22 A15.3,15.3 0 0,1 8,12 A15.3,15.3 0 0,1 12,2 Z",
        )
    }

    val Copy: ImageVector by lazy {
        strokeIcon(
            "Copy",
            "M9,9 H20 A2,2 0 0,1 22,11 V20 A2,2 0 0,1 20,22 H11 A2,2 0 0,1 9,20 V11 A2,2 0 0,1 11,9 Z",
            "M5,15 H4 A2,2 0 0,1 2,13 V4 A2,2 0 0,1 4,2 H13 A2,2 0 0,1 15,4 V5",
        )
    }

    val ChevronDown: ImageVector by lazy {
        strokeIcon("ChevronDown", "M6,9 L12,15 L18,9")
    }

    val ChevronUp: ImageVector by lazy {
        strokeIcon("ChevronUp", "M18,15 L12,9 L6,15")
    }

    val Play: ImageVector by lazy {
        strokeIcon("Play", "M6,4 L20,12 L6,20 Z")
    }

    val Pause: ImageVector by lazy {
        strokeIcon("Pause", "M7,5 H10 V19 H7 Z", "M14,5 H17 V19 H14 Z")
    }

    val Stop: ImageVector by lazy {
        strokeIcon("Stop", "M6,6 H18 V18 H6 Z")
    }
}
