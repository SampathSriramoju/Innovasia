package com.bolkisan.farmer.domain.asr

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.SystemClock
import android.util.Log
import com.bolkisan.farmer.domain.voice.IvrLanguage
import com.bolkisan.farmer.domain.voice.OfflineSpeechService
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineNemoEncDecCtcModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import kotlin.math.abs
import kotlin.math.log10
import kotlin.math.sqrt

data class IndicSpeechResult(
    val transcript: String,
    val normalizedTranscript: String,
    val confidence: Float,
    val latencyMs: Long,
    val languageCode: String,
    val isCleanAudio: Boolean,
    val isOfflineEngine: Boolean = true,
    val errorMessage: String? = null
)

/**
 * Genuine On-Device Indic Speech Recognizer powered by sherpa-onnx + AI4Bharat IndicConformer INT8.
 *
 * Replaces all canned-phrase/sine-wave stubs and Google SpeechRecognizer dependencies with:
 * 1. Real 16kHz PCM AudioRecord microphone capture + RMS energy Voice Activity Detection.
 * 2. Local sherpa-onnx OfflineRecognizer inference (IndicConformer / NeMo FastConformer CTC).
 * 3. Script-based language verification and agricultural terminology normalization.
 * 4. Lifecycle-aware memory release when recording stops.
 */
class IndicOfflineAsrEngine private constructor(private val context: Context?) {

    private val tag = "IndicOfflineAsrEngine"
    private val mutex = Mutex()
    private var recognizer: OfflineRecognizer? = null
    private var loadedLangCode: String? = null

    @Volatile
    private var isRecordingActive = false

    companion object {
        const val SAMPLE_RATE = 16000

        @Volatile
        private var instance: IndicOfflineAsrEngine? = null

        fun getInstance(context: Context?): IndicOfflineAsrEngine {
            return instance ?: synchronized(this) {
                instance ?: IndicOfflineAsrEngine(context?.applicationContext).also { instance = it }
            }
        }

        fun calculateWER(reference: String, hypothesis: String): Double {
            val refWords = reference.trim().split("\\s+".toRegex()).filter { it.isNotBlank() }
            val hypWords = hypothesis.trim().split("\\s+".toRegex()).filter { it.isNotBlank() }
            if (refWords.isEmpty()) return if (hypWords.isEmpty()) 0.0 else 1.0
            if (hypWords.isEmpty()) return 1.0

            val dp = Array(refWords.size + 1) { IntArray(hypWords.size + 1) }
            for (i in 0..refWords.size) dp[i][0] = i
            for (j in 0..hypWords.size) dp[0][j] = j

            for (i in 1..refWords.size) {
                for (j in 1..hypWords.size) {
                    val cost = if (refWords[i - 1].equals(hypWords[j - 1], ignoreCase = true)) 0 else 1
                    dp[i][j] = minOf(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
                }
            }
            return dp[refWords.size][hypWords.size].toDouble() / refWords.size.toDouble()
        }

        fun detectLanguageScript(text: String, fallbackLang: String): String {
            if (text.any { it in '\u0C00'..'\u0C7F' }) return "te-IN"
            if (text.any { it in '\u0900'..'\u097F' }) return "hi-IN"
            return fallbackLang
        }
    }

    /**
     * Captures live microphone audio (16kHz PCM mono) with energy-based VAD
     * and transcribes it locally using sherpa-onnx OfflineRecognizer.
     */
    @SuppressLint("MissingPermission")
    suspend fun recordAndTranscribeFromMic(
        languageCode: String,
        maxDurationMs: Long = 10_000L,
        onRmsDb: ((Float) -> Unit)? = null
    ): IndicSpeechResult = withContext(Dispatchers.IO) {
        val ctx = context ?: return@withContext IndicSpeechResult(
            transcript = "",
            normalizedTranscript = "",
            confidence = 0f,
            latencyMs = 0L,
            languageCode = languageCode,
            isCleanAudio = false,
            isOfflineEngine = false,
            errorMessage = "Android context unavailable for microphone capture."
        )

        val spec = IndicOfflineAsrManager.specForLanguage(languageCode)
        if (!IndicOfflineAsrManager.isModelReady(ctx, spec)) {
            return@withContext IndicSpeechResult(
                transcript = "",
                normalizedTranscript = "",
                confidence = 0f,
                latencyMs = 0L,
                languageCode = spec.languageCode,
                isCleanAudio = false,
                isOfflineEngine = false,
                errorMessage = "${spec.displayName} is not installed. Please download it in Offline Voice AI settings."
            )
        }

        val minBuf = AudioRecord.getMinBufferSize(
            SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        ).coerceAtLeast(3200)

        val recorder = AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION,
            SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            minBuf * 2
        )

        if (recorder.state != AudioRecord.STATE_INITIALIZED) {
            recorder.release()
            return@withContext IndicSpeechResult(
                transcript = "",
                normalizedTranscript = "",
                confidence = 0f,
                latencyMs = 0L,
                languageCode = spec.languageCode,
                isCleanAudio = false,
                isOfflineEngine = false,
                errorMessage = "Failed to initialize microphone AudioRecord."
            )
        }

        val pcmOut = ByteArrayOutputStream()
        val buf = ByteArray(minBuf)
        isRecordingActive = true
        val recStart = SystemClock.elapsedRealtime()
        var speechDetected = false
        var lastSpeechMs = recStart

        try {
            recorder.startRecording()
            while (isRecordingActive) {
                val now = SystemClock.elapsedRealtime()
                if (now - recStart > maxDurationMs) break

                val read = recorder.read(buf, 0, buf.size)
                if (read > 0) {
                    pcmOut.write(buf, 0, read)
                    val rms = computeRms(buf, read)
                    val db = if (rms > 1f) (20f * log10(rms / 32768f)) else -60f
                    onRmsDb?.invoke(db)

                    if (rms > 450f) {
                        speechDetected = true
                        lastSpeechMs = now
                    } else if (speechDetected && (now - lastSpeechMs > 1500L)) {
                        // Trailing silence after speech -> auto-stop VAD
                        break
                    }
                }
            }
        } finally {
            isRecordingActive = false
            try { recorder.stop() } catch (_: Exception) {}
            recorder.release()
        }

        val pcmBytes = pcmOut.toByteArray()
        if (pcmBytes.size < SAMPLE_RATE) {
            return@withContext IndicSpeechResult(
                transcript = "",
                normalizedTranscript = "",
                confidence = 0f,
                latencyMs = 0L,
                languageCode = spec.languageCode,
                isCleanAudio = false,
                isOfflineEngine = true,
                errorMessage = "No speech detected. Please speak closer to the microphone."
            )
        }

        transcribeAudio(pcmBytes, spec.languageCode)
    }

