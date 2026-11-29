package com.bolkisan.farmer.data.local

import kotlin.math.*

data class MandiLocation(
    val id: String,
    val name: String,
    val marketName: String,
    val district: String,
    val state: String,
    val latitude: Double,
    val longitude: Double,
    val isMajorHub: Boolean = false,
    val primaryCommodities: List<String> = emptyList(),
    val aliases: List<String> = emptyList()
)

object MandiCoordinates {

    val MANDI_COORDINATES: Map<String, MandiLocation> = mapOf(
        "warangal_apmc" to MandiLocation(
            id = "warangal_apmc",
            name = "Warangal APMC",
            marketName = "Warangal APMC (Enmamula)",
            district = "Warangal",
            state = "Telangana",
            latitude = 17.9738,
            longitude = 79.6015,
            isMajorHub = true,
            primaryCommodities = listOf("Cotton", "Chilli", "Paddy", "Maize", "Red Gram"),
            aliases = listOf("warangal", "enmamula", "enumamula", "warangal apmc", "enmamula apmc", "enumamula apmc")
        ),
        "khammam_apmc" to MandiLocation(
            id = "khammam_apmc",
            name = "Khammam APMC",
            marketName = "Khammam APMC",
            district = "Khammam",
            state = "Telangana",
            latitude = 17.2473,
            longitude = 80.1514,
            isMajorHub = true,
            primaryCommodities = listOf("Chilli", "Cotton", "Maize"),
            aliases = listOf("khammam", "khammam apmc", "khammam market")
        ),
        "suryapet_apmc" to MandiLocation(
            id = "suryapet_apmc",
            name = "Suryapet APMC",
            marketName = "Suryapet APMC",
            district = "Suryapet",
            state = "Telangana",
            latitude = 17.1439,
            longitude = 79.6239,
            isMajorHub = true,
            primaryCommodities = listOf("Paddy", "Red Gram", "Cotton"),
            aliases = listOf("suryapet", "suryapet apmc")
        ),
        "jangaon_apmc" to MandiLocation(
            id = "jangaon_apmc",
            name = "Jangaon APMC",
            marketName = "Jangaon APMC",
            district = "Jangaon",
            state = "Telangana",
            latitude = 17.7231,
            longitude = 79.1818,
            isMajorHub = false,
            primaryCommodities = listOf("Cotton", "Paddy", "Red Gram"),
            aliases = listOf("jangaon", "jangaon apmc")
        ),
        "mahabubabad_apmc" to MandiLocation(
            id = "mahabubabad_apmc",
            name = "Mahabubabad APMC",
            marketName = "Mahabubabad APMC",
            district = "Mahabubabad",
            state = "Telangana",
            latitude = 17.5986,
            longitude = 80.0039,
            isMajorHub = false,
            primaryCommodities = listOf("Chilli", "Cotton", "Maize"),
            aliases = listOf("mahabubabad", "mahabubabad apmc", "mahbubabad apmc")
        ),
        "karimnagar_apmc" to MandiLocation(
            id = "karimnagar_apmc",
            name = "Karimnagar APMC",
            marketName = "Karimnagar APMC",
            district = "Karimnagar",
            state = "Telangana",
            latitude = 18.4386,
            longitude = 79.1288,
            isMajorHub = true,
            primaryCommodities = listOf("Paddy", "Maize", "Cotton"),
            aliases = listOf("karimnagar", "karimnagar apmc")
        ),
        "nizamabad_apmc" to MandiLocation(
            id = "nizamabad_apmc",
            name = "Nizamabad APMC",
            marketName = "Nizamabad APMC",
            district = "Nizamabad",
            state = "Telangana",
            latitude = 18.6725,
            longitude = 78.0941,
            isMajorHub = true,
            primaryCommodities = listOf("Paddy", "Maize", "Soybean", "Turmeric"),
            aliases = listOf("nizamabad", "nizamabad apmc")
        ),
        "nalgonda_apmc" to MandiLocation(
            id = "nalgonda_apmc",
            name = "Nalgonda APMC",
            marketName = "Nalgonda APMC",
            district = "Nalgonda",
            state = "Telangana",
            latitude = 17.0575,
            longitude = 79.2684,
            isMajorHub = false,
            primaryCommodities = listOf("Paddy", "Red Gram", "Cotton"),
            aliases = listOf("nalgonda", "nalgonda apmc")
        ),
        "badepalli_apmc" to MandiLocation(
            id = "badepalli_apmc",
            name = "Badepalli APMC",
            marketName = "Badepalli / Jadcherla APMC",
            district = "Mahbubnagar",
            state = "Telangana",
            latitude = 16.7645,
            longitude = 78.1408,
            isMajorHub = true,
            primaryCommodities = listOf("Cotton", "Red Gram", "Bengal Gram"),
            aliases = listOf("badepalli", "jadcherla", "badepalli apmc", "jadcherla apmc", "mahbubnagar apmc")
        ),
        "adilabad_apmc" to MandiLocation(
            id = "adilabad_apmc",
            name = "Adilabad APMC",
            marketName = "Adilabad APMC",
            district = "Adilabad",
            state = "Telangana",
            latitude = 19.6641,
            longitude = 78.5320,
            isMajorHub = true,
            primaryCommodities = listOf("Cotton", "Soybean", "Bengal Gram"),
            aliases = listOf("adilabad", "adilabad apmc")
        ),
        "miryalaguda_apmc" to MandiLocation(
            id = "miryalaguda_apmc",
            name = "Miryalaguda APMC",
            marketName = "Miryalaguda APMC",
            district = "Nalgonda",
            state = "Telangana",
            latitude = 16.8727,
            longitude = 79.5644,
            isMajorHub = true,
            primaryCommodities = listOf("Paddy"),
            aliases = listOf("miryalaguda", "miryalaguda apmc", "miryalguda apmc")
        ),
        "guntur_apmc" to MandiLocation(
            id = "guntur_apmc",
            name = "Guntur APMC",
            marketName = "Guntur APMC (Mirchi Yard)",
            district = "Guntur",
            state = "Andhra Pradesh",
            latitude = 16.3067,
            longitude = 80.4365,
            isMajorHub = true,
            primaryCommodities = listOf("Chilli", "Cotton"),
            aliases = listOf("guntur", "guntur apmc", "guntur mirchi yard")
        ),
        "kurnool_apmc" to MandiLocation(
            id = "kurnool_apmc",
            name = "Kurnool APMC",
            marketName = "Kurnool APMC",
            district = "Kurnool",
            state = "Andhra Pradesh",
            latitude = 15.8281,
            longitude = 78.0373,
            isMajorHub = true,
            primaryCommodities = listOf("Bengal Gram", "Tomato", "Chilli", "Onion"),
            aliases = listOf("kurnool", "kurnool apmc")
        ),
        "bowenpally_apmc" to MandiLocation(
            id = "bowenpally_apmc",
            name = "Bowenpally APMC",
            marketName = "Bowenpally APMC",
            district = "Hyderabad",
            state = "Telangana",
            latitude = 17.4764,
            longitude = 78.4867,
            isMajorHub = true,
            primaryCommodities = listOf("Tomato", "Vegetables"),
            aliases = listOf("bowenpally", "bowenpally apmc", "hyderabad apmc")
        ),
        "madanapalle_apmc" to MandiLocation(
            id = "madanapalle_apmc",
            name = "Madanapalle APMC",
            marketName = "Madanapalle APMC",
            district = "Annamayya",
            state = "Andhra Pradesh",
            latitude = 13.5560,
            longitude = 78.5010,
            isMajorHub = true,
            primaryCommodities = listOf("Tomato"),
            aliases = listOf("madanapalle", "madanapalle apmc")
        ),
        "rajkot_apmc" to MandiLocation(
            id = "rajkot_apmc",
            name = "Rajkot APMC",
            marketName = "Rajkot APMC",
            district = "Rajkot",
            state = "Gujarat",
            latitude = 22.3039,
            longitude = 70.8022,
            isMajorHub = true,
            primaryCommodities = listOf("Cotton", "Groundnut"),
            aliases = listOf("rajkot", "rajkot apmc")
        ),
        "amravati_apmc" to MandiLocation(
            id = "amravati_apmc",
            name = "Amravati APMC",
            marketName = "Amravati APMC",
            district = "Amravati",
            state = "Maharashtra",
            latitude = 20.9320,
            longitude = 77.7523,
            isMajorHub = true,
            primaryCommodities = listOf("Cotton", "Soybean"),
            aliases = listOf("amravati", "amravati apmc")
        ),
        "latur_apmc" to MandiLocation(
            id = "latur_apmc",
            name = "Latur APMC",
            marketName = "Latur APMC",
            district = "Latur",
            state = "Maharashtra",
            latitude = 18.4088,
            longitude = 76.5604,
            isMajorHub = true,
            primaryCommodities = listOf("Soybean", "Bengal Gram"),
            aliases = listOf("latur", "latur apmc")
        ),
        "indore_apmc" to MandiLocation(
            id = "indore_apmc",
            name = "Indore APMC",
            marketName = "Indore APMC (Laxmibai Nagar)",
            district = "Indore",
            state = "Madhya Pradesh",
            latitude = 22.7196,
            longitude = 75.8577,
            isMajorHub = true,
            primaryCommodities = listOf("Soybean", "Wheat", "Bengal Gram"),
            aliases = listOf("indore", "indore apmc")
        ),
        "byadagi_apmc" to MandiLocation(
            id = "byadagi_apmc",
            name = "Byadagi APMC",
            marketName = "Byadagi APMC",
            district = "Haveri",
            state = "Karnataka",
            latitude = 14.6828,
            longitude = 75.4858,
            isMajorHub = true,
            primaryCommodities = listOf("Chilli"),
            aliases = listOf("byadagi", "byadagi apmc")
        )
    )

