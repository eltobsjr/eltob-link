/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.Manifest
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.os.Build
import android.provider.Settings
import android.util.Log
import androidx.core.content.edit

/**
 * Religa a Depuração por Wi-Fi quando um Wi-Fi aparece. A permissão é dada uma vez pelo PC:
 * adb shell pm grant io.github.eltobsjr.link.phone android.permission.WRITE_SECURE_SETTINGS
 */
object Wireless {
    /** Chave usada pelo próprio Android; não é pública na API. */
    private const val SETTING = "adb_wifi_enabled"

    fun allowed(c: Context) = Build.VERSION.SDK_INT >= Build.VERSION_CODES.R &&
        c.checkSelfPermission(Manifest.permission.WRITE_SECURE_SETTINGS) == PackageManager.PERMISSION_GRANTED

    private fun prefs(c: Context) = c.getSharedPreferences("eltob", Context.MODE_PRIVATE)

    fun watching(c: Context) = prefs(c).getBoolean("watch", true)

    fun setWatching(c: Context, on: Boolean) {
        prefs(c).edit { putBoolean("watch", on) }
        watch(c)
        if (on) enable(c)
    }

    private fun onWifi(c: Context): Boolean {
        val manager = c.getSystemService(ConnectivityManager::class.java)
        @Suppress("DEPRECATION")
        return manager.allNetworks.any {
            manager.getNetworkCapabilities(it)?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true
        }
    }

    fun enable(c: Context) {
        if (!watching(c) || !allowed(c) || !onWifi(c)) return
        try {
            // numa rede nova o Android pergunta antes e mantém desligado até a resposta
            Settings.Global.putInt(c.contentResolver, SETTING, 1)
        } catch (e: SecurityException) {
            Log.w("EltobWireless", "sem permissão para ligar a depuração", e)
        }
    }

    /** O pedido sobrevive ao processo, mas não ao reinício: o BootReceiver o refaz. */
    fun watch(c: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return
        val manager = c.getSystemService(ConnectivityManager::class.java)
        val target = PendingIntent.getBroadcast(
            c, 0, Intent(c, NetworkReceiver::class.java),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE,
        )
        try {
            manager.unregisterNetworkCallback(target)
        } catch (_: IllegalArgumentException) {
            // ainda não havia registro
        }
        if (watching(c) && allowed(c)) {
            manager.registerNetworkCallback(
                NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build(), target,
            )
        }
    }

    class NetworkReceiver : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) = enable(context)
    }

    class BootReceiver : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action != Intent.ACTION_BOOT_COMPLETED && intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
            watch(context)
            enable(context)
        }
    }
}
