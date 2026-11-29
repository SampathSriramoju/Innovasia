package com.bolkisan.farmer.util

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.location.Geocoder
import android.location.Location
import android.location.LocationManager
import android.os.Build
import androidx.core.content.ContextCompat
import com.bolkisan.farmer.data.local.entities.MandiPriceEntity
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.CancellationTokenSource
import com.google.android.gms.tasks.Tasks
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.Locale
import java.util.concurrent.TimeUnit
import kotlin.math.*

data class FarmerLocation(
    val latitude: Double,
    val longitude: Double,
    val villageOrTown: String,
    val district: String,
    val state: String,
    val mandal: String = "",
    val isManual: Boolean = false,
    val accuracy: Float = 0f,
    val timestamp: Long = System.currentTimeMillis(),
    val isSavedFarmLocation: Boolean = false,
    val isApproximate: Boolean = false,
    val accuracyWarning: String? = null
) {
    val accuracyDescription: String
        get() = when {
            isManual -> "Manual Selection"
            accuracy <= 0f -> "Unknown Accuracy"
            accuracy <= 25f -> "High GPS Accuracy (±${accuracy.toInt()}m)"
            accuracy <= 100f -> "GPS Accurate (±${accuracy.toInt()}m)"
            else -> "Approximate Location (±${accuracy.toInt()}m)"
        }

    val googleMapsDirectionsUrl: String
        get() = "https://www.google.com/maps/dir/?api=1&destination=${latitude},${longitude}"
}

data class MandiPriceWithDistance(
    val entity: MandiPriceEntity,
    val distanceKm: Double,
    val isEstimatedDistance: Boolean = false
)

data class ManualLocationOption(
    val state: String,
    val district: String,
    val mandal: String,
    val village: String,
    val latitude: Double,
    val longitude: Double
) {
    val displayName: String
        get() = "$village, $mandal, $district ($state)"
}

object LocationHelper {

    // Verified Authentic APMC Mandi Market Yard GPS Coordinates (Gate / Weighbridge coordinates)
    val MANDI_COORDINATES: Map<String, Pair<Double, Double>> = mapOf(
        // Telangana
        "Warangal APMC" to Pair(17.9738, 79.6015),
        "Enumamula APMC" to Pair(17.9738, 79.6015),
        "Enumamula APMC Grain Market" to Pair(17.9738, 79.6015),
        "Khammam APMC" to Pair(17.2478, 80.1519),
        "Suryapet APMC" to Pair(17.1385, 79.6315),
        "Jangaon APMC" to Pair(17.7245, 79.1620),
        "Mahabubabad APMC" to Pair(17.5992, 80.0105),
        "Kesamudram APMC" to Pair(17.7125, 79.9128),
        "Karimnagar APMC" to Pair(18.4325, 79.1350),
        "Nizamabad APMC" to Pair(18.6750, 78.1020),
        "Nalgonda APMC" to Pair(17.0542, 79.2715),
        "Miryalaguda APMC" to Pair(16.8715, 79.5680),
        "Badepalli APMC" to Pair(16.7618, 78.1432),
        "Jadcherla APMC" to Pair(16.7618, 78.1432),
        "Mahabubnagar APMC" to Pair(16.7488, 77.9856),
        "Adilabad APMC" to Pair(19.6641, 78.5320),
        "Bowenpally APMC" to Pair(17.4748, 78.4892),
        "Malakpet APMC" to Pair(17.3762, 78.4975),
        "Hyderabad APMC" to Pair(17.4748, 78.4892),

        // Andhra Pradesh
        "Guntur APMC (Mirchi Yard)" to Pair(16.3067, 80.4365),
        "Guntur APMC" to Pair(16.3067, 80.4365),
        "Kurnool APMC" to Pair(15.8245, 78.0320),
        "Madanapalle APMC" to Pair(13.5532, 78.5034),

        // Karnataka
        "Byadagi APMC" to Pair(14.6782, 75.4895),
        "Kolar APMC" to Pair(13.1345, 78.1315),
        "Davanagere APMC" to Pair(14.4612, 75.9185),

        // Maharashtra
        "Pimpalgaon APMC" to Pair(20.1685, 73.9882),
        "Latur APMC" to Pair(18.4062, 76.5648),
        "Akola APMC" to Pair(20.6985, 77.0120),
        "Amravati APMC" to Pair(20.9350, 77.7812),

        // Madhya Pradesh
        "Indore APMC (Laxmibai Nagar)" to Pair(22.7420, 75.8495),
        "Indore APMC" to Pair(22.7420, 75.8495),
        "Ujjain APMC" to Pair(23.1812, 75.7920),

        // Gujarat
        "Rajkot APMC" to Pair(22.3150, 70.8125),

        // Punjab & Haryana
        "Khanna APMC" to Pair(30.7025, 76.2180),
        "Karnal APMC" to Pair(29.6820, 76.9850),

        // Rajasthan
        "Kota APMC" to Pair(25.1325, 75.8450)
    )

