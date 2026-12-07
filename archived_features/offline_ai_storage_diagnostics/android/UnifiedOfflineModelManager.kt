package com.bolkisan.farmer.domain

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.util.Log
import com.bolkisan.farmer.domain.asr.IndicOfflineAsrManager
import com.bolkisan.farmer.domain.vision.OfflineVisionModelManager
import com.bolkisan.farmer.domain.vision.VisionModelStatus
import com.bolkisan.farmer.domain.voice.LocalOfflineTtsEngine
import com.bolkisan.farmer.domain.voice.TtsPackStatus
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import org.apache.commons.compress.archivers.tar.TarArchiveInputStream
import org.apache.commons.compress.compressors.bzip2.BZip2CompressorInputStream
import java.io.BufferedInputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

enum class ComponentInstallStatus {
    NOT_INSTALLED,
    DOWNLOADING,
    VERIFYING,
    INITIALIZING,
    READY,
    FAILED,
    UNSUPPORTED_DEVICE,
    INSUFFICIENT_MEMORY
}

enum class OfflineComponentId {
    TEXT_AI_QWEN3,
    ASR_TELUGU,
    ASR_HINDI,
    ASR_ENGLISH,
    TTS_TELUGU,
    TTS_HINDI,
    TTS_ENGLISH,
    VISION_SMOLVLM2
}

data class OfflineComponentState(
    val id: OfflineComponentId,
    val displayName: String,
    val sizeBytes: Long,
    val expectedSha256: String,
    val license: String,
    val status: ComponentInstallStatus,
    val progress: Float = 0f,
    val isVerified: Boolean = false,
    val isRuntimeCompatible: Boolean = true,
    val isInitialized: Boolean = false,
    val errorMessage: String? = null
)

/**
 * Unified 8-Component Offline Model Manager for Bol Kisan (Phase 4 & 5).
 *
 * Manages independent lifecycle, download progress, SHA-256 verification, atomic installation,
 * Wi-Fi preference, and error states for:
 * 1. Agricultural AI Model (Qwen3-0.6B INT4)
 * 2. Telugu Speech Recognition (IndicConformer INT8)
 * 3. Hindi Speech Recognition (IndicConformer INT8)
 * 4. English Speech Recognition (FastConformer CTC INT8)
 * 5. Telugu Speech Generation (Piper VITS te_IN-maya-medium)
 * 6. Hindi Speech Generation (Piper VITS hi_IN-pratham-medium INT8)
 * 7. English Speech Generation (Piper VITS en_US-amy-low INT8)
 * 8. Offline Image Analysis (SmolVLM2-500M)
 */
object UnifiedOfflineModelManager {

    private const val TAG = "UnifiedOfflineModelMgr"

    const val TE_TTS_ONNX_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/te/te_IN/maya/medium/te_IN-maya-medium.onnx"
    const val TE_TTS_JSON_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/te/te_IN/maya/medium/te_IN-maya-medium.onnx.json"
    const val TE_TTS_ONNX_SIZE = 62_950_044L
    const val TE_TTS_ONNX_SHA256 = "c3518ad4e3ca8ea6059c1e002f3772068f634960f58b237a96ff629db1c6200e"

    const val HI_TTS_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-hi_IN-pratham-medium-int8.tar.bz2"
    const val HI_TTS_SIZE = 20_987_965L

    const val EN_TTS_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_US-amy-low-int8.tar.bz2"
    const val EN_TTS_SIZE = 21_099_246L

    private val _components = MutableStateFlow<List<OfflineComponentState>>(emptyList())
    val components: StateFlow<List<OfflineComponentState>> = _components.asStateFlow()

    private val _ttsDownloadProgress = MutableStateFlow<Map<String, Float>>(emptyMap())
    private val _componentErrors = MutableStateFlow<Map<OfflineComponentId, String?>>(emptyMap())

    @Volatile
    var preferWifiOnly: Boolean = true

    fun isWifiConnected(context: Context): Boolean {
        val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val net = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(net) ?: return false
        return caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
    }

    suspend fun refreshAllStates(context: Context): List<OfflineComponentState> = withContext(Dispatchers.IO) {
        OfflineModelManager.refreshCapabilitiesAsync(context)
        IndicOfflineAsrManager.checkDeviceAsrReadiness(context)
        LocalOfflineTtsEngine.refreshAllStatuses(context)
        OfflineVisionModelManager.refreshStatusAsync(context)
        buildSnapshot(context)
    }

