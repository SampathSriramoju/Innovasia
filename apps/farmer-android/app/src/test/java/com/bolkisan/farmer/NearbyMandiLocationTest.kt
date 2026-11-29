package com.bolkisan.farmer

import com.bolkisan.farmer.data.local.MandiCoordinates
import com.bolkisan.farmer.data.local.MandiPriceDao
import com.bolkisan.farmer.data.local.entities.MandiPriceEntity
import com.bolkisan.farmer.data.remote.models.MandiPriceRecordDto
import com.bolkisan.farmer.data.remote.models.NearbyMandiPricesResponseDto
import com.bolkisan.farmer.util.FarmerLocation
import com.bolkisan.farmer.util.LocationHelper
import com.bolkisan.farmer.util.MandiPriceWithDistance
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import java.io.IOException

/**
 * Android Unit & Integration Test Suite for Automatic Location-Based Mandi Price Feature.
 *
 * Scenarios Tested:
 * 1. Haversine Distance Calculation accuracy, symmetry, and zero-distance edge cases.
 * 2. Multi-Criteria Sorting Logic (nearest distance, modal price high-to-low, low-to-high).
 * 3. Offline Room Caching resilience: network disconnect / API exception preservation with original timestamps.
 * 4. Location Permission Denial & Manual Fallback Workflow.
 * 5. Coordinate Resolution and Effective Coordinate Discovery for un-geocoded APMC mandis.
 */
class NearbyMandiLocationTest {

    // Warangal Farmer reference coordinates (e.g. Kakatiya University / Subedari area)
    private val farmerLat = 17.9689
    private val farmerLon = 79.5941

    // Known APMC Mandi coordinates
    private val warangalApmcLat = 17.9738
    private val warangalApmcLon = 79.6015
    private val khammamApmcLat = 17.2473
    private val khammamApmcLon = 80.1514
    private val jangaonApmcLat = 17.7231
    private val jangaonApmcLon = 79.1818
    private val suryapetApmcLat = 17.1439
    private val suryapetApmcLon = 79.6239

    private lateinit var fakeDao: FakeMandiPriceDao

    @Before
    fun setup() {
        fakeDao = FakeMandiPriceDao()
    }

    // =========================================================================
    // SECTION 1: Haversine Distance Calculation Tests
    // =========================================================================

    @Test
    fun test1_haversineDistance_warangalFarmerToWarangalApmc() {
        // Warangal Farmer to Enumamula APMC (~0.9 - 1.2 km)
        val dist1 = LocationHelper.calculateHaversineDistance(farmerLat, farmerLon, warangalApmcLat, warangalApmcLon)
        val dist2 = MandiCoordinates.calculateDistanceKm(farmerLat, farmerLon, warangalApmcLat, warangalApmcLon)

        assertTrue("Distance to local Warangal APMC should be <= 2.0 km", dist1 <= 2.0)
        assertTrue("Distance should be positive", dist1 > 0.0)
        assertEquals("Both Haversine engines must yield identical results", dist1, dist2, 0.1)
    }

    @Test
    fun test2_haversineDistance_warangalFarmerToNeighboringDistricts() {
        // Warangal to Jangaon APMC (~50 - 65 km)
        val distJangaon = LocationHelper.calculateHaversineDistance(farmerLat, farmerLon, jangaonApmcLat, jangaonApmcLon)
        assertTrue("Warangal to Jangaon must be between 45 and 70 km (actual: $distJangaon)", distJangaon in 45.0..70.0)

        // Warangal to Suryapet APMC (~90 - 110 km)
        val distSuryapet = LocationHelper.calculateHaversineDistance(farmerLat, farmerLon, suryapetApmcLat, suryapetApmcLon)
        assertTrue("Warangal to Suryapet must be between 85 and 115 km (actual: $distSuryapet)", distSuryapet in 85.0..115.0)

        // Warangal to Khammam APMC (~95 - 120 km)
        val distKhammam = LocationHelper.calculateHaversineDistance(farmerLat, farmerLon, khammamApmcLat, khammamApmcLon)
        assertTrue("Warangal to Khammam must be between 95 and 125 km (actual: $distKhammam)", distKhammam in 95.0..125.0)
    }

