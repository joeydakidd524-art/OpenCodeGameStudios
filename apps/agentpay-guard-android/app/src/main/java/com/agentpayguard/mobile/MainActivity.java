package com.agentpayguard.mobile;

import android.app.Activity;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.hardware.biometrics.BiometricPrompt;
import android.os.Build;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.util.concurrent.Executor;

public class MainActivity extends Activity {
    private WebView webView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        webView = new WebView(this);
        setContentView(webView);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);

        webView.setWebViewClient(new WebViewClient());
        webView.setWebChromeClient(new WebChromeClient());
        webView.addJavascriptInterface(new Bridge(this), "AgentPayGuard");
        webView.loadUrl("file:///android_asset/index.html");
        createNotificationChannel();
        requestNotificationPermissionIfNeeded();
    }

    private void requestNotificationPermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 1001);
            }
        }
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel("michael_approvals", "Michael approvals", NotificationManager.IMPORTANCE_DEFAULT);
            channel.setDescription("Approval requests and spending alerts");
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(channel);
        }
    }

    public class Bridge {
        private final Context context;
        Bridge(Context context) { this.context = context; }

        @JavascriptInterface
        public String verifyToken(String token, String publicKeyHex) {
            return Crypto.verifyTokenJson(token, publicKeyHex);
        }

        @JavascriptInterface
        public String verifyReceiptLog(String entriesJson, String publicKeyHex) {
            return Crypto.verifyReceiptLogJson(entriesJson, publicKeyHex);
        }

        @JavascriptInterface
        public String buildAuditBundle(String entriesJson, String publicKeyHex, String nowEpochSec) {
            return Crypto.buildAuditBundleJson(entriesJson, publicKeyHex, nowEpochSec);
        }

        @JavascriptInterface
        public void authenticate(String reason, String callbackName) {
            runOnUiThread(() -> {
                try {
                    Executor executor = context.getMainExecutor();
                    BiometricPrompt prompt = new BiometricPrompt.Builder(context)
                        .setTitle("Confirm it's you")
                        .setSubtitle(reason == null ? "Approve this action" : reason)
                        .setNegativeButton("Cancel", executor, (d, w) -> evalCallback(callbackName, false, "cancelled"))
                        .build();
                    CancellationSignal cs = new CancellationSignal();
                    prompt.authenticate(cs, executor, new BiometricPrompt.AuthenticationCallback() {
                        @Override public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult result) {
                            evalCallback(callbackName, true, "ok");
                        }
                        @Override public void onAuthenticationError(int code, CharSequence msg) {
                            evalCallback(callbackName, false, String.valueOf(msg));
                        }
                        @Override public void onAuthenticationFailed() { }
                    });
                } catch (Throwable t) {
                    evalCallback(callbackName, false, "biometric_unavailable");
                }
            });
        }

        @JavascriptInterface
        public void notify(String title, String message) {
            try {
                NotificationManager nm = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
                if (nm == null) return;
                android.app.Notification n = new android.app.Notification.Builder(context, "michael_approvals")
                    .setContentTitle(title == null ? "Michael" : title)
                    .setContentText(message == null ? "" : message)
                    .setSmallIcon(android.R.drawable.ic_lock_lock)
                    .setAutoCancel(true)
                    .build();
                nm.notify((int)(System.currentTimeMillis() % Integer.MAX_VALUE), n);
            } catch (Throwable ignored) {}
        }
    }

    private void evalCallback(String callbackName, boolean ok, String message) {
        if (callbackName == null || callbackName.isEmpty()) return;
        final String js = "window['" + callbackName.replace("'", "") + "'] && window['" + callbackName.replace("'", "") + "'](" + (ok ? "true" : "false") + "," + quote(message) + ");";
        webView.post(() -> webView.evaluateJavascript(js, null));
    }

    private static String quote(String s) {
        if (s == null) return "null";
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", " ") + "\"";
    }
}