    fun buildSnapshot(context: Context): List<OfflineComponentState> {
        val textCaps = OfflineModelManager.offlineCapabilitiesFlow.value
        val textStatus = mapSlmStatus(textCaps.modelStatus)
        val visionStorage = OfflineVisionModelManager.getStorageInfo(context)
        val visionStatus = mapVisionStatus(visionStorage.status)

        val asrTeReady = IndicOfflineAsrManager.isModelReady(context, IndicOfflineAsrManager.TELUGU_MODEL)
        val asrHiReady = IndicOfflineAsrManager.isModelReady(context, IndicOfflineAsrManager.HINDI_MODEL)
        val asrEnReady = IndicOfflineAsrManager.isModelReady(context, IndicOfflineAsrManager.ENGLISH_MODEL)
        val asrProgress = IndicOfflineAsrManager.downloadProgressMap.value

        val ttsTeReady = LocalOfflineTtsEngine.isVoicePackInstalled(context, "te")
        val ttsHiReady = LocalOfflineTtsEngine.isVoicePackInstalled(context, "hi")
        val ttsEnReady = LocalOfflineTtsEngine.isVoicePackInstalled(context, "en")

        val list = listOf(
            OfflineComponentState(
                id = OfflineComponentId.TEXT_AI_QWEN3,
                displayName = "1. Agricultural AI Model (Qwen3-0.6B INT4)",
                sizeBytes = OfflineModelManager.metadata.downloadSizeBytes,
                expectedSha256 = OfflineModelManager.metadata.expectedSha256,
                license = OfflineModelManager.metadata.license,
                status = textStatus,
                progress = OfflineModelManager.downloadProgress.value,
                isVerified = textCaps.isModelExtractedAndVerified,
                isRuntimeCompatible = textCaps.totalRamGb >= 4,
                isInitialized = textCaps.isEngineInitialized,
                errorMessage = _componentErrors.value[OfflineComponentId.TEXT_AI_QWEN3]
            ),
            OfflineComponentState(
                id = OfflineComponentId.ASR_TELUGU,
                displayName = "2. Telugu Speech Recognition (IndicConformer INT8)",
                sizeBytes = IndicOfflineAsrManager.TELUGU_MODEL.expectedSizeBytes,
                expectedSha256 = IndicOfflineAsrManager.TELUGU_MODEL.expectedSha256,
                license = IndicOfflineAsrManager.TELUGU_MODEL.license,
                status = mapAsrStatus(IndicOfflineAsrManager.teluguStatus.value, asrTeReady),
                progress = asrProgress["te-IN"] ?: if (asrTeReady) 1f else 0f,
                isVerified = asrTeReady,
                errorMessage = _componentErrors.value[OfflineComponentId.ASR_TELUGU]
            ),
            OfflineComponentState(
                id = OfflineComponentId.ASR_HINDI,
                displayName = "3. Hindi Speech Recognition (IndicConformer INT8)",
                sizeBytes = IndicOfflineAsrManager.HINDI_MODEL.expectedSizeBytes,
                expectedSha256 = IndicOfflineAsrManager.HINDI_MODEL.expectedSha256,
                license = IndicOfflineAsrManager.HINDI_MODEL.license,
                status = mapAsrStatus(IndicOfflineAsrManager.hindiStatus.value, asrHiReady),
                progress = asrProgress["hi-IN"] ?: if (asrHiReady) 1f else 0f,
                isVerified = asrHiReady,
                errorMessage = _componentErrors.value[OfflineComponentId.ASR_HINDI]
            ),
            OfflineComponentState(
                id = OfflineComponentId.ASR_ENGLISH,
                displayName = "4. English Speech Recognition (FastConformer INT8)",
                sizeBytes = IndicOfflineAsrManager.ENGLISH_MODEL.expectedSizeBytes,
                expectedSha256 = IndicOfflineAsrManager.ENGLISH_MODEL.expectedSha256,
                license = IndicOfflineAsrManager.ENGLISH_MODEL.license,
                status = mapAsrStatus(IndicOfflineAsrManager.englishStatus.value, asrEnReady),
                progress = asrProgress["en-IN"] ?: if (asrEnReady) 1f else 0f,
                isVerified = asrEnReady,
                errorMessage = _componentErrors.value[OfflineComponentId.ASR_ENGLISH]
            ),
            OfflineComponentState(
                id = OfflineComponentId.TTS_TELUGU,
                displayName = "5. Telugu Speech Generation (Piper VITS Maya)",
                sizeBytes = TE_TTS_ONNX_SIZE,
                expectedSha256 = TE_TTS_ONNX_SHA256,
                license = "MIT",
                status = mapTtsStatus(LocalOfflineTtsEngine.teStatus.value, ttsTeReady),
                progress = _ttsDownloadProgress.value["te"] ?: if (ttsTeReady) 1f else 0f,
                isVerified = ttsTeReady,
                errorMessage = _componentErrors.value[OfflineComponentId.TTS_TELUGU]
            ),
            OfflineComponentState(
                id = OfflineComponentId.TTS_HINDI,
                displayName = "6. Hindi Speech Generation (Piper VITS Pratham INT8)",
                sizeBytes = HI_TTS_SIZE,
                expectedSha256 = "",
                license = "MIT",
                status = mapTtsStatus(LocalOfflineTtsEngine.hiStatus.value, ttsHiReady),
                progress = _ttsDownloadProgress.value["hi"] ?: if (ttsHiReady) 1f else 0f,
                isVerified = ttsHiReady,
                errorMessage = _componentErrors.value[OfflineComponentId.TTS_HINDI]
            ),
            OfflineComponentState(
                id = OfflineComponentId.TTS_ENGLISH,
                displayName = "7. English Speech Generation (Piper VITS Amy INT8)",
                sizeBytes = EN_TTS_SIZE,
                expectedSha256 = "",
                license = "MIT",
                status = mapTtsStatus(LocalOfflineTtsEngine.enStatus.value, ttsEnReady),
                progress = _ttsDownloadProgress.value["en"] ?: if (ttsEnReady) 1f else 0f,
                isVerified = ttsEnReady,
                errorMessage = _componentErrors.value[OfflineComponentId.TTS_ENGLISH]
            ),
            OfflineComponentState(
                id = OfflineComponentId.VISION_SMOLVLM2,
                displayName = "8. Offline Image Analysis (SmolVLM2-500M)",
                sizeBytes = OfflineVisionModelManager.metadata.downloadSizeBytes,
                expectedSha256 = OfflineVisionModelManager.metadata.expectedSha256,
                license = OfflineVisionModelManager.metadata.license,
                status = visionStatus,
                progress = OfflineVisionModelManager.downloadProgress.value,
                isVerified = visionStorage.isInstalledAndVerified,
                isRuntimeCompatible = visionStorage.hardwareEligible,
                errorMessage = _componentErrors.value[OfflineComponentId.VISION_SMOLVLM2]
            )
        )
        _components.value = list
        return list
    }

