/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.app.KeyguardManager
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Typeface
import android.hardware.biometrics.BiometricManager
import android.hardware.biometrics.BiometricPrompt
import android.os.Build
import android.os.Bundle
import android.os.CancellationSignal
import android.os.SystemClock
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.inputmethod.InputMethodManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.view.WindowCompat
import com.termux.terminal.TerminalColors
import com.termux.terminal.TerminalSession
import com.termux.terminal.TerminalSessionClient
import com.termux.view.TerminalView
import com.termux.view.TerminalViewClient
import org.json.JSONObject
import org.kde.kdeconnect.ui.compose.Eltob
import org.kde.kdeconnect.ui.compose.KdeTheme
import org.kde.kdeconnect_tp.R
import java.util.Properties
import kotlin.concurrent.thread

private const val DEVICE = "deviceId"
private const val RELOCK_AFTER = 60_000L

private data class Session(val name: String, val command: String, val path: String, val running: Boolean, val idle: Int, val attached: Boolean)

private fun ago(seconds: Int) = when {
    seconds < 60 -> "agora"
    seconds < 3600 -> "há ${seconds / 60} min"
    seconds < 86400 -> "há ${seconds / 3600} h"
    else -> "há ${seconds / 86400} d"
}

/** As cores do terminal são as do padrão (Catppuccin Macchiato). */
private fun paintTerminal() {
    val colors = Properties()
    colors["background"] = "#181926"
    colors["foreground"] = "#cad3f5"
    colors["cursor"] = "#f4dbd6"
    listOf(
        "#494d64", "#ed8796", "#a6da95", "#eed49f", "#8aadf4", "#f5bde6", "#8bd5ca", "#b8c0e0",
        "#5b6078", "#ed8796", "#a6da95", "#eed49f", "#8aadf4", "#f5bde6", "#8bd5ca", "#a5adcb",
    ).forEachIndexed { index, value -> colors["color$index"] = value }
    TerminalColors.COLOR_SCHEME.updateWith(colors)
}

/**
 * Os terminais do PC: digital ou PIN, a lista de sessões do tmux e o terminal.
 * Fechar não encerra nada no PC.
 */
class TerminalActivity : ComponentActivity(), TerminalSessionClient, TerminalViewClient {
    private val deviceId by lazy { intent.getStringExtra(DEVICE)!! }
    private val prefs by lazy { getSharedPreferences("eltob", MODE_PRIVATE) }

    private var unlocked by mutableStateOf(false)
    private var asking = false
    private var leftAt = 0L
    private var sessions by mutableStateOf(emptyList<Session>())
    private var current by mutableStateOf<String?>(null)
    private var message by mutableStateOf("")
    private var lost by mutableStateOf("")
    private var killing by mutableStateOf<String?>(null)
    private var ctrl by mutableStateOf(false)
    private var alt by mutableStateOf(false)

    private var view: TerminalView? = null
    private var session: TerminalSession? = null
    private var attach: TerminalAttach? = null
    private var fontSize = 0

