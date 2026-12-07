package com.bolkisan.farmer

import com.bolkisan.farmer.domain.ComponentInstallStatus
import com.bolkisan.farmer.domain.OfflineComponentId
import com.bolkisan.farmer.domain.UnifiedOfflineModelManager
import com.bolkisan.farmer.domain.asr.AsrModelInstallStatus
import com.bolkisan.farmer.domain.asr.IndicOfflineAsrEngine
import com.bolkisan.farmer.domain.asr.IndicOfflineAsrManager
import com.bolkisan.farmer.domain.voice.LocalOfflineTtsEngine
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class OfflineMultilingualVoiceTest {

    @Test
    fun `Telugu Hindi English ASR specs have valid non-zero sizes and permissive licenses`() {
        val te = IndicOfflineAsrManager.TELUGU_MODEL
        val hi = IndicOfflineAsrManager.HINDI_MODEL
        val en = IndicOfflineAsrManager.ENGLISH_MODEL

        assertEquals("te-IN", te.languageCode)
        assertEquals("hi-IN", hi.languageCode)
        assertEquals("en-IN", en.languageCode)

        assertTrue(te.expectedSizeBytes > 100_000_000L)
        assertTrue(hi.expectedSizeBytes > 100_000_000L)
        assertTrue(en.expectedSizeBytes > 50_000_000L)

        assertEquals("MIT", te.license)
        assertEquals("MIT", hi.license)
        assertEquals("CC-BY-4.0", en.license)
    }

    @Test
    fun `English ASR status is never hardcoded as READY at startup`() {
        // Before physical file check, default state must be NOT_INSTALLED
        assertNotEquals(AsrModelInstallStatus.INSTALLED_LOCAL, IndicOfflineAsrManager.englishStatus.value)
    }

    @Test
    fun `script detection accurately identifies Telugu Hindi and English`() {
        assertEquals(
            "te-IN",
            IndicOfflineAsrEngine.detectLanguageScript("పత్తి పంటకు తెగులు వచ్చింది", "en-IN")
        )
        assertEquals(
            "hi-IN",
            IndicOfflineAsrEngine.detectLanguageScript("टमाटर के पत्तों पर धब्बे हैं", "en-IN")
        )
        assertEquals(
            "en-IN",
            IndicOfflineAsrEngine.detectLanguageScript("Rice leaf blast treatment", "en-IN")
        )
    }

    @Test
    fun `agricultural TTS text normalization expands units in Telugu Hindi English`() {
        val te = LocalOfflineTtsEngine.prepareAgriculturalSpeechText("2 ml/L నీటిలో కలపండి", "te-IN")
        assertTrue(te.contains("మిల్లీలీటర్లు లీటరుకు"))

        val hi = LocalOfflineTtsEngine.prepareAgriculturalSpeechText("2 ml/L पानी में मिलाएं", "hi-IN")
        assertTrue(hi.contains("मिलीलीटर प्रति लीटर"))

        val en = LocalOfflineTtsEngine.prepareAgriculturalSpeechText("Mix 2 ml/L in water", "en-IN")
        assertTrue(en.contains("millilitres per litre"))
    }

    @Test
    fun `Piper JSON phoneme_id_map generates valid sherpa-onnx tokens txt`() {
        val jsonFile = File.createTempFile("piper_te_", ".onnx.json")
        val tokensFile = File.createTempFile("tokens_te_", ".txt")
        try {
            jsonFile.writeText("""{"phoneme_id_map": {"_": [0], "a": [14], "k": [23]}}""")
            val ok = LocalOfflineTtsEngine.generateTokensTxtFromPiperJson(jsonFile, tokensFile)
            assertTrue(ok)
            val lines = tokensFile.readLines()
            assertTrue(lines.contains("_ 0"))
            assertTrue(lines.contains("a 14"))
            assertTrue(lines.contains("k 23"))
        } finally {
            jsonFile.delete()
            tokensFile.delete()
        }
    }

    @Test
    fun `UnifiedOfflineModelManager defines all 8 required offline components`() {
        assertEquals(8, OfflineComponentId.values().size)
        assertTrue(UnifiedOfflineModelManager.TE_TTS_ONNX_SHA256.length == 64)
        assertEquals(62_950_044L, UnifiedOfflineModelManager.TE_TTS_ONNX_SIZE)
        assertEquals(20_987_965L, UnifiedOfflineModelManager.HI_TTS_SIZE)
        assertEquals(21_099_246L, UnifiedOfflineModelManager.EN_TTS_SIZE)
        assertNotEquals(ComponentInstallStatus.READY, ComponentInstallStatus.NOT_INSTALLED)
    }
}
