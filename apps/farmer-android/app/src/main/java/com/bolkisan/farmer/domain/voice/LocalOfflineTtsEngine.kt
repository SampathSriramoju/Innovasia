package com.bolkisan.farmer.domain.voice

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.SystemClock
import android.util.Log
import com.google.gson.Gson
import com.google.gson.JsonObject
import com.k2fsa.sherpa.onnx.OfflineTts
import com.k2fsa.sherpa.onnx.OfflineTtsConfig
import com.k2fsa.sherpa.onnx.OfflineTtsModelConfig
import com.k2fsa.sherpa.onnx.OfflineTtsVitsModelConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File

enum class TtsPackStatus {
    NOT_INSTALLED,
    DOWNLOADING,
    VERIFYING,
    READY,
    FAILED
}

data class TtsSynthesisResult(
    val success: Boolean,
    val language: String,
    val sampleRate: Int = 0,
    val sampleCount: Int = 0,
    val firstAudioLatencyMs: Long = 0L,
    val totalSynthesisMs: Long = 0L,
    val errorMessage: String? = null
)

/**
 * Genuine On-Device Multilingual TTS Engine powered by sherpa-onnx (Piper VITS ONNX).
 *
 * Completely independent of Google TTS / Android TextToSpeech service packs.
 * Supports Telugu (te-IN), Hindi (hi-IN), and English (en-IN) with adjustable speed,
 * agricultural pronunciation normalization, and lifecycle-aware memory release.
 */
object LocalOfflineTtsEngine {

    private const val TAG = "LocalOfflineTtsEngine"
    private const val TTS_DIR = "offline_tts_models"

    private val mutex = Mutex()
    private var activeTts: OfflineTts? = null
    private var activeLang: String? = null
    private var activeTrack: AudioTrack? = null

    private val _teStatus = MutableStateFlow(TtsPackStatus.NOT_INSTALLED)
    val teStatus: StateFlow<TtsPackStatus> = _teStatus.asStateFlow()

    private val _hiStatus = MutableStateFlow(TtsPackStatus.NOT_INSTALLED)
    val hiStatus: StateFlow<TtsPackStatus> = _hiStatus.asStateFlow()

    private val _enStatus = MutableStateFlow(TtsPackStatus.NOT_INSTALLED)
    val enStatus: StateFlow<TtsPackStatus> = _enStatus.asStateFlow()

    @Volatile
    var speechSpeed: Float = 0.95f

    fun getLanguageDir(context: Context, langCode: String): File {
        val short = normalizeLang(langCode)
        return File(File(context.filesDir, TTS_DIR), short).apply { mkdirs() }
    }

    fun getSharedEspeakDir(context: Context): File {
        return File(File(context.filesDir, TTS_DIR), "espeak-ng-data")
    }

    fun statusFlowFor(langCode: String): StateFlow<TtsPackStatus> = when (normalizeLang(langCode)) {
        "te" -> teStatus
        "hi" -> hiStatus
        else -> enStatus
    }

    fun updateStatus(langCode: String, status: TtsPackStatus) {
        when (normalizeLang(langCode)) {
            "te" -> _teStatus.value = status
            "hi" -> _hiStatus.value = status
            else -> _enStatus.value = status
        }
    }

    /**
     * Checks physical presence of .onnx, tokens.txt, and espeak-ng-data on disk.
     * Never hardcodes readiness.
     */
    fun isVoicePackInstalled(context: Context, langCode: String): Boolean {
        val dir = getLanguageDir(context, langCode)
        val onnx = dir.listFiles()?.firstOrNull { it.extension == "onnx" && it.length() > 1_000_000L }
        val tokens = File(dir, "tokens.txt")
        val espeakLocal = File(dir, "espeak-ng-data")
        val espeakShared = getSharedEspeakDir(context)
        val hasEspeak = (espeakLocal.exists() && espeakLocal.isDirectory) ||
            (espeakShared.exists() && espeakShared.isDirectory)

        val ready = onnx != null && tokens.exists() && tokens.length() > 10L && hasEspeak
        updateStatus(langCode, if (ready) TtsPackStatus.READY else TtsPackStatus.NOT_INSTALLED)
        return ready
    }

