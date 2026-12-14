/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import android.os.Bundle
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import androidx.compose.ui.graphics.toArgb
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import org.json.JSONObject
import org.kde.kdeconnect.KdeConnect
import org.kde.kdeconnect.ui.compose.Eltob
import kotlin.math.abs
import kotlin.math.hypot

private const val DEVICE = "deviceId"
private const val DOUBLE_TAP = 300L

// a ordem é a dos bits no PC (remote/gamepad_lib.py)
private val BITS = listOf("a", "b", "x", "y", "lb", "rb", "back", "start", "guide", "l3", "r3", "up", "down", "left", "right")

/** Um botão redondo; `x`, `y` e `r` em frações da tela (x da largura, y e r da altura). */
private class Key(val name: String, val label: String, val x: Float, val y: Float, val r: Float)

private val KEYS = listOf(
    Key("lt", "LT", 0.07f, 0.13f, 0.09f), Key("lb", "LB", 0.19f, 0.13f, 0.09f),
    Key("rb", "RB", 0.81f, 0.13f, 0.09f), Key("rt", "RT", 0.93f, 0.13f, 0.09f),
    Key("back", "⧉", 0.41f, 0.13f, 0.065f), Key("guide", "◉", 0.50f, 0.13f, 0.065f), Key("start", "≡", 0.59f, 0.13f, 0.065f),
    Key("y", "Y", 0.85f, 0.34f, 0.085f), Key("x", "X", 0.78f, 0.49f, 0.085f),
    Key("b", "B", 0.92f, 0.49f, 0.085f), Key("a", "A", 0.85f, 0.64f, 0.085f),
    Key("close", "✕", 0.50f, 0.90f, 0.06f),
)

/** Um analógico ou o direcional: centro e raio, nas mesmas frações. */
private class Area(val name: String, val x: Float, val y: Float, val r: Float)

private val AREAS = listOf(Area("l", 0.15f, 0.54f, 0.20f), Area("dpad", 0.31f, 0.77f, 0.18f), Area("r", 0.68f, 0.77f, 0.18f))

/** O desenho e os toques do controle. Cada dedo fica preso ao que tocou primeiro. */
private class PadView(context: Context, private val changed: (JSONObject) -> Unit, private val close: () -> Unit) : View(context) {
    var status = "Conectando…"
        set(value) {
            field = value
            invalidate()
        }

