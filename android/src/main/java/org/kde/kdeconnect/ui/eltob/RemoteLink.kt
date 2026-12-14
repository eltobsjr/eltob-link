/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.content.Context
import android.media.MediaCodec
import android.media.MediaFormat
import android.os.Build
import android.util.Log
import android.view.Surface
import org.json.JSONObject
import org.kde.kdeconnect.helpers.security.SslHelper
import java.io.DataInputStream
import java.io.DataOutputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.util.concurrent.Executors
import javax.net.ssl.SSLSocket
import kotlin.concurrent.thread

private const val TAG = "EltobRemote"
private const val PORT = 1764
private const val MAX_MESSAGE = 16 * 1024 * 1024

/**
 * Uma conexão com o PC (remote/link-remote): recebe o vídeo, envia mouse e teclado.
 * Usa o certificado do pareamento nos dois sentidos. Os avisos chegam fora da thread da tela.
 */
class RemoteLink(
    private val context: Context,
    private val deviceId: String,
    private val address: InetAddress,
    private val surface: Surface,
    private val listener: Listener,
) {
    interface Listener {
        /** `monitors`: (nome do conector, nome curto); `monitor`: o que está na imagem, ou "all". */
        fun onConfig(width: Int, height: Int, monitor: String, monitors: List<Pair<String, String>>)
        fun onClosed(message: String)
    }

    @Volatile private var closed = false
    private var socket: SSLSocket? = null
    private var output: DataOutputStream? = null
    private var decoder: MediaCodec? = null
    private var drain: Thread? = null
    private var player: RemoteSound? = null
    @Volatile private var soundOn = false
    private val sender = Executors.newSingleThreadExecutor()
    private val reader = thread(name = "eltob-remote") { run() }

    fun send(event: JSONObject) {
        if (closed) return
        val bytes = event.toString().toByteArray()
        sender.execute {
            try {
                output?.apply {
                    writeByte('I'.code)
                    writeInt(bytes.size)
                    write(bytes)
                    flush()
                }
            } catch (e: Exception) {
                Log.w(TAG, "envio", e)
            }
        }
    }

    /** Pede (ou dispensa) o som do PC. */
    fun sound(on: Boolean) {
        soundOn = on
        send(JSONObject().put("t", "audio").put("on", on))
    }

    fun close() {
        closed = true
        sender.shutdown()
        // fechar um TLS escreve na rede: fora da thread da tela
        thread { runCatching { socket?.close() } }
        reader.join(1000)
    }

    private fun run() {
        var message = "A conexão com o PC caiu."
        try {
            val plain = Socket()
            plain.connect(InetSocketAddress(address, PORT), 5000)
            plain.tcpNoDelay = true
            val secure = SslHelper.convertToSslSocket(context, plain, deviceId, true, true)
            socket = secure
            secure.startHandshake()
            secure.soTimeout = 15_000      // o PC manda quadros mesmo com a tela parada
            output = DataOutputStream(secure.outputStream.buffered())
            val input = DataInputStream(secure.inputStream.buffered(64 * 1024))
            while (!closed) {
                val kind = input.readByte().toInt().toChar()
                val size = input.readInt()
                require(size in 0..MAX_MESSAGE) { "mensagem de $size bytes" }
                val payload = ByteArray(size)
                input.readFully(payload)
                when (kind) {
                    'C' -> configure(JSONObject(String(payload)))
                    'V' -> decode(payload)
                    'A' -> play(payload)
                    'E' -> message = JSONObject(String(payload)).getString("text")
                }
            }
        } catch (e: Exception) {
            Log.i(TAG, "conexão encerrada", e)
            if (output == null) message = "Não consegui abrir a tela. No PC, ligue o «Acesso pelo celular»."
        } finally {
            release()
            player?.release()
            player = null
            runCatching { socket?.close() }
            if (!closed) listener.onClosed(message)
        }
    }

    private fun configure(config: JSONObject) {
        release()
        val width = config.getInt("width")
        val height = config.getInt("height")
        val format = MediaFormat.createVideoFormat(MediaFormat.MIMETYPE_VIDEO_AVC, width, height)
        format.setInteger(MediaFormat.KEY_PRIORITY, 0)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) format.setInteger(MediaFormat.KEY_LOW_LATENCY, 1)
        val codec = MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_VIDEO_AVC)
        codec.configure(format, surface, null, 0)
        codec.start()
        decoder = codec
        drain = thread(name = "eltob-remote-video") {
            val info = MediaCodec.BufferInfo()
            try {
                while (decoder === codec) {
                    val index = codec.dequeueOutputBuffer(info, 10_000)
                    if (index >= 0) codec.releaseOutputBuffer(index, true)
                }
            } catch (e: IllegalStateException) {
                Log.i(TAG, "decodificador encerrado", e)
            }
        }
        val names = config.getJSONArray("monitors")
        val screens = List(names.length()) { names.getJSONObject(it).run { getString("name") to getString("label") } }
        listener.onConfig(width, height, config.getString("monitor"), screens)
    }

    /** payload[0] = quadro-chave; o resto é um quadro H.264 inteiro. */
    private fun decode(payload: ByteArray) {
        val codec = decoder ?: return
        var index = -1
        while (index < 0 && !closed) index = codec.dequeueInputBuffer(10_000)
        if (index < 0) return
        val buffer = codec.getInputBuffer(index) ?: return
        buffer.clear()
        buffer.put(payload, 1, payload.size - 1)
        codec.queueInputBuffer(index, 0, payload.size - 1, System.nanoTime() / 1000, 0)
    }

    /** Um pacote Opus. Se o som falhar, a tela continua. */
    private fun play(packet: ByteArray) {
        if (!soundOn) return
        try {
            (player ?: RemoteSound().also { player = it }).play(packet)
        } catch (e: Exception) {
            Log.w(TAG, "som", e)
            soundOn = false
        }
    }

    private fun release() {
        val codec = decoder ?: return
        decoder = null
        drain?.join(500)
        runCatching { codec.stop() }
        codec.release()
    }
}
