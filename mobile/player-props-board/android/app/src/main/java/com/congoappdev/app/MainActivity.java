package com.congoappdev.app;

import android.os.Bundle;
import androidx.activity.EdgeToEdge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    private android.widget.FrameLayout miniRoot;
    private android.webkit.WebView miniWeb;
    private boolean miniExpanded = false;
    private int miniW = 0, miniH = 0, miniEnd = 0, miniBottom = 0;

    /** Writes a debug line to Download/congo-debug.txt (append) so it can be inspected from a computer/agent. */
    public static void writeDebug(android.content.Context ctx, String line) {
        if (ctx == null) return;
        try {
            String msg = new java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss", java.util.Locale.US).format(new java.util.Date()) + " " + line + "\n";
            if (android.os.Build.VERSION.SDK_INT >= 29) {
                android.content.ContentValues v = new android.content.ContentValues();
                v.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, "congo-debug.txt");
                v.put(android.provider.MediaStore.MediaColumns.MIME_TYPE, "text/plain");
                v.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH, android.os.Environment.DIRECTORY_DOWNLOADS);
                android.net.Uri uri = ctx.getContentResolver().insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                if (uri == null) return;
                java.io.OutputStream os = ctx.getContentResolver().openOutputStream(uri, "wa");
                if (os != null) { os.write(msg.getBytes("UTF-8")); os.close(); }
            } else {
                java.io.File f = new java.io.File(android.os.Environment.getExternalStoragePublicDirectory(android.os.Environment.DIRECTORY_DOWNLOADS), "congo-debug.txt");
                java.io.FileOutputStream fos = new java.io.FileOutputStream(f, true);
                fos.write(msg.getBytes("UTF-8"));
                fos.close();
            }
        } catch (Throwable ignored) {}
    }

    private static volatile long lastBeat = 0;
    private static volatile boolean deadShown = false;
    private static volatile int deadReloads = 0;
    private volatile boolean appForeground = false;
    private boolean wasPaused = false;
    private long backgroundedAt = 0;
    private static long lastAutoUpdateCheck = 0;

    private void startWebViewWatchdog() {
        try {
            final android.os.Handler h = new android.os.Handler(android.os.Looper.getMainLooper());
            h.postDelayed(new Runnable() {
                @Override public void run() {
                    try {
                        long now = android.os.SystemClock.elapsedRealtime();
                        // Only judge the WebView while the app is in front: JS timers pause in the
                        // background, so a stale heartbeat there is normal, not a dead page.
                        if (appForeground && lastBeat > 0 && now - lastBeat > 45000 && !deadShown) {
                            deadShown = true;
                            if (deadReloads < 2) {
                                // Self-heal first: reload the page instead of showing a blank screen.
                                deadReloads++;
                                try { if (getBridge() != null && getBridge().getWebView() != null) getBridge().getWebView().reload(); } catch (Throwable ignored) {}
                                lastBeat = now;
                                deadShown = false;
                            } else {
                                android.content.Intent ci = new android.content.Intent(MainActivity.this, CrashActivity.class);
                                ci.putExtra("trace", "WebView heartbeat lost for 45s - the web engine may have been killed by the system.\nlastBeat(ms ago)=" + (now - lastBeat) + "\n\nThis is not a Java exception; it usually means the WebView renderer crashed or ran out of memory while loading the page.");
                                startActivity(ci);
                            }
                        }
                    } catch (Throwable ignored) {}
                    h.postDelayed(this, 10000);
                }
            }, 10000);
        } catch (Throwable ignored) {}
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        try {
            final android.content.Context appCtx = getApplicationContext();
            writeDebug(appCtx, "onCreate start (before super)");
        } catch (Throwable ignored) {}
        super.onCreate(savedInstanceState);
        try { getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(0xFF04050D)); } catch (Throwable ignored) {}
        try { writeDebug(getApplicationContext(), "super.onCreate ok"); } catch (Throwable ignored) {}
        try { AdMobManager.init(this); } catch (Throwable ignored) {}
        try { writeDebug(getApplicationContext(), "admob init ok"); } catch (Throwable ignored) {}
        try { EdgeToEdge.enable(this); } catch (Throwable ignored) {}
        try { writeDebug(getApplicationContext(), "edgeToEdge ok"); } catch (Throwable ignored) {}
        try {
            // Android WebView reports 0 for CSS env(safe-area-inset-*), so the web
            // layout cannot reserve space for the system bars by itself. Push the
            // real insets into CSS variables that the page reads instead. Also
            // ADJUST_RESIZE is deprecated under edge-to-edge: keep adjustNothing and
            // include the keyboard height in the bottom inset ourselves.
            getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_NOTHING);
            final android.webkit.WebView webv = getBridge().getWebView();
            final Runnable pushInsets = () -> {
                try {
                    androidx.core.view.WindowInsetsCompat wi = androidx.core.view.ViewCompat.getRootWindowInsets(webv);
                    if (wi == null) return;
                    float d = getResources().getDisplayMetrics().density;
                    int top = Math.round(wi.getInsets(androidx.core.view.WindowInsetsCompat.Type.statusBars()).top / d);
                    int bottom = Math.round(Math.max(
                            wi.getInsets(androidx.core.view.WindowInsetsCompat.Type.navigationBars()).bottom,
                            wi.getInsets(androidx.core.view.WindowInsetsCompat.Type.ime()).bottom) / d);
                    webv.evaluateJavascript(
                            "try{document.documentElement.style.setProperty('--safe-area-inset-top','" + top + "px');"
                          + "document.documentElement.style.setProperty('--safe-area-inset-bottom','" + bottom + "px');}catch(e){}", null);
                    android.util.Log.i("CONGO_INSETS", "pushed top=" + top + " bottom=" + bottom);
                } catch (Throwable ignored) {}
            };
            androidx.core.view.ViewCompat.setOnApplyWindowInsetsListener(webv, (v, insets) -> { v.post(pushInsets); return insets; });
            // Insets may already have been dispatched before this listener existed,
            // so ask for a fresh dispatch and push again once layout is done.
            androidx.core.view.ViewCompat.requestApplyInsets(webv);
            webv.post(pushInsets);
            webv.postDelayed(pushInsets, 1500);
        } catch (Throwable ignored) {}
        try {
            try{
                android.webkit.WebSettings ws = getBridge().getWebView().getSettings();
                ws.setMixedContentMode(android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW);
                ws.setSafeBrowsingEnabled(true);
                ws.setAllowUniversalAccessFromFileURLs(false);
                ws.setAllowFileAccessFromFileURLs(false);
            }catch(Exception ignored){}
            getBridge().getWebView().setFocusable(true);
            getBridge().getWebView().setFocusableInTouchMode(true);
            getBridge().getWebView().setScrollbarFadingEnabled(false);
            try { getBridge().getWebView().setBackgroundColor(0xFF04050D); } catch(Exception ignored) {}
            getBridge().getWebView().addJavascriptInterface(new Object() {
                @android.webkit.JavascriptInterface
                public void openArticle(String url) {
                    if (url == null || !url.startsWith("https://")) return;
                    try {
                        android.content.Intent i = new android.content.Intent(MainActivity.this, ArticleActivity.class);
                        i.putExtra("url", url);
                        startActivity(i);
                    } catch (Exception ignored) {}
                }
                @android.webkit.JavascriptInterface
                public void openExternal(String url) {
                    if (url == null || !url.startsWith("https://")) return;
                    try {
                        android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url));
                        startActivity(i);
                    } catch (Exception ignored) {
                        try {
                            android.content.Intent i2 = new android.content.Intent(MainActivity.this, ArticleActivity.class);
                            i2.putExtra("url", url);
                            startActivity(i2);
                        } catch (Exception ignored2) {}
                    }
                }
                @android.webkit.JavascriptInterface
                public void openBook(String url, String title, String bookId, String dashboard) {
                    if (url == null || !url.startsWith("https://")) return;
                    try {
                        android.content.Intent i = new android.content.Intent(MainActivity.this, ArticleActivity.class);
                        i.putExtra("url", url);
                        i.putExtra("mode", "book");
                        i.putExtra("title", title);
                        i.putExtra("bookId", bookId);
                        i.putExtra("dashboard", dashboard);
                        startActivity(i);
                    } catch (Exception ignored) {}
                }
                @android.webkit.JavascriptInterface
                public String takeBookResult() {
                    try {
                        String r = ArticleActivity.bookResultId + "|" + (ArticleActivity.bookResultLoggedIn ? "1" : "0") + "|" + ArticleActivity.bookResultUrl + "|" + ArticleActivity.bookAuthState;
                        ArticleActivity.bookResultId = "";
                        ArticleActivity.bookResultUrl = "";
                        ArticleActivity.bookResultLoggedIn = false;
                        ArticleActivity.bookAuthState = "unknown";
                        return r;
                    } catch (Exception e) { return ""; }
                }
                @android.webkit.JavascriptInterface
                public String takeStoreResult() {
                    try {
                        String r = ArticleActivity.storeSuccessItem + "|" + ArticleActivity.storeSuccessSession;
                        ArticleActivity.storeSuccessItem = "";
                        ArticleActivity.storeSuccessSession = "";
                        return r;
                    } catch (Exception e) { return ""; }
                }
                @android.webkit.JavascriptInterface
                public void shareTextNative(String text, String title) {
                    try {
                        android.content.Intent send = new android.content.Intent(android.content.Intent.ACTION_SEND);
                        send.setType("text/plain");
                        send.putExtra(android.content.Intent.EXTRA_TEXT, text);
                        if (title != null && !title.isEmpty()) send.putExtra(android.content.Intent.EXTRA_TITLE, title); if (title != null && !title.isEmpty()) send.putExtra(android.content.Intent.EXTRA_SUBJECT, title);
                        android.content.Intent chooser = android.content.Intent.createChooser(send, title != null && !title.isEmpty() ? title : "Share via");
                        chooser.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(chooser);
                    } catch (Exception ignored) {}
                }
                @android.webkit.JavascriptInterface
                public boolean shareTextToApp(String text, String title, String pkg) {
                    try {
                        if (pkg == null || pkg.isEmpty()) return false;
                        android.content.Intent send = new android.content.Intent(android.content.Intent.ACTION_SEND);
                        send.setType("text/plain");
                        send.putExtra(android.content.Intent.EXTRA_TEXT, text);
                        if (title != null && !title.isEmpty()){ send.putExtra(android.content.Intent.EXTRA_TITLE, title); send.putExtra(android.content.Intent.EXTRA_SUBJECT, title); }
                        send.setPackage(pkg);
                        send.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(send);
                        return true;
                    } catch (Exception ignored) { return false; }
                }
                @android.webkit.JavascriptInterface
                public void heartbeat() {
                    lastBeat = android.os.SystemClock.elapsedRealtime();
                    deadShown = false;
                    deadReloads = 0;
                }
                @android.webkit.JavascriptInterface
                public void adsSetBannerVisible(String unitId, boolean visible) {
                    try { AdMobManager.setBannerVisible(MainActivity.this, unitId, visible); } catch (Exception ignored) {}
                }
                @android.webkit.JavascriptInterface
                public void adsLoadInterstitial(String unitId) {
                    try { AdMobManager.loadInterstitial(MainActivity.this, unitId); } catch (Exception ignored) {}
                }
                @android.webkit.JavascriptInterface
                public void adsShowInterstitial() {
                    try { AdMobManager.showInterstitialIfReady(MainActivity.this); } catch (Exception ignored) {}
                }
                @android.webkit.JavascriptInterface
                public void adsShowRewarded(String unitId, String rewardKey) {
                    try { AdMobManager.showRewarded(MainActivity.this, unitId, rewardKey, getBridge().getWebView()); } catch (Exception ignored) {}
                }
                @android.webkit.JavascriptInterface
                public String siteCookieState(String url) {
                    /* Whether this device still has cookies for a site - the best
                       cross-origin signal that a sportsbook session is saved. */
                    try {
                        String host = android.net.Uri.parse(String.valueOf(url)).getHost();
                        if (host == null) return "";
                        String c = android.webkit.CookieManager.getInstance().getCookie("https://" + host + "/");
                        return (c == null || c.isEmpty()) ? "" : "1";
                    } catch (Exception e) { return ""; }
                }
                @android.webkit.JavascriptInterface
                public void openPlayStore() {
                    try {
                        String pkg = getPackageName();
                        android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse("market://details?id=" + pkg));
                        i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(i);
                    } catch (Exception ignored) {
                        try {
                            String pkg = getPackageName();
                            android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse("https://play.google.com/store/apps/details?id=" + pkg));
                            startActivity(i);
                        } catch (Exception ignored2) {}
                    }
                }
                @android.webkit.JavascriptInterface
                public int getNativeVersionCode() {
                    try {
                        if (android.os.Build.VERSION.SDK_INT >= 28) {
                            return (int) getPackageManager().getPackageInfo(getPackageName(), 0).getLongVersionCode();
                        }
                        return getPackageManager().getPackageInfo(getPackageName(), 0).versionCode;
                    } catch (Exception e) { return 0; }
                }
                @android.webkit.JavascriptInterface
                public boolean isPlayInstall() {
                    try {
                        android.content.pm.PackageManager pm = getPackageManager();
                        String installer;
                        if (android.os.Build.VERSION.SDK_INT >= 30) {
                            installer = pm.getInstallSourceInfo(getPackageName()).getInstallingPackageName();
                        } else {
                            installer = pm.getInstallerPackageName(getPackageName());
                        }
                        return "com.android.vending".equals(installer);
                    } catch (Throwable e) { return false; }
                }
                @android.webkit.JavascriptInterface
                public void installUpdate(final String url){
                    if (url == null || !url.startsWith("https://")) return;
                    new Thread(new Runnable(){ public void run(){
                        try{
                            java.io.File dir = new java.io.File(getCacheDir(), "apk");
                            if (!dir.exists()) dir.mkdirs();
                            java.io.File out = new java.io.File(dir, "congo-update.apk");
                            java.net.HttpURLConnection c = (java.net.HttpURLConnection) new java.net.URL(url).openConnection();
                            c.setInstanceFollowRedirects(true);
                            c.connect();
                            java.io.InputStream in = c.getInputStream();
                            java.io.FileOutputStream fos = new java.io.FileOutputStream(out);
                            byte[] buf = new byte[65536]; int n;
                            while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
                            fos.close(); in.close();
                            installApkFile(out);
                        }catch(Exception ignored){}
                    }}).start();
                }
                @android.webkit.JavascriptInterface public String installedApps(String packagesCsv){
                    /* Returns JSON [{pkg,label}] for the candidate packages actually installed. */
                    try{
                        StringBuilder sb = new StringBuilder("[");
                        String[] pkgs = (packagesCsv == null ? "" : packagesCsv).split(",");
                        for (String pk : pkgs){
                            pk = pk.trim(); if (pk.isEmpty()) continue;
                            String label = null;
                            try{
                                android.content.pm.PackageManager pmx = getPackageManager();
                                android.content.pm.ApplicationInfo ai = pmx.getApplicationInfo(pk, 0);
                                label = String.valueOf(pmx.getApplicationLabel(ai));
                            }catch(Exception notInstalled){ label = null; }
                            if (label != null){
                                if (sb.length() > 1) sb.append(",");
                                sb.append("{\"pkg\":\"").append(pk).append("\",\"label\":\"").append(label.replace("\\","").replace("\"","'")).append("\"}");
                            }
                        }
                        return sb.append("]").toString();
                    }catch(Exception ignored){ return "[]"; }
                }
                @android.webkit.JavascriptInterface public boolean openApp(String pkg){
                    try{
                        android.content.Intent i = getPackageManager().getLaunchIntentForPackage(pkg);
                        if (i == null) return false;
                        i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(i);
                        return true;
                    }catch(Exception ignored){ return false; }
                }
                @android.webkit.JavascriptInterface public void openMiniStream(String url, String title){
                    if (url == null || !url.startsWith("https://")) return;
                    try{ runOnUiThread(() -> showMiniStream(url, title, true)); }catch(Exception ignored){}
                }
                @android.webkit.JavascriptInterface public void openMiniStream(String url, String title, boolean expand){
                    if (url == null || !url.startsWith("https://")) return;
                    try{ runOnUiThread(() -> showMiniStream(url, title, expand)); }catch(Exception ignored){}
                }
                @android.webkit.JavascriptInterface public void closeMiniStream(){
                    try{ runOnUiThread(() -> hideMiniStream()); }catch(Exception ignored){}
                }
                @android.webkit.JavascriptInterface public void setLiveCard(String json){
                    try{ final String j = json; runOnUiThread(new Runnable(){ public void run(){ updateAmbientLiveCard(j); } }); }catch(Throwable ignored){}
                }
                @android.webkit.JavascriptInterface public void clearLiveCard(){
                    try{ runOnUiThread(new Runnable(){ public void run(){ clearAmbientLiveCard(); } }); }catch(Throwable ignored){}
                }
            }, "CongoNative");
        } catch (Exception ignored) {}
        try{
            getOnBackPressedDispatcher().addCallback(this, new androidx.activity.OnBackPressedCallback(true){
                @Override public void handleOnBackPressed(){
                    if (miniRoot != null && miniRoot.getParent() != null){
                        if (miniExpanded) toggleMiniExpand(); else hideMiniStream();
                        return;
                    }
                    // Give the page first refusal: an open layer (photo zoom,
                    // card zoom ...) is a history entry, so Back closes it
                    // instead of leaving the app.
                    try{
                        android.webkit.WebView w = (getBridge() != null) ? getBridge().getWebView() : null;
                        if (w != null && w.canGoBack()){ w.goBack(); return; }
                    }catch(Throwable ignored){}
                    setEnabled(false);
                    getOnBackPressedDispatcher().onBackPressed();
                }
            });
        }catch(Throwable ignored){}
        try { writeDebug(getApplicationContext(), "onCreate complete"); } catch (Throwable ignored) {}
        startWebViewWatchdog();
    }

    private int miniDp(float v){ return (int) (v * getResources().getDisplayMetrics().density + 0.5f); }
    private void installApkFile(final java.io.File apk){
        runOnUiThread(new Runnable(){ public void run(){
            try{
                android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_VIEW);
                if (android.os.Build.VERSION.SDK_INT >= 29){
                    android.content.ContentValues cv = new android.content.ContentValues();
                    cv.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, "congo-update.apk");
                    cv.put(android.provider.MediaStore.MediaColumns.MIME_TYPE, "application/vnd.android.package-archive");
                    android.net.Uri uri = getContentResolver().insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
                    java.io.OutputStream os = getContentResolver().openOutputStream(uri);
                    java.io.FileInputStream fis = new java.io.FileInputStream(apk);
                    byte[] buf = new byte[65536]; int n;
                    while ((n = fis.read(buf)) > 0) os.write(buf, 0, n);
                    fis.close(); os.close();
                    i.setDataAndType(uri, "application/vnd.android.package-archive");
                } else {
                    i.setDataAndType(android.net.Uri.fromFile(apk), "application/vnd.android.package-archive");
                }
                i.addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION | android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            }catch(Exception ignored){}
        }});
    }
    private void toggleMiniExpand(){
        try{
            if (miniRoot == null) return;
            android.view.View cardV = (android.view.View) miniRoot.getTag();
            if (cardV == null) return;
            android.widget.FrameLayout.LayoutParams lp = (android.widget.FrameLayout.LayoutParams) cardV.getLayoutParams();
            if (!miniExpanded){
                lp.width = android.view.ViewGroup.LayoutParams.MATCH_PARENT;
                lp.height = android.view.ViewGroup.LayoutParams.MATCH_PARENT;
                lp.gravity = android.view.Gravity.FILL;
                lp.setMargins(0, 0, 0, 0);
                miniExpanded = true;
            } else {
                lp.width = miniW; lp.height = miniH;
                lp.gravity = android.view.Gravity.BOTTOM | android.view.Gravity.END;
                lp.setMargins(0, 0, miniEnd, miniBottom);
                miniExpanded = false;
            }
            cardV.setLayoutParams(lp);
        }catch(Exception ignored){}
    }
    private void hideMiniStream(){
        try{
            try{ android.webkit.CookieManager.getInstance().flush(); }catch(Exception ignored){}
            if (miniWeb != null){ try{ miniWeb.loadUrl("about:blank"); }catch(Exception ignored){} try{ miniWeb.destroy(); }catch(Exception ignored){} miniWeb = null; }
            if (miniRoot != null && miniRoot.getParent() != null){ ((android.view.ViewGroup) miniRoot.getParent()).removeView(miniRoot); }
            miniRoot = null; miniExpanded = false;
        }catch(Exception ignored){}
    }
    private void showMiniStream(String url, String title, boolean expandAtEnd){
        try{
            hideMiniStream();
            android.view.ViewGroup root = (android.view.ViewGroup) findViewById(android.R.id.content);
            if (root == null) return;
            miniRoot = new android.widget.FrameLayout(this);
            miniRoot.setLayoutParams(new android.view.ViewGroup.LayoutParams(android.view.ViewGroup.LayoutParams.MATCH_PARENT, android.view.ViewGroup.LayoutParams.MATCH_PARENT));
            android.widget.LinearLayout card = new android.widget.LinearLayout(this);
            card.setOrientation(android.widget.LinearLayout.VERTICAL);
            android.graphics.drawable.GradientDrawable cardBg = new android.graphics.drawable.GradientDrawable();
            cardBg.setColor(0xFF0B1020); cardBg.setCornerRadius(miniDp(14)); cardBg.setStroke(miniDp(1), 0xFF334155);
            card.setBackground(cardBg);
            int statusH = 0;
            try{ int id = getResources().getIdentifier("status_bar_height", "dimen", "android"); if (id > 0) statusH = getResources().getDimensionPixelSize(id); }catch(Exception ignored){}
            android.widget.LinearLayout head = new android.widget.LinearLayout(this);
            head.setOrientation(android.widget.LinearLayout.HORIZONTAL);
            head.setGravity(android.view.Gravity.CENTER_VERTICAL);
            head.setPadding(miniDp(10), statusH, miniDp(6), miniDp(2));
            android.graphics.drawable.GradientDrawable headBg = new android.graphics.drawable.GradientDrawable();
            headBg.setColor(0xFF141A29); headBg.setCornerRadii(new float[]{miniDp(14), miniDp(14), miniDp(14), miniDp(14), 0, 0, 0, 0});
            head.setBackground(headBg);
            android.widget.TextView ttl = new android.widget.TextView(this);
            ttl.setText(title == null || title.trim().isEmpty() ? "Stream" : title);
            ttl.setTextColor(0xFFFFFFFF); ttl.setTextSize(12); ttl.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            ttl.setSingleLine(true); ttl.setEllipsize(android.text.TextUtils.TruncateAt.END);
            head.addView(ttl, new android.widget.LinearLayout.LayoutParams(0, android.view.ViewGroup.LayoutParams.MATCH_PARENT, 1f));
            final android.widget.TextView expBtn = new android.widget.TextView(this);
            expBtn.setText("⤢"); expBtn.setTextColor(0xFFFFFFFF); expBtn.setTextSize(16); expBtn.setGravity(android.view.Gravity.CENTER);
            expBtn.setPadding(miniDp(10), miniDp(6), miniDp(10), miniDp(6));
            android.widget.TextView closeBtn = new android.widget.TextView(this);
            closeBtn.setText("✕ Close"); closeBtn.setTextColor(0xFFFFFFFF); closeBtn.setTextSize(12); closeBtn.setTypeface(android.graphics.Typeface.DEFAULT_BOLD); closeBtn.setGravity(android.view.Gravity.CENTER);
            android.graphics.drawable.GradientDrawable closeBg = new android.graphics.drawable.GradientDrawable();
            closeBg.setColor(0xFFE11D2E); closeBg.setCornerRadius(miniDp(999));
            closeBtn.setBackground(closeBg);
            closeBtn.setPadding(miniDp(12), miniDp(5), miniDp(12), miniDp(5));
            android.widget.LinearLayout.LayoutParams closeLp = new android.widget.LinearLayout.LayoutParams(android.view.ViewGroup.LayoutParams.WRAP_CONTENT, android.view.ViewGroup.LayoutParams.WRAP_CONTENT);
            closeLp.setMargins(miniDp(4), 0, miniDp(4), 0);
            head.addView(expBtn); head.addView(closeBtn, closeLp);
            card.addView(head, new android.widget.LinearLayout.LayoutParams(android.view.ViewGroup.LayoutParams.MATCH_PARENT, miniDp(42) + statusH));
            miniWeb = new android.webkit.WebView(this);
            try{
                android.webkit.CookieManager cm = android.webkit.CookieManager.getInstance();
                cm.setAcceptCookie(true);
                cm.setAcceptThirdPartyCookies(miniWeb, true);
            }catch(Exception ignored){}
            android.webkit.WebSettings ws = miniWeb.getSettings();
            ws.setJavaScriptEnabled(true);
            ws.setDomStorageEnabled(true);
            ws.setMediaPlaybackRequiresUserGesture(false);
            ws.setMixedContentMode(android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW);
            ws.setSafeBrowsingEnabled(true);
            ws.setBuiltInZoomControls(false);
            ws.setDisplayZoomControls(false);
            miniWeb.setScrollbarFadingEnabled(false);
            miniWeb.setWebViewClient(new android.webkit.WebViewClient(){
                @Override public boolean shouldOverrideUrlLoading(android.webkit.WebView v, android.webkit.WebResourceRequest r){
                    try{
                        String sch = r.getUrl().getScheme();
                        return !("https".equals(sch) || "http".equals(sch));
                    }catch(Exception e){ return true; }
                }
            });
            card.addView(miniWeb, new android.widget.LinearLayout.LayoutParams(android.view.ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
            int sw = getResources().getDisplayMetrics().widthPixels;
            miniW = Math.min(sw - miniDp(24), miniDp(380));
            if (miniW < miniDp(220)) miniW = Math.max(miniDp(180), sw - miniDp(24));
            miniH = (int) (miniW * 9f / 16f) + miniDp(42) + statusH;
            miniEnd = miniDp(12); miniBottom = miniDp(86);
            miniExpanded = false;
            android.widget.FrameLayout.LayoutParams lp = new android.widget.FrameLayout.LayoutParams(miniW, miniH);
            lp.gravity = android.view.Gravity.BOTTOM | android.view.Gravity.END;
            lp.setMargins(0, 0, miniEnd, miniBottom);
            miniRoot.addView(card, lp);
            miniRoot.setTag(card);
            expBtn.setOnClickListener(new android.view.View.OnClickListener(){
                @Override public void onClick(android.view.View v){ toggleMiniExpand(); }
            });
            closeBtn.setOnClickListener(new android.view.View.OnClickListener(){
                @Override public void onClick(android.view.View v){ hideMiniStream(); }
            });
            head.setOnTouchListener(new android.view.View.OnTouchListener(){
                private float lastX, lastY;
                @Override public boolean onTouch(android.view.View v, android.view.MotionEvent ev){
                    if (miniExpanded) return false;
                    android.view.View cardV = (android.view.View) miniRoot.getTag();
                    if (cardV == null) return false;
                    android.widget.FrameLayout.LayoutParams lp2 = (android.widget.FrameLayout.LayoutParams) cardV.getLayoutParams();
                    int act = ev.getActionMasked();
                    if (act == android.view.MotionEvent.ACTION_DOWN){ lastX = ev.getRawX(); lastY = ev.getRawY(); return true; }
                    if (act == android.view.MotionEvent.ACTION_MOVE){
                        float dx = ev.getRawX() - lastX, dy = ev.getRawY() - lastY;
                        lastX = ev.getRawX(); lastY = ev.getRawY();
                        int sw2 = getResources().getDisplayMetrics().widthPixels;
                        int sh2 = getResources().getDisplayMetrics().heightPixels;
                        lp2.rightMargin = Math.max(0, Math.min(sw2 - lp2.width, lp2.rightMargin - (int) dx));
                        lp2.bottomMargin = Math.max(miniDp(8), Math.min(sh2 - lp2.height - miniDp(24), lp2.bottomMargin - (int) dy));
                        miniEnd = lp2.rightMargin; miniBottom = lp2.bottomMargin;
                        cardV.setLayoutParams(lp2);
                        return true;
                    }
                    return false;
                }
            });
            root.addView(miniRoot);
            if (expandAtEnd) toggleMiniExpand();
            miniWeb.loadUrl(url);
        }catch(Exception ignored){}
    }

    @Override public void onPause() {
        appForeground = false;
        wasPaused = true;
        backgroundedAt = android.os.SystemClock.elapsedRealtime();
        try{ if (getBridge() != null && getBridge().getWebView() != null) { getBridge().getWebView().onPause(); getBridge().getWebView().pauseTimers(); } }catch(Throwable ignored){}
        super.onPause();
    }

    @Override public void onResume() {
        super.onResume();
        appForeground = true;
        // Background time must never count as a WebView stall.
        lastBeat = android.os.SystemClock.elapsedRealtime();
        try{
            final android.webkit.WebView w = (getBridge() != null) ? getBridge().getWebView() : null;
            if (w != null){
                w.onResume(); w.resumeTimers();
                if (deadShown){ deadShown = false; deadReloads = 0; try{ w.reload(); }catch(Throwable ignored){} }
                else if (wasPaused){
                    // If the renderer was killed while backgrounded the page is blank - reload it.
                    w.evaluateJavascript("(function(){try{return (document && document.body && document.body.children && document.body.children.length) ? 'ok' : 'blank';}catch(e){return 'blank';}})()", value -> {
                        if (value != null && value.indexOf("blank") >= 0){ try{ w.reload(); }catch(Throwable ignored){} }
                    });
                }
            }
        }catch(Throwable ignored){}
        long bgFor = backgroundedAt > 0 ? android.os.SystemClock.elapsedRealtime() - backgroundedAt : 0;
        wasPaused = false;
        if (bgFor > 5 * 60 * 1000) checkForNewerWebBuild();
    }

    /** Reloads the page (cache-busted) when a newer web build exists on the server.
     *  Runs on resume after a longer background stay, so users never have to force-stop. */
    private void checkForNewerWebBuild(){
        try{
            long now = android.os.SystemClock.elapsedRealtime();
            if (now - lastAutoUpdateCheck < 15 * 60 * 1000) return;
            lastAutoUpdateCheck = now;
            final android.webkit.WebView w = (getBridge() != null) ? getBridge().getWebView() : null;
            final String serverUrl = (getBridge() != null) ? getBridge().getServerUrl() : null;
            if (w == null || serverUrl == null) return;
            w.evaluateJavascript("(typeof APP_BUILD!=='undefined')?String(APP_BUILD):'0'", value -> {
                int pageBuild = 0;
                try{ pageBuild = Integer.parseInt(String.valueOf(value).replaceAll("[^0-9]", "")); }catch(Throwable ignored){}
                if (pageBuild <= 0) return;
                final int pb = pageBuild;
                new Thread(() -> {
                    int serverBuild = 0;
                    try{
                        java.net.HttpURLConnection c = (java.net.HttpURLConnection) new java.net.URL("https://raw.githubusercontent.com/joeydakidd524-art/OpenCodeGameStudios/main/mobile/player-props-board/updates.json").openConnection();
                        c.setConnectTimeout(8000); c.setReadTimeout(8000); c.setUseCaches(false);
                        java.io.BufferedReader br = new java.io.BufferedReader(new java.io.InputStreamReader(c.getInputStream()));
                        StringBuilder sb = new StringBuilder(); String line;
                        while ((line = br.readLine()) != null) sb.append(line);
                        br.close(); c.disconnect();
                        java.util.regex.Matcher m = java.util.regex.Pattern.compile("\"build\"\\s*:\\s*(\\d+)").matcher(sb.toString());
                        if (m.find()) serverBuild = Integer.parseInt(m.group(1));
                    }catch(Throwable ignored){}
                    if (serverBuild > pb){
                        runOnUiThread(() -> { try{ w.loadUrl(serverUrl + (serverUrl.contains("?") ? "&" : "?") + "_u=" + System.currentTimeMillis()); }catch(Throwable ignored){} });
                    }
                }).start();
            });
        }catch(Throwable ignored){}
    }

    /** Ambient presence: home-screen widget + Live Updates notification. */
    private static final int LIVE_NOTIF_ID = 4242;
    private static final String LIVE_CHANNEL = "congo_live";

    private void updateAmbientLiveCard(String json){
        if (json == null) json = "";
        try{ getSharedPreferences(CongoLiveWidget.PREFS, MODE_PRIVATE).edit().putString(CongoLiveWidget.KEY_DATA, json).apply(); }catch(Throwable ignored){}
        try{ CongoLiveWidget.refresh(this); }catch(Throwable ignored){}
        try{
            if (android.os.Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != android.content.pm.PackageManager.PERMISSION_GRANTED){
                requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 4243);
                return;
            }
        }catch(Throwable ignored){}
        postLiveNotification(json);
    }

    private void postLiveNotification(String json){
        try{
            String title = "CONGO live", text = "Tap to open the game", big = "";
            try{
                org.json.JSONObject o = new org.json.JSONObject(json);
                String a = o.optString("away"), h = o.optString("home");
                title = (a.isEmpty() ? "" : a + " ") + o.optString("awayScore") + " @ " + (h.isEmpty() ? "" : h + " ") + o.optString("homeScore");
                String st = o.optString("state");
                String state = "in".equals(st) ? "🔴 LIVE" : "post".equals(st) ? "FINAL" : "UPCOMING";
                text = state + (o.optString("status").isEmpty() ? "" : " · " + o.optString("status"));
                StringBuilder bb = new StringBuilder();
                bb.append("▸ ").append(state);
                if (!o.optString("status").isEmpty()) bb.append("  ·  ").append(o.optString("status").toUpperCase());
                if (!o.optString("league").isEmpty()) bb.append("  ·  ").append(o.optString("league"));
                String detail = o.optString("detail");
                if (!detail.isEmpty()) bb.append("\n▸ LAST  ·  ").append(detail);
                try{
                    org.json.JSONArray near = o.optJSONArray("near");
                    if (near != null && near.length() > 0){
                        bb.append("\n▸ NEAR MEDIAN  ·  ");
                        for (int i = 0; i < near.length(); i++){ if (i > 0) bb.append("  ·  "); bb.append(near.optString(i)); }
                    }
                }catch(Throwable ignored){}
                int drops = o.optInt("drops", 0);
                bb.append("\n▸ DROPS READY  ·  ").append(drops);
                big = bb.toString();
            }catch(Throwable ignored){}
            android.app.NotificationManager nm = (android.app.NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            if (nm == null) return;
            android.app.Notification.Builder b;
            if (android.os.Build.VERSION.SDK_INT >= 26){
                android.app.NotificationChannel ch = new android.app.NotificationChannel(LIVE_CHANNEL, "Live game", android.app.NotificationManager.IMPORTANCE_LOW);
                ch.setShowBadge(false);
                nm.createNotificationChannel(ch);
                b = new android.app.Notification.Builder(this, LIVE_CHANNEL);
            } else {
                b = new android.app.Notification.Builder(this);
            }
            android.content.Intent i = new android.content.Intent(this, MainActivity.class);
            android.app.PendingIntent pi = android.app.PendingIntent.getActivity(this, 0, i, android.app.PendingIntent.FLAG_UPDATE_CURRENT | android.app.PendingIntent.FLAG_IMMUTABLE);
            b.setSmallIcon(R.drawable.ic_live).setContentTitle(title).setContentText(text)
                    .setOngoing(true).setOnlyAlertOnce(true).setContentIntent(pi)
                    .setCategory(android.app.Notification.CATEGORY_EVENT)
                    .setVisibility(android.app.Notification.VISIBILITY_PUBLIC)
                    .setShowWhen(false)
                    .setColor(0xFF22D3EE)
                    .setSubText("CONGO · LIVE BOARD");
            if (!big.isEmpty()) b.setStyle(new android.app.Notification.BigTextStyle().bigText(big));
            nm.notify(LIVE_NOTIF_ID, b.build());
        }catch(Throwable ignored){}
    }

    private void clearAmbientLiveCard(){
        try{ getSharedPreferences(CongoLiveWidget.PREFS, MODE_PRIVATE).edit().remove(CongoLiveWidget.KEY_DATA).apply(); }catch(Throwable ignored){}
        try{ CongoLiveWidget.refresh(this); }catch(Throwable ignored){}
        try{ ((android.app.NotificationManager) getSystemService(NOTIFICATION_SERVICE)).cancel(LIVE_NOTIF_ID); }catch(Throwable ignored){}
    }

    @Override public void onBackPressed() {
        if (miniRoot != null && miniRoot.getParent() != null){
            if (miniExpanded) toggleMiniExpand(); else hideMiniStream();
            return;
        }
        super.onBackPressed();
    }
}
