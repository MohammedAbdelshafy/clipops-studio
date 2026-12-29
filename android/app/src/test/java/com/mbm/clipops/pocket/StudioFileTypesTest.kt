package com.mbm.clipops.pocket

import org.junit.Assert.assertEquals
import org.junit.Test

class StudioFileTypesTest {
    @Test fun combinesVideoAndTranscriptTypesForOneSystemPicker() {
        val types = StudioFileTypes.acceptedMimeTypes(arrayOf(
            "video/*,.json,.srt,.vtt",
            "application/json"
        ))
        assertEquals(
            listOf("video/*", "application/json", "application/x-subrip", "text/vtt"),
            types
        )
        assertEquals("*/*", StudioFileTypes.pickerMimeType(types))
    }

    @Test fun selectsSpecificMimeWhenOnlyOneTypeIsAccepted() {
        val types = StudioFileTypes.acceptedMimeTypes(arrayOf("video/mp4"))
        assertEquals(listOf("video/mp4"), types)
        assertEquals("video/mp4", StudioFileTypes.pickerMimeType(types))
    }

    @Test fun ignoresInvalidOrExcessiveMimeTokens() {
        val types = StudioFileTypes.acceptedMimeTypes(arrayOf(
            "javascript:alert(1),../../secret",
            "text/plain",
            "text/plain"
        ))
        assertEquals(listOf("text/plain"), types)
        assertEquals("*/*", StudioFileTypes.pickerMimeType(emptyList()))
    }
}
