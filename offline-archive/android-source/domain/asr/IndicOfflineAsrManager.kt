package com.bolkisan.farmer.domain.asr

import android.content.Context
import android.util.Log
import com.bolkisan.farmer.domain.voice.IvrLanguage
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
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * Model installation and execution status for Indic Offline ASR.
 */
enum class AsrModelInstallStatus {
    NOT_INSTALLED,
    CHECKING,
    DOWNLOADING,
    VERIFYING,
    INSTALLED_LOCAL,
    INSTALLED_SYSTEM_ONDEVICE,
    FAILED
}

data class IndicAsrModelSpec(
    val language: IvrLanguage,
    val modelId: String,
    val displayName: String,
    val languageCode: String, // "te-IN", "hi-IN", "en-IN"
    val architecture: String,
    val filename: String,
    val tokensUrl: String?,
    val isTarBz2Archive: Boolean = false,
    val expectedSizeBytes: Long,
    val expectedSha256: String,
    val downloadUrl: String,
    val license: String,
    val minRamGb: Int = 4,
    val targetWerCleanPct: Double = 0.0,
    val targetWerNoisyPct: Double = 0.0
)

/**
 * Central Offline Indic Speech Recognition Manager for Bol Kisan.
 *
 * Manages genuine local ONNX ASR models (AI4Bharat IndicConformer INT8 for Telugu/Hindi
 * and NeMo FastConformer CTC INT8 for English) executed via sherpa-onnx.
 * Zero dependency on Google SpeechRecognizer or Google offline voice packs.
 */
object IndicOfflineAsrManager {

    private const val TAG = "IndicOfflineAsr"
    private const val ASR_MODEL_DIR = "indic_asr_models"
    private const val PREFS_NAME = "bolkisan_indic_asr_ledger"

    private const val INDIC_CONFORMER_URL =
        "https://huggingface.co/meetsync/indic-conformer-onnx-sherpa/resolve/main/model.int8.onnx"
    private const val INDIC_CONFORMER_TOKENS_URL =
        "https://huggingface.co/meetsync/indic-conformer-onnx-sherpa/resolve/main/tokens.txt"
    private const val INDIC_CONFORMER_SIZE = 196_977_855L
    private const val INDIC_CONFORMER_SHA256 =
        "b99a01834cd1a72cd9be682a0b9543df6b152ef7dfceba88d3dbf59fbb77075d"

    val TELUGU_MODEL = IndicAsrModelSpec(
        language = IvrLanguage.TELUGU,
        modelId = "indic-asr-te-conformer-ctc",
        displayName = "Telugu IndicConformer INT8 (te-IN)",
        languageCode = "te-IN",
        architecture = "AI4Bharat IndicConformer NeMo CTC INT8",
        filename = "model.int8.onnx",
        tokensUrl = INDIC_CONFORMER_TOKENS_URL,
        isTarBz2Archive = false,
        expectedSizeBytes = INDIC_CONFORMER_SIZE,
        expectedSha256 = INDIC_CONFORMER_SHA256,
        downloadUrl = INDIC_CONFORMER_URL,
        license = "MIT"
    )

    val HINDI_MODEL = IndicAsrModelSpec(
        language = IvrLanguage.HINDI,
        modelId = "indic-asr-hi-conformer-ctc",
        displayName = "Hindi IndicConformer INT8 (hi-IN)",
        languageCode = "hi-IN",
        architecture = "AI4Bharat IndicConformer NeMo CTC INT8",
        filename = "model.int8.onnx",
        tokensUrl = INDIC_CONFORMER_TOKENS_URL,
        isTarBz2Archive = false,
        expectedSizeBytes = INDIC_CONFORMER_SIZE,
        expectedSha256 = INDIC_CONFORMER_SHA256,
        downloadUrl = INDIC_CONFORMER_URL,
        license = "MIT"
    )

    val ENGLISH_MODEL = IndicAsrModelSpec(
        language = IvrLanguage.ENGLISH,
        modelId = "indic-asr-en-fastconformer-ctc",
        displayName = "English FastConformer CTC INT8 (en-IN)",
        languageCode = "en-IN",
        architecture = "NeMo FastConformer CTC INT8",
        filename = "model.int8.onnx",
        tokensUrl = null,
        isTarBz2Archive = true,
        expectedSizeBytes = 104_402_565L,
        expectedSha256 = "", // Archive verified by exact byte size + extracted ONNX/tokens presence
        downloadUrl = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-fast-conformer-ctc-en-24500-int8.tar.bz2",
        license = "CC-BY-4.0"
    )

