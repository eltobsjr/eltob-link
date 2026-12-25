/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.media.MediaCodec
import android.media.MediaFormat
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** Pacotes Opus de 48 kHz estéreo para PCM de 16 bits. Usar sempre da mesma thread. */
class OpusDecoder(private val decoded: (ByteBuffer, Int) -> Unit) {
    private val codec = MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_AUDIO_OPUS)
    private val info = MediaCodec.BufferInfo()

    init {
        val format = MediaFormat.createAudioFormat(MediaFormat.MIMETYPE_AUDIO_OPUS, SOUND_RATE, SOUND_CHANNELS)
        // cabeçalho OpusHead e, em nanossegundos, o pre-skip e o seek pre-roll
        val head = ByteBuffer.allocate(19).order(ByteOrder.LITTLE_ENDIAN)
            .put("OpusHead".toByteArray()).put(1).put(SOUND_CHANNELS.toByte()).putShort(0).putInt(SOUND_RATE).putShort(0).put(0)
        head.flip()
        format.setByteBuffer("csd-0", head)
        format.setByteBuffer("csd-1", nanos(0))
        format.setByteBuffer("csd-2", nanos(80_000_000))
        codec.configure(format, null, null, 0)
        codec.start()
    }

    private fun nanos(value: Long): ByteBuffer =
        ByteBuffer.allocate(8).order(ByteOrder.nativeOrder()).putLong(value).apply { flip() }

    fun decode(packet: ByteArray) {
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
            codec.getOutputBuffer(output)?.let { decoded(it, info.size) }
            codec.releaseOutputBuffer(output, false)
        }
    }

    fun release() {
        runCatching { codec.stop() }
        codec.release()
    }
}
