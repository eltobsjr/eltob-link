/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.media.AudioTimestamp
import android.media.AudioTrack
import android.os.Build
import android.os.SystemClock
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Decide quanto som deixar guardado no celular: o mínimo que não falha. Tudo em quadros de 48 kHz.
 *
 * A folga (`margin`) cresce quando o som falta e volta a encolher depois de um tempo sem falhas. O
 * excesso, e a diferença entre os relógios dos dois aparelhos, some esticando ou encolhendo cada
 * pedaço em um quadro: menos de meio por cento, que não se ouve.
 */
class Drift(private val floor: Int) {
    var margin = floor
        private set
    private var low = Int.MAX_VALUE
    private var seen = 0
    private var calm = 0
    private var correction = 0

    /** Chega um pedaço de `frames` com `level` quadros ainda por tocar. Devolve com quantos quadros escrevê-lo (0 = pular). */
    fun plan(level: Int, frames: Int): Int {
        low = minOf(low, level)
        seen += frames
        if (seen >= WINDOW) {
            correction = if (low > margin + SLACK) -1 else if (low < margin / 2) 1 else 0
            if (++calm >= CALM && margin > floor) {
                margin = maxOf(floor, margin - STEP)
                calm = 0
            }
            low = Int.MAX_VALUE
            seen = 0
        }
        if (level > margin + JUMP) return 0
        return frames + correction
    }

    /** O som faltou: aumenta a folga e devolve quantos quadros de silêncio repõem o que se perdeu. */
    fun underrun(): Int {
        margin = minOf(LIMIT, margin * 3 / 2 + STEP)
        calm = 0
        correction = 0
        low = Int.MAX_VALUE
        seen = 0
        return margin
    }

    companion object {
        const val JUMP = 1440            // 30 ms acima da folga: corta em vez de encolher aos poucos
        const val LIMIT = 3840           // 80 ms
        private const val STEP = 48      // 1 ms
        private const val SLACK = 96
        private const val WINDOW = 24_000
        private const val CALM = 40      // 20 s

        /** Estica ou encolhe um pedaço estéreo intercalado, em linha reta entre as amostras. */
        fun resample(input: ShortArray, from: Int, to: Int): ShortArray {
            if (from == to) return input
            val out = ShortArray(to * 2)
            for (frame in 0 until to) {
                val position = if (to > 1) frame.toDouble() * (from - 1) / (to - 1) else 0.0
                val index = position.toInt()
                val next = minOf(index + 1, from - 1)
                val part = position - index
                for (side in 0..1) {
                    out[frame * 2 + side] = (input[index * 2 + side] * (1 - part) + input[next * 2 + side] * part).toInt().toShort()
                }
            }
            return out
        }
    }
}

/** Toca o som que chega do PC com o menor atraso que a conexão permite. Usar sempre da mesma thread. */
class SpeakerSound(floorMs: Int) {
    private val track = soundTrack(200)
    private val drift = Drift(floorMs * SOUND_RATE / 1000)
    private val decoder by lazy { OpusDecoder { pcm, size -> write(pcm, size) } }
    private var decoding = false
    private var written = 0
    private var last = 0L
    private val stamp = AudioTimestamp()

    init {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            track.setStartThresholdInFrames(maxOf(1, drift.margin))
        } else {
            silence(track.bufferSizeInFrames)        // antes do Android 12 ele só começa com o buffer cheio
        }
        track.play()
    }

    private val level get() = written - track.playbackHeadPosition

    private fun silence(frames: Int) = push(ShortArray(frames * 2), frames)

    private fun push(samples: ShortArray, frames: Int) {
        val count = track.write(samples, 0, frames * 2, AudioTrack.WRITE_NON_BLOCKING)
        if (count > 0) written += count / 2
    }

    fun pcm(payload: ByteArray) = write(ByteBuffer.wrap(payload), payload.size)

    fun opus(packet: ByteArray) {
        decoding = true
        decoder.decode(packet)
    }

    private fun write(pcm: ByteBuffer, size: Int) {
        val frames = size / 4
        if (frames == 0) return
        val samples = ShortArray(frames * 2)
        pcm.order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(samples)
        val now = SystemClock.elapsedRealtime()
        if (level <= 0) {
            // parado de propósito (nada tocando no PC) não é falha da rede
            silence(if (last == 0L || now - last > 250) drift.margin else drift.underrun())
        }
        last = now
        val count = drift.plan(level, frames)
        if (count > 0) push(Drift.resample(samples, frames, count), count)
    }

    /** Quanto falta para sair pelo alto-falante o que foi escrito agora, em ms; null se nada toca. */
    fun delay(): Int? {
        if (SystemClock.elapsedRealtime() - last > 1000) return null
        if (!track.getTimestamp(stamp)) return level * 1000 / SOUND_RATE
        val played = stamp.framePosition + (System.nanoTime() - stamp.nanoTime) * SOUND_RATE / 1_000_000_000
        return ((written - played) * 1000 / SOUND_RATE).toInt().coerceIn(0, 5000)
    }

    fun release() {
        if (decoding) decoder.release()
        track.release()
    }
}
