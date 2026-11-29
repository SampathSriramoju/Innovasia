package com.bolkisan.farmer.presentation.mandi

import android.Manifest
import android.content.Intent
import android.net.Uri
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
import androidx.compose.ui.window.Dialog
import com.bolkisan.farmer.data.local.entities.MandiPriceEntity
import com.bolkisan.farmer.data.repository.BolKisanRepository
import com.bolkisan.farmer.presentation.common.appStrings
import com.bolkisan.farmer.presentation.common.localizedCropName
import com.bolkisan.farmer.theme.*
import com.bolkisan.farmer.util.FarmerLocation
import com.bolkisan.farmer.util.LocationHelper
import com.bolkisan.farmer.util.MandiPriceWithDistance
import com.bolkisan.farmer.util.ManualLocationOption
import kotlinx.coroutines.launch
import java.text.NumberFormat
import java.util.Locale

data class RecommendationCardItem(
    val title: String,
    val badge: String,
    val badgeColor: Color,
    val marketName: String,
    val district: String,
    val state: String,
    val commodity: String,
    val distanceKm: Double,
    val modalPrice: Double,
    val minPrice: Double,
    val maxPrice: Double,
    val priceGainVsNearest: Double = 0.0,
    val estimatedTransportCost: Double = 0.0,
    val estimatedNetRealization: Double = 0.0,
    val explanation: String,
    val directionsUrl: String
)