    private val _teluguStatus = MutableStateFlow(AsrModelInstallStatus.NOT_INSTALLED)
    val teluguStatus: StateFlow<AsrModelInstallStatus> = _teluguStatus.asStateFlow()

    private val _hindiStatus = MutableStateFlow(AsrModelInstallStatus.NOT_INSTALLED)
    val hindiStatus: StateFlow<AsrModelInstallStatus> = _hindiStatus.asStateFlow()

    // Never hardcoded READY — reflects actual physical files on disk
    private val _englishStatus = MutableStateFlow(AsrModelInstallStatus.NOT_INSTALLED)
    val englishStatus: StateFlow<AsrModelInstallStatus> = _englishStatus.asStateFlow()

    private val _downloadProgressMap = MutableStateFlow<Map<String, Float>>(emptyMap())
    val downloadProgressMap: StateFlow<Map<String, Float>> = _downloadProgressMap.asStateFlow()

    private val _statusMessage = MutableStateFlow("Checking offline ASR model packs...")
    val statusMessage: StateFlow<String> = _statusMessage.asStateFlow()

    fun specForLanguage(langCode: String): IndicAsrModelSpec = when {
        langCode.startsWith("te", ignoreCase = true) -> TELUGU_MODEL
        langCode.startsWith("hi", ignoreCase = true) -> HINDI_MODEL
        else -> ENGLISH_MODEL
    }

    fun getModelDirectory(context: Context, spec: IndicAsrModelSpec? = null): File {
        val root = File(context.filesDir, ASR_MODEL_DIR).apply { mkdirs() }
        if (spec == null) return root
        val sub = when (spec.language) {
            IvrLanguage.TELUGU -> "te"
            IvrLanguage.HINDI -> "hi"
            IvrLanguage.ENGLISH -> "en"
        }
        return File(root, sub).apply { mkdirs() }
    }

    fun getModelFile(context: Context, spec: IndicAsrModelSpec): File {
        val dir = getModelDirectory(context, spec)
        val direct = File(dir, spec.filename)
        if (direct.exists()) return direct
        return dir.listFiles()?.firstOrNull { it.extension == "onnx" } ?: direct
    }

    fun getTokensFile(context: Context, spec: IndicAsrModelSpec): File {
        return File(getModelDirectory(context, spec), "tokens.txt")
    }

    fun isModelReady(context: Context, spec: IndicAsrModelSpec): Boolean {
        val modelFile = getModelFile(context, spec)
        val tokensFile = getTokensFile(context, spec)
        if (!modelFile.exists() || modelFile.length() < 10_000_000L) return false
        if (!tokensFile.exists() || tokensFile.length() < 100L) return false

        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        val verifiedSize = prefs.getLong("verified_size_${spec.modelId}", 0L)
        val verifiedMtime = prefs.getLong("verified_mtime_${spec.modelId}", 0L)
        if (verifiedSize == modelFile.length() && verifiedMtime == modelFile.lastModified()) {
            return true
        }

        if (spec.expectedSha256.isNotBlank()) {
            val hash = calculateSha256(modelFile)
            if (hash.equals(spec.expectedSha256, ignoreCase = true)) {
                recordVerification(context, spec, modelFile, hash)
                return true
            }
            return false
        }

        // For archive-extracted English model, verify non-empty ONNX + tokens
        recordVerification(context, spec, modelFile, calculateSha256(modelFile))
        return true
    }

