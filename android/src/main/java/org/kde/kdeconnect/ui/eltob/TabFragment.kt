/*
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */
package org.kde.kdeconnect.ui.eltob

import android.content.ClipData
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.ui.platform.ComposeView
import androidx.fragment.app.Fragment
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import org.kde.kdeconnect.KdeConnect
import org.kde.kdeconnect.plugins.share.SharePlugin
import org.kde.kdeconnect.ui.MainActivity
import org.kde.kdeconnect.ui.PluginSettingsActivity
import org.kde.kdeconnect.ui.TrustedNetworksActivity
import org.kde.kdeconnect.ui.compose.KdeTheme

/** Abas Enviar, Controle e Ajustes. A aba Início é o DeviceFragment. */
class TabFragment : Fragment() {

    private val deviceId by lazy { requireArguments().getString(ID)!! }
    private val device get() = KdeConnect.getInstance().getDevice(deviceId)

    private val picker = registerForActivityResult(ActivityResultContracts.GetMultipleContents()) { uris -> send(uris) }

    private fun send(uris: List<Uri>) {
        if (uris.isEmpty()) return
        val share = device?.loadedPlugins?.get("SharePlugin") as? SharePlugin ?: return
        val intent = Intent(Intent.ACTION_SEND_MULTIPLE).apply {
            putParcelableArrayListExtra(Intent.EXTRA_STREAM, ArrayList(uris))
            clipData = ClipData.newRawUri(null, uris.first())
        }
        share.share(intent)
        Toast.makeText(requireContext(), "Enviando ${uris.size} arquivo(s)", Toast.LENGTH_SHORT).show()
    }

    private fun askText() {
        val input = EditText(requireContext())
        MaterialAlertDialogBuilder(requireContext())
            .setTitle("Link ou texto para o PC")
            .setView(input)
            .setNegativeButton("Cancelar", null)
            .setPositiveButton("Enviar") { _, _ ->
                val share = device?.loadedPlugins?.get("SharePlugin") as? SharePlugin
                val text = input.text.toString().trim()
                if (share != null && text.isNotEmpty()) {
                    share.share(Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_TEXT, text))
                }
            }
            .show()
    }

    private fun confirmUnpair() {
        MaterialAlertDialogBuilder(requireContext())
            .setTitle("Desparear este PC?")
            .setMessage("Para voltar a usar, será preciso parear de novo.")
            .setNegativeButton("Cancelar", null)
            .setPositiveButton("Desparear") { _, _ ->
                device?.unpair()
                (activity as MainActivity).onDeviceSelected(null)
            }
            .show()
    }

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, savedInstanceState: Bundle?): View =
        ComposeView(requireContext()).apply {
            setContent {
                KdeTheme(context) {
                    val device = device ?: return@KdeTheme
                    val main = activity as MainActivity
                    when (requireArguments().getString(TAB)) {
                        SEND -> SendScreen(device.name, { picker.launch("*/*") }, { picker.launch("image/*") }, ::askText)
                        CONTROL -> ControlScreen(device, { startActivity(RemoteActivity.intent(main, deviceId)) },
                            { startActivity(GamepadActivity.intent(main, deviceId)) }) {
                            device.loadedPlugins["MousePadPlugin"]?.getUiButtons()?.firstOrNull()?.onClick(main)
                        }
                        else -> SettingsScreen(
                            device,
                            onPluginSettings = { startActivity(PluginSettingsActivity.createIntent(main, deviceId)) },
                            onAppSettings = main::openAppSettings,
                            onTrustedNetworks = { startActivity(Intent(main, TrustedNetworksActivity::class.java)) },
                            onPairAnother = { main.onDeviceSelected(null) },
                            onAbout = main::openAbout,
                            onUnpair = ::confirmUnpair,
                        )
                    }
                }
            }
        }

    companion object {
        const val SEND = "send"
        const val CONTROL = "control"
        const val SETTINGS = "settings"
        private const val ID = "deviceId"
        private const val TAB = "tab"

        fun newInstance(deviceId: String, tab: String) = TabFragment().apply {
            arguments = Bundle().apply {
                putString(ID, deviceId)
                putString(TAB, tab)
            }
        }
    }
}