    suspend fun downloadComponent(context: Context, id: OfflineComponentId, ignoreWifiPref: Boolean = false): Result<Unit> {
        if (preferWifiOnly && !ignoreWifiPref && !isWifiConnected(context)) {
            val err = "Wi-Fi preferred for large model downloads. Connect to Wi-Fi or disable Wi-Fi-only preference."
            setError(id, err)
            buildSnapshot(context)
            return Result.failure(IllegalStateException(err))
        }
        setError(id, null)
        return when (id) {
            OfflineComponentId.TEXT_AI_QWEN3 -> OfflineModelManager.downloadModel(context).map { }
            OfflineComponentId.ASR_TELUGU -> IndicOfflineAsrManager.downloadModel(context, IndicOfflineAsrManager.TELUGU_MODEL).map { }
            OfflineComponentId.ASR_HINDI -> IndicOfflineAsrManager.downloadModel(context, IndicOfflineAsrManager.HINDI_MODEL).map { }
            OfflineComponentId.ASR_ENGLISH -> IndicOfflineAsrManager.downloadModel(context, IndicOfflineAsrManager.ENGLISH_MODEL).map { }
            OfflineComponentId.TTS_TELUGU -> downloadTeluguTts(context)
            OfflineComponentId.TTS_HINDI -> downloadArchiveTts(context, "hi", HI_TTS_URL, HI_TTS_SIZE, OfflineComponentId.TTS_HINDI)
            OfflineComponentId.TTS_ENGLISH -> downloadArchiveTts(context, "en", EN_TTS_URL, EN_TTS_SIZE, OfflineComponentId.TTS_ENGLISH)
            OfflineComponentId.VISION_SMOLVLM2 -> OfflineVisionModelManager.downloadVisionModel(context).map { }
        }.also { res ->
            res.exceptionOrNull()?.let { setError(id, it.message) }
            buildSnapshot(context)
        }
    }