    fun refreshAllStatuses(context: Context) {
        isVoicePackInstalled(context, "te")
        isVoicePackInstalled(context, "hi")
        isVoicePackInstalled(context, "en")
    }

    /**
     * Generates sherpa-onnx tokens.txt from a Piper *.onnx.json phoneme_id_map
     * (used for Telugu te_IN-maya-medium.onnx.json).
     */
    fun generateTokensTxtFromPiperJson(piperJsonFile: File, outTokensFile: File): Boolean {
        return try {
            val json = Gson().fromJson(piperJsonFile.readText(), JsonObject::class.java)
            val phonemeMap = json.getAsJsonObject("phoneme_id_map") ?: return false
            val lines = mutableListOf<String>()
            for ((phoneme, idsElement) in phonemeMap.entrySet()) {
                val ids = idsElement.asJsonArray
                if (ids.size() > 0) {
                    val id = ids[0].asInt
                    lines.add("$phoneme $id")
                }
            }
            outTokensFile.writeText(lines.joinToString("\n"))
            true
        } catch (e: Exception) {
            Log.e(TAG, "Failed generating tokens.txt from Piper JSON: ${e.message}", e)
            false
        }
    }

    /**
     * Normalizes agricultural terms and units for clear offline pronunciation.
     */
    fun prepareAgriculturalSpeechText(rawText: String, langCode: String): String {
        var text = OfflineSpeechService.cleanSpokenText(rawText, langCode)
        val short = normalizeLang(langCode)
        text = when (short) {
            "te" -> text
                .replace(Regex("\\bml/L\\b", RegexOption.IGNORE_CASE), "మిల్లీలీటర్లు లీటరుకు")
                .replace(Regex("\\bg/L\\b", RegexOption.IGNORE_CASE), "గ్రాములు లీటరుకు")
                .replace("ICAR", "ఐకార్")
                .replace("CIBRC", "సిఐబిఆర్సి")
            "hi" -> text
                .replace(Regex("\\bml/L\\b", RegexOption.IGNORE_CASE), "मिलीलीटर प्रति लीटर")
                .replace(Regex("\\bg/L\\b", RegexOption.IGNORE_CASE), "ग्राम प्रति लीटर")
                .replace("ICAR", "आईसीएआर")
                .replace("CIBRC", "सीआईबीआरसी")
            else -> text
                .replace(Regex("\\bml/L\\b", RegexOption.IGNORE_CASE), "millilitres per litre")
                .replace(Regex("\\bg/L\\b", RegexOption.IGNORE_CASE), "grams per litre")
        }
        return text.trim()
    }

    suspend fun speakOffline(
        context: Context,
        text: String,
        langCode: String,
        speed: Float = speechSpeed,
        playAudio: Boolean = true
    ): TtsSynthesisResult = withContext(Dispatchers.Default) {
        val short = normalizeLang(langCode)
        if (!isVoicePackInstalled(context, short)) {
            return@withContext TtsSynthesisResult(
                success = false,
                language = short,
                errorMessage = "Offline ${languageDisplayName(short)} TTS voice pack is not installed."
            )
        }

        val cleanText = prepareAgriculturalSpeechText(text, short)
        if (cleanText.isBlank()) {
            return@withContext TtsSynthesisResult(
                success = false,
                language = short,
                errorMessage = "Empty speech text."
            )
        }

        mutex.withLock {
            val startMs = SystemClock.elapsedRealtime()
            try {
                val tts = ensureInitialized(context, short)
                    ?: return@withContext TtsSynthesisResult(
                        success = false,
                        language = short,
                        errorMessage = "Failed to initialize sherpa-onnx VITS TTS for $short."
                    )

                val audio = tts.generate(cleanText, sid = 0, speed = speed.coerceIn(0.6f, 1.5f))
                val synthMs = (SystemClock.elapsedRealtime() - startMs).coerceAtLeast(1L)
                val samples = audio.samples
                val sampleRate = audio.sampleRate

                if (samples.isEmpty() || sampleRate <= 0) {
                    return@withContext TtsSynthesisResult(
                        success = false,
                        language = short,
                        errorMessage = "TTS generated empty audio buffer."
                    )
                }

                if (playAudio) {
                    playFloatPcm(samples, sampleRate)
                }

                TtsSynthesisResult(
                    success = true,
                    language = short,
                    sampleRate = sampleRate,
                    sampleCount = samples.size,
                    firstAudioLatencyMs = synthMs,
                    totalSynthesisMs = synthMs
                )
            } catch (t: Throwable) {
                Log.e(TAG, "Offline TTS synthesis failed for $short: ${t.message}", t)
                updateStatus(short, TtsPackStatus.FAILED)
                TtsSynthesisResult(
                    success = false,
                    language = short,
                    errorMessage = t.message ?: "Offline TTS synthesis error"
                )
            }
        }
    }

