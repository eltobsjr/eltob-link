/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.app.Activity
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChange
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.kde.kdeconnect.Device
import org.kde.kdeconnect.plugins.Plugin
import org.kde.kdeconnect.plugins.battery.BatteryPlugin
import org.kde.kdeconnect.plugins.mousepad.MousePadPlugin
import org.kde.kdeconnect.plugins.mpris.MprisPlugin
import org.kde.kdeconnect.ui.compose.Eltob
import org.kde.kdeconnect_tp.R

/** Plugins que já têm lugar próprio nas telas; os demais aparecem em «Mais ações». */
private val PLACED = setOf("SharePlugin", "ClipboardPlugin", "FindRemoteDevicePlugin", "MousePadPlugin", "MprisPlugin")

private fun Device.button(key: String): Plugin.PluginUiButton? = loadedPlugins[key]?.getUiButtons()?.firstOrNull()

@Composable
private fun Tile(icon: Int, title: String, subtitle: String, modifier: Modifier, onClick: () -> Unit) {
    Card(onClick, modifier.heightIn(min = 96.dp), shape = RoundedCornerShape(16.dp)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Icon(painterResource(icon), null, tint = Eltob.Accent)
            Text(title, fontSize = 15.sp, fontWeight = FontWeight.Bold)
            Text(subtitle, fontSize = 12.sp, color = Eltob.Sub)
        }
    }
}

@Composable
private fun GroupTitle(text: String) {
    Text(text.uppercase(), fontSize = 11.sp, fontWeight = FontWeight.Bold, color = Eltob.Sub, modifier = Modifier.padding(top = 4.dp))
}

/** Um assunto do Início: título e os atalhos dois a dois; o que o PC não oferece fica de fora. */
@Composable
private fun TileGroup(title: String, vararg tiles: Triple<Int, Pair<String, String>, () -> Unit>?) {
    GroupTitle(title)
    tiles.filterNotNull().chunked(2).forEach { row ->
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            row.forEach { (icon, text, action) -> Tile(icon, text.first, text.second, Modifier.weight(1f), action) }
            if (row.size == 1) Box(Modifier.weight(1f))
        }
    }
}

@Composable
fun HomeScreen(device: Device, activity: Activity, phoneBattery: Int?, onControl: () -> Unit) {
    var debugOn by remember { mutableStateOf(Wireless.watching(activity)) }
    val pcBattery = (device.loadedPlugins["BatteryPlugin"] as? BatteryPlugin)?.remoteBatteryInfo?.currentCharge
    EltobPage {
        Header(R.drawable.ic_eltob_pc, device.name, "Na mesma rede", "CONECTADO")
        SectionCard("Bateria") {
            Row {
                listOf("Do PC" to pcBattery, "Deste celular" to phoneBattery).forEach { (label, value) ->
                    Column(Modifier.weight(1f)) {
                        Text(label, fontSize = 12.sp, color = Eltob.Sub)
                        Text(value?.let { "$it%" } ?: "–", fontSize = 22.sp, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace)
                    }
                }
            }
        }
        TileGroup(
            "Telas",
            Triple(R.drawable.ic_eltob_pc, "Tela do PC" to "Ver e controlar") { activity.startActivity(RemoteActivity.intent(activity, device.deviceId)) },
            Triple(R.drawable.ic_eltob_screen, "Segunda tela" to "Mais um monitor") { activity.startActivity(RemoteActivity.intent(activity, device.deviceId, second = true)) },
        )
        TileGroup(
            "Controlar o PC",
            device.loadedPlugins["MousePadPlugin"]?.let { Triple(R.drawable.ic_eltob_mouse, "Mouse e teclado" to "E o que está tocando", onControl) },
            Triple(R.drawable.ic_eltob_gamepad, "Controle de jogo" to "Como um de Xbox") { activity.startActivity(GamepadActivity.intent(activity, device.deviceId)) },
        )
        TileGroup(
            "Mais",
            Triple(R.drawable.ic_eltob_speaker, "Caixa de som" to "Do PC para cá, ou o contrário") { activity.startActivity(SpeakerActivity.intent(activity, device.deviceId)) },
            Triple(R.drawable.ic_eltob_terminal, "Terminal" to "Comandos no PC") { activity.startActivity(TerminalActivity.intent(activity, device.deviceId)) },
            device.loadedPlugins["FindRemoteDevicePlugin"]?.getUiMenuEntries()?.firstOrNull()?.let { e -> Triple(R.drawable.ic_eltob_bell, "Tocar o PC" to "Para achar o PC") { e.onClick(activity) } },
        )
        val share = device.button("SharePlugin")
        val clipboard = device.button("ClipboardPlugin")
        if (share != null || clipboard != null) {
            GroupTitle("Mandar para o PC")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                share?.let { EltobButton("Arquivo", Modifier.weight(1f), icon = R.drawable.ic_eltob_send) { it.onClick(activity) } }
                clipboard?.let { EltobButton("Copiado", Modifier.weight(1f), Kind.Primary, R.drawable.ic_eltob_clip) { it.onClick(activity) } }
            }
        }
        MediaCard(device)
        SectionCard("Este celular") {
            ItemRow(
                R.drawable.ic_eltob_phone, "Depuração por Wi-Fi",
                if (Wireless.allowed(activity)) "Religa sozinha ao trocar de rede" else "Falta a permissão dada pelo PC",
            ) {
                Switch(debugOn && Wireless.allowed(activity), enabled = Wireless.allowed(activity), onCheckedChange = {
                    debugOn = it
                    Wireless.setWatching(activity, it)
                })
            }
        }
        val more = device.loadedPlugins.filterKeys { it !in PLACED }.values.flatMap { it.getUiButtons() }
        // o que antes ficava no menu da barra de título
        val entries = device.loadedPlugins.filterKeys { it !in PLACED }.values.flatMap { it.getUiMenuEntries() }
            .filter { entry -> more.none { it.name == entry.name } }
        if (more.isNotEmpty() || entries.isNotEmpty()) {
            SectionCard("Mais ações") {
                more.forEach { button -> EltobButton(button.name) { button.onClick(activity) } }
                entries.forEach { entry -> EltobButton(entry.name) { entry.onClick(activity) } }
            }
        }
    }
}

