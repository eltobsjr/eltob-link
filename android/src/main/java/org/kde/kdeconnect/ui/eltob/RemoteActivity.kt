/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.text.InputType
import android.text.TextUtils
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.View
import android.view.ViewConfiguration
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.BaseInputConnection
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputConnection
import android.view.inputmethod.InputMethodManager
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import android.window.OnBackInvokedDispatcher
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.core.content.edit
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import org.json.JSONObject
import org.kde.kdeconnect.KdeConnect
import org.kde.kdeconnect.ui.compose.Eltob
import kotlin.math.abs
import kotlin.math.hypot

private const val DEVICE = "deviceId"
private const val SECOND = "second"
private const val EXTRA = "extra"          // o monitor que só existe no celular (remote/link-remote)

private enum class Mode(val label: String) { TOUCH("Toque"), TRACKPAD("Trackpad"), MOUSE("Mouse") }

/** Recebe o teclado do celular e repassa o texto, sem guardar nada. */
private class KeyCatcher(context: Context, private val text: (String) -> Unit, private val key: (String) -> Unit) : View(context) {
    init {
        isFocusable = true
        isFocusableInTouchMode = true
    }

    override fun onCheckIsTextEditor() = true

    override fun onCreateInputConnection(out: EditorInfo): InputConnection {
        // «senha visível» faz o teclado mandar letra por letra, sem corretor
        out.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
        out.imeOptions = EditorInfo.IME_FLAG_NO_EXTRACT_UI or EditorInfo.IME_FLAG_NO_FULLSCREEN
        return object : BaseInputConnection(this, false) {
            private var composing = ""

            override fun setComposingText(value: CharSequence, position: Int): Boolean {
                composing = value.toString()
                return true
            }

            override fun commitText(value: CharSequence, position: Int): Boolean {
                composing = ""
                text(value.toString())
                return true
            }

            override fun finishComposingText(): Boolean {
                if (composing.isNotEmpty()) text(composing)
                composing = ""
                return true
            }

            override fun deleteSurroundingText(before: Int, after: Int): Boolean {
                repeat(before.coerceAtMost(50)) { key("backspace") }
                repeat(after.coerceAtMost(50)) { key("delete") }
                return true
            }
        }
    }

    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        val name = when (keyCode) {
            KeyEvent.KEYCODE_DEL -> "backspace"
            KeyEvent.KEYCODE_FORWARD_DEL -> "delete"
            KeyEvent.KEYCODE_ENTER -> "enter"
            KeyEvent.KEYCODE_TAB -> "tab"
            KeyEvent.KEYCODE_DPAD_LEFT -> "left"
            KeyEvent.KEYCODE_DPAD_RIGHT -> "right"
            KeyEvent.KEYCODE_DPAD_UP -> "up"
            KeyEvent.KEYCODE_DPAD_DOWN -> "down"
            else -> null
        }
        if (name != null) {
            key(name)
            return true
        }
        val code = event.unicodeChar
        if (code == 0) return super.onKeyDown(keyCode, event)
        text(String(Character.toChars(code)))
        return true
    }
}

/**
 * A tela do PC, em três modos. «Toque»: toca onde quer clicar. «Trackpad»: a imagem com um trackpad
 * à parte, igual ao da aba Controle. «Mouse»: a própria imagem move o ponteiro.
 * Em todos: segurar = botão direito, segurar e arrastar = arrastar, dois dedos = zoom ou rolagem.
 */
class RemoteActivity : Activity(), SurfaceHolder.Callback, RemoteLink.Listener {
    private val deviceId by lazy { intent.getStringExtra(DEVICE)!! }
    private val prefs by lazy { getSharedPreferences("eltob", MODE_PRIVATE) }

    private lateinit var root: LinearLayout
    private lateinit var body: LinearLayout
    private lateinit var area: FrameLayout
    private lateinit var trackpad: LinearLayout
    private lateinit var video: SurfaceView
    private lateinit var keys: KeyCatcher
    private lateinit var sound: TextView
    private lateinit var status: TextView
    private lateinit var screens: LinearLayout
    private lateinit var header: LinearLayout
    private val modeButtons = mutableMapOf<Mode, TextView>()
    private val modifiers = mutableMapOf<String, TextView>()
    private val held = mutableSetOf<String>()

