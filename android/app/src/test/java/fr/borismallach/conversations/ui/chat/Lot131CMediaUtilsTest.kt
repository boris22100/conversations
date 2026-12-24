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

    @Test
    fun sanitizeAttachmentFilenameBlocksControlCharsAndOversizedNames() {
        // Caractères de contrôle et sauts de ligne neutralisés.
        assertEquals("rapport__.pdf", sanitizeAttachmentFilename("rapport\u0000\n.pdf"))
        assertEquals("fichier", sanitizeAttachmentFilename("\u001F\u007F"))
        // Troncature à 120 caractères.
        val long = "a".repeat(300) + ".pdf"
        assertEquals(120, sanitizeAttachmentFilename(long).length)
        // Points et underscores seuls -> nom de repli.
        assertEquals("fichier", sanitizeAttachmentFilename(".."))
        assertEquals("fichier", sanitizeAttachmentFilename("__"))
    }

    @Test
    fun isSafeToViewRejectsActiveAndUnknownTypes() {
        // Types actifs / dangereux refusés.
        org.junit.Assert.assertFalse(isSafeToView("text/html"))
        org.junit.Assert.assertFalse(isSafeToView("image/svg+xml"))
        org.junit.Assert.assertFalse(isSafeToView("application/xml"))
        org.junit.Assert.assertFalse(isSafeToView("application/javascript"))
        org.junit.Assert.assertFalse(isSafeToView("*/*"))
        org.junit.Assert.assertFalse(isSafeToView(""))
        org.junit.Assert.assertFalse(isSafeToView("text/html; charset=utf-8"))
        // Types sûrs acceptés.
        org.junit.Assert.assertTrue(isSafeToView("application/pdf"))
        org.junit.Assert.assertTrue(isSafeToView("image/png"))
        org.junit.Assert.assertTrue(isSafeToView("audio/ogg"))
        org.junit.Assert.assertTrue(isSafeToView("video/mp4"))
        org.junit.Assert.assertTrue(isSafeToView("text/plain"))
    }
}
