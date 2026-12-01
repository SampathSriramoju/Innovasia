package com.bolkisan.farmer

import com.bolkisan.farmer.data.remote.models.DiseaseDiagnosisDto
import com.bolkisan.farmer.domain.vision.OfflineVisionModelManager
import com.bolkisan.farmer.domain.vision.SmolVlmVisionAnalyzer
import com.bolkisan.farmer.domain.vision.VisionModeIndicator
import org.junit.Assert.*
import org.junit.Test
import java.io.File

class OfflineVisionPipelineTest {

    @Test
    fun `healthy leaf VLM output is never diagnosed as diseased`() {
        val json = """
            {
              "is_plant": true,
              "is_blurry": false,
              "is_unrelated": false,
              "is_healthy": true,
              "crop": "Tomato",
              "visual_observations": ["uniform green leaf blade", "no spots or lesions"],
              "suspected_disease": [],
              "uncertainty_reason": null
            }
        """.trimIndent()

        val obs = SmolVlmVisionAnalyzer.parseObservationOutput(json, cropHint = "Tomato")
        assertTrue(obs.isPlant)
        assertFalse(obs.isBlurry)
        assertFalse(obs.isUnrelated)
        assertTrue(obs.isHealthy)
        assertEquals("Tomato", obs.crop)
        assertTrue(obs.suspectedDiseases.isEmpty())
    }

    @Test
    fun `unrelated soil photograph is rejected as non-plant`() {
        val json = """
            {
              "is_plant": false,
              "is_blurry": false,
              "is_unrelated": true,
              "is_healthy": false,
              "crop": "Unknown",
              "visual_observations": ["dry brown soil surface", "no green foliage"],
              "suspected_disease": [],
              "uncertainty_reason": "Subject is soil, not a crop leaf."
            }
        """.trimIndent()

        val obs = SmolVlmVisionAnalyzer.parseObservationOutput(json, cropHint = "")
        assertFalse(obs.isPlant)
        assertTrue(obs.isUnrelated)
        assertTrue(obs.suspectedDiseases.isEmpty())
    }

    @Test
    fun `blurry photograph triggers quality rejection`() {
        val json = """
            {
              "is_plant": true,
              "is_blurry": true,
              "is_unrelated": false,
              "is_healthy": false,
              "crop": "Cotton",
              "visual_observations": ["severe motion blur, leaf margins indistinct"],
              "suspected_disease": [],
              "uncertainty_reason": "Image is too blurry"
            }
        """.trimIndent()

        val obs = SmolVlmVisionAnalyzer.parseObservationOutput(json, cropHint = "Cotton")
        assertTrue(obs.isBlurry)
        assertTrue(obs.suspectedDiseases.isEmpty())
    }

    @Test
    fun `unsupported unknown disease is NOT forced into supported class`() {
        val json = """
            {
              "is_plant": true,
              "is_blurry": false,
              "is_unrelated": false,
              "is_healthy": false,
              "crop": "Tomato",
              "visual_observations": ["unusual purple streaking on stem"],
              "suspected_disease": ["Rare Exotic Stem Syndrome"],
              "uncertainty_reason": "Not a recognized supported class"
            }
        """.trimIndent()

        val obs = SmolVlmVisionAnalyzer.parseObservationOutput(json, cropHint = "Tomato")
        assertTrue("Unknown disease must be filtered out, not forced", obs.suspectedDiseases.isEmpty())
        assertNotNull(obs.uncertaintyReason)
    }

    @Test
    fun `supported crops Cotton Rice Chilli Tomato Groundnut parse cleanly`() {
        val cases = listOf(
            "Cotton" to "Cotton Bacterial Blight",
            "Rice" to "Rice Blast",
            "Chilli" to "Chilli Thrips Damage",
            "Tomato" to "Tomato Early Blight",
            "Groundnut" to "Groundnut Tikka Leaf Spot"
        )
        for ((crop, disease) in cases) {
            val json = """
                {
                  "is_plant": true,
                  "is_blurry": false,
                  "is_unrelated": false,
                  "is_healthy": false,
                  "crop": "$crop",
                  "visual_observations": ["lesions visible on $crop leaf"],
                  "suspected_disease": ["$disease"],
                  "uncertainty_reason": null
                }
            """.trimIndent()
            val obs = SmolVlmVisionAnalyzer.parseObservationOutput(json, cropHint = crop)
            assertEquals(crop, obs.crop)
            assertEquals(listOf(disease), obs.suspectedDiseases)
            assertFalse(obs.isHealthy)
        }
    }

    @Test
    fun `mode indicator resolves all four states accurately without silent switching`() {
        assertEquals(
            VisionModeIndicator.ONLINE_VISION,
            OfflineVisionModelManager.resolveVisionMode(
                isOnline = true, isGeminiVisionAvailable = true, isOfflineVisionReady = false
            )
        )
        assertEquals(
            VisionModeIndicator.OFFLINE_VISION,
            OfflineVisionModelManager.resolveVisionMode(
                isOnline = false, isGeminiVisionAvailable = false, isOfflineVisionReady = true
            )
        )
        assertEquals(
            VisionModeIndicator.OFFLINE_IMAGE_ANALYSIS_UNAVAILABLE,
            OfflineVisionModelManager.resolveVisionMode(
                isOnline = false, isGeminiVisionAvailable = false, isOfflineVisionReady = false
            )
        )
        assertEquals(
            VisionModeIndicator.IMAGE_ANALYSIS_PENDING,
            OfflineVisionModelManager.resolveVisionMode(
                isOnline = false, isGeminiVisionAvailable = false, isOfflineVisionReady = false, hasPendingQueuedPhoto = true
            )
        )
    }

    @Test
    fun `SHA-256 verification detects corrupted or mismatched files`() {
        val temp = File.createTempFile("bolkisan_vision_test_", ".bin")
        try {
            temp.writeText("corrupted-model-bytes")
            assertFalse(
                OfflineVisionModelManager.verifySha256(
                    temp,
                    OfflineVisionModelManager.metadata.expectedSha256
                )
            )
        } finally {
            temp.delete()
        }
    }

    @Test
    fun `structured DiseaseDiagnosisDto does not fabricate confidence when null`() {
        val dto = DiseaseDiagnosisDto(
            status = "diagnosed",
            mode = "OFFLINE_VISION",
            diseaseName = "Tomato Early Blight",
            cropName = "Tomato",
            confidence = null,
            visualObservations = listOf("concentric brown rings"),
            suspectedDiseases = listOf("Tomato Early Blight"),
            uncertaintyReason = null,
            requiresOfficer = false
        )
        assertNull(dto.confidence)
        assertEquals("OFFLINE_VISION", dto.mode)
        assertEquals(1, dto.visualObservations?.size)
    }
}
