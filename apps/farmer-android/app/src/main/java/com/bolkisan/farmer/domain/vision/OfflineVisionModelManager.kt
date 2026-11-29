package com.bolkisan.farmer.domain.vision

import android.app.ActivityManager
import android.content.Context
import android.os.StatFs
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

enum class VisionModelStatus {
    NOT_INSTALLED,
    DOWNLOADING,
    VERIFYING,
    READY,
    FAILED,
    UNSUPPORTED_DEVICE,
    INSUFFICIENT_MEMORY
}

enum class VisionModeIndicator(val label: String) {
    ONLINE_VISION("ONLINE VISION"),
    OFFLINE_VISION("OFFLINE VISION"),
    OFFLINE_IMAGE_ANALYSIS_UNAVAILABLE("OFFLINE IMAGE ANALYSIS UNAVAILABLE"),
    IMAGE_ANALYSIS_PENDING("IMAGE ANALYSIS PENDING")
}

data class VisionModelMetadata(
    val modelId: String = "smolvlm2-500m-litertlm",
    val name: String = "SmolVLM2-500M On-Device Vision",
    val version: String = "2.0.0",
    val architecture: String = "SigLIP + SmolLM2 Multimodal VLM",
    val runtime: String = "Google LiteRT-LM 0.19.1",
    val parameterCount: String = "500 Million",
    val downloadSizeBytes: Long = 363_085_824L, // Exact HF SmolVLM2-500M.litertlm size
    val requiredStorageBytes: Long = 524_288_000L, // 500 MB free space
    val minRamGb: Int = 4,
    val minFreeRamMb: Long = 750L,
    val officialSourceUrl: String = "https://huggingface.co/litert-community/SmolVLM2-500M/resolve/main/SmolVLM2-500M.litertlm",
    val expectedSha256: String = "7b432bbc0a5c54ba15ecb2f039a7711c1cfb1fe38badec01397a076b5043f74e",
    val license: String = "Apache-2.0"
)

data class VisionStorageInfo(
    val status: VisionModelStatus,
    val isInstalledAndVerified: Boolean,
    val installedFilePath: String?,
    val installedSizeBytes: Long,
    val expectedSizeBytes: Long,
    val freeStorageBytes: Long,
    val totalRamGb: Int,
    val freeRamMb: Long,
    val hardwareEligible: Boolean,
    val hardwareMessage: String
)

/**
 * Manages provisioning, SHA-256 verification, atomic installation, storage reporting,
 * and removal of the on-device multimodal vision model (SmolVLM2-500M.litertlm).
 *
 * Completely decoupled from Qwen3-0.6B's ledger and files so both models can be
 * managed independently and loaded sequentially without colliding in RAM.
 */
object OfflineVisionModelManager {

    private const val TAG = "OfflineVisionModelMgr"
    private const val MODEL_DIR = "models"
    const val VISION_VLM_FILENAME = "SmolVLM2-500M.litertlm"
    private const val VISION_VLM_TEMP_FILENAME = "SmolVLM2-500M.litertlm.tmp"

    private const val PREFS_VISION_VERIFICATION = "bolkisan_vision_verification_ledger"
    private const val KEY_SHA = "verified_sha256"
    private const val KEY_SIZE = "verified_size_bytes"
    private const val KEY_MODIFIED = "verified_last_modified"
    private const val KEY_MODEL_ID = "verified_model_id"

    val metadata = VisionModelMetadata()

    private val _visionModelStatus = MutableStateFlow(VisionModelStatus.NOT_INSTALLED)
    val visionModelStatus: StateFlow<VisionModelStatus> = _visionModelStatus.asStateFlow()

    private val _downloadProgress = MutableStateFlow(0f)
    val downloadProgress: StateFlow<Float> = _downloadProgress.asStateFlow()

    private val _statusMessage = MutableStateFlow("Offline Vision VLM not installed.")
    val statusMessage: StateFlow<String> = _statusMessage.asStateFlow()

    fun getVisionModelFile(context: Context): File {
        val dir = File(context.filesDir, MODEL_DIR).apply { mkdirs() }
        return File(dir, VISION_VLM_FILENAME)
    }

    private fun getTempFile(context: Context): File {
        val dir = File(context.filesDir, MODEL_DIR).apply { mkdirs() }
        return File(dir, VISION_VLM_TEMP_FILENAME)
    }

    fun markVisionModelVerified(context: Context, file: File, sha256: String) {
        val prefs = context.getSharedPreferences(PREFS_VISION_VERIFICATION, Context.MODE_PRIVATE)
        prefs.edit()
            .putString(KEY_SHA, sha256)
            .putLong(KEY_SIZE, file.length())
            .putLong(KEY_MODIFIED, file.lastModified())
            .putString(KEY_MODEL_ID, metadata.modelId)
            .apply()
    }

