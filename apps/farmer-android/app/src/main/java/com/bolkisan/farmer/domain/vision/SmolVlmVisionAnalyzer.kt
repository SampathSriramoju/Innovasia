package com.bolkisan.farmer.domain.vision

import android.content.Context
import android.graphics.Bitmap
import android.os.SystemClock
import android.util.Log
import com.bolkisan.farmer.domain.OfflineInferenceEngine
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Content
import com.google.ai.edge.litertlm.Contents
import com.google.ai.edge.litertlm.Conversation
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.Message
import com.google.ai.edge.litertlm.MessageCallback
import com.google.gson.Gson
import com.google.gson.JsonObject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

data class SmolVlmObservation(
    val isPlant: Boolean,
    val isBlurry: Boolean,
    val isUnrelated: Boolean,
    val isHealthy: Boolean,
    val crop: String,
    val visualObservations: List<String>,
    val suspectedDiseases: List<String>,
    val uncertaintyReason: String?,
    val rawOutput: String,
    val modelInitMs: Long,
    val inferenceMs: Long,
    val backendUsed: String
)

/**
 * Genuine On-Device Multimodal Vision Analyzer powered by SmolVLM2-500M via Google LiteRT-LM.
 *
 * Enforces sequential memory lifecycle:
 * 1. Unloads Qwen3-0.6B before loading SmolVLM2-500M.
 * 2. Passes actual decoded RGB image bytes to SmolVLM2-500M via Content.ImageBytes.
 * 3. Extracts structured visual observations without fabricating confidence values.
 * 4. Closes SmolVLM2-500M immediately after inference so Qwen3-0.6B can load for RAG explanation.
 */
object SmolVlmVisionAnalyzer {

    private const val TAG = "SmolVlmVisionAnalyzer"
    private val mutex = Mutex()
    private val gson = Gson()

    val SUPPORTED_DISEASES = setOf(
        "cotton bacterial blight",
        "cotton bollworm damage",
        "cotton leaf curl",
        "tomato early blight",
        "tomato late blight",
        "tomato leaf mold",
        "tomato septoria leaf spot",
        "tomato yellow leaf curl virus",
        "chilli anthracnose",
        "chilli leaf curl",
        "chilli thrips damage",
        "rice blast",
        "rice sheath blight",
        "rice bacterial leaf blight",
        "rice brown spot",
        "groundnut tikka leaf spot",
        "groundnut rust",
        "groundnut collar rot",
        "maize cercospora leaf spot",
        "maize common rust",
        "maize northern leaf blight"
    )

    fun encodeBitmapForVlm(bitmap: Bitmap, maxDim: Int = 512): ByteArray {
        val scale = if (bitmap.width > maxDim || bitmap.height > maxDim) {
            maxDim.toFloat() / maxOf(bitmap.width, bitmap.height).toFloat()
        } else 1f
        val scaled = if (scale < 1f) {
            Bitmap.createScaledBitmap(
                bitmap,
                (bitmap.width * scale).toInt().coerceAtLeast(1),
                (bitmap.height * scale).toInt().coerceAtLeast(1),
                true
            )
        } else {
            bitmap
        }
        val out = ByteArrayOutputStream()
        scaled.compress(Bitmap.CompressFormat.JPEG, 88, out)
        if (scaled !== bitmap) {
            scaled.recycle()
        }
        return out.toByteArray()
    }

    fun buildVisionPrompt(cropHint: String, plantPart: String, farmerNotes: String): String {
        val hintText = if (cropHint.isNotBlank()) "Farmer selected crop: $cropHint." else "Crop not specified."
        val notesText = if (farmerNotes.isNotBlank()) "Farmer notes: $farmerNotes." else ""
        return """
            You are an agricultural visual inspection assistant. Examine ONLY what is visible in this photograph.
            $hintText Plant part: $plantPart. $notesText

            Rules:
            1. If the image is NOT a plant/crop (e.g. soil only, hand, wall, tool, sky), set "is_plant": false and "is_unrelated": true.
            2. If the image is too blurry or dark to see leaf details, set "is_blurry": true.
            3. If the crop foliage is clean green with no lesions, spots, curling, or pest damage, set "is_healthy": true and "suspected_disease": [].
            4. Do NOT guess a disease if symptoms are unclear; instead set "suspected_disease": [] and explain in "uncertainty_reason".
            5. Only list diseases among supported classes if visual evidence matches: Cotton (Bacterial Blight, Bollworm Damage, Leaf Curl), Tomato (Early Blight, Late Blight, Leaf Mold, Septoria Leaf Spot, Yellow Leaf Curl Virus), Chilli (Anthracnose, Leaf Curl, Thrips Damage), Rice (Blast, Sheath Blight, Bacterial Leaf Blight, Brown Spot), Groundnut (Tikka Leaf Spot, Rust, Collar Rot), Maize (Cercospora Leaf Spot, Common Rust, Northern Leaf Blight).

            Respond strictly in valid JSON with these exact keys:
            {
              "is_plant": true,
              "is_blurry": false,
              "is_unrelated": false,
              "is_healthy": false,
              "crop": "Tomato",
              "visual_observations": ["brown concentric ring spots on lower leaf", "yellowing halo around lesions"],
              "suspected_disease": ["Tomato Early Blight"],
              "uncertainty_reason": null
            }
        """.trimIndent()
    }