    private val fingers = mutableMapOf<Int, String>()          // dedo -> "l", "r", "dpad" ou "keys"
    private val spots = mutableMapOf<Int, Pair<Float, Float>>()
    private val lastTap = mutableMapOf<String, Long>()
    private val clicked = mutableSetOf<String>()               // analógicos apertados (dois toques)
    private var down = emptySet<String>()
    private var sent = ""
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        typeface = Typeface.DEFAULT_BOLD
    }

    private fun near(x: Float, y: Float, cx: Float, cy: Float, r: Float) = hypot(x - cx * width, y - cy * height) <= r * height

    /** O quanto o dedo está fora do centro de um analógico, de -1 a 1 em cada eixo. */
    private fun tilt(name: String): Pair<Float, Float> {
        val area = AREAS.first { it.name == name }
        val finger = fingers.entries.firstOrNull { it.value == name }?.key ?: return 0f to 0f
        val (x, y) = spots[finger] ?: return 0f to 0f
        var dx = (x - area.x * width) / (area.r * height * 0.75f)
        var dy = (y - area.y * height) / (area.r * height * 0.75f)
        val length = hypot(dx, dy)
        if (length > 1f) {
            dx /= length
            dy /= length
        }
        return dx to dy
    }

    private fun pressed(): Set<String> {
        val out = mutableSetOf<String>()
        fingers.forEach { (finger, owner) ->
            val (x, y) = spots[finger] ?: return@forEach
            // um dedo que começou nos botões pode deslizar de um para o outro
            if (owner == "keys") KEYS.filter { near(x, y, it.x, it.y, it.r * 1.15f) }.forEach { out.add(it.name) }
        }
        val (dx, dy) = tilt("dpad")
        if (dx < -0.4f) out.add("left")
        if (dx > 0.4f) out.add("right")
        if (dy < -0.4f) out.add("up")
        if (dy > 0.4f) out.add("down")
        clicked.forEach { out.add("${it}3") }
        return out
    }

    private fun publish() {
        val now = pressed()
        if ((now - down).isNotEmpty()) performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY)
        down = now
        var mask = 0
        BITS.forEachIndexed { bit, name -> if (name in now) mask = mask or (1 shl bit) }
        val (lx, ly) = tilt("l")
        val (rx, ry) = tilt("r")
        val state = JSONObject().put("b", mask)
            .put("lx", lx.toDouble()).put("ly", ly.toDouble()).put("rx", rx.toDouble()).put("ry", ry.toDouble())
            .put("lt", if ("lt" in now) 1 else 0).put("rt", if ("rt" in now) 1 else 0)
        val text = state.toString()
        if (text != sent) {
            sent = text
            changed(state)
        }
        invalidate()
    }

    /** Solta tudo: ao sair da tela ou perder a conexão. */
    fun release() {
        fingers.clear()
        spots.clear()
        clicked.clear()
        publish()
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(event: MotionEvent): Boolean {
        val index = event.actionIndex
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> {
                val x = event.getX(index)
                val y = event.getY(index)
                val area = AREAS.firstOrNull { near(x, y, it.x, it.y, it.r * 1.15f) }
                val owner = if (KEYS.any { near(x, y, it.x, it.y, it.r * 1.15f) }) "keys" else area?.name ?: return true
                val id = event.getPointerId(index)
                fingers[id] = owner
                spots[id] = x to y
                if (owner == "l" || owner == "r") {
                    if (event.eventTime - (lastTap[owner] ?: -DOUBLE_TAP) < DOUBLE_TAP) clicked.add(owner)
                    lastTap[owner] = event.eventTime
                }
            }
            MotionEvent.ACTION_MOVE -> (0 until event.pointerCount).forEach {
                val id = event.getPointerId(it)
                if (id in fingers) spots[id] = event.getX(it) to event.getY(it)
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP -> {
                val id = event.getPointerId(index)
                val owner = fingers.remove(id)
                spots.remove(id)
                owner?.let { clicked.remove(it) }
                if (fingers.values.none { it == "keys" } && owner == "keys" && "close" in down) {
                    publish()
                    close()
                    return true
                }
            }
            MotionEvent.ACTION_CANCEL -> release()
        }
        publish()
        return true
    }

    private fun circle(canvas: Canvas, x: Float, y: Float, r: Float, on: Boolean, label: String = "") {
        paint.color = (if (on) Eltob.Accent else Eltob.Surface0).toArgb()
        canvas.drawCircle(x, y, r, paint)
        if (label.isEmpty()) return
        paint.color = (if (on) Eltob.Crust else Eltob.Text).toArgb()
        paint.textSize = r * 0.8f
        canvas.drawText(label, x, y - (paint.ascent() + paint.descent()) / 2, paint)
    }

    override fun onDraw(canvas: Canvas) {
        canvas.drawColor(Eltob.Crust.toArgb())
        KEYS.forEach { circle(canvas, it.x * width, it.y * height, it.r * height, it.name in down, it.label) }
        AREAS.forEach { area ->
            val x = area.x * width
            val y = area.y * height
            val r = area.r * height
            paint.color = Eltob.Mantle.toArgb()
            canvas.drawCircle(x, y, r, paint)
            if (area.name == "dpad") {
                listOf(Triple("up", 0f, -1f), Triple("down", 0f, 1f), Triple("left", -1f, 0f), Triple("right", 1f, 0f))
                    .forEach { (name, dx, dy) ->
                        val arrow = if (abs(dx) > 0) (if (dx < 0) "←" else "→") else if (dy < 0) "↑" else "↓"
                        circle(canvas, x + dx * r * 0.62f, y + dy * r * 0.62f, r * 0.3f, name in down, arrow)
                    }
            } else {
                val (dx, dy) = tilt(area.name)
                circle(canvas, x + dx * r * 0.55f, y + dy * r * 0.55f, r * 0.45f, area.name in clicked || fingers.containsValue(area.name))
            }
        }
        paint.color = Eltob.Sub.toArgb()
        paint.textSize = height * 0.042f
        canvas.drawText(status, width / 2f, height * 0.42f, paint)
    }
}

/** O celular como controle de jogo do PC. Dois toques num analógico apertam o botão dele (L3/R3). */
class GamepadActivity : Activity() {
    private val deviceId by lazy { intent.getStringExtra(DEVICE)!! }
    private lateinit var pad: PadView
    private var link: GamepadLink? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowInsetsControllerCompat(window, window.decorView).apply {
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            hide(WindowInsetsCompat.Type.systemBars())
        }
        pad = PadView(this, { state -> link?.send(state) }, ::finish)
        pad.setOnClickListener { }
        setContentView(pad)
    }

    override fun onStart() {
        super.onStart()
        connect()
    }

    override fun onStop() {
        pad.release()
        link?.close()
        link = null
        super.onStop()
    }

    private fun connect() {
        link?.close()
        val address = KdeConnect.getInstance().getDevice(deviceId)?.address()
        if (address == null) {
            pad.status = "O PC não está ao alcance."
            return
        }
        pad.status = "Conectando…"
        var mine: GamepadLink? = null
        mine = GamepadLink(applicationContext, deviceId, address,
            ready = { runOnUiThread { if (link === mine) pad.status = "" } },
            lost = { message -> runOnUiThread { if (link === mine) retry(message) } })
        link = mine
    }

    /** Sem botão de «tentar de novo» no meio do jogo: tenta sozinho enquanto a tela está aberta. */
    private fun retry(message: String) {
        link = null
        pad.release()
        pad.status = message
        pad.postDelayed({ if (!isFinishing && !isDestroyed && link == null && hasWindowFocus()) connect() }, 2000)
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus && link == null && ::pad.isInitialized) connect()
    }

    companion object {
        fun intent(context: Context, deviceId: String) = Intent(context, GamepadActivity::class.java).putExtra(DEVICE, deviceId)
    }
}
