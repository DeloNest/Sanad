package app.secretary.ui.theme

import android.app.Activity
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat

enum class SanadThemeMode(val prefValue: String) {
    SYSTEM("system"),
    DARK("dark"),
    LIGHT("light");

    companion object {
        fun fromPref(value: String?): SanadThemeMode =
            entries.firstOrNull { it.prefValue == value } ?: DARK
    }
}

enum class SanadFontChoice(val prefValue: String) {
    IBM_PLEX("ibm"),
    CAIRO("cairo");

    companion object {
        fun fromPref(value: String?): SanadFontChoice =
            entries.firstOrNull { it.prefValue == value } ?: IBM_PLEX
    }
}

@Immutable
data class SanadElevation(
    val none: Dp = 0.dp,
    val low: Dp = 2.dp,
    val medium: Dp = 4.dp,
    val high: Dp = 6.dp
)

@Immutable
data class SanadSemanticColors(
    val success: Color,
    val successContainer: Color,
    val warning: Color,
    val warningContainer: Color,
    val critical: Color,
    val criticalContainer: Color,
    val info: Color,
    val infoContainer: Color
)

private val LightSemanticColors = SanadSemanticColors(
    success = LightStatusSuccess,
    successContainer = LightStatusSuccessContainer,
    warning = LightStatusWarning,
    warningContainer = LightStatusWarningContainer,
    critical = LightStatusCritical,
    criticalContainer = LightStatusCriticalContainer,
    info = LightStatusInfo,
    infoContainer = LightStatusInfoContainer
)

private val DarkSemanticColors = SanadSemanticColors(
    success = DarkStatusSuccess,
    successContainer = DarkStatusSuccessContainer,
    warning = DarkStatusWarning,
    warningContainer = DarkStatusWarningContainer,
    critical = DarkStatusCritical,
    criticalContainer = DarkStatusCriticalContainer,
    info = DarkStatusInfo,
    infoContainer = DarkStatusInfoContainer
)

val LocalSanadElevation = staticCompositionLocalOf { SanadElevation() }
val LocalSanadSemanticColors = staticCompositionLocalOf { DarkSemanticColors }

// Zen Inspired Light ColorScheme
private val LightColorScheme = lightColorScheme(
    primary = LightPrimary,
    onPrimary = LightOnPrimary,
    primaryContainer = LightPrimaryContainer,
    onPrimaryContainer = LightOnPrimaryContainer,
    secondary = LightSecondary,
    onSecondary = LightOnSecondary,
    secondaryContainer = LightSecondaryContainer,
    onSecondaryContainer = LightOnSecondaryContainer,
    tertiary = LightTertiary,
    onTertiary = LightOnTertiary,
    tertiaryContainer = LightTertiaryContainer,
    onTertiaryContainer = LightOnTertiaryContainer,
    background = LightBackground,
    onBackground = LightOnBackground,
    surface = LightSurface,
    onSurface = LightOnSurface,
    surfaceVariant = LightSurfaceVariant,
    onSurfaceVariant = LightOnSurfaceVariant,
    outline = LightOutline,
    outlineVariant = LightOutlineVariant,
    error = LightError,
    onError = LightOnError,
    errorContainer = LightErrorContainer,
    onErrorContainer = LightOnErrorContainer
)

// Zen Inspired Dark ColorScheme
private val DarkColorScheme = darkColorScheme(
    primary = DarkPrimary,
    onPrimary = DarkOnPrimary,
    primaryContainer = DarkPrimaryContainer,
    onPrimaryContainer = DarkOnPrimaryContainer,
    secondary = DarkSecondary,
    onSecondary = DarkOnSecondary,
    secondaryContainer = DarkSecondaryContainer,
    onSecondaryContainer = DarkOnSecondaryContainer,
    tertiary = DarkTertiary,
    onTertiary = DarkOnTertiary,
    tertiaryContainer = DarkTertiaryContainer,
    onTertiaryContainer = DarkOnTertiaryContainer,
    background = DarkBackground,
    onBackground = DarkOnBackground,
    surface = DarkSurface,
    onSurface = DarkOnSurface,
    surfaceVariant = DarkSurfaceVariant,
    onSurfaceVariant = DarkOnSurfaceVariant,
    outline = DarkOutline,
    outlineVariant = DarkOutlineVariant,
    error = DarkError,
    onError = DarkOnError,
    errorContainer = DarkErrorContainer,
    onErrorContainer = DarkOnErrorContainer
)

@Composable
fun SanadTheme(
    darkTheme: Boolean = true,
    themeMode: SanadThemeMode? = null,
    fontChoice: SanadFontChoice = SanadFontChoice.IBM_PLEX,
    // Dynamic Color disabled intentionally so Zen Inspired identity stays exact across devices
    dynamicColor: Boolean = false,
    content: @Composable () -> Unit
) {
    val resolvedDark = when (themeMode) {
        SanadThemeMode.SYSTEM -> isSystemInDarkTheme()
        SanadThemeMode.DARK -> true
        SanadThemeMode.LIGHT -> false
        null -> darkTheme
    }
    val colorScheme = if (resolvedDark) DarkColorScheme else LightColorScheme
    val semanticColors = if (resolvedDark) DarkSemanticColors else LightSemanticColors
    val elevation = if (resolvedDark) {
        SanadElevation(0.dp, 2.dp, 4.dp, 6.dp)
    } else {
        SanadElevation(0.dp, 1.dp, 3.dp, 4.dp)
    }
    val fontFamily = when (fontChoice) {
        SanadFontChoice.IBM_PLEX -> SanadIbmPlexFontFamily
        SanadFontChoice.CAIRO -> SanadSansFontFamily
    }

    val view = LocalView.current
    if (!view.isInEditMode) {
        SideEffect {
            val window = (view.context as? Activity)?.window ?: return@SideEffect
            WindowCompat.getInsetsController(window, view).apply {
                isAppearanceLightStatusBars = !resolvedDark
                isAppearanceLightNavigationBars = !resolvedDark
            }
        }
    }

    CompositionLocalProvider(
        LocalSanadElevation provides elevation,
        LocalSanadSemanticColors provides semanticColors
    ) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = sanadTypography(fontFamily),
            shapes = SanadShapes,
            content = content
        )
    }
}
