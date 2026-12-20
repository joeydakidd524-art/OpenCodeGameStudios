package com.amgpickz.posts;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Build;
import android.os.Environment;
import android.os.SystemClock;

import java.io.File;
import java.util.Arrays;
import java.util.Comparator;

/**
 * Background check: every few minutes look in the cards folder for drafts
 * newer than the last one we notified about, and post one summary
 * notification (with a preview of the newest card) when there are any.
 */
public class NotifyReceiver extends BroadcastReceiver {

    public static final String ACTION_CHECK = "com.amgpickz.posts.CHECK";
    static final String CHANNEL = "posts";
    static final int NOTIF_ID = 1;
    private static final long ALARM_MS = 5 * 60 * 1000L;

    @Override public void onReceive(Context ctx, Intent intent) {
        if (ACTION_CHECK.equals(intent.getAction())) check(ctx);
    }

    /** Arms the repeating background check (also re-armed after a reboot). */
    static void schedule(Context ctx) {
        try {
            AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
            PendingIntent pi = PendingIntent.getBroadcast(ctx, 42,
                    new Intent(ctx, NotifyReceiver.class).setAction(ACTION_CHECK),
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            am.setInexactRepeating(AlarmManager.ELAPSED_REALTIME,
                    SystemClock.elapsedRealtime() + ALARM_MS, ALARM_MS, pi);
        } catch (Exception ignored) { }
    }

    static boolean canRead(Context ctx) {
        if (Build.VERSION.SDK_INT >= 30) return Environment.isExternalStorageManager();
        return ctx.checkSelfPermission(android.Manifest.permission.READ_EXTERNAL_STORAGE)
                == android.content.pm.PackageManager.PERMISSION_GRANTED;
    }

    /** Notifies about cards newer than the last seen one; returns how many were new. */
    static int check(Context ctx) {
        if (!canRead(ctx)) return 0;
        File dir = new File(MainActivity.CARDS_DIR);
        File[] all = dir.listFiles();
        if (all == null) return 0;
        File[] cards = Arrays.stream(all)
                .filter(f -> f.isFile() && (f.getName().endsWith(".jpg") || f.getName().endsWith(".mp4")))
                .sorted(Comparator.comparingLong(File::lastModified))
                .toArray(File[]::new);
        if (cards.length == 0) return 0;
        SharedPreferences sp = ctx.getSharedPreferences("posts", Context.MODE_PRIVATE);
        long last = sp.getLong("lastNotified", 0);
        File newest = cards[cards.length - 1];
        if (last == 0) {   // first run: everything already there is old news
            sp.edit().putLong("lastNotified", newest.lastModified()).apply();
            return 0;
        }
        int fresh = 0;
        for (File f : cards) if (f.lastModified() > last) fresh++;
        if (fresh == 0) return 0;
        sp.edit().putLong("lastNotified", newest.lastModified()).apply();
        show(ctx, fresh, headline(newest), newest);
        return fresh;
    }

    /** First line of the caption that sits next to the card image. */
    private static String headline(File jpg) {
        try {
            String base = jpg.getName();
            if (base.endsWith(".jpg")) base = base.substring(0, base.length() - 4);
            File cap = new File(jpg.getParentFile(), base + ".txt");
            if (cap.isFile()) {
                for (String ln : java.nio.file.Files.readAllLines(cap.toPath())) {
                    if (!ln.trim().isEmpty()) return ln.trim();
                }
            }
        } catch (Exception ignored) { }
        return jpg.getName();
    }

    private static void show(Context ctx, int count, String head, File newest) {
        try {
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (!nm.areNotificationsEnabled()) return;
            if (Build.VERSION.SDK_INT >= 26) {
                nm.createNotificationChannel(new NotificationChannel(
                        CHANNEL, "New posts", NotificationManager.IMPORTANCE_DEFAULT));
            }
            PendingIntent pi = PendingIntent.getActivity(ctx, 7,
                    new Intent(ctx, MainActivity.class),
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder b = Build.VERSION.SDK_INT >= 26
                    ? new Notification.Builder(ctx, CHANNEL)
                    : new Notification.Builder(ctx);
            b.setSmallIcon(R.drawable.ic_stat)
             .setContentTitle(count == 1 ? "New AMGPICKZ post" : count + " new AMGPICKZ posts")
             .setContentText(head)
             .setAutoCancel(true)
             .setContentIntent(pi);
            Bitmap bmp = BitmapFactory.decodeFile(newest.getAbsolutePath());
            if (bmp != null) {
                b.setStyle(new Notification.BigPictureStyle().bigPicture(bmp).setSummaryText(head));
            }
            nm.notify(NOTIF_ID, b.build());
        } catch (Exception ignored) { }
    }
}
