/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.content.Context
import android.util.Log
import org.json.JSONObject
import org.kde.kdeconnect.helpers.security.SslHelper
import java.io.DataInputStream
import java.io.DataOutputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLSocket
import kotlin.concurrent.thread

private const val TAG = "EltobGamepad"
private const val PORT = 1762

/**
 * Uma conexão com o PC (remote/link-gamepad): manda o estado inteiro do controle a cada mudança e
 * uma vez por segundo, para o PC soltar os botões se o celular sumir. Avisos fora da thread da tela.
 */
class GamepadLink(
    private val context: Context,
    private val deviceId: String,
    private val address: InetAddress,
    private val ready: () -> Unit,
    private val lost: (String) -> Unit,
) {
    @Volatile private var closed = false
    @Volatile private var state = "{\"b\":0}".toByteArray()
    private var socket: SSLSocket? = null
    private var output: DataOutputStream? = null
    private val sender = Executors.newSingleThreadScheduledExecutor()

    init {
        thread(name = "eltob-gamepad") { run() }
    }

    fun send(next: JSONObject) {
        if (closed) return
        state = next.toString().toByteArray()
        sender.execute(::write)
    }

    private fun write() {
        try {
            output?.apply {
                val bytes = state
                writeByte('I'.code)
                writeInt(bytes.size)
                write(bytes)
                flush()
            }
        } catch (e: Exception) {
            Log.i(TAG, "envio", e)
        }
    }

    fun close() {
        closed = true
        sender.shutdown()
        // fechar um TLS escreve na rede: fora da thread da tela
        thread { runCatching { socket?.close() } }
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
            secure.soTimeout = 10_000
            output = DataOutputStream(secure.outputStream.buffered())
            val input = DataInputStream(secure.inputStream.buffered())
            sender.scheduleWithFixedDelay(::write, 1, 1, TimeUnit.SECONDS)
            while (!closed) {
                val kind = input.readByte().toInt().toChar()
                val size = input.readInt()
                require(size in 0..4096) { "mensagem de $size bytes" }
                val payload = ByteArray(size)
                input.readFully(payload)
                when (kind) {
                    'C' -> ready()
                    'E' -> message = JSONObject(String(payload)).getString("text")
                }
            }
        } catch (e: Exception) {
            Log.i(TAG, "conexão encerrada", e)
            if (output == null) message = "Não consegui conectar. No PC, ligue o «Controle de jogo»."
        } finally {
            runCatching { socket?.close() }
            if (!closed) lost(message)
        }
    }
}
