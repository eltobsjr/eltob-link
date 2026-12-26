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
 * A folga (`margin`) é o maior atraso de chegada dos últimos `HISTORY` segundos, mais `floor`: sobe
 * no segundo seguinte a um pico da rede e desce sozinha quando ele sai do histórico. O nível chega à
 * folga, e a diferença entre os relógios some, esticando ou encolhendo cada pedaço em um ou dois
 * quadros: menos de um por cento.
 */
class Drift(private val floor: Int) {
    var margin = floor
        private set
    private var received = 0L
    private var second = Long.MIN_VALUE
    private val bases = ArrayDeque<Long>()       // a chegada mais adiantada de cada um dos últimos segundos
    private val peaks = ArrayDeque<Int>()        // o maior atraso de cada segundo do histórico
    private var peak = 0
    private var late = 0                         // quanto o último pedaço atrasou

    /** Chegou um pedaço de `frames` no instante `now`. Chamar antes de `underrun` e `plan`. */
    fun arrived(now: Long, frames: Int) {
        val offset = now - received
        val current = now.floorDiv(SOUND_RATE.toLong())
        if (current != second) {
            if (second != Long.MIN_VALUE) {
                peaks.addLast(peak)
                if (peaks.size > HISTORY) peaks.removeFirst()
                val want = minOf(LIMIT, floor + peaks.max())
                margin = maxOf(want, margin - FALL)
            }
            second = current
            peak = 0
            bases.addLast(offset)
            if (bases.size > BASES) bases.removeFirst()
        }
        bases[bases.size - 1] = minOf(bases.last(), offset)
        late = (offset - bases.min()).coerceAtMost(LIMIT.toLong()).toInt()
        peak = maxOf(peak, late)
        received += frames
    }

    /** O PC ficou parado de propósito: a espera não conta como atraso da rede. */
    fun paused(now: Long) {
        received = now - (bases.minOrNull() ?: now)
    }

    /** Com `level` quadros ainda por tocar, devolve com quantos quadros escrever o pedaço (0 = pular). */
    fun plan(level: Int, frames: Int): Int {
        // o nível que haveria se este pedaço tivesse chegado na hora
        val extra = level + late - margin
        if (extra > JUMP && late < SLACK) return 0
        val step = maxOf(1, frames / 240)
        return frames + when {
            extra > FAST -> -2 * step
            extra > SLACK -> -step
            extra < -FAST -> 2 * step
            extra < -SLACK -> step
            else -> 0
        }
    }

    /** O som faltou: quantos quadros de silêncio pôr antes do pedaço. O próprio atraso já repõe o resto. */
    fun underrun(): Int = maxOf(floor, margin - late)

    companion object {
        const val JUMP = 1440            // 30 ms acima da folga: corta em vez de encolher aos poucos
        const val LIMIT = 3840           // 80 ms
        const val HISTORY = 30
        private const val BASES = 3
        private const val FALL = 288     // 6 ms por segundo: o que dá para encolher sem cortar
        private const val SLACK = 96
        private const val FAST = 480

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
        val clock = System.nanoTime() / 1000 * SOUND_RATE / 1_000_000
        // parado de propósito (nada tocando no PC) não é falha da rede
        val paused = level <= 0 && (last == 0L || now - last > 250)
        if (paused) drift.paused(clock)
        drift.arrived(clock, frames)
        if (level <= 0) silence(if (paused) drift.margin else drift.underrun())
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
