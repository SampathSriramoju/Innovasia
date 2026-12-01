package com.bolkisan.farmer

import com.bolkisan.farmer.domain.voice.OfflineSpeechService
import com.bolkisan.farmer.domain.voice.VoiceAssistantManager
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AutoTtsPlaybackTest {

    @Test
    fun `splitSpeechIntoChunks preserves sentence order and last sentence on long answers`() {
        val sentences = (1..25).map { idx ->
            "Step $idx. Apply recommended organic compost at 2.5 tons per acre before sowing to improve soil structure."
        }
        val fullText = sentences.joinToString(" ") + " Final important warning: always test soil first."
        val chunks = VoiceAssistantManager.splitSpeechIntoChunks(fullText, maxChunkLen = 400)

        assertTrue(chunks.size > 1)
        assertTrue(chunks.all { it.length <= 400 })
        assertTrue(chunks.last().contains("Final important warning: always test soil first."))
    }

    @Test
    fun `splitSpeechIntoChunks handles Telugu and Hindi Unicode sentences`() {
        val te = "నేల సారాన్ని పెంచడానికి సేంద్రీయ ఎరువులు వాడండి. ".repeat(15) + "చివరి హెచ్చరిక: యూరియా అధికంగా వేయకండి."
        val teChunks = VoiceAssistantManager.splitSpeechIntoChunks(te, maxChunkLen = 300)
        assertTrue(teChunks.size > 1)
        assertTrue(teChunks.last().contains("యూరియా అధికంగా వేయకండి."))

        val hi = "मिट्टी की उर्वरता बढ़ाने के लिए जैविक खाद का उपयोग करें। ".repeat(15) + "अंतिम चेतावनी: यूरिया का अधिक प्रयोग न करें।"
        val hiChunks = VoiceAssistantManager.splitSpeechIntoChunks(hi, maxChunkLen = 300)
        assertTrue(hiChunks.size > 1)
        assertTrue(hiChunks.last().contains("यूरिया का अधिक प्रयोग न करें।"))
    }

    @Test
    fun `cleanSpokenText strips markdown and citations while preserving warnings and steps`() {
        val raw = """
            ## Recommended Steps
            **Direct Answer**: Test your soil before sowing [KB-DOC-01].
            1. Apply `Neem cake` @ **250 kg/acre**.
            2. Important Warning: Do not mix Proclaim with Tilt.
            | Market | Modal Price |
            | :--- | :---: |
            | Bowenpally | ₹1450 |
            Source: ICAR Crop Master 2025
        """.trimIndent()

        val cleaned = OfflineSpeechService.cleanSpokenText(raw, "en")
        assertFalse(cleaned.contains("##"))
        assertFalse(cleaned.contains("**"))
        assertFalse(cleaned.contains("`"))
        assertFalse(cleaned.contains("[KB-DOC-01]"))
        assertFalse(cleaned.contains("ICAR Crop Master 2025"))
        assertTrue(cleaned.contains("Recommended Steps."))
        assertTrue(cleaned.contains("250 kg/acre"))
        assertTrue(cleaned.contains("Important Warning: Do not mix Proclaim with Tilt"))
    }

    @Test
    fun `normalizeLanguageTag maps te hi en to Indian locales`() {
        assertEquals("te-IN", VoiceAssistantManager.normalizeLanguageTag("te"))
        assertEquals("hi-IN", VoiceAssistantManager.normalizeLanguageTag("hi"))
        assertEquals("en-IN", VoiceAssistantManager.normalizeLanguageTag("en"))
    }
}
