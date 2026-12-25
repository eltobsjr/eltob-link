/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Process
import android.os.SystemClock
import android.util.Log
import androidx.core.content.edit
import org.json.JSONObject
import org.kde.kdeconnect.KdeConnect
import org.kde.kdeconnect.helpers.security.SslHelper
import java.io.Closeable
import java.io.DataInputStream
import java.io.DataOutputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.nio.ByteBuffer
import java.util.UUID
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread

private const val TAG = "EltobSpeaker"
private const val PORT = 1761
private const val MAX_MESSAGE = 1 shl 20
private const val PREFS = "eltob"

/** Por onde o som passa, na ordem em que se tenta: `floor` é a menor folga, em ms. */
enum class Route(val key: String, val label: String, val floor: Int) {
    USB("usb", "USB", 4),
    WIFI("wifi", "Wi-Fi", 8),
    BLUETOOTH("bluetooth", "Bluetooth", 30),
}

/** O PC recusou ou parou: não adianta tentar de novo. */
private class Refused(message: String) : Exception(message)

/** Uma conexão com o PC (remote/link-speaker), já com o pedido feito. */
private class SpeakerWire(val route: Route, private val socket: Closeable, val input: DataInputStream, private val output: DataOutputStream) : Closeable {
    @Synchronized
    fun send(kind: Char, payload: ByteArray) {
        output.writeByte(kind.code)
        output.writeInt(payload.size)
        output.write(payload)
        output.flush()
    }

    fun read(): Pair<Char, ByteArray> {
        val kind = input.readByte().toInt().toChar()
        val size = input.readInt()
        require(size in 0..MAX_MESSAGE) { "mensagem de $size bytes" }
        val payload = ByteArray(size)
        input.readFully(payload)
        if (kind == 'E') throw Refused(JSONObject(String(payload)).getString("text"))
        return kind to payload
    }

    override fun close() {
        runCatching { socket.close() }
    }
}

/** Abre a conexão pelo melhor caminho disponível e guarda o que o Bluetooth vai precisar depois. */
private class Dialer(private val context: Context, private val deviceId: String) {
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    @Volatile var opening: Closeable? = null

    fun open(want: String, only: Route?): SpeakerWire {
        var refused: Refused? = null
        for (route in only?.let(::listOf) ?: Route.entries) {
            try {
                val wire = when (route) {
                    Route.USB -> network(route, InetAddress.getByAddress(byteArrayOf(127, 0, 0, 1)), 400)
                    Route.WIFI -> KdeConnect.getInstance().getDevice(deviceId)?.address()?.let { network(route, it, 3000) }
                    Route.BLUETOOTH -> bluetooth()
                } ?: continue
                try {
                    val hello = JSONObject().put("want", want).put("link", route.key)
                    if (route == Route.BLUETOOTH) hello.put("token", prefs.getString("speaker-token-$deviceId", ""))
                    wire.send('H', hello.toString().toByteArray())
                    val (kind, payload) = wire.read()
                    require(kind == 'C') { "resposta $kind" }
                    remember(JSONObject(String(payload)))
                    return wire
                } catch (e: Exception) {
                    wire.close()
                    throw e
                }
            } catch (e: Refused) {
                refused = e
            } catch (e: Exception) {
                Log.i(TAG, "sem ${route.label}", e)
            }
        }
        throw refused ?: java.io.IOException("nenhum caminho")
    }

    private fun remember(config: JSONObject) {
        if (!config.has("token")) return
        prefs.edit {
            putString("speaker-token-$deviceId", config.getString("token"))
            config.optString("bluetooth").takeIf { it.isNotEmpty() }?.let { putString("speaker-bt-$deviceId", it) }
            putString("speaker-uuid-$deviceId", config.getString("uuid"))
        }
    }

    private fun network(route: Route, address: InetAddress, timeout: Int): SpeakerWire {
        val plain = Socket()
        opening = plain
        try {
            plain.connect(InetSocketAddress(address, PORT), timeout)
            plain.tcpNoDelay = true
            val secure = SslHelper.convertToSslSocket(context, plain, deviceId, true, true)
            secure.startHandshake()
            secure.soTimeout = 4000          // há um ping por segundo; o PC segura a saída por mais 5 s
            return SpeakerWire(route, secure, DataInputStream(secure.inputStream.buffered()), DataOutputStream(secure.outputStream.buffered()))
        } catch (e: Exception) {
            plain.close()
            throw e
        }
    }

    @SuppressLint("MissingPermission")        // conferida em canUseBluetooth
    private fun bluetooth(): SpeakerWire? {
        val address = prefs.getString("speaker-bt-$deviceId", null) ?: return null
        val uuid = prefs.getString("speaker-uuid-$deviceId", null) ?: return null
        val adapter = context.getSystemService(BluetoothManager::class.java)?.adapter ?: return null
        if (!canUseBluetooth(context) || !adapter.isEnabled) return null
        val device = adapter.getRemoteDevice(address)
        if (device !in adapter.bondedDevices) return null
        val socket = device.createRfcommSocketToServiceRecord(UUID.fromString(uuid))
        opening = socket
        try {
            socket.connect()
            return SpeakerWire(Route.BLUETOOTH, socket, DataInputStream(socket.inputStream.buffered()), DataOutputStream(socket.outputStream.buffered()))
        } catch (e: Exception) {
            socket.close()
            throw e
        }
    }

