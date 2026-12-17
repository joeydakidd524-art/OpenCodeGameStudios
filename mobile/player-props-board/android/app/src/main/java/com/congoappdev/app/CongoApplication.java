package com.congoappdev.app;

import android.app.Application;

/**
 * Process-level setup: installs an uncaught-exception handler before any
 * activity or Capacitor bridge code runs, so early startup crashes are shown
 * on screen (CrashActivity) instead of only in logcat.
 */
public class CongoApplication extends Application {

    @Override
    public void onCreate() {
        super.onCreate();
        installCrashHandler();
    }

    private void installCrashHandler() {
        final Thread.UncaughtExceptionHandler prev = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> {
            try {
                java.io.StringWriter sw = new java.io.StringWriter();
                e.printStackTrace(new java.io.PrintWriter(sw));
                MainActivity.writeDebug(this, "FATAL (app-level):\n" + sw.toString());
                android.content.Intent ci = new android.content.Intent(this, CrashActivity.class);
                ci.putExtra("trace", sw.toString());
                ci.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK | android.content.Intent.FLAG_ACTIVITY_CLEAR_TASK);
                startActivity(ci);
                Thread.sleep(2500);
            } catch (Throwable ignored) {}
            if (prev != null) {
                prev.uncaughtException(t, e);
            } else {
                android.os.Process.killProcess(android.os.Process.myPid());
            }
        });
    }
}
