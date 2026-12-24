package fr.borismallach.conversations.ui.chat

import org.junit.Assert.assertEquals
import org.junit.Test

class Lot131CMediaUtilsTest {
    @Test
    fun sanitizeAttachmentFilenameRemovesUnsafeCharacters() {
        assertEquals("rapport_2026_12.pdf", sanitizeAttachmentFilename("rapport/2026:12.pdf"))
        assertEquals("fichier", sanitizeAttachmentFilename("...///..."))
        assertEquals("photo.jpg", sanitizeAttachmentFilename("  photo.jpg  "))
    }

    @Test
    fun calculateSampleSizeDownscalesLargePhotosSafely() {
        assertEquals(1, calculateSampleSize(1080, 1920, maxDim = 2048))
        assertEquals(1, calculateSampleSize(4000, 3000, maxDim = 2048))
        assertEquals(2, calculateSampleSize(5000, 3000, maxDim = 2048))
        assertEquals(4, calculateSampleSize(9000, 6000, maxDim = 2048))
    }
}