    companion object {
        fun canUseBluetooth(context: Context) = Build.VERSION.SDK_INT < Build.VERSION_CODES.S ||
            context.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED
    }
}

private fun missing(only: Route?) = when (only) {
    Route.USB -> "Sem conexão por USB. Ligue o cabo e a Depuração USB; no PC, ligue a «Caixa de som»."
    Route.BLUETOOTH -> "Sem Bluetooth com o PC. Ligue nos dois aparelhos; na primeira vez, conecte antes pelo Wi-Fi."
    else -> "Não consegui conectar. No PC, ligue a «Caixa de som»."
}

/** Toca o som do PC até `close`. Se a conexão cair, tenta de novo sozinho. Avisos fora da thread da tela. */
class SpeakerLink(
    context: Context,
    deviceId: String,
    private val only: Route?,
    private val playing: (Route, Int?) -> Unit,
    private val waiting: (String) -> Unit,
    private val ended: (String) -> Unit,
) {
    private val dialer = Dialer(context, deviceId)
    @Volatile private var closed = false
    @Volatile private var wire: SpeakerWire? = null
    private val worker = thread(name = "eltob-speaker") { run() }

    fun close() {
        closed = true
        // despedir-se e fechar escrevem na rede: fora da thread da tela
        thread {
            runCatching { wire?.send('B', ByteArray(0)) }
            wire?.close()
            runCatching { dialer.opening?.close() }
            worker.interrupt()
        }
    }

    private fun run() {
        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_AUDIO)
        var lostAt = SystemClock.elapsedRealtime()
        var played = false
        while (!closed) {
            var connected = false
            try {
                val now = dialer.open("play", only)
                wire = now
                if (closed) break
                played = true
                connected = true
                listen(now)
            } catch (e: Refused) {
                // no meio de uma queda, a recusa de um caminho não impede outro de voltar
                if (connected || !played) {
                    if (!closed) ended(e.message!!)
                    return
                }
            } catch (e: Exception) {
                Log.i(TAG, "conexão encerrada", e)
            } finally {
                wire?.let {
                    it.close()
                    lostAt = SystemClock.elapsedRealtime()
                }
                wire = null
            }
            if (closed) return
            // nunca tocou: diz logo o motivo. Já tocava: insiste por dois minutos
            if (!played || SystemClock.elapsedRealtime() - lostAt > 120_000) return ended(missing(only))
            waiting("A conexão caiu. Tentando de novo…")
            try {
                Thread.sleep(1000)
            } catch (_: InterruptedException) {
                return
            }
        }
        wire?.close()
    }

    private fun listen(wire: SpeakerWire) {
        val sound = SpeakerSound(wire.route.floor)
        val timer: ScheduledExecutorService = Executors.newSingleThreadScheduledExecutor()
        var trip = 0L
        try {
            playing(wire.route, null)
            timer.scheduleWithFixedDelay({
                val sent = ByteBuffer.allocate(8).putLong(SystemClock.elapsedRealtimeNanos()).array()
                // sem resposta por alguns segundos, a leitura não volta: fecha para tentar de novo
                runCatching { wire.send('P', sent) }.onFailure { wire.close() }
            }, 0, 1, TimeUnit.SECONDS)
            while (!closed) {
                val (kind, payload) = wire.read()
                when (kind) {
                    'A' -> sound.pcm(payload)
                    'O' -> sound.opus(payload)
                    'P' -> {
                        val round = (SystemClock.elapsedRealtimeNanos() - ByteBuffer.wrap(payload).long) / 1_000_000
                        trip = if (trip == 0L) round else (trip * 3 + round) / 4
                        // metade da ida e volta, o bloco do PC e, no Bluetooth, o quadro do Opus
                        val extra = trip / 2 + 5 + if (wire.route == Route.BLUETOOTH) 10 else 0
                        val delay = sound.delay()?.plus(extra.toInt())
                        playing(wire.route, delay)
                        if (delay != null) wire.send('S', JSONObject().put("ms", delay).toString().toByteArray())
                    }
                }
            }
        } finally {
            timer.shutdownNow()
            sound.release()
        }
    }

    companion object {
        /** Pede ao PC que toque (ou pare de tocar) o som deste celular. `done` recebe o erro, ou null. */
        fun cast(context: Context, deviceId: String, on: Boolean, done: (String?) -> Unit) {
            thread(name = "eltob-cast") {
                done(
                    try {
                        Dialer(context, deviceId).open(if (on) "cast" else "uncast", null).close()
                        null
                    } catch (e: Refused) {
                        e.message
                    } catch (e: Exception) {
                        Log.i(TAG, "pedido", e)
                        missing(null)
                    },
                )
            }
        }

        fun canUseBluetooth(context: Context) = Dialer.canUseBluetooth(context)

        fun route(context: Context): Route? = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString("speaker-route", null)?.let { key -> Route.entries.firstOrNull { it.key == key } }

        fun setRoute(context: Context, route: Route?) =
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit { putString("speaker-route", route?.key) }
    }
}
