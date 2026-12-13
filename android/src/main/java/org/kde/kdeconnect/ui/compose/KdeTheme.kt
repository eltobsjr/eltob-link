/*
 * SPDX-FileCopyrightText: 2024 Albert Vaca Cintora <albertvaka@gmail.com>
 *
 * SPDX-License-Identifier: GPL-2.0-only OR GPL-3.0-only OR LicenseRef-KDE-Accepted-GPL
 */

package org.kde.kdeconnect.ui.compose

import android.content.Context
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

/** Cores do Padrão Eltob (Catppuccin Macchiato, destaque azul). */
object Eltob {
    val Crust = Color(0xFF181926)
    val Mantle = Color(0xFF1e2030)
    val Base = Color(0xFF24273a)
    val Surface0 = Color(0xFF363a4f)
    val Surface1 = Color(0xFF494d64)
    val Surface2 = Color(0xFF5b6078)
    val Overlay = Color(0xFF6e738d)
    val Sub = Color(0xFFa5adcb)
    val Text = Color(0xFFcad3f5)
    val Accent = Color(0xFF8aadf4)
    val Ok = Color(0xFFa6da95)
    val Warn = Color(0xFFeed49f)
    val Crit = Color(0xFFed8796)
}

private val EltobScheme = darkColorScheme(
    primary = Eltob.Accent, onPrimary = Eltob.Crust, primaryContainer = Eltob.Surface1, onPrimaryContainer = Eltob.Text,
    secondary = Eltob.Accent, onSecondary = Eltob.Crust, secondaryContainer = Eltob.Surface1, onSecondaryContainer = Eltob.Text,
    tertiary = Eltob.Ok, onTertiary = Eltob.Crust,
    background = Eltob.Base, onBackground = Eltob.Text, surface = Eltob.Base, onSurface = Eltob.Text,
    surfaceVariant = Eltob.Surface0, onSurfaceVariant = Eltob.Sub,
    surfaceContainerLowest = Eltob.Crust, surfaceContainerLow = Eltob.Mantle, surfaceContainer = Eltob.Mantle,
    surfaceContainerHigh = Eltob.Surface0, surfaceContainerHighest = Eltob.Surface0,
    outline = Eltob.Surface2, outlineVariant = Eltob.Surface1, error = Eltob.Crit, onError = Eltob.Crust,
)

@Composable
fun KdeTheme(context : Context, content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = EltobScheme,
        shapes = Shapes(small = RoundedCornerShape(12.dp), medium = RoundedCornerShape(16.dp), large = RoundedCornerShape(24.dp)),
        content = content,
    )
}
