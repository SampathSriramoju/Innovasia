package com.bolkisan.farmer

import com.bolkisan.farmer.data.local.entities.MandiPriceEntity
import com.bolkisan.farmer.data.remote.models.FarmerLocationResponseDto
import com.bolkisan.farmer.data.remote.models.FarmerLocationUpdateDto
import com.bolkisan.farmer.data.remote.models.OfflineSyncItemDto
import com.bolkisan.farmer.data.remote.models.TicketCreateDto
import com.bolkisan.farmer.data.remote.models.VoiceQueryDto
import com.bolkisan.farmer.presentation.mandi.BestMarketRecommendation
import com.bolkisan.farmer.util.FarmerLocation
import com.bolkisan.farmer.util.LocationHelper
import com.bolkisan.farmer.util.MandiPriceWithDistance
import com.google.gson.Gson
import org.junit.Assert.*
import org.junit.Test

/**
 * Unit Test Suite for Bol Kisan Automatic Farmer Location & Mandi Price Recommendations.
 */
class FarmerLocationAndMandiRecommendationTest {

    private val gson = Gson()

    @Test
    fun testVoiceQueryDtoWithLocationPayload() {
        val voiceQuery = VoiceQueryDto(
            queryText = "వరిలో అగ్గితెగులు మందులు ఏమిటి?",
            language = "te",
            cropName = "Paddy",
            latitude = 17.9738,
            longitude = 79.6015,
            district = "Warangal",
            state = "Telangana"
        )

        val json = gson.toJson(voiceQuery)
        assertTrue(json.contains("\"latitude\":17.9738"))
        assertTrue(json.contains("\"longitude\":79.6015"))
        assertTrue(json.contains("\"district\":\"Warangal\""))
        assertTrue(json.contains("\"state\":\"Telangana\""))

        val deserialized = gson.fromJson(json, VoiceQueryDto::class.java)
        assertEquals(17.9738, deserialized.latitude!!, 0.0001)
        assertEquals(79.6015, deserialized.longitude!!, 0.0001)
        assertEquals("Warangal", deserialized.district)
        assertEquals("Telangana", deserialized.state)
    }

    @Test
    fun testTicketCreateDtoWithGpsSnapshot() {
        val ticketDto = TicketCreateDto(
            cropName = "Chilli",
            state = "Telangana",
            district = "Warangal",
            mandal = "Geesugonda",
            village = "Dharmaram",
            escalationReason = "Severe leaf curl and black thrips resistance",
            originalQuestionTranscript = "మిరపలో ఆకుముడత నివారణ",
            priority = "high",
            clientTicketId = "OFFLINE-ESC-TEST-001",
            latitude = 17.9689,
            longitude = 79.5941,
            accuracy = 4.5f,
            timestamp = 1731456000000L
        )

        val json = gson.toJson(ticketDto)
        assertTrue(json.contains("\"latitude\":17.9689"))
        assertTrue(json.contains("\"longitude\":79.5941"))
        assertTrue(json.contains("\"accuracy\":4.5"))
        assertTrue(json.contains("\"timestamp\":1731456000000"))

        val deserialized = gson.fromJson(json, TicketCreateDto::class.java)
        assertEquals(17.9689, deserialized.latitude!!, 0.0001)
        assertEquals(79.5941, deserialized.longitude!!, 0.0001)
        assertEquals(4.5f, deserialized.accuracy!!, 0.01f)
        assertEquals(1731456000000L, deserialized.timestamp!!)
    }

    @Test
    fun testOfflineSyncItemDtoWithCoordinates() {
        val syncItem = OfflineSyncItemDto(
            clientUuid = "UUID-OFFLINE-99",
            cropName = "Cotton",
            questionText = "గులాబీ రంగు కాయతొలుచు పురుగు నివారణ?",
            imageUrl = null,
            language = "te",
            createdAtEpoch = 1731456100000L,
            conversationId = "CONV-123",
            latitude = 17.2473,
            longitude = 80.1514,
            accuracy = 5.0f,
            village = "Khammam Rural",
            district = "Khammam",
            state = "Telangana"
        )

        val json = gson.toJson(syncItem)
        assertTrue(json.contains("\"latitude\":17.2473"))
        assertTrue(json.contains("\"longitude\":80.1514"))
        assertTrue(json.contains("\"village\":\"Khammam Rural\""))
        assertTrue(json.contains("\"district\":\"Khammam\""))
    }

    @Test
    fun testFarmerLocationUpdateDtoSerialization() {
        val updateDto = FarmerLocationUpdateDto(
            latitude = 17.9738,
            longitude = 79.6015,
            accuracy = 3.2f,
            timestamp = 1731456200000L,
            village = "Enumamula",
            district = "Warangal",
            state = "Telangana"
        )

        val json = gson.toJson(updateDto)
        assertTrue(json.contains("\"latitude\":17.9738"))
        assertTrue(json.contains("\"longitude\":79.6015"))
        assertTrue(json.contains("\"accuracy\":3.2"))
        assertTrue(json.contains("\"village\":\"Enumamula\""))

        val response = FarmerLocationResponseDto(status = "success", message = "Location synchronized")
        val resJson = gson.toJson(response)
        assertTrue(resJson.contains("\"status\":\"success\""))
    }

