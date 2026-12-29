package com.mbm.clipops.pocket

/** Maps HTML input accept tokens to bounded SAF MIME filters. */
internal object StudioFileTypes {
    private val mimePattern = Regex("^[a-z0-9!#$&^_.+-]+/(?:[a-z0-9!#$&^_.+-]+|\\*)$")

    fun acceptedMimeTypes(acceptTypes: Array<String>): List<String> {
        val mapped = acceptTypes.asSequence()
            .flatMap { it.split(',').asSequence() }
            .map { it.trim().lowercase() }
            .mapNotNull { token ->
                when (token) {
                    ".json" -> "application/json"
                    ".srt" -> "application/x-subrip"
                    ".vtt" -> "text/vtt"
                    ".txt", ".ass" -> "text/plain"
                    else -> token.takeIf { mimePattern.matches(it) }
                }
            }
            .distinct()
            .take(16)
            .toList()
        return mapped
    }

    fun pickerMimeType(mimeTypes: List<String>): String =
        mimeTypes.singleOrNull() ?: "*/*"
}
