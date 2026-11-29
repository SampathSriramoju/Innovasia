package com.bolkisan.farmer

import com.bolkisan.farmer.data.remote.models.CropItemDto
import com.bolkisan.farmer.data.remote.models.FarmerProfileDto
import com.bolkisan.farmer.data.remote.models.FarmerProfileUpdateDto
import com.bolkisan.farmer.data.remote.models.MandiRecommendationDto
import com.bolkisan.farmer.presentation.navigation.Screen
import com.bolkisan.farmer.util.FarmerLocation
import com.google.gson.Gson
import org.junit.Assert.*
import org.junit.Test

class FarmerProfileAndRegistrationTest {

    private val gson = Gson()

    @Test
    fun testFarmerProfileDtoSerialization() {
        val crops = listOf(
            CropItemDto(name = "Cotton", variety = "RCH-659 Bt-II", sowingDate = "15 Jun 2026", season = "Kharif", acres = 2.0),
            CropItemDto(name = "Chilli", variety = "Teja", sowingDate = "10 Jul 2026", season = "Kharif", acres = 1.5)
        )
        val profile = FarmerProfileDto(
            id = "farm-user-123",
            userId = "user-123",
            fullName = "Kishan Rao",
            phoneNumber = "9876543210",
            state = "Telangana",
            district = "Warangal",
            mandal = "Geesugonda",
            village = "Dharmaram",
            landSizeAcres = 3.5,
            soilType = "Black soil",
            irrigationSource = "Borewell",
            currentSeason = "Kharif",
            crops = crops,
            completionPercentage = 100,
            preferredLang = "te"
        )

        val json = gson.toJson(profile)
        assertTrue(json.contains("Kishan Rao"))
        assertTrue(json.contains("Dharmaram"))
        assertTrue(json.contains("Black soil"))
        assertTrue(json.contains("RCH-659 Bt-II"))

        val deserialized = gson.fromJson(json, FarmerProfileDto::class.java)
        assertEquals("Kishan Rao", deserialized.fullName)
        assertEquals(3.5, deserialized.landSizeAcres, 0.001)
        assertEquals(2, deserialized.effectiveCrops.size)
        assertEquals("Cotton", deserialized.effectiveCrops[0].name)
        assertEquals("Chilli", deserialized.effectiveCrops[1].name)
    }

    @Test
    fun testProfileCompletionScoreCalculation() {
        fun calculate(profile: FarmerProfileDto): Int {
            var score = 0
            if (!profile.fullName.isNullOrBlank()) score += 15
            if (!profile.phoneNumber.isNullOrBlank()) score += 15
            if (profile.village.isNotBlank() && profile.district.isNotBlank()) score += 20
            if (profile.landSizeAcres > 0.0) score += 15
            if (!profile.soilType.isNullOrBlank()) score += 10
            if (!profile.irrigationSource.isNullOrBlank()) score += 10
            if (!profile.currentSeason.isNullOrBlank()) score += 5
            if (profile.effectiveCrops.isNotEmpty()) score += 10
            return score.coerceIn(0, 100)
        }

        // 1. Minimum baseline profile (only phone and village)
        val minimalProfile = FarmerProfileDto(
            fullName = "",
            phoneNumber = "9876543210",
            village = "Dharmaram",
            district = "Warangal",
            landSizeAcres = 0.0,
            soilType = null,
            irrigationSource = null,
            currentSeason = null,
            crops = emptyList()
        )
        // 15 (phone) + 20 (location) = 35%
        assertEquals(35, calculate(minimalProfile))

        // 2. Partial profile with land and soil
        val partialProfile = minimalProfile.copy(
            fullName = "Kishan Rao",
            landSizeAcres = 4.0,
            soilType = "Red soil"
        )
        // 35 + 15 (name) + 15 (land) + 10 (soil) = 75%
        assertEquals(75, calculate(partialProfile))

        // 3. Full 100% completed profile
        val completeProfile = partialProfile.copy(
            irrigationSource = "Canal",
            currentSeason = "Kharif",
            crops = listOf(CropItemDto(name = "Paddy", variety = "MTU-1010", sowingDate = "01 Jul 2026"))
        )
        // 75 + 10 (irrigation) + 5 (season) + 10 (crops) = 100%
        assertEquals(100, calculate(completeProfile))
    }

    @Test
    fun testDistinguishSavedFarmLocationFromLiveGpsFix() {
        val savedFarm = FarmerLocation(
            latitude = 17.9812,
            longitude = 79.6105,
            villageOrTown = "Dharmaram",
            district = "Warangal",
            state = "Telangana",
            mandal = "Geesugonda",
            isManual = true,
            isSavedFarmLocation = true
        )

        val liveGps = FarmerLocation(
            latitude = 17.9738,
            longitude = 79.6015,
            villageOrTown = "Enumamula",
            district = "Warangal",
            state = "Telangana",
            mandal = "Warangal Urban",
            isManual = false,
            isSavedFarmLocation = false,
            accuracy = 8.5f
        )

        assertTrue("Saved farm location must have isSavedFarmLocation = true", savedFarm.isSavedFarmLocation)
        assertFalse("Live GPS fix must have isSavedFarmLocation = false", liveGps.isSavedFarmLocation)
        assertEquals("Dharmaram", savedFarm.villageOrTown)
        assertEquals("Enumamula", liveGps.villageOrTown)
        assertNotEquals(savedFarm.latitude, liveGps.latitude, 0.0001)
    }

    @Test
    fun testBottomNavigationScreenRoutes() {
        assertEquals("home", Screen.Home.route)
        assertEquals("my_farm", Screen.MyFarm.route)
        assertEquals("mandi", Screen.Mandi.route)
        assertEquals("history", Screen.History.route)
        assertEquals("login", Screen.Login.route)
        assertEquals("register", Screen.Register.route)
    }

    @Test
    fun testMandiRecommendationGainCalculation() {
        val rec = MandiRecommendationDto(
            marketName = "Enumamula APMC",
            district = "Warangal",
            state = "Telangana",
            commodity = "Cotton",
            modalPrice = 7450.0,
            highestPrice = 7600.0,
            lowestPrice = 7050.0,
            priceGain = 400.0,
            distanceKm = 12.5,
            lowestMarketName = "Khammam APMC"
        )

        assertEquals("Enumamula APMC", rec.marketName)
        assertEquals(7450.0, rec.modalPrice, 0.01)
        assertEquals(400.0, rec.priceGain, 0.01)
        assertTrue(rec.modalPrice > rec.lowestPrice)
        assertEquals(12.5, rec.distanceKm, 0.01)
    }

    @Test
    fun testFarmerProfileUpdateDtoCreation() {
        val update = FarmerProfileUpdateDto(
            fullName = "Ramu Reddy",
            landSizeAcres = 5.0,
            soilType = "Clay soil",
            irrigationSource = "Drip irrigation",
            currentSeason = "Rabi",
            crops = listOf(CropItemDto(name = "Maize", variety = "DHM-117"))
        )

        val json = gson.toJson(update)
        assertTrue(json.contains("Ramu Reddy"))
        assertTrue(json.contains("Clay soil"))
        assertTrue(json.contains("Drip irrigation"))
        assertTrue(json.contains("DHM-117"))
    }
}
