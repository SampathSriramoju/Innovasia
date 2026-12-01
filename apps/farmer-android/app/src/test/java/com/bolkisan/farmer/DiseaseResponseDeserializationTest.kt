package com.bolkisan.farmer

import com.bolkisan.farmer.data.remote.models.DiseaseDiagnosisDto
import com.bolkisan.farmer.domain.OfflineSafetyGate
import com.google.gson.Gson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DiseaseResponseDeserializationTest {

    @Test
    fun `fastApi diagnosed response deserializes cleanly without NPE`() {
        val sampleJson = """
            {
              "status": "diagnosed",
              "is_escalated": false,
              "confidence": 0.98,
              "entropy": 0.25,
              "disease_name": "Early Blight",
              "crop_name": "Tomato",
              "affected_part": "leaf",
              "growth_stage": "standing_crop",
              "management_stage": "active_disease",
              "pathology_type": "Fungal",
              "pathogen": "Alternaria solani",
              "symptoms": "Concentric dark rings on lower leaves.",
              "evidence_supporting_diagnosis": "Target board concentric rings.",
              "missing_information": [],
              "model_used": "models/gemini-3.1-flash-lite",
              "treatment": "• Immediate Standing Crop Action:\n  1. Prune bottom 2-3 diseased leaves.",
              "prevention": "Seed treatment with Trichoderma harzianum.",
              "citations": ["KB04 - ICAR / PJTSAU Package of Practices"],
              "farmer_explanation": "Identified Diagnosis: Early Blight (Tomato)",
              "image_url": "/api/v1/disease/images/test.jpg",
              "image_sha256": "abc123",
              "image_dimensions": "598x400",
              "image_mime_type": "image/jpeg"
            }
        """.trimIndent()

        val dto = Gson().fromJson(sampleJson, DiseaseDiagnosisDto::class.java)
        assertNotNull(dto)
        assertEquals("diagnosed", dto.status)
        assertEquals("Early Blight", dto.diseaseName)
        assertEquals("Tomato", dto.cropName)
        assertEquals("models/gemini-3.1-flash-lite", dto.modelUsed)

        val safety = OfflineSafetyGate.validateResponse(
            query = dto.diseaseName,
            responseText = dto.treatment ?: dto.farmerExplanation ?: "",
            retrievedContext = dto.treatment ?: "",
            crop = dto.cropName ?: "",
            language = "en"
        )
        assertTrue(safety.isSafe)

        val copied = dto.copy(
            visualObservations = dto.visualObservations ?: emptyList(),
            suspectedDiseases = dto.suspectedDiseases ?: emptyList(),
            isSafe = safety.isSafe
        )
        assertEquals("Early Blight", copied.diseaseName)
    }
}
