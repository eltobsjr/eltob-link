package org.kde.kdeconnect.ui.eltob

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class DriftTest {
    /** Toca `seconds` de som em pedaços de 5 ms, com o relógio do celular `ppm` mais rápido. Devolve (nível final, falhas). */
    private fun play(drift: Drift, start: Int, seconds: Int, ppm: Int): Pair<Double, Int> {
        var level = start.toDouble()
        var failures = 0
        repeat(seconds * 200) {
            level -= 240 * (1 + ppm / 1e6)
            if (level <= 0) {
                failures++
                level = drift.underrun().toDouble()
            }
            level += drift.plan(level.toInt(), 240)
        }
        return level - 240 to failures
    }

    @Test
    fun differentClocksNeverRunDryNorPileUp() {
        for (ppm in listOf(-300, 0, 300)) {
            val drift = Drift(384)
            val (level, failures) = play(drift, 384 + 240, 600, ppm)
            assertEquals("falhas a $ppm ppm", 0, failures)
            assertTrue("nível $level a $ppm ppm", level > 0 && level < 384 + 480)
        }
    }

    @Test
    fun aBurstIsCutAtOnce() {
        val drift = Drift(384)
        assertEquals(0, drift.plan(384 + Drift.JUMP + 1, 240))
        assertEquals(240, drift.plan(384, 240))
    }

    @Test
    fun marginGrowsWithFailuresAndShrinksInCalm() {
        val drift = Drift(384)
        repeat(20) { drift.underrun() }
        assertEquals(Drift.LIMIT, drift.margin)
        play(drift, Drift.LIMIT + 240, 60, 0)
        assertTrue(drift.margin < Drift.LIMIT)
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