    fun clearVerificationRecord(context: Context) {
        context.getSharedPreferences(PREFS_VISION_VERIFICATION, Context.MODE_PRIVATE)
            .edit().clear().apply()
    }

    fun isVisionModelVerifiedCached(context: Context): Boolean {
        val file = getVisionModelFile(context)
        if (!file.exists() || file.length() != metadata.downloadSizeBytes) {
            return false
        }
        val prefs = context.getSharedPreferences(PREFS_VISION_VERIFICATION, Context.MODE_PRIVATE)
        val recordedSha = prefs.getString(KEY_SHA, null)
        val recordedSize = prefs.getLong(KEY_SIZE, -1L)
        val recordedModified = prefs.getLong(KEY_MODIFIED, -1L)
        val recordedId = prefs.getString(KEY_MODEL_ID, null)

        return recordedSha.equals(metadata.expectedSha256, ignoreCase = true) &&
            recordedSize == file.length() &&
            recordedModified == file.lastModified() &&
            recordedId == metadata.modelId
    }

    /**
     * Verifies whether SmolVLM2-500M is installed, exact size, and SHA-256 verified.
     * Never performs 346MB hashing on the main UI thread.
     */
    fun isGenuineVisionModelInstalled(context: Context, forceRecheckHash: Boolean = false): Boolean {
        val file = getVisionModelFile(context)
        if (!file.exists() || file.length() != metadata.downloadSizeBytes) {
            return false
        }
        if (!forceRecheckHash && isVisionModelVerifiedCached(context)) {
            return true
        }
        if (android.os.Looper.myLooper() == android.os.Looper.getMainLooper() && !forceRecheckHash) {
            Log.w(TAG, "isGenuineVisionModelInstalled called on main thread without ledger; deferring.")
            return false
        }
        val hashOk = verifySha256(file, metadata.expectedSha256)
        if (hashOk) {
            markVisionModelVerified(context, file, metadata.expectedSha256)
        }
        return hashOk
    }

    fun verifySha256(file: File, expectedSha: String): Boolean {
        if (!file.exists() || file.length() == 0L) return false
        return try {
            val digest = MessageDigest.getInstance("SHA-256")
            val buffer = ByteArray(128 * 1024)
            FileInputStream(file).use { fis ->
                var read: Int
                while (fis.read(buffer).also { read = it } != -1) {
                    digest.update(buffer, 0, read)
                }
            }
            val hex = digest.digest().joinToString("") { "%02x".format(it) }
            hex.equals(expectedSha, ignoreCase = true)
        } catch (e: Exception) {
            Log.e(TAG, "Vision model SHA-256 verification failed: ${e.message}", e)
            false
        }
    }

    fun checkHardwareSuitability(context: Context): Pair<Boolean, String> {
        val actManager = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val memInfo = ActivityManager.MemoryInfo()
        actManager.getMemoryInfo(memInfo)

        val totalMemBytes = memInfo.totalMem
        val freeRamMb = memInfo.availMem / (1024 * 1024)
        if (totalMemBytes < 3_400_000_000L) {
            return Pair(
                false,
                "Device RAM (${String.format("%.2f", totalMemBytes / (1024.0 * 1024.0 * 1024.0))} GB) is below 4GB-tier minimum for SmolVLM2-500M."
            )
        }
        if (memInfo.lowMemory || freeRamMb < metadata.minFreeRamMb) {
            return Pair(
                false,
                "Low available RAM (${freeRamMb} MB free, requires ${metadata.minFreeRamMb} MB). Close other apps or use online diagnosis."
            )
        }
        val freeStorage = getAvailableStorageBytes(context)
        val installed = getVisionModelFile(context).exists()
        if (!installed && freeStorage < metadata.requiredStorageBytes) {
            return Pair(
                false,
                "Insufficient storage (${freeStorage / (1024 * 1024)} MB free, requires ${metadata.requiredStorageBytes / (1024 * 1024)} MB)."
            )
        }
        return Pair(true, "Device meets SmolVLM2-500M requirements.")
    }

    fun getAvailableStorageBytes(context: Context): Long {
        return try {
            val stat = StatFs(context.filesDir.path)
            stat.availableBytes
        } catch (_: Exception) {
            0L
        }
    }

