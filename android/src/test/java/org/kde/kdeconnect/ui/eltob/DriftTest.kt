package org.kde.kdeconnect.ui.eltob

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs
import kotlin.math.sin

class DriftTest {
    /**
     * Toca `seconds` de som em pedaços de 5 ms, com o relógio do celular `ppm` mais rápido; `late` diz
     * quantos quadros a rede atrasa cada instante. Devolve (nível médio nos últimos 10 s, falhas).
     */
    private fun play(drift: Drift, seconds: Int, ppm: Int = 0, late: (Int) -> Int = { 0 }): Pair<Double, Int> {
        var level = drift.margin.toDouble()
        var arrival = 0.0
        var last = 0.0
        var failures = 0
        var sum = 0.0
        val chunks = seconds * 200
        repeat(chunks) { index ->
            val sent = index * 240 * (1 + ppm / 1e6)
            arrival = maxOf(arrival, sent + late(index))         // o TCP entrega em ordem
            if (index > 0) level -= arrival - last
            last = arrival
            drift.arrived(arrival.toLong(), 240)
            if (level <= 0) {
                failures++
                level = drift.underrun().toDouble()
            }
            if (index >= chunks - 2000) sum += level
            level += drift.plan(level.toInt(), 240)
        }
        return sum / 2000 to failures
    }

    /** Um pico de 50 ms (2400 quadros) no meio de cada segundo, até o segundo `until`. */
    private fun spikes(until: Int) = { index: Int -> if (index % 200 == 100 && index < until * 200) 2400 else 0 }

    @Test
    fun differentClocksNeverRunDryNorPileUp() {
        for (ppm in listOf(-300, 0, 300)) {
            val (level, failures) = play(Drift(384), 600, ppm)
            assertEquals("falhas a $ppm ppm", 0, failures)
            assertTrue("nível $level a $ppm ppm", level > 0 && level < 384 + 480)
        }
    }

    @Test
    fun aBurstIsCutAtOnce() {
        val drift = Drift(384)
        drift.arrived(0, 240)
        assertEquals(0, drift.plan(384 + Drift.JUMP + 1, 240))
        assertEquals(240, drift.plan(384, 240))
    }

    @Test
    fun learnsARecurringSpikeAndStopsFailing() {
        val drift = Drift(384)
        val (_, failures) = play(drift, 60, late = spikes(60))
        assertTrue("falhas: $failures", failures in 1..3)
        assertTrue("folga ${drift.margin}", drift.margin in 2400..Drift.LIMIT)
    }

    @Test
    fun theDelayComesBackSoonAfterTheNetworkCalms() {
        val drift = Drift(384)
        val (level, _) = play(drift, 90, late = spikes(30))
        assertEquals(384, drift.margin)
        assertTrue("nível $level", level < 384 + 480)
    }

    @Test
    fun aLoneSpikeDoesNotHoldTheDelay() {
        val drift = Drift(384)
        val once = { index: Int -> if (index == 1000) 2400 else 0 }
        play(drift, 8, late = once)                          // o pico foi aos 5 s
        assertTrue("folga ${drift.margin}", drift.margin >= 2400)
        val later = Drift(384)
        val (level, failures) = play(later, 26, late = once)  // nível médio de 16 a 26 s
        assertEquals(384, later.margin)
        assertEquals(1, failures)
        assertTrue("nível $level", level < 384 + 480)
    }

    @Test
    fun aSpikeThatComesBackFailsOnlyTwice() {
        val (_, failures) = play(Drift(384), 120, late = { if (it % 2400 == 1000) 2400 else 0 })     // a cada 12 s
        assertTrue("falhas: $failures", failures in 1..2)
    }

    @Test
    fun aJumpAndASilenceAreSplicedWithoutAClick() {
        fun wave(from: Int, frames: Int) = ShortArray(frames * 2) { (sin((from + it / 2) * 0.05) * 20_000).toInt().toShort() }
        fun step(a: Short, b: Short) = abs(a - b)
        val splice = Splice()
        val before = wave(0, 240)
        splice.skip(wave(240, 240))
        splice.skip(wave(480, 240))
        val after = splice.join(wave(720, 256))
        assertTrue(step(before[478], after[0]) < 1100)         // o próprio som anda até 1000 por quadro
        assertTrue((2 until after.size).all { step(after[it], after[it - 2]) < 1300 })
        assertArrayEquals(wave(976, 240), splice.join(wave(976, 240)))        // depois, nada muda
        splice.silence()
        assertTrue(abs(splice.join(ShortArray(480) { 20_000 })[0].toInt()) < 100)
    }

    @Test
    fun aPauseIsNotADelay() {
        val drift = Drift(384)
        play(drift, 5)
        val resumed = 5L * 48_000 + 10 * 48_000
        drift.paused(resumed)
        repeat(1000) { drift.arrived(resumed + it * 240, 240) }
        assertEquals(384, drift.margin)
    }

    @Test
    fun resampleKeepsTheChannelsAndTheEnds() {
        val input = ShortArray(480) { if (it % 2 == 0) (it / 2).toShort() else (-it / 2).toShort() }
        for (size in listOf(239, 241)) {
            val out = Drift.resample(input, 240, size)
            assertEquals(size * 2, out.size)
            assertEquals(input[0], out[0])
            assertTrue(abs(input[478] - out[size * 2 - 2]) <= 1)
            assertTrue((2 until out.size step 2).all { out[it] >= out[it - 2] })
        }
        assertArrayEquals(input, Drift.resample(input, 240, 240))
    }
}