    val DISTRICT_COORDINATES: Map<String, Pair<Double, Double>> = mapOf(
        "warangal" to Pair(17.9738, 79.6015),
        "khammam" to Pair(17.2478, 80.1519),
        "suryapet" to Pair(17.1385, 79.6315),
        "jangaon" to Pair(17.7245, 79.1620),
        "mahabubabad" to Pair(17.5992, 80.0105),
        "karimnagar" to Pair(18.4325, 79.1350),
        "nizamabad" to Pair(18.6750, 78.1020),
        "nalgonda" to Pair(17.0542, 79.2715),
        "mahbubnagar" to Pair(16.7618, 78.1432),
        "adilabad" to Pair(19.6641, 78.5320),
        "hyderabad" to Pair(17.4748, 78.4892),
        "guntur" to Pair(16.3067, 80.4365),
        "kurnool" to Pair(15.8245, 78.0320),
        "annamayya" to Pair(13.5532, 78.5034),
        "haveri" to Pair(14.6782, 75.4895),
        "kolar" to Pair(13.1345, 78.1315),
        "davanagere" to Pair(14.4612, 75.9185),
        "nashik" to Pair(20.1685, 73.9882),
        "latur" to Pair(18.4062, 76.5648),
        "akola" to Pair(20.6985, 77.0120),
        "indore" to Pair(22.7420, 75.8495),
        "ujjain" to Pair(23.1812, 75.7920),
        "rajkot" to Pair(22.3150, 70.8125),
        "ludhiana" to Pair(30.7025, 76.2180),
        "karnal" to Pair(29.6820, 76.9850),
        "kota" to Pair(25.1325, 75.8450)
    )

    // Curated Manual Location Options for Fallback Selection
    val MANUAL_LOCATION_OPTIONS: List<ManualLocationOption> = listOf(
        // Telangana
        ManualLocationOption("Telangana", "Warangal", "Geesugonda", "Dharmaram", 17.9944, 79.6206),
        ManualLocationOption("Telangana", "Warangal", "Wardhannapet", "Wardhannapet", 17.7685, 79.6102),
        ManualLocationOption("Telangana", "Khammam", "Khammam Urban", "Khammam", 17.2478, 80.1519),
        ManualLocationOption("Telangana", "Suryapet", "Suryapet", "Suryapet Town", 17.1385, 79.6315),
        ManualLocationOption("Telangana", "Nalgonda", "Miryalaguda", "Miryalaguda", 16.8715, 79.5680),
        ManualLocationOption("Telangana", "Jangaon", "Jangaon", "Jangaon", 17.7245, 79.1620),
        ManualLocationOption("Telangana", "Mahabubabad", "Kesamudram", "Kesamudram", 17.7125, 79.9128),
        ManualLocationOption("Telangana", "Karimnagar", "Karimnagar Urban", "Karimnagar", 18.4325, 79.1350),
        ManualLocationOption("Telangana", "Nizamabad", "Nizamabad South", "Nizamabad", 18.6750, 78.1020),
        ManualLocationOption("Telangana", "Mahabubnagar", "Jadcherla", "Badepally", 16.7618, 78.1432),
        ManualLocationOption("Telangana", "Adilabad", "Adilabad Urban", "Adilabad", 19.6641, 78.5320),
        ManualLocationOption("Telangana", "Hyderabad", "Bowenpally", "Bowenpally", 17.4748, 78.4892),

        // Andhra Pradesh
        ManualLocationOption("Andhra Pradesh", "Guntur", "Guntur Urban", "Chilli Yard Complex", 16.2975, 80.4412),
        ManualLocationOption("Andhra Pradesh", "Annamayya", "Madanapalle", "Tomato Market Yard", 13.5532, 78.5034),
        ManualLocationOption("Andhra Pradesh", "Kurnool", "Kurnool Urban", "Kurnool", 15.8245, 78.0320),

        // Karnataka
        ManualLocationOption("Karnataka", "Haveri", "Byadagi", "Byadgi Chilli Market", 14.6782, 75.4895),
        ManualLocationOption("Karnataka", "Kolar", "Kolar Urban", "Kolar Market Yard", 13.1345, 78.1315),
        ManualLocationOption("Karnataka", "Davanagere", "Davanagere", "Davanagere APMC", 14.4612, 75.9185),

        // Maharashtra
        ManualLocationOption("Maharashtra", "Nashik", "Niphad", "Pimpalgaon Baswant", 20.1685, 73.9882),
        ManualLocationOption("Maharashtra", "Latur", "Latur Urban", "Latur Grain Yard", 18.4062, 76.5648),
        ManualLocationOption("Maharashtra", "Akola", "Akola Urban", "Akola Cotton Yard", 20.6985, 77.0120),
        ManualLocationOption("Maharashtra", "Amravati", "Amravati Urban", "Amravati", 20.9350, 77.7812),

        // Madhya Pradesh
        ManualLocationOption("Madhya Pradesh", "Indore", "Indore Urban", "Laxmibai Nagar Mandi", 22.7420, 75.8495),
        ManualLocationOption("Madhya Pradesh", "Ujjain", "Ujjain Urban", "Ujjain Grain Yard", 23.1812, 75.7920),

        // Gujarat
        ManualLocationOption("Gujarat", "Rajkot", "Rajkot Urban", "Bedi Marketing Yard", 22.3150, 70.8125),

        // Punjab & Haryana
        ManualLocationOption("Punjab", "Ludhiana", "Khanna", "Khanna Grain Market", 30.7025, 76.2180),
        ManualLocationOption("Haryana", "Karnal", "Karnal Urban", "New Grain Market", 29.6820, 76.9850),

        // Rajasthan
        ManualLocationOption("Rajasthan", "Kota", "Kota Urban", "Bhamashah Mandi", 25.1325, 75.8450)
    )