    suspend fun downloadAllRequiredVoiceModels(context: Context, ignoreWifiPref: Boolean = false): Result<Unit> {
        // Install Hindi/English TTS first so shared espeak-ng-data is extracted before Telugu TTS
        val order = listOf(
            OfflineComponentId.TEXT_AI_QWEN3,
            OfflineComponentId.TTS_HINDI,
            OfflineComponentId.TTS_ENGLISH,
            OfflineComponentId.TTS_TELUGU,
            OfflineComponentId.ASR_TELUGU,
            OfflineComponentId.ASR_HINDI,
            OfflineComponentId.ASR_ENGLISH
        )
        for (id in order) {
            val current = _components.value.firstOrNull { it.id == id }
            if (current?.status != ComponentInstallStatus.READY) {
                val res = downloadComponent(context, id, ignoreWifiPref)
                if (res.isFailure) return res
            }
        }
        return Result.success(Unit)
    }

    suspend fun removeComponent(context: Context, id: OfflineComponentId): Boolean = withContext(Dispatchers.IO) {
        val ok = when (id) {
            OfflineComponentId.TEXT_AI_QWEN3 -> OfflineModelManager.deleteModel(context)
            OfflineComponentId.ASR_TELUGU -> IndicOfflineAsrManager.deleteModel(context, IndicOfflineAsrManager.TELUGU_MODEL)
            OfflineComponentId.ASR_HINDI -> IndicOfflineAsrManager.deleteModel(context, IndicOfflineAsrManager.HINDI_MODEL)
            OfflineComponentId.ASR_ENGLISH -> IndicOfflineAsrManager.deleteModel(context, IndicOfflineAsrManager.ENGLISH_MODEL)
            OfflineComponentId.TTS_TELUGU -> {
                LocalOfflineTtsEngine.releaseTts()
                LocalOfflineTtsEngine.getLanguageDir(context, "te").deleteRecursively()
            }
            OfflineComponentId.TTS_HINDI -> {
                LocalOfflineTtsEngine.releaseTts()
                LocalOfflineTtsEngine.getLanguageDir(context, "hi").deleteRecursively()
            }
            OfflineComponentId.TTS_ENGLISH -> {
                LocalOfflineTtsEngine.releaseTts()
                LocalOfflineTtsEngine.getLanguageDir(context, "en").deleteRecursively()
            }
            OfflineComponentId.VISION_SMOLVLM2 -> OfflineVisionModelManager.deleteVisionModel(context)
        }
        setError(id, null)
        refreshAllStates(context)
        ok
    }

    private suspend fun downloadTeluguTts(context: Context): Result<Unit> = withContext(Dispatchers.IO) {
        val langDir = LocalOfflineTtsEngine.getLanguageDir(context, "te")
        val tempOnnx = File(langDir, "te_IN-maya-medium.onnx.tmp")
        val targetOnnx = File(langDir, "te_IN-maya-medium.onnx")
        val tempJson = File(langDir, "te_IN-maya-medium.onnx.json.tmp")
        val targetJson = File(langDir, "te_IN-maya-medium.onnx.json")
        val tokensFile = File(langDir, "tokens.txt")

        try {
            LocalOfflineTtsEngine.updateStatus("te", TtsPackStatus.DOWNLOADING)
            downloadFileWithProgress(TE_TTS_ONNX_URL, tempOnnx, TE_TTS_ONNX_SIZE) { p ->
                setTtsProgress("te", p)
            }
            downloadFileWithProgress(TE_TTS_JSON_URL, tempJson, 5040L) {}

            LocalOfflineTtsEngine.updateStatus("te", TtsPackStatus.VERIFYING)
            if (tempOnnx.length() != TE_TTS_ONNX_SIZE) {
                throw IllegalStateException("Telugu TTS size mismatch: got ${tempOnnx.length()}")
            }
            val sha = sha256(tempOnnx)
            if (!sha.equals(TE_TTS_ONNX_SHA256, ignoreCase = true)) {
                throw SecurityException("Telugu TTS SHA-256 mismatch: $sha")
            }

            if (targetOnnx.exists()) targetOnnx.delete()
            tempOnnx.renameTo(targetOnnx)
            if (targetJson.exists()) targetJson.delete()
            tempJson.renameTo(targetJson)

            if (!LocalOfflineTtsEngine.generateTokensTxtFromPiperJson(targetJson, tokensFile)) {
                throw IllegalStateException("Failed to generate tokens.txt for Telugu Piper TTS.")
            }

            // Ensure shared espeak-ng-data exists (downloaded via Hindi/English Piper archive)
            if (!LocalOfflineTtsEngine.getSharedEspeakDir(context).exists()) {
                val hiRes = downloadArchiveTts(context, "hi", HI_TTS_URL, HI_TTS_SIZE, OfflineComponentId.TTS_HINDI)
                if (hiRes.isFailure) {
                    throw IllegalStateException("espeak-ng-data required for Telugu TTS: ${hiRes.exceptionOrNull()?.message}")
                }
            }

            LocalOfflineTtsEngine.isVoicePackInstalled(context, "te")
            Result.success(Unit)
        } catch (e: Exception) {
            tempOnnx.delete()
            tempJson.delete()
            LocalOfflineTtsEngine.isVoicePackInstalled(context, "te")
            Result.failure(e)
        }
    }