    suspend fun analyzeImageWithSmolVlm(
        context: Context,
        imageBytes: ByteArray,
        visionModelFile: File,
        cropHint: String,
        plantPart: String = "leaf",
        farmerNotes: String = ""
    ): Result<SmolVlmObservation> = withContext(Dispatchers.Default) {
        if (!visionModelFile.exists()) {
            return@withContext Result.failure(IllegalStateException("SmolVLM2-500M model file missing."))
        }

        // Unload Qwen3-0.6B before loading SmolVLM2-500M so they don't occupy RAM simultaneously
        OfflineInferenceEngine.getInstance(context).releaseEngineForMemoryPressure()

        mutex.withLock {
            var engine: Engine? = null
            var conversation: Conversation? = null
            var backendUsed = "GPU"
            val initStart = SystemClock.elapsedRealtime()
            try {
                Log.i(TAG, "[SmolVLM2] Loading local vision model from ${visionModelFile.absolutePath}")
                engine = try {
                    val gpuCfg = EngineConfig(
                        modelPath = visionModelFile.absolutePath,
                        backend = Backend.CPU(),
                        visionBackend = Backend.GPU(),
                        maxNumTokens = 2048,
                        maxNumImages = 1
                    )
                    Engine(gpuCfg).also { it.initialize() }
                } catch (gpuErr: Throwable) {
                    Log.w(TAG, "[SmolVLM2] GPU vision backend unavailable (${gpuErr.message}), falling back to CPU.")
                    backendUsed = "CPU"
                    val cpuCfg = EngineConfig(
                        modelPath = visionModelFile.absolutePath,
                        backend = Backend.CPU(),
                        visionBackend = Backend.CPU(),
                        maxNumTokens = 2048,
                        maxNumImages = 1
                    )
                    Engine(cpuCfg).also { it.initialize() }
                }
                val initMs = (SystemClock.elapsedRealtime() - initStart).coerceAtLeast(1L)
                Log.i(TAG, "[SmolVLM2] Model loaded locally in ${initMs}ms using $backendUsed")

                conversation = engine!!.createConversation()
                val prompt = buildVisionPrompt(cropHint, plantPart, farmerNotes)

                Log.i(TAG, "[SmolVLM2] Image bytes prepared (${imageBytes.size} bytes). Executing vision inference...")
                val inferStart = SystemClock.elapsedRealtime()
                val contents = Contents.of(
                    Content.ImageBytes(imageBytes),
                    Content.Text(prompt)
                )

                val sb = StringBuilder()
                val latch = CountDownLatch(1)
                var asyncError: Throwable? = null

                conversation.sendMessageAsync(contents, object : MessageCallback {
                    override fun onMessage(message: Message) {
                        sb.append(message.toString())
                    }

                    override fun onDone() {
                        latch.countDown()
                    }

                    override fun onError(throwable: Throwable) {
                        asyncError = throwable
                        latch.countDown()
                    }
                })

                val completed = latch.await(45, TimeUnit.SECONDS)
                val inferMs = (SystemClock.elapsedRealtime() - inferStart).coerceAtLeast(1L)
                if (!completed) {
                    return@withContext Result.failure(IllegalStateException("SmolVLM2 vision inference timed out after 45s."))
                }
                asyncError?.let {
                    return@withContext Result.failure(it)
                }

                val rawOutput = sb.toString().trim()
                Log.i(TAG, "[SmolVLM2] Vision inference executed in ${inferMs}ms. Output received (${rawOutput.length} chars).")
                val parsed = parseObservationOutput(rawOutput, cropHint, initMs, inferMs, backendUsed)
                Result.success(parsed)
            } catch (t: Throwable) {
                Log.e(TAG, "[SmolVLM2] Vision inference failed: ${t.message}", t)
                Result.failure(t)
            } finally {
                try { conversation?.close() } catch (_: Exception) {}
                try { engine?.close() } catch (_: Exception) {}
                Log.i(TAG, "[SmolVLM2] Released local vision model from RAM.")
            }
        }
    }