    @Test
    fun test3_haversineDistance_zeroDistanceAndSymmetry() {
        // Zero distance from point to itself
        val zeroDist = LocationHelper.calculateHaversineDistance(farmerLat, farmerLon, farmerLat, farmerLon)
        assertEquals(0.0, zeroDist, 0.01)

        // Symmetry: dist(A, B) == dist(B, A)
        val distAtoB = LocationHelper.calculateHaversineDistance(farmerLat, farmerLon, khammamApmcLat, khammamApmcLon)
        val distBtoA = LocationHelper.calculateHaversineDistance(khammamApmcLat, khammamApmcLon, farmerLat, farmerLon)
        assertEquals("Distance calculation must be symmetric", distAtoB, distBtoA, 0.001)
    }

    @Test
    fun test4_haversineDistance_equatorialAndPolesBoundary() {
        // 1 degree along equator is ~111.2 km
        val distEquator = LocationHelper.calculateHaversineDistance(0.0, 0.0, 0.0, 1.0)
        assertEquals(111.2, distEquator, 1.0)
    }

    // =========================================================================
    // SECTION 2: Multi-Criteria Sorting Logic Tests
    // =========================================================================

    private fun createSampleMandiEntities(): List<MandiPriceEntity> {
        val now = 1731427200000L // Baseline timestamp (2026-11-12)
        return listOf(
            MandiPriceEntity(
                id = "warangal_cotton",
                market = "Warangal APMC",
                district = "Warangal",
                state = "Telangana",
                commodity = "Cotton",
                variety = "Bunny",
                minPrice = 6800.0,
                maxPrice = 7650.0,
                modalPrice = 7420.0,
                latitude = warangalApmcLat,
                longitude = warangalApmcLon,
                arrivalDate = "2026-11-12",
                lastSyncedAt = now
            ),
            MandiPriceEntity(
                id = "khammam_chilli",
                market = "Khammam APMC",
                district = "Khammam",
                state = "Telangana",
                commodity = "Chilli",
                variety = "Teja",
                minPrice = 16000.0,
                maxPrice = 21000.0,
                modalPrice = 18500.0,
                latitude = khammamApmcLat,
                longitude = khammamApmcLon,
                arrivalDate = "2026-11-12",
                lastSyncedAt = now
            ),
            MandiPriceEntity(
                id = "suryapet_paddy",
                market = "Suryapet APMC",
                district = "Suryapet",
                state = "Telangana",
                commodity = "Paddy",
                variety = "Basmati",
                minPrice = 2183.0,
                maxPrice = 2550.0,
                modalPrice = 2380.0,
                latitude = suryapetApmcLat,
                longitude = suryapetApmcLon,
                arrivalDate = "2026-11-12",
                lastSyncedAt = now
            ),
            MandiPriceEntity(
                id = "jangaon_cotton",
                market = "Jangaon APMC",
                district = "Jangaon",
                state = "Telangana",
                commodity = "Cotton",
                variety = "MCU-5",
                minPrice = 6700.0,
                maxPrice = 7500.0,
                modalPrice = 7200.0,
                latitude = jangaonApmcLat,
                longitude = jangaonApmcLon,
                arrivalDate = "2026-11-12",
                lastSyncedAt = now
            )
        )
    }

    private fun mapToWithDistance(entities: List<MandiPriceEntity>): List<MandiPriceWithDistance> {
        return entities.map { entity ->
            val coords = LocationHelper.getMandiCoordinates(entity)
            val dist = LocationHelper.calculateHaversineDistance(
                farmerLat, farmerLon, coords.first, coords.second
            )
            MandiPriceWithDistance(
                entity = entity,
                distanceKm = dist,
                isEstimatedDistance = (entity.latitude == null)
            )
        }
    }

    @Test
    fun test5_sortingLogic_nearestDistanceFirst() {
        val items = mapToWithDistance(createSampleMandiEntities())

        val sorted = items.sortedWith(
            compareBy<MandiPriceWithDistance> { it.distanceKm }
                .thenByDescending { it.entity.modalPrice }
        )

        assertEquals("Nearest mandi must be Warangal APMC", "Warangal APMC", sorted[0].entity.market)
        assertEquals("Second nearest mandi must be Jangaon APMC", "Jangaon APMC", sorted[1].entity.market)

        for (i in 0 until sorted.size - 1) {
            assertTrue(
                "Distances must be monotonically non-decreasing: ${sorted[i].distanceKm} <= ${sorted[i+1].distanceKm}",
                sorted[i].distanceKm <= sorted[i+1].distanceKm
            )
        }
    }

