package com.bolkisan.farmer.presentation.farm

import android.Manifest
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
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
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
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.bolkisan.farmer.data.remote.models.CropItemDto
import com.bolkisan.farmer.data.remote.models.FarmerProfileDto
import com.bolkisan.farmer.data.remote.models.FarmerProfileUpdateDto
import com.bolkisan.farmer.data.repository.BolKisanRepository
import com.bolkisan.farmer.presentation.common.appStrings
import com.bolkisan.farmer.presentation.common.localizedCropName
import com.bolkisan.farmer.theme.*
import com.bolkisan.farmer.util.FarmerLocation
import com.bolkisan.farmer.util.LocationHelper
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun MyFarmScreen(
    repository: BolKisanRepository,
    onLogout: () -> Unit = {}
) {
    val context = LocalContext.current
    val coroutineScope = rememberCoroutineScope()
    val isOnline by repository.isOnline.collectAsState()
    val currentLang by repository.languageFlow.collectAsState()
    val strings = appStrings(currentLang)

    val profileState by repository.farmerProfileFlow.collectAsState()

    // Editable form state initialized from profileState
    var fullName by remember(profileState) { mutableStateOf(profileState.fullName ?: "Kishan Rao") }
    var phoneNumber by remember(profileState) { mutableStateOf(profileState.phoneNumber ?: "9876543210") }
    var state by remember(profileState) { mutableStateOf(profileState.state) }
    var district by remember(profileState) { mutableStateOf(profileState.district) }
    var mandal by remember(profileState) { mutableStateOf(profileState.mandal) }
    var village by remember(profileState) { mutableStateOf(profileState.village) }
    var pincode by remember(profileState) { mutableStateOf(profileState.pincode ?: "") }
    var landSizeAcresText by remember(profileState) {
        mutableStateOf(if (profileState.landSizeAcres > 0) profileState.landSizeAcres.toString() else "3.5")
    }
    var selectedSoilType by remember(profileState) { mutableStateOf(profileState.soilType ?: "Black soil") }
    var selectedIrrigation by remember(profileState) { mutableStateOf(profileState.irrigationSource ?: "Borewell") }
    var selectedSeason by remember(profileState) { mutableStateOf(profileState.currentSeason ?: "Kharif") }
    var activeCrops by remember(profileState) { mutableStateOf(profileState.effectiveCrops) }

    // Location & GPS state
    var isLocatingGps by remember { mutableStateOf(false) }
    var isLiveGpsFix by remember { mutableStateOf(false) }
    var showManualLocationDialog by remember { mutableStateOf(false) }
    var showPermissionRationale by remember { mutableStateOf(false) }
    var showLogoutDialog by remember { mutableStateOf(false) }

    // Crop Add / Edit dialog state
    var showCropDialog by remember { mutableStateOf(false) }
    var editingCropIndex by remember { mutableStateOf<Int?>(null) }
    var cropNameInput by remember { mutableStateOf("") }
    var cropVarietyInput by remember { mutableStateOf("") }
    var cropSowingDateInput by remember { mutableStateOf("") }
    var cropSeasonInput by remember { mutableStateOf("Kharif") }
    var cropAcresInput by remember { mutableStateOf("1.5") }

    // Save action state
    var isSaving by remember { mutableStateOf(false) }
    var saveStatusMsg by remember { mutableStateOf<String?>(null) }

    // Dynamic Profile Completion calculation
    val profileCompletionScore = remember(
        fullName, phoneNumber, village, district, landSizeAcresText,
        selectedSoilType, selectedIrrigation, selectedSeason, activeCrops
    ) {
        var score = 0
        if (fullName.isNotBlank()) score += 15
        if (phoneNumber.isNotBlank()) score += 15
        if (village.isNotBlank() && district.isNotBlank()) score += 20
        val acres = landSizeAcresText.toDoubleOrNull() ?: 0.0
        if (acres > 0.0) score += 15
        if (selectedSoilType.isNotBlank()) score += 10
        if (selectedIrrigation.isNotBlank()) score += 10
        if (selectedSeason.isNotBlank()) score += 5
        if (activeCrops.isNotEmpty()) score += 10
        score.coerceIn(0, 100)
    }

    // Recommendation guidance based on missing items
    val completionTip = remember(profileCompletionScore, selectedSoilType, selectedIrrigation, activeCrops, landSizeAcresText) {
        when {
            landSizeAcresText.toDoubleOrNull() == null || landSizeAcresText.toDoubleOrNull() == 0.0 ->
                if (currentLang == "te") "100% కి చేరుకోవడానికి భూమి విస్తీర్ణం (ఎకరాలు) నమోదు చేయండి"
                else if (currentLang == "hi") "100% तक पहुंचने के लिए भूमि का आकार जोड़ें"
                else "Add land size to reach 100%"
            selectedSoilType.isBlank() ->
                if (currentLang == "te") "100% కి చేరుకోవడానికి నేల రకాన్ని ఎంచుకోండి"
                else if (currentLang == "hi") "100% तक पहुंचने के लिए मिट्टी का प्रकार चुनें"
                else "Add soil type to reach 100%"
            selectedIrrigation.isBlank() ->
                if (currentLang == "te") "నీటిపారుదల వనరును ఎంచుకోండి"
                else if (currentLang == "hi") "सिंचाई का स्रोत चुनें"
                else "Select irrigation source"
            activeCrops.isEmpty() ->
                if (currentLang == "te") "కనీసం ఒక పంటను జోడించండి"
                else if (currentLang == "hi") "कम से कम एक फसल जोड़ें"
                else "Add at least one current crop"
            profileCompletionScore >= 100 ->
                if (currentLang == "te") "ప్రొఫైల్ 100% పూర్తయింది! మీ పొలానికి తగిన AI సలహాలు సిద్ధం."
                else if (currentLang == "hi") "प्रोफ़ाइल 100% पूर्ण! आपके खेत के लिए सटीक सलाह तैयार है।"
                else "Profile 100% complete! Ready for precision agricultural advisories."
            else ->
                if (currentLang == "te") "${profileCompletionScore}% పూర్తయింది - వివరాలు పూర్తి చేయండి"
                else if (currentLang == "hi") "${profileCompletionScore}% पूर्ण - विवरण पूरा करें"
                else "$profileCompletionScore% Completed - Fill all agricultural details"
        }
    }

    // Permission launcher for GPS location fix
    val locationPermissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestMultiplePermissions()
    ) { perms ->
        val granted = perms[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
                perms[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        if (granted) {
            isLocatingGps = true
            coroutineScope.launch {
                val best = LocationHelper.getBestLocation(context)
                if (best != null) {
                    val resolved = LocationHelper.reverseGeocode(
                        context, best.latitude, best.longitude, best.accuracy, best.time
                    )
                    village = resolved.villageOrTown
                    district = resolved.district
                    state = resolved.state
                    isLiveGpsFix = true

                    val farmLoc = FarmerLocation(
                        latitude = best.latitude,
                        longitude = best.longitude,
                        villageOrTown = resolved.villageOrTown,
                        district = resolved.district,
                        state = resolved.state,
                        mandal = mandal,
                        accuracy = best.accuracy,
                        isSavedFarmLocation = true
                    )
                    LocationHelper.saveFarmLocation(context, farmLoc)
                    Toast.makeText(
                        context,
                        if (currentLang == "te") "GPS స్థానం గుర్తించబడింది: ${resolved.villageOrTown}, ${resolved.district}"
                        else if (currentLang == "hi") "GPS स्थान मिला: ${resolved.villageOrTown}, ${resolved.district}"
                        else "GPS location captured: ${resolved.villageOrTown}, ${resolved.district}",
                        Toast.LENGTH_SHORT
                    ).show()
                } else {
                    showManualLocationDialog = true
                }
                isLocatingGps = false
            }
        } else {
            showPermissionRationale = true
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            text = strings.tabMyFarm,
                            fontWeight = FontWeight.Bold,
                            fontSize = 20.sp,
                            color = DarkEarthFg
                        )
                        Text(
                            text = strings.myFarmSubtitle,
                            fontSize = 12.sp,
                            color = MutedSlate
                        )
                    }
                },
                actions = {
                    IconButton(
                        onClick = {
                            coroutineScope.launch {
                                repository.getFarmerProfile(forceRefresh = true)
                                Toast.makeText(
                                    context,
                                    if (currentLang == "te") "ప్రొఫైల్ సింక్ చేయబడింది" else "Profile refreshed",
                                    Toast.LENGTH_SHORT
                                ).show()
                            }
                        }
                    ) {
                        Icon(
                            imageVector = Icons.Default.Refresh,
                            contentDescription = "Sync",
                            tint = ForestGreenPrimary
                        )
                    }
                    IconButton(onClick = { showLogoutDialog = true }) {
                        Icon(
                            imageVector = Icons.Default.Logout,
                            contentDescription = strings.logoutBtn,
                            tint = HazardRed
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MintCreamBg
                )
            )
        },
        floatingActionButton = {
            FloatingActionButton(
                onClick = {
                    coroutineScope.launch {
                        isSaving = true
                        val acres = landSizeAcresText.toDoubleOrNull() ?: 3.5
                        val updateDto = FarmerProfileUpdateDto(
                            fullName = fullName,
                            state = state,
                            district = district,
                            mandal = mandal,
                            village = village,
                            pincode = pincode.takeIf { it.isNotBlank() },
                            landSizeAcres = acres,
                            soilType = selectedSoilType,
                            irrigationSource = selectedIrrigation,
                            currentSeason = selectedSeason,
                            crops = activeCrops,
                            cropsData = activeCrops,
                            preferredLang = currentLang
                        )
                        val res = repository.saveFarmerProfile(updateDto)
                        isSaving = false
                        if (res.isSuccess) {
                            Toast.makeText(context, strings.profileSavedSuccess, Toast.LENGTH_SHORT).show()
                        } else {
                            Toast.makeText(context, "Saved locally (offline)", Toast.LENGTH_SHORT).show()
                        }
                    }
                },
                containerColor = ForestGreenPrimary,
                contentColor = CardWhite,
                shape = RoundedCornerShape(16.dp)
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    if (isSaving) {
                        CircularProgressIndicator(
                            color = CardWhite,
                            modifier = Modifier.size(20.dp),
                            strokeWidth = 2.dp
                        )
                    } else {
                        Icon(imageVector = Icons.Default.Check, contentDescription = null)
                    }
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = strings.saveProfileBtn,
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp
                    )
                }
            }
        },
        containerColor = MintCreamBg
    ) { paddingValues ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {

            // 1. Profile Completion Progress Indicator Card
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                colors = CardDefaults.cardColors(containerColor = CardWhite),
                border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = strings.profileCompletionLabel,
                            fontWeight = FontWeight.Bold,
                            fontSize = 16.sp,
                            color = DarkEarthFg
                        )
                        AssistChip(
                            onClick = {},
                            label = {
                                Text(
                                    text = "$profileCompletionScore%",
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.sp,
                                    color = if (profileCompletionScore >= 80) ForestGreenPrimary else HarvestGoldAccent
                                )
                            },
                            colors = AssistChipDefaults.assistChipColors(
                                containerColor = if (profileCompletionScore >= 80) SproutBorder.copy(alpha = 0.5f) else Color(0xFFFEF3C7)
                            ),
                            border = null
                        )
                    }

                    Spacer(modifier = Modifier.height(10.dp))

                    LinearProgressIndicator(
                        progress = { profileCompletionScore / 100f },
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(10.dp)
                            .clip(RoundedCornerShape(5.dp)),
                        color = ForestGreenPrimary,
                        trackColor = SproutBorder.copy(alpha = 0.4f)
                    )

                    Spacer(modifier = Modifier.height(8.dp))

                    Text(
                        text = completionTip,
                        fontSize = 13.sp,
                        color = if (profileCompletionScore >= 100) ForestGreenPrimary else MutedSlate,
                        fontWeight = if (profileCompletionScore >= 100) FontWeight.SemiBold else FontWeight.Normal
                    )
                }
            }

            // 2. Farmer Details & Farm Location Card
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                colors = CardDefaults.cardColors(containerColor = CardWhite),
                border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(
                                imageVector = Icons.Default.Person,
                                contentDescription = null,
                                tint = ForestGreenPrimary
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = strings.farmerDetailsHeader,
                                fontWeight = FontWeight.Bold,
                                fontSize = 16.sp,
                                color = DarkEarthFg
                            )
                        }

                        // Badge distinguishing Saved Farm Location from Live GPS fix
                        AssistChip(
                            onClick = {},
                            label = {
                                Text(
                                    text = if (isLiveGpsFix) strings.liveGpsFixBadge else strings.savedFarmLocationBadge,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    color = if (isLiveGpsFix) Color(0xFF1D4ED8) else ForestGreenPrimary
                                )
                            },
                            colors = AssistChipDefaults.assistChipColors(
                                containerColor = if (isLiveGpsFix) Color(0xFFDBEAFE) else SproutBorder.copy(alpha = 0.5f)
                            ),
                            border = null
                        )
                    }

                    Spacer(modifier = Modifier.height(12.dp))

                    OutlinedTextField(
                        value = fullName,
                        onValueChange = { fullName = it },
                        label = { Text(strings.fullNameLabel) },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = ForestGreenPrimary,
                            unfocusedBorderColor = SproutBorder
                        )
                    )

                    Spacer(modifier = Modifier.height(10.dp))

                    OutlinedTextField(
                        value = phoneNumber,
                        onValueChange = { if (it.length <= 10) phoneNumber = it },
                        label = { Text(strings.mobileNumberLabel) },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = ForestGreenPrimary,
                            unfocusedBorderColor = SproutBorder
                        )
                    )

                    Spacer(modifier = Modifier.height(14.dp))

                    Divider(color = SproutBorder.copy(alpha = 0.5f))

                    Spacer(modifier = Modifier.height(12.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            imageVector = Icons.Default.Place,
                            contentDescription = null,
                            tint = ForestGreenPrimary
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = strings.farmLocationHeader,
                            fontWeight = FontWeight.Bold,
                            fontSize = 15.sp,
                            color = DarkEarthFg
                        )
                    }

                    Spacer(modifier = Modifier.height(6.dp))

                    Text(
                        text = "$village, $mandal, $district, $state",
                        fontSize = 14.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = DarkEarthFg
                    )

                    Spacer(modifier = Modifier.height(12.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        // "Use My Current Location" button (GPS trigger)
                        Button(
                            onClick = {
                                locationPermissionLauncher.launch(
                                    arrayOf(
                                        Manifest.permission.ACCESS_FINE_LOCATION,
                                        Manifest.permission.ACCESS_COARSE_LOCATION
                                    )
                                )
                            },
                            modifier = Modifier.weight(1f),
                            shape = RoundedCornerShape(12.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = ForestGreenPrimary)
                        ) {
                            if (isLocatingGps) {
                                CircularProgressIndicator(
                                    color = CardWhite,
                                    modifier = Modifier.size(16.dp),
                                    strokeWidth = 2.dp
                                )
                            } else {
                                Icon(
                                    imageVector = Icons.Default.MyLocation,
                                    contentDescription = null,
                                    modifier = Modifier.size(16.dp)
                                )
                            }
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = strings.useCurrentLocationBtn,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }

                        // Manual Location Editor Fallback
                        OutlinedButton(
                            onClick = { showManualLocationDialog = true },
                            modifier = Modifier.weight(1f),
                            shape = RoundedCornerShape(12.dp),
                            border = androidx.compose.foundation.BorderStroke(1.dp, ForestGreenPrimary)
                        ) {
                            Icon(
                                imageVector = Icons.Default.EditLocation,
                                contentDescription = null,
                                tint = ForestGreenPrimary,
                                modifier = Modifier.size(16.dp)
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = strings.editLocationManually,
                                fontSize = 12.sp,
                                color = ForestGreenPrimary,
                                fontWeight = FontWeight.SemiBold
                            )
                        }
                    }
                }
            }

            // 3. Agricultural Details Card
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                colors = CardDefaults.cardColors(containerColor = CardWhite),
                border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Default.Landscape,
                            contentDescription = null,
                            tint = ForestGreenPrimary
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = strings.agriculturalDetailsHeader,
                            fontWeight = FontWeight.Bold,
                            fontSize = 16.sp,
                            color = DarkEarthFg
                        )
                    }

                    Spacer(modifier = Modifier.height(14.dp))

                    // Land size in acres
                    OutlinedTextField(
                        value = landSizeAcresText,
                        onValueChange = { landSizeAcresText = it },
                        label = { Text(strings.landSizeLabel) },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        trailingIcon = {
                            Text(
                                text = "Acres",
                                fontWeight = FontWeight.Bold,
                                color = MutedSlate,
                                modifier = Modifier.padding(end = 12.dp)
                            )
                        },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = ForestGreenPrimary,
                            unfocusedBorderColor = SproutBorder
                        )
                    )

                    Spacer(modifier = Modifier.height(16.dp))

                    // Soil Type Selector Chips
                    Text(
                        text = strings.soilTypeHeader,
                        fontWeight = FontWeight.Bold,
                        fontSize = 14.sp,
                        color = DarkEarthFg
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    FlowRow(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        val soilOptions = listOf(
                            "Black soil" to ("నల్ల రేగడి" to "काली मिट्टी"),
                            "Red soil" to ("ఎర్ర నేలలు" to "लाल मिट्टी"),
                            "Sandy soil" to ("ఇసుక నేలలు" to "बलुई मिट्टी"),
                            "Clay soil" to ("జిగురు నేలలు" to "चिकनी मिट्टी"),
                            "Other" to ("ఇతర" to "अन्य")
                        )
                        soilOptions.forEach { (enKey, langPair) ->
                            val label = when (currentLang) {
                                "te" -> langPair.first
                                "hi" -> langPair.second
                                else -> enKey
                            }
                            val isSelected = selectedSoilType.equals(enKey, ignoreCase = true) ||
                                    selectedSoilType.contains(enKey.take(5), ignoreCase = true)
                            FilterChip(
                                selected = isSelected,
                                onClick = { selectedSoilType = enKey },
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

                    Spacer(modifier = Modifier.height(16.dp))

                    // Irrigation Source Selector Chips
                    Text(
                        text = strings.irrigationHeader,
                        fontWeight = FontWeight.Bold,
                        fontSize = 14.sp,
                        color = DarkEarthFg
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    FlowRow(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        val irrigationOptions = listOf(
                            "Borewell" to ("బోరు బావి" to "नलकूप / बोरवेल"),
                            "Canal" to ("కాలువ" to "नहर"),
                            "Rain-fed" to ("వర్షాధారం" to "वर्षा आधारित"),
                            "Drip irrigation" to ("డ్రిప్ ఇరిగేషన్" to "ड्रिप सिंचाई"),
                            "Other" to ("ఇతర" to "अन्य")
                        )
                        irrigationOptions.forEach { (enKey, langPair) ->
                            val label = when (currentLang) {
                                "te" -> langPair.first
                                "hi" -> langPair.second
                                else -> enKey
                            }
                            val isSelected = selectedIrrigation.equals(enKey, ignoreCase = true) ||
                                    selectedIrrigation.contains(enKey.take(5), ignoreCase = true)
                            FilterChip(
                                selected = isSelected,
                                onClick = { selectedIrrigation = enKey },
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

                    Spacer(modifier = Modifier.height(16.dp))

                    // Farming Season Selector Chips
                    Text(
                        text = strings.seasonHeader,
                        fontWeight = FontWeight.Bold,
                        fontSize = 14.sp,
                        color = DarkEarthFg
                    )
                    Spacer(modifier = Modifier.height(6.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        val seasonOptions = listOf(
                            "Kharif" to ("ఖరీఫ్ (వానకాలం)" to "खरीफ (मानसून)"),
                            "Rabi" to ("రబీ (యాసంగి)" to "रबी (सर्दियां)"),
                            "Zaid" to ("జాయద్ (ఎండాకాలం)" to "जायद (गर्मी)")
                        )
                        seasonOptions.forEach { (enKey, langPair) ->
                            val label = when (currentLang) {
                                "te" -> langPair.first
                                "hi" -> langPair.second
                                else -> enKey
                            }
                            val isSelected = selectedSeason.equals(enKey, ignoreCase = true)
                            FilterChip(
                                selected = isSelected,
                                onClick = { selectedSeason = enKey },
                                label = {
                                    Text(
                                        text = label,
                                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal,
                                        fontSize = 12.sp
                                    )
                                },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = ForestGreenPrimary,
                                    selectedLabelColor = CardWhite
                                ),
                                modifier = Modifier.weight(1f)
                            )
                        }
                    }
                }
            }

            // 4. Current Crops Card
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(18.dp),
                colors = CardDefaults.cardColors(containerColor = CardWhite),
                border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
            ) {
                Column(modifier = Modifier.padding(16.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(
                                imageVector = Icons.Default.Agriculture,
                                contentDescription = null,
                                tint = ForestGreenPrimary
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = "${strings.currentCropsHeader} (${activeCrops.size})",
                                fontWeight = FontWeight.Bold,
                                fontSize = 16.sp,
                                color = DarkEarthFg
                            )
                        }

                        // Add Crop Trigger
                        TextButton(
                            onClick = {
                                editingCropIndex = null
                                cropNameInput = "Cotton"
                                cropVarietyInput = "RCH-659 Bt-II"
                                cropSowingDateInput = "15 Jun 2026"
                                cropSeasonInput = selectedSeason
                                cropAcresInput = "1.5"
                                showCropDialog = true
                            }
                        ) {
                            Icon(
                                imageVector = Icons.Default.Add,
                                contentDescription = null,
                                tint = ForestGreenPrimary,
                                modifier = Modifier.size(18.dp)
                            )
                            Spacer(modifier = Modifier.width(4.dp))
                            Text(
                                text = strings.addCropBtn,
                                fontWeight = FontWeight.Bold,
                                color = ForestGreenPrimary,
                                fontSize = 14.sp
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(8.dp))

                    if (activeCrops.isEmpty()) {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 16.dp)
                                .clip(RoundedCornerShape(12.dp))
                                .background(LightMutedBg)
                                .padding(16.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = if (currentLang == "te") "ఇంకా పంటలు నమోదు చేయలేదు. 'పంటను జోడించండి' నొక్కండి."
                                else if (currentLang == "hi") "कोई फसल नहीं जोड़ी गई। 'फसल जोड़ें' पर टैप करें।"
                                else "No crops added yet. Tap 'Add Crop' to register your active crops.",
                                fontSize = 13.sp,
                                color = MutedSlate,
                                textAlign = TextAlign.Center
                            )
                        }
                    } else {
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            activeCrops.forEachIndexed { index, crop ->
                                CropItemRow(
                                    crop = crop,
                                    language = currentLang,
                                    onEdit = {
                                        editingCropIndex = index
                                        cropNameInput = crop.name
                                        cropVarietyInput = crop.variety ?: ""
                                        cropSowingDateInput = crop.sowingDate ?: ""
                                        cropSeasonInput = crop.season ?: selectedSeason
                                        cropAcresInput = crop.acres?.toString() ?: ""
                                        showCropDialog = true
                                    },
                                    onDelete = {
                                        val updated = activeCrops.toMutableList()
                                        updated.removeAt(index)
                                        activeCrops = updated
                                    }
                                )
                            }
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(72.dp)) // Padding for FAB
        }
    }

    // Add / Edit Crop Dialog
    if (showCropDialog) {
        AlertDialog(
            onDismissRequest = { showCropDialog = false },
            title = {
                Text(
                    text = if (editingCropIndex != null) strings.editCropBtn else strings.addCropBtn,
                    fontWeight = FontWeight.Bold,
                    fontSize = 18.sp,
                    color = DarkEarthFg
                )
            },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    // Popular Crop quick selector
                    Text(
                        text = strings.cropNameLabel,
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 13.sp,
                        color = MutedSlate
                    )
                    FlowRow(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        val popularCrops = listOf("Cotton", "Chilli", "Paddy", "Tomato", "Maize", "Bengal Gram", "Red Gram", "Turmeric")
                        popularCrops.forEach { cropName ->
                            val isSel = cropNameInput.equals(cropName, ignoreCase = true)
                            FilterChip(
                                selected = isSel,
                                onClick = { cropNameInput = cropName },
                                label = {
                                    Text(
                                        text = localizedCropName(cropName, currentLang),
                                        fontSize = 12.sp,
                                        fontWeight = if (isSel) FontWeight.Bold else FontWeight.Normal
                                    )
                                },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = ForestGreenPrimary,
                                    selectedLabelColor = CardWhite
                                )
                            )
                        }
                    }

                    OutlinedTextField(
                        value = cropNameInput,
                        onValueChange = { cropNameInput = it },
                        label = { Text(strings.cropNameLabel) },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )

                    OutlinedTextField(
                        value = cropVarietyInput,
                        onValueChange = { cropVarietyInput = it },
                        label = { Text(strings.cropVarietyLabel) },
                        placeholder = { Text("e.g. RCH-659 Bt-II, Teja, MTU-1010") },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )

                    OutlinedTextField(
                        value = cropSowingDateInput,
                        onValueChange = { cropSowingDateInput = it },
                        label = { Text(strings.sowingDateLabel) },
                        placeholder = { Text("e.g. 15 Jun 2026") },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )

                    OutlinedTextField(
                        value = cropAcresInput,
                        onValueChange = { cropAcresInput = it },
                        label = { Text("${strings.landSizeLabel} (Crop)") },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (cropNameInput.isNotBlank()) {
                            val newCrop = CropItemDto(
                                name = cropNameInput.trim(),
                                variety = cropVarietyInput.trim().takeIf { it.isNotBlank() },
                                sowingDate = cropSowingDateInput.trim().takeIf { it.isNotBlank() },
                                season = cropSeasonInput,
                                acres = cropAcresInput.toDoubleOrNull()
                            )
                            val list = activeCrops.toMutableList()
                            if (editingCropIndex != null && editingCropIndex!! in list.indices) {
                                list[editingCropIndex!!] = newCrop
                            } else {
                                list.add(newCrop)
                            }
                            activeCrops = list
                            showCropDialog = false
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = ForestGreenPrimary)
                ) {
                    Text(strings.ok)
                }
            },
            dismissButton = {
                TextButton(onClick = { showCropDialog = false }) {
                    Text(strings.cancel)
                }
            }
        )
    }

    // Manual Location Picker Dialog Fallback
    if (showManualLocationDialog) {
        var tempState by remember { mutableStateOf(state) }
        var tempDistrict by remember { mutableStateOf(district) }
        var tempMandal by remember { mutableStateOf(mandal) }
        var tempVillage by remember { mutableStateOf(village) }

        AlertDialog(
            onDismissRequest = { showManualLocationDialog = false },
            title = {
                Text(
                    text = strings.editLocationManually,
                    fontWeight = FontWeight.Bold,
                    fontSize = 18.sp,
                    color = DarkEarthFg
                )
            },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    // Quick state choices
                    Text(
                        text = strings.stateLabel,
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 13.sp,
                        color = MutedSlate
                    )
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        listOf("Telangana", "Andhra Pradesh", "Karnataka").forEach { s ->
                            FilterChip(
                                selected = tempState == s,
                                onClick = { tempState = s },
                                label = { Text(s, fontSize = 11.sp) },
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = ForestGreenPrimary,
                                    selectedLabelColor = CardWhite
                                )
                            )
                        }
                    }

                    OutlinedTextField(
                        value = tempState,
                        onValueChange = { tempState = it },
                        label = { Text(strings.stateLabel) },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )

                    OutlinedTextField(
                        value = tempDistrict,
                        onValueChange = { tempDistrict = it },
                        label = { Text(strings.districtLabel) },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )

                    OutlinedTextField(
                        value = tempMandal,
                        onValueChange = { tempMandal = it },
                        label = { Text(strings.mandalLabel) },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )

                    OutlinedTextField(
                        value = tempVillage,
                        onValueChange = { tempVillage = it },
                        label = { Text(strings.villageLabel) },
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        state = tempState.trim()
                        district = tempDistrict.trim()
                        mandal = tempMandal.trim()
                        village = tempVillage.trim()
                        isLiveGpsFix = false

                        val farmLoc = FarmerLocation(
                            latitude = profileState.latitude ?: 17.9738,
                            longitude = profileState.longitude ?: 79.6015,
                            villageOrTown = tempVillage.trim(),
                            district = tempDistrict.trim(),
                            state = tempState.trim(),
                            mandal = tempMandal.trim(),
                            isManual = true,
                            isSavedFarmLocation = true
                        )
                        LocationHelper.saveFarmLocation(context, farmLoc)
                        showManualLocationDialog = false
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = ForestGreenPrimary)
                ) {
                    Text(strings.ok)
                }
            },
            dismissButton = {
                TextButton(onClick = { showManualLocationDialog = false }) {
                    Text(strings.cancel)
                }
            }
        )
    }

    // Permission Rationale Dialog
    if (showPermissionRationale) {
        AlertDialog(
            onDismissRequest = { showPermissionRationale = false },
            title = {
                Text(
                    text = strings.useCurrentLocationBtn,
                    fontWeight = FontWeight.Bold,
                    color = DarkEarthFg
                )
            },
            text = {
                Text(
                    text = if (currentLang == "te")
                        "మీ పొలం యొక్క ఖచ్చితమైన స్థానాన్ని మరియు సమీప APMC మార్కెట్ ధరలను గుర్తించడానికి Bol Kisan కు GPS అనుమతి అవసరం."
                    else if (currentLang == "hi")
                        "आपके खेत का सटीक स्थान और निकटतम एपीएमसी मंडी भाव लोड करने के लिए जीपीएस अनुमति की आवश्यकता है।"
                    else
                        "Bol Kisan needs location permission to identify your exact farm location and nearby APMC mandi prices."
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        showPermissionRationale = false
                        locationPermissionLauncher.launch(
                            arrayOf(
                                Manifest.permission.ACCESS_FINE_LOCATION,
                                Manifest.permission.ACCESS_COARSE_LOCATION
                            )
                        )
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = ForestGreenPrimary)
                ) {
                    Text(strings.ok)
                }
            },
            dismissButton = {
                TextButton(onClick = {
                    showPermissionRationale = false
                    showManualLocationDialog = true
                }) {
                    Text(strings.editLocationManually)
                }
            }
        )
    }

    // Logout Confirmation Dialog
    if (showLogoutDialog) {
        AlertDialog(
            onDismissRequest = { showLogoutDialog = false },
            title = {
                Text(
                    text = strings.logoutConfirmTitle,
                    fontWeight = FontWeight.Bold,
                    color = HazardRed
                )
            },
            text = {
                Text(text = strings.logoutConfirmMsg)
            },
            confirmButton = {
                Button(
                    onClick = {
                        showLogoutDialog = false
                        repository.logout()
                        onLogout()
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = HazardRed)
                ) {
                    Text(strings.logoutBtn, color = CardWhite, fontWeight = FontWeight.Bold)
                }
            },
            dismissButton = {
                TextButton(onClick = { showLogoutDialog = false }) {
                    Text(strings.cancel)
                }
            }
        )
    }
}