@Composable
fun MediaCard(device: Device) {
    var tick by remember { mutableIntStateOf(0) }
    val mpris = device.loadedPlugins["MprisPlugin"] as? MprisPlugin ?: return
    DisposableEffect(mpris) {
        mpris.setPlayerListUpdatedHandler("eltob") { tick++ }
        mpris.setPlayerStatusUpdatedHandler("eltob") { tick++ }
        onDispose {
            mpris.removePlayerListUpdatedHandler("eltob")
            mpris.removePlayerStatusUpdatedHandler("eltob")
        }
    }
    val players = remember(tick) { mpris.playerList.mapNotNull { mpris.getPlayerStatus(it) } }
    val player = players.firstOrNull { it.isPlaying } ?: players.firstOrNull()
    SectionCard("Tocando no PC") {
        if (player == null) {
            Text("Nada tocando agora", fontSize = 13.sp, color = Eltob.Sub)
        } else {
            // tick entra na chave para o texto acompanhar a faixa
            val title = remember(tick) { player.title.ifEmpty { "Sem título" } }
            val artist = remember(tick) { player.artist }
            Text(title, fontSize = 15.sp, fontWeight = FontWeight.Bold, maxLines = 1)
            if (artist.isNotEmpty()) Text(artist, fontSize = 12.sp, color = Eltob.Sub, maxLines = 1)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                EltobButton("Anterior", Modifier.weight(1f)) { player.sendPrevious() }
                EltobButton(if (player.isPlaying) "Pausar" else "Tocar", Modifier.weight(1f)) { player.sendPlayPause() }
                EltobButton("Próxima", Modifier.weight(1f)) { player.sendNext() }
            }
        }
    }
}