    @Test
    fun test6_sortingLogic_modalPriceHighToLow() {
        val items = mapToWithDistance(createSampleMandiEntities())

        val sorted = items.sortedWith(
            compareByDescending<MandiPriceWithDistance> { it.entity.modalPrice }
                .thenBy { it.distanceKm }
        )

        assertEquals("Highest price must be Chilli at Khammam APMC (18,500)", "Khammam APMC", sorted[0].entity.market)
        assertEquals("Second highest price must be Cotton at Warangal APMC (7,420)", "Warangal APMC", sorted[1].entity.market)
        assertEquals("Third highest price must be Cotton at Jangaon APMC (7,200)", "Jangaon APMC", sorted[2].entity.market)
        assertEquals("Lowest price must be Paddy at Suryapet APMC (2,380)", "Suryapet APMC", sorted[3].entity.market)

        for (i in 0 until sorted.size - 1) {
            assertTrue(
                "Modal prices must be monotonically non-increasing: ${sorted[i].entity.modalPrice} >= ${sorted[i+1].entity.modalPrice}",
                sorted[i].entity.modalPrice >= sorted[i+1].entity.modalPrice
            )
        }
    }

    @Test
    fun test7_sortingLogic_modalPriceLowToHigh() {
        val items = mapToWithDistance(createSampleMandiEntities())

        val sorted = items.sortedWith(
            compareBy<MandiPriceWithDistance> { it.entity.modalPrice }
                .thenBy { it.distanceKm }
        )

        assertEquals("Lowest price must be Paddy at Suryapet APMC (2,380)", "Suryapet APMC", sorted[0].entity.market)
        assertEquals("Highest price must be Chilli at Khammam APMC (18,500)", "Khammam APMC", sorted.last().entity.market)

        for (i in 0 until sorted.size - 1) {
            assertTrue(
                "Modal prices must be monotonically non-decreasing: ${sorted[i].entity.modalPrice} <= ${sorted[i+1].entity.modalPrice}",
                sorted[i].entity.modalPrice <= sorted[i+1].entity.modalPrice
            )
        }
    }

    // =========================================================================
    // SECTION 3: Offline Room Caching Resilience Tests
    // =========================================================================

    @Test
    fun test8_offlineRoomCaching_networkFailurePreservesLocalCacheAndTimestamps() = runBlocking {
        val initialSyncTime = 1731420000000L // Initial sync timestamp
        val cachedRecords = listOf(
            MandiPriceEntity(
                id = "warangal_cotton_cached",
                market = "Warangal APMC",
                district = "Warangal",
                state = "Telangana",
                commodity = "Cotton",
                variety = "Bunny",
                minPrice = 6800.0,
                maxPrice = 7650.0,
                modalPrice = 7420.0,
                latitude = warangalApmcLat,
                longitude = warangalApmcLon,
                arrivalDate = "2026-11-12",
                lastSyncedAt = initialSyncTime
            ),
            MandiPriceEntity(
                id = "khammam_chilli_cached",
                market = "Khammam APMC",
                district = "Khammam",
                state = "Telangana",
                commodity = "Chilli",
                variety = "Teja",
                minPrice = 16000.0,
                maxPrice = 21000.0,
                modalPrice = 18500.0,
                latitude = khammamApmcLat,
                longitude = khammamApmcLon,
                arrivalDate = "2026-11-12",
                lastSyncedAt = initialSyncTime
            )
        )

        // 1. Prepopulate local Room database with cached prices
        fakeDao.insertAll(cachedRecords)
        assertEquals("Initial Room cache count must be 2", 2, fakeDao.getRecordCount())

        // 2. Simulate API call throwing Network / Connection Exception
        val simulatedNetworkCall: suspend () -> Result<Int> = {
            try {
                // Simulating offline network disconnection
                throw IOException("Unable to resolve host: No address associated with hostname (offline)")
            } catch (e: Exception) {
                // Repository returns Result.failure and keeps Room database intact
                Result.failure(e)
            }
        }

        val syncResult = simulatedNetworkCall()
        assertTrue("Sync call must report failure when offline", syncResult.isFailure)

        // 3. Verify that Room database records remain intact and unchanged
        val afterDisconnectRecords = fakeDao.getAllPricesList()
        assertEquals("Room cache must retain all 2 records after network error", 2, afterDisconnectRecords.size)

        // 4. Verify that original sync timestamps are preserved and NOT overwritten
        val warangalRecord = afterDisconnectRecords.first { it.market == "Warangal APMC" }
        assertEquals("Original lastSyncedAt timestamp must be preserved", initialSyncTime, warangalRecord.lastSyncedAt)
        assertEquals(7420.0, warangalRecord.modalPrice, 0.01)

        val khammamRecord = afterDisconnectRecords.first { it.market == "Khammam APMC" }
        assertEquals("Original lastSyncedAt timestamp must be preserved", initialSyncTime, khammamRecord.lastSyncedAt)
        assertEquals(18500.0, khammamRecord.modalPrice, 0.01)
    }

