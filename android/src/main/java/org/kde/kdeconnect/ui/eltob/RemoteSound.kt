/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.MediaCodec
import android.media.MediaFormat
import android.os.Build
import java.nio.ByteBuffer
import java.nio.ByteOrder

private const val RATE = 48_000
private const val CHANNELS = 2

/**
 * Toca o som do PC: pacotes Opus de 48 kHz estéreo. Usar sempre da mesma thread.
 * Nada bloqueia: o que não couber é descartado, para o atraso não acumular.
 */
class RemoteSound {
    private val codec = MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_AUDIO_OPUS)
    private val track: AudioTrack
    private val info = MediaCodec.BufferInfo()

    init {
        val format = MediaFormat.createAudioFormat(MediaFormat.MIMETYPE_AUDIO_OPUS, RATE, CHANNELS)
        // cabeçalho OpusHead e, em nanossegundos, o pre-skip e o seek pre-roll
        val head = ByteBuffer.allocate(19).order(ByteOrder.LITTLE_ENDIAN)
            .put("OpusHead".toByteArray()).put(1).put(CHANNELS.toByte()).putShort(0).putInt(RATE).putShort(0).put(0)
        head.flip()
        format.setByteBuffer("csd-0", head)
        format.setByteBuffer("csd-1", nanos(0))
        format.setByteBuffer("csd-2", nanos(80_000_000))
        codec.configure(format, null, null, 0)
        codec.start()

        val minimum = AudioTrack.getMinBufferSize(RATE, AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_16BIT)
        track = AudioTrack.Builder()
            .setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC)
                    .build(),
            )
            .setAudioFormat(
                AudioFormat.Builder()
                    .setSampleRate(RATE)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_STEREO)
                    .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .build(),
            )
            .setBufferSizeInBytes(maxOf(minimum, RATE * CHANNELS * 2 / 10))     // 100 ms
            .apply {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY)
            }
            .build()
        track.play()
    }

    private fun nanos(value: Long): ByteBuffer =
        ByteBuffer.allocate(8).order(ByteOrder.nativeOrder()).putLong(value).apply { flip() }

    fun play(packet: ByteArray) {
        val input = codec.dequeueInputBuffer(5_000)
        if (input >= 0) {
            codec.getInputBuffer(input)?.apply {
                clear()
                put(packet)
            }
            codec.queueInputBuffer(input, 0, packet.size, System.nanoTime() / 1000, 0)
        }
        while (true) {
            val output = codec.dequeueOutputBuffer(info, 0)
            if (output == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) continue
            if (output < 0) return
            codec.getOutputBuffer(output)?.let { track.write(it, info.size, AudioTrack.WRITE_NON_BLOCKING) }
            codec.releaseOutputBuffer(output, false)
        }
    }

    fun release() {
        runCatching { codec.stop() }
        codec.release()
        track.release()
    }
}
