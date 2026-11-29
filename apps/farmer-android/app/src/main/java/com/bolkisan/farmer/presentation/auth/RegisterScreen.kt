package com.bolkisan.farmer.presentation.auth

import androidx.compose.runtime.Composable
import com.bolkisan.farmer.data.repository.BolKisanRepository

@Composable
fun RegisterScreen(
    repository: BolKisanRepository,
    onRegisterSuccess: () -> Unit
) {
    LoginScreen(
        repository = repository,
        onLoginSuccess = onRegisterSuccess,
        initialIsRegisterMode = true
    )
}