data class ThreeTierRecommendations(
    val nearest: RecommendationCardItem?,
    val highestPrice: RecommendationCardItem?,
    val bestNetReturns: RecommendationCardItem?
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MandiDashboardScreen(
    repository: BolKisanRepository,
    onBack: (() -> Unit)? = null
) {
    val context = LocalContext.current
    val coroutineScope = rememberCoroutineScope()
    val isOnline by repository.isOnline.collectAsState()
    val currentLang by repository.languageFlow.collectAsState()
    val strings = appStrings(currentLang)

    // Farmer location state
    var farmerLocation by remember { mutableStateOf<FarmerLocation?>(LocationHelper.getCachedLocation(context)) }
    var isLocating by remember { mutableStateOf(false) }
    var isRefreshing by remember { mutableStateOf(false) }
    var showManualLocationDialog by remember { mutableStateOf(false) }

    // Search & Filter state
    var searchQuery by remember { mutableStateOf("") }
    var selectedCommodity by remember { mutableStateOf<String?>(null) }
    var selectedSortBy by remember { mutableStateOf("distance") } // "distance", "price_desc", "price_asc"
    var selectedRadiusKm by remember { mutableStateOf(100.0) } // Configurable 100km radius

    // Effective coordinates (if no location yet, default to Enumamula APMC Yard)
    val effectiveLat = farmerLocation?.latitude ?: 17.9944
    val effectiveLon = farmerLocation?.longitude ?: 79.6206

    // Collect nearby APMC mandi prices from Room DB
    val nearbyPricesList by repository.getNearbyOfflineMarketPrices(
        latitude = effectiveLat,
        longitude = effectiveLon,
        commodity = selectedCommodity,
        sortBy = selectedSortBy
    ).collectAsState(initial = emptyList())

    // Further filter by distance radius and text search query
    val filteredPrices = remember(nearbyPricesList, searchQuery, selectedRadiusKm) {
        val radiusFiltered = nearbyPricesList.filter { it.distanceKm <= selectedRadiusKm }
        val effectiveList = if (radiusFiltered.isNotEmpty()) radiusFiltered else nearbyPricesList

        if (searchQuery.isBlank()) effectiveList
        else {
            val q = searchQuery.trim().lowercase()
            effectiveList.filter {
                it.entity.commodity.lowercase().contains(q) ||
                        it.entity.market.lowercase().contains(q) ||
                        it.entity.district.lowercase().contains(q)
            }
        }
    }

    // Refresh AGMARKNET data
    fun refreshPrices() {
        coroutineScope.launch {
            isRefreshing = true
            val res = repository.syncNearbyMarketPrices(
                latitude = effectiveLat,
                longitude = effectiveLon,
                radiusKm = selectedRadiusKm,
                commodity = selectedCommodity,
                sortBy = selectedSortBy
            )
            isRefreshing = false
            if (res.isSuccess) {
                val count = res.getOrDefault(0)
                val msg = if (currentLang == "te") "$count మార్కెట్ ధరలు నవీకరించబడ్డాయి"
                else if (currentLang == "hi") "$count मंडी भाव अपडेट किए गए"
                else "Updated $count nearby mandi prices"
                Toast.makeText(context, msg, Toast.LENGTH_SHORT).show()
            }
        }
    }

    // High Accuracy GPS Fix Handler via FusedLocationProviderClient
    val performGpsFix = {
        isLocating = true
        coroutineScope.launch {
            val fresh = LocationHelper.fetchFreshFusedLocation(context)
            if (fresh != null) {
                val resolved = LocationHelper.reverseGeocode(
                    context = context,
                    latitude = fresh.latitude,
                    longitude = fresh.longitude,
                    accuracy = fresh.accuracy,
                    timestamp = fresh.time,
                    isManual = false
                )
                farmerLocation = resolved
                LocationHelper.saveCachedLocation(context, resolved)
                repository.updateFarmerLocation(resolved)
                refreshPrices()
                val msg = if (currentLang == "te") "GPS స్థానం పొందబడింది (${resolved.accuracyDescription})"
                else if (currentLang == "hi") "GPS लोकेशन प्राप्त हुई (${resolved.accuracyDescription})"
                else "GPS fix acquired (${resolved.accuracyDescription})"
                Toast.makeText(context, msg, Toast.LENGTH_SHORT).show()
            } else {
                val msg = if (currentLang == "te") "GPS సిగ్నల్ అందలేదు. దయచేసి లొకేషన్ మాన్యువల్‌గా ఎంచుకోండి."
                else if (currentLang == "hi") "GPS सिग्नल नहीं मिला। कृपया मैन्युअल रूप से चुनें।"
                else "GPS fix unavailable. Please select your location manually."
                Toast.makeText(context, msg, Toast.LENGTH_LONG).show()
            }
            isLocating = false
        }
    }

    // Location Permission Launcher
    val locationLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestMultiplePermissions()
    ) { perms ->
        val granted = perms[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
                perms[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        if (granted) {
            performGpsFix()
        } else {
            Toast.makeText(
                context,
                if (currentLang == "te") "లొకేషన్ అనుమతి నిరాకరించబడింది. మాన్యువల్‌గా ఎంచుకోండి."
                else if (currentLang == "hi") "लोकेशन अनुमति अस्वीकृत। मैन्युअल चुनें।"
                else "Location permission denied. Please select manually.",
                Toast.LENGTH_LONG
            ).show()
        }
    }

    // Three-Tier Recommendations Computation (Nearest, Highest Price, Best Net Return)
    val threeTierRecs = remember(filteredPrices, effectiveLat, effectiveLon, currentLang) {
        val valid = filteredPrices.filter { it.entity.modalPrice > 0 }
        if (valid.isEmpty()) null
        else {
            val nearestItem = valid.minByOrNull { it.distanceKm }
            val highestPriceItem = valid.maxByOrNull { it.entity.modalPrice }
            val bestNetItem = valid.maxByOrNull { it.entity.modalPrice - (it.distanceKm * 2.5) }

            val nearestRec = nearestItem?.let { item ->
                val coords = LocationHelper.getMandiCoordinates(item.entity)
                RecommendationCardItem(
                    title = if (currentLang == "te") "1. సమీప మార్కెట్" else if (currentLang == "hi") "1. सबसे नज़दीकी मंडी" else "1. Nearest Suitable Mandi",
                    badge = if (currentLang == "te") "సమీపం" else if (currentLang == "hi") "नज़दीक" else "Nearest",
                    badgeColor = Color(0xFF0284C7),
                    marketName = item.entity.market,
                    district = item.entity.district,
                    state = item.entity.state,
                    commodity = item.entity.commodity,
                    distanceKm = item.distanceKm,
                    modalPrice = item.entity.modalPrice,
                    minPrice = item.entity.minPrice,
                    maxPrice = item.entity.maxPrice,
                    explanation = if (currentLang == "te") "మీ ప్రాంతానికి సమీపంలో ఉన్న మార్కెట్ (${item.distanceKm.toInt()} కి.మీ). రవాణా ఖర్చులు, సమయం మరియు రవాణా నష్టాలు ఆదా అవుతాయి."
                    else if (currentLang == "hi") "आपके क्षेत्र की सबसे नज़दीकी मंडी (${item.distanceKm.toInt()} किमी)। परिवहन समय और माल ढुलाई खर्च की बचत।"
                    else "Closest registered APMC (${item.distanceKm.toInt()} km away). Minimizes transit time, fuel expense, and crop damage risk.",
                    directionsUrl = "https://www.google.com/maps/dir/?api=1&destination=${coords.first},${coords.second}"
                )
            }

            val highestRec = highestPriceItem?.let { item ->
                val gain = if (nearestItem != null) (item.entity.modalPrice - nearestItem.entity.modalPrice).coerceAtLeast(0.0) else 0.0
                val coords = LocationHelper.getMandiCoordinates(item.entity)
                RecommendationCardItem(
                    title = if (currentLang == "te") "2. అత్యధిక మోడల్ ధర" else if (currentLang == "hi") "2. उच्चतम मॉडल भाव" else "2. Highest Reported Modal Price",
                    badge = if (currentLang == "te") "గరిష్ట ధర" else if (currentLang == "hi") "उच्चतम भाव" else "Highest Price",
                    badgeColor = Color(0xFFD97706),
                    marketName = item.entity.market,
                    district = item.entity.district,
                    state = item.entity.state,
                    commodity = item.entity.commodity,
                    distanceKm = item.distanceKm,
                    modalPrice = item.entity.modalPrice,
                    minPrice = item.entity.minPrice,
                    maxPrice = item.entity.maxPrice,
                    priceGainVsNearest = gain,
                    explanation = if (currentLang == "te") "ప్రాంతంలో అత్యధిక మోడల్ ధర ₹${item.entity.modalPrice.toInt()}/క్వి (+₹${gain.toInt()} ఎక్కువ). దూరం ${item.distanceKm.toInt()} కి.మీ ఉంది, రవాణా ఖర్చు గమనించండి."
                    else if (currentLang == "hi") "क्षेत्र में सबसे अधिक मॉडल भाव ₹${item.entity.modalPrice.toInt()}/क्विंटल (+₹${gain.toInt()} अधिक)। दूरी ${item.distanceKm.toInt()} किमी है, भाड़ा खर्च ध्यान में रखें।"
                    else "Highest reported rate of ₹${item.entity.modalPrice.toInt()}/qtl (+₹${gain.toInt()}/qtl vs nearest). Mandi is ${item.distanceKm.toInt()} km away; assess transport cost.",
                    directionsUrl = "https://www.google.com/maps/dir/?api=1&destination=${coords.first},${coords.second}"
                )
            }

            val bestNetRec = bestNetItem?.let { item ->
                val cost = item.distanceKm * 2.5
                val net = item.entity.modalPrice - cost
                val coords = LocationHelper.getMandiCoordinates(item.entity)
                RecommendationCardItem(
                    title = if (currentLang == "te") "3. ఉత్తమ నికర లాభం (రవాణా ఖర్చుల తర్వాత)" else if (currentLang == "hi") "3. सर्वोत्तम शुद्ध लाभ (किराया काटकर)" else "3. Best Estimated Net Selling Option",
                    badge = if (currentLang == "te") "ఉత్తమ లాభం" else if (currentLang == "hi") "सर्वोत्तम लाभ" else "Best Net Value",
                    badgeColor = ForestGreenPrimary,
                    marketName = item.entity.market,
                    district = item.entity.district,
                    state = item.entity.state,
                    commodity = item.entity.commodity,
                    distanceKm = item.distanceKm,
                    modalPrice = item.entity.modalPrice,
                    minPrice = item.entity.minPrice,
                    maxPrice = item.entity.maxPrice,
                    estimatedTransportCost = cost,
                    estimatedNetRealization = net,
                    explanation = if (currentLang == "te") "రవాణా ఖర్చు (అంచనా ₹${cost.toInt()}/క్వి) తీసివేసిన తర్వాత నికర ఆదాయం ₹${net.toInt()}/క్వి. దూరం ఎక్కువగా ఉన్న మార్కెట్ల కంటే ఇదే రైతుకు అసలైన లాభం."
                    else if (currentLang == "hi") "परिवहन खर्च (अनुमानित ₹${cost.toInt()}/क्विंटल) काटकर शुद्ध प्राप्ति ₹${net.toInt()}/क्विंटल। दूर की मंडियों में भाड़ा अधिक होने से यही सर्वोत्तम विकल्प है।"
                    else "Highest net return of ₹${net.toInt()}/qtl after deducting ₹${cost.toInt()}/qtl transport costs. Farther markets with nominally higher rates erode profit via transit fuel.",
                    directionsUrl = "https://www.google.com/maps/dir/?api=1&destination=${coords.first},${coords.second}"
                )
            }

            ThreeTierRecommendations(nearestRec, highestRec, bestNetRec)
        }
    }

    // Manual Location Picker Dialog
    if (showManualLocationDialog) {
        ManualLocationPickerDialog(
            onDismiss = { showManualLocationDialog = false },
            onSelect = { option ->
                val resolved = LocationHelper.setManualLocation(
                    context = context,
                    state = option.state,
                    district = option.district,
                    mandal = option.mandal,
                    village = option.village,
                    latitude = option.latitude,
                    longitude = option.longitude
                )
                farmerLocation = resolved
                coroutineScope.launch {
                    repository.updateFarmerLocation(resolved)
                }
                showManualLocationDialog = false
                refreshPrices()
            }
        )
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            text = strings.tabMandi,
                            fontWeight = FontWeight.Bold,
                            fontSize = 20.sp,
                            color = DarkEarthFg
                        )
                        Text(
                            text = strings.mandiDashboardTitle,
                            fontSize = 12.sp,
                            color = MutedSlate
                        )
                    }
                },
                navigationIcon = {
                    if (onBack != null) {
                        IconButton(onClick = onBack) {
                            Icon(imageVector = Icons.Default.ArrowBack, contentDescription = "Back")
                        }
                    }
                },
                actions = {
                    IconButton(
                        onClick = { refreshPrices() },
                        enabled = !isRefreshing
                    ) {
                        if (isRefreshing) {
                            CircularProgressIndicator(
                                color = ForestGreenPrimary,
                                modifier = Modifier.size(20.dp),
                                strokeWidth = 2.dp
                            )
                        } else {
                            Icon(
                                imageVector = Icons.Default.Refresh,
                                contentDescription = strings.refreshMandiBtn,
                                tint = ForestGreenPrimary
                            )
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MintCreamBg)
            )
        },
        containerColor = MintCreamBg
    ) { paddingValues ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
                .padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            item {
                Spacer(modifier = Modifier.height(4.dp))

                // GPS Farmer Location & Verification Card
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(16.dp),
                    colors = CardDefaults.cardColors(containerColor = CardWhite),
                    border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                Box(
                                    modifier = Modifier
                                        .size(40.dp)
                                        .clip(CircleShape)
                                        .background(SproutBorder.copy(alpha = 0.5f)),
                                    contentAlignment = Alignment.Center
                                ) {
                                    Icon(
                                        imageVector = if (farmerLocation?.isManual == true) Icons.Default.EditLocation else Icons.Default.MyLocation,
                                        contentDescription = null,
                                        tint = ForestGreenPrimary,
                                        modifier = Modifier.size(22.dp)
                                    )
                                }
                                Spacer(modifier = Modifier.width(10.dp))
                                Column {
                                    val locTitle = if (farmerLocation != null) {
                                        val v = farmerLocation?.villageOrTown?.takeIf { it.isNotBlank() } ?: "Village"
                                        val m = farmerLocation?.mandal?.takeIf { it.isNotBlank() }
                                        val d = farmerLocation?.district?.takeIf { it.isNotBlank() } ?: "District"
                                        if (m != null && m != d) "$v, $m, $d" else "$v, $d"
                                    } else {
                                        if (currentLang == "te") "లొకేషన్ గుర్తించబడలేదు"
                                        else if (currentLang == "hi") "लोकेशन निर्धारित नहीं है"
                                        else "Location Not Detected"
                                    }

                                    Text(
                                        text = locTitle,
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 15.sp,
                                        color = DarkEarthFg,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )

                                    // Accuracy / Verification Badge
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        val badgeText = farmerLocation?.accuracyDescription
                                            ?: if (currentLang == "te") "GPS లేదా మాన్యువల్ ఎంచుకోండి"
                                            else if (currentLang == "hi") "GPS या मैन्युअल चुनें"
                                            else "Tap GPS or Select Manually"

                                        val badgeColor = when {
                                            farmerLocation?.isManual == true -> Color(0xFF0284C7)
                                            farmerLocation != null && farmerLocation!!.accuracy <= 100f -> ForestGreenPrimary
                                            farmerLocation != null -> Color(0xFFD97706)
                                            else -> MutedSlate
                                        }

                                        Surface(
                                            shape = RoundedCornerShape(6.dp),
                                            color = badgeColor.copy(alpha = 0.15f),
                                            modifier = Modifier.padding(top = 2.dp)
                                        ) {
                                            Row(
                                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                                                verticalAlignment = Alignment.CenterVertically
                                            ) {
                                                Icon(
                                                    imageVector = if (farmerLocation?.isManual == true) Icons.Default.Place
                                                    else if (farmerLocation != null && farmerLocation!!.accuracy <= 100f) Icons.Default.CheckCircle
                                                    else Icons.Default.Info,
                                                    contentDescription = null,
                                                    tint = badgeColor,
                                                    modifier = Modifier.size(11.dp)
                                                )
                                                Spacer(modifier = Modifier.width(3.dp))
                                                Text(
                                                    text = badgeText,
                                                    fontSize = 10.sp,
                                                    fontWeight = FontWeight.SemiBold,
                                                    color = badgeColor
                                                )
                                            }
                                        }
                                    }
                                }
                            }

                            // Actions: Refresh GPS & Manual Picker
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                IconButton(
                                    onClick = {
                                        locationLauncher.launch(
                                            arrayOf(
                                                Manifest.permission.ACCESS_FINE_LOCATION,
                                                Manifest.permission.ACCESS_COARSE_LOCATION
                                            )
                                        )
                                    }
                                ) {
                                    if (isLocating) {
                                        CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp, color = ForestGreenPrimary)
                                    } else {
                                        Icon(
                                            imageVector = Icons.Default.GpsFixed,
                                            contentDescription = "Refresh GPS",
                                            tint = ForestGreenPrimary,
                                            modifier = Modifier.size(20.dp)
                                        )
                                    }
                                }

                                IconButton(
                                    onClick = { showManualLocationDialog = true }
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.EditLocationAlt,
                                        contentDescription = "Manual Location",
                                        tint = MutedSlate,
                                        modifier = Modifier.size(20.dp)
                                    )
                                }
                            }
                        }

                        // Accuracy Warning Alert (if location accuracy is approximate)
                        farmerLocation?.accuracyWarning?.let { warning ->
                            Spacer(modifier = Modifier.height(8.dp))
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = Color(0xFFFEF3C7),
                                border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFF59E0B).copy(alpha = 0.5f))
                            ) {
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(horizontal = 8.dp, vertical = 6.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.Warning,
                                        contentDescription = null,
                                        tint = Color(0xFFD97706),
                                        modifier = Modifier.size(14.dp)
                                    )
                                    Spacer(modifier = Modifier.width(6.dp))
                                    Text(
                                        text = warning,
                                        fontSize = 11.sp,
                                        color = Color(0xFF92400E)
                                    )
                                }
                            }
                        }
                    }
                }
            }

            // Radius Selection Header Row
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = if (currentLang == "te") "శోధన పరిధి: ${selectedRadiusKm.toInt()} కి.మీ లోపు"
                        else if (currentLang == "hi") "खोज दायरा: ${selectedRadiusKm.toInt()} किमी तक"
                        else "Search Radius: ${selectedRadiusKm.toInt()} km",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        color = MutedSlate
                    )

                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf(50.0, 100.0, 150.0).forEach { r ->
                            val isSel = (selectedRadiusKm == r)
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = if (isSel) ForestGreenPrimary else SproutBorder.copy(alpha = 0.4f),
                                modifier = Modifier.clickable {
                                    selectedRadiusKm = r
                                    refreshPrices()
                                }
                            ) {
                                Text(
                                    text = "${r.toInt()} km",
                                    fontSize = 11.sp,
                                    fontWeight = if (isSel) FontWeight.Bold else FontWeight.Normal,
                                    color = if (isSel) CardWhite else DarkEarthFg,
                                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                                )
                            }
                        }
                    }
                }
            }

            // 3-Tier Smart Selling Recommendations
            threeTierRecs?.let { recs ->
                item {
                    Text(
                        text = if (currentLang == "te") "స్మార్ట్ మార్కెట్ సిఫార్సులు (3 రకాలు)"
                        else if (currentLang == "hi") "स्मार्ट विक्रय सिफ़ारिशें (3 प्रकार)"
                        else "Smart Selling Recommendations (3 Options)",
                        fontSize = 14.sp,
                        fontWeight = FontWeight.Bold,
                        color = DarkEarthFg,
                        modifier = Modifier.padding(top = 4.dp)
                    )
                }

                // 1. Nearest Suitable Mandi
                recs.nearest?.let { cardItem ->
                    item {
                        RecommendationCard(item = cardItem, context = context, currentLang = currentLang)
                    }
                }

                // 2. Highest Reported Modal Price Mandi
                recs.highestPrice?.let { cardItem ->
                    item {
                        RecommendationCard(item = cardItem, context = context, currentLang = currentLang)
                    }
                }

                // 3. Best Net Selling Option (After Transport Costs)
                recs.bestNetReturns?.let { cardItem ->
                    item {
                        RecommendationCard(item = cardItem, context = context, currentLang = currentLang)
                    }
                }
            }

            // Commodity Search Bar
            item {
                OutlinedTextField(
                    value = searchQuery,
                    onValueChange = { searchQuery = it },
                    placeholder = { Text(strings.searchCommodityHint, fontSize = 13.sp) },
                    leadingIcon = {
                        Icon(imageVector = Icons.Default.Search, contentDescription = null, tint = ForestGreenPrimary)
                    },
                    trailingIcon = {
                        if (searchQuery.isNotEmpty()) {
                            IconButton(onClick = { searchQuery = "" }) {
                                Icon(imageVector = Icons.Default.Close, contentDescription = "Clear", tint = MutedSlate)
                            }
                        }
                    },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = ForestGreenPrimary,
                        unfocusedBorderColor = SproutBorder,
                        focusedContainerColor = CardWhite,
                        unfocusedContainerColor = CardWhite
                    )
                )
            }

            // Popular Crop Filter Chips Row
            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    val popularCrops = listOf(
                        null to (if (currentLang == "te") "అన్నీ" else if (currentLang == "hi") "सभी" else "All"),
                        "Paddy" to localizedCropName("Paddy", currentLang),
                        "Cotton" to localizedCropName("Cotton", currentLang),
                        "Chilli" to localizedCropName("Chilli", currentLang),
                        "Tomato" to localizedCropName("Tomato", currentLang),
                        "Maize" to localizedCropName("Maize", currentLang),
                        "Bengal Gram" to localizedCropName("Bengal Gram", currentLang),
                        "Red Gram" to localizedCropName("Red Gram", currentLang),
                        "Turmeric" to localizedCropName("Turmeric", currentLang),
                        "Onion" to localizedCropName("Onion", currentLang)
                    )

                    popularCrops.forEach { (cropKey, label) ->
                        val isSelected = (selectedCommodity == cropKey)
                        FilterChip(
                            selected = isSelected,
                            onClick = { selectedCommodity = cropKey },
                            label = {
                                Text(
                                    text = label,
                                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
                                    fontSize = 13.sp
                                )
                            },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = ForestGreenPrimary,
                                selectedLabelColor = CardWhite
                            )
                        )
                    }
                }
            }

            // Sort Options Row
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "${filteredPrices.size} ${if (currentLang == "te") "మార్కెట్లు" else if (currentLang == "hi") "मंडियां" else "Markets"}",
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Bold,
                        color = MutedSlate
                    )

                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        SortChip(
                            label = if (currentLang == "te") "దూరం" else if (currentLang == "hi") "दूरी" else "Distance",
                            isSelected = selectedSortBy == "distance",
                            onClick = { selectedSortBy = "distance" }
                        )
                        SortChip(
                            label = if (currentLang == "te") "ధర (ఎక్కువ)" else if (currentLang == "hi") "भाव (उच्च)" else "Price: High",
                            isSelected = selectedSortBy == "price_desc",
                            onClick = { selectedSortBy = "price_desc" }
                        )
                    }
                }
            }

            // Mandi Prices List
            if (filteredPrices.isEmpty()) {
                item {
                    Card(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 24.dp),
                        shape = RoundedCornerShape(16.dp),
                        colors = CardDefaults.cardColors(containerColor = CardWhite),
                        border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(24.dp),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Icon(
                                imageVector = Icons.Default.SearchOff,
                                contentDescription = null,
                                tint = MutedSlate,
                                modifier = Modifier.size(48.dp)
                            )
                            Spacer(modifier = Modifier.height(12.dp))
                            Text(
                                text = strings.noMandiPricesFound,
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp,
                                color = DarkEarthFg,
                                textAlign = TextAlign.Center
                            )
                            Spacer(modifier = Modifier.height(6.dp))
                            Text(
                                text = if (currentLang == "te")
                                    "వేరే పంటను ఎంచుకోండి లేదా పరిధిని పెంచండి."
                                else if (currentLang == "hi")
                                    "अन्य फसल चुनें या खोज का दायरा बढ़ाएं।"
                                else
                                    "Try selecting another commodity or expanding the radius.",
                                fontSize = 12.sp,
                                color = MutedSlate,
                                textAlign = TextAlign.Center
                            )
                            Spacer(modifier = Modifier.height(16.dp))
                            Button(
                                onClick = {
                                    selectedCommodity = null
                                    searchQuery = ""
                                    selectedRadiusKm = 150.0
                                    refreshPrices()
                                },
                                colors = ButtonDefaults.buttonColors(containerColor = ForestGreenPrimary),
                                shape = RoundedCornerShape(12.dp)
                            ) {
                                Icon(imageVector = Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp))
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(strings.refreshMandiBtn, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }
            } else {
                items(filteredPrices, key = { it.entity.id }) { item ->
                    MandiPriceDashboardCard(
                        item = item,
                        language = currentLang,
                        strings = strings,
                        onDirectionsClick = {
                            val coords = LocationHelper.getMandiCoordinates(item.entity)
                            val gmmIntentUri = Uri.parse("https://www.google.com/maps/dir/?api=1&destination=${coords.first},${coords.second}")
                            val mapIntent = Intent(Intent.ACTION_VIEW, gmmIntentUri)
                            mapIntent.setPackage("com.google.android.apps.maps")
                            try {
                                context.startActivity(mapIntent)
                            } catch (e: Exception) {
                                context.startActivity(Intent(Intent.ACTION_VIEW, gmmIntentUri))
                            }
                        }
                    )
                }
            }

            item {
                Spacer(modifier = Modifier.height(24.dp))
            }
        }
    }
}