    private val credential = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        answered(it.resultCode == RESULT_OK)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        fontSize = prefs.getInt("terminal_font", (12 * resources.displayMetrics.scaledDensity).toInt())
        paintTerminal()
        setContent {
            KdeTheme(this) {
                Surface(Modifier.fillMaxSize()) {
                    Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().imePadding()) {
                        when {
                            !unlocked -> Locked()
                            current == null -> Sessions()
                            else -> Terminal()
                        }
                    }
                    killing?.let { name -> ConfirmKill(name) }
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        if (unlocked && SystemClock.elapsedRealtime() - leftAt > RELOCK_AFTER) {
            unlocked = false
            view = null
        }
        if (!unlocked) ask() else resumeWork()
    }

    override fun onStop() {
        super.onStop()
        if (unlocked) leftAt = SystemClock.elapsedRealtime()
        detach()
    }

    // ---- digital ou PIN

    @Suppress("DEPRECATION")
    private fun ask() {
        if (asking) return
        val guard = getSystemService(KeyguardManager::class.java)
        if (!guard.isDeviceSecure) {
            message = "Ponha um bloqueio de tela no celular (digital ou PIN) para usar o terminal."
            return
        }
        asking = true
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            BiometricPrompt.Builder(this)
                .setTitle("Abrir o terminal do PC")
                .setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_WEAK or BiometricManager.Authenticators.DEVICE_CREDENTIAL)
                .build()
                .authenticate(CancellationSignal(), mainExecutor, object : BiometricPrompt.AuthenticationCallback() {
                    override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult?) = answered(true)
                    override fun onAuthenticationError(code: Int, text: CharSequence?) = answered(false)
                })
        } else {
            credential.launch(guard.createConfirmDeviceCredentialIntent("Abrir o terminal do PC", null))
        }
    }

    private fun answered(ok: Boolean) {
        asking = false
        if (!ok) return
        unlocked = true
        message = ""
        leftAt = SystemClock.elapsedRealtime()
        resumeWork()
    }

    // ---- sessões

    private fun resumeWork() {
        if (current == null) refresh() else connect()
    }

    private fun request(body: JSONObject, done: (JSONObject) -> Unit) {
        val context = applicationContext
        thread {
            val result = terminalRequest(context, deviceId, body)
            runOnUiThread {
                if (isDestroyed) return@runOnUiThread
                result.onSuccess { message = ""; done(it) }.onFailure { message = it.message ?: "Falhou" }
            }
        }
    }

    private fun load(answer: JSONObject) {
        val list = answer.getJSONArray("sessions")
        sessions = List(list.length()) {
            list.getJSONObject(it).run {
                Session(getString("name"), getString("command"), getString("path"), getBoolean("running"), getInt("idle"), getBoolean("attached"))
            }
        }
    }

    private fun refresh() {
        message = "Procurando as sessões…"
        request(JSONObject().put("t", "list"), ::load)
    }

    private fun create() = request(JSONObject().put("t", "new")) { answer ->
        open(answer.getString("created"))
        // para a sessão nova aparecer nas abas
        request(JSONObject().put("t", "list"), ::load)
    }

    private fun open(name: String) {
        if (name == current && attach != null) return
        detach()
        current = name
        connect()
    }

    private fun showList() {
        detach()
        current = null
        session = null
        view = null
        refresh()
    }

    // ---- conexão

    /** Uma tela em branco para a sessão atual; a conexão começa quando o tamanho é conhecido. */
    private fun connect() {
        val name = current ?: return
        detach()
        lost = ""
        val fresh = TerminalSession(object : TerminalSession.Transport {
            override fun resize(columns: Int, rows: Int) {
                // depois de uma queda, só «Conectar de novo» religa (abrir ou fechar o teclado não)
                attach?.resize(columns, rows) ?: run { if (lost.isEmpty()) attach = start(name, columns, rows) }
            }

            override fun send(data: ByteArray, offset: Int, count: Int) {
                attach?.send(data.copyOfRange(offset, offset + count))
            }
        }, 2000, this)
        session = fresh
        view?.let { it.attachSession(fresh) }
    }

    private fun start(name: String, columns: Int, rows: Int): TerminalAttach {
        val target = session
        return TerminalAttach(
            applicationContext, deviceId, name, columns, rows,
            onData = { data -> runOnUiThread { if (session === target) target?.feed(data) } },
            onClosed = { text ->
                runOnUiThread {
                    if (session === target) {
                        detach()
                        lost = text
                    }
                }
            },
        )
    }

    private fun detach() {
        attach?.close()
        attach = null
    }

    // ---- telas

    @Composable
    private fun Locked() {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Header(R.drawable.ic_eltob_terminal, "Terminal", "Terminais do PC")
            Text("O terminal dá controle total do PC, então pede a sua digital ou o PIN do celular.", fontSize = 13.sp, color = Eltob.Sub)
            if (message.isNotEmpty()) Text(message, fontSize = 13.sp, color = Eltob.Warn)
            EltobButton("Desbloquear", kind = Kind.Primary) { ask() }
        }
    }

    @Composable
    private fun Sessions() {
        EltobPage {
            Header(R.drawable.ic_eltob_terminal, "Sessões", "Terminais do PC")
            if (message.isNotEmpty()) Text(message, fontSize = 13.sp, color = Eltob.Warn)
            else if (sessions.isEmpty()) Text("Nenhuma sessão aberta.", fontSize = 13.sp, color = Eltob.Sub)
            sessions.forEach { item ->
                SectionCard(item.name, if (item.attached) "em uso" else "") {
                    Column(Modifier.fillMaxWidth().clickable { open(item.name) }) {
                        Text("${item.command} · ${item.path}", fontSize = 12.sp, fontFamily = FontFamily.Monospace)
                        Text(if (item.running) "rodando" else "parada ${ago(item.idle)}", fontSize = 12.sp, color = Eltob.Sub)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        EltobButton("Abrir", Modifier.weight(1f)) { open(item.name) }
                        EltobButton("Encerrar", Modifier.weight(1f), Kind.Danger) { killing = item.name }
                    }
                }
            }
            Text("Fechar o app não encerra nada. As sessões continuam no PC.", fontSize = 12.sp, color = Eltob.Sub)
            EltobButton("Nova sessão", kind = Kind.Primary) { create() }
            EltobButton("Atualizar") { refresh() }
        }
    }

    @Composable
    private fun ConfirmKill(name: String) {
        AlertDialog(
            onDismissRequest = { killing = null },
            title = { Text("Encerrar «$name»?") },
            text = { Text("O que estiver rodando nela no PC é interrompido.") },
            confirmButton = {
                TextButton({
                    killing = null
                    request(JSONObject().put("t", "kill").put("name", name), ::load)
                }) { Text("Encerrar", color = Eltob.Crit) }
            },
            dismissButton = { TextButton({ killing = null }) { Text("Cancelar") } },
        )
    }

    @Composable
    private fun androidx.compose.foundation.layout.ColumnScope.Terminal() {
        BackHandler { showList() }
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(8.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Chip("Sessões") { showList() }
            sessions.forEach { Chip(it.name, it.name == current) { open(it.name) } }
            Chip("+") { create() }
            Chip("Teclado") { keyboard() }
        }
        if (lost.isNotEmpty()) {
            Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(lost, fontSize = 13.sp, color = Eltob.Warn)
                EltobButton("Conectar de novo", kind = Kind.Primary) { connect() }
            }
        }
        Box(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 8.dp).background(Eltob.Crust, RoundedCornerShape(12.dp)).padding(6.dp)) {
            AndroidView(
                modifier = Modifier.fillMaxSize(),
                factory = { context ->
                    TerminalView(context, null).apply {
                        setTerminalViewClient(this@TerminalActivity)
                        setTextSize(fontSize)
                        setTypeface(Typeface.MONOSPACE)
                        isFocusable = true
                        isFocusableInTouchMode = true
                        keepScreenOn = true
                        view = this
                        session?.let { attachSession(it) }
                        requestFocus()
                    }
                },
            )
        }
        Column(Modifier.padding(8.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                Key("Esc") { press(KeyEvent.KEYCODE_ESCAPE) }
                Key("Tab") { press(KeyEvent.KEYCODE_TAB) }
                Key("Ctrl", ctrl) { ctrl = !ctrl }
                Key("Alt", alt) { alt = !alt }
                Key("↑") { press(KeyEvent.KEYCODE_DPAD_UP) }
                Key("Colar") { onPasteTextFromClipboard(session) }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                Key("|") { type('|') }
                Key("/") { type('/') }
                Key("-") { type('-') }
                Key("←") { press(KeyEvent.KEYCODE_DPAD_LEFT) }
                Key("↓") { press(KeyEvent.KEYCODE_DPAD_DOWN) }
                Key("→") { press(KeyEvent.KEYCODE_DPAD_RIGHT) }
            }
        }
    }

    @Composable
    private fun Chip(label: String, on: Boolean = false, onClick: () -> Unit) {
        Box(
            Modifier.height(44.dp).background(if (on) Eltob.Accent else Eltob.Surface0, RoundedCornerShape(12.dp))
                .clickable(onClick = onClick).padding(horizontal = 14.dp),
            contentAlignment = Alignment.Center,
        ) { Text(label, fontSize = 13.sp, fontWeight = FontWeight.Bold, color = if (on) Eltob.Crust else Eltob.Text) }
    }

    @Composable
    private fun androidx.compose.foundation.layout.RowScope.Key(label: String, on: Boolean = false, onClick: () -> Unit) {
        Box(
            Modifier.weight(1f).height(44.dp).background(if (on) Eltob.Accent else Eltob.Surface0, RoundedCornerShape(10.dp))
                .clickable(onClick = onClick),
            contentAlignment = Alignment.Center,
        ) { Text(label, fontSize = 12.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace, color = if (on) Eltob.Crust else Eltob.Text) }
    }

    // ---- teclas

    private fun press(code: Int) {
        val terminal = view ?: return
        if (terminal.currentSession?.emulator == null) return
        var mod = 0
        if (ctrl) mod = mod or com.termux.terminal.KeyHandler.KEYMOD_CTRL
        if (alt) mod = mod or com.termux.terminal.KeyHandler.KEYMOD_ALT
        terminal.handleKeyCode(code, mod)
        ctrl = false
        alt = false
    }

    private fun type(char: Char) {
        view?.inputCodePoint(char.code, false, false)
    }

    private fun keyboard() {
        val terminal = view ?: return
        terminal.requestFocus()
        getSystemService(InputMethodManager::class.java).showSoftInput(terminal, 0)
    }

    // ---- TerminalView

    override fun onScale(scale: Float): Float {
        if (scale in 0.9f..1.1f) return scale
        val density = resources.displayMetrics.scaledDensity
        fontSize = (fontSize + if (scale > 1f) 2 else -2).coerceIn((8 * density).toInt(), (24 * density).toInt())
        view?.setTextSize(fontSize)
        view?.setTypeface(Typeface.MONOSPACE)
        prefs.edit().putInt("terminal_font", fontSize).apply()
        return 1f
    }

    override fun onSingleTapUp(e: MotionEvent?) = keyboard()
    override fun shouldBackButtonBeMappedToEscape() = false
    override fun shouldEnforceCharBasedInput() = true
    override fun shouldUseCtrlSpaceWorkaround() = false
    override fun isTerminalViewSelected() = true
    override fun copyModeChanged(copyMode: Boolean) = Unit
    override fun onKeyDown(keyCode: Int, e: KeyEvent?, session: TerminalSession?) = false
    override fun onKeyUp(keyCode: Int, e: KeyEvent?) = false
    override fun onLongPress(event: MotionEvent?) = false
    override fun readControlKey() = ctrl
    override fun readAltKey() = alt
    override fun readShiftKey() = false
    override fun readFnKey() = false

    override fun onCodePoint(codePoint: Int, ctrlDown: Boolean, session: TerminalSession?): Boolean {
        // Ctrl e Alt da barra valem para uma tecla só; o valor desta já foi lido
        ctrl = false
        alt = false
        return false
    }

    override fun onEmulatorSet() = Unit

    // ---- TerminalSession

    override fun onTextChanged(changedSession: TerminalSession?) {
        view?.onScreenUpdated()
    }

    override fun onTitleChanged(changedSession: TerminalSession?) = Unit
    override fun onSessionFinished(finishedSession: TerminalSession?) = Unit

    override fun onCopyTextToClipboard(session: TerminalSession?, text: String?) {
        getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText(null, text))
    }

    override fun onPasteTextFromClipboard(session: TerminalSession?) {
        val text = getSystemService(ClipboardManager::class.java).primaryClip?.getItemAt(0)?.coerceToText(this) ?: return
        session?.emulator?.paste(text.toString())
    }

    override fun onBell(session: TerminalSession?) = Unit
    override fun onColorsChanged(session: TerminalSession?) = Unit
    override fun onTerminalCursorStateChange(state: Boolean) = Unit
    override fun getTerminalCursorStyle(): Int? = null

    override fun logError(tag: String?, message: String?) = Unit
    override fun logWarn(tag: String?, message: String?) = Unit
    override fun logInfo(tag: String?, message: String?) = Unit
    override fun logDebug(tag: String?, message: String?) = Unit
    override fun logVerbose(tag: String?, message: String?) = Unit
    override fun logStackTraceWithMessage(tag: String?, message: String?, e: Exception?) = Unit
    override fun logStackTrace(tag: String?, e: Exception?) = Unit

    companion object {
        fun intent(context: Context, deviceId: String) = Intent(context, TerminalActivity::class.java).putExtra(DEVICE, deviceId)
    }
}
