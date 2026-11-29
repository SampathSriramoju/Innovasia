package com.bolkisan.farmer.presentation.history

import android.speech.tts.TextToSpeech
import android.widget.Toast
import androidx.compose.animation.*
import androidx.compose.foundation.Image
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
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.bolkisan.farmer.data.repository.BolKisanRepository
import com.bolkisan.farmer.data.repository.VoiceHistoryItem
import com.bolkisan.farmer.presentation.common.FarmerFormattedAdvisoryText
import com.bolkisan.farmer.presentation.common.appStrings
import com.bolkisan.farmer.presentation.common.localizedCropName
import com.bolkisan.farmer.theme.*
import java.io.File
import java.text.SimpleDateFormat
import java.util.*

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun HistoryScreen(
    repository: BolKisanRepository,
    onBack: (() -> Unit)? = null
) {
    val context = LocalContext.current
    val currentLang by repository.languageFlow.collectAsState()
    val strings = appStrings(currentLang)

    val historyList by repository.historyFlow.collectAsState()

    var searchQuery by remember { mutableStateOf("") }
    var selectedCropFilter by remember { mutableStateOf<String?>(null) }
    var showClearConfirmDialog by remember { mutableStateOf(false) }

    // TTS engine for replay
    var ttsEngine by remember { mutableStateOf<TextToSpeech?>(null) }
    var speakingItemId by remember { mutableStateOf<String?>(null) }

    DisposableEffect(Unit) {
        val tts = TextToSpeech(context) { status ->
            if (status == TextToSpeech.SUCCESS) {
                val locale = when (currentLang) {
                    "te" -> Locale("te", "IN")
                    "hi" -> Locale("hi", "IN")
                    else -> Locale("en", "IN")
                }
                ttsEngine?.language = locale
            }
        }
        ttsEngine = tts
        onDispose {
            tts.stop()
            tts.shutdown()
        }
    }

    // Filter history items by search query and crop filter
    val filteredHistory = remember(historyList, searchQuery, selectedCropFilter) {
        historyList.filter { item ->
            val matchesCrop = (selectedCropFilter == null) || item.crop.equals(selectedCropFilter, ignoreCase = true)
            val matchesQuery = searchQuery.isBlank() ||
                    item.query.lowercase().contains(searchQuery.trim().lowercase()) ||
                    item.answer.lowercase().contains(searchQuery.trim().lowercase())
            matchesCrop && matchesQuery
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            text = strings.tabHistory,
                            fontWeight = FontWeight.Bold,
                            fontSize = 20.sp,
                            color = DarkEarthFg
                        )
                        Text(
                            text = strings.historySubtitle,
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
                    if (historyList.isNotEmpty()) {
                        IconButton(onClick = { showClearConfirmDialog = true }) {
                            Icon(
                                imageVector = Icons.Default.DeleteSweep,
                                contentDescription = strings.clearHistoryBtn,
                                tint = HazardRed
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

                // Search Bar
                OutlinedTextField(
                    value = searchQuery,
                    onValueChange = { searchQuery = it },
                    placeholder = {
                        Text(
                            text = if (currentLang == "te") "చరిత్రలో శోధించండి..."
                            else if (currentLang == "hi") "इतिहास में खोजें..."
                            else "Search questions or answers...",
                            fontSize = 13.sp
                        )
                    },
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

            // Crop Filter Chips Row
            item {
                val availableCrops = remember(historyList) {
                    val crops = historyList.mapNotNull { it.crop.takeIf { c -> c.isNotBlank() } }.distinct()
                    crops
                }

                if (availableCrops.isNotEmpty()) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        FilterChip(
                            selected = selectedCropFilter == null,
                            onClick = { selectedCropFilter = null },
                            label = {
                                Text(
                                    text = if (currentLang == "te") "అన్నీ (${historyList.size})"
                                    else if (currentLang == "hi") "सभी (${historyList.size})"
                                    else "All (${historyList.size})",
                                    fontWeight = if (selectedCropFilter == null) FontWeight.Bold else FontWeight.Normal,
                                    fontSize = 12.sp
                                )
                            },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = ForestGreenPrimary,
                                selectedLabelColor = CardWhite
                            )
                        )

                        availableCrops.forEach { crop ->
                            val isSel = selectedCropFilter.equals(crop, ignoreCase = true)
                            FilterChip(
                                selected = isSel,
                                onClick = { selectedCropFilter = if (isSel) null else crop },
                                label = {
                                    Text(
                                        text = localizedCropName(crop, currentLang),
                                        fontWeight = if (isSel) FontWeight.Bold else FontWeight.Normal,
                                        fontSize = 12.sp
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
            }

            // History List
            if (filteredHistory.isEmpty()) {
                item {
                    Card(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 32.dp),
                        shape = RoundedCornerShape(16.dp),
                        colors = CardDefaults.cardColors(containerColor = CardWhite),
                        border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(32.dp),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Icon(
                                imageVector = Icons.Default.HistoryEdu,
                                contentDescription = null,
                                tint = ForestGreenPrimary.copy(alpha = 0.5f),
                                modifier = Modifier.size(54.dp)
                            )
                            Spacer(modifier = Modifier.height(14.dp))
                            Text(
                                text = strings.noHistoryText,
                                fontWeight = FontWeight.Bold,
                                fontSize = 15.sp,
                                color = DarkEarthFg,
                                textAlign = TextAlign.Center
                            )
                        }
                    }
                }
            } else {
                items(filteredHistory, key = { it.id }) { item ->
                    val isSpeaking = (speakingItemId == item.id)

                    HistoryItemCard(
                        item = item,
                        language = currentLang,
                        strings = strings,
                        isSpeaking = isSpeaking,
                        onPlayAudio = {
                            if (isSpeaking) {
                                ttsEngine?.stop()
                                speakingItemId = null
                            } else {
                                ttsEngine?.stop()
                                val locale = when (currentLang) {
                                    "te" -> Locale("te", "IN")
                                    "hi" -> Locale("hi", "IN")
                                    else -> Locale("en", "IN")
                                }
                                ttsEngine?.language = locale
                                ttsEngine?.speak(item.answer, TextToSpeech.QUEUE_FLUSH, null, item.id)
                                speakingItemId = item.id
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

    // Clear Confirmation Dialog
    if (showClearConfirmDialog) {
        AlertDialog(
            onDismissRequest = { showClearConfirmDialog = false },
            title = {
                Text(
                    text = strings.clearHistoryBtn,
                    fontWeight = FontWeight.Bold,
                    color = HazardRed
                )
            },
            text = {
                Text(
                    text = if (currentLang == "te") "మీరు నిజంగా మొత్తం సలహా చరిత్రను తొలగించాలనుకుంటున్నారా?"
                    else if (currentLang == "hi") "क्या आप वाकई सभी इतिहास साफ़ करना चाहते हैं?"
                    else "Are you sure you want to clear your entire advisory history?"
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        showClearConfirmDialog = false
                        repository.clearHistory()
                        Toast.makeText(
                            context,
                            if (currentLang == "te") "చరిత్ర తొలగించబడింది" else "History cleared",
                            Toast.LENGTH_SHORT
                        ).show()
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = HazardRed)
                ) {
                    Text(strings.ok, color = CardWhite)
                }
            },
            dismissButton = {
                TextButton(onClick = { showClearConfirmDialog = false }) {
                    Text(strings.cancel)
                }
            }
        )
    }
}

@Composable
fun HistoryItemCard(
    item: VoiceHistoryItem,
    language: String,
    strings: com.bolkisan.farmer.presentation.common.AppStrings,
    isSpeaking: Boolean,
    onPlayAudio: () -> Unit
) {
    val dateStr = remember(item.timestamp) {
        try {
            val sdf = SimpleDateFormat("dd MMM yyyy, hh:mm a", Locale.getDefault())
            sdf.format(Date(item.timestamp))
        } catch (_: Exception) {
            ""
        }
    }

    val originBadge = when (item.origin) {
        "offline_slm" -> "Offline SLM" to ForestGreenPrimary
        "offline_rule" -> "Offline ICAR" to Color(0xFF0284C7)
        "escalated" -> "Officer Ticket" to HarvestGoldAccent
        else -> "Online AI" to ForestGreenPrimary
    }

    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = CardWhite),
        border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder),
        elevation = CardDefaults.cardElevation(defaultElevation = 1.dp)
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            // Header: Crop, Origin, and Date
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    if (item.crop.isNotBlank()) {
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = ForestGreenPrimary.copy(alpha = 0.12f)
                        ) {
                            Text(
                                text = localizedCropName(item.crop, language),
                                fontWeight = FontWeight.Bold,
                                fontSize = 12.sp,
                                color = ForestGreenPrimary,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                            )
                        }
                        Spacer(modifier = Modifier.width(6.dp))
                    }

                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = originBadge.second.copy(alpha = 0.12f)
                    ) {
                        Text(
                            text = originBadge.first,
                            fontWeight = FontWeight.SemiBold,
                            fontSize = 11.sp,
                            color = originBadge.second,
                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp)
                        )
                    }
                }

                if (dateStr.isNotBlank()) {
                    Text(
                        text = dateStr,
                        fontSize = 11.sp,
                        color = MutedSlate
                    )
                }
            }

            Spacer(modifier = Modifier.height(10.dp))

            // Farmer Query
            Row(verticalAlignment = Alignment.Top) {
                Box(
                    modifier = Modifier
                        .size(24.dp)
                        .clip(CircleShape)
                        .background(ForestGreenPrimary.copy(alpha = 0.15f)),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(
                        imageVector = Icons.Default.RecordVoiceOver,
                        contentDescription = null,
                        tint = ForestGreenPrimary,
                        modifier = Modifier.size(14.dp)
                    )
                }
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = item.query,
                    fontWeight = FontWeight.Bold,
                    fontSize = 14.sp,
                    color = DarkEarthFg
                )
            }

            Spacer(modifier = Modifier.height(10.dp))

            // AI Answer
            FarmerFormattedAdvisoryText(
                text = item.answer,
                modifier = Modifier.fillMaxWidth()
            )

            // Citations if present
            if (item.citations.isNotEmpty()) {
                Spacer(modifier = Modifier.height(8.dp))
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(8.dp))
                        .background(LightMutedBg)
                        .padding(8.dp)
                ) {
                    Text(
                        text = "📚 ${item.citations.first()}",
                        fontSize = 11.sp,
                        color = MutedSlate,
                        fontWeight = FontWeight.Medium
                    )
                }
            }

            Spacer(modifier = Modifier.height(8.dp))

            // Footer Actions: Play Audio
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
                verticalAlignment = Alignment.CenterVertically
            ) {
                TextButton(onClick = onPlayAudio) {
                    Icon(
                        imageVector = if (isSpeaking) Icons.Default.Stop else Icons.Default.VolumeUp,
                        contentDescription = strings.replayAudio,
                        tint = if (isSpeaking) HazardRed else ForestGreenPrimary,
                        modifier = Modifier.size(16.dp)
                    )
                    Spacer(modifier = Modifier.width(4.dp))
                    Text(
                        text = if (isSpeaking) "Stop" else strings.replayAudio,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (isSpeaking) HazardRed else ForestGreenPrimary
                    )
                }
            }
        }
    }
}