    fun getStorageInfo(context: Context): VisionStorageInfo {
        val actManager = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val memInfo = ActivityManager.MemoryInfo()
        actManager.getMemoryInfo(memInfo)
        val totalRamGb = Math.round(memInfo.totalMem.toDouble() / (1024.0 * 1024.0 * 1024.0)).toInt().coerceAtLeast(1)
        val freeRamMb = memInfo.availMem / (1024 * 1024)
        val file = getVisionModelFile(context)
        val installedAndVerified = isVisionModelVerifiedCached(context)
        val (hwOk, hwMsg) = checkHardwareSuitability(context)
        val status = when {
            _visionModelStatus.value in listOf(VisionModelStatus.DOWNLOADING, VisionModelStatus.VERIFYING) -> _visionModelStatus.value
            installedAndVerified && hwOk -> VisionModelStatus.READY
            installedAndVerified && !hwOk -> VisionModelStatus.INSUFFICIENT_MEMORY
            file.exists() && file.length() != metadata.downloadSizeBytes -> VisionModelStatus.FAILED
            !hwOk && totalRamGb < 4 -> VisionModelStatus.UNSUPPORTED_DEVICE
            else -> VisionModelStatus.NOT_INSTALLED
        }
        _visionModelStatus.value = status
        return VisionStorageInfo(
            status = status,
            isInstalledAndVerified = installedAndVerified,
            installedFilePath = if (file.exists()) file.absolutePath else null,
            installedSizeBytes = if (file.exists()) file.length() else 0L,
            expectedSizeBytes = metadata.downloadSizeBytes,
            freeStorageBytes = getAvailableStorageBytes(context),
            totalRamGb = totalRamGb,
            freeRamMb = freeRamMb,
            hardwareEligible = hwOk,
            hardwareMessage = hwMsg
        )
    }

    suspend fun refreshStatusAsync(context: Context): VisionStorageInfo = withContext(Dispatchers.IO) {
        val file = getVisionModelFile(context)
        if (file.exists() && file.length() == metadata.downloadSizeBytes && !isVisionModelVerifiedCached(context)) {
            isGenuineVisionModelInstalled(context, forceRecheckHash = true)
        }
        getStorageInfo(context)
    }

    /**
     * Downloads SmolVLM2-500M.litertlm atomically while online, verifying exact byte count and SHA-256.
     * Never called during offline inference.
     */
    suspend fun downloadVisionModel(context: Context): Result<File> = withContext(Dispatchers.IO) {
        val (hwOk, hwMsg) = checkHardwareSuitability(context)
        if (!hwOk) {
            _visionModelStatus.value = VisionModelStatus.INSUFFICIENT_MEMORY
            _statusMessage.value = hwMsg
            return@withContext Result.failure(IllegalStateException(hwMsg))
        }

        val tempFile = getTempFile(context)
        val targetFile = getVisionModelFile(context)
        var conn: HttpURLConnection? = null
        try {
            _visionModelStatus.value = VisionModelStatus.DOWNLOADING
            _downloadProgress.value = 0f
            _statusMessage.value = "Downloading SmolVLM2-500M (${metadata.downloadSizeBytes / (1024 * 1024)} MB)..."

            conn = (URL(metadata.officialSourceUrl).openConnection() as HttpURLConnection).apply {
                connectTimeout = 30_000
                readTimeout = 60_000
                instanceFollowRedirects = true
                setRequestProperty("User-Agent", "BolKisan-Android/1.0")
            }
            conn.connect()
            if (conn.responseCode !in 200..299) {
                throw IllegalStateException("HTTP ${conn.responseCode}: ${conn.responseMessage}")
            }

            val digest = MessageDigest.getInstance("SHA-256")
            var totalRead = 0L
            val buffer = ByteArray(128 * 1024)
            conn.inputStream.use { input ->
                FileOutputStream(tempFile).use { output ->
                    var read: Int
                    while (input.read(buffer).also { read = it } != -1) {
                        output.write(buffer, 0, read)
                        digest.update(buffer, 0, read)
                        totalRead += read
                        _downloadProgress.value = (totalRead.toFloat() / metadata.downloadSizeBytes.toFloat()).coerceIn(0f, 1f)
                    }
                    output.fd.sync()
                }
            }

            _visionModelStatus.value = VisionModelStatus.VERIFYING
            _statusMessage.value = "Verifying SHA-256 integrity..."

            if (totalRead != metadata.downloadSizeBytes) {
                tempFile.delete()
                throw IllegalStateException("Incomplete download: expected ${metadata.downloadSizeBytes} bytes, got $totalRead bytes.")
            }

            val shaHex = digest.digest().joinToString("") { "%02x".format(it) }
            if (!shaHex.equals(metadata.expectedSha256, ignoreCase = true)) {
                tempFile.delete()
                throw SecurityException("SHA-256 mismatch! Expected ${metadata.expectedSha256}, got $shaHex.")
            }

            if (targetFile.exists()) targetFile.delete()
            if (!tempFile.renameTo(targetFile)) {
                tempFile.copyTo(targetFile, overwrite = true)
                tempFile.delete()
            }

            markVisionModelVerified(context, targetFile, metadata.expectedSha256)
            _visionModelStatus.value = VisionModelStatus.READY
            _downloadProgress.value = 1f
            _statusMessage.value = "SmolVLM2-500M Vision READY on device."
            Result.success(targetFile)
        } catch (e: Exception) {
            tempFile.delete()
            _visionModelStatus.value = VisionModelStatus.FAILED
            _downloadProgress.value = 0f
            _statusMessage.value = "Vision model installation failed: ${e.message}"
            Log.e(TAG, "Vision model download failed", e)
            Result.failure(e)
        } finally {
            conn?.disconnect()
        }
    }