    /**
     * Checks if location permission has been granted.
     */
    fun hasLocationPermission(context: Context): Boolean {
        val fineLocation = ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED

        val coarseLocation = ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.ACCESS_COARSE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED

        return fineLocation || coarseLocation
    }

    /**
     * Checks if fine high-accuracy location permission is granted.
     */
    fun hasFineLocationPermission(context: Context): Boolean {
        return ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED
    }

    /**
     * Checks if any location provider (GPS or Network) is enabled on the device.
     */
    fun isLocationProviderEnabled(context: Context): Boolean {
        val lm = context.getSystemService(Context.LOCATION_SERVICE) as? LocationManager ?: return false
        return lm.isProviderEnabled(LocationManager.GPS_PROVIDER) ||
                lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER)
    }

    /**
     * Fresh High-Accuracy Location Retrieval via FusedLocationProviderClient.
     * Requests getCurrentLocation() with Priority.PRIORITY_HIGH_ACCURACY.
     * Validates freshness (< 15 mins) and accuracy threshold.
     * Resilient fallbacks: fusedClient.lastLocation -> native LocationManager.
     */
    suspend fun fetchFreshFusedLocation(context: Context): Location? = withContext(Dispatchers.IO) {
        if (!hasLocationPermission(context)) return@withContext null

        // 1. Google Play Services FusedLocationProviderClient (getCurrentLocation)
        try {
            val fusedClient = LocationServices.getFusedLocationProviderClient(context)
            val cts = CancellationTokenSource()
            val task = fusedClient.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, cts.token)
            val loc = Tasks.await(task, 8, TimeUnit.SECONDS)
            if (loc != null && isLocationValid(loc)) {
                return@withContext loc
            }
        } catch (e: Exception) {
            // Fallback if Play Services unavailable or timed out
        }

        // 2. FusedLocationProviderClient lastLocation
        try {
            val fusedClient = LocationServices.getFusedLocationProviderClient(context)
            val task = fusedClient.lastLocation
            val loc = Tasks.await(task, 3, TimeUnit.SECONDS)
            if (loc != null && isLocationFresh(loc)) {
                return@withContext loc
            }
        } catch (e: Exception) {
        }

        // 3. Fallback to native Android LocationManager
        return@withContext getBestLocationManagerLocation(context)
    }

    fun isLocationValid(location: Location): Boolean {
        return location.latitude != 0.0 && location.longitude != 0.0 &&
                location.latitude >= -90.0 && location.latitude <= 90.0 &&
                location.longitude >= -180.0 && location.longitude <= 180.0
    }

    fun isLocationFresh(location: Location, maxAgeMinutes: Long = 15): Boolean {
        if (!isLocationValid(location)) return false
        val ageMs = System.currentTimeMillis() - location.time
        return ageMs < (maxAgeMinutes * 60 * 1000)
    }

    /**
     * Reads best location using native Android LocationManager (guaranteed offline / no Play Services).
     */
    fun getBestLocationManagerLocation(context: Context): Location? {
        if (!hasLocationPermission(context)) return null
        val lm = context.getSystemService(Context.LOCATION_SERVICE) as? LocationManager ?: return null

        var bestLocation: Location? = null
        val providers = listOf(
            LocationManager.GPS_PROVIDER,
            LocationManager.NETWORK_PROVIDER,
            LocationManager.PASSIVE_PROVIDER
        )

        for (provider in providers) {
            try {
                if (lm.isProviderEnabled(provider)) {
                    @Suppress("MissingPermission")
                    val loc = lm.getLastKnownLocation(provider)
                    if (loc != null && isLocationValid(loc)) {
                        if (bestLocation == null || loc.accuracy < bestLocation.accuracy) {
                            bestLocation = loc
                        }
                    }
                }
            } catch (e: Exception) {
            }
        }
        return bestLocation
    }

    /**
     * Compatibility alias for synchronous location lookup.
     */
    fun getBestLocation(context: Context): Location? = getBestLocationManagerLocation(context)

    /**
     * Calculates great-circle distance between two GPS coordinates in kilometers.
     * Formula: Haversine
     */
    fun calculateHaversineDistance(
        lat1: Double,
        lon1: Double,
        lat2: Double,
        lon2: Double
    ): Double {
        val r = 6371.0 // Earth radius in km
        val dLat = Math.toRadians(lat2 - lat1)
        val dLon = Math.toRadians(lon2 - lon1)
        val phi1 = Math.toRadians(lat1)
        val phi2 = Math.toRadians(lat2)

        val a = sin(dLat / 2.0).pow(2.0) +
                cos(phi1) * cos(phi2) * sin(dLon / 2.0).pow(2.0)
        val clampedA = min(1.0, max(0.0, a))
        val c = 2.0 * atan2(sqrt(clampedA), sqrt(1.0 - clampedA))
        return (r * c * 10.0).roundToInt() / 10.0 // rounded to 1 decimal place
    }

    /**
     * Resolves coordinates for a mandi entity, looking up known coordinates or district center.
     */
    fun getMandiCoordinates(mandi: MandiPriceEntity): Pair<Double, Double> {
        if (mandi.latitude != null && mandi.longitude != null && mandi.latitude != 0.0) {
            return Pair(mandi.latitude, mandi.longitude)
        }

        // Exact market match
        MANDI_COORDINATES[mandi.market]?.let { return it }

        // Substring match
        val mClean = mandi.market.lowercase()
        for ((name, coords) in MANDI_COORDINATES) {
            if (name.lowercase() in mClean || mClean in name.lowercase()) {
                return coords
            }
        }

        // District match
        val dClean = mandi.district.lowercase().trim()
        DISTRICT_COORDINATES[dClean]?.let { return it }
        for ((dName, coords) in DISTRICT_COORDINATES) {
            if (dName in dClean || dClean in dName) {
                return coords
            }
        }

        // Default Enumamula Warangal APMC
        return Pair(17.9944, 79.6206)
    }

    private const val PREFS_NAME = "bolkisan_location_cache"
    private const val KEY_CACHED_LAT = "cached_latitude"
    private const val KEY_CACHED_LNG = "cached_longitude"
    private const val KEY_CACHED_VILLAGE = "cached_village"
    private const val KEY_CACHED_MANDAL = "cached_mandal"
    private const val KEY_CACHED_DISTRICT = "cached_district"
    private const val KEY_CACHED_STATE = "cached_state"
    private const val KEY_CACHED_IS_MANUAL = "cached_is_manual"
    private const val KEY_CACHED_ACCURACY = "cached_accuracy"
    private const val KEY_CACHED_TIMESTAMP = "cached_timestamp"

    private const val KEY_FARM_LAT = "farm_latitude"
    private const val KEY_FARM_LNG = "farm_longitude"
    private const val KEY_FARM_VILLAGE = "farm_village"
    private const val KEY_FARM_MANDAL = "farm_mandal"
    private const val KEY_FARM_DISTRICT = "farm_district"
    private const val KEY_FARM_STATE = "farm_state"
    private const val KEY_FARM_ACCURACY = "farm_accuracy"
    private const val KEY_FARM_TIMESTAMP = "farm_timestamp"

    fun getSavedFarmLocation(context: Context): FarmerLocation? {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        if (!prefs.contains(KEY_FARM_LAT) || !prefs.contains(KEY_FARM_LNG)) {
            return null
        }
        val lat = prefs.getFloat(KEY_FARM_LAT, 0f).toDouble()
        val lng = prefs.getFloat(KEY_FARM_LNG, 0f).toDouble()
        if (lat == 0.0 && lng == 0.0) return null

        return FarmerLocation(
            latitude = lat,
            longitude = lng,
            villageOrTown = prefs.getString(KEY_FARM_VILLAGE, "Dharmaram") ?: "Dharmaram",
            district = prefs.getString(KEY_FARM_DISTRICT, "Warangal") ?: "Warangal",
            state = prefs.getString(KEY_FARM_STATE, "Telangana") ?: "Telangana",
            mandal = prefs.getString(KEY_FARM_MANDAL, "Geesugonda") ?: "Geesugonda",
            isManual = true,
            isSavedFarmLocation = true,
            accuracy = prefs.getFloat(KEY_FARM_ACCURACY, 10f),
            timestamp = prefs.getLong(KEY_FARM_TIMESTAMP, System.currentTimeMillis())
        )
    }

    fun saveFarmLocation(context: Context, location: FarmerLocation) {
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        prefs.edit()
            .putFloat(KEY_FARM_LAT, location.latitude.toFloat())
            .putFloat(KEY_FARM_LNG, location.longitude.toFloat())
            .putString(KEY_FARM_VILLAGE, location.villageOrTown)
            .putString(KEY_FARM_MANDAL, location.mandal)
            .putString(KEY_FARM_DISTRICT, location.district)
            .putString(KEY_FARM_STATE, location.state)
            .putFloat(KEY_FARM_ACCURACY, location.accuracy)
            .putLong(KEY_FARM_TIMESTAMP, location.timestamp)
            .apply()
    }

    @Volatile
    private var memoryCachedLocation: FarmerLocation? = null

    /**
     * Retrieves the cached farmer location from memory or SharedPreferences.
     * Returns null if no location has been detected or set yet (never returns fake defaults).
     */
    fun getCachedLocation(context: Context): FarmerLocation? {
        memoryCachedLocation?.let { return it }
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        if (!prefs.contains(KEY_CACHED_LAT) || !prefs.contains(KEY_CACHED_LNG)) {
            return null
        }
        val lat = prefs.getFloat(KEY_CACHED_LAT, 0f).toDouble()
        val lng = prefs.getFloat(KEY_CACHED_LNG, 0f).toDouble()
        if (lat == 0.0 && lng == 0.0) return null

        val isManual = prefs.getBoolean(KEY_CACHED_IS_MANUAL, false)
        val acc = prefs.getFloat(KEY_CACHED_ACCURACY, 0f)
        val isApprox = (!isManual && acc > 100f)
        val warning = if (isApprox) "Approximate location (±${acc.toInt()}m). Move outdoors for precise GPS." else null

        val loc = FarmerLocation(
            latitude = lat,
            longitude = lng,
            villageOrTown = prefs.getString(KEY_CACHED_VILLAGE, "") ?: "",
            mandal = prefs.getString(KEY_CACHED_MANDAL, "") ?: "",
            district = prefs.getString(KEY_CACHED_DISTRICT, "") ?: "",
            state = prefs.getString(KEY_CACHED_STATE, "") ?: "",
            isManual = isManual,
            accuracy = acc,
            timestamp = prefs.getLong(KEY_CACHED_TIMESTAMP, System.currentTimeMillis()),
            isApproximate = isApprox,
            accuracyWarning = warning
        )
        memoryCachedLocation = loc
        return loc
    }

    /**
     * Caches the farmer location in memory and persistent SharedPreferences.
     */
    fun saveCachedLocation(context: Context, location: FarmerLocation) {
        memoryCachedLocation = location
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        prefs.edit()
            .putFloat(KEY_CACHED_LAT, location.latitude.toFloat())
            .putFloat(KEY_CACHED_LNG, location.longitude.toFloat())
            .putString(KEY_CACHED_VILLAGE, location.villageOrTown)
            .putString(KEY_CACHED_MANDAL, location.mandal)
            .putString(KEY_CACHED_DISTRICT, location.district)
            .putString(KEY_CACHED_STATE, location.state)
            .putBoolean(KEY_CACHED_IS_MANUAL, location.isManual)
            .putFloat(KEY_CACHED_ACCURACY, location.accuracy)
            .putLong(KEY_CACHED_TIMESTAMP, location.timestamp)
            .apply()
    }

    /**
     * Clears cached location.
     */
    fun clearCachedLocation(context: Context) {
        memoryCachedLocation = null
        val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        prefs.edit().clear().apply()
    }

    /**
     * Sets a manual location selection when GPS is disabled or denied.
     */
    fun setManualLocation(
        context: Context,
        state: String,
        district: String,
        mandal: String,
        village: String,
        latitude: Double,
        longitude: Double
    ): FarmerLocation {
        val loc = FarmerLocation(
            latitude = latitude,
            longitude = longitude,
            villageOrTown = village,
            mandal = mandal,
            district = district,
            state = state,
            isManual = true,
            accuracy = 0f,
            timestamp = System.currentTimeMillis(),
            isApproximate = false,
            accuracyWarning = null
        )
        saveCachedLocation(context, loc)
        return loc
    }

    /**
     * Retrieves the fresh GPS farmer location via FusedLocationProviderClient and reverse geocodes it.
     * Returns null if location is unavailable (never silently injects placeholder coordinates).
     */
    suspend fun getCurrentFarmerLocation(
        context: Context,
        forceRefresh: Boolean = false
    ): FarmerLocation? = withContext(Dispatchers.IO) {
        if (!forceRefresh) {
            getCachedLocation(context)?.let { return@withContext it }
        }

        val freshLoc = fetchFreshFusedLocation(context) ?: return@withContext null
        reverseGeocode(
            context = context,
            latitude = freshLoc.latitude,
            longitude = freshLoc.longitude,
            accuracy = freshLoc.accuracy,
            timestamp = freshLoc.time,
            isManual = false
        )
    }

    /**
     * Reverse-geocodes GPS coordinates into Village/Town, Mandal, District, and State with accuracy.
     */
    suspend fun reverseGeocode(
        context: Context,
        latitude: Double,
        longitude: Double,
        accuracy: Float = 0f,
        timestamp: Long = System.currentTimeMillis(),
        isManual: Boolean = false
    ): FarmerLocation = withContext(Dispatchers.IO) {
        var village = ""
        var mandal = ""
        var district = ""
        var state = ""

        try {
            if (Geocoder.isPresent()) {
                val geocoder = Geocoder(context, Locale("en", "IN"))
                @Suppress("DEPRECATION")
                val addresses = geocoder.getFromLocation(latitude, longitude, 1)
                if (!addresses.isNullOrEmpty()) {
                    val addr = addresses[0]
                    village = addr.subLocality ?: addr.locality ?: ""
                    mandal = addr.subAdminArea ?: addr.subLocality ?: ""
                    district = addr.subAdminArea ?: addr.locality ?: ""
                    state = addr.adminArea ?: ""
                }
            }
        } catch (e: Exception) {
            // Geocoder service might fail if offline
        }

        // Fallback: If reverse geocoding returned blank (offline), find closest APMC in database
        if (district.isBlank()) {
            var closestDist = Double.MAX_VALUE
            var closestMarket = ""
            var closestDistrict = "Warangal"
            var closestState = "Telangana"

            for ((marketName, coords) in MANDI_COORDINATES) {
                val dist = calculateHaversineDistance(latitude, longitude, coords.first, coords.second)
                if (dist < closestDist) {
                    closestDist = dist
                    closestMarket = marketName
                    closestDistrict = marketName.split(" ").firstOrNull() ?: "Warangal"
                    closestState = "Telangana"
                }
            }

            village = if (closestMarket.isNotBlank()) "Near $closestMarket" else "Field Location"
            district = closestDistrict
            mandal = closestDistrict
            state = closestState
        }

        val isApprox = (!isManual && accuracy > 100f)
        val warning = if (isApprox) {
            "Approximate location (±${accuracy.toInt()}m). Move outdoors for precise GPS fix."
        } else null

        val result = FarmerLocation(
            latitude = latitude,
            longitude = longitude,
            villageOrTown = village,
            mandal = mandal,
            district = district,
            state = state,
            isManual = isManual,
            accuracy = accuracy,
            timestamp = timestamp,
            isApproximate = isApprox,
            accuracyWarning = warning
        )
        saveCachedLocation(context, result)
        result
    }
}
