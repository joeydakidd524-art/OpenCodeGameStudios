package com.congoappdev.app;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.widget.RemoteViews;

import org.json.JSONObject;

/**
 * Home-screen "ambient presence" widget: shows the live game the user is
 * following. The web app pushes the score through the CongoNative bridge
 * (setLiveCard), which stores it in SharedPreferences and refreshes this widget.
 */
public class CongoLiveWidget extends AppWidgetProvider {

    public static final String PREFS = "congo_live";
    public static final String KEY_DATA = "data";

    static void refresh(Context ctx) {
        try {
            AppWidgetManager mgr = AppWidgetManager.getInstance(ctx);
            ComponentName cn = new ComponentName(ctx, CongoLiveWidget.class);
            int[] ids = mgr.getAppWidgetIds(cn);
            for (int id : ids) mgr.updateAppWidget(id, build(ctx));
        } catch (Throwable ignored) {}
    }

    static RemoteViews build(Context ctx) {
        RemoteViews v = new RemoteViews(ctx.getPackageName(), R.layout.congo_live_widget);
        String matchup = "CONGO";
        String score = "No live game";
        String status = "Open CONGO to follow a game";
        String footer = "CONGO · tap to open";
        try {
            SharedPreferences sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            String raw = sp.getString(KEY_DATA, "");
            if (raw != null && !raw.isEmpty()) {
                JSONObject o = new JSONObject(raw);
                String a = o.optString("away");
                String h = o.optString("home");
                matchup = (a.isEmpty() ? "" : a + " @ ") + h;
                String as = o.optString("awayScore");
                String hs = o.optString("homeScore");
                score = (as.isEmpty() ? "-" : as) + " - " + (hs.isEmpty() ? "-" : hs);
                String st = o.optString("state");
                String txt = o.optString("status");
                status = ("in".equals(st) ? "🔴 LIVE" : "post".equals(st) ? "FINAL" : "UPCOMING")
                        + (txt.isEmpty() ? "" : " · " + txt);
                long ts = o.optLong("ts", 0);
                if (ts > 0) footer = "CONGO · updated " + android.text.format.DateFormat.format("h:mm a", ts);
            }
        } catch (Throwable ignored) {}
        v.setTextViewText(R.id.widget_matchup, matchup);
        v.setTextViewText(R.id.widget_score, score);
        v.setTextViewText(R.id.widget_status, status);
        v.setTextViewText(R.id.widget_footer, footer);
        try {
            Intent i = new Intent(ctx, MainActivity.class);
            PendingIntent pi = PendingIntent.getActivity(ctx, 0, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            v.setOnClickPendingIntent(R.id.widget_root, pi);
        } catch (Throwable ignored) {}
        return v;
    }

    @Override
    public void onUpdate(Context ctx, AppWidgetManager mgr, int[] ids) {
        for (int id : ids) mgr.updateAppWidget(id, build(ctx));
    }
}
