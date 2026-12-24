package fr.borismallach.conversations.data.network

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class NetworkMonitor(
    context: Context,
    private val onNetworkBecameAvailable: () -> Unit,
    private val onConnectivityChanged: (Boolean) -> Unit,
) {
    private val cm = context.applicationContext.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager

    private val _isOnline = MutableStateFlow(checkCurrentlyValidated())
    val isOnline: StateFlow<Boolean> = _isOnline.asStateFlow()

    @Volatile
    private var registered = false

    @Volatile
    private var lastValidatedNetwork: Network? = cm.activeNetwork

    private val callback = object : ConnectivityManager.NetworkCallback() {
        override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
            val validated = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
                caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
            if (!validated) return

            val wasOnline = _isOnline.value
            val switchedNetwork = lastValidatedNetwork != null && lastValidatedNetwork != network
            lastValidatedNetwork = network
            if (!wasOnline) {
                _isOnline.value = true
                onConnectivityChanged(true)
            }
            if (!wasOnline || switchedNetwork) {
                onNetworkBecameAvailable()
            }
        }

        override fun onLost(network: Network) {
            val stillOnline = checkCurrentlyValidated()
            if (_isOnline.value != stillOnline) {
                _isOnline.value = stillOnline
                onConnectivityChanged(stillOnline)
            }
            if (!stillOnline) {
                lastValidatedNetwork = null
            }
        }

        override fun onUnavailable() {
            if (_isOnline.value) {
                _isOnline.value = false
                onConnectivityChanged(false)
            }
            lastValidatedNetwork = null
        }
    }

    fun start() {
        if (registered) return
        val current = checkCurrentlyValidated()
        _isOnline.value = current
        onConnectivityChanged(current)
        val request = NetworkRequest.Builder()
            .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
            .build()
        runCatching {
            cm.registerNetworkCallback(request, callback)
            registered = true
        }
    }

    fun stop() {
        if (!registered) return
        registered = false
        runCatching { cm.unregisterNetworkCallback(callback) }
    }

    private fun checkCurrentlyValidated(): Boolean {
        val active = cm.activeNetwork ?: return false
        val caps = cm.getNetworkCapabilities(active) ?: return false
        return caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
            caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
    }
}
