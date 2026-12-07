package com.bolkisan.farmer.presentation.navigation

sealed class Screen(val route: String) {
    object LanguageSelect : Screen("language_select")
    object Login : Screen("login")
    object Register : Screen("register")
    object Home : Screen("home")
    object MyFarm : Screen("my_farm")
    object Mandi : Screen("mandi")
    object History : Screen("history")
    object VoiceAssistant : Screen("voice_assistant")
    object DiseaseCamera : Screen("disease_camera")
    object OfficerTickets : Screen("officer_tickets")
    object OfficerChats : Screen("officer_chats")
    object OfficerChatDetail : Screen("officer_chat_detail/{conversationId}") {
        fun createRoute(conversationId: String): String = "officer_chat_detail/$conversationId"
    }
    object MarketPrices : Screen("market_prices")
}
