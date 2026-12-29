package app.secretary.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import app.secretary.MainActivity
import app.secretary.R

class SanadQuickWidgetProvider : AppWidgetProvider() {

    companion object {
        const val EXTRA_WIDGET_ACTION = "sanad_widget_action"
        const val ACTION_CHAT = "chat"
        const val ACTION_BRIEFING = "briefing"
        const val ACTION_VOICE = "voice"
    }

    override fun onUpdate(
        context: Context,
        appWidgetManager: AppWidgetManager,
        appWidgetIds: IntArray
    ) {
        appWidgetIds.forEach { widgetId ->
            val views = RemoteViews(context.packageName, R.layout.widget_sanad_quick)
            views.setOnClickPendingIntent(
                R.id.widget_btn_chat,
                buildLaunchIntent(context, ACTION_CHAT, 101)
            )
            views.setOnClickPendingIntent(
                R.id.widget_btn_briefing,
                buildLaunchIntent(context, ACTION_BRIEFING, 102)
            )
            views.setOnClickPendingIntent(
                R.id.widget_btn_voice,
                buildLaunchIntent(context, ACTION_VOICE, 103)
            )
            appWidgetManager.updateAppWidget(widgetId, views)
        }
    }

    private fun buildLaunchIntent(context: Context, action: String, requestCode: Int): PendingIntent {
        val intent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
            putExtra(EXTRA_WIDGET_ACTION, action)
        }
        return PendingIntent.getActivity(
            context,
            requestCode,
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
    }
}
