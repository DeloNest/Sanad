package app.secretary

import app.secretary.ui.theme.SanadFontChoice
import app.secretary.ui.theme.SanadThemeMode
import app.secretary.widget.SanadQuickWidgetProvider
import org.junit.Assert.assertEquals
import org.junit.Test

class SanadThemeAndConfigTest {

    @Test
    fun themeModeResolvesPreferencesSafely() {
        assertEquals(SanadThemeMode.SYSTEM, SanadThemeMode.fromPref("system"))
        assertEquals(SanadThemeMode.DARK, SanadThemeMode.fromPref("dark"))
        assertEquals(SanadThemeMode.LIGHT, SanadThemeMode.fromPref("light"))
        assertEquals(SanadThemeMode.DARK, SanadThemeMode.fromPref(null))
        assertEquals(SanadThemeMode.DARK, SanadThemeMode.fromPref("unknown_value"))
    }

    @Test
    fun fontChoiceResolvesPreferencesSafely() {
        assertEquals(SanadFontChoice.IBM_PLEX, SanadFontChoice.fromPref("ibm"))
        assertEquals(SanadFontChoice.CAIRO, SanadFontChoice.fromPref("cairo"))
        assertEquals(SanadFontChoice.IBM_PLEX, SanadFontChoice.fromPref(null))
        assertEquals(SanadFontChoice.IBM_PLEX, SanadFontChoice.fromPref("comic_sans"))
    }

    @Test
    fun widgetActionConstantsAreStable() {
        assertEquals("sanad_widget_action", SanadQuickWidgetProvider.EXTRA_WIDGET_ACTION)
        assertEquals("chat", SanadQuickWidgetProvider.ACTION_CHAT)
        assertEquals("briefing", SanadQuickWidgetProvider.ACTION_BRIEFING)
        assertEquals("voice", SanadQuickWidgetProvider.ACTION_VOICE)
    }
}