@Composable
fun CropItemRow(
    crop: CropItemDto,
    language: String,
    onEdit: () -> Unit,
    onDelete: () -> Unit
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(12.dp),
        colors = CardDefaults.cardColors(containerColor = LightMutedBg),
        border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder.copy(alpha = 0.5f))
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = localizedCropName(crop.name, language),
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                        color = DarkEarthFg
                    )
                    crop.acres?.let {
                        Spacer(modifier = Modifier.width(8.dp))
                        AssistChip(
                            onClick = {},
                            label = { Text("$it ac", fontSize = 11.sp, fontWeight = FontWeight.SemiBold) },
                            modifier = Modifier.height(24.dp),
                            border = null
                        )
                    }
                }

                Spacer(modifier = Modifier.height(2.dp))

                val details = listOfNotNull(
                    crop.variety?.takeIf { it.isNotBlank() }?.let { "Variety: $it" },
                    crop.sowingDate?.takeIf { it.isNotBlank() }?.let { "Sown: $it" },
                    crop.season?.takeIf { it.isNotBlank() }
                ).joinToString(" • ")

                if (details.isNotBlank()) {
                    Text(
                        text = details,
                        fontSize = 12.sp,
                        color = MutedSlate
                    )
                }
            }

            Row {
                IconButton(onClick = onEdit, modifier = Modifier.size(32.dp)) {
                    Icon(
                        imageVector = Icons.Default.Edit,
                        contentDescription = "Edit",
                        tint = ForestGreenPrimary,
                        modifier = Modifier.size(18.dp)
                    )
                }
                IconButton(onClick = onDelete, modifier = Modifier.size(32.dp)) {
                    Icon(
                        imageVector = Icons.Default.Delete,
                        contentDescription = "Delete",
                        tint = HazardRed,
                        modifier = Modifier.size(18.dp)
                    )
                }
            }
        }
    }
}