    /**
     * Parses structured JSON output from SmolVLM2-500M, with safe fallback for semi-structured VLM text.
     * Never invents diseases or fabricates confidence values.
     */
    fun parseObservationOutput(
        rawOutput: String,
        cropHint: String,
        initMs: Long = 0L,
        inferMs: Long = 0L,
        backendUsed: String = "CPU"
    ): SmolVlmObservation {
        val jsonCandidate = extractFirstJsonObject(rawOutput)
        if (jsonCandidate != null) {
            try {
                val obj = gson.fromJson(jsonCandidate, JsonObject::class.java)
                val isPlant = obj.get("is_plant")?.asBoolean ?: true
                val isBlurry = obj.get("is_blurry")?.asBoolean ?: false
                val isUnrelated = obj.get("is_unrelated")?.asBoolean ?: !isPlant
                val isHealthy = obj.get("is_healthy")?.asBoolean ?: false
                val crop = obj.get("crop")?.takeIf { !it.isJsonNull }?.asString?.trim().orEmpty()
                    .ifBlank { cropHint.ifBlank { "Unknown" } }

                val observations = obj.getAsJsonArray("visual_observations")
                    ?.mapNotNull { el -> el.takeIf { !it.isJsonNull }?.asString?.trim()?.takeIf { it.isNotEmpty() } }
                    ?: emptyList()

                val suspected = obj.getAsJsonArray("suspected_disease")
                    ?.mapNotNull { el -> el.takeIf { !it.isJsonNull }?.asString?.trim()?.takeIf { it.isNotEmpty() } }
                    ?.filter { candidate ->
                        val norm = candidate.lowercase()
                        SUPPORTED_DISEASES.any { sup -> norm.contains(sup) || sup.contains(norm) }
                    }
                    ?: emptyList()

                val uncertainty = obj.get("uncertainty_reason")?.takeIf { !it.isJsonNull }?.asString?.trim()
                    ?.takeIf { it.isNotEmpty() && !it.equals("null", ignoreCase = true) }

                return SmolVlmObservation(
                    isPlant = isPlant,
                    isBlurry = isBlurry,
                    isUnrelated = isUnrelated,
                    isHealthy = isHealthy && suspected.isEmpty(),
                    crop = crop,
                    visualObservations = observations,
                    suspectedDiseases = suspected,
                    uncertaintyReason = uncertainty,
                    rawOutput = rawOutput,
                    modelInitMs = initMs,
                    inferenceMs = inferMs,
                    backendUsed = backendUsed
                )
            } catch (e: Exception) {
                Log.w(TAG, "JSON parse fallback for SmolVLM2 output: ${e.message}")
            }
        }

        // Semi-structured text fallback (never forces unknown disease)
        val lower = rawOutput.lowercase()
        val isUnrelated = lower.contains("not a plant") || lower.contains("soil only") || lower.contains("unrelated")
        val isBlurry = lower.contains("blurry") || lower.contains("out of focus") || lower.contains("too dark")
        val isHealthy = !isUnrelated && !isBlurry && lower.contains("healthy") && !lower.contains("not healthy")
        val matchedDiseases = SUPPORTED_DISEASES.filter { lower.contains(it) }
            .map { d -> d.split(" ").joinToString(" ") { w -> w.replaceFirstChar { it.uppercase() } } }

        return SmolVlmObservation(
            isPlant = !isUnrelated,
            isBlurry = isBlurry,
            isUnrelated = isUnrelated,
            isHealthy = isHealthy && matchedDiseases.isEmpty(),
            crop = cropHint.ifBlank { "Unknown" },
            visualObservations = if (rawOutput.isNotBlank()) listOf(rawOutput.take(240)) else emptyList(),
            suspectedDiseases = matchedDiseases,
            uncertaintyReason = if (matchedDiseases.isEmpty() && !isHealthy && !isUnrelated && !isBlurry) {
                "Visual symptoms require agricultural officer verification."
            } else null,
            rawOutput = rawOutput,
            modelInitMs = initMs,
            inferenceMs = inferMs,
            backendUsed = backendUsed
        )
    }

    private fun extractFirstJsonObject(text: String): String? {
        val start = text.indexOf('{')
        val end = text.lastIndexOf('}')
        if (start >= 0 && end > start) {
            return text.substring(start, end + 1)
        }
        return null
    }
}