@Composable
fun RecommendationCard(
    item: RecommendationCardItem,
    context: android.content.Context,
    currentLang: String
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = CardWhite),
        border = androidx.compose.foundation.BorderStroke(1.5.dp, item.badgeColor.copy(alpha = 0.6f)),
        elevation = CardDefaults.cardElevation(defaultElevation = 2.dp)
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            // Header Row: Title & Badge
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = item.title,
                    fontWeight = FontWeight.Bold,
                    fontSize = 13.sp,
                    color = item.badgeColor
                )

                Surface(
                    shape = RoundedCornerShape(6.dp),
                    color = item.badgeColor.copy(alpha = 0.15f)
                ) {
                    Text(
                        text = item.badge,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        color = item.badgeColor,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp)
                    )
                }
            }

            Spacer(modifier = Modifier.height(6.dp))

            // Market Name & Distance
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = item.marketName,
                        fontWeight = FontWeight.Bold,
                        fontSize = 16.sp,
                        color = DarkEarthFg,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                    Text(
                        text = "${item.district}, ${item.state} • ${item.distanceKm.toInt()} km",
                        fontSize = 12.sp,
                        color = MutedSlate
                    )
                }

                Column(horizontalAlignment = Alignment.End) {
                    Text(
                        text = "₹${item.modalPrice.toInt()}",
                        fontWeight = FontWeight.Bold,
                        fontSize = 18.sp,
                        color = DarkEarthFg
                    )
                    Text(
                        text = "₹/Quintal",
                        fontSize = 11.sp,
                        color = ForestGreenPrimary,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }

            // Price Details Breakdown
            if (item.estimatedNetRealization > 0) {
                Spacer(modifier = Modifier.height(6.dp))
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = SproutBorder.copy(alpha = 0.35f),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 10.dp, vertical = 6.dp),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text(
                            text = if (currentLang == "te") "స్థూల ధర: ₹${item.modalPrice.toInt()} • రవాణా: -₹${item.estimatedTransportCost.toInt()}"
                            else if (currentLang == "hi") "सकल भाव: ₹${item.modalPrice.toInt()} • भाड़ा: -₹${item.estimatedTransportCost.toInt()}"
                            else "Gross: ₹${item.modalPrice.toInt()} • Transport: -₹${item.estimatedTransportCost.toInt()}",
                            fontSize = 11.sp,
                            color = MutedSlate
                        )
                        Text(
                            text = if (currentLang == "te") "నికర: ₹${item.estimatedNetRealization.toInt()}"
                            else if (currentLang == "hi") "शुद्ध: ₹${item.estimatedNetRealization.toInt()}"
                            else "Net: ₹${item.estimatedNetRealization.toInt()}",
                            fontWeight = FontWeight.Bold,
                            fontSize = 12.sp,
                            color = ForestGreenPrimary
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(6.dp))

            // Explanation Text
            Text(
                text = item.explanation,
                fontSize = 12.sp,
                color = DarkEarthFg,
                lineHeight = 16.sp
            )

            Spacer(modifier = Modifier.height(8.dp))

            // Directions in Google Maps Button
            OutlinedButton(
                onClick = {
                    val uri = Uri.parse(item.directionsUrl)
                    val mapIntent = Intent(Intent.ACTION_VIEW, uri)
                    mapIntent.setPackage("com.google.android.apps.maps")
                    try {
                        context.startActivity(mapIntent)
                    } catch (e: Exception) {
                        context.startActivity(Intent(Intent.ACTION_VIEW, uri))
                    }
                },
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = item.badgeColor),
                border = androidx.compose.foundation.BorderStroke(1.dp, item.badgeColor.copy(alpha = 0.7f))
            ) {
                Icon(imageVector = Icons.Default.Directions, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(modifier = Modifier.width(6.dp))
                Text(
                    text = if (currentLang == "te") "గూగుల్ మ్యాప్స్ దిశలు చూడండి"
                    else if (currentLang == "hi") "गूगल मैप्स पर रास्ता देखें"
                    else "Directions in Google Maps",
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Bold
                )
            }
        }
    }
}