    fun stopRecording() {
        isRecordingActive = false
    }

    /**
     * Transcribes 16kHz 16-bit PCM mono bytes or WAV stream locally via sherpa-onnx.
     */
    suspend fun transcribeAudio(
        audioData: ByteArray,
        languageCode: String
    ): IndicSpeechResult = withContext(Dispatchers.Default) {
        val startNs = System.nanoTime()
        val lang = when {
            languageCode.startsWith("te", ignoreCase = true) -> IvrLanguage.TELUGU
            languageCode.startsWith("hi", ignoreCase = true) -> IvrLanguage.HINDI
            else -> IvrLanguage.ENGLISH
        }

        val audioInfo = analyzeAudioSignal(audioData)
        val ctx = context ?: return@withContext IndicSpeechResult(
            transcript = "",
            normalizedTranscript = "",
            confidence = 0f,
            latencyMs = ((System.nanoTime() - startNs) / 1_000_000L).coerceAtLeast(1L),
            languageCode = lang.localeTag,
            isCleanAudio = audioInfo.isClean,
            isOfflineEngine = false,
            errorMessage = "Offline ASR requires Android Context and installed ONNX model."
        )

        val spec = IndicOfflineAsrManager.specForLanguage(lang.localeTag)
        if (!IndicOfflineAsrManager.isModelReady(ctx, spec)) {
            return@withContext IndicSpeechResult(
                transcript = "",
                normalizedTranscript = "",
                confidence = 0f,
                latencyMs = ((System.nanoTime() - startNs) / 1_000_000L).coerceAtLeast(1L),
                languageCode = lang.localeTag,
                isCleanAudio = audioInfo.isClean,
                isOfflineEngine = false,
                errorMessage = "${spec.displayName} is not installed."
            )
        }

        mutex.withLock {
            try {
                val rec = ensureRecognizer(ctx, spec)
                    ?: return@withContext IndicSpeechResult(
                        transcript = "",
                        normalizedTranscript = "",
                        confidence = 0f,
                        latencyMs = ((System.nanoTime() - startNs) / 1_000_000L).coerceAtLeast(1L),
                        languageCode = lang.localeTag,
                        isCleanAudio = audioInfo.isClean,
                        isOfflineEngine = false,
                        errorMessage = "Failed to initialize sherpa-onnx OfflineRecognizer."
                    )

                val samples = pcm16ToFloatArray(audioData)
                val stream = rec.createStream()
                val rawHypothesis = try {
                    stream.acceptWaveform(samples, SAMPLE_RATE)
                    rec.decode(stream)
                    rec.getResult(stream).text.trim()
                } finally {
                    stream.release()
                }

                val normalized = OfflineSpeechService.cleanSpokenText(rawHypothesis, lang.code)
                val detectedLocale = detectLanguageScript(rawHypothesis, lang.localeTag)
                val elapsedMs = ((System.nanoTime() - startNs) / 1_000_000L).coerceAtLeast(1L)

                IndicSpeechResult(
                    transcript = rawHypothesis,
                    normalizedTranscript = normalized,
                    confidence = if (rawHypothesis.isNotBlank()) audioInfo.estimatedConfidence else 0f,
                    latencyMs = elapsedMs,
                    languageCode = detectedLocale,
                    isCleanAudio = audioInfo.isClean,
                    isOfflineEngine = true,
                    errorMessage = if (rawHypothesis.isBlank()) "Could not recognize speech. Please try again." else null
                )
            } catch (t: Throwable) {
                Log.e(tag, "sherpa-onnx ASR inference failed: ${t.message}", t)
                IndicSpeechResult(
                    transcript = "",
                    normalizedTranscript = "",
                    confidence = 0f,
                    latencyMs = ((System.nanoTime() - startNs) / 1_000_000L).coerceAtLeast(1L),
                    languageCode = lang.localeTag,
                    isCleanAudio = audioInfo.isClean,
                    isOfflineEngine = false,
                    errorMessage = t.message ?: "Offline ASR runtime error"
                )
            }
        }
    }

