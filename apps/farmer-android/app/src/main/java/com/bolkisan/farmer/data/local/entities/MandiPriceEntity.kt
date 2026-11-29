package com.bolkisan.farmer.data.local.entities

import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import com.bolkisan.farmer.data.local.MandiCoordinates

@Entity(
    tableName = "mandi_prices",
    indices = [
        Index(value = ["commodity"]),
        Index(value = ["district"]),
        Index(value = ["market"]),
        Index(value = ["arrivalDate"])
    ]
)
data class MandiPriceEntity(
    @PrimaryKey
    val id: String,
    val market: String,
    val state: String,
    val district: String,
    val commodity: String,
    val variety: String = "",
    val grade: String = "",
    val arrivalDate: String,
    val minPrice: Double,
    val maxPrice: Double,
    val modalPrice: Double,
    val arrivalQuantityQuintals: Double = 0.0,
    val mspPrice: Double? = null,
    val priceTrend: String = "stable",
    val latitude: Double? = null,
    val longitude: Double? = null,
    val distanceKm: Double? = null,
    val lastSyncedAt: Long = System.currentTimeMillis()
) {
    fun getEffectiveCoordinates(): Pair<Double, Double>? {
        if (latitude != null && longitude != null) {
            return Pair(latitude, longitude)
        }
        val loc = MandiCoordinates.getCoordinates(market)
        return loc?.let { Pair(it.latitude, it.longitude) }
    }

    fun calculateDistanceTo(userLat: Double, userLon: Double): Double? {
        val coords = getEffectiveCoordinates() ?: return null
        return MandiCoordinates.calculateDistanceKm(userLat, userLon, coords.first, coords.second)
    }
}
