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
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.bolkisan.farmer.domain.OfflineInferenceEngine
import com.bolkisan.farmer.domain.OfflineModelManager
import com.bolkisan.farmer.presentation.auth.LanguageSelectScreen
import com.bolkisan.farmer.presentation.auth.LoginScreen
import com.bolkisan.farmer.presentation.auth.RegisterScreen
import com.bolkisan.farmer.presentation.chats.OfficerChatDetailScreen
import com.bolkisan.farmer.presentation.chats.OfficerChatsScreen
import com.bolkisan.farmer.presentation.common.appStrings
import com.bolkisan.farmer.presentation.disease.DiseaseCameraScreen
import com.bolkisan.farmer.presentation.farm.MyFarmScreen
import com.bolkisan.farmer.presentation.history.HistoryScreen
import com.bolkisan.farmer.presentation.home.HomeScreen
import com.bolkisan.farmer.presentation.mandi.MandiDashboardScreen
import com.bolkisan.farmer.presentation.mandi.MarketPricesScreen
import com.bolkisan.farmer.presentation.navigation.Screen
import com.bolkisan.farmer.presentation.tickets.OfficerTicketsScreen
import com.bolkisan.farmer.presentation.voice.VoiceAssistantScreen
import com.bolkisan.farmer.theme.*
import com.bolkisan.farmer.util.OfficerChatNotificationHelper
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val app = application as BolKisanApp
        val repository = app.repository

        // Offline AI models are NOT initialized at startup; online features remain independent.

        setContent {
            BolKisanTheme {
                val navController = rememberNavController()
                val currentLang by repository.languageFlow.collectAsState()
                val strings = remember(currentLang) { appStrings(currentLang) }
                var unreadChatsCount by remember { mutableStateOf(0) }
                val seenNotificationIds = remember { mutableStateOf<Set<String>>(emptySet()) }

                LaunchedEffect(Unit) {
                    OfficerChatNotificationHelper.ensureChannel(this@MainActivity)
                    while (true) {
                        if (!repository.currentToken.isNullOrBlank()) {
                            unreadChatsCount = repository.getUnreadMessageCount()
                            val notifs = repository.getMessageNotifications()
                            notifs.filter { !it.isRead && it.id !in seenNotificationIds.value }
                                .forEach { notif ->
                                    OfficerChatNotificationHelper.showOfficerMessageNotification(
                                        context = this@MainActivity,
                                        notificationId = notif.id,
                                        title = notif.title,
                                        body = notif.body
                                    )
                                    seenNotificationIds.value = seenNotificationIds.value + notif.id
                                }
                        } else {
                            unreadChatsCount = 0
                        }
                        delay(8000)
                    }
                }

                val navBackStackEntry by navController.currentBackStackEntryAsState()
                val currentDestination = navBackStackEntry?.destination
                val currentRoute = currentDestination?.route

                val bottomBarRoutes = listOf(
                    Screen.Home.route,
                    Screen.OfficerChats.route,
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
                                    Triple(Screen.OfficerChats.route, "Chats", Icons.Default.Chat),
                                    Triple(Screen.MyFarm.route, strings.tabMyFarm, Icons.Default.Agriculture),
                                    Triple(Screen.Mandi.route, strings.tabMandi, Icons.Default.Storefront),
                                    Triple(Screen.History.route, strings.tabHistory, Icons.Default.History)
                                )

                                navTabs.forEach { (route, label, icon) ->
                                    val isSelected = currentRoute == route
                                    NavigationBarItem(
                                        icon = {
                                            if (route == Screen.OfficerChats.route && unreadChatsCount > 0) {
                                                BadgedBox(
                                                    badge = {
                                                        Badge(containerColor = ForestGreenPrimary, contentColor = CardWhite) {
                                                            Text(unreadChatsCount.toString(), fontSize = 10.sp)
                                                        }
                                                    }
                                                ) {
                                                    Icon(
                                                        imageVector = icon,
                                                        contentDescription = label,
                                                        modifier = Modifier.size(24.dp)
                                                    )
                                                }
                                            } else {
                                                Icon(
                                                    imageVector = icon,
                                                    contentDescription = label,
                                                    modifier = Modifier.size(24.dp)
                                                )
                                            }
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
                                onNavigateToOfficerTickets = {
                                    navController.navigate(Screen.OfficerTickets.route)
                                },
                                onNavigateToMarketPrices = {
                                    navController.navigate(Screen.Mandi.route)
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

                        composable(Screen.OfficerTickets.route) {
                            OfficerTicketsScreen(
                                repository = repository,
                                onBack = { navController.popBackStack() }
                            )
                        }

                        composable(Screen.OfficerChats.route) {
                            OfficerChatsScreen(
                                repository = repository,
                                onOpenConversation = { conv ->
                                    navController.navigate(Screen.OfficerChatDetail.createRoute(conv.id))
                                },
                                onUnreadTotalUpdated = { total ->
                                    unreadChatsCount = total
                                }
                            )
                        }

                        composable(
                            route = Screen.OfficerChatDetail.route,
                            arguments = listOf(navArgument("conversationId") { type = NavType.StringType })
                        ) { backStackEntry ->
                            val convId = backStackEntry.arguments?.getString("conversationId") ?: ""
                            OfficerChatDetailScreen(
                                conversationId = convId,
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
