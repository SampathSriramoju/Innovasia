package com.bolkisan.farmer.presentation.mandi

import android.Manifest
import android.content.Intent
import android.provider.Settings
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.*
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.bolkisan.farmer.data.local.entities.MandiPriceEntity
import com.bolkisan.farmer.data.repository.BolKisanRepository
import com.bolkisan.farmer.presentation.common.localizedCropName
import com.bolkisan.farmer.theme.*
import com.bolkisan.farmer.util.FarmerLocation
import com.bolkisan.farmer.util.LocationHelper
import com.bolkisan.farmer.util.MandiPriceWithDistance
import kotlinx.coroutines.launch
import java.text.NumberFormat
import java.text.SimpleDateFormat
import java.util.*

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MarketPricesScreen(
    repository: BolKisanRepository,
    onBack: () -> Unit = {}
) {
    val context = LocalContext.current
    val coroutineScope = rememberCoroutineScope()

    val isOnline by repository.isOnline.collectAsState()
    val currentLang by repository.languageFlow.collectAsState()

    // Location state - initialize immediately from cache
    var farmerLocation by remember { mutableStateOf<FarmerLocation?>(LocationHelper.getCachedLocation(context)) }
    var isLocating by remember { mutableStateOf(false) }
    var locationPermissionDenied by remember { mutableStateOf(false) }
    var gpsDisabled by remember { mutableStateOf(false) }
    var showPermissionRationale by remember { mutableStateOf(false) }
    var showManualLocationDialog by remember { mutableStateOf(false) }

    // Filter & Sort state
    var selectedCommodity by remember { mutableStateOf<String?>(null) }
    var selectedSortBy by remember { mutableStateOf("distance") } // "distance", "price_desc", "price_asc"
    var isRefreshing by remember { mutableStateOf(false) }
    var lastSyncTimestamp by remember { mutableStateOf<Long?>(null) }

    // Effective coordinates (defaults to Warangal APMC center if no GPS yet)
    val effectiveLat = farmerLocation?.latitude ?: 17.9738
    val effectiveLon = farmerLocation?.longitude ?: 79.6015

    // Mandi prices collected with distance from Room DB
    val nearbyPricesList by repository.getNearbyOfflineMarketPrices(
        latitude = effectiveLat,
        longitude = effectiveLon,
        commodity = selectedCommodity,
        sortBy = selectedSortBy
    ).collectAsState(initial = emptyList())

    // Compute Best Market Recommendation banner data
    val bestRecommendation = remember(nearbyPricesList) {
        if (nearbyPricesList.isEmpty()) null
        else {
            val bestItem = nearbyPricesList.maxByOrNull {
                if (it.entity.modalPrice > 0) it.entity.modalPrice else it.entity.maxPrice
            }
            val validPriceItems = nearbyPricesList.filter { it.entity.modalPrice > 0 || it.entity.minPrice > 0 }
            val lowestItem = validPriceItems.minByOrNull {
                if (it.entity.minPrice > 0) it.entity.minPrice else it.entity.modalPrice
            }

            if (bestItem != null) {
                val highestPrice = if (bestItem.entity.maxPrice > 0) bestItem.entity.maxPrice else bestItem.entity.modalPrice
                val modalPrice = bestItem.entity.modalPrice
                val lowestPrice = if (lowestItem != null) {
                    if (lowestItem.entity.minPrice > 0) lowestItem.entity.minPrice else lowestItem.entity.modalPrice
                } else highestPrice
                val priceDiff = (highestPrice - lowestPrice).coerceAtLeast(0.0)

                BestMarketRecommendation(
                    marketName = bestItem.entity.market,
                    district = bestItem.entity.district,
                    state = bestItem.entity.state,
                    commodity = bestItem.entity.commodity,
                    modalPrice = modalPrice,
                    highestPrice = highestPrice,
                    lowestPrice = lowestPrice,
                    priceGain = priceDiff,
                    distanceKm = bestItem.distanceKm,
                    isEstimatedDistance = bestItem.isEstimatedDistance,
                    bestItem = bestItem,
                    lowestMarketName = lowestItem?.entity?.market ?: ""
                )
            } else null
        }
    }

    // Function to acquire location and sync
    fun detectLocationAndSync(forceRefresh: Boolean = false) {
        if (!LocationHelper.hasLocationPermission(context)) {
            showPermissionRationale = true
            return
        }

        if (!LocationHelper.isLocationProviderEnabled(context)) {
            gpsDisabled = true
        }

        isLocating = true
        coroutineScope.launch {
            val loc = LocationHelper.getBestLocation(context)
            val resolvedLocation = if (loc != null) {
                LocationHelper.reverseGeocode(context, loc.latitude, loc.longitude, loc.accuracy, loc.time)
            } else {
                // Check cache first before baseline
                LocationHelper.getCachedLocation(context) ?: FarmerLocation(
                    latitude = 17.9738,
                    longitude = 79.6015,
                    villageOrTown = "Enumamula",
                    district = "Warangal",
                    state = "Telangana",
                    isManual = false
                )
            }

            farmerLocation = resolvedLocation
            LocationHelper.saveCachedLocation(context, resolvedLocation)
            repository.updateFarmerLocation(resolvedLocation)
            isLocating = false
            gpsDisabled = false

            // Trigger sync with backend if online
            if (isOnline || forceRefresh) {
                isRefreshing = true
                val result = repository.syncNearbyMarketPrices(
                    latitude = resolvedLocation.latitude,
                    longitude = resolvedLocation.longitude,
                    commodity = selectedCommodity,
                    sortBy = selectedSortBy
                )
                isRefreshing = false
                lastSyncTimestamp = repository.getLastMandiSyncTime()
                if (result.isSuccess) {
                    val count = result.getOrDefault(0)
                    if (count > 0) {
                        val msg = when (currentLang) {
                            "te" -> "$count మార్కెట్ ధరలు నవీకరించబడ్డాయి"
                            "hi" -> "$count मंडी भाव अपडेट किए गए"
                            else -> "Updated $count nearby mandi prices"
                        }
                        Toast.makeText(context, msg, Toast.LENGTH_SHORT).show()
                    }
                }
            }
        }
    }

    // Permission launcher
    val permissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestMultiplePermissions()
    ) { permissions ->
        val granted = permissions[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
                permissions[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        if (granted) {
            locationPermissionDenied = false
            detectLocationAndSync()
        } else {
            locationPermissionDenied = true
            // Default to Warangal for manual override
            farmerLocation = FarmerLocation(
                latitude = 17.9738,
                longitude = 79.6015,
                villageOrTown = "Enumamula",
                district = "Warangal",
                state = "Telangana",
                isManual = true
            )
        }
    }

    // Initial launch: seed database and attempt location detection
    LaunchedEffect(Unit) {
        lastSyncTimestamp = repository.getLastMandiSyncTime()
        repository.seedOfflineKnowledgeIfEmpty()
        if (LocationHelper.hasLocationPermission(context)) {
            detectLocationAndSync()
        } else {
            showPermissionRationale = true
        }
    }

    // Evaluate sync age badge
    val now = System.currentTimeMillis()
    val syncAgeMs = lastSyncTimestamp?.let { now - it }
    val isWithin24Hours = syncAgeMs != null && syncAgeMs < (24 * 60 * 60 * 1000L)

    val (badgeText, badgeBg, badgeFg) = when {
        nearbyPricesList.isEmpty() -> Triple(
            when (currentLang) {
                "te" -> "ధరలు అందుబాటులో లేవు"
                "hi" -> "भाव उपलब्ध नहीं हैं"
                else -> "No Data Available"
            },
            Color(0xFFF3F4F6),
            Color(0xFF6B7280)
        )
        isWithin24Hours && isOnline -> Triple(
            when (currentLang) {
                "te" -> "తాజా ప్రభుత్వ ధరలు (AGMARKNET లైవ్)"
                "hi" -> "ताजा सरकारी भाव (AGMARKNET लाइव)"
                else -> "Live Govt Data (AGMARKNET)"
            },
            Color(0xFFDCFCE7),
            Color(0xFF14532D)
        )
        else -> Triple(
            when (currentLang) {
                "te" -> "ఆఫ్‌లైన్ నిల్వ ధరలు (గత సమాచారం)"
                "hi" -> "ऑफ़लाइन सहेजे गए भाव"
                else -> "Offline Cached Prices"
            },
            Color(0xFFFEF3C7),
            Color(0xFF92400E)
        )
    }

    val offlineBannerText = when (currentLang) {
        "te" -> "ఆఫ్‌లైన్ మోడ్: మీ పరికరంలో నిల్వ చేసిన గత మార్కెట్ ధరలు మరియు రవాణా దూరం చూపిస్తున్నాము."
        "hi" -> "ऑफ़लाइन मोड: फोन में सहेजे गए मंडी भाव और अनुमानित दूरी दिखाई जा रही है।"
        else -> "Offline Mode: Showing cached market prices and calculated distances from your location."
    }

    Scaffold(
        topBar = {
            Surface(
                modifier = Modifier.fillMaxWidth(),
                color = CardWhite,
                shadowElevation = 2.dp,
                border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconButton(
                            onClick = onBack,
                            modifier = Modifier.size(36.dp)
                        ) {
                            Icon(
                                Icons.Default.ArrowBack,
                                contentDescription = "Back",
                                tint = ForestGreenPrimary
                            )
                        }
                        Spacer(modifier = Modifier.width(8.dp))
                        Column {
                            Text(
                                text = when (currentLang) {
                                    "te" -> "సమీప మండి ధరలు"
                                    "hi" -> "नजदीकी मंडी भाव"
                                    else -> "Nearby Mandi Prices"
                                },
                                fontSize = 18.sp,
                                fontWeight = FontWeight.Bold,
                                color = ForestGreenPrimary
                            )
                            Text(
                                text = when (currentLang) {
                                    "te" -> "ఆటోమేటిక్ స్థాన ఆధారిత మార్కెట్ సమాచారం"
                                    "hi" -> "स्थान आधारित स्वचालित मंडी विवरण"
                                    else -> "Automatic Location-Based Market Rates"
                                },
                                fontSize = 11.sp,
                                color = DarkEarthFg.copy(alpha = 0.7f)
                            )
                        }
                    }

                    // Refresh GPS & Price button
                    IconButton(
                        onClick = { detectLocationAndSync(forceRefresh = true) },
                        modifier = Modifier.size(36.dp)
                    ) {
                        if (isRefreshing || isLocating) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(20.dp),
                                strokeWidth = 2.dp,
                                color = ForestGreenPrimary
                            )
                        } else {
                            Icon(
                                Icons.Default.Refresh,
                                contentDescription = "Refresh",
                                tint = ForestGreenPrimary
                            )
                        }
                    }
                }
            }
        }
    ) { paddingValues ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
                .background(MintCreamBg)
        ) {
            // 1. Offline Top Warning Banner
            if (!isOnline) {
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    color = Color(0xFFFFFBEB),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFFDE68A))
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            Icons.Default.CloudOff,
                            contentDescription = null,
                            tint = Color(0xFFD97706),
                            modifier = Modifier.size(18.dp)
                        )
                        Spacer(modifier = Modifier.width(10.dp))
                        Text(
                            text = offlineBannerText,
                            fontSize = 11.5.sp,
                            fontWeight = FontWeight.Medium,
                            color = Color(0xFF92400E),
                            lineHeight = 16.sp
                        )
                    }
                }
            }

            // 2. GPS Disabled Warning (If GPS is off)
            if (gpsDisabled) {
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    color = Color(0xFFFEF2F2),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFFECACA))
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 8.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.weight(1f)
                        ) {
                            Icon(
                                Icons.Default.LocationOff,
                                contentDescription = null,
                                tint = Color(0xFFDC2626),
                                modifier = Modifier.size(18.dp)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = when (currentLang) {
                                    "te" -> "GPS ఆఫ్‌లో ఉంది. సమీప మండిలను చూడటానికి ఆన్ చేయండి."
                                    "hi" -> "GPS बंद है। नजदीकी मंडी देखने के लिए GPS चालू करें।"
                                    else -> "GPS is disabled. Turn on to detect nearest mandis."
                                },
                                fontSize = 11.5.sp,
                                color = Color(0xFF991B1B)
                            )
                        }
                        Button(
                            onClick = {
                                try {
                                    context.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS))
                                } catch (_: Exception) {}
                            },
                            colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFDC2626)),
                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                            modifier = Modifier.height(30.dp)
                        ) {
                            Text(
                                text = when (currentLang) {
                                    "te" -> "ఆన్ చేయండి"
                                    "hi" -> "चालू करें"
                                    else -> "Turn On"
                                },
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }
                    }
                }
            }

            // 3. Farmer Detected Location Card (Prominent Header)
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 12.dp, vertical = 8.dp),
                shape = RoundedCornerShape(16.dp),
                color = CardWhite,
                shadowElevation = 2.dp,
                border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
            ) {
                Column(modifier = Modifier.padding(14.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(
                                modifier = Modifier
                                    .size(36.dp)
                                    .clip(CircleShape)
                                    .background(Color(0xFFE8F5E9)),
                                contentAlignment = Alignment.Center
                            ) {
                                Icon(
                                    Icons.Default.MyLocation,
                                    contentDescription = null,
                                    tint = ForestGreenPrimary,
                                    modifier = Modifier.size(20.dp)
                                )
                            }
                            Spacer(modifier = Modifier.width(10.dp))
                            Column {
                                Text(
                                    text = when (currentLang) {
                                        "te" -> "మీ ప్రస్తుత ప్రాంతం"
                                        "hi" -> "आपका वर्तमान स्थान"
                                        else -> "Your Current Location"
                                    },
                                    fontSize = 11.sp,
                                    color = MutedSlate,
                                    fontWeight = FontWeight.Medium
                                )
                                val locationTitle = farmerLocation?.let {
                                    "${if (it.villageOrTown.isNotBlank()) it.villageOrTown + ", " else ""}${it.district} (${it.state})"
                                } ?: when (currentLang) {
                                    "te" -> "లొకేషన్ గుర్తిస్తోంది..."
                                    "hi" -> "स्थान खोज रहे हैं..."
                                    else -> "Detecting location..."
                                }
                                Text(
                                    text = locationTitle,
                                    fontSize = 15.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = DarkEarthFg,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                        }

                        // Change Location Button
                        OutlinedButton(
                            onClick = { showManualLocationDialog = true },
                            shape = RoundedCornerShape(20.dp),
                            border = androidx.compose.foundation.BorderStroke(1.dp, ForestGreenPrimary),
                            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 4.dp),
                            modifier = Modifier.height(32.dp)
                        ) {
                            Icon(
                                Icons.Default.EditLocation,
                                contentDescription = null,
                                tint = ForestGreenPrimary,
                                modifier = Modifier.size(14.dp)
                            )
                            Spacer(modifier = Modifier.width(4.dp))
                            Text(
                                text = when (currentLang) {
                                    "te" -> "మార్చండి"
                                    "hi" -> "बदलें"
                                    else -> "Change"
                                },
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold,
                                color = ForestGreenPrimary
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(8.dp))
                    HorizontalDivider(color = Color(0xFFF3F4F6), thickness = 0.8.dp)
                    Spacer(modifier = Modifier.height(6.dp))

                    // Status and Count Badge
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = badgeBg,
                            border = androidx.compose.foundation.BorderStroke(0.5.dp, badgeFg.copy(alpha = 0.3f))
                        ) {
                            Text(
                                text = badgeText,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Bold,
                                color = badgeFg,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                            )
                        }

                        Text(
                            text = when (currentLang) {
                                "te" -> "${nearbyPricesList.size} సమీప మార్కెట్లు కనుగొనబడ్డాయి"
                                "hi" -> "${nearbyPricesList.size} नजदीकी मंडियां मिलीं"
                                else -> "${nearbyPricesList.size} nearby mandis found"
                            },
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Medium,
                            color = DarkEarthFg.copy(alpha = 0.8f)
                        )
                    }
                }
            }

            // 4. Sorting Selector Strip
            Surface(
                modifier = Modifier.fillMaxWidth(),
                color = CardWhite,
                border = androidx.compose.foundation.BorderStroke(0.5.dp, SproutBorder)
            ) {
                Column(modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)) {
                    Text(
                        text = when (currentLang) {
                            "te" -> "క్రమబద్ధీకరణ (Sort By):"
                            "hi" -> "क्रमबद्ध करें (Sort By):"
                            else -> "Sort By:"
                        },
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        color = MutedSlate
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        // 1. Nearest Mandi (distance)
                        FilterChip(
                            selected = selectedSortBy == "distance",
                            onClick = { selectedSortBy = "distance" },
                            label = {
                                Text(
                                    text = when (currentLang) {
                                        "te" -> "📍 సమీప మార్కెట్ (దూరం)"
                                        "hi" -> "📍 नजदीकी मंडी (दूरी)"
                                        else -> "📍 Nearest Mandi"
                                    },
                                    fontSize = 11.5.sp,
                                    fontWeight = if (selectedSortBy == "distance") FontWeight.Bold else FontWeight.Normal
                                )
                            },
                            leadingIcon = if (selectedSortBy == "distance") {
                                { Icon(Icons.Default.Check, contentDescription = null, modifier = Modifier.size(14.dp)) }
                            } else null
                        )

                        // 2. Highest Price (price_desc)
                        FilterChip(
                            selected = selectedSortBy == "price_desc",
                            onClick = { selectedSortBy = "price_desc" },
                            label = {
                                Text(
                                    text = when (currentLang) {
                                        "te" -> "📈 అత్యధిక ధర (High)"
                                        "hi" -> "📈 उच्चतम भाव (High)"
                                        else -> "📈 Highest Price"
                                    },
                                    fontSize = 11.5.sp,
                                    fontWeight = if (selectedSortBy == "price_desc") FontWeight.Bold else FontWeight.Normal
                                )
                            },
                            leadingIcon = if (selectedSortBy == "price_desc") {
                                { Icon(Icons.Default.Check, contentDescription = null, modifier = Modifier.size(14.dp)) }
                            } else null
                        )

                        // 3. Lowest Price (price_asc)
                        FilterChip(
                            selected = selectedSortBy == "price_asc",
                            onClick = { selectedSortBy = "price_asc" },
                            label = {
                                Text(
                                    text = when (currentLang) {
                                        "te" -> "📉 తక్కువ ధర (Low)"
                                        "hi" -> "📉 न्यूनतम भाव (Low)"
                                        else -> "📉 Lowest Price"
                                    },
                                    fontSize = 11.5.sp,
                                    fontWeight = if (selectedSortBy == "price_asc") FontWeight.Bold else FontWeight.Normal
                                )
                            },
                            leadingIcon = if (selectedSortBy == "price_asc") {
                                { Icon(Icons.Default.Check, contentDescription = null, modifier = Modifier.size(14.dp)) }
                            } else null
                        )
                    }
                }
            }

            // 5. Crop Filter Chips Strip
            Surface(
                modifier = Modifier.fillMaxWidth(),
                color = MintCreamBg
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState())
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    val allCrops = listOf(
                        null to when (currentLang) {
                            "te" -> "అన్ని పంటలు"
                            "hi" -> "सभी फसलें"
                            else -> "All Crops"
                        },
                        "Cotton" to localizedCropName("Cotton", currentLang),
                        "Paddy" to localizedCropName("Paddy", currentLang),
                        "Chilli" to localizedCropName("Chilli", currentLang),
                        "Maize" to localizedCropName("Maize", currentLang),
                        "Tomato" to localizedCropName("Tomato", currentLang),
                        "Wheat" to localizedCropName("Wheat", currentLang),
                        "Soybean" to localizedCropName("Soybean", currentLang),
                        "Chickpea" to localizedCropName("Chickpea", currentLang)
                    )

                    allCrops.forEach { (cropKey, label) ->
                        val isSelected = selectedCommodity == cropKey
                        FilterChip(
                            selected = isSelected,
                            onClick = {
                                selectedCommodity = cropKey
                                detectLocationAndSync()
                            },
                            label = {
                                Text(
                                    text = label,
                                    fontSize = 12.sp,
                                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal
                                )
                            }
                        )
                    }
                }
            }

            // 6. Nearby Mandi Prices List
            if (nearbyPricesList.isEmpty()) {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(24.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Card(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .border(1.dp, SproutBorder, RoundedCornerShape(16.dp)),
                        colors = CardDefaults.cardColors(containerColor = CardWhite)
                    ) {
                        Column(
                            modifier = Modifier.padding(24.dp),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Icon(
                                Icons.Default.Storefront,
                                contentDescription = null,
                                tint = MutedSlate,
                                modifier = Modifier.size(48.dp)
                            )
                            Spacer(modifier = Modifier.height(12.dp))
                            Text(
                                text = when (currentLang) {
                                    "te" -> "ఎంపిక చేసిన పంటకు సమీప మండి ధరలు అందుబాటులో లేవు"
                                    "hi" -> "चयनित फसल के लिए नजदीकी मंडी भाव उपलब्ध नहीं हैं"
                                    else -> "No nearby market prices found for selected crop"
                                },
                                fontSize = 14.sp,
                                fontWeight = FontWeight.Bold,
                                color = DarkEarthFg,
                                textAlign = TextAlign.Center
                            )
                            Spacer(modifier = Modifier.height(16.dp))
                            Button(
                                onClick = {
                                    selectedCommodity = null
                                    detectLocationAndSync()
                                },
                                colors = ButtonDefaults.buttonColors(containerColor = ForestGreenPrimary)
                            ) {
                                Icon(Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(
                                    text = when (currentLang) {
                                        "te" -> "అన్ని పంటల ధరలను చూపించు"
                                        "hi" -> "सभी फसल भाव दिखाएं"
                                        else -> "Show All Crop Prices"
                                    }
                                )
                            }
                        }
                    }
                }
            } else {
                LazyColumn(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(horizontal = 12.dp),
                    contentPadding = PaddingValues(vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    item(key = "best_market_recommendation_banner") {
                        bestRecommendation?.let { rec ->
                            BestMarketRecommendationBanner(
                                rec = rec,
                                currentLang = currentLang
                            )
                        }
                    }

                    items(nearbyPricesList, key = { it.entity.id }) { item ->
                        NearbyMandiPriceCard(
                            item = item,
                            currentLang = currentLang
                        )
                    }
                }
            }
        }
    }

    // Permission Rationale Educational Dialog
    if (showPermissionRationale) {
        AlertDialog(
            onDismissRequest = {
                showPermissionRationale = false
                locationPermissionDenied = true
            },
            icon = {
                Icon(
                    Icons.Default.LocationOn,
                    contentDescription = null,
                    tint = ForestGreenPrimary,
                    modifier = Modifier.size(36.dp)
                )
            },
            title = {
                Text(
                    text = when (currentLang) {
                        "te" -> "లొకేషన్ అనుమతి అవసరం"
                        "hi" -> "स्थान अनुमति आवश्यक"
                        else -> "Location Access Needed"
                    },
                    fontWeight = FontWeight.Bold,
                    fontSize = 18.sp,
                    color = ForestGreenPrimary
                )
            },
            text = {
                Text(
                    text = when (currentLang) {
                        "te" -> "మీ గ్రామం లేదా మండలానికి సమీపంలో ఉన్న మార్కెట్ యార్డులు, కచ్చితమైన రవాణా దూరం (కి.మీ) మరియు గరిష్ట మండి ధరలను కనుగొనడానికి బోల్ కిసాన్ మీ ప్రస్తుత స్థానాన్ని ఉపయోగిస్తుంది. మేము బ్యాక్‌గ్రౌండ్‌లో ట్రాక్ చేయము."
                        "hi" -> "बोल किसान आपकी नजदीकी मंडियों, सही परिवहन दूरी (किमी) और उच्चतम भाव दिखाने के लिए आपके वर्तमान स्थान का उपयोग करता है। बैकग्राउंड में कोई ट्रैकिंग नहीं होती है।"
                        else -> "Bol Kisan uses your foreground location to discover the nearest APMC Mandis, calculate real transport distance, and compare crop modal prices to save marketing costs. No background tracking."
                    },
                    fontSize = 13.5.sp,
                    color = DarkEarthFg,
                    lineHeight = 18.sp
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        showPermissionRationale = false
                        permissionLauncher.launch(
                            arrayOf(
                                Manifest.permission.ACCESS_FINE_LOCATION,
                                Manifest.permission.ACCESS_COARSE_LOCATION
                            )
                        )
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = ForestGreenPrimary)
                ) {
                    Text(
                        text = when (currentLang) {
                            "te" -> "అనుమతించండి"
                            "hi" -> "अनुमति दें"
                            else -> "Allow Location"
                        }
                    )
                }
            },
            dismissButton = {
                TextButton(
                    onClick = {
                        showPermissionRationale = false
                        locationPermissionDenied = true
                        showManualLocationDialog = true
                    }
                ) {
                    Text(
                        text = when (currentLang) {
                            "te" -> "మాన్యువల్‌గా ఎంచుకోండి"
                            "hi" -> "मैन्युअल चुनें"
                            else -> "Choose Manually"
                        },
                        color = MutedSlate
                    )
                }
            }
        )
    }

    // Manual Location Selection Dialog
    if (showManualLocationDialog) {
        val knownDistricts = listOf(
            "Warangal" to "Telangana",
            "Khammam" to "Telangana",
            "Suryapet" to "Telangana",
            "Jangaon" to "Telangana",
            "Mahabubabad" to "Telangana",
            "Karimnagar" to "Telangana",
            "Nizamabad" to "Telangana",
            "Nalgonda" to "Telangana",
            "Mahbubnagar" to "Telangana",
            "Adilabad" to "Telangana",
            "Hyderabad" to "Telangana",
            "Guntur" to "Andhra Pradesh",
            "Kurnool" to "Andhra Pradesh",
            "Annamayya" to "Andhra Pradesh",
            "Latur" to "Maharashtra",
            "Akola" to "Maharashtra",
            "Indore" to "Madhya Pradesh",
            "Rajkot" to "Gujarat"
        )

        AlertDialog(
            onDismissRequest = { showManualLocationDialog = false },
            title = {
                Text(
                    text = when (currentLang) {
                        "te" -> "మీ జిల్లాను ఎంచుకోండి"
                        "hi" -> "अपना जिला चुनें"
                        else -> "Select Your District"
                    },
                    fontWeight = FontWeight.Bold,
                    fontSize = 17.sp,
                    color = ForestGreenPrimary
                )
            },
            text = {
                Column(modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = when (currentLang) {
                            "te" -> "GPS లేకుండా సమీప మండిలను వీక్షించడానికి జిల్లాను ఎంచుకోండి:"
                            "hi" -> "बिना GPS नजदीकी मंडी भाव देखने के लिए जिला चुनें:"
                            else -> "Choose a district to calculate distance and nearby rates:"
                        },
                        fontSize = 12.sp,
                        color = MutedSlate
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    LazyColumn(modifier = Modifier.heightIn(max = 300.dp)) {
                        items(knownDistricts) { (dist, st) ->
                            val coords = LocationHelper.DISTRICT_COORDINATES[dist.lowercase()] ?: Pair(17.9738, 79.6015)
                            val isSelected = farmerLocation?.district?.equals(dist, ignoreCase = true) == true
                            Surface(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable {
                                        farmerLocation = FarmerLocation(
                                            latitude = coords.first,
                                            longitude = coords.second,
                                            villageOrTown = dist,
                                            district = dist,
                                            state = st,
                                            isManual = true
                                        )
                                        showManualLocationDialog = false
                                        detectLocationAndSync()
                                    },
                                color = if (isSelected) Color(0xFFE8F5E9) else Color.Transparent,
                                shape = RoundedCornerShape(8.dp)
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(
                                        text = "$dist ($st)",
                                        fontSize = 14.sp,
                                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
                                        color = if (isSelected) ForestGreenPrimary else DarkEarthFg
                                    )
                                    if (isSelected) {
                                        Icon(Icons.Default.Check, contentDescription = null, tint = ForestGreenPrimary, modifier = Modifier.size(16.dp))
                                    }
                                }
                            }
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { showManualLocationDialog = false }) {
                    Text("Close", color = ForestGreenPrimary)
                }
            }
        )
    }
}