    private suspend fun downloadArchiveTts(
        context: Context,
        shortLang: String,
        urlStr: String,
        expectedSize: Long,
        componentId: OfflineComponentId
    ): Result<Unit> = withContext(Dispatchers.IO) {
        val langDir = LocalOfflineTtsEngine.getLanguageDir(context, shortLang)
        val tempArchive = File(langDir, "tts_$shortLang.tar.bz2.tmp")
        val stagingDir = File(langDir, "extract_tmp").apply {
            deleteRecursively()
            mkdirs()
        }
        try {
            LocalOfflineTtsEngine.updateStatus(shortLang, TtsPackStatus.DOWNLOADING)
            downloadFileWithProgress(urlStr, tempArchive, expectedSize) { p ->
                setTtsProgress(shortLang, p)
            }
            LocalOfflineTtsEngine.updateStatus(shortLang, TtsPackStatus.VERIFYING)
            if (expectedSize > 0 && tempArchive.length() != expectedSize) {
                throw IllegalStateException("TTS archive size mismatch: expected $expectedSize, got ${tempArchive.length()}")
            }

            val sharedEspeak = LocalOfflineTtsEngine.getSharedEspeakDir(context)
            FileInputStream(tempArchive).use { fis ->
                BufferedInputStream(fis).use { bis ->
                    BZip2CompressorInputStream(bis).use { bzIn ->
                        TarArchiveInputStream(bzIn).use { tarIn ->
                            var entry = tarIn.nextEntry
                            while (entry != null) {
                                val entryName = entry.name
                                if (!entry.isDirectory) {
                                    val base = File(entryName).name
                                    when {
                                        entryName.contains("espeak-ng-data/") -> {
                                            val rel = entryName.substringAfter("espeak-ng-data/")
                                            val outFile = File(sharedEspeak, rel)
                                            outFile.parentFile?.mkdirs()
                                            FileOutputStream(outFile).use { tarIn.copyTo(it) }
                                        }
                                        base.endsWith(".onnx") || base == "tokens.txt" -> {
                                            val outName = if (base.endsWith(".onnx")) "model.onnx" else "tokens.txt"
                                            val outFile = File(stagingDir, outName)
                                            FileOutputStream(outFile).use { tarIn.copyTo(it) }
                                        }
                                    }
                                }
                                entry = tarIn.nextEntry
                            }
                        }
                    }
                }
            }

            stagingDir.listFiles()?.forEach { f ->
                val dest = File(langDir, f.name)
                if (dest.exists()) dest.delete()
                if (!f.renameTo(dest)) f.copyTo(dest, overwrite = true)
            }

            LocalOfflineTtsEngine.isVoicePackInstalled(context, shortLang)
            Result.success(Unit)
        } catch (e: Exception) {
            setError(componentId, e.message)
            LocalOfflineTtsEngine.isVoicePackInstalled(context, shortLang)
            Result.failure(e)
        } finally {
            tempArchive.delete()
            stagingDir.deleteRecursively()
        }
    }