    /**
     * Imports SmolVLM2-500M.litertlm atomically from a local stream (e.g. USB sideload),
     * verifying exact byte count and SHA-256.
     */
    suspend fun importVisionModelFromStream(
        context: Context,
        inputStream: InputStream,
        expectedSize: Long = metadata.downloadSizeBytes,
        expectedSha: String = metadata.expectedSha256
    ): Result<File> = withContext(Dispatchers.IO) {
        val tempFile = getTempFile(context)
        val targetFile = getVisionModelFile(context)
        try {
            _visionModelStatus.value = VisionModelStatus.VERIFYING
            _downloadProgress.value = 0f
            _statusMessage.value = "Importing & verifying SmolVLM2-500M..."

            val digest = MessageDigest.getInstance("SHA-256")
            var totalRead = 0L
            val buffer = ByteArray(128 * 1024)
            inputStream.use { input ->
                FileOutputStream(tempFile).use { output ->
                    var read: Int
                    while (input.read(buffer).also { read = it } != -1) {
                        output.write(buffer, 0, read)
                        digest.update(buffer, 0, read)
                        totalRead += read
                        if (expectedSize > 0) {
                            _downloadProgress.value = (totalRead.toFloat() / expectedSize.toFloat()).coerceIn(0f, 1f)
                        }
                    }
                    output.fd.sync()
                }
            }

            if (totalRead != expectedSize) {
                tempFile.delete()
                throw IllegalStateException("Corrupted vision file: expected $expectedSize bytes, got $totalRead bytes.")
            }

            val shaHex = digest.digest().joinToString("") { "%02x".format(it) }
            if (!shaHex.equals(expectedSha, ignoreCase = true)) {
                tempFile.delete()
                throw SecurityException("Vision model SHA-256 mismatch: expected $expectedSha, got $shaHex.")
            }

            if (targetFile.exists()) targetFile.delete()
            if (!tempFile.renameTo(targetFile)) {
                tempFile.copyTo(targetFile, overwrite = true)
                tempFile.delete()
            }

            markVisionModelVerified(context, targetFile, expectedSha)
            _visionModelStatus.value = VisionModelStatus.READY
            _downloadProgress.value = 1f
            _statusMessage.value = "SmolVLM2-500M Vision imported and verified."
            Result.success(targetFile)
        } catch (e: Exception) {
            tempFile.delete()
            _visionModelStatus.value = VisionModelStatus.FAILED
            _downloadProgress.value = 0f
            _statusMessage.value = "Vision import failed: ${e.message}"
            Result.failure(e)
        }
    }

    fun deleteVisionModel(context: Context): Boolean {
        clearVerificationRecord(context)
        val tempDeleted = getTempFile(context).let { !it.exists() || it.delete() }
        val fileDeleted = getVisionModelFile(context).let { !it.exists() || it.delete() }
        _visionModelStatus.value = VisionModelStatus.NOT_INSTALLED
        _downloadProgress.value = 0f
        _statusMessage.value = "Offline Vision VLM removed."
        return tempDeleted && fileDeleted
    }

    fun resolveVisionMode(
        isOnline: Boolean,
        isGeminiVisionAvailable: Boolean,
        isOfflineVisionReady: Boolean,
        hasPendingQueuedPhoto: Boolean = false
    ): VisionModeIndicator {
        return when {
            hasPendingQueuedPhoto && !isOnline -> VisionModeIndicator.IMAGE_ANALYSIS_PENDING
            isOnline && isGeminiVisionAvailable -> VisionModeIndicator.ONLINE_VISION
            isOfflineVisionReady -> VisionModeIndicator.OFFLINE_VISION
            else -> VisionModeIndicator.OFFLINE_IMAGE_ANALYSIS_UNAVAILABLE
        }
    }
}