@Composable
fun NearbyMandiPriceCard(
    item: MandiPriceWithDistance,
    currentLang: String
) {
    val entity = item.entity
    val currencyFormat = remember { NumberFormat.getNumberInstance(Locale("en", "IN")) }
    val hasValidModal = entity.modalPrice > 0
    val hasValidRange = entity.minPrice > 0 && entity.maxPrice > 0
    val modalFormatted = if (hasValidModal) currencyFormat.format(entity.modalPrice.toLong()) else null
    val minFormatted = if (entity.minPrice > 0) currencyFormat.format(entity.minPrice.toLong()) else null
    val maxFormatted = if (entity.maxPrice > 0) currencyFormat.format(entity.maxPrice.toLong()) else null

    val (trendText, trendColor) = when (entity.priceTrend.lowercase()) {
        "rising" -> Pair(
            when (currentLang) {
                "te" -> "ధర పెరుగుతోంది ↗"
                "hi" -> "भाव बढ़ रहा है ↗"
                else -> "Price Rising ↗"
            },
            Color(0xFF16A34A)
        )
        "falling" -> Pair(
            when (currentLang) {
                "te" -> "ధర తగ్గుతోంది ↘"
                "hi" -> "भाव घट रहा है ↘"
                else -> "Price Falling ↘"
            },
            Color(0xFFDC2626)
        )
        else -> Pair(
            when (currentLang) {
                "te" -> "స్థిరమైన ధర →"
                "hi" -> "स्थिर भाव →"
                else -> "Stable Price →"
            },
            Color(0xFF2563EB)
        )
    }

    Card(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .border(1.dp, SproutBorder, RoundedCornerShape(16.dp)),
        colors = CardDefaults.cardColors(containerColor = CardWhite),
        elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            // Top Row: Commodity Name + Variety + Trend badge
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.weight(1f, fill = false)
                ) {
                    Text(
                        text = localizedCropName(entity.commodity, currentLang),
                        fontSize = 17.sp,
                        fontWeight = FontWeight.ExtraBold,
                        color = Color(0xFF14532D)
                    )
                    if (entity.variety.isNotBlank()) {
                        Spacer(modifier = Modifier.width(6.dp))
                        Surface(
                            shape = RoundedCornerShape(6.dp),
                            color = Color(0xFFF1F8F4),
                            border = androidx.compose.foundation.BorderStroke(0.5.dp, SproutBorder)
                        ) {
                            Text(
                                text = entity.variety,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = Color(0xFF14532D),
                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    }
                }

                // Trend Badge
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = trendColor.copy(alpha = 0.12f)
                ) {
                    Text(
                        text = trendText,
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Bold,
                        color = trendColor,
                        modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp)
                    )
                }
            }

            Spacer(modifier = Modifier.height(6.dp))

            // Mandi Location & Distance Pill
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.weight(1f, fill = false)
                ) {
                    Icon(
                        Icons.Default.Storefront,
                        contentDescription = null,
                        tint = ForestGreenPrimary,
                        modifier = Modifier.size(15.dp)
                    )
                    Spacer(modifier = Modifier.width(4.dp))
                    Text(
                        text = "${entity.market}, ${entity.district} (${entity.state})",
                        fontSize = 12.sp,
                        color = DarkEarthFg,
                        fontWeight = FontWeight.Medium,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }

                // Distance Badge (e.g. 18.4 km away)
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = Color(0xFFE0F2FE),
                    border = androidx.compose.foundation.BorderStroke(0.5.dp, Color(0xFFBAE6FD))
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            Icons.Default.NearMe,
                            contentDescription = null,
                            tint = Color(0xFF0284C7),
                            modifier = Modifier.size(11.dp)
                        )
                        Spacer(modifier = Modifier.width(3.dp))
                        Text(
                            text = when (currentLang) {
                                "te" -> "${item.distanceKm} కి.మీ దూరం"
                                "hi" -> "${item.distanceKm} किमी दूर"
                                else -> "${item.distanceKm} km away"
                            },
                            fontSize = 10.5.sp,
                            fontWeight = FontWeight.Bold,
                            color = Color(0xFF0369A1)
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(10.dp))
            HorizontalDivider(color = Color(0xFFF3F4F6), thickness = 0.8.dp)
            Spacer(modifier = Modifier.height(10.dp))

            // Modal Price + Min/Max Range
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                // Highlighted Modal Price
                Column {
                    Text(
                        text = when (currentLang) {
                            "te" -> "సగటు మోడల్ ధర (Modal)"
                            "hi" -> "औसत मॉडल भाव (Modal)"
                            else -> "Modal Price"
                        },
                        fontSize = 10.5.sp,
                        color = MutedSlate,
                        fontWeight = FontWeight.SemiBold
                    )
                    Row(verticalAlignment = Alignment.Bottom) {
                        if (hasValidModal && modalFormatted != null) {
                            Text(
                                text = "₹$modalFormatted",
                                fontSize = 24.sp,
                                fontWeight = FontWeight.ExtraBold,
                                color = Color(0xFF14532D)
                            )
                            Spacer(modifier = Modifier.width(4.dp))
                            Text(
                                text = when (currentLang) {
                                    "te" -> "/ క్వింటా"
                                    "hi" -> "/ क्विंटल"
                                    else -> "/ quintal"
                                },
                                fontSize = 12.sp,
                                color = MutedSlate,
                                fontWeight = FontWeight.Medium,
                                modifier = Modifier.padding(bottom = 3.dp)
                            )
                        } else {
                            Text(
                                text = when (currentLang) {
                                    "te" -> "ధర అందుబాటులో లేదు"
                                    "hi" -> "भाव उपलब्ध नहीं है"
                                    else -> "Price Unavailable"
                                },
                                fontSize = 16.sp,
                                fontWeight = FontWeight.Bold,
                                color = Color(0xFFDC2626)
                            )
                        }
                    }
                }

                // Min / Max Price Range Band
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = Color(0xFFF9FAFB),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFE5E7EB))
                ) {
                    Column(
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                        horizontalAlignment = Alignment.End
                    ) {
                        Text(
                            text = when (currentLang) {
                                "te" -> "ధర పరిధి (Min - Max)"
                                "hi" -> "मूल्य दायरा (Min - Max)"
                                else -> "Min - Max Range"
                            },
                            fontSize = 10.sp,
                            color = MutedSlate
                        )
                        Text(
                            text = if (hasValidRange && minFormatted != null && maxFormatted != null) {
                                "₹$minFormatted - ₹$maxFormatted"
                            } else {
                                when (currentLang) {
                                    "te" -> "లభ్యం కాలేదు"
                                    "hi" -> "उपलब्ध नहीं"
                                    else -> "N/A"
                                }
                            },
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold,
                            color = DarkEarthFg
                        )
                    }
                }
            }

            // MSP Comparison & Arrival Info
            Spacer(modifier = Modifier.height(8.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                if (entity.mspPrice != null && entity.mspPrice > 0) {
                    val mspDiff = entity.modalPrice - entity.mspPrice
                    val mspNote = if (mspDiff >= 0) {
                        "MSP (₹${entity.mspPrice.toInt()}) +₹${mspDiff.toInt()}"
                    } else {
                        "MSP (₹${entity.mspPrice.toInt()}) -₹${(-mspDiff).toInt()}"
                    }
                    val mspBg = if (mspDiff >= 0) Color(0xFFDCFCE7) else Color(0xFFFEE2E2)
                    val mspFg = if (mspDiff >= 0) Color(0xFF14532D) else Color(0xFFB91C1C)

                    Surface(
                        shape = RoundedCornerShape(6.dp),
                        color = mspBg
                    ) {
                        Text(
                            text = mspNote,
                            fontSize = 10.sp,
                            fontWeight = FontWeight.Bold,
                            color = mspFg,
                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                        )
                    }
                } else {
                    Spacer(modifier = Modifier.width(1.dp))
                }

                // Arrival Date & Volume
                Text(
                    text = "${when (currentLang) { "te" -> "తేదీ"; "hi" -> "दिनांक"; else -> "Date" }}: ${entity.arrivalDate}" +
                            (if (entity.arrivalQuantityQuintals > 0) " (${entity.arrivalQuantityQuintals.toInt()} q)" else ""),
                    fontSize = 10.5.sp,
                    color = MutedSlate
                )
            }
        }
    }
}

