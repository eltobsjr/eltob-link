/*
 * SPDX-FileCopyrightText: 2026 Saul Cintero Chocarro <scintero@gmail.com>
 *
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */

package org.kde.kdeconnect.ui.compose.screen.pairing

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.kde.kdeconnect.extensions.safeDrawingBottomPadding
import org.kde.kdeconnect.ui.compose.Eltob
import org.kde.kdeconnect.ui.compose.model.device.DeviceUiModel
import org.kde.kdeconnect.ui.eltob.Badge
import org.kde.kdeconnect.ui.eltob.EltobButton
import org.kde.kdeconnect.ui.eltob.ItemRow
import org.kde.kdeconnect.ui.eltob.Kind
import org.kde.kdeconnect.ui.eltob.SectionCard
import org.kde.kdeconnect_tp.R

/** «Procurar o PC»: o que está na rede, o que já foi pareado e o atalho para adicionar pelo IP. */
@Composable
fun PairingScreen(
    uiState: PairingUiState,
    onClick: (String) -> Unit,
    onWifiSettingsClick: () -> Unit = {},
    onNotificationSettingsClick: () -> Unit = {},
    onLocalNetworkPermissionClick: () -> Unit = {},
    onRefresh: () -> Unit = {},
    onAddByIp: () -> Unit = {},
) {
    Surface(Modifier.fillMaxSize()) {
        PullToRefreshBox(isRefreshing = uiState.isRefreshing, onRefresh = onRefresh) {
            Column(
                Modifier.fillMaxSize().verticalScroll(rememberScrollState())
                    .padding(safeDrawingBottomPadding()).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text("Escolha o seu PC", fontSize = 13.sp, color = Eltob.Sub)

                // o que impede de achar o PC vem antes de tudo
                if (!uiState.hasLocalNetworkPermission) {
                    Warning(stringResource(R.string.pairing_missing_local_network_permission), onLocalNetworkPermissionClick)
                }
                if (!uiState.hasNotificationsPermission) {
                    Warning(stringResource(R.string.no_notifications), onNotificationSettingsClick)
                }
                val reachable = uiState.available.isNotEmpty() || uiState.connected.isNotEmpty()
                if (!reachable && !uiState.isWifiAvailable) Warning(stringResource(R.string.no_wifi), onWifiSettingsClick)
                else if (!uiState.isTrustedNetwork) Warning(stringResource(R.string.on_non_trusted_message))
                if (uiState.hasDuplicateNames) Warning(stringResource(R.string.pairing_duplicate_names))

                if (uiState.connected.isNotEmpty()) Devices("Conectados", uiState.connected, onClick, "Abrir")
                SectionCard("Na sua rede", if (uiState.isRefreshing) "procurando…" else "") {
                    if (uiState.available.isEmpty()) {
                        Text("Nenhum PC encontrado ainda.", fontSize = 13.sp, color = Eltob.Sub)
                    }
                    uiState.available.forEach { Item(it, onClick, "Parear") }
                }
                if (uiState.remembered.isNotEmpty()) Devices("Já pareados", uiState.remembered, onClick, null)

                SectionCard("Não apareceu?") {
                    Text(
                        "Os dois precisam estar na mesma rede. Fora de casa, ligue o Tailscale e digite o endereço do PC.",
                        fontSize = 13.sp, color = Eltob.Sub,
                    )
                    EltobButton("Adicionar pelo IP", onClick = onAddByIp)
                }
                EltobButton("Atualizar", onClick = onRefresh)
            }
        }
    }
}

@Composable
private fun Warning(text: String, onClick: (() -> Unit)? = null) {
    val modifier = Modifier.fillMaxWidth().let { if (onClick != null) it.clickable(onClick = onClick) else it }
    Text(text, fontSize = 13.sp, color = Eltob.Warn, modifier = modifier.padding(vertical = 4.dp))
}

@Composable
private fun Devices(title: String, devices: List<DeviceUiModel>, onClick: (String) -> Unit, action: String?) {
    SectionCard(title) { devices.forEach { Item(it, onClick, action) } }
}

@Composable
private fun Item(device: DeviceUiModel, onClick: (String) -> Unit, action: String?) {
    val problem = if (device.summaryRes > 0) stringResource(device.summaryRes) else null
    Column(Modifier.fillMaxWidth().clickable { onClick(device.id) }) {
        ItemRow(
            if (device.icon > 0) device.icon else R.drawable.ic_eltob_pc, device.name,
            problem ?: if (device.isReachable) "Toque para abrir" else "Fora de alcance",
        ) {
            if (!device.isReachable) Badge("OFFLINE", Eltob.Warn)
            else action?.let { EltobButton(it, Modifier, Kind.Primary) { onClick(device.id) } }
        }
    }
}
