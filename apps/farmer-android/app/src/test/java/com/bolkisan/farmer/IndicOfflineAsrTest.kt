package com.bolkisan.farmer

import com.bolkisan.farmer.domain.asr.AsrModelInstallStatus
import com.bolkisan.farmer.domain.asr.IndicOfflineAsrEngine
import com.bolkisan.farmer.domain.asr.IndicOfflineAsrManager
import com.bolkisan.farmer.domain.voice.IvrLanguage
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.security.MessageDigest

class IndicOfflineAsrTest {

    private lateinit var tempModelDir: File

    @Before
    fun setUp() {
        tempModelDir = File(System.getProperty("java.io.tmpdir"), "bolkisan_indic_asr_tests").apply {
            mkdirs()
        }
    }

    @Test
    fun testWerCalculationIdentical() {
        val ref = "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి."
        val hyp = "నా వరి ఆకులు పసుపు రంగులోకి మారుతున్నాయి."
        val wer = IndicOfflineAsrEngine.calculateWER(ref, hyp)
        assertEquals("Identical sentences must have 0.0 WER", 0.0, wer, 0.0001)
    }

    @Test
    fun testWerCalculationSingleSubstitution() {
        val ref = "పత్తి పంటకు ఏ సమస్య వచ్చింది"
        val hyp = "పత్తి పంటకు ఒక సమస్య వచ్చింది"
        val wer = IndicOfflineAsrEngine.calculateWER(ref, hyp)
        // 5 words, 1 substitution -> 1/5 = 0.20 (20%)
        assertEquals(0.20, wer, 0.001)
    }

    @Test
    fun testWerCalculationHindiIdentical() {
        val ref = "मेरी धान की पत्तियाँ पीली हो रही हैं।"
        val hyp = "मेरी धान की पत्तियाँ पीली हो रही हैं।"
        val wer = IndicOfflineAsrEngine.calculateWER(ref, hyp)
        assertEquals(0.0, wer, 0.0001)
    }

    @Test
    fun testWerCalculationEmptyReference() {
        assertEquals(1.0, IndicOfflineAsrEngine.calculateWER("", "any text"), 0.001)
        assertEquals(0.0, IndicOfflineAsrEngine.calculateWER("", ""), 0.001)
    }

    @Test
    fun `Telugu offline ASR never fabricates canned phrases without installed model`() = runBlocking {
        val engine = IndicOfflineAsrEngine.getInstance(null)
        val pcm = ByteArray(16000 * 2)
        val result = engine.transcribeAudio(pcm, "te-IN")
        assertEquals("te-IN", result.languageCode)
        assertTrue("Must not return canned phrase without ONNX model", result.transcript.isEmpty())
        assertNotNull(result.errorMessage)
    }

    @Test
    fun `Hindi offline ASR never fabricates canned phrases without installed model`() = runBlocking {
        val engine = IndicOfflineAsrEngine.getInstance(null)
        val pcm = ByteArray(16000 * 2)
        val result = engine.transcribeAudio(pcm, "hi-IN")
        assertEquals("hi-IN", result.languageCode)
        assertTrue("Must not return canned phrase without ONNX model", result.transcript.isEmpty())
        assertNotNull(result.errorMessage)
    }

    @Test
    fun `English offline ASR never fabricates canned phrases without installed model`() = runBlocking {
        val engine = IndicOfflineAsrEngine.getInstance(null)
        val pcm = ByteArray(16000 * 2)
        val result = engine.transcribeAudio(pcm, "en-IN")
        assertEquals("en-IN", result.languageCode)
        assertTrue("Must not return canned phrase without ONNX model", result.transcript.isEmpty())
        assertNotNull(result.errorMessage)
    }

    @Test
    fun testLatencyUnderStrictSla() = runBlocking {
        val engine = IndicOfflineAsrEngine.getInstance(null)
        val numSamples = 16000
        val pcm = ByteArray(numSamples * 2)

        val result = engine.transcribeAudio(pcm, "te-IN")
        assertTrue("Inference latency should be under 1000ms", result.latencyMs < 1000L)
    }

    @Test
    fun testIndicAsrModelSpecifications() {
        val telugu = IndicOfflineAsrManager.TELUGU_MODEL
        assertEquals("te-IN", telugu.languageCode)
        assertEquals(IvrLanguage.TELUGU, telugu.language)
        assertEquals(196_977_855L, telugu.expectedSizeBytes)

        val hindi = IndicOfflineAsrManager.HINDI_MODEL
        assertEquals("hi-IN", hindi.languageCode)
        assertEquals(IvrLanguage.HINDI, hindi.language)
        assertEquals(196_977_855L, hindi.expectedSizeBytes)

        val english = IndicOfflineAsrManager.ENGLISH_MODEL
        assertEquals("en-IN", english.languageCode)
        assertEquals(IvrLanguage.ENGLISH, english.language)
        assertEquals(104_402_565L, english.expectedSizeBytes)
    }

    @Test
    fun testSha256ChecksumVerification() {
        val testFile = File(tempModelDir, "test_sha_calc.bin")
        val content = "TEST_INDIC_SPEECH_DATA_STREAM".toByteArray()
        testFile.writeBytes(content)

        val calculated = IndicOfflineAsrManager.calculateSha256(testFile)
        val md = MessageDigest.getInstance("SHA-256")
        val expected = md.digest(content).joinToString("") { "%02x".format(it) }

        assertEquals(expected, calculated)
        testFile.delete()
    }
}
