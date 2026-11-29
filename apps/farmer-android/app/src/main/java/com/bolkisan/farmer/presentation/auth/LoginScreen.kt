package com.bolkisan.farmer.presentation.auth

import androidx.compose.animation.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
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
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.bolkisan.farmer.BuildConfig
import com.bolkisan.farmer.R
import com.bolkisan.farmer.data.repository.BolKisanRepository
import com.bolkisan.farmer.presentation.common.appStrings
import com.bolkisan.farmer.theme.*
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LoginScreen(
    repository: BolKisanRepository,
    onLoginSuccess: () -> Unit,
    initialIsRegisterMode: Boolean = false
) {
    val coroutineScope = rememberCoroutineScope()
    val currentLang by repository.languageFlow.collectAsState()
    val strings = appStrings(currentLang)

    var isRegisterMode by remember { mutableStateOf(initialIsRegisterMode) }
    var fullName by remember { mutableStateOf("") }
    var phoneNumber by remember { mutableStateOf("") }
    var otp by remember { mutableStateOf("") }
    var otpSent by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(false) }
    var errorMessage by remember { mutableStateOf<String?>(null) }
    var successNotice by remember { mutableStateOf<String?>(null) }

    // Resend countdown timer
    var countdownSeconds by remember { mutableStateOf(0) }

    LaunchedEffect(otpSent) {
        if (otpSent) {
            countdownSeconds = 60
            while (countdownSeconds > 0) {
                delay(1000L)
                countdownSeconds--
            }
        }
    }

    Surface(
        modifier = Modifier.fillMaxSize(),
        color = MintCreamBg
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center
        ) {
            Spacer(modifier = Modifier.height(16.dp))

            // Logo & Header
            Image(
                painter = painterResource(id = R.drawable.ic_bol_kisan_logo),
                contentDescription = "Bol Kisan Logo",
                modifier = Modifier
                    .size(96.dp)
                    .clip(CircleShape)
            )
            Spacer(modifier = Modifier.height(12.dp))
            Text(
                text = "BOL KISAN",
                style = Typography.headlineLarge,
                color = ForestGreenPrimary,
                fontWeight = FontWeight.Bold
            )
            Text(
                text = if (isRegisterMode) strings.tabMyFarm else strings.loginTitle,
                style = Typography.titleLarge,
                color = DarkEarthFg,
                modifier = Modifier.padding(top = 4.dp, bottom = 16.dp)
            )

            // Mode Selector: Login vs Register
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(bottom = 20.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(SproutBorder.copy(alpha = 0.35f))
                    .padding(4.dp),
                horizontalArrangement = Arrangement.SpaceEvenly
            ) {
                val loginBg = if (!isRegisterMode) ForestGreenPrimary else Color.Transparent
                val loginFg = if (!isRegisterMode) CardWhite else DarkEarthFg
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(10.dp))
                        .background(loginBg)
                        .clickable {
                            isRegisterMode = false
                            errorMessage = null
                        }
                        .padding(vertical = 10.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = strings.loginButton,
                        fontWeight = FontWeight.Bold,
                        color = loginFg,
                        fontSize = 14.sp
                    )
                }

                val regBg = if (isRegisterMode) ForestGreenPrimary else Color.Transparent
                val regFg = if (isRegisterMode) CardWhite else DarkEarthFg
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(10.dp))
                        .background(regBg)
                        .clickable {
                            isRegisterMode = true
                            errorMessage = null
                        }
                        .padding(vertical = 10.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Text(
                        text = if (currentLang == "te") "కొత్త రిజిస్ట్రేషన్" else if (currentLang == "hi") "नया पंजीकरण" else "New Registration",
                        fontWeight = FontWeight.Bold,
                        color = regFg,
                        fontSize = 14.sp
                    )
                }
            }

            // Language Selector Chips
            Card(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(bottom = 16.dp),
                shape = RoundedCornerShape(16.dp),
                colors = CardDefaults.cardColors(containerColor = CardWhite),
                border = androidx.compose.foundation.BorderStroke(1.dp, SproutBorder)
            ) {
                Column(modifier = Modifier.padding(12.dp)) {
                    Text(
                        text = strings.languageChoosePrompt,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = MutedSlate
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        val languages = listOf("te" to "తెలుగు", "hi" to "हिंदी", "en" to "English")
                        languages.forEach { (code, label) ->
                            val isSelected = currentLang == code
                            FilterChip(
                                selected = isSelected,
                                onClick = { repository.currentLanguage = code },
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
                                ),
                                modifier = Modifier.weight(1f)
                            )
                        }
                    }
                }
            }

            // Error Notice
            errorMessage?.let {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(bottom = 16.dp),
                    colors = CardDefaults.cardColors(containerColor = Color(0xFFFEE2E2)),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    Row(
                        modifier = Modifier.padding(12.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            imageVector = Icons.Default.Warning,
                            contentDescription = "Error",
                            tint = HazardRed,
                            modifier = Modifier.size(20.dp)
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = it,
                            color = HazardRed,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Medium
                        )
                    }
                }
            }

            // Success Notice
            successNotice?.let {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(bottom = 16.dp),
                    colors = CardDefaults.cardColors(containerColor = SproutBorder.copy(alpha = 0.5f)),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    Row(
                        modifier = Modifier.padding(12.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(
                            imageVector = Icons.Default.CheckCircle,
                            contentDescription = "Success",
                            tint = ForestGreenPrimary,
                            modifier = Modifier.size(20.dp)
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = it,
                            color = DarkEarthFg,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Medium
                        )
                    }
                }
            }

            // Full Name Input (visible in Register mode or when entering profile name)
            AnimatedVisibility(visible = isRegisterMode) {
                Column {
                    OutlinedTextField(
                        value = fullName,
                        onValueChange = { fullName = it },
                        label = { Text(strings.fullNameLabel) },
                        leadingIcon = {
                            Icon(
                                imageVector = Icons.Default.Person,
                                contentDescription = null,
                                tint = ForestGreenPrimary
                            )
                        },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(16.dp),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = ForestGreenPrimary,
                            unfocusedBorderColor = SproutBorder,
                            focusedContainerColor = CardWhite,
                            unfocusedContainerColor = CardWhite
                        )
                    )
                    Spacer(modifier = Modifier.height(12.dp))
                }
            }

            // Mobile Number Input (10 digits)
            OutlinedTextField(
                value = phoneNumber,
                onValueChange = {
                    if (it.length <= 10 && it.all { char -> char.isDigit() }) {
                        phoneNumber = it
                    }
                },
                label = { Text(strings.mobileNumberLabel) },
                placeholder = { Text("9876543210") },
                leadingIcon = {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.padding(start = 12.dp, end = 4.dp)
                    ) {
                        Text(
                            text = "+91",
                            fontWeight = FontWeight.Bold,
                            color = DarkEarthFg,
                            fontSize = 14.sp
                        )
                        Spacer(modifier = Modifier.width(6.dp))
                        Box(
                            modifier = Modifier
                                .width(1.dp)
                                .height(20.dp)
                                .background(SproutBorder)
                        )
                    }
                },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(16.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = ForestGreenPrimary,
                    unfocusedBorderColor = SproutBorder,
                    focusedContainerColor = CardWhite,
                    unfocusedContainerColor = CardWhite
                )
            )

            // Step 1: Request OTP Button
            if (!otpSent) {
                Spacer(modifier = Modifier.height(20.dp))
                Button(
                    onClick = {
                        if (phoneNumber.length < 10) {
                            errorMessage = if (currentLang == "te") "దయచేసి సరైన 10 అంకెల మొబైల్ సంఖ్యను నమోదు చేయండి"
                            else if (currentLang == "hi") "कृपया 10 अंकों का वैध मोबाइल नंबर दर्ज करें"
                            else "Please enter a valid 10-digit mobile number"
                            return@Button
                        }
                        if (isRegisterMode && fullName.trim().isBlank()) {
                            errorMessage = if (currentLang == "te") "దయచేసి మీ పూర్తి పేరును నమోదు చేయండి"
                            else if (currentLang == "hi") "कृपया अपना पूरा नाम दर्ज करें"
                            else "Please enter your full name"
                            return@Button
                        }
                        coroutineScope.launch {
                            loading = true
                            errorMessage = null
                            val res = repository.requestOtp(phoneNumber)
                            loading = false
                            if (res.isSuccess) {
                                otpSent = true
                                val devOtp = res.getOrNull()?.devOtp
                                if (!devOtp.isNullOrBlank()) {
                                    otp = devOtp
                                    successNotice = if (currentLang == "te") "OTP పంపబడింది (డెమో కోడ్: $devOtp)"
                                    else if (currentLang == "hi") "OTP भेजा गया (डेमो कोड: $devOtp)"
                                    else "OTP sent (Demo code: $devOtp)"
                                } else {
                                    successNotice = if (currentLang == "te") "OTP మీ మొబైల్‌కు పంపబడింది"
                                    else if (currentLang == "hi") "OTP आपके मोबाइल पर भेज दिया गया है"
                                    else "OTP sent to your mobile"
                                }
                            } else {
                                errorMessage = res.exceptionOrNull()?.message ?: "Failed to send OTP"
                            }
                        }
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(56.dp),
                    shape = RoundedCornerShape(16.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = ForestGreenPrimary)
                ) {
                    if (loading) {
                        CircularProgressIndicator(
                            color = CardWhite,
                            modifier = Modifier.size(24.dp),
                            strokeWidth = 2.dp
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = strings.sendingOtp,
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            color = CardWhite
                        )
                    } else {
                        Text(
                            text = strings.getOtp,
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            color = CardWhite
                        )
                    }
                }
            } else {
                // Step 2: OTP Entry & Verification
                Spacer(modifier = Modifier.height(16.dp))
                OutlinedTextField(
                    value = otp,
                    onValueChange = {
                        if (it.length <= 6 && it.all { char -> char.isDigit() }) {
                            otp = it
                        }
                    },
                    label = { Text(strings.otpLabel) },
                    placeholder = { Text("123456") },
                    leadingIcon = {
                        Icon(
                            imageVector = Icons.Default.Lock,
                            contentDescription = null,
                            tint = ForestGreenPrimary
                        )
                    },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(16.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = ForestGreenPrimary,
                        unfocusedBorderColor = SproutBorder,
                        focusedContainerColor = CardWhite,
                        unfocusedContainerColor = CardWhite
                    )
                )

                // Resend OTP / Countdown row
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 8.dp, bottom = 4.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    TextButton(
                        onClick = {
                            otpSent = false
                            otp = ""
                            errorMessage = null
                        }
                    ) {
                        Text(
                            text = if (currentLang == "te") "నంబర్ మార్చండి" else if (currentLang == "hi") "नंबर बदलें" else "Change Number",
                            fontSize = 13.sp,
                            color = MutedSlate
                        )
                    }

                    if (countdownSeconds > 0) {
                        Text(
                            text = if (currentLang == "te") "పునఃపంపు: ${countdownSeconds}సె"
                            else if (currentLang == "hi") "पुनः भेजें: ${countdownSeconds}से"
                            else "Resend in ${countdownSeconds}s",
                            fontSize = 13.sp,
                            color = MutedSlate,
                            fontWeight = FontWeight.SemiBold
                        )
                    } else {
                        TextButton(
                            onClick = {
                                coroutineScope.launch {
                                    loading = true
                                    errorMessage = null
                                    val res = repository.requestOtp(phoneNumber)
                                    loading = false
                                    if (res.isSuccess) {
                                        countdownSeconds = 60
                                        val devOtp = res.getOrNull()?.devOtp
                                        if (!devOtp.isNullOrBlank()) {
                                            otp = devOtp
                                        }
                                        successNotice = if (currentLang == "te") "కొత్త OTP పంపబడింది"
                                        else if (currentLang == "hi") "नया OTP भेज दिया गया"
                                        else "New OTP sent"
                                    } else {
                                        errorMessage = res.exceptionOrNull()?.message
                                    }
                                }
                            }
                        ) {
                            Text(
                                text = if (currentLang == "te") "OTP మళ్ళీ పంపండి" else if (currentLang == "hi") "OTP पुनः भेजें" else "Resend OTP",
                                fontSize = 13.sp,
                                color = ForestGreenPrimary,
                                fontWeight = FontWeight.Bold
                            )
                        }
                    }
                }

                Spacer(modifier = Modifier.height(16.dp))
                Button(
                    onClick = {
                        if (otp.length < 6) {
                            errorMessage = if (currentLang == "te") "దయచేసి 6 అంకెల OTP కోడ్‌ను నమోదు చేయండి"
                            else if (currentLang == "hi") "कृपया 6 अंकों का OTP कोड दर्ज करें"
                            else "Please enter the 6-digit OTP code"
                            return@Button
                        }
                        coroutineScope.launch {
                            loading = true
                            errorMessage = null
                            val effectiveName = if (fullName.isNotBlank()) fullName else "Kishan Rao"
                            val res = repository.verifyOtp(phoneNumber, otp, effectiveName)
                            loading = false
                            if (res.isSuccess) {
                                onLoginSuccess()
                            } else {
                                errorMessage = res.exceptionOrNull()?.message ?: "OTP verification failed"
                            }
                        }
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(56.dp),
                    shape = RoundedCornerShape(16.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = ForestGreenPrimary)
                ) {
                    if (loading) {
                        CircularProgressIndicator(
                            color = CardWhite,
                            modifier = Modifier.size(24.dp),
                            strokeWidth = 2.dp
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = strings.verifyingOtp,
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            color = CardWhite
                        )
                    } else {
                        Text(
                            text = strings.loginButton,
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            color = CardWhite
                        )
                    }
                }
            }

            // Quick Demo Farmer Button (DEBUG only)
            if (BuildConfig.DEBUG) {
                Spacer(modifier = Modifier.height(24.dp))
                OutlinedButton(
                    onClick = {
                        phoneNumber = "9876543210"
                        fullName = "Kishan Rao"
                        otp = "123456"
                        otpSent = true
                        coroutineScope.launch {
                            loading = true
                            errorMessage = null
                            val res = repository.quickLoginDemo()
                            loading = false
                            if (res.isSuccess) {
                                onLoginSuccess()
                            } else {
                                errorMessage = res.exceptionOrNull()?.message
                            }
                        }
                    },
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(16.dp),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = HarvestGoldAccent),
                    border = androidx.compose.foundation.BorderStroke(1.dp, HarvestGoldAccent)
                ) {
                    Icon(
                        imageVector = Icons.Default.Agriculture,
                        contentDescription = null,
                        modifier = Modifier.size(18.dp)
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = strings.demoAccount,
                        fontWeight = FontWeight.Bold,
                        fontSize = 14.sp
                    )
                }
            }

            Spacer(modifier = Modifier.height(24.dp))
        }
    }
}
