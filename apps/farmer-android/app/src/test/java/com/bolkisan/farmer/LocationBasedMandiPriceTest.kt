package com.bolkisan.farmer

import com.bolkisan.farmer.data.local.entities.MandiPriceEntity
import com.bolkisan.farmer.util.LocationHelper
import com.bolkisan.farmer.util.MandiPriceWithDistance
import org.junit.Assert.*
import org.junit.Test

class LocationBasedMandiPriceTest {

    @Test
    fun testHaversineDistanceAccuracy_WarangalToEnumamula() {
        // Warangal city center (17.9689, 79.5941) to Enumamula Mandi (17.9738, 79.6015)
        val distance = LocationHelper.calculateHaversineDistance(
            17.9689, 79.5941,
            17.9738, 79.6015
        )
        // Distance should be approximately 1.0 km
        assertTrue("Expected distance ~1km, actual: $distance", distance in 0.5..2.0)
    }

    @Test
    fun testHaversineDistanceAccuracy_WarangalToKhammam() {
        // Warangal APMC (17.9738, 79.6015) to Khammam APMC (17.2473, 80.1514)
        val distance = LocationHelper.calculateHaversineDistance(
            17.9738, 79.6015,
            17.2473, 80.1514
        )
        // Distance should be approximately 95 - 110 km
        assertTrue("Expected distance ~100km, actual: $distance", distance in 90.0..115.0)
    }

    @Test
    fun testHaversineDistanceAccuracy_WarangalToHyderabad() {
        // Warangal APMC (17.9738, 79.6015) to Bowenpally / Hyderabad (17.4725, 78.4875)
        val distance = LocationHelper.calculateHaversineDistance(
            17.9738, 79.6015,
            17.4725, 78.4875
        )
        // Distance should be approximately 125 - 145 km
        assertTrue("Expected distance ~135km, actual: $distance", distance in 120.0..150.0)
    }

    @Test
    fun testMandiCoordinateLookup() {
        val warangalEntity = MandiPriceEntity(
            id = "test_warangal",
            market = "Warangal APMC",
            district = "Warangal",
            state = "Telangana",
            commodity = "Cotton",
            arrivalDate = "2026-11-12",
            minPrice = 6800.0,
            maxPrice = 7650.0,
            modalPrice = 7420.0
        )
        val coords = LocationHelper.getMandiCoordinates(warangalEntity)
        assertEquals(17.9738, coords.first, 0.001)
        assertEquals(79.6015, coords.second, 0.001)

        val gunturEntity = MandiPriceEntity(
            id = "test_guntur",
            market = "Guntur APMC (Mirchi Yard)",
            district = "Guntur",
            state = "Andhra Pradesh",
            commodity = "Chilli",
            arrivalDate = "2026-11-12",
            minPrice = 17200.0,
            maxPrice = 22500.0,
            modalPrice = 20400.0
        )
        val gunturCoords = LocationHelper.getMandiCoordinates(gunturEntity)
        assertEquals(16.3067, gunturCoords.first, 0.001)
        assertEquals(80.4365, gunturCoords.second, 0.001)
    }

    @Test
    fun testSortingLogic_DistanceAndPrice() {
        val m1 = MandiPriceEntity(
            id = "m1", market = "Warangal APMC", district = "Warangal", state = "Telangana",
            commodity = "Cotton", arrivalDate = "2026-11-12",
            minPrice = 6800.0, maxPrice = 7650.0, modalPrice = 7420.0
        )
        val m2 = MandiPriceEntity(
            id = "m2", market = "Jangaon APMC", district = "Jangaon", state = "Telangana",
            commodity = "Cotton", arrivalDate = "2026-11-12",
            minPrice = 6900.0, maxPrice = 7800.0, modalPrice = 7650.0
        )
        val m3 = MandiPriceEntity(
            id = "m3", market = "Adilabad APMC", district = "Adilabad", state = "Telangana",
            commodity = "Cotton", arrivalDate = "2026-11-12",
            minPrice = 6500.0, maxPrice = 7400.0, modalPrice = 7100.0
        )

        // Assume farmer is in Warangal town
        val farmerLat = 17.9689
        val farmerLon = 79.5941

        val list = listOf(m1, m2, m3).map { entity ->
            val c = LocationHelper.getMandiCoordinates(entity)
            val d = LocationHelper.calculateHaversineDistance(farmerLat, farmerLon, c.first, c.second)
            MandiPriceWithDistance(entity, d)
        }

        // 1. Sort by Nearest Mandi (distance ASC)
        val sortedByDistance = list.sortedBy { it.distanceKm }
        assertEquals("Warangal APMC", sortedByDistance[0].entity.market)
        assertTrue(sortedByDistance[0].distanceKm < sortedByDistance[1].distanceKm)

        // 2. Sort by Highest Modal Price (DESC)
        val sortedByPriceDesc = list.sortedByDescending { it.entity.modalPrice }
        assertEquals("Jangaon APMC", sortedByPriceDesc[0].entity.market)
        assertEquals(7650.0, sortedByPriceDesc[0].entity.modalPrice, 0.01)

        // 3. Sort by Lowest Modal Price (ASC)
        val sortedByPriceAsc = list.sortedBy { it.entity.modalPrice }
        assertEquals("Adilabad APMC", sortedByPriceAsc[0].entity.market)
        assertEquals(7100.0, sortedByPriceAsc[0].entity.modalPrice, 0.01)
    }
}