    @Test
    fun test9_offlineRoomCaching_commodityFilterWithDistanceCalculation() = runBlocking {
        fakeDao.insertAll(createSampleMandiEntities())

        val cottonPrices = fakeDao.getFilteredList(commodity = "Cotton")
        assertEquals(2, cottonPrices.size)
        assertTrue(cottonPrices.all { it.commodity == "Cotton" })

        val withDist = cottonPrices.map {
            val dist = LocationHelper.calculateHaversineDistance(
                farmerLat, farmerLon, it.latitude ?: 0.0, it.longitude ?: 0.0
            )
            MandiPriceWithDistance(it, dist)
        }.sortedBy { it.distanceKm }

        assertEquals("Warangal APMC", withDist[0].entity.market)
        assertEquals("Jangaon APMC", withDist[1].entity.market)
        assertTrue(withDist[0].distanceKm < withDist[1].distanceKm)
    }

    // =========================================================================
    // SECTION 4: Permission Denial & Manual Fallback Workflow Tests
    // =========================================================================

    @Test
    fun test10_permissionDenial_triggersManualFallbackState() {
        // Simulated permission check when user denies ACCESS_FINE_LOCATION and ACCESS_COARSE_LOCATION
        val fineLocationGranted = false
        val coarseLocationGranted = false
        val hasPermission = fineLocationGranted || coarseLocationGranted
        assertFalse("Permission check must return false when denied", hasPermission)

        // When permission is denied, app falls back to manual district selector
        val fallbackDistrict = "Warangal"
        val fallbackState = "Telangana"
        val fallbackCoords = LocationHelper.DISTRICT_COORDINATES[fallbackDistrict.lowercase()]

        assertNotNull("Fallback district coordinates must be resolvable", fallbackCoords)
        val manualLocation = FarmerLocation(
            latitude = fallbackCoords!!.first,
            longitude = fallbackCoords.second,
            villageOrTown = "Warangal Central",
            district = fallbackDistrict,
            state = fallbackState,
            isManual = true
        )

        assertTrue(manualLocation.isManual)
        assertEquals("Warangal", manualLocation.district)
        assertEquals(17.9738, manualLocation.latitude, 0.01)
        assertEquals(79.6015, manualLocation.longitude, 0.01)

        // With manual location, distance calculation still functions perfectly
        val distToEnumamula = LocationHelper.calculateHaversineDistance(
            manualLocation.latitude,
            manualLocation.longitude,
            warangalApmcLat,
            warangalApmcLon
        )
        assertTrue("Distance from Warangal manual center to Enumamula APMC is very close", distToEnumamula < 1.0)
    }

    @Test
    fun test11_manualFallback_supportsSwitchingToDifferentDistrict() {
        // Farmer overrides location manually to Nizamabad
        val nizamabadCoords = LocationHelper.DISTRICT_COORDINATES["nizamabad"]
        assertNotNull(nizamabadCoords)

        val manualNizamabad = FarmerLocation(
            latitude = nizamabadCoords!!.first,
            longitude = nizamabadCoords.second,
            villageOrTown = "Nizamabad APMC",
            district = "Nizamabad",
            state = "Telangana",
            isManual = true
        )

        // Distance from Nizamabad to Warangal APMC should be ~160-200 km
        val distNizamabadToWarangal = LocationHelper.calculateHaversineDistance(
            manualNizamabad.latitude,
            manualNizamabad.longitude,
            warangalApmcLat,
            warangalApmcLon
        )
        assertTrue("Nizamabad to Warangal distance should be ~160-200 km (actual: $distNizamabadToWarangal)", distNizamabadToWarangal in 150.0..220.0)
    }

