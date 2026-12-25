/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Build
import java.nio.ByteBuffer

const val SOUND_RATE = 48_000
const val SOUND_CHANNELS = 2

/** Uma saída de 48 kHz estéreo de 16 bits, no caminho de baixo atraso do Android. */
fun soundTrack(milliseconds: Int): AudioTrack {
    val minimum = AudioTrack.getMinBufferSize(SOUND_RATE, AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_16BIT)
    return AudioTrack.Builder()
        .setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                .build(),
        )
        .setAudioFormat(
            AudioFormat.Builder()
                .setSampleRate(SOUND_RATE)
                .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .build(),
        )
        .setBufferSizeInBytes(maxOf(minimum, SOUND_RATE * SOUND_CHANNELS * 2 * milliseconds / 1000))
        .apply {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY)
        }
        .build()
}

/**
 * Toca o som do PC junto com a imagem dele: pacotes Opus. Usar sempre da mesma thread.
 * Nada bloqueia: o que não couber é descartado, para o atraso não acumular.
 */
class RemoteSound {
    private val track = soundTrack(100)
    private val decoder = OpusDecoder { pcm: ByteBuffer, size -> track.write(pcm, size, AudioTrack.WRITE_NON_BLOCKING) }

    init {
        track.play()
    }

    fun play(packet: ByteArray) = decoder.decode(packet)

    fun release() {
        decoder.release()
        track.release()
    }
}
