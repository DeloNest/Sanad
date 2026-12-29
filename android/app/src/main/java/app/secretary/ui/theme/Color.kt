package app.secretary.ui.theme

import androidx.compose.ui.graphics.Color

// ==========================================
// Zen Inspired Theme (tweakcn: cmlm03etv000204lh15608kec)
// القيم المحوّلة بدقة من OKLCH إلى sRGB للوضعين الفاتح والداكن
// ==========================================

// الوضع الفاتح (Zen Inspired Light)
val LightPrimary = Color(0xFF2E2E2E)            // oklch(0.3012 0 0)
val LightOnPrimary = Color(0xFFE6E4D7)          // oklch(0.9169 0.0175 99.6160)
val LightPrimaryContainer = Color(0xFFD8D2C4)   // oklch(0.8647 0.0201 87.5232)
val LightOnPrimaryContainer = Color(0xFF2E2E2E)

val LightSecondary = Color(0xFF5E5A52)          // oklch(0.4688 0.0136 84.5932)
val LightOnSecondary = Color(0xFFF4EFE4)
val LightSecondaryContainer = Color(0xFFD8D2C4) // oklch(0.8647 0.0201 87.5232)
val LightOnSecondaryContainer = Color(0xFF2E2E2E)

val LightTertiary = Color(0xFFF26A4B)           // chart-1: oklch(0.6863 0.1743 34.2614)
val LightOnTertiary = Color(0xFFFFFFFF)
val LightTertiaryContainer = Color(0xFFE6E4D7)  // accent
val LightOnTertiaryContainer = Color(0xFF2E2E2E)

val LightBackground = Color(0xFFE9E4D8)         // oklch(0.9195 0.0169 88.0030)
val LightOnBackground = Color(0xFF1E1E1E)       // oklch(0.2350 0 0)
val LightSurface = Color(0xFFF4EFE4)            // card: oklch(0.9530 0.0156 86.4257)
val LightOnSurface = Color(0xFF1E1E1E)
val LightSurfaceVariant = Color(0xFFE3DDCF)     // sidebar: oklch(0.8985 0.0199 87.5195)
val LightOnSurfaceVariant = Color(0xFF5E5A52)   // muted-foreground
val LightSurfaceContainer = Color(0xFFCFC8B8)   // muted: oklch(0.8340 0.0232 87.1630)

val LightOutline = Color(0xFFD2CBBB)            // border: oklch(0.8434 0.0231 87.1621)
val LightOutlineVariant = Color(0xFFD8D2C4)
val LightError = Color(0xFFDC2626)              // destructive: oklch(0.5771 0.2152 27.3250)
val LightOnError = Color(0xFFFFFFFF)
val LightErrorContainer = Color(0xFFFEE2E2)
val LightOnErrorContainer = Color(0xFFDC2626)

// الوضع الداكن (Zen Inspired Dark)
val DarkPrimary = Color(0xFFD1CFC0)             // oklch(0.8520 0.0205 100.6306)
val DarkOnPrimary = Color(0xFF363636)           // oklch(0.3329 0 0)
val DarkPrimaryContainer = Color(0xFF222222)    // secondary: oklch(0.2520 0 0)
val DarkOnPrimaryContainer = Color(0xFFD1CFC0)

val DarkSecondary = Color(0xFF8E8A83)           // muted-foreground: oklch(0.6348 0.0113 81.7875)
val DarkOnSecondary = Color(0xFF141414)
val DarkSecondaryContainer = Color(0xFF222222)  // secondary
val DarkOnSecondaryContainer = Color(0xFFD1CFC0)

val DarkTertiary = Color(0xFFF26A4B)            // chart-1: oklch(0.6863 0.1743 34.2614)
val DarkOnTertiary = Color(0xFF141414)
val DarkTertiaryContainer = Color(0xFF363636)   // accent: oklch(0.3329 0 0)
val DarkOnTertiaryContainer = Color(0xFFD1CFC0)

val DarkBackground = Color(0xFF141414)          // oklch(0.1913 0 0)
val DarkOnBackground = Color(0xFFE8E3DA)        // oklch(0.9173 0.0133 82.4015)
val DarkSurface = Color(0xFF1C1C1C)             // card: oklch(0.2264 0 0)
val DarkOnSurface = Color(0xFFE8E3DA)
val DarkSurfaceVariant = Color(0xFF101010)      // sidebar: oklch(0.1730 0 0)
val DarkOnSurfaceVariant = Color(0xFF8E8A83)    // muted-foreground
val DarkSurfaceContainer = Color(0xFF2A2A2A)    // muted: oklch(0.2850 0 0)

val DarkOutline = Color(0xFF363636)             // accent/strong border
val DarkOutlineVariant = Color(0xFF2C2C2C)      // border: oklch(0.2931 0 0)
val DarkError = Color(0xFFEF4444)               // destructive: oklch(0.6368 0.2078 25.3313)
val DarkOnError = Color(0xFFFFFFFF)
val DarkErrorContainer = Color(0xFF2E1616)
val DarkOnErrorContainer = Color(0xFFEF4444)

// ألوان الحالات الدلالية للوضعين الفاتح والداكن (متوافقة مع WCAG AA و Zen Inspired)
val LightStatusSuccess = Color(0xFF2D7A56)
val LightStatusSuccessContainer = Color(0xFFDCEBE2)
val LightStatusWarning = Color(0xFFA86A14)
val LightStatusWarningContainer = Color(0xFFF3E7D2)
val LightStatusCritical = Color(0xFFDC2626)
val LightStatusCriticalContainer = Color(0xFFFBE2E2)
val LightStatusInfo = Color(0xFF2C6A99)
val LightStatusInfoContainer = Color(0xFFDCE8F2)

val DarkStatusSuccess = Color(0xFF63BA8D)
val DarkStatusSuccessContainer = Color(0xFF15291E)
val DarkStatusWarning = Color(0xFFDCAA5C)
val DarkStatusWarningContainer = Color(0xFF2A2113)
val DarkStatusCritical = Color(0xFFEF4444)
val DarkStatusCriticalContainer = Color(0xFF2E1616)
val DarkStatusInfo = Color(0xFF6DA8D6)
val DarkStatusInfoContainer = Color(0xFF142430)

// ثوابت التوافق العكسي (يُفضّل استخدام LocalSanadSemanticColors.current)
val StatusSuccess = DarkStatusSuccess
val StatusSuccessContainer = DarkStatusSuccessContainer
val StatusWarning = DarkStatusWarning
val StatusWarningContainer = DarkStatusWarningContainer
val StatusCritical = DarkStatusCritical
val StatusCriticalContainer = DarkStatusCriticalContainer