    fun getCoordinates(marketName: String?): MandiLocation? {
        if (marketName.isNullOrBlank()) return null
        val cleaned = marketName.trim().lowercase()

        // 1. Direct key match
        MANDI_COORDINATES[cleaned]?.let { return it }

        // 2. Name or alias match
        for ((_, loc) in MANDI_COORDINATES) {
            if (cleaned == loc.name.lowercase() || cleaned == loc.marketName.lowercase()) {
                return loc
            }
            if (loc.aliases.any { it.equals(cleaned, ignoreCase = true) || cleaned.contains(it, ignoreCase = true) || it.contains(cleaned, ignoreCase = true) }) {
                return loc
            }
        }

        // 3. District partial match
        for ((_, loc) in MANDI_COORDINATES) {
            if (cleaned.contains(loc.district.lowercase())) {
                return loc
            }
        }

        return null
    }

    fun calculateDistanceKm(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val r = 6371.0 // Radius of earth in km
        val dLat = Math.toRadians(lat2 - lat1)
        val dLon = Math.toRadians(lon2 - lon1)
        val a = sin(dLat / 2).pow(2) + cos(Math.toRadians(lat1)) * cos(Math.toRadians(lat2)) * sin(dLon / 2).pow(2)
        val c = 2 * atan2(sqrt(a), sqrt(1 - a))
        return (r * c * 10.0).roundToInt() / 10.0
    }

    fun getNearestMandis(
        userLat: Double,
        userLon: Double,
        limit: Int = 5,
        commodity: String? = null
    ): List<Pair<MandiLocation, Double>> {
        val scored = MANDI_COORDINATES.values.mapNotNull { loc ->
            if (commodity != null) {
                val hasCrop = loc.primaryCommodities.any { it.equals(commodity, ignoreCase = true) }
                if (!hasCrop) return@mapNotNull null
            }
            val dist = calculateDistanceKm(userLat, userLon, loc.latitude, loc.longitude)
            Pair(loc, dist)
        }.sortedBy { it.second }

        return scored.take(limit)
    }
}