    suspend fun testVoice(context: Context, langCode: String): TtsSynthesisResult {
        val short = normalizeLang(langCode)
        val testSentence = when (short) {
            "te" -> "నమస్కారం రైతు సోదరా, బోల్ కిసాన్ ఆఫ్‌లైన్ వాయిస్ సిద్ధంగా ఉంది."
            "hi" -> "नमस्ते किसान भाई, बोल किसान ऑफ़लाइन आवाज़ तैयार है।"
            else -> "Hello farmer, Bol Kisan offline agricultural voice is ready."
        }
        return speakOffline(context, testSentence, short, playAudio = true)
    }

    fun stopPlayback() {
        try {
            activeTrack?.pause()
            activeTrack?.flush()
            activeTrack?.release()
        } catch (_: Exception) {}
        activeTrack = null
    }

    suspend fun releaseTts() = withContext(Dispatchers.Default) {
        mutex.withLock {
            stopPlayback()
            try {
                activeTts?.release()
            } catch (_: Exception) {}
            activeTts = null
            activeLang = null
        }
    }

    private fun ensureInitialized(context: Context, shortLang: String): OfflineTts? {
        if (activeTts != null && activeLang == shortLang) {
            return activeTts
        }
        try {
            activeTts?.release()
        } catch (_: Exception) {}
        activeTts = null
        activeLang = null

        val dir = getLanguageDir(context, shortLang)
        val onnxFile = dir.listFiles()?.firstOrNull { it.extension == "onnx" } ?: return null
        val tokensFile = File(dir, "tokens.txt")
        val espeakDir = File(dir, "espeak-ng-data").takeIf { it.exists() } ?: getSharedEspeakDir(context)
        if (!tokensFile.exists() || !espeakDir.exists()) return null

        val vitsConfig = OfflineTtsVitsModelConfig().apply {
            model = onnxFile.absolutePath
            tokens = tokensFile.absolutePath
            dataDir = espeakDir.absolutePath
        }
        val modelConfig = OfflineTtsModelConfig().apply {
            vits = vitsConfig
            numThreads = 2
            debug = false
        }
        val config = OfflineTtsConfig().apply {
            model = modelConfig
        }
        val tts = OfflineTts(assetManager = null, config = config)
        activeTts = tts
        activeLang = shortLang
        updateStatus(shortLang, TtsPackStatus.READY)
        return tts
    }

    private fun playFloatPcm(samples: FloatArray, sampleRate: Int) {
        stopPlayback()
        val pcm16 = ShortArray(samples.size) { i ->
            (samples[i].coerceIn(-1f, 1f) * 32767f).toInt().toShort()
        }
        val minBuf = AudioTrack.getMinBufferSize(
            sampleRate,
            AudioFormat.CHANNEL_OUT_MONO,
            AudioFormat.ENCODING_PCM_16BIT
        ).coerceAtLeast(4096)

        val track = AudioTrack.Builder()
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build()
            )
            .setAudioFormat(
                AudioFormat.Builder()
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setSampleRate(sampleRate)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                    .build()
            )
            .setBufferSizeInBytes(minBuf)
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build()

        activeTrack = track
        track.play()
        var offset = 0
        while (offset < pcm16.size) {
            val chunk = minOf(4096, pcm16.size - offset)
            track.write(pcm16, offset, chunk)
            offset += chunk
        }
    }

    private fun normalizeLang(langCode: String): String {
        val l = langCode.lowercase()
        return when {
            l.startsWith("te") -> "te"
            l.startsWith("hi") -> "hi"
            else -> "en"
        }
    }

    private fun languageDisplayName(shortLang: String): String = when (shortLang) {
        "te" -> "Telugu"
        "hi" -> "Hindi"
        else -> "English"
    }
}