    private var link: RemoteLink? = null
    private var holder: SurfaceHolder? = null
    private var videoWidth = 16
    private var videoHeight = 9
    private var monitor = ""
    private var monitors = emptyList<Pair<String, String>>()
    private var restored = false
    private var wantsExtra = false          // a segunda tela não fica salva: «Tela do PC» volta à tela de sempre
    private var full = false
    private var extraSize = 0 to 0
    private lateinit var keyRow: View
    private var mode = Mode.TOUCH

    private var zoom = 1f
    private var panX = 0f
    private var panY = 0f

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowInsetsControllerCompat(window, window.decorView).apply {
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            hide(WindowInsetsCompat.Type.systemBars())
        }
        val saved = prefs.getString("remote_mode", null)
        mode = Mode.entries.firstOrNull { it.name == saved } ?: Mode.TOUCH
        build()
        wantsExtra = intent.getBooleanExtra(SECOND, false)
        if (wantsExtra) setFull(true)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) { back() }
        }
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        arrange()
        // a segunda tela gira junto: o monitor é recriado no formato novo, depois do novo desenho
        if (monitor == EXTRA) area.postDelayed({ if (monitor == EXTRA && areaSize() != extraSize) askExtra() }, 500)
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() = back()

    /** Em tela cheia, o primeiro «voltar» devolve os botões. */
    private fun back() {
        if (full) setFull(false) else finish()
    }

    private fun setFull(on: Boolean) {
        full = on
        val visibility = if (on) View.GONE else View.VISIBLE
        header.visibility = visibility
        keyRow.visibility = visibility
        screens.visibility = if (on) View.GONE else View.VISIBLE
        if (on) Toast.makeText(this, "Voltar mostra os botões", Toast.LENGTH_SHORT).show()
    }

    private fun areaSize() = area.width to area.height

    private fun askExtra() {
        if (area.width <= 0 || area.height <= 0) {
            area.post { if (link != null) askExtra() }
            return
        }
        extraSize = areaSize()
        event("monitor") { put("name", EXTRA).put("w", area.width).put("h", area.height) }
    }

    // ---- montagem

    private fun dp(value: Int) = (value * resources.displayMetrics.density).toInt()

    /** Fundo arredondado do padrão; `line` desenha a borda fina. */
    private fun shape(color: Color, radius: Int, line: Boolean = false) = GradientDrawable().apply {
        setColor(color.toArgb())
        cornerRadius = dp(radius).toFloat()
        if (line) setStroke(dp(1), Eltob.Text.copy(alpha = 0.10f).toArgb())
    }

    private fun paint(view: TextView, on: Boolean, idle: Color = Eltob.Surface0) {
        view.background = shape(if (on) Eltob.Accent else idle, 12)
        view.setTextColor((if (on) Eltob.Crust else Eltob.Text).toArgb())
    }

    private fun chip(label: String, action: ((TextView) -> Unit)? = null) = TextView(this).apply {
        text = label
        textSize = 14f
        typeface = Typeface.DEFAULT_BOLD
        maxLines = 1
        gravity = Gravity.CENTER
        minWidth = dp(44)
        minHeight = dp(44)
        setPadding(dp(14), 0, dp(14), 0)
        isClickable = true
        action?.let { setOnClickListener { _ -> it(this) } }
        paint(this, false)
    }

    private fun row() = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }

    private fun beside(weight: Float = 0f, gap: Int = 8) =
        LinearLayout.LayoutParams(if (weight > 0) 0 else -2, -2, weight).apply { marginEnd = dp(gap) }

    private fun build() {
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(android.graphics.Color.BLACK)
            isMotionEventSplittingEnabled = true     // segurar um botão e mover no trackpad ao mesmo tempo
        }
        header = header()
        root.addView(header, LinearLayout.LayoutParams(-1, -2))
        screens = segments().apply { visibility = View.GONE }
        root.addView(screens)      // arrange() decide o lugar dela
        body = LinearLayout(this)
        area = FrameLayout(this)
        video = SurfaceView(this)
        video.holder.addCallback(this)
        area.addView(video, FrameLayout.LayoutParams(1, 1, Gravity.TOP or Gravity.START))

        val touch = View(this)
        touch.setOnTouchListener(Gestures(pad = false))
        area.addView(touch, FrameLayout.LayoutParams(-1, -1))

        status = TextView(this).apply {
            setTextColor(Eltob.Text.toArgb())
            textSize = 15f
            gravity = Gravity.CENTER
            setPadding(dp(24), dp(24), dp(24), dp(24))
        }
        area.addView(status, FrameLayout.LayoutParams(-1, -2, Gravity.CENTER))

        keys = KeyCatcher(this, ::type, ::press)
        area.addView(keys, FrameLayout.LayoutParams(1, 1))
        area.addOnLayoutChangeListener { _, l, t, r, b, ol, ot, or, ob ->
            if (r - l != or - ol || b - t != ob - ot) area.post { layoutVideo() }
        }

        trackpad = trackpadPanel()
        body.addView(area)
        body.addView(trackpad)
        root.addView(body, LinearLayout.LayoutParams(-1, 0, 1f))
        keyRow = keyBar()
        root.addView(keyRow, LinearLayout.LayoutParams(-1, -2))

        // fica fora do recorte da câmera e sobe junto com o teclado
        ViewCompat.setOnApplyWindowInsetsListener(root) { view, insets ->
            val cutout = insets.getInsets(WindowInsetsCompat.Type.displayCutout())
            val keyboard = insets.getInsets(WindowInsetsCompat.Type.ime())
            view.setPadding(cutout.left, cutout.top, cutout.right, maxOf(cutout.bottom, keyboard.bottom))
            insets
        }
        setContentView(root)
        setMode(mode)
    }

    /** Fileira de opções em que uma fica marcada. */
    private fun segments() = row().apply {
        background = shape(Eltob.Mantle, 14, line = true)
        setPadding(dp(3), dp(3), dp(3), dp(3))
    }

    private fun segment(label: String, action: () -> Unit) = chip(label) { action() }.apply {
        minHeight = dp(38)
        setPadding(dp(4), 0, dp(4), 0)
        ellipsize = TextUtils.TruncateAt.END
    }

    /** Uma opção por tela do PC, «Todas» quando há mais de uma, e a segunda tela. */
    private fun showScreens() {
        screens.removeAllViews()
        screens.visibility = if (full) View.GONE else View.VISIBLE
        val all = if (monitors.size > 1) listOf("all" to "Todas") else emptyList()
        (monitors + all + (EXTRA to "2ª tela")).forEach { (name, label) ->
            val button = segment(label) { if (name != monitor) pick(name) }
            paint(button, name == monitor, Eltob.Mantle)
            screens.addView(button, LinearLayout.LayoutParams(0, -2, 1f))
        }
    }

    private fun toggleSound() {
        val on = !prefs.getBoolean("remote_sound", false)
        prefs.edit { putBoolean("remote_sound", on) }
        paint(sound, on)
        link?.sound(on)
    }

    private fun pick(name: String) {
        wantsExtra = name == EXTRA
        if (wantsExtra) {
            askExtra()
        } else {
            prefs.edit { putString("remote_monitor", name) }
            event("monitor") { put("name", name) }
        }
    }

    /** Fechar, os três modos e o teclado. */
    private fun header() = row().apply {
        setPadding(dp(8), dp(8), dp(8), dp(8))
        addView(chip("✕") { finish() }, beside())
        val modes = segments()
        Mode.entries.forEach { each ->
            val button = segment(each.label) { setMode(each) }
            modeButtons[each] = button
            modes.addView(button, LinearLayout.LayoutParams(0, -2, 1f))
        }
        addView(modes, beside(weight = 1f))
        sound = chip("Som") { toggleSound() }.apply {
            contentDescription = "Ouvir o som do PC"
            setPadding(dp(8), 0, dp(8), 0)
        }
        paint(sound, prefs.getBoolean("remote_sound", false))
        addView(sound, beside())
        addView(chip("⛶") { setFull(true) }.apply { contentDescription = "Tela cheia" }, beside())
        addView(chip("⌨") { toggleKeyboard() }.apply { contentDescription = "Teclado" }, beside(gap = 0))
    }

    /** Modificadores e teclas que o teclado do celular não tem. */
    private fun keyBar(): View {
        val bar = row()
        listOf("ctrl" to "Ctrl", "alt" to "Alt", "shift" to "Shift").forEach { (name, label) ->
            val button = chip(label) { toggleModifier(name) }
            modifiers[name] = button
            bar.addView(button, beside(gap = 6))
        }
        listOf("super" to "Super", "escape" to "Esc", "tab" to "Tab", "left" to "←", "up" to "↑", "down" to "↓", "right" to "→")
            .forEach { (name, label) -> bar.addView(chip(label) { press(name) }, beside(gap = 6)) }
        return HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            setPadding(dp(8), dp(8), dp(8), dp(8))
            addView(bar)
        }
    }

    /** O mesmo trackpad da aba Controle: área de toque e os dois botões. */
    private fun trackpadPanel(): LinearLayout {
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(8), dp(8), dp(8), 0)
        }
        val pad = TextView(this).apply {
            text = "Arraste para mover o ponteiro\nToque para clicar · dois dedos para rolar"
            textSize = 13f
            setTextColor(Eltob.Sub.toArgb())
            gravity = Gravity.CENTER
            background = shape(Eltob.Crust, 16, line = true)
            setOnTouchListener(Gestures(pad = true))
        }
        panel.addView(pad, LinearLayout.LayoutParams(-1, 0, 1f))
        val buttons = row().apply { setPadding(0, dp(8), 0, 0) }
        buttons.addView(mouseButton("Botão esquerdo", "left"), beside(weight = 1f))
        buttons.addView(mouseButton("Botão direito", "right"), beside(weight = 1f, gap = 0))
        panel.addView(buttons, LinearLayout.LayoutParams(-1, -2))
        return panel
    }

    /** Fica apertado enquanto o dedo estiver nele: dá para arrastar com o outro dedo no trackpad. */
    @SuppressLint("ClickableViewAccessibility")
    private fun mouseButton(label: String, name: String) = chip(label).apply {
        minHeight = dp(48)
        setOnTouchListener { _, event ->
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    paint(this, true)
                    button(name, true)
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    paint(this, false)
                    button(name, false)
                    releaseModifiers()
                }
            }
            true
        }
    }

    private fun setMode(next: Mode) {
        mode = next
        prefs.edit { putString("remote_mode", next.name) }
        modeButtons.forEach { (each, view) -> paint(view, each == next, Eltob.Mantle) }
        arrange()
    }

    /** Em pé o trackpad vai embaixo da imagem; deitado, ao lado. A imagem nunca é recriada. */
    private fun arrange() {
        val wide = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
        val split = mode == Mode.TRACKPAD
        body.orientation = if (wide) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
        fun share(weight: Float) =
            if (wide) LinearLayout.LayoutParams(0, -1, weight) else LinearLayout.LayoutParams(-1, 0, weight)
        area.layoutParams = share(if (!split) 1f else if (wide) 0.66f else 0.42f)
        trackpad.layoutParams = share(if (wide) 0.34f else 0.58f)
        trackpad.visibility = if (split) View.VISIBLE else View.GONE
        // deitado, a escolha de tela divide a linha com os modos para sobrar altura à imagem
        (screens.parent as ViewGroup).removeView(screens)
        if (wide) {
            header.addView(screens, header.childCount - 1, beside(weight = 1.4f))
        } else {
            root.addView(screens, 1, LinearLayout.LayoutParams(-1, -2).apply { setMargins(dp(8), 0, dp(8), dp(8)) })
        }
    }

    /** Encaixa o vídeo na área sem distorcer; o zoom e o arrasto vêm por cima. */
    private fun layoutVideo() {
        if (area.width <= 0 || area.height <= 0) return
        val fit = minOf(area.width.toFloat() / videoWidth, area.height.toFloat() / videoHeight)
        video.layoutParams = FrameLayout.LayoutParams((videoWidth * fit).toInt(), (videoHeight * fit).toInt(), Gravity.TOP or Gravity.START)
        video.post { applyZoom() }
    }

    private fun applyZoom() {
        val width = video.width * zoom
        val height = video.height * zoom
        panX = if (width <= area.width) (area.width - width) / 2 else panX.coerceIn(area.width - width, 0f)
        panY = if (height <= area.height) (area.height - height) / 2 else panY.coerceIn(area.height - height, 0f)
        video.pivotX = 0f
        video.pivotY = 0f
        video.scaleX = zoom
        video.scaleY = zoom
        video.translationX = panX
        video.translationY = panY
    }

    // ---- conexão: só existe enquanto a tela está visível

    private fun connect() {
        val surface = holder?.surface ?: return
        link?.close()
        val address = KdeConnect.getInstance().getDevice(deviceId)?.address()
        if (address == null) {
            showStatus("O PC não está ao alcance. Toque para tentar de novo.")
            return
        }
        showStatus("Conectando…")
        restored = false
        link = RemoteLink(applicationContext, deviceId, address, surface, this)
    }

    private fun disconnect() {
        held.toList().forEach { toggleModifier(it) }
        link?.close()
        link = null
    }

    private fun showStatus(text: String) {
        status.text = text
        status.visibility = View.VISIBLE
    }

    override fun surfaceCreated(holder: SurfaceHolder) {
        this.holder = holder
        connect()
    }

    override fun surfaceChanged(holder: SurfaceHolder, format: Int, width: Int, height: Int) = Unit

    override fun surfaceDestroyed(holder: SurfaceHolder) {
        this.holder = null
        disconnect()
    }

    override fun onConfig(width: Int, height: Int, monitor: String, monitors: List<Pair<String, String>>) = runOnUiThread {
        videoWidth = width
        videoHeight = height
        this.monitor = monitor
        this.monitors = monitors
        showScreens()
        zoom = 1f
        status.visibility = View.GONE
        layoutVideo()
        if (prefs.getBoolean("remote_sound", false)) link?.sound(true)
        // na primeira imagem, volta para a tela escolhida da última vez
        if (!restored) {
            restored = true
            val saved = prefs.getString("remote_monitor", null)
            if (wantsExtra) {
                area.post { askExtra() }
            } else if (saved != null && saved != monitor && monitors.size > 1 && (saved == "all" || monitors.any { it.first == saved })) {
                pick(saved)
            }
        }
    }

    override fun onClosed(message: String) = runOnUiThread {
        link = null
        showStatus("$message\n\nToque para tentar de novo.")
    }

    // ---- entrada

    private fun event(type: String, block: JSONObject.() -> Unit = {}) {
        link?.send(JSONObject().put("t", type).apply(block))
    }

    private fun button(name: String, down: Boolean) = event("button") { put("b", name).put("down", down) }

    private fun click(name: String) {
        button(name, true)
        button(name, false)
        releaseModifiers()
    }

    private fun press(name: String) {
        event("key") { put("k", name) }
        releaseModifiers()
    }

    private fun type(text: String) {
        if (held.isEmpty()) {
            event("text") { put("s", text) }
            return
        }
        // com Ctrl ou Alt presos é atalho: tecla a tecla, em minúscula
        text.forEach { press(if (it == '\n') "enter" else it.lowercaseChar().toString()) }
    }

    private fun toggleModifier(name: String) {
        val down = name !in held
        if (down) held.add(name) else held.remove(name)
        event("key") { put("k", name).put("down", down) }
        modifiers[name]?.let { paint(it, down) }
    }

    /** Ctrl, Alt e Shift valem para uma tecla ou um clique. */
    private fun releaseModifiers() = held.toList().forEach { toggleModifier(it) }

    private fun toggleKeyboard() {
        val manager = getSystemService(InputMethodManager::class.java)
        val open = ViewCompat.getRootWindowInsets(root)?.isVisible(WindowInsetsCompat.Type.ime()) == true
        if (open) {
            manager.hideSoftInputFromWindow(keys.windowToken, 0)
        } else {
            keys.requestFocus()
            manager.showSoftInput(keys, 0)
        }
    }

    private fun moveTo(x: Float, y: Float) {
        if (video.width == 0 || video.height == 0) return
        val nx = (x - video.translationX) / (video.width * zoom)
        val ny = (y - video.translationY) / (video.height * zoom)
        event("move") { put("x", nx.coerceIn(0f, 1f).toDouble()).put("y", ny.coerceIn(0f, 1f).toDouble()) }
    }

    // ---- gestos

    /** Os gestos de uma área: a imagem (`pad = false`) ou o trackpad. Cada uma guarda o seu estado. */
    private inner class Gestures(private val pad: Boolean) : View.OnTouchListener {
        private var startX = 0f
        private var startY = 0f
        private var lastX = 0f
        private var lastY = 0f
        private var lastSpan = 0f
        private var moved = false
        private var twoFingers = false
        private var pinching = false
        private var holding = false
        private var dragging = false
        private var touched: View? = null
        private val longPress = Runnable {
            holding = true
            touched?.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
        }

        /** O dedo move o ponteiro (trackpad e modo mouse) em vez de apontar um lugar da imagem. */
        private val relative get() = pad || mode == Mode.MOUSE

        @SuppressLint("ClickableViewAccessibility")
        override fun onTouch(view: View, event: MotionEvent): Boolean {
            if (link == null) {
                if (event.actionMasked == MotionEvent.ACTION_UP) connect()
                return true
            }
            touched = view
            val slop = ViewConfiguration.get(view.context).scaledTouchSlop
            val count = event.pointerCount
            val x = (0 until count).map { event.getX(it) }.average().toFloat()
            val y = (0 until count).map { event.getY(it) }.average().toFloat()
            val span = if (count > 1) hypot(event.getX(0) - event.getX(1), event.getY(0) - event.getY(1)) else 0f
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    startX = x
                    startY = y
                    moved = false
                    twoFingers = false
                    pinching = false
                    holding = false
                    dragging = false
                    view.postDelayed(longPress, ViewConfiguration.getLongPressTimeout().toLong())
                }
                MotionEvent.ACTION_POINTER_DOWN -> {
                    view.removeCallbacks(longPress)
                    twoFingers = true
                    startX = x
                    startY = y
                    lastSpan = span
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = x - lastX
                    val dy = y - lastY
                    // depois de dois dedos, o que sobra ao levantar um não conta como arrasto
                    if (!moved && (!twoFingers || count > 1) && hypot(x - startX, y - startY) > slop) {
                        moved = true
                        view.removeCallbacks(longPress)
                    }
                    if (twoFingers) {
                        if (count > 1) twoFingerMove(x, y, span, dx, dy, slop)
                    } else if (moved) {
                        if (holding && !dragging) {
                            dragging = true
                            if (!relative) moveTo(startX, startY)
                            button("left", true)
                        }
                        when {
                            relative -> pointerBy(dx, dy)
                            dragging -> moveTo(x, y)
                            else -> scroll(dx, dy)
                        }
                    }
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    view.removeCallbacks(longPress)
                    val tap = event.actionMasked == MotionEvent.ACTION_UP && !moved
                    when {
                        dragging -> button("left", false).also { releaseModifiers() }
                        tap && !pinching -> {
                            if (!relative) moveTo(startX, startY)
                            click(if (twoFingers || holding) "right" else "left")
                        }
                    }
                }
            }
            // ao mudar o número de dedos o centro salta: recomeça dali
            val lifted = if (event.actionMasked == MotionEvent.ACTION_POINTER_UP) event.actionIndex else -1
            val staying = (0 until count).filter { it != lifted }
            lastX = staying.map { event.getX(it) }.average().toFloat()
            lastY = staying.map { event.getY(it) }.average().toFloat()
            return true
        }

        private fun pointerBy(dx: Float, dy: Float) {
            // mesma velocidade do trackpad da aba Controle; com zoom, mais devagar na imagem
            val speed = 2f / resources.displayMetrics.density / if (pad) 1f else zoom
            event("rel") { put("dx", (dx * speed).toDouble()).put("dy", (dy * speed).toDouble()) }
        }

        /** Dois dedos: rolam; na imagem, afastar ou juntar dá zoom. */
        private fun twoFingerMove(x: Float, y: Float, span: Float, dx: Float, dy: Float, slop: Int) {
            if (!pad && !pinching && abs(span - lastSpan) > slop * 2) {
                pinching = true
                moved = true
            }
            if (pinching && lastSpan > 0) {
                val next = (zoom * span / lastSpan).coerceIn(1f, 4f)
                panX = x - (x - panX) * next / zoom + dx
                panY = y - (y - panY) * next / zoom + dy
                zoom = next
                lastSpan = span
                applyZoom()
            } else if (moved) {
                if (!relative && zoom > 1f) {
                    panX += dx
                    panY += dy
                    applyZoom()
                } else {
                    scroll(dx, dy)
                }
            }
        }
    }

    /** Como no celular: o conteúdo acompanha o dedo. */
    private fun scroll(dx: Float, dy: Float) {
        val density = resources.displayMetrics.density
        event("scroll") { put("dx", (-dx / density).toDouble()).put("dy", (-dy / density).toDouble()) }
    }

    companion object {
        fun intent(context: Context, deviceId: String, second: Boolean = false) =
            Intent(context, RemoteActivity::class.java).putExtra(DEVICE, deviceId).putExtra(SECOND, second)
    }
}
