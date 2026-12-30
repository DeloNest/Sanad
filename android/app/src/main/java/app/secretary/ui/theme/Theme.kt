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

enum class SanadGlassStyle(val prefValue: String) {
    VISION("vision"),
    BENTO("bento"),
    LIGHT("light");

    companion object {
        fun fromPref(value: String?): SanadGlassStyle =
            entries.firstOrNull { it.prefValue == value } ?: VISION
    }
}

enum class SanadFontChoice(val prefValue: String) {
    IBM_PLEX("ibm"),
    CAIRO("cairo");

    companion object {
        fun fromPref(value: String?): SanadFontChoice =
            entries.firstOrNull { it.prefValue == value } ?: CAIRO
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
data class SanadGlassChrome(
    val ambientStart: Color,
    val ambientMid: Color,
    val ambientEnd: Color,
    val cardFill: Color,
    val cardBorder: Color,
    val specularTop: Color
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

private val VisionGlassChrome = SanadGlassChrome(
    ambientStart = Color(0xFF2B2420),
    ambientMid = Color(0xFF18191D),
    ambientEnd = Color(0xFF1E2329),
    cardFill = Color(0x14FFFFFF),
    cardBorder = Color(0x26FFFFFF),
    specularTop = Color(0x38FFFFFF)
)

private val BentoGlassChrome = SanadGlassChrome(
    ambientStart = Color(0xFF0A1417),
    ambientMid = Color(0xFF090B0F),
    ambientEnd = Color(0xFF0F1A1B),
    cardFill = Color(0xCC1B1E24),
    cardBorder = Color(0x1FFFFFFF),
    specularTop = Color(0x2ED6F8F0)
)

private val LightGlassChrome = SanadGlassChrome(
    ambientStart = Color(0xFFE7F6F3),
    ambientMid = Color(0xFFEEF2F6),
    ambientEnd = Color(0xFFF6EDE4),
    cardFill = Color(0xB8FFFFFF),
    cardBorder = Color(0x180F172A),
    specularTop = Color(0xF5FFFFFF)
)

val LocalSanadElevation = staticCompositionLocalOf { SanadElevation() }
val LocalSanadSemanticColors = staticCompositionLocalOf { DarkSemanticColors }
val LocalSanadGlassChrome = staticCompositionLocalOf { VisionGlassChrome }

private val VisionDarkColorScheme = darkColorScheme(
    primary = VisionDarkPrimary,
    onPrimary = VisionDarkOnPrimary,
    primaryContainer = VisionDarkPrimaryContainer,
    onPrimaryContainer = VisionDarkOnPrimaryContainer,
    secondary = VisionDarkSecondary,
    onSecondary = VisionDarkOnSecondary,
    secondaryContainer = VisionDarkSecondaryContainer,
    onSecondaryContainer = VisionDarkOnSecondaryContainer,
    tertiary = VisionDarkTertiary,
    onTertiary = VisionDarkOnTertiary,
    tertiaryContainer = VisionDarkTertiaryContainer,
    onTertiaryContainer = VisionDarkOnTertiaryContainer,
    background = VisionDarkBackground,
    onBackground = VisionDarkOnBackground,
    surface = VisionDarkSurface,
    onSurface = VisionDarkOnSurface,
    surfaceVariant = VisionDarkSurfaceVariant,
    onSurfaceVariant = VisionDarkOnSurfaceVariant,
    outline = VisionDarkOutline,
    outlineVariant = VisionDarkOutlineVariant,
    error = VisionDarkError,
    onError = VisionDarkOnError,
    errorContainer = VisionDarkErrorContainer,
    onErrorContainer = VisionDarkOnErrorContainer
)

private val BentoDarkColorScheme = darkColorScheme(
    primary = BentoDarkPrimary,
    onPrimary = BentoDarkOnPrimary,
    primaryContainer = BentoDarkPrimaryContainer,
    onPrimaryContainer = BentoDarkOnPrimaryContainer,
    secondary = BentoDarkSecondary,
    onSecondary = BentoDarkOnSecondary,
    secondaryContainer = BentoDarkSecondaryContainer,
    onSecondaryContainer = BentoDarkOnSecondaryContainer,
    tertiary = BentoDarkTertiary,
    onTertiary = BentoDarkOnTertiary,
    tertiaryContainer = BentoDarkTertiaryContainer,
    onTertiaryContainer = BentoDarkOnTertiaryContainer,
    background = BentoDarkBackground,
    onBackground = BentoDarkOnBackground,
    surface = BentoDarkSurface,
    onSurface = BentoDarkOnSurface,
    surfaceVariant = BentoDarkSurfaceVariant,
    onSurfaceVariant = BentoDarkOnSurfaceVariant,
    outline = BentoDarkOutline,
    outlineVariant = BentoDarkOutlineVariant,
    error = BentoDarkError,
    onError = BentoDarkOnError,
    errorContainer = BentoDarkErrorContainer,
    onErrorContainer = BentoDarkOnErrorContainer
)

private val LightFrostColorScheme = lightColorScheme(
    primary = LightFrostPrimary,
    onPrimary = LightFrostOnPrimary,
    primaryContainer = LightFrostPrimaryContainer,
    onPrimaryContainer = LightFrostOnPrimaryContainer,
    secondary = LightFrostSecondary,
    onSecondary = LightFrostOnSecondary,
    secondaryContainer = LightFrostSecondaryContainer,
    onSecondaryContainer = LightFrostOnSecondaryContainer,
    tertiary = LightFrostTertiary,
    onTertiary = LightFrostOnTertiary,
    tertiaryContainer = LightFrostTertiaryContainer,
    onTertiaryContainer = LightFrostOnTertiaryContainer,
    background = LightFrostBackground,
    onBackground = LightFrostOnBackground,
    surface = LightFrostSurface,
    onSurface = LightFrostOnSurface,
    surfaceVariant = LightFrostSurfaceVariant,
    onSurfaceVariant = LightFrostOnSurfaceVariant,
    outline = LightFrostOutline,
    outlineVariant = LightFrostOutlineVariant,
    error = LightFrostError,
    onError = LightFrostOnError,
    errorContainer = LightFrostErrorContainer,
    onErrorContainer = LightFrostOnErrorContainer
)

@Composable
fun SanadTheme(
    darkTheme: Boolean = true,
    themeMode: SanadThemeMode? = null,
    glassStyle: SanadGlassStyle = SanadGlassStyle.VISION,
    fontChoice: SanadFontChoice = SanadFontChoice.CAIRO,
    dynamicColor: Boolean = false,
    content: @Composable () -> Unit
) {
    val resolvedStyle = when {
        themeMode == SanadThemeMode.LIGHT -> SanadGlassStyle.LIGHT
        themeMode == SanadThemeMode.SYSTEM && !isSystemInDarkTheme() -> SanadGlassStyle.LIGHT
        themeMode == null && !darkTheme -> SanadGlassStyle.LIGHT
        else -> glassStyle
    }
    val resolvedDark = resolvedStyle != SanadGlassStyle.LIGHT
    val colorScheme = when (resolvedStyle) {
        SanadGlassStyle.VISION -> VisionDarkColorScheme
        SanadGlassStyle.BENTO -> BentoDarkColorScheme
        SanadGlassStyle.LIGHT -> LightFrostColorScheme
    }
    val glassChrome = when (resolvedStyle) {
        SanadGlassStyle.VISION -> VisionGlassChrome
        SanadGlassStyle.BENTO -> BentoGlassChrome
        SanadGlassStyle.LIGHT -> LightGlassChrome
    }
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
        LocalSanadSemanticColors provides semanticColors,
        LocalSanadGlassChrome provides glassChrome
    ) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = sanadTypography(fontFamily),
            shapes = SanadShapes,
            content = content
        )
    }
}
