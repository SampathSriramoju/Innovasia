package com.bolkisan.farmer.util

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class NetworkObserver(private val context: Context) {

    private val connectivityManager =
        context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager

    private val _isOnline = MutableStateFlow(isNetworkAvailable(context))
    val isOnline: StateFlow<Boolean> = _isOnline.asStateFlow()

    init {
        val request = NetworkRequest.Builder()
            .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            .build()

        try {
            connectivityManager.registerNetworkCallback(
                request,
                object : ConnectivityManager.NetworkCallback() {
                    override fun onAvailable(network: Network) {
                        val caps = connectivityManager.getNetworkCapabilities(network)
                        val hasInternet = caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) == true
                        val isValidated = caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) == true
                        val connected = hasInternet && isValidated
                        val wasOnline = _isOnline.value
                        _isOnline.value = connected
                        if (connected && !wasOnline) {
                            CoroutineScope(Dispatchers.IO).launch {
                                try {
                                    com.bolkisan.farmer.data.worker.SyncWorker.enqueue(context)
                                } catch (_: Exception) {}
                            }
                        }
                    }

                    override fun onLost(network: Network) {
                        _isOnline.value = isNetworkAvailable(context)
                    }

                    override fun onCapabilitiesChanged(
                        network: Network,
                        networkCapabilities: NetworkCapabilities
                    ) {
                        val isAirplaneMode = android.provider.Settings.Global.getInt(
                            context.contentResolver,
                            android.provider.Settings.Global.AIRPLANE_MODE_ON,
                            0
                        ) != 0

                        if (isAirplaneMode) {
                            _isOnline.value = false
                            return
                        }

                        val hasInternet = networkCapabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                        val isValidated = networkCapabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
                        val connected = hasInternet && isValidated
                        val wasOnline = _isOnline.value
                        _isOnline.value = connected
                        if (connected && !wasOnline) {
                            CoroutineScope(Dispatchers.IO).launch {
                                try {
                                    com.bolkisan.farmer.data.worker.SyncWorker.enqueue(context)
                                } catch (_: Exception) {}
                            }
                        }
                    }
                }
            )
        } catch (e: Exception) {
            android.util.Log.w("NetworkObserver", "registerNetworkCallback failed: ${e.message}")
        }
    }

    companion object {
        fun isNetworkAvailable(context: Context): Boolean {
            val isAirplaneMode = android.provider.Settings.Global.getInt(
                context.contentResolver,
                android.provider.Settings.Global.AIRPLANE_MODE_ON,
                0
            ) != 0
            if (isAirplaneMode) return false

            val cm = context.getSystemService(Context.CONNECTIVITY_SERVICE) as? ConnectivityManager
                ?: return false
            val activeNetwork = cm.activeNetwork ?: return false
            val capabilities = cm.getNetworkCapabilities(activeNetwork) ?: return false
            val hasInternet = capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            val isValidated = capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
            return hasInternet && isValidated
        }
    }
}