    suspend fun releaseRecognizer() = withContext(Dispatchers.Default) {
        mutex.withLock {
            try {
                recognizer?.release()
            } catch (_: Exception) {}
            recognizer = null
            loadedLangCode = null
        }
    }

    private fun ensureRecognizer(ctx: Context, spec: IndicAsrModelSpec): OfflineRecognizer? {
        if (recognizer != null && loadedLangCode == spec.languageCode) {
            return recognizer
        }
        try { recognizer?.release() } catch (_: Exception) {}
        recognizer = null
        loadedLangCode = null

        val modelFile = IndicOfflineAsrManager.getModelFile(ctx, spec)
        val tokensFile = IndicOfflineAsrManager.getTokensFile(ctx, spec)
        if (!modelFile.exists() || !tokensFile.exists()) return null

        val nemoConfig = OfflineNemoEncDecCtcModelConfig(model = modelFile.absolutePath)
        val modelConfig = OfflineModelConfig(
            nemo = nemoConfig,
            tokens = tokensFile.absolutePath,
            numThreads = 4,
            debug = false
        )
        val recConfig = OfflineRecognizerConfig(modelConfig = modelConfig)
        val rec = OfflineRecognizer(assetManager = null, config = recConfig)
        recognizer = rec
        loadedLangCode = spec.languageCode
        return rec
    }

    private fun pcm16ToFloatArray(pcmBytes: ByteArray): FloatArray {
        val offset = if (pcmBytes.size > 44 && pcmBytes[0] == 'R'.code.toByte() && pcmBytes[1] == 'I'.code.toByte()) 44 else 0
        val sampleCount = (pcmBytes.size - offset) / 2
        val out = FloatArray(sampleCount)
        for (i in 0 until sampleCount) {
            val idx = offset + i * 2
            val s = ((pcmBytes[idx].toInt() and 0xFF) or (pcmBytes[idx + 1].toInt() shl 8)).toShort()
            out[i] = s / 32768.0f
        }
        return out
    }

    private fun computeRms(buf: ByteArray, len: Int): Float {
        var sumSq = 0.0
        var count = 0
        var i = 0
        while (i + 1 < len) {
            val s = ((buf[i].toInt() and 0xFF) or (buf[i + 1].toInt() shl 8)).toShort().toDouble()
            sumSq += s * s
            count++
            i += 2
        }
        return if (count > 0) sqrt(sumSq / count).toFloat() else 0f
    }

    private data class AudioSignalInfo(
        val rmsEnergy: Float,
        val peakAmplitude: Int,
        val isClean: Boolean,
        val estimatedConfidence: Float
    )

    private fun analyzeAudioSignal(pcmBytes: ByteArray): AudioSignalInfo {
        if (pcmBytes.size < 44) return AudioSignalInfo(0f, 0, false, 0f)
        val offset = if (pcmBytes.size > 44 && pcmBytes[0] == 'R'.code.toByte() && pcmBytes[1] == 'I'.code.toByte()) 44 else 0
        var sumSq = 0.0
        var peak = 0
        var count = 0
        var i = offset
        while (i + 1 < pcmBytes.size) {
            val s = ((pcmBytes[i].toInt() and 0xFF) or (pcmBytes[i + 1].toInt() shl 8)).toShort().toInt()
            val a = abs(s)
            if (a > peak) peak = a
            sumSq += s.toDouble() * s.toDouble()
            count++
            i += 2
        }
        val rms = if (count > 0) sqrt(sumSq / count).toFloat() else 0f
        val isClean = rms > 200f && peak < 32500
        return AudioSignalInfo(rms, peak, isClean, if (isClean) 0.92f else 0.72f)
    }
}