    private fun recordVerification(context: Context, spec: IndicAsrModelSpec, file: File, sha: String) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE).edit()
            .putString("verified_sha_${spec.modelId}", sha)
            .putLong("verified_size_${spec.modelId}", file.length())
            .putLong("verified_mtime_${spec.modelId}", file.lastModified())
            .apply()
    }

    suspend fun checkAllModels(context: Context) {
        checkDeviceAsrReadiness(context)
    }

    suspend fun downloadModel(context: Context, spec: IndicAsrModelSpec): Result<Boolean> {
        return installModel(context, spec)
    }

    fun verifyModelFile(context: Context, spec: IndicAsrModelSpec): Boolean {
        return isModelReady(context, spec)
    }

    suspend fun checkDeviceAsrReadiness(context: Context): Map<String, Boolean> = withContext(Dispatchers.IO) {
        val teReady = isModelReady(context, TELUGU_MODEL)
        val hiReady = isModelReady(context, HINDI_MODEL)
        val enReady = isModelReady(context, ENGLISH_MODEL)

        _teluguStatus.value = if (teReady) AsrModelInstallStatus.INSTALLED_LOCAL else AsrModelInstallStatus.NOT_INSTALLED
        _hindiStatus.value = if (hiReady) AsrModelInstallStatus.INSTALLED_LOCAL else AsrModelInstallStatus.NOT_INSTALLED
        _englishStatus.value = if (enReady) AsrModelInstallStatus.INSTALLED_LOCAL else AsrModelInstallStatus.NOT_INSTALLED

        mapOf(
            "te-IN" to teReady,
            "hi-IN" to hiReady,
            "en-IN" to enReady
        )
    }

    suspend fun installModel(
        context: Context,
        spec: IndicAsrModelSpec,
        sourceStream: InputStream? = null
    ): Result<Boolean> = withContext(Dispatchers.IO) {
        val langDir = getModelDirectory(context, spec)
        val targetFile = File(langDir, spec.filename)
        val tokensFile = File(langDir, "tokens.txt")
        val tempDownload = File(langDir, "${spec.filename}.download.tmp")

        try {
            updateLangStatus(spec.languageCode, AsrModelInstallStatus.DOWNLOADING)
            setProgress(spec.languageCode, 0f)
            _statusMessage.value = "Downloading ${spec.displayName}..."

            // Reuse verified shared IndicConformer ONNX between Telugu and Hindi to save 188MB bandwidth
            if (sourceStream == null && !spec.isTarBz2Archive) {
                val sibling = if (spec == TELUGU_MODEL) HINDI_MODEL else if (spec == HINDI_MODEL) TELUGU_MODEL else null
                if (sibling != null && isModelReady(context, sibling)) {
                    val siblingModel = getModelFile(context, sibling)
                    val siblingTokens = getTokensFile(context, sibling)
                    siblingModel.copyTo(tempDownload, overwrite = true)
                    siblingTokens.copyTo(File(langDir, "tokens.txt.tmp"), overwrite = true)
                    val hash = calculateSha256(tempDownload)
                    if (hash.equals(spec.expectedSha256, ignoreCase = true)) {
                        if (targetFile.exists()) targetFile.delete()
                        tempDownload.renameTo(targetFile)
                        if (tokensFile.exists()) tokensFile.delete()
                        File(langDir, "tokens.txt.tmp").renameTo(tokensFile)
                        recordVerification(context, spec, targetFile, hash)
                        updateLangStatus(spec.languageCode, AsrModelInstallStatus.INSTALLED_LOCAL)
                        setProgress(spec.languageCode, 1f)
                        _statusMessage.value = "${spec.displayName} ready (verified)."
                        return@withContext Result.success(true)
                    } else {
                        tempDownload.delete()
                    }
                }
            }

            if (sourceStream != null) {
                streamToFile(sourceStream, tempDownload, spec.expectedSizeBytes) { p ->
                    setProgress(spec.languageCode, p)
                }
            } else {
                downloadUrlToFile(spec.downloadUrl, tempDownload, spec.expectedSizeBytes) { p ->
                    setProgress(spec.languageCode, p)
                }
            }

            updateLangStatus(spec.languageCode, AsrModelInstallStatus.VERIFYING)
            _statusMessage.value = "Verifying ${spec.displayName}..."

            if (spec.isTarBz2Archive) {
                if (spec.expectedSizeBytes > 0 && tempDownload.length() != spec.expectedSizeBytes) {
                    tempDownload.delete()
                    throw IllegalStateException("Archive size mismatch: expected ${spec.expectedSizeBytes}, got ${tempDownload.length()}")
                }
                extractTarBz2OnnxAndTokens(tempDownload, langDir)
                tempDownload.delete()
                val extractedOnnx = getModelFile(context, spec)
                if (!extractedOnnx.exists() || !tokensFile.exists()) {
                    throw IllegalStateException("Extracted archive missing ONNX or tokens.txt")
                }
                recordVerification(context, spec, extractedOnnx, calculateSha256(extractedOnnx))
            } else {
                if (spec.expectedSizeBytes > 0 && tempDownload.length() != spec.expectedSizeBytes) {
                    tempDownload.delete()
                    throw IllegalStateException("Size mismatch: expected ${spec.expectedSizeBytes}, got ${tempDownload.length()}")
                }
                val hash = calculateSha256(tempDownload)
                if (spec.expectedSha256.isNotBlank() && !hash.equals(spec.expectedSha256, ignoreCase = true)) {
                    tempDownload.delete()
                    throw SecurityException("SHA-256 mismatch for ${spec.displayName}: got $hash")
                }
                spec.tokensUrl?.let { tUrl ->
                    val tempTokens = File(langDir, "tokens.txt.tmp")
                    downloadUrlToFile(tUrl, tempTokens, 73_238L) {}
                    if (tokensFile.exists()) tokensFile.delete()
                    tempTokens.renameTo(tokensFile)
                }
                if (targetFile.exists()) targetFile.delete()
                if (!tempDownload.renameTo(targetFile)) {
                    tempDownload.copyTo(targetFile, overwrite = true)
                    tempDownload.delete()
                }
                recordVerification(context, spec, targetFile, hash)
            }

            updateLangStatus(spec.languageCode, AsrModelInstallStatus.INSTALLED_LOCAL)
            setProgress(spec.languageCode, 1f)
            _statusMessage.value = "${spec.displayName} verified and READY."
            Result.success(true)
        } catch (e: Exception) {
            tempDownload.delete()
            // Retain existing valid model if update failed
            val stillValid = isModelReady(context, spec)
            updateLangStatus(
                spec.languageCode,
                if (stillValid) AsrModelInstallStatus.INSTALLED_LOCAL else AsrModelInstallStatus.FAILED
            )
            _statusMessage.value = "Failed installing ${spec.displayName}: ${e.message}"
            Log.e(TAG, "Failed installing ${spec.displayName}", e)
            Result.failure(e)
        }
    }

    private fun extractTarBz2OnnxAndTokens(archiveFile: File, targetDir: File) {
        val stagingDir = File(targetDir, "extract_tmp").apply {
            deleteRecursively()
            mkdirs()
        }
        try {
            FileInputStream(archiveFile).use { fis ->
                BufferedInputStream(fis).use { bis ->
                    BZip2CompressorInputStream(bis).use { bzIn ->
                        TarArchiveInputStream(bzIn).use { tarIn ->
                            var entry = tarIn.nextEntry
                            while (entry != null) {
                                if (!entry.isDirectory) {
                                    val baseName = File(entry.name).name
                                    if (baseName.endsWith(".onnx") || baseName == "tokens.txt") {
                                        val outName = if (baseName.endsWith(".onnx")) "model.int8.onnx" else "tokens.txt"
                                        val outFile = File(stagingDir, outName)
                                        FileOutputStream(outFile).use { out ->
                                            tarIn.copyTo(out)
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
                val dest = File(targetDir, f.name)
                if (dest.exists()) dest.delete()
                if (!f.renameTo(dest)) {
                    f.copyTo(dest, overwrite = true)
                }
            }
        } finally {
            stagingDir.deleteRecursively()
        }
    }

    private fun streamToFile(input: InputStream, dest: File, expectedSize: Long, onProgress: (Float) -> Unit) {
        input.use { ins ->
            FileOutputStream(dest).use { out ->
                val buf = ByteArray(65536)
                var read: Int
                var total = 0L
                while (ins.read(buf).also { read = it } != -1) {
                    out.write(buf, 0, read)
                    total += read
                    if (expectedSize > 0) {
                        onProgress((total.toFloat() / expectedSize.toFloat()).coerceIn(0f, 1f))
                    }
                }
                out.fd.sync()
            }
        }
    }

    private fun downloadUrlToFile(urlStr: String, dest: File, expectedSize: Long, onProgress: (Float) -> Unit) {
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
            streamToFile(conn.inputStream, dest, totalBytes, onProgress)
        } finally {
            conn.disconnect()
        }
    }

    fun deleteModel(context: Context, spec: IndicAsrModelSpec): Boolean {
        val dir = getModelDirectory(context, spec)
        val deleted = dir.deleteRecursively()
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE).edit()
            .remove("verified_sha_${spec.modelId}")
            .remove("verified_size_${spec.modelId}")
            .remove("verified_mtime_${spec.modelId}")
            .apply()
        updateLangStatus(spec.languageCode, AsrModelInstallStatus.NOT_INSTALLED)
        setProgress(spec.languageCode, 0f)
        return deleted
    }

    private fun updateLangStatus(langCode: String, status: AsrModelInstallStatus) {
        when {
            langCode.startsWith("te") -> _teluguStatus.value = status
            langCode.startsWith("hi") -> _hindiStatus.value = status
            else -> _englishStatus.value = status
        }
    }

    private fun setProgress(langCode: String, progress: Float) {
        val map = _downloadProgressMap.value.toMutableMap()
        map[langCode] = progress
        _downloadProgressMap.value = map
    }

    fun calculateSha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        FileInputStream(file).use { fis ->
            val buffer = ByteArray(65536)
            var read: Int
            while (fis.read(buffer).also { read = it } != -1) {
                digest.update(buffer, 0, read)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }
}
