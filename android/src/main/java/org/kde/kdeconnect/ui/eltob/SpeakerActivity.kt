/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.Manifest
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.kde.kdeconnect.KdeConnect
import org.kde.kdeconnect.ui.compose.Eltob
import org.kde.kdeconnect.ui.compose.KdeTheme
import org.kde.kdeconnect_tp.R

/** Caixa de som: o som do PC neste celular, ou o deste celular no PC. */
class SpeakerActivity : ComponentActivity() {
    private val deviceId by lazy { intent.getStringExtra(DEVICE)!! }
    private var route by mutableStateOf<Route?>(null)
    private var note by mutableStateOf("")

    private val permission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) choose(Route.BLUETOOTH) else note = "Sem a permissão de dispositivos próximos, o Bluetooth não funciona."
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        route = SpeakerLink.route(this)
        setContent {
            KdeTheme(this) { SpeakerScreen() }
        }
    }

    private fun choose(next: Route?) {
        if (next == Route.BLUETOOTH && !SpeakerLink.canUseBluetooth(this)) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) permission.launch(Manifest.permission.BLUETOOTH_CONNECT)
            return
        }
        note = ""
        route = next
        SpeakerLink.setRoute(this, next)
        if (SpeakerService.status.on) SpeakerService.start(this, deviceId)      // troca de caminho na hora
    }

    private fun cast(on: Boolean) {
        if (on) SpeakerService.stop(this)              // com os dois sentidos ligados o som daria voltas
        note = if (on) "Pedindo ao PC…" else ""
        SpeakerLink.cast(applicationContext, deviceId, on) { error ->
            runOnUiThread { note = error ?: if (on) "O PC vai tocar o som deste celular." else "O som voltou para este celular." }
        }
    }

    @Composable
    private fun SpeakerScreen() {
        val status = SpeakerService.status
        EltobPage {
            Header(
                R.drawable.ic_eltob_speaker, "Caixa de som", KdeConnect.getInstance().getDevice(deviceId)?.name ?: "PC",
                if (status.route != null) "TOCANDO" else null,
            )
            SectionCard("Som do PC neste celular", status.route?.label.orEmpty()) {
                if (status.route != null) {
                    Text(status.delay?.let { "$it ms" } ?: "–", fontSize = 22.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace)
                    Text("Atraso estimado. Ajusta-se sozinho à conexão.", fontSize = 12.sp, color = Eltob.Sub)
                } else {
                    Text(
                        status.text.ifEmpty { "O PC fica mudo e o que tocar nele sai aqui, mesmo com a tela apagada." },
                        fontSize = 13.sp, color = Eltob.Sub,
                    )
                }
                if (status.on) {
                    EltobButton("Parar", kind = Kind.Danger) { SpeakerService.stop(this@SpeakerActivity) }
                } else {
                    EltobButton("Começar", kind = Kind.Primary, icon = R.drawable.ic_eltob_speaker) {
                        note = ""
                        SpeakerService.start(this@SpeakerActivity, deviceId)
                    }
                }
            }
            SectionCard("Conexão") {
                (listOf(null) + Route.entries).chunked(2).forEach { pair ->
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        pair.forEach { option ->
                            EltobButton(
                                option?.label ?: "Automática", Modifier.weight(1f),
                                if (option == route) Kind.Primary else Kind.Secondary,
                            ) { choose(option) }
                        }
                    }
                }
                Text(
                    "Automática tenta USB, depois Wi-Fi, depois Bluetooth. O cabo tem o menor atraso; o Bluetooth, o maior.",
                    fontSize = 12.sp, color = Eltob.Sub,
                )
            }
            SectionCard("Som deste celular no PC") {
                Text("Este celular fica mudo e o PC toca tudo o que sair dele.", fontSize = 13.sp, color = Eltob.Sub)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    EltobButton("Tocar no PC", Modifier.weight(1f)) { cast(true) }
                    EltobButton("Parar", Modifier.weight(1f)) { cast(false) }
                }
            }
            if (note.isNotEmpty()) Text(note, fontSize = 13.sp, color = Eltob.Sub)
        }
    }

    companion object {
        private const val DEVICE = "deviceId"

        fun intent(context: Context, deviceId: String): Intent =
            Intent(context, SpeakerActivity::class.java).putExtra(DEVICE, deviceId)
    }
}