@Composable
fun SendScreen(deviceName: String, onFiles: () -> Unit, onPhotos: () -> Unit, onText: () -> Unit) {
    EltobPage {
        Header(R.drawable.ic_eltob_send, "Enviar", "Para o PC $deviceName")
        Card(onFiles, Modifier.fillMaxWidth().heightIn(min = 144.dp), shape = RoundedCornerShape(16.dp)) {
            Column(Modifier.fillMaxWidth().padding(32.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(painterResource(R.drawable.ic_eltob_file), null, tint = Eltob.Accent)
                Text("Escolher arquivos", fontSize = 15.sp, fontWeight = FontWeight.Bold)
                Text("Vão para Downloads do PC", fontSize = 12.sp, color = Eltob.Sub)
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            EltobButton("Fotos", Modifier.weight(1f), onClick = onPhotos)
            EltobButton("Link ou texto", Modifier.weight(1f), onClick = onText)
        }
        SectionCard("Andamento") {
            Text("O progresso de cada envio aparece nas notificações do celular.", fontSize = 13.sp, color = Eltob.Sub)
        }
    }
}

/** Um dedo move o ponteiro, toque clica, dois dedos rolam. */
private fun Modifier.touchpad(mouse: MousePadPlugin) = pointerInput(mouse) {
    awaitEachGesture {
        val down = awaitFirstDown()
        var fingers = 1
        var travel = 0f
        var upTime = down.uptimeMillis
        while (true) {
            val event = awaitPointerEvent()
            val pressed = event.changes.filter { it.pressed }
            if (pressed.isEmpty()) {
                upTime = event.changes.first().uptimeMillis
                break
            }
            fingers = maxOf(fingers, pressed.size)
            val delta = pressed.first().positionChange()
            travel += delta.getDistance()
            if (fingers > 1) {
                mouse.sendScroll(delta.x / density.toDouble(), delta.y / density.toDouble())
            } else if (travel > viewConfiguration.touchSlop) {
                mouse.sendMouseDelta(delta.x / density * 2f, delta.y / density * 2f)
            }
            event.changes.forEach { it.consume() }
        }
        if (travel <= viewConfiguration.touchSlop && upTime - down.uptimeMillis < 300) {
            if (fingers > 1) mouse.sendRightClick() else mouse.sendLeftClick()
        }
    }
}

@Composable
fun ControlScreen(device: Device, onScreen: () -> Unit, onGamepad: () -> Unit, onKeyboard: () -> Unit) {
    val mouse = device.loadedPlugins["MousePadPlugin"] as? MousePadPlugin
    EltobPage(scroll = false) {
        Header(R.drawable.ic_eltob_mouse, "Controle", "Mouse, teclado e mídia do PC")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            EltobButton("Ver a tela do PC", Modifier.weight(1f), Kind.Primary, onClick = onScreen)
            EltobButton("Controle de jogo", Modifier.weight(1f), onClick = onGamepad)
        }
        if (mouse == null) {
            Text("O controle do PC está desligado nos ajustes deste PC.", fontSize = 13.sp, color = Eltob.Sub)
            return@EltobPage
        }
        Box(
            Modifier.weight(1f).fillMaxWidth()
                .background(Eltob.Crust, RoundedCornerShape(16.dp))
                .border(BorderStroke(1.dp, Eltob.Text.copy(alpha = 0.10f)), RoundedCornerShape(16.dp))
                .touchpad(mouse),
            contentAlignment = Alignment.Center,
        ) {
            Text("Arraste para mover o ponteiro\nToque para clicar · dois dedos para rolar", fontSize = 13.sp, color = Eltob.Sub, textAlign = TextAlign.Center)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            EltobButton("Botão esquerdo", Modifier.weight(1f)) { mouse.sendLeftClick() }
            EltobButton("Botão direito", Modifier.weight(1f)) { mouse.sendRightClick() }
        }
        MediaCard(device)
        EltobButton("Abrir teclado", onClick = onKeyboard)
    }
}

private val SHARED = listOf(
    Triple("NotificationsPlugin", R.drawable.ic_eltob_bell, "Notificações" to "Mostrar no PC"),
    Triple("SMSPlugin", R.drawable.ic_eltob_msg, "Mensagens" to "SMS no PC"),
    Triple("SftpPlugin", R.drawable.ic_eltob_file, "Arquivos e fotos" to "Ver pelo PC"),
    Triple("ClipboardPlugin", R.drawable.ic_eltob_clip, "Área de transferência" to "Receber o que o PC copiar"),
)

@Composable
fun SettingsScreen(
    device: Device,
    onPluginSettings: () -> Unit,
    onAppSettings: () -> Unit,
    onTrustedNetworks: () -> Unit,
    onPairAnother: () -> Unit,
    onAbout: () -> Unit,
    onUnpair: () -> Unit,
) {
    var tick by remember { mutableIntStateOf(0) }
    EltobPage {
        Header(R.drawable.ic_eltob_gear, "Ajustes", "Eltob Link")
        SectionCard("O que compartilhar") {
            SHARED.forEach { (key, icon, text) ->
                ItemRow(icon, text.first, text.second) {
                    val enabled = remember(tick) { device.isPluginEnabled(key) }
                    Switch(enabled, onCheckedChange = { device.setPluginEnabled(key, it); tick++ })
                }
            }
            EltobButton("Todas as funções", onClick = onPluginSettings)
        }
        SectionCard("App") {
            EltobButton("Ajustes do app", onClick = onAppSettings)
            EltobButton("Redes confiáveis", onClick = onTrustedNetworks)
            EltobButton("Parear outro PC", onClick = onPairAnother)
            EltobButton("Sobre e créditos", onClick = onAbout)
        }
        SectionCard("PC pareado") {
            ItemRow(R.drawable.ic_eltob_pc, device.name, "Pareado") { Badge("CONECTADO", Eltob.Ok) }
            EltobButton("Desparear", kind = Kind.Danger, onClick = onUnpair)
        }
    }
}

data class PermissionItem(val icon: Int, val title: String, val subtitle: String, val granted: Boolean, val grant: () -> Unit)

@Composable
fun PermissionsScreen(items: List<PermissionItem>, onContinue: () -> Unit) {
    val missing = items.count { !it.granted }
    EltobPage {
        Header(R.drawable.ic_eltob_check, "Permissões", if (missing == 1) "Falta 1 de ${items.size}" else "Faltam $missing de ${items.size}")
        LinearProgressIndicator({ (items.size - missing).toFloat() / items.size }, Modifier.fillMaxWidth())
        SectionCard("Falta liberar") {
            items.filter { !it.granted }.forEach { item ->
                ItemRow(item.icon, item.title, item.subtitle) { Badge("FALTA", Eltob.Warn) }
                EltobButton("Liberar ${item.title.lowercase()}", kind = Kind.Primary, onClick = item.grant)
            }
        }
        if (missing < items.size) {
            SectionCard("Liberadas") {
                items.filter { it.granted }.forEach { item ->
                    ItemRow(item.icon, item.title, item.subtitle) { Badge("OK", Eltob.Ok) }
                }
            }
        }
        EltobButton("Continuar", onClick = onContinue)
    }
}
