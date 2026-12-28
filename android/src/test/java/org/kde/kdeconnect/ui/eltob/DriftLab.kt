package org.kde.kdeconnect.ui.eltob

import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

/**
 * Toca na fila do app as chegadas gravadas por tests/lab/som.py e imprime o atraso e as falhas.
 * Só roda com ELTOB_LAB=PASTA; é medida, não teste. O alto-falante é de mentira: puxa 4 ms por vez.
 */
class DriftLab {
    private class Result(val delays: List<Double>, val failures: Int, val cuts: Int)

    private fun play(rows: List<List<Int>>, floor: Int): Result {
        val drift = Drift(floor)
        val delays = ArrayList<Double>()
        var level = 0
        var pulled = rows.first()[0].toLong()
        var last = -1L
        var failures = 0
        var cuts = 0
        var cutting = false
        for ((at, first, count) in rows) {
            while (pulled + BURST <= at) {
                pulled += BURST
                level = maxOf(0, level - BURST)
            }
            // o mesmo roteiro de SpeakerSound.write
            val paused = level <= 0 && (last < 0 || at - last > SOUND_RATE / 4)
            if (paused) drift.paused(at.toLong())
            drift.arrived(at.toLong(), count)
            if (level <= 0) {
                if (last >= 0) failures++
                level = if (paused) drift.margin else drift.underrun()
            }
            last = at.toLong()
            val size = drift.plan(level, count)
            if (size == 0 && !cutting) cuts++
            cutting = size == 0
            if (size > 0 && at > 3 * SOUND_RATE) delays += (at + level - first) / 48.0
            level += size
        }
        return Result(delays.sorted(), failures, cuts)
    }

    @Test
    fun replay() {
        val folder = System.getenv("ELTOB_LAB")
        assumeTrue(folder != null)
        for (file in File(folder!!).listFiles()!!.filter { it.extension == "txt" }.sorted()) {
            val rows = file.readLines().map { line -> line.split(' ').map(String::toInt) }
            val result = play(rows, 8 * SOUND_RATE / 1000)
            val delays = result.delays
            println(
                "LAB %-16s médio %5.1f  mediana %5.1f  p95 %5.1f ms  faltas %3d  cortes %3d".format(
                    file.nameWithoutExtension, delays.average(), delays[delays.size / 2], delays[delays.size * 95 / 100],
                    result.failures, result.cuts,
                ),
            )
        }
    }

    private companion object {
        const val BURST = 192
    }
}