@Composable
fun MandiPriceDashboardCard(
    item: MandiPriceWithDistance,
    language: String,
    strings: com.bolkisan.farmer.presentation.common.AppStrings,
    onDirectionsClick: () -> Unit
) {
    val entity = item.entity
    val format = NumberFormat.getCurrencyInstance(Locale("en", "IN"))
    format.maximumFractionDigits = 0

    val modalPriceDisplay = if (entity.modalPrice > 0) format.format(entity.modalPrice) else "N/A"
    val minPriceDisplay = if (entity.minPrice > 0) format.format(entity.minPrice) else "N/A"
    val maxPriceDisplay = if (entity.maxPrice > 0) format.format(entity.maxPrice) else "N/A"

    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = CardWhite),
        border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp)
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            // Market name & Distance row
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = entity.market,
                        fontWeight = FontWeight.Bold,
                        fontSize = 16.sp,
                        color = DarkEarthFg,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                    Text(
                        text = "${entity.district}, ${entity.state}",
                        fontSize = 12.sp,
                        color = MutedSlate
                    )
                }

                // Distance pill
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = SproutBorder.copy(alpha = 0.5f)
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            imageVector = Icons.Default.NearMe,
                            contentDescription = null,
                            tint = ForestGreenPrimary,
                            modifier = Modifier.size(13.dp)
                        )
                        Spacer(modifier = Modifier.width(4.dp))
                        Text(
                            text = "${item.distanceKm.toInt()} km",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold,
                            color = ForestGreenPrimary
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(10.dp))
            Divider(color = SproutBorder.copy(alpha = 0.4f))
            Spacer(modifier = Modifier.height(10.dp))

            // Commodity & Pricing Grid
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.Bottom
            ) {
                Column {
                    Text(
                        text = localizedCropName(entity.commodity, language),
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                        color = ForestGreenPrimary
                    )
                    if (entity.variety.isNotBlank()) {
                        Text(
                            text = entity.variety,
                            fontSize = 11.sp,
                            color = MutedSlate
                        )
                    }
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "${strings.minMaxPriceLabel}: $minPriceDisplay - $maxPriceDisplay",
                        fontSize = 11.sp,
                        color = MutedSlate
                    )
                }

                Column(horizontalAlignment = Alignment.End) {
                    Text(
                        text = strings.modalPriceLabel,
                        fontSize = 11.sp,
                        color = MutedSlate
                    )
                    Text(
                        text = "$modalPriceDisplay",
                        fontWeight = FontWeight.Bold,
                        fontSize = 20.sp,
                        color = DarkEarthFg
                    )
                    Text(
                        text = strings.perQuintalLabel,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = ForestGreenPrimary
                    )
                }
            }

            Spacer(modifier = Modifier.height(10.dp))

            // Arrival Date & Directions Button Row
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = Icons.Default.Schedule,
                        contentDescription = null,
                        tint = MutedSlate,
                        modifier = Modifier.size(13.dp)
                    )
                    Spacer(modifier = Modifier.width(4.dp))
                    Text(
                        text = "${strings.freshnessLabel}: ${entity.arrivalDate}",
                        fontSize = 11.sp,
                        color = MutedSlate
                    )
                }

                TextButton(
                    onClick = onDirectionsClick,
                    contentPadding = PaddingValues(horizontal = 8.dp, vertical = 2.dp)
                ) {
                    Icon(imageVector = Icons.Default.Directions, contentDescription = null, modifier = Modifier.size(14.dp), tint = ForestGreenPrimary)
                    Spacer(modifier = Modifier.width(4.dp))
                    Text(
                        text = if (language == "te") "దిశలు" else if (language == "hi") "रास्ता" else "Directions",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        color = ForestGreenPrimary
                    )
                }
            }
        }
    }
}

