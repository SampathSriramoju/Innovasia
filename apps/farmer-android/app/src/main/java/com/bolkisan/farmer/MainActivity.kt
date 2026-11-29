package com.bolkisan.farmer

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.lifecycleScope
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.bolkisan.farmer.domain.OfflineInferenceEngine
import com.bolkisan.farmer.domain.OfflineModelManager
import com.bolkisan.farmer.presentation.auth.LanguageSelectScreen
import com.bolkisan.farmer.presentation.auth.LoginScreen
import com.bolkisan.farmer.presentation.auth.RegisterScreen
import com.bolkisan.farmer.presentation.common.appStrings
import com.bolkisan.farmer.presentation.disease.DiseaseCameraScreen
import com.bolkisan.farmer.presentation.farm.MyFarmScreen
import com.bolkisan.farmer.presentation.history.HistoryScreen
import com.bolkisan.farmer.presentation.home.HomeScreen
import com.bolkisan.farmer.presentation.mandi.MandiDashboardScreen
import com.bolkisan.farmer.presentation.mandi.MarketPricesScreen
import com.bolkisan.farmer.presentation.navigation.Screen
import com.bolkisan.farmer.presentation.offline.OfflineIVRScreen
import com.bolkisan.farmer.presentation.offline.OfflineLibraryScreen
import com.bolkisan.farmer.presentation.sms.SMSFallbackScreen
import com.bolkisan.farmer.presentation.tickets.OfficerTicketsScreen
import com.bolkisan.farmer.presentation.voice.VoiceAssistantScreen
import com.bolkisan.farmer.theme.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val app = application as BolKisanApp
        val repository = app.repository
        val offlineEngine = OfflineInferenceEngine.getInstance(this)

        // Non-blocking asynchronous offline capability check - NEVER delays first usable frame
        lifecycleScope.launch(Dispatchers.IO) {
            try {
                android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND)
                OfflineModelManager.refreshCapabilitiesAsync(this@MainActivity)
            } catch (e: Exception) {
                android.util.Log.e("MainActivity", "Offline capability refresh failed: ${e.message}", e)
            }
        }

        setContent {
            BolKisanTheme {
                val navController = rememberNavController()
                val currentLang by repository.languageFlow.collectAsState()
                val strings = remember(currentLang) { appStrings(currentLang) }

                val navBackStackEntry by navController.currentBackStackEntryAsState()
                val currentDestination = navBackStackEntry?.destination
                val currentRoute = currentDestination?.route

                val bottomBarRoutes = listOf(
                    Screen.Home.route,
                    Screen.MyFarm.route,
                    Screen.Mandi.route,
                    Screen.History.route
                )
                val shouldShowBottomBar = currentRoute in bottomBarRoutes

                Scaffold(
                    bottomBar = {
                        if (shouldShowBottomBar) {
                            NavigationBar(
                                containerColor = CardWhite,
                                contentColor = ForestGreenPrimary,
                                tonalElevation = 6.dp,
                                modifier = Modifier.border(width = 1.dp, color = SproutBorder)
                            ) {
                                val navTabs = listOf(
                                    Triple(Screen.Home.route, strings.tabHome, Icons.Default.Home),
                                    Triple(Screen.MyFarm.route, strings.tabMyFarm, Icons.Default.Agriculture),
                                    Triple(Screen.Mandi.route, strings.tabMandi, Icons.Default.Storefront),
                                    Triple(Screen.History.route, strings.tabHistory, Icons.Default.History)
                                )

                                navTabs.forEach { (route, label, icon) ->
                                    val isSelected = currentRoute == route
                                    NavigationBarItem(
                                        icon = {
                                            Icon(
                                                imageVector = icon,
                                                contentDescription = label,
                                                modifier = Modifier.size(24.dp)
                                            )
                                        },
                                        label = {
                                            Text(
                                                text = label,
                                                fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                                fontSize = 11.sp
                                            )
                                        },
                                        selected = isSelected,
                                        onClick = {
                                            if (currentRoute != route) {
                                                navController.navigate(route) {
                                                    popUpTo(Screen.Home.route) {
                                                        saveState = true
                                                    }
                                                    launchSingleTop = true
                                                    restoreState = true
                                                }
                                            }
                                        },
                                        colors = NavigationBarItemDefaults.colors(
                                            selectedIconColor = ForestGreenPrimary,
                                            selectedTextColor = ForestGreenPrimary,
                                            unselectedIconColor = MutedSlate,
                                            unselectedTextColor = MutedSlate,
                                            indicatorColor = SproutBorder.copy(alpha = 0.6f)
                                        )
                                    )
                                }
                            }
                        }
                    }
                ) { innerPadding ->
                    NavHost(
                        navController = navController,
                        startDestination = Screen.Home.route,
                        modifier = Modifier.padding(innerPadding)
                    ) {
                        composable(Screen.LanguageSelect.route) {
                            LanguageSelectScreen(
                                currentLanguage = currentLang,
                                onLanguageSelected = { lang ->
                                    repository.currentLanguage = lang
                                    navController.navigate(Screen.Home.route) {
                                        popUpTo(Screen.LanguageSelect.route) { inclusive = true }
                                    }
                                }
                            )
                        }

                        composable(Screen.Login.route) {
                            LoginScreen(
                                repository = repository,
                                onLoginSuccess = {
                                    navController.navigate(Screen.Home.route) {
                                        popUpTo(Screen.Login.route) { inclusive = true }
                                    }
                                }
                            )
                        }

                        composable(Screen.Register.route) {
                            RegisterScreen(
                                repository = repository,
                                onRegisterSuccess = {
                                    navController.navigate(Screen.Home.route) {
                                        popUpTo(Screen.Register.route) { inclusive = true }
                                    }
                                }
                            )
                        }

                        // Tab 1: HOME
                        composable(Screen.Home.route) {
                            HomeScreen(
                                repository = repository,
                                onNavigateToVoice = {
                                    navController.navigate(Screen.VoiceAssistant.route)
                                },
                                onNavigateToDiseaseCamera = {
                                    navController.navigate(Screen.DiseaseCamera.route)
                                },
                                onNavigateToOfflineLibrary = {
                                    navController.navigate(Screen.OfflineLibrary.route)
                                },
                                onNavigateToOfficerTickets = {
                                    navController.navigate(Screen.OfficerTickets.route)
                                },
                                onNavigateToMarketPrices = {
                                    navController.navigate(Screen.Mandi.route)
                                },
                                onNavigateToOfflineIVR = {
                                    navController.navigate(Screen.OfflineIVR.route)
                                },
                                onNavigateToSMSFallback = {
                                    navController.navigate(Screen.SMSFallback.route)
                                },
                                onSwitchLanguage = {
                                    navController.navigate(Screen.LanguageSelect.route)
                                }
                            )
                        }

                        // Tab 2: MY FARM
                        composable(Screen.MyFarm.route) {
                            MyFarmScreen(
                                repository = repository,
                                onLogout = {
                                    navController.navigate(Screen.Login.route) {
                                        popUpTo(0) { inclusive = true }
                                    }
                                }
                            )
                        }

                        // Tab 3: MANDI
                        composable(Screen.Mandi.route) {
                            MandiDashboardScreen(
                                repository = repository
                            )
                        }

                        // Tab 4: HISTORY
                        composable(Screen.History.route) {
                            HistoryScreen(
                                repository = repository
                            )
                        }

                        // Sub-flows
                        composable(Screen.OfflineIVR.route) {
                            OfflineIVRScreen(
                                repository = repository,
                                inferenceEngine = offlineEngine,
                                onBack = { navController.popBackStack() }
                            )
                        }

                        composable(Screen.SMSFallback.route) {
                            SMSFallbackScreen(
                                repository = repository,
                                onBack = { navController.popBackStack() }
                            )
                        }

                        composable(Screen.MarketPrices.route) {
                            MarketPricesScreen(
                                repository = repository,
                                onBack = { navController.popBackStack() }
                            )
                        }

                        composable(Screen.VoiceAssistant.route) {
                            VoiceAssistantScreen(
                                repository = repository,
                                onBack = { navController.popBackStack() }
                            )
                        }

                        composable(Screen.DiseaseCamera.route) {
                            DiseaseCameraScreen(
                                repository = repository,
                                onBack = { navController.popBackStack() }
                            )
                        }

                        composable(Screen.OfflineLibrary.route) {
                            OfflineLibraryScreen(
                                repository = repository,
                                inferenceEngine = offlineEngine,
                                onBack = { navController.popBackStack() }
                            )
                        }

                        composable(Screen.OfficerTickets.route) {
                            OfficerTicketsScreen(
                                repository = repository,
                                onBack = { navController.popBackStack() }
                            )
                        }
                    }
                }
            }
        }
    }
}