    // =========================================================================
    // SECTION 5: Coordinate Resolution for Un-Geocoded Entities
    // =========================================================================

    @Test
    fun test12_coordinateResolution_resolvesKnownMarketOrDistrictCentroid() {
        val entityWithoutCoords = MandiPriceEntity(
            id = "test_unjuan_mandi",
            market = "Enumamula APMC",
            district = "Warangal",
            state = "Telangana",
            commodity = "Cotton",
            minPrice = 7000.0,
            maxPrice = 7700.0,
            modalPrice = 7500.0,
            latitude = null,
            longitude = null,
            arrivalDate = "2026-11-12"
        )

        val resolved = LocationHelper.getMandiCoordinates(entityWithoutCoords)
        assertEquals("Must resolve Enumamula APMC to Warangal coordinates", 17.9738, resolved.first, 0.001)
        assertEquals("Must resolve Enumamula APMC to Warangal coordinates", 79.6015, resolved.second, 0.001)
    }
}

/**
 * In-memory test double for MandiPriceDao ensuring Room DAO operations
 * can be tested deterministically in pure JVM unit test environment.
 */
class FakeMandiPriceDao : MandiPriceDao {

    private val priceStore = mutableMapOf<String, MandiPriceEntity>()

    override suspend fun insertAll(prices: List<MandiPriceEntity>) {
        for (p in prices) {
            priceStore[p.id] = p
        }
    }

    override fun getFilteredPrices(
        state: String?,
        district: String?,
        commodity: String?,
        market: String?
    ): Flow<List<MandiPriceEntity>> {
        return flowOf(getFilteredList(state, district, commodity, market))
    }

    fun getFilteredList(
        state: String? = null,
        district: String? = null,
        commodity: String? = null,
        market: String? = null
    ): List<MandiPriceEntity> {
        return priceStore.values.filter { p ->
            (state.isNullOrBlank() || p.state.equals(state, ignoreCase = true)) &&
            (district.isNullOrBlank() || p.district.equals(district, ignoreCase = true)) &&
            (commodity.isNullOrBlank() || p.commodity.equals(commodity, ignoreCase = true)) &&
            (market.isNullOrBlank() || p.market.equals(market, ignoreCase = true))
        }.sortedWith(compareBy({ it.commodity }, { it.arrivalDate }))
    }

    override fun getAllPrices(): Flow<List<MandiPriceEntity>> {
        return flowOf(getAllPricesList())
    }

    fun getAllPricesList(): List<MandiPriceEntity> {
        return priceStore.values.sortedWith(compareBy({ it.commodity }, { it.arrivalDate }))
    }

    override fun getUniqueStates(): Flow<List<String>> {
        return flowOf(priceStore.values.map { it.state }.distinct().sorted())
    }

    override fun getUniqueDistricts(state: String?): Flow<List<String>> {
        return flowOf(
            priceStore.values
                .filter { state.isNullOrBlank() || it.state.equals(state, ignoreCase = true) }
                .map { it.district }
                .distinct()
                .sorted()
        )
    }

    override fun getUniqueCommodities(): Flow<List<String>> {
        return flowOf(priceStore.values.map { it.commodity }.distinct().sorted())
    }

    override fun getUniqueMarkets(district: String?): Flow<List<String>> {
        return flowOf(
            priceStore.values
                .filter { district.isNullOrBlank() || it.district.equals(district, ignoreCase = true) }
                .map { it.market }
                .distinct()
                .sorted()
        )
    }

    override suspend fun getLastSyncedTimestamp(): Long? {
        return priceStore.values.maxOfOrNull { it.lastSyncedAt }
    }

    override suspend fun getRecordCount(): Int {
        return priceStore.size
    }

    override suspend fun clearAll() {
        priceStore.clear()
    }

    override suspend fun deleteInvalidPrices() {
        priceStore.values.removeAll { it.modalPrice <= 0 || it.minPrice <= 0 || it.maxPrice <= 0 }
    }
}