    @Test
    fun testBestMarketRecommendationCalculation() {
        val mandi1 = MandiPriceEntity(
            id = "rec-1",
            market = "Enumamula APMC",
            district = "Warangal",
            state = "Telangana",
            commodity = "Cotton",
            variety = "Hybrid",
            grade = "FAQ",
            arrivalDate = "2026-11-13",
            minPrice = 7200.0,
            maxPrice = 7850.0,
            modalPrice = 7700.0
        )
        val mandi2 = MandiPriceEntity(
            id = "rec-2",
            market = "Jangaon APMC",
            district = "Jangaon",
            state = "Telangana",
            commodity = "Cotton",
            variety = "Hybrid",
            grade = "FAQ",
            arrivalDate = "2026-11-13",
            minPrice = 6900.0,
            maxPrice = 7300.0,
            modalPrice = 7150.0
        )
        val mandi3 = MandiPriceEntity(
            id = "rec-3",
            market = "Khammam APMC",
            district = "Khammam",
            state = "Telangana",
            commodity = "Cotton",
            variety = "Hybrid",
            grade = "FAQ",
            arrivalDate = "2026-11-13",
            minPrice = 6800.0,
            maxPrice = 7400.0,
            modalPrice = 7200.0
        )

        val list = listOf(
            MandiPriceWithDistance(mandi1, distanceKm = 12.5),
            MandiPriceWithDistance(mandi2, distanceKm = 52.0),
            MandiPriceWithDistance(mandi3, distanceKm = 108.0)
        )

        // Find best market (highest modal/max price)
        val bestItem = list.maxByOrNull { if (it.entity.modalPrice > 0) it.entity.modalPrice else it.entity.maxPrice }!!
        val validItems = list.filter { it.entity.modalPrice > 0 || it.entity.minPrice > 0 }
        val lowestItem = validItems.minByOrNull { if (it.entity.minPrice > 0) it.entity.minPrice else it.entity.modalPrice }!!

        val highestPrice = if (bestItem.entity.maxPrice > 0) bestItem.entity.maxPrice else bestItem.entity.modalPrice
        val lowestPrice = if (lowestItem.entity.minPrice > 0) lowestItem.entity.minPrice else lowestItem.entity.modalPrice
        val priceDiff = (highestPrice - lowestPrice).coerceAtLeast(0.0)

        val rec = BestMarketRecommendation(
            marketName = bestItem.entity.market,
            district = bestItem.entity.district,
            state = bestItem.entity.state,
            commodity = bestItem.entity.commodity,
            modalPrice = bestItem.entity.modalPrice,
            highestPrice = highestPrice,
            lowestPrice = lowestPrice,
            priceGain = priceDiff,
            distanceKm = bestItem.distanceKm,
            isEstimatedDistance = bestItem.isEstimatedDistance,
            bestItem = bestItem,
            lowestMarketName = lowestItem.entity.market
        )

        assertEquals("Enumamula APMC", rec.marketName)
        assertEquals(7850.0, rec.highestPrice, 0.01)
        assertEquals(7700.0, rec.modalPrice, 0.01)
        assertEquals(6800.0, rec.lowestPrice, 0.01)
        assertEquals(1050.0, rec.priceGain, 0.01) // 7850 - 6800
        assertEquals(12.5, rec.distanceKm, 0.1)
    }

    @Test
    fun testHaversineDistanceAccuracyBetweenKnownMandis() {
        // Warangal (17.9738, 79.6015) to Khammam (17.2473, 80.1514)
        val distance = LocationHelper.calculateHaversineDistance(
            17.9738, 79.6015,
            17.2473, 80.1514
        )
        // Distance is ~99.6 km (between 95 and 115 km)
        assertTrue("Distance between Warangal and Khammam APMCs should be 95-115 km (actual: $distance)", distance in 95.0..115.0)
    }

    @Test
    fun testFarmerLocationDefaultValuesAndAccuracy() {
        val location = FarmerLocation(
            latitude = 17.9738,
            longitude = 79.6015,
            villageOrTown = "Enumamula",
            district = "Warangal",
            state = "Telangana",
            accuracy = 3.5f,
            timestamp = 1731456000000L
        )

        assertEquals(17.9738, location.latitude, 0.0001)
        assertEquals(79.6015, location.longitude, 0.0001)
        assertEquals("Enumamula", location.villageOrTown)
        assertEquals("Warangal", location.district)
        assertEquals("Telangana", location.state)
        assertFalse(location.isManual)
        assertEquals(3.5f, location.accuracy, 0.01f)
        assertEquals(1731456000000L, location.timestamp)
    }
}
