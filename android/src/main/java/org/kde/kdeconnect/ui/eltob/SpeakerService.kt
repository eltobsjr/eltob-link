/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import org.kde.kdeconnect.helpers.NotificationHelper
import org.kde.kdeconnect_tp.R

/** O que a tela mostra: `on` = ligado; `route` só enquanto toca; `text` = aviso ou erro. */
data class SpeakerStatus(val on: Boolean = false, val route: Route? = null, val delay: Int? = null, val text: String = "")

/** O celular como caixa de som do PC: continua com a tela apagada e com outro app aberto. */
class SpeakerService : Service() {
    private val main = Handler(Looper.getMainLooper())
    private var link: SpeakerLink? = null
    private var wifi: WifiManager.WifiLock? = null
    private var awake: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val deviceId = intent?.getStringExtra(DEVICE)
        // sempre: quem foi iniciado como serviço em primeiro plano precisa se mostrar
        ServiceCompat.startForeground(
            this, NOTIFICATION, notification("Conectando…", deviceId),
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK else 0,
        )
        if (intent?.action == STOP || deviceId == null) {
            finish("")
            return START_NOT_STICKY
        }
        link?.close()
        hold()
        status = SpeakerStatus(on = true, text = "Conectando…")
        var mine: SpeakerLink? = null
        fun own(action: () -> Unit) = main.post { if (link != null && link === mine) action() }
        mine = SpeakerLink(
            applicationContext, deviceId, SpeakerLink.route(this),
            playing = { route, delay ->
                own {
                    if (status.route != route) notify("Tocando por ${route.label}", deviceId)
                    status = SpeakerStatus(on = true, route = route, delay = delay)
                }
            },
            waiting = { text ->
                own {
                    if (status.route != null) notify(text, deviceId)
                    status = SpeakerStatus(on = true, text = text)
                }
            },
            ended = { text -> own { finish(text) } },
        )
        link = mine
        return START_NOT_STICKY
    }

    /** Sem isto o Wi-Fi cochila entre um pacote e outro, e o som falha com a tela apagada. */
    private fun hold() {
        if (awake != null) return
        @Suppress("DEPRECATION")
        val mode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) WifiManager.WIFI_MODE_FULL_LOW_LATENCY else WifiManager.WIFI_MODE_FULL_HIGH_PERF
        wifi = applicationContext.getSystemService(WifiManager::class.java)?.createWifiLock(mode, "eltob:speaker")?.apply { acquire() }
        awake = getSystemService(PowerManager::class.java)?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "eltob:speaker")?.apply { acquire() }
    }

    private fun notify(text: String, deviceId: String) {
        val manager = getSystemService(android.app.NotificationManager::class.java)
        manager?.notify(NOTIFICATION, notification(text, deviceId))
    }

    private fun notification(text: String, deviceId: String?) =
        NotificationCompat.Builder(this, NotificationHelper.Channels.MEDIA_CONTROL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Caixa de som do PC")
            .setContentText(text)
            .setOngoing(true)
            .setShowWhen(false)
            .setSilent(true)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .apply {
                deviceId?.let {
                    setContentIntent(PendingIntent.getActivity(this@SpeakerService, 0, SpeakerActivity.intent(this@SpeakerService, it), IMMUTABLE))
                }
            }
            .addAction(0, "Parar", PendingIntent.getService(this, 1, Intent(this, SpeakerService::class.java).setAction(STOP), IMMUTABLE))
            .build()

    private fun finish(text: String) {
        link?.close()
        link = null
        status = SpeakerStatus(text = text)
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        link?.close()
        link = null
        if (status.on) status = SpeakerStatus()
        wifi?.takeIf { it.isHeld }?.release()
        awake?.takeIf { it.isHeld }?.release()
        super.onDestroy()
    }

    companion object {
        private const val DEVICE = "deviceId"
        private const val STOP = "org.kde.kdeconnect.ui.eltob.SPEAKER_STOP"
        private const val NOTIFICATION = 1761
        private const val IMMUTABLE = PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE

        /** Só muda na thread da tela. */
        var status by mutableStateOf(SpeakerStatus())
            private set

        fun start(context: Context, deviceId: String) =
            ContextCompat.startForegroundService(context, Intent(context, SpeakerService::class.java).putExtra(DEVICE, deviceId))

        fun stop(context: Context) {
            context.stopService(Intent(context, SpeakerService::class.java))
        }
    }
}
