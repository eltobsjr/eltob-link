/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.content.Context
import android.util.Log
import org.json.JSONObject
import org.kde.kdeconnect.KdeConnect
import org.kde.kdeconnect.helpers.security.SslHelper
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.IOException
import java.net.InetSocketAddress
import java.net.Socket
import java.util.concurrent.Executors
import javax.net.ssl.SSLSocket
import kotlin.concurrent.thread

private const val TAG = "EltobTerminal"
private const val PORT = 1763
private const val MAX_MESSAGE = 1024 * 1024
private const val CHUNK = 16 * 1024
private const val UNREACHABLE = "Não consegui falar com o PC. Na janela do Eltob Link, ligue «Terminal pelo celular»."

/** Conexão TLS com o remote/link-terminal, com o certificado do pareamento nos dois sentidos. */
private class Wire(context: Context, deviceId: String) {
    val socket: SSLSocket
    val input: DataInputStream
    private val output: DataOutputStream

    init {
        val address = KdeConnect.getInstance().getDevice(deviceId)?.address()
            ?: throw IOException("sem endereço do PC")
        val plain = Socket()
        plain.connect(InetSocketAddress(address, PORT), 5000)
        plain.tcpNoDelay = true
        socket = SslHelper.convertToSslSocket(context, plain, deviceId, true, true)
        socket.startHandshake()
        socket.soTimeout = 75_000        // o PC dá sinal de vida a cada 30 s
        input = DataInputStream(socket.inputStream.buffered())
        output = DataOutputStream(socket.outputStream.buffered())
    }

    fun write(kind: Char, data: ByteArray, offset: Int = 0, count: Int = data.size) {
        output.writeByte(kind.code)
        output.writeInt(count)
        output.write(data, offset, count)
        output.flush()
    }

    fun request(body: JSONObject) = write('I', body.toString().toByteArray())

    fun read(): Pair<Char, ByteArray> {
        val kind = input.readByte().toInt().toChar()
        val size = input.readInt()
        require(size in 0..MAX_MESSAGE) { "mensagem de $size bytes" }
        return kind to ByteArray(size).also(input::readFully)
    }
}

/** Um pedido curto: listar, criar ou encerrar. Bloqueia; chame fora da thread da tela. */
fun terminalRequest(context: Context, deviceId: String, body: JSONObject): Result<JSONObject> = runCatching {
    val wire = try {
        Wire(context, deviceId)
    } catch (e: Exception) {
        Log.i(TAG, "conexão", e)
        throw IOException(UNREACHABLE)
    }
    wire.socket.use {
        wire.request(body)
        val (kind, payload) = wire.read()
        val answer = JSONObject(String(payload))
        if (kind == 'E') throw IOException(answer.getString("text"))
        answer
    }
}

/** Uma sessão aberta: entrega a saída e manda as teclas. Os avisos chegam fora da thread da tela. */
class TerminalAttach(
    private val context: Context,
    private val deviceId: String,
    private val name: String,
    private val cols: Int,
    private val rows: Int,
    private val onData: (ByteArray) -> Unit,
    private val onClosed: (String) -> Unit,
) {
    @Volatile private var closed = false
    @Volatile private var wire: Wire? = null
    private val sender = Executors.newSingleThreadExecutor()
    private val reader = thread(name = "eltob-terminal") { run() }

    // o que for enviado antes de a conexão abrir espera o pedido de entrada terminar
    private val ready = java.util.concurrent.CountDownLatch(1)

    private fun post(block: (Wire) -> Unit) {
        if (closed) return
        sender.execute {
            try {
                ready.await()
                wire?.let(block)
            } catch (e: Exception) {
                Log.w(TAG, "envio", e)
            }
        }
    }

    fun send(data: ByteArray) = post { wire ->
        for (start in data.indices step CHUNK) wire.write('D', data, start, minOf(CHUNK, data.size - start))
    }

    fun resize(cols: Int, rows: Int) = post {
        it.request(JSONObject().put("t", "resize").put("cols", cols).put("rows", rows))
    }

    fun close() {
        closed = true
        ready.countDown()
        sender.shutdown()
        thread { runCatching { wire?.socket?.close() } }
    }

    private fun run() {
        var message = "A conexão com o PC caiu."
        try {
            val open = Wire(context, deviceId)
            wire = open
            open.request(JSONObject().put("t", "attach").put("name", name).put("cols", cols).put("rows", rows))
            ready.countDown()
            while (!closed) {
                val (kind, payload) = open.read()
                when (kind) {
                    'D' -> onData(payload)
                    'E' -> {
                        message = JSONObject(String(payload)).getString("text")
                        break
                    }
                    'C' -> if (JSONObject(String(payload)).optBoolean("closed")) {
                        message = "A sessão terminou."
                        break
                    }
                }
            }
        } catch (e: Exception) {
            Log.i(TAG, "conexão encerrada", e)
            if (wire == null) message = UNREACHABLE
        } finally {
            ready.countDown()
            runCatching { wire?.socket?.close() }
            if (!closed) onClosed(message)
        }
    }
}