@Composable
fun ManualLocationPickerDialog(
    onDismiss: () -> Unit,
    onSelect: (ManualLocationOption) -> Unit
) {
    var searchQuery by remember { mutableStateOf("") }
    val filtered = remember(searchQuery) {
        if (searchQuery.isBlank()) LocationHelper.MANUAL_LOCATION_OPTIONS
        else {
            val q = searchQuery.trim().lowercase()
            LocationHelper.MANUAL_LOCATION_OPTIONS.filter {
                it.village.lowercase().contains(q) ||
                        it.mandal.lowercase().contains(q) ||
                        it.district.lowercase().contains(q) ||
                        it.state.lowercase().contains(q)
            }
        }
    }

    Dialog(onDismissRequest = onDismiss) {
        Surface(
            shape = RoundedCornerShape(20.dp),
            color = CardWhite,
            modifier = Modifier
                .fillMaxWidth()
                .fillMaxHeight(0.75f)
        ) {
            Column(modifier = Modifier.padding(18.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "Select Farm Location",
                        fontWeight = FontWeight.Bold,
                        fontSize = 16.sp,
                        color = DarkEarthFg
                    )
                    IconButton(onClick = onDismiss) {
                        Icon(imageVector = Icons.Default.Close, contentDescription = "Close", tint = MutedSlate)
                    }
                }

                Spacer(modifier = Modifier.height(8.dp))

                OutlinedTextField(
                    value = searchQuery,
                    onValueChange = { searchQuery = it },
                    placeholder = { Text("Search district, mandal, or village...", fontSize = 12.sp) },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(12.dp)
                )

                Spacer(modifier = Modifier.height(10.dp))

                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    items(filtered) { opt ->
                        Surface(
                            shape = RoundedCornerShape(10.dp),
                            color = SproutBorder.copy(alpha = 0.2f),
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable { onSelect(opt) }
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(12.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Icon(
                                    imageVector = Icons.Default.Place,
                                    contentDescription = null,
                                    tint = ForestGreenPrimary,
                                    modifier = Modifier.size(18.dp)
                                )
                                Spacer(modifier = Modifier.width(10.dp))
                                Column {
                                    Text(
                                        text = "${opt.village}, ${opt.mandal}",
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 14.sp,
                                        color = DarkEarthFg
                                    )
                                    Text(
                                        text = "${opt.district}, ${opt.state}",
                                        fontSize = 12.sp,
                                        color = MutedSlate
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun SortChip(
    label: String,
    isSelected: Boolean,
    onClick: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(8.dp),
        color = if (isSelected) ForestGreenPrimary else SproutBorder.copy(alpha = 0.35f),
        modifier = Modifier.clickable(onClick = onClick)
    ) {
        Text(
            text = label,
            fontSize = 11.sp,
            fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
            color = if (isSelected) CardWhite else DarkEarthFg,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
        )
    }
}