data class BestMarketRecommendation(
    val marketName: String,
    val district: String,
    val state: String,
    val commodity: String,
    val modalPrice: Double,
    val highestPrice: Double,
    val lowestPrice: Double,
    val priceGain: Double,
    val distanceKm: Double,
    val isEstimatedDistance: Boolean,
    val bestItem: MandiPriceWithDistance,
    val lowestMarketName: String
)

/**
 * Top Market Recommendation Banner.
 * Highlighted banner that guides farmers to the most profitable nearby APMC market:
 * - Best market name
 * - Highest / modal price
 * - Distance in km
 * - Lowest vs highest price comparison
 */
@Composable
fun BestMarketRecommendationBanner(
    rec: BestMarketRecommendation,
    currentLang: String
) {
    val currencyFormat = remember { NumberFormat.getNumberInstance(Locale("en", "IN")) }
    val highestFormatted = currencyFormat.format(rec.highestPrice.toLong())
    val modalFormatted = if (rec.modalPrice > 0) currencyFormat.format(rec.modalPrice.toLong()) else highestFormatted
    val lowestFormatted = currencyFormat.format(rec.lowestPrice.toLong())
    val diffFormatted = currencyFormat.format(rec.priceGain.toLong())

    Card(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .border(1.5.dp, Color(0xFF15803D), RoundedCornerShape(18.dp)),
        colors = CardDefaults.cardColors(containerColor = Color(0xFFF0FDF4)),
        elevation = CardDefaults.cardElevation(defaultElevation = 3.dp)
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            // Header Row: Star + Title + Badge
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = "🌟",
                        fontSize = 18.sp
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = when (currentLang) {
                            "te" -> "ఉత్తమ మార్కెట్ సిఫార్సు"
                            "hi" -> "सर्वश्रेष्ठ मंडी सुझाव"
                            else -> "Best Market Recommendation"
                        },
                        fontSize = 15.sp,
                        fontWeight = FontWeight.ExtraBold,
                        color = Color(0xFF14532D)
                    )
                }

                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = Color(0xFF166534),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFF22C55E))
                ) {
                    Text(
                        text = when (currentLang) {
                            "te" -> "గరిష్ట లాభం 📈"
                            "hi" -> "अधिकतम लाभ 📈"
                            else -> "Highest Return 📈"
                        },
                        fontSize = 11.sp,
                        fontWeight = FontWeight.ExtraBold,
                        color = Color.White,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                    )
                }
            }

            Spacer(modifier = Modifier.height(10.dp))

            // Best Market Name + Distance Row
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = rec.marketName,
                        fontSize = 18.sp,
                        fontWeight = FontWeight.ExtraBold,
                        color = Color(0xFF0F172A),
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                    Text(
                        text = "${rec.district}, ${rec.state} • ${localizedCropName(rec.commodity, currentLang)}",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium,
                        color = Color(0xFF475569)
                    )
                }

                // Distance pill
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = Color(0xFFDCFCE7),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFF86EFAC))
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            Icons.Default.NearMe,
                            contentDescription = null,
                            tint = Color(0xFF15803D),
                            modifier = Modifier.size(14.dp)
                        )
                        Spacer(modifier = Modifier.width(4.dp))
                        Text(
                            text = "${rec.distanceKm} km",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold,
                            color = Color(0xFF14532D)
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(12.dp))

            // Modal / Highest Price Highlight Card
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(12.dp),
                color = Color.White,
                border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFBBF7D0))
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(12.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column {
                        Text(
                            text = when (currentLang) {
                                "te" -> "మోడల్ / గరిష్ట ధర"
                                "hi" -> "मॉडल / उच्चतम भाव"
                                else -> "Modal / Highest Price"
                            },
                            fontSize = 11.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = Color(0xFF64748B)
                        )
                        Text(
                            text = "₹$highestFormatted",
                            fontSize = 22.sp,
                            fontWeight = FontWeight.Black,
                            color = Color(0xFF15803D)
                        )
                    }

                    Column(horizontalAlignment = Alignment.End) {
                        Text(
                            text = when (currentLang) {
                                "te" -> "యూనిట్ (క్వింటాల్‌కు)"
                                "hi" -> "प्रति क्विंटल"
                                else -> "Per Quintal"
                            },
                            fontSize = 11.sp,
                            color = Color(0xFF64748B)
                        )
                        if (rec.modalPrice > 0 && rec.modalPrice != rec.highestPrice) {
                            Text(
                                text = "Modal: ₹$modalFormatted",
                                fontSize = 12.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = Color(0xFF334155)
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(10.dp))

            // Lowest vs Highest Price Comparison Bar
            Surface(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp),
                color = Color(0xFFFEF3C7),
                border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFFDE68A))
            ) {
                Column(modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = when (currentLang) {
                                "te" -> "ధరల పోలిక (Price Comparison):"
                                "hi" -> "भाव तुलना (Price Comparison):"
                                else -> "Market Price Comparison:"
                            },
                            fontSize = 11.5.sp,
                            fontWeight = FontWeight.Bold,
                            color = Color(0xFF92400E)
                        )
                        if (rec.priceGain > 0) {
                            Text(
                                text = "+₹$diffFormatted / qtl",
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Black,
                                color = Color(0xFF15803D)
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(4.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = when (currentLang) {
                                "te" -> "కనిష్టం: ₹$lowestFormatted"
                                "hi" -> "न्यूनतम: ₹$lowestFormatted"
                                else -> "Lowest: ₹$lowestFormatted"
                            },
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Medium,
                            color = Color(0xFF78350F)
                        )

                        Text(
                            text = "➔",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold,
                            color = Color(0xFF92400E)
                        )

                        Text(
                            text = when (currentLang) {
                                "te" -> "గరిష్టం: ₹$highestFormatted (${rec.marketName.take(12)})"
                                "hi" -> "उच्चतम: ₹$highestFormatted (${rec.marketName.take(12)})"
                                else -> "Highest: ₹$highestFormatted"
                            },
                            fontSize = 11.sp,
                            fontWeight = FontWeight.ExtraBold,
                            color = Color(0xFF14532D)
                        )
                    }
                }
            }
        }
    }
}