    private fun downloadFileWithProgress(urlStr: String, dest: File, expectedSize: Long, onProgress: (Float) -> Unit) {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            connectTimeout = 30_000
            readTimeout = 60_000
            instanceFollowRedirects = true
            setRequestProperty("User-Agent", "BolKisan-Android/1.0")
        }
        try {
            conn.connect()
            if (conn.responseCode !in 200..299) {
                throw IllegalStateException("HTTP ${conn.responseCode}: ${conn.responseMessage}")
            }
            val totalBytes = if (conn.contentLengthLong > 0) conn.contentLengthLong else expectedSize
            conn.inputStream.use { ins ->
                FileOutputStream(dest).use { out ->
                    val buf = ByteArray(65536)
                    var read: Int
                    var total = 0L
                    while (ins.read(buf).also { read = it } != -1) {
                        out.write(buf, 0, read)
                        total += read
                        if (totalBytes > 0) {
                            onProgress((total.toFloat() / totalBytes.toFloat()).coerceIn(0f, 1f))
                        }
                    }
                    out.fd.sync()
                }
            }
        } finally {
            conn.disconnect()
        }
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        FileInputStream(file).use { fis ->
            val buf = ByteArray(65536)
            var read: Int
            while (fis.read(buf).also { read = it } != -1) {
                digest.update(buf, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    private fun setTtsProgress(shortLang: String, p: Float) {
        val m = _ttsDownloadProgress.value.toMutableMap()
        m[shortLang] = p
        _ttsDownloadProgress.value = m
    }

    private fun setError(id: OfflineComponentId, msg: String?) {
        val m = _componentErrors.value.toMutableMap()
        m[id] = msg
        _componentErrors.value = m
    }

    private fun mapSlmStatus(s: OfflineModelStatus): ComponentInstallStatus = when (s) {
        OfflineModelStatus.NOT_INSTALLED -> ComponentInstallStatus.NOT_INSTALLED
        OfflineModelStatus.DOWNLOADING, OfflineModelStatus.EXTRACTING -> ComponentInstallStatus.DOWNLOADING
        OfflineModelStatus.VERIFYING -> ComponentInstallStatus.VERIFYING
        OfflineModelStatus.INITIALIZING -> ComponentInstallStatus.INITIALIZING
        OfflineModelStatus.READY -> ComponentInstallStatus.READY
        OfflineModelStatus.FAILED -> ComponentInstallStatus.FAILED
        OfflineModelStatus.UNSUPPORTED_DEVICE -> ComponentInstallStatus.UNSUPPORTED_DEVICE
        OfflineModelStatus.INSUFFICIENT_MEMORY -> ComponentInstallStatus.INSUFFICIENT_MEMORY
    }

    private fun mapVisionStatus(s: VisionModelStatus): ComponentInstallStatus = when (s) {
        VisionModelStatus.NOT_INSTALLED -> ComponentInstallStatus.NOT_INSTALLED
        VisionModelStatus.DOWNLOADING -> ComponentInstallStatus.DOWNLOADING
        VisionModelStatus.VERIFYING -> ComponentInstallStatus.VERIFYING
        VisionModelStatus.READY -> ComponentInstallStatus.READY
        VisionModelStatus.FAILED -> ComponentInstallStatus.FAILED
        VisionModelStatus.UNSUPPORTED_DEVICE -> ComponentInstallStatus.UNSUPPORTED_DEVICE
        VisionModelStatus.INSUFFICIENT_MEMORY -> ComponentInstallStatus.INSUFFICIENT_MEMORY
    }

    private fun mapAsrStatus(s: com.bolkisan.farmer.domain.asr.AsrModelInstallStatus, ready: Boolean): ComponentInstallStatus = when {
        ready -> ComponentInstallStatus.READY
        s == com.bolkisan.farmer.domain.asr.AsrModelInstallStatus.DOWNLOADING -> ComponentInstallStatus.DOWNLOADING
        s == com.bolkisan.farmer.domain.asr.AsrModelInstallStatus.VERIFYING -> ComponentInstallStatus.VERIFYING
        s == com.bolkisan.farmer.domain.asr.AsrModelInstallStatus.FAILED -> ComponentInstallStatus.FAILED
        else -> ComponentInstallStatus.NOT_INSTALLED
    }

    private fun mapTtsStatus(s: TtsPackStatus, ready: Boolean): ComponentInstallStatus = when {
        ready -> ComponentInstallStatus.READY
        s == TtsPackStatus.DOWNLOADING -> ComponentInstallStatus.DOWNLOADING
        s == TtsPackStatus.VERIFYING -> ComponentInstallStatus.VERIFYING
        s == TtsPackStatus.FAILED -> ComponentInstallStatus.FAILED
        else -> ComponentInstallStatus.NOT_INSTALLED
    }
}
