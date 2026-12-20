#!/bin/sh
# Build a sideloadable debug APK on this Android device (Termux has aapt2/d8/zipalign/apksigner).
# This APK is for installing/testing on THIS device only - it is NOT the Play Store .aab
# (Play uploads must be built with Android Studio/Gradle per docs/PLAY_STORE_PUBLISHING.md).
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
ANDROID_JAR="${ANDROID_JAR:-/data/user/0/ai.antigem/files/usr/tmp/android-sdk/sdk/platforms/android-35/android.jar}"
OUT_DIR="$ROOT/build-local"
mkdir -p "$OUT_DIR" "$WORK/src/com/amgpickzappdev/app" "$WORK/assets" "$WORK/res/values" "$WORK/res/drawable" "$WORK/res/xml" "$WORK/res/drawable-nodpi" "$WORK/classes" "$WORK/dex"
cp "$ROOT"/www/*.html "$ROOT"/www/*.png "$ROOT"/www/*.mp4 "$WORK/assets/"
cp -r "$ROOT/www/fonts" "$WORK/assets/fonts"
printf '%s\n' '<?xml version="1.0" encoding="utf-8"?>' '<resources><string name="app_name">AMGPICKZ</string></resources>' > "$WORK/res/values/strings.xml"
cp "$ROOT/android/app/src/main/res/drawable-nodpi/splash_bg.png" "$WORK/res/drawable-nodpi/splash_bg.png"
cat > "$WORK/res/xml/network_security_config.xml" <<'EOF'
<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
    <base-config cleartextTrafficPermitted="false">
        <trust-anchors>
            <certificates src="system" />
        </trust-anchors>
    </base-config>
</network-security-config>
EOF
cp "$ROOT/android/app/src/main/res/xml/backup_rules.xml" "$WORK/res/xml/backup_rules.xml"
cp "$ROOT/android/app/src/main/res/xml/data_extraction_rules.xml" "$WORK/res/xml/data_extraction_rules.xml"
cat > "$WORK/res/drawable/window_bg.xml" <<'EOF'
<?xml version="1.0" encoding="utf-8"?>
<bitmap xmlns:android="http://schemas.android.com/apk/res/android" android:src="@drawable/splash_bg" android:gravity="fill" />
EOF
cat > "$WORK/res/values/themes.xml" <<'EOF'
<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="AppTheme" parent="@android:style/Theme.Material.NoActionBar">
        <item name="android:windowBackground">@drawable/window_bg</item>
        <item name="android:windowSplashScreenBackground">#050507</item>
        <item name="android:windowSplashScreenAnimatedIcon">@mipmap/ic_launcher</item>
        <item name="android:statusBarColor">#04050d</item>
        <item name="android:windowLightStatusBar">false</item>
        <item name="android:windowLightNavigationBar">false</item>
        <item name="android:navigationBarColor">#04050d</item>
    </style>
</resources>
EOF
for d in mdpi hdpi xhdpi xxhdpi xxxhdpi; do
  mkdir -p "$WORK/res/mipmap-$d"
  cp "$ROOT/android/app/src/main/res/mipmap-$d/ic_launcher.png" "$WORK/res/mipmap-$d/ic_launcher.png"
done
cat > "$WORK/AndroidManifest.xml" <<'EOF'
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.congoappdev.app">
    <uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />
    <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />
    <uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
    <uses-permission android:name="android.permission.CAMERA" />
    <uses-permission android:name="android.permission.RECORD_AUDIO" />
    <uses-permission android:name="android.permission.MODIFY_AUDIO_SETTINGS" />
    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />
    <uses-feature android:name="android.hardware.camera" android:required="false" />
    <uses-feature android:name="android.hardware.microphone" android:required="false" />
    <application android:label="@string/app_name" android:icon="@mipmap/ic_launcher"
        android:theme="@style/AppTheme" android:allowBackup="true"
        android:fullBackupContent="@xml/backup_rules" android:dataExtractionRules="@xml/data_extraction_rules"
        android:usesCleartextTraffic="false" android:networkSecurityConfig="@xml/network_security_config">
        <meta-data android:name="com.google.android.gms.ads.APPLICATION_ID" android:value="ca-app-pub-6561268823734922~9905428996" />
        <activity android:name=".MainActivity" android:exported="true"
            android:configChanges="orientation|screenSize|keyboardHidden">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
        <activity android:name=".ArticleActivity" android:exported="false"
            android:configChanges="orientation|screenSize|keyboardHidden" />
    </application>
</manifest>
EOF
cat > "$WORK/src/com/amgpickzappdev/app/MainActivity.java" <<'EOF'
package com.congoappdev.app;
import android.app.Activity;
import android.os.Bundle;
import android.view.View;
import android.webkit.WebSettings;
import android.webkit.WebView;
public class MainActivity extends Activity {
    private WebView web;
    private android.widget.FrameLayout miniRoot;
    private android.webkit.WebView miniWeb;
    private boolean miniExpanded = false;
    private int miniW = 0, miniH = 0, miniEnd = 0, miniBottom = 0;
    private boolean wasPaused = false;
    private android.webkit.ValueCallback<android.net.Uri[]> mFilePathCallback;
    private final int REQUEST_FILE = 4242;
    private android.net.Uri mCameraUri = null;
    private android.webkit.PermissionRequest pendingPerm;
    @Override public void onRequestPermissionsResult(int code, String[] perms, int[] results){
        super.onRequestPermissionsResult(code, perms, results);
        if (code == 5150 && pendingPerm != null){
            boolean ok = true;
            for (int r : results) if (r != android.content.pm.PackageManager.PERMISSION_GRANTED) ok = false;
            if (ok) pendingPerm.grant(pendingPerm.getResources()); else pendingPerm.deny();
            pendingPerm = null;
        }
    }
    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setMixedContentMode(android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setSafeBrowsingEnabled(true);
        s.setLoadWithOverviewMode(false);
        s.setUseWideViewPort(false);
        getWindow().setStatusBarColor(0xFF04050D);
        getWindow().setNavigationBarColor(0xFF04050D);
        web.setWebContentsDebuggingEnabled(true);
        web.setWebViewClient(new android.webkit.WebViewClient(){
            public boolean onConsoleMessage(android.webkit.ConsoleMessage m){
                android.util.Log.e("PBWEB", m.message() + " @" + m.sourceId() + ":" + m.lineNumber());
                return true;
            }
            public boolean shouldOverrideUrlLoading(android.webkit.WebView v, android.webkit.WebResourceRequest r){
                android.net.Uri u = r.getUrl();
                String scheme = u.getScheme();
                if (("http".equals(scheme) || "https".equals(scheme)) && !"localhost".equals(u.getHost())){
                    try{
                        android.net.Uri secure = "http".equals(scheme) ? u.buildUpon().scheme("https").build() : u;
                        startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW, secure));
                    }catch(Exception ignored){}
                    return true;
                }
                return false;
            }
            public void onReceivedError(android.webkit.WebView v, android.webkit.WebResourceRequest r, android.webkit.WebResourceError e){
                android.util.Log.e("PBWEB", "ERR " + r.getUrl() + " " + e.getDescription());
            }
            @Override public boolean onRenderProcessGone(android.webkit.WebView v, android.webkit.RenderProcessGoneDetail d){
                // The renderer was killed (usually in the background). Rebuild the screen instead of dying to a white page.
                try{ recreate(); }catch(Exception ignored){}
                return true;
            }
        });
        web.setWebChromeClient(new android.webkit.WebChromeClient(){
            @Override public boolean onShowFileChooser(android.webkit.WebView v, android.webkit.ValueCallback<android.net.Uri[]> cb, android.webkit.WebChromeClient.FileChooserParams params){
                if (mFilePathCallback != null) mFilePathCallback.onReceiveValue(null);
                mFilePathCallback = cb;
                try{
                    android.content.Intent gallery = new android.content.Intent(android.content.Intent.ACTION_PICK, android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI);
                    gallery.setType("image/*");
                    android.content.Intent chooser = new android.content.Intent(android.content.Intent.ACTION_CHOOSER);
                    chooser.putExtra(android.content.Intent.EXTRA_TITLE, "Profile photo");
                    chooser.putExtra(android.content.Intent.EXTRA_INTENT, gallery);
                    try{
                        android.content.Intent camera = new android.content.Intent(android.provider.MediaStore.ACTION_IMAGE_CAPTURE);
                        android.content.ContentValues cv = new android.content.ContentValues();
                        cv.put(android.provider.MediaStore.Images.Media.DISPLAY_NAME, "congo_avatar.jpg");
                        cv.put(android.provider.MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
                        if (android.os.Build.VERSION.SDK_INT >= 29) cv.put(android.provider.MediaStore.Images.Media.RELATIVE_PATH, "Pictures/CONGO");
                        mCameraUri = getContentResolver().insert(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cv);
                        if (mCameraUri != null) camera.putExtra(android.provider.MediaStore.EXTRA_OUTPUT, mCameraUri);
                        chooser.putExtra(android.content.Intent.EXTRA_INITIAL_INTENTS, new android.content.Intent[]{camera});
                    }catch(Exception ignored){ mCameraUri = null; }
                    startActivityForResult(chooser, REQUEST_FILE);
                }catch(Exception e){
                    mFilePathCallback = null;
                    return false;
                }
                return true;
            }
            @Override public void onPermissionRequest(final android.webkit.PermissionRequest request){
                boolean wantsCam = false, wantsMic = false;
                for (String r : request.getResources()){
                    if (android.webkit.PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(r)) wantsCam = true;
                    if (android.webkit.PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) wantsMic = true;
                }
                if (!wantsCam && !wantsMic){ request.deny(); return; }
                java.util.ArrayList<String> need = new java.util.ArrayList<>();
                if (wantsCam && checkSelfPermission(android.Manifest.permission.CAMERA) != android.content.pm.PackageManager.PERMISSION_GRANTED) need.add(android.Manifest.permission.CAMERA);
                if (wantsMic && checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) need.add(android.Manifest.permission.RECORD_AUDIO);
                if (!need.isEmpty()){ pendingPerm = request; requestPermissions(need.toArray(new String[0]), 5150); return; }
                request.grant(request.getResources());
            }
        });
        web.setBackgroundColor(0xFF04050D);
        web.setFocusable(true);
        web.setFocusableInTouchMode(true);
        getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        web.addJavascriptInterface(new Object(){
            @android.webkit.JavascriptInterface public void openArticle(String url){
                if (url == null || !url.startsWith("https://")) return;
                try{
                    android.content.Intent i = new android.content.Intent(MainActivity.this, ArticleActivity.class);
                    i.putExtra("url", url);
                    startActivity(i);
                }catch(Exception ignored){}
            }
            @android.webkit.JavascriptInterface public void openExternal(String url){
                if (url == null || !url.startsWith("https://")) return;
                try{
                    android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url));
                    startActivity(i);
                }catch(Exception ignored){
                    try{
                        android.content.Intent i2 = new android.content.Intent(MainActivity.this, ArticleActivity.class);
                        i2.putExtra("url", url);
                        startActivity(i2);
                    }catch(Exception ignored2){}
                }
            }
            @android.webkit.JavascriptInterface public String siteCookieState(String url){
                /* Whether this device still has cookies for a site - the best
                   cross-origin signal that a sportsbook session is saved. */
                try{
                    String host = android.net.Uri.parse(String.valueOf(url)).getHost();
                    if (host == null) return "";
                    String c = android.webkit.CookieManager.getInstance().getCookie("https://" + host + "/");
                    return (c == null || c.isEmpty()) ? "" : "1";
                }catch(Exception e){ return ""; }
            }
            @android.webkit.JavascriptInterface public void openBook(String url, String title, String bookId, String dashboard){
                if (url == null || !url.startsWith("https://")) return;
                try{
                    android.content.Intent i = new android.content.Intent(MainActivity.this, ArticleActivity.class);
                    i.putExtra("url", url);
                    i.putExtra("mode", "book");
                    i.putExtra("title", title);
                    i.putExtra("bookId", bookId);
                    i.putExtra("dashboard", dashboard);
                    startActivity(i);
                }catch(Exception ignored){}
            }
            @android.webkit.JavascriptInterface public String takeBookResult(){
                try{
                    String r = ArticleActivity.bookResultId + "|" + (ArticleActivity.bookResultLoggedIn ? "1" : "0") + "|" + ArticleActivity.bookResultUrl + "|" + ArticleActivity.bookAuthState;
                    ArticleActivity.bookResultId = "";
                    ArticleActivity.bookResultUrl = "";
                    ArticleActivity.bookResultLoggedIn = false;
                ArticleActivity.bookAuthState = "unknown";
                    return r;
                }catch(Exception e){ return ""; }
            }
            @android.webkit.JavascriptInterface public String takeStoreResult(){
                try{
                    String r = ArticleActivity.storeSuccessItem + "|" + ArticleActivity.storeSuccessSession;
                    ArticleActivity.storeSuccessItem = "";
                    ArticleActivity.storeSuccessSession = "";
                    return r;
                }catch(Exception e){ return ""; }
            }
            @android.webkit.JavascriptInterface public void shareTextNative(String text, String title){
                try{
                    android.content.Intent send = new android.content.Intent(android.content.Intent.ACTION_SEND);
                    send.setType("text/plain");
                    send.putExtra(android.content.Intent.EXTRA_TEXT, text);
                    if (title != null && !title.isEmpty()) send.putExtra(android.content.Intent.EXTRA_TITLE, title); if (title != null && !title.isEmpty()) send.putExtra(android.content.Intent.EXTRA_SUBJECT, title);
                    android.content.Intent chooser = android.content.Intent.createChooser(send, title != null && !title.isEmpty() ? title : "Share via");
                    chooser.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(chooser);
                }catch(Exception ignored){}
            }
            @android.webkit.JavascriptInterface public boolean shareTextToApp(String text, String title, String pkg){
                try{
                    if (pkg == null || pkg.isEmpty()) return false;
                    android.content.Intent send = new android.content.Intent(android.content.Intent.ACTION_SEND);
                    send.setType("text/plain");
                    send.putExtra(android.content.Intent.EXTRA_TEXT, text);
                    if (title != null && !title.isEmpty()){ send.putExtra(android.content.Intent.EXTRA_TITLE, title); send.putExtra(android.content.Intent.EXTRA_SUBJECT, title); }
                    send.setPackage(pkg);
                    send.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(send);
                    return true;
                }catch(Exception ignored){ return false; }
            }
            @android.webkit.JavascriptInterface public void adsSetBannerVisible(String unitId, boolean visible){
                try{ AdMobManager.setBannerVisible(MainActivity.this, unitId, visible); }catch(Exception ignored){}
            }
            @android.webkit.JavascriptInterface public void adsLoadInterstitial(String unitId){
                try{ AdMobManager.loadInterstitial(MainActivity.this, unitId); }catch(Exception ignored){}
            }
            @android.webkit.JavascriptInterface public void adsShowInterstitial(){
                try{ AdMobManager.showInterstitialIfReady(MainActivity.this); }catch(Exception ignored){}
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
            @android.webkit.JavascriptInterface public void openMiniStream(String url, String title){
                if (url == null || !url.startsWith("https://")) return;
                try{ runOnUiThread(() -> showMiniStream(url, title)); }catch(Exception ignored){}
            }
            @android.webkit.JavascriptInterface public void closeMiniStream(){
                try{ runOnUiThread(() -> hideMiniStream()); }catch(Exception ignored){}
            }
        }, "CongoNative");
        web.getSettings().setBuiltInZoomControls(false);
        web.setScrollbarFadingEnabled(false);
        web.getSettings().setDisplayZoomControls(false);
        web.getSettings().setTextZoom(100);
        web.loadUrl("file:///android_asset/index.html");
        setContentView(web);
        try{ AdMobManager.init(this); }catch(Exception ignored){}
    }
    @Override protected void onActivityResult(int requestCode, int resultCode, android.content.Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQUEST_FILE) return;
        android.net.Uri[] results = null;
        try {
            if (resultCode == RESULT_OK) {
                if (data != null && data.getData() != null) {
                    results = new android.net.Uri[]{ data.getData() };
                } else if (data != null && data.getClipData() != null) {
                    int n = data.getClipData().getItemCount();
                    results = new android.net.Uri[n];
                    for (int i = 0; i < n; i++) results[i] = data.getClipData().getItemAt(i).getUri();
                } else if (mCameraUri != null) {
                    results = new android.net.Uri[]{ mCameraUri };
                } else if (data != null && data.getExtras() != null && data.getExtras().get("data") instanceof android.graphics.Bitmap) {
                    android.graphics.Bitmap bmp = (android.graphics.Bitmap) data.getExtras().get("data");
                    java.io.File f = new java.io.File(getCacheDir(), "avatar_tmp.jpg");
                    java.io.FileOutputStream fos = new java.io.FileOutputStream(f);
                    bmp.compress(android.graphics.Bitmap.CompressFormat.JPEG, 90, fos);
                    fos.close();
                    results = new android.net.Uri[]{ android.net.Uri.fromFile(f) };
                }
            }
        } catch (Exception ignored) { results = null; }
        if (mFilePathCallback != null) {
            try { mFilePathCallback.onReceiveValue(results); } catch (Exception ignored) {}
            mFilePathCallback = null;
        }
        mCameraUri = null;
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
            if (miniWeb != null){ try{ miniWeb.loadUrl("about:blank"); }catch(Exception ignored){} try{ miniWeb.destroy(); }catch(Exception ignored){} miniWeb = null; }
            if (miniRoot != null && miniRoot.getParent() != null){ ((android.view.ViewGroup) miniRoot.getParent()).removeView(miniRoot); }
            miniRoot = null; miniExpanded = false;
        }catch(Exception ignored){}
    }
    private void showMiniStream(String url, String title){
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
            android.widget.LinearLayout head = new android.widget.LinearLayout(this);
            head.setOrientation(android.widget.LinearLayout.HORIZONTAL);
            head.setGravity(android.view.Gravity.CENTER_VERTICAL);
            head.setPadding(miniDp(10), 0, miniDp(4), 0);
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
            closeBtn.setText("✕"); closeBtn.setTextColor(0xFFFDA4AF); closeBtn.setTextSize(15); closeBtn.setGravity(android.view.Gravity.CENTER);
            closeBtn.setPadding(miniDp(10), miniDp(6), miniDp(10), miniDp(6));
            head.addView(expBtn); head.addView(closeBtn);
            card.addView(head, new android.widget.LinearLayout.LayoutParams(android.view.ViewGroup.LayoutParams.MATCH_PARENT, miniDp(38)));
            miniWeb = new android.webkit.WebView(this);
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
            miniH = (int) (miniW * 9f / 16f) + miniDp(38);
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
            toggleMiniExpand();
            miniWeb.loadUrl(url);
        }catch(Exception ignored){}
    }

    @Override public void onBackPressed() {
        if (miniRoot != null && miniRoot.getParent() != null){
            if (miniExpanded) toggleMiniExpand(); else hideMiniStream();
            return;
        }
        if (web != null && web.canGoBack()) web.goBack(); else super.onBackPressed();
    }
    @Override protected void onPause() {
        wasPaused = true;
        super.onPause();
        try{ android.webkit.CookieManager.getInstance().flush(); }catch(Exception ignored){}
        try{ if (web != null){ web.onPause(); web.pauseTimers(); } }catch(Exception ignored){}
    }

    @Override protected void onResume() {
        super.onResume();
        try{
            if (web != null){
                web.onResume(); web.resumeTimers();
                if (wasPaused){
                    // If the renderer was killed in the background the page is blank - reload it.
                    web.evaluateJavascript("(function(){try{return (document && document.body && document.body.children && document.body.children.length) ? 'ok' : 'blank';}catch(e){return 'blank';}})()", value -> {
                        try{ if (value != null && value.indexOf("blank") >= 0) web.reload(); }catch(Exception ignored){}
                    });
                }
            }
        }catch(Exception ignored){}
        wasPaused = false;
    }

    @Override protected void onDestroy() {
        if (web != null) { web.destroy(); }
        super.onDestroy();
    }
}
EOF
cat > "$WORK/src/com/amgpickzappdev/app/ArticleActivity.java" <<'EOF'
package com.congoappdev.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

/**
 * In-app Live Wire article browser: keeps ESPN story pages inside AMGPICKZ
 * (own toolbar + WebView) instead of handing off to an external browser.
 */
public class ArticleActivity extends Activity {
    private WebView web;
    private ProgressBar bar;
    private TextView titleView;
    private TextView overlayView;
    public static String bookResultId = "";
    public static String storeSuccessItem = "";
    public static String storeSuccessSession = "";
    public static String bookResultUrl = "";
    public static boolean bookResultLoggedIn = false;
    public static String bookAuthState = "unknown";
    private boolean sawLoginPage = false;
    private String bookIdExtra = "";
    private String dashboardExtra = "";
    private boolean redirectedDash = false;
    private android.webkit.GeolocationPermissions.Callback pendingGeoCallback;
    private String pendingGeoOrigin;
    private static final int GEO_REQUEST = 4711;
    private android.location.LocationManager locMgr;
    private android.location.LocationListener locListener;
    private volatile android.location.Location lastFix;
    private String geoShim = null;
    private int layoutWidth = 1280;
    private boolean desktopView = false;
    private String defaultUa = null;
    private String mobileUa = null;
    private String desktopUa = null;
    private boolean cfRetried = false;
    private boolean pxResetDone = false;
    private boolean appWallSwitched = false;
    private boolean geoWallHandled = false;
    private Button modeBtn = null;
    private Button zoomOutBtn = null;
    private Button zoomInBtn = null;
    private android.webkit.ValueCallback<android.net.Uri[]> filePathCallback = null;
    private static final int FILE_CHOOSER_REQUEST = 4713;
    private static final String DESKTOP_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36";
    private static final String MOBILE_UA = "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36";

    private void clearSiteCookies(String url) {
        try {
            android.webkit.CookieManager cm = android.webkit.CookieManager.getInstance();
            java.util.Set<String> names = new java.util.LinkedHashSet<>();
            java.util.List<String> hosts = new java.util.ArrayList<>();
            try {
                String host = android.net.Uri.parse(url).getHost();
                if (host != null) {
                    hosts.add(host);
                    String h = host;
                    while (h.contains(".")) {
                        int dot = h.indexOf('.');
                        h = h.substring(dot + 1);
                        if (h.contains(".")) hosts.add(h);
                    }
                }
                for (String hh : hosts) {
                    String cs = cm.getCookie("https://" + hh + "/");
                    if (cs != null) for (String part : cs.split(";")) {
                        String name = part.split("=", 2)[0].trim();
                        if (!name.isEmpty()) names.add(name);
                    }
                }
            } catch (Exception ignored) {}
            for (String name : names) {
                try { cm.setCookie(url, name + "=; Expires=Thu, 01 Jan 1970 00:00:00 GMT; Path=/"); } catch (Exception ignored) {}
                for (String hh : hosts) {
                    if (hh.equals(hosts.isEmpty() ? "" : hosts.get(0))) continue;
                    try { cm.setCookie(url, name + "=; Expires=Thu, 01 Jan 1970 00:00:00 GMT; Domain=." + hh + "; Path=/"); } catch (Exception ignored) {}
                }
            }
            cm.flush();
        } catch (Exception ignored) {}
    }

    private void resetStuckChallengeSession() {
        try {
            String u = web != null ? web.getUrl() : null;
            if (u != null) clearSiteCookies(u);
            try { if (web != null) web.clearCache(true); } catch (Exception ignored) {}
            // NOTE: WebStorage.deleteAllData() is intentionally NOT used here - it would wipe the app saved login/storage.
            try { if (web != null) web.getSettings().setCacheMode(android.webkit.WebSettings.LOAD_NO_CACHE); } catch (Exception ignored) {}
            try { if (web != null) web.reload(); } catch (Exception ignored) {}
            try {
                new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
                    try { if (web != null) web.getSettings().setCacheMode(android.webkit.WebSettings.LOAD_CACHE_ELSE_NETWORK); } catch (Exception ignored) {}
                }, 4000);
            } catch (Exception ignored) {}
        } catch (Exception ignored) {}
    }

    private static boolean isAppScheme(String sch) {
        return sch != null && (sch.equals("instagram") || sch.equals("facebook") || sch.equals("fb") || sch.equals("fbapi")
                || sch.equals("twitter") || sch.equals("x") || sch.equals("tg") || sch.equals("telegram")
                || sch.equals("discord") || sch.equals("tiktok") || sch.equals("snapchat") || sch.equals("whatsapp")
                || sch.equals("youtube") || sch.equals("linkedin") || sch.equals("reddit") || sch.equals("twitch") || sch.equals("spotify"));
    }

    private static String webFallbackForScheme(String sch, String us) {
        try {
            String low = us != null ? us.toLowerCase() : "";
            if ("instagram".equals(sch)) return low.contains("login") || low.contains("auth") ? "https://www.instagram.com/accounts/login/" : "https://www.instagram.com/";
            if ("facebook".equals(sch) || "fb".equals(sch) || "fbapi".equals(sch)) return "https://www.facebook.com/";
            if ("twitter".equals(sch) || "x".equals(sch)) return "https://x.com/";
            if ("tg".equals(sch) || "telegram".equals(sch)) return "https://web.telegram.org/";
            if ("discord".equals(sch)) return "https://discord.com/app";
            if ("tiktok".equals(sch)) return "https://www.tiktok.com/";
            if ("snapchat".equals(sch)) return "https://www.snapchat.com/";
            if ("whatsapp".equals(sch)) return "https://web.whatsapp.com/";
            if ("youtube".equals(sch)) return "https://www.youtube.com/";
            if ("linkedin".equals(sch)) return "https://www.linkedin.com/";
            if ("reddit".equals(sch)) return "https://www.reddit.com/";
            if ("twitch".equals(sch)) return "https://www.twitch.tv/";
            if ("spotify".equals(sch)) return "https://open.spotify.com/";
        } catch (Exception ignored) {}
        return null;
    }

    private void injectMobileViewportFix(WebView v) {
        try {
            v.evaluateJavascript("(function(){try{var m=document.querySelector('meta[name=\"viewport\"]');if(!m){m=document.createElement('meta');m.setAttribute('name','viewport');(document.head||document.documentElement).appendChild(m);}m.setAttribute('content','width=device-width, initial-scale=1');if(!document.getElementById('congoMobileFix')){var st=document.createElement('style');st.id='congoMobileFix';st.textContent='html,body{max-width:100%!important}img,svg,video,canvas{max-width:100%!important;height:auto}';(document.head||document.documentElement).appendChild(st);}}catch(e){}})();", null);
        } catch (Exception ignored) {}
    }

    private void probeBookAuthState(WebView v) {
        try {
            v.evaluateJavascript("(function(){try{var scope=document.querySelector('header')||document.querySelector('nav')||document.body;if(!scope)return '{}';var st=(scope.innerText||'').toLowerCase();var els=scope.querySelectorAll('a,button,[role=\"button\"]');var loginBtn=false;for(var i=0;i<els.length;i++){var el=els[i];var x=(el.innerText||'').trim().toLowerCase();if(!(x==='log in'||x==='login'||x==='sign in'||x==='sign up'||x==='join'||x==='join now'))continue;var r=null;try{r=el.getBoundingClientRect();}catch(e){}if(r&&(r.width===0||r.height===0||r.top>180))continue;loginBtn=true;break;}var markers=/log out|sign out|my account|my bets|deposit|cashier|my portfolio|balance|wallet|open bets|account settings/.test(st)||!!scope.querySelector('img[alt*=\"avatar\" i],[aria-label*=\"account\" i],[aria-label*=\"profile\" i],[aria-label*=\"balance\" i],[aria-label*=\"wallet\" i],[data-testid*=\"account\" i],[data-testid*=\"profile\" i],[data-testid*=\"balance\" i],[data-testid*=\"wallet\" i],[class*=\"avatar\" i]');var path=(location.pathname||'').toLowerCase();var dashPath=/(portfolio|account|my-bets|cashier|wallet|dashboard)/.test(path)&&!/(login|sign-in|signin)/.test(path);return JSON.stringify({loginBtn:loginBtn,markers:markers,dashPath:dashPath});}catch(e){return '{}';}})();", r -> {
                try {
                    String s = r != null ? r.replace("\\\"", "\"") : "";
                    boolean loginBtn = s.contains("\"loginBtn\":true");
                    boolean markers = s.contains("\"markers\":true");
                    boolean dashPath = s.contains("\"dashPath\":true");
                    if ((markers && !loginBtn) || (dashPath && !loginBtn && markers)) { bookAuthState = "in"; bookResultLoggedIn = true; }
                    else if (loginBtn && !markers && !dashPath) { bookAuthState = "out"; }
                    else if (dashPath && !loginBtn) { bookAuthState = "unknown"; }
                    else bookAuthState = "unknown";
                } catch (Exception ignored) {}
            });
        } catch (Exception ignored) {}
    }

    private void updateModeBtn() {
        if (modeBtn == null) return;
        try {
            modeBtn.setText(desktopView ? "DESKTOP" : "MOBILE");
            modeBtn.setContentDescription(desktopView ? "Desktop view — tap for mobile view" : "Mobile view — tap for desktop view");
        } catch (Exception ignored) {}
    }

    private void applyViewMode(boolean reloadPage) {
        if (web == null) return;
        try {
            WebSettings s = web.getSettings();
            if (desktopView) {
                s.setUserAgentString(desktopUa != null ? desktopUa : DESKTOP_UA);
                s.setUseWideViewPort(true);
                s.setLoadWithOverviewMode(false);
                web.setInitialScale(0);
            } else {
                s.setUserAgentString(mobileUa != null ? mobileUa : MOBILE_UA);
                s.setUseWideViewPort(false);
                s.setLoadWithOverviewMode(false);
                s.setLoadWithOverviewMode(false);
                try { s.setLayoutAlgorithm(WebSettings.LayoutAlgorithm.TEXT_AUTOSIZING); } catch (Exception ignored) {}
                web.setInitialScale(100);
            }
            if (reloadPage) {
                String cur = web.getUrl();
                if (cur != null) web.loadUrl(cur); else web.reload();
            }
        } catch (Exception ignored) {}
    }

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(0xFF04050D);
        getWindow().setNavigationBarColor(0xFF04050D);

        android.widget.FrameLayout root = new android.widget.FrameLayout(this);
        root.setBackgroundColor(0xFF0A0E1A);
        LinearLayout rootCol = new LinearLayout(this);
        rootCol.setOrientation(LinearLayout.VERTICAL);
        rootCol.setBackgroundColor(0xFF0A0E1A);
        root.addView(rootCol, new android.widget.FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout toolbar = new LinearLayout(this);
        toolbar.setOrientation(LinearLayout.HORIZONTAL);
        toolbar.setGravity(Gravity.CENTER_VERTICAL);
        toolbar.setBackgroundColor(0xFF0A0E1A);
        toolbar.setPadding(dp(8), dp(10), dp(8), dp(10));

        String mode = getIntent().getStringExtra("mode");
        String bookTitle = getIntent().getStringExtra("title");
        bookIdExtra = getIntent().getStringExtra("bookId") != null ? getIntent().getStringExtra("bookId") : "";
        dashboardExtra = getIntent().getStringExtra("dashboard") != null ? getIntent().getStringExtra("dashboard") : "";
        try{ layoutWidth = getIntent().getIntExtra("lw", 1280); }catch(Exception ignored){}
        try{
            String prefView = getSharedPreferences("congo_book_view_v2", MODE_PRIVATE).getString("view_" + bookIdExtra, "");
            if ("desktop".equals(prefView)) desktopView = true;
            else if ("mobile".equals(prefView)) desktopView = false;
            else desktopView = ("underdog".equals(bookIdExtra) || "prophetx".equals(bookIdExtra) || "thescore".equals(bookIdExtra));
        }catch(Exception ignored){ desktopView = ("underdog".equals(bookIdExtra) || "prophetx".equals(bookIdExtra) || "thescore".equals(bookIdExtra)); }
        if ("fanduel".equals(bookIdExtra) || "draftkings".equals(bookIdExtra) || "betmgm".equals(bookIdExtra) || "caesars".equals(bookIdExtra) || "superbook".equals(bookIdExtra) || "fanatics".equals(bookIdExtra)) {
            // PerimeterX-heavy books: their bot check fails press-&-hold when a desktop UA hits a touchscreen
            // phone, so these always cold-start in mobile view (the in-session toggle still works).
            desktopView = false;
        }
        if ("ballybet".equals(bookIdExtra)) {
            // Bally Bet's desktop web demands the GeoComply desktop plugin instead of using the
            // phone's built-in location, so it always cold-starts in mobile view (native HTML5
            // geolocation via the shim/prompt flow below). The in-session toggle still works;
            // the geo-wall watchdog switches back to mobile if the plugin wall appears.
            desktopView = false;
        }
        if ("prophetx".equals(bookIdExtra)) {
            // ProphetX's web platform refuses phone-width screens with an app-download QR wall
            // ("screen too small for the web platform") and offers no web login there, so it always
            // runs in the wide desktop layout with the innerWidth/screen shim. The view toggle is
            // hidden for this book below so it cannot be switched back into the wall.
            desktopView = true;
            try{ getSharedPreferences("congo_book_view_v2", MODE_PRIVATE).edit().putString("view_" + bookIdExtra, "desktop").apply(); }catch(Exception ignored){}
        }
        boolean isBook = "book".equals(mode);
        Button backBtn = new Button(this);
        backBtn.setText(isBook ? "← AMGPICKZ" : "← Live Wire");
        backBtn.setTextColor(Color.WHITE);
        backBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        backBtn.setAllCaps(false);
        backBtn.setMinWidth(0);
        backBtn.setPadding(dp(6), dp(6), dp(6), dp(6));
        backBtn.setBackgroundColor(0x00000000);
        backBtn.setOnClickListener(v -> { if (web != null && web.canGoBack()) web.goBack(); else finish(); });
        toolbar.addView(backBtn);

        TextView title = new TextView(this);
        title.setText(bookTitle != null && !bookTitle.isEmpty() ? bookTitle : "📰 LIVE WIRE");
        titleView = title;
        title.setTextColor(Color.WHITE);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        title.setTypeface(title.getTypeface(), android.graphics.Typeface.BOLD);
        title.setSingleLine(true);
        title.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams titleLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
        titleLp.leftMargin = dp(6);
        toolbar.addView(title, titleLp);

        Button refreshBtn = new Button(this);
        refreshBtn.setText("↻");
        refreshBtn.setTextColor(Color.WHITE);
        refreshBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        refreshBtn.setMinWidth(0);
        refreshBtn.setPadding(dp(8), dp(6), dp(8), dp(6));
        refreshBtn.setBackgroundColor(0x00000000);
        refreshBtn.setOnClickListener(v -> { if (web != null) web.reload(); });
        toolbar.addView(refreshBtn);
        if (isBook) {
            modeBtn = new Button(this);
            modeBtn.setTextColor(Color.WHITE);
            modeBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
            modeBtn.setTypeface(null, android.graphics.Typeface.BOLD);
            modeBtn.setAllCaps(false);
            modeBtn.setMinWidth(0);
            modeBtn.setMinimumHeight(dp(36));
            modeBtn.setPadding(dp(10), dp(5), dp(10), dp(5));
            try {
                android.graphics.drawable.GradientDrawable modeBg = new android.graphics.drawable.GradientDrawable(
                        android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT,
                        new int[]{0xFF0891B2, 0xFF7C3AED, 0xFFDB2777});
                modeBg.setCornerRadius(dp(999));
                modeBg.setStroke(dp(1), 0xFF67E8F9);
                modeBtn.setBackground(modeBg);
            } catch (Exception ignored) { modeBtn.setBackgroundColor(0xFF1B2133); }
            modeBtn.setOnTouchListener((v, event) -> {
                try {
                    if (event.getAction() == android.view.MotionEvent.ACTION_DOWN) {
                        v.animate().scaleX(0.84f).scaleY(0.84f).setDuration(85).start();
                    } else if (event.getAction() == android.view.MotionEvent.ACTION_UP || event.getAction() == android.view.MotionEvent.ACTION_CANCEL) {
                        v.animate().scaleX(1.12f).scaleY(1.12f).setInterpolator(new android.view.animation.OvershootInterpolator(3.0f)).setDuration(150).withEndAction(() -> v.animate().scaleX(1f).scaleY(1f).setDuration(170).start()).start();
                    }
                } catch (Exception ignored) {}
                return false;
            });
            modeBtn.setOnClickListener(v -> {
                desktopView = !desktopView;
                try{ getSharedPreferences("congo_book_view_v2", MODE_PRIVATE).edit().putString("view_" + bookIdExtra, desktopView ? "desktop" : "mobile").apply(); }catch(Exception ignored){}
                applyViewMode(true);
                updateModeBtn();
            });
            if (!"prophetx".equals(bookIdExtra)) toolbar.addView(modeBtn);
            updateModeBtn();
        }

        Button closeBtn = new Button(this);
        closeBtn.setText("✕");
        closeBtn.setTextColor(Color.WHITE);
        closeBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        closeBtn.setTypeface(null, android.graphics.Typeface.BOLD);
        closeBtn.setAllCaps(false);
        closeBtn.setMinWidth(dp(38));
        closeBtn.setMinimumHeight(dp(36));
        closeBtn.setPadding(dp(10), dp(6), dp(10), dp(6));
        try {
            android.graphics.drawable.GradientDrawable closeBg = new android.graphics.drawable.GradientDrawable();
            closeBg.setColor(0xFF1B2133);
            closeBg.setCornerRadius(dp(10));
            closeBg.setStroke(dp(1), 0xFFF43F5E);
            closeBtn.setBackground(closeBg);
        } catch (Exception ignored) {}
        closeBtn.setContentDescription("Close page and return to AMGPICKZ");
        closeBtn.setOnTouchListener((v, event) -> {
            try {
                if (event.getAction() == android.view.MotionEvent.ACTION_DOWN) {
                    v.animate().scaleX(0.84f).scaleY(0.84f).setDuration(85).start();
                } else if (event.getAction() == android.view.MotionEvent.ACTION_UP || event.getAction() == android.view.MotionEvent.ACTION_CANCEL) {
                    v.animate().scaleX(1.12f).scaleY(1.12f).setInterpolator(new android.view.animation.OvershootInterpolator(3.0f)).setDuration(150).withEndAction(() -> v.animate().scaleX(1f).scaleY(1f).setDuration(170).start()).start();
                }
            } catch (Exception ignored) {}
            return false;
        });
        closeBtn.setOnClickListener(v -> finish());
        LinearLayout.LayoutParams closeLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        closeLp.leftMargin = dp(4);
        toolbar.addView(closeBtn, closeLp);

        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        bar.setProgress(0);
        rootCol.addView(toolbar);
        rootCol.addView(bar, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(3)));

        web = new WebView(this);
        try{ web.setOnLongClickListener(v -> true); }catch(Exception ignored){}
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setSafeBrowsingEnabled(true);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setTextZoom(100);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setDatabaseEnabled(true);
        if (isBook) { s.setCacheMode(android.webkit.WebSettings.LOAD_CACHE_ELSE_NETWORK); }
        s.setGeolocationEnabled(true);
        try{ defaultUa = s.getUserAgentString(); }catch(Exception ignored){}
        try{
            if (defaultUa != null) {
                mobileUa = defaultUa.replace("; wv", "");
                String chromeVer = "124.0.0.0";
                try {
                    java.util.regex.Matcher mm = java.util.regex.Pattern.compile("Chrome/(\\d+\\.\\d+\\.\\d+\\.\\d+)").matcher(defaultUa);
                    if (mm.find()) chromeVer = mm.group(1);
                } catch (Exception ignored) {}
                desktopUa = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/" + chromeVer + " Safari/537.36";
            }
        }catch(Exception ignored){}
        if (isBook) {
            // Book pages: mobile layout by default (responsive sites fit the phone, nothing clips off-screen);
            // desktop only for books whose mobile web is blocked (Underdog/ProphetX) or when the user picks
            // Desktop in the toolbar. The choice is remembered per book and always stays inside AMGPICKZ.
            if (desktopView) {
                s.setUserAgentString(desktopUa != null ? desktopUa : DESKTOP_UA);
                s.setLoadWithOverviewMode(false);
            } else {
                s.setUserAgentString(mobileUa != null ? mobileUa : MOBILE_UA);
                s.setUseWideViewPort(false);
                try{ s.setLayoutAlgorithm(WebSettings.LayoutAlgorithm.TEXT_AUTOSIZING); }catch(Exception ignored){}
                web.setInitialScale(100);
            }
        }
        if (isBook){ s.setBuiltInZoomControls(true); s.setDisplayZoomControls(false); }
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        try{
            android.webkit.CookieManager cm = android.webkit.CookieManager.getInstance();
            cm.setAcceptCookie(true);
            cm.setAcceptThirdPartyCookies(web, true);
        }catch(Exception ignored){}
        bar.setIndeterminate(true);
        bar.setVisibility(View.VISIBLE);
        web.setAlpha(0f);
        web.setBackgroundColor(0xFF0A0E1A);
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onProgressChanged(WebView v, int p) {
                bar.setIndeterminate(false);
                bar.setProgress(p);
                bar.setVisibility(p >= 100 ? View.GONE : View.VISIBLE);
            }
            @Override public boolean onCreateWindow(WebView view, boolean isDialog, boolean isUserGesture, android.os.Message resultMsg) {
                // Popup windows (OAuth sign-in, wallet connect, share flows): mirror the popup
                // navigation into our single WebView so the flow continues inside AMGPICKZ.
                try {
                    WebView popup = new WebView(ArticleActivity.this);
                    popup.getSettings().setJavaScriptEnabled(true);
                    popup.getSettings().setDomStorageEnabled(true);
                    popup.setWebViewClient(new WebViewClient() {
                        @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                            String sch = r.getUrl().getScheme();
                            if ("http".equals(sch) || "https".equals(sch)) { try { web.loadUrl(r.getUrl().toString()); } catch (Exception ignored) {} }
                            return true;
                        }
                        @Override public void onPageStarted(WebView v, String u, android.graphics.Bitmap favicon) {
                if (isBook && !desktopView && !("fanduel".equals(bookIdExtra) || "draftkings".equals(bookIdExtra) || "betmgm".equals(bookIdExtra) || "caesars".equals(bookIdExtra) || "superbook".equals(bookIdExtra) || "fanatics".equals(bookIdExtra))) injectMobileViewportFix(v);
                            if (u != null && web != null) { try { web.loadUrl(u); } catch (Exception ignored) {} }
                        }
                    });
                    WebView.WebViewTransport transport = (WebView.WebViewTransport) resultMsg.obj;
                    transport.setWebView(popup);
                    resultMsg.sendToTarget();
                    return true;
                } catch (Exception ignored) { return false; }
            }
            @Override public boolean onShowFileChooser(WebView webView, android.webkit.ValueCallback<android.net.Uri[]> callback, android.webkit.WebChromeClient.FileChooserParams params) {
                // File inputs (ID/selfie upload during book signup/KYC): hand to the system picker.
                if (ArticleActivity.this.filePathCallback != null) { try { ArticleActivity.this.filePathCallback.onReceiveValue(null); } catch (Exception ignored) {} }
                ArticleActivity.this.filePathCallback = callback;
                try {
                    android.content.Intent intent;
                    try { intent = params.createIntent(); }
                    catch (Exception e) { intent = new android.content.Intent(android.content.Intent.ACTION_GET_CONTENT); intent.addCategory(android.content.Intent.CATEGORY_OPENABLE); intent.setType("image/*"); }
                    startActivityForResult(intent, FILE_CHOOSER_REQUEST);
                    return true;
                } catch (Exception e) {
                    ArticleActivity.this.filePathCallback = null;
                    return false;
                }
            }
            @Override public void onGeolocationPermissionsShowPrompt(String origin, android.webkit.GeolocationPermissions.Callback callback) {
                if (checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED
                        || checkSelfPermission(android.Manifest.permission.ACCESS_COARSE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    callback.invoke(origin, true, false);
                } else {
                    pendingGeoCallback = callback;
                    pendingGeoOrigin = origin;
                    try{ requestPermissions(new String[]{android.Manifest.permission.ACCESS_FINE_LOCATION, android.Manifest.permission.ACCESS_COARSE_LOCATION}, GEO_REQUEST); }catch(Exception ignored){}
                }
            }
            @Override public void onReceivedTitle(WebView v, String t) {
                if (titleView != null && t != null && !t.isEmpty()) titleView.setText(t);
            }
        });
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String scheme = u.getScheme();
                if ("http".equals(scheme) || "https".equals(scheme)) return false;
                if (isBook){
                    // Stay inside AMGPICKZ: don't hand off to the book's native app via deep link.
                    // Use the web fallback URL if the deep link carries one, otherwise swallow it.
                    try{
                        String us = u.toString();
                        int fb = us.indexOf("browser_fallback_url=");
                        if (fb >= 0){
                            String fbv = us.substring(fb + "browser_fallback_url=".length()).split(";")[0];
                            v.loadUrl(Uri.decode(fbv));
                        }
                    }catch(Exception ignored){}
                    return true;
                }
                String sch2 = u.getScheme();
                if ("https".equals(sch2) || "http".equals(sch2) || "tel".equals(sch2) || "mailto".equals(sch2)) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) {}
                    return true;
                }
                // App deep links from web pages (e.g. Instagram's "Open Instagram" button):
                // hand off to the native app where the user is already signed in; if the app
                // is missing, load the web equivalent in-page instead of a dead end.
                if (sch2 != null && sch2.equals("intent")) {
                    try {
                        String us2 = u.toString();
                        int fb2 = us2.indexOf("browser_fallback_url=");
                        if (fb2 >= 0) {
                            String fbv2 = us2.substring(fb2 + "browser_fallback_url=".length()).split(";")[0].split("#")[0];
                            if (!fbv2.isEmpty()) v.loadUrl(Uri.decode(fbv2));
                        }
                    } catch (Exception ignored) {}
                    return true;
                }
                if (isAppScheme(sch2)) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, u));
                        return true;
                    } catch (Exception ignored) {
                        try {
                            String web = webFallbackForScheme(sch2, u.toString());
                            if (web != null) v.loadUrl(web);
                        } catch (Exception ignored2) {}
                        return true;
                    }
                }
                return true;
            }
            @Override public void onPageStarted(WebView v, String u, android.graphics.Bitmap favicon) {
                if (desktopView && !("underdog".equals(bookIdExtra) || "prophetx".equals(bookIdExtra) || "thescore".equals(bookIdExtra))) { try{ v.evaluateJavascript("(function(){try{var LW=1280;var sc=Math.max(0.5,Math.min(1,(window.screen&&window.screen.width?window.screen.width:384)/LW));var m=document.querySelector('meta[name=\"viewport\"]');if(m){m.setAttribute('content','width='+LW+', initial-scale='+sc);}}catch(e){}})();", null); }catch(Exception ignored){} }
                if (desktopView && ("underdog".equals(bookIdExtra) || "prophetx".equals(bookIdExtra) || "thescore".equals(bookIdExtra))) { try{ v.evaluateJavascript("(function(){try{var LW=1280;try{var bw=window.__amgpickzGeoFix&&window.__amgpickzGeoFix.getLayoutWidth();if(bw)LW=parseInt(bw)||1280;}catch(e){}var sc=Math.max(0.5,Math.min(1,(window.screen&&window.screen.width?window.screen.width:384)/LW));var m=document.querySelector('meta[name=\"viewport\"]');if(m){m.setAttribute('content','width='+LW+', initial-scale='+sc);}try{Object.defineProperty(window,'innerWidth',{get:function(){return LW;},configurable:true});}catch(e){}try{Object.defineProperty(screen,'width',{get:function(){return LW;},configurable:true});}catch(e){}try{Object.defineProperty(screen,'availWidth',{get:function(){return LW;},configurable:true});}catch(e){}if(window.matchMedia){var om=window.matchMedia.bind(window);window.matchMedia=function(q){try{if(/max-width/.test(q))return {matches:false,media:q,addEventListener:function(){},removeEventListener:function(){},addListener:function(){},removeListener:function(){}};if(/min-width/.test(q))return {matches:true,media:q,addEventListener:function(){},removeEventListener:function(){},addListener:function(){},removeListener:function(){}};}catch(e){}return om(q);};}}catch(e){}})();", null); }catch(Exception ignored){} }
                if (geoShim != null && !("fanduel".equals(bookIdExtra) || "draftkings".equals(bookIdExtra) || "betmgm".equals(bookIdExtra) || "caesars".equals(bookIdExtra) || "superbook".equals(bookIdExtra))) { try{ v.evaluateJavascript(geoShim, null); }catch(Exception ignored){} }
            }
            @Override public void onPageFinished(WebView v, String u) {
                if (isBook && !desktopView && !("fanduel".equals(bookIdExtra) || "draftkings".equals(bookIdExtra) || "betmgm".equals(bookIdExtra) || "caesars".equals(bookIdExtra) || "superbook".equals(bookIdExtra) || "fanatics".equals(bookIdExtra))) injectMobileViewportFix(v);
                v.animate().alpha(1f).setDuration(250).start();
                if (overlayView != null && overlayView.getVisibility() == View.VISIBLE) {
                    overlayView.animate().alpha(0f).setDuration(300).withEndAction(() -> overlayView.setVisibility(View.GONE)).start();
                }
                try{ android.webkit.CookieManager.getInstance().flush(); }catch(Exception ignored){}
                if (isBook) {
                    try{ new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> probeBookAuthState(v), 1500); }catch(Exception ignored){}
                try{ new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> probeBookAuthState(v), 3500); }catch(Exception ignored){}
                try{ new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> probeBookAuthState(v), 6500); }catch(Exception ignored){}
                try{ new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
                    try {
                        if (pxResetDone || web == null) return;
                        v.evaluateJavascript("(document.body&&document.body.innerText||'').indexOf('Press & Hold')>=0||(document.body&&document.body.innerText||'').indexOf('Before we continue')>=0", r -> {
                            try {
                                if (r != null && r.contains("true")) {
                                    pxResetDone = true;
                                    resetStuckChallengeSession();
                                }
                            } catch (Exception ignored) {}
                        });
                    } catch (Exception ignored) {}
                }, 15000); }catch(Exception ignored){}
                try{ new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
                    try {
                        if (cfRetried || web == null) return;
                        v.evaluateJavascript("(document.body&&document.body.innerText||'').indexOf('security verification')>=0", r -> {
                            try { if (r != null && r.contains("true")) { cfRetried = true; web.reload(); } } catch (Exception ignored) {}
                        });
                    } catch (Exception ignored) {}
                }, 12000); }catch(Exception ignored){}
                try{ new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
                    try {
                        if (appWallSwitched || web == null) return;
                        v.evaluateJavascript("(function(){var t=(document.body&&document.body.innerText||'').toLowerCase();return /too small for the web platform|better on your phone|mobile web is coming soon|scan the code to/.test(t);})()", r -> {
                            try {
                                if (r != null && r.contains("true")) {
                                    appWallSwitched = true;
                                    desktopView = true;
                                    try{ getSharedPreferences("congo_book_view_v2", MODE_PRIVATE).edit().putString("view_" + bookIdExtra, "desktop").apply(); }catch(Exception ignored){}
                                    applyViewMode(true);
                                    updateModeBtn();
                                }
                            } catch (Exception ignored) {}
                        });
                    } catch (Exception ignored) {}
                }, 5000); }catch(Exception ignored){}
                try{ new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
                    try {
                        if (geoWallHandled || web == null) return;
                        v.evaluateJavascript("(function(){var t=(document.body&&document.body.innerText||'').toLowerCase();return /geocomply plugin|download the plugin|plugin for us to locate you|need to verify your location/.test(t);})()", r -> {
                            try {
                                if (r != null && r.contains("true")) {
                                    geoWallHandled = true;
                                    if (desktopView) {
                                        desktopView = false;
                                        try{ getSharedPreferences("congo_book_view_v2", MODE_PRIVATE).edit().putString("view_" + bookIdExtra, "mobile").apply(); }catch(Exception ignored){}
                                        applyViewMode(true);
                                        updateModeBtn();
                                    } else {
                                        if (checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                                            try{ requestPermissions(new String[]{android.Manifest.permission.ACCESS_FINE_LOCATION, android.Manifest.permission.ACCESS_COARSE_LOCATION}, GEO_REQUEST); }catch(Exception ignored){}
                                        }
                                        web.reload();
                                    }
                                }
                            } catch (Exception ignored) {}
                        });
                    } catch (Exception ignored) {}
                }, 6000); }catch(Exception ignored){}
                try{ new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> { try{ v.evaluateJavascript("JSON.stringify({cw:document.documentElement.clientWidth,iw:window.innerWidth,block:document.body?document.body.innerText.indexOf('Mobile web is coming soon')>=0:false})", r -> { try{ android.util.Log.i("PBWEB", "LAYOUT lw=" + layoutWidth + " url=" + u + " -> " + r); }catch(Exception ignored){} }); }catch(Exception ignored){} }, 6000); }catch(Exception ignored){}
                }
                if (bookIdExtra != null && !bookIdExtra.isEmpty() && u != null){
                    String low = u.toLowerCase();
                    boolean loginish = low.contains("login") || low.contains("log-in") || low.contains("sign-in") || low.contains("signin") || low.contains("sign-up") || low.contains("signup") || low.contains("register") || low.contains("/auth");
                    if (loginish) sawLoginPage = true;
                    bookResultId = bookIdExtra;
                    bookResultUrl = u;
                    if (sawLoginPage && !loginish) bookResultLoggedIn = true;
                    if (u.contains("/pay/success")){
                        try{
                            android.net.Uri uu = android.net.Uri.parse(u);
                            String sess = uu.getQueryParameter("session_id");
                            if (sess == null || sess.isEmpty()) sess = uu.getQueryParameter("session");
                            if (sess != null && !sess.isEmpty() && bookIdExtra != null && bookIdExtra.startsWith("store:")){
                                storeSuccessItem = bookIdExtra.substring(6);
                                storeSuccessSession = sess;
                            }
                        }catch(Exception ignored){}
                    }
                    if (bookResultLoggedIn && !redirectedDash && dashboardExtra != null && !dashboardExtra.isEmpty() && !u.equals(dashboardExtra)){
                        redirectedDash = true;
                        final String dashUrl = dashboardExtra;
                        v.post(() -> v.loadUrl(dashUrl));
                    }
                }
            }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                android.util.Log.e("PBWEB", "ARTICLE ERR " + r.getUrl() + " " + e.getDescription());
            }
        });
        rootCol.addView(web, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        if (Build.VERSION.SDK_INT >= 30) {
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                int top = insets.getInsets(WindowInsets.Type.statusBars()).top;
                toolbar.setPadding(dp(8), top + dp(8), dp(8), dp(10));
                return insets;
            });
        }

        overlayView = new TextView(this);
        overlayView.setText(bookTitle != null && !bookTitle.isEmpty() ? "Opening " + bookTitle + "\u2026" : "Loading\u2026");
        overlayView.setTextColor(Color.WHITE);
        overlayView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        overlayView.setTypeface(overlayView.getTypeface(), android.graphics.Typeface.BOLD);
        overlayView.setGravity(Gravity.CENTER);
        overlayView.setBackgroundColor(0xFF0A0E1A);
        root.addView(overlayView, new android.widget.FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        setContentView(root);
        String url = getIntent().getStringExtra("url");
        if (url == null || url.isEmpty()) { finish(); return; }
        if (isBook) {
            try{
                locMgr = (android.location.LocationManager) getSystemService(LOCATION_SERVICE);
                if (locMgr != null) {
                    String[] providers = new String[]{android.location.LocationManager.GPS_PROVIDER, android.location.LocationManager.NETWORK_PROVIDER, android.location.LocationManager.PASSIVE_PROVIDER};
                    for (String prov : providers) {
                        try{
                            android.location.Location l = locMgr.getLastKnownLocation(prov);
                            if (l != null && (lastFix == null || l.getTime() > lastFix.getTime())) lastFix = l;
                        }catch(Exception ignored){}
                    }
                    locListener = new android.location.LocationListener() {
                        @Override public void onLocationChanged(android.location.Location loc) { lastFix = loc; }
                        @Override public void onStatusChanged(String provider, int status, android.os.Bundle extras) {}
                        @Override public void onProviderEnabled(String provider) {}
                        @Override public void onProviderDisabled(String provider) {}
                    };
                    for (String prov : providers) {
                        try{ locMgr.requestLocationUpdates(prov, 1000, 1, locListener); }catch(Exception ignored){}
                    }
                }
            }catch(Exception ignored){}
            try{
                web.addJavascriptInterface(new Object(){
                    @android.webkit.JavascriptInterface public String getLastFix(){
                        try{
                            android.location.Location l = lastFix;
                            if (l == null) return "";
                            if (System.currentTimeMillis() - l.getTime() > 1800000) return "";
                            if (l.getAccuracy() > 2500) return "";
                            return l.getLatitude() + "," + l.getLongitude() + "," + l.getAccuracy() + "," + l.getTime();
                        }catch(Exception e){ return ""; }
                    }
                    @android.webkit.JavascriptInterface public String getLayoutWidth(){ return String.valueOf(layoutWidth); }
                }, "__amgpickzGeoFix");
            }catch(Exception ignored){}
            try{
                String shim = "(function(){try{var nf=navigator.geolocation.getCurrentPosition.bind(navigator.geolocation);var nw=navigator.geolocation.watchPosition.bind(navigator.geolocation);function fix(){try{var r=window.__amgpickzGeoFix&&window.__amgpickzGeoFix.getLastFix();if(!r)return null;var p=r.split(',');return {coords:{latitude:parseFloat(p[0]),longitude:parseFloat(p[1]),accuracy:parseFloat(p[2])||65,altitude:null,altitudeAccuracy:null,heading:null,speed:null},timestamp:parseInt(p[3]||'0')||Date.now()};}catch(e){return null;}}navigator.geolocation.getCurrentPosition=function(s,e,o){var f=fix();if(f&&s){s(f);return;}return nf(s,e,o);};navigator.geolocation.watchPosition=function(s,e,o){var f=fix();if(f&&s){s(f);return 1;}return nw(s,e,o);};}catch(e){}})();";
                geoShim = shim;
            }catch(Exception ignored){}
        }
        if (isBook && checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            try{ requestPermissions(new String[]{android.Manifest.permission.ACCESS_FINE_LOCATION, android.Manifest.permission.ACCESS_COARSE_LOCATION}, GEO_REQUEST); }catch(Exception ignored){}
        }
        web.loadUrl(url);
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == GEO_REQUEST && pendingGeoCallback != null) {
            boolean granted = grantResults.length > 0 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            try{ pendingGeoCallback.invoke(pendingGeoOrigin, granted, false); }catch(Exception ignored){}
            pendingGeoCallback = null;
            pendingGeoOrigin = null;
        }
    }

    @Override public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack(); else super.onBackPressed();
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == FILE_CHOOSER_REQUEST) {
            android.net.Uri[] results = null;
            try {
                if (resultCode == Activity.RESULT_OK && data != null) {
                    results = android.webkit.WebChromeClient.FileChooserParams.parseResult(resultCode, data);
                }
            } catch (Exception ignored) {}
            if (filePathCallback != null) { try { filePathCallback.onReceiveValue(results); } catch (Exception ignored) {} filePathCallback = null; }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override protected void onDestroy() {
        try{ if (locMgr != null && locListener != null) locMgr.removeUpdates(locListener); }catch(Exception ignored){}
        try{ android.webkit.CookieManager.getInstance().flush(); }catch(Exception ignored){}
        if (web != null) web.destroy();
        super.onDestroy();
    }
}
EOF
cat > "$WORK/src/com/amgpickzappdev/app/AdMobManager.java" <<'EOF'
package com.congoappdev.app;
import android.app.Activity;
/* Sideload stub: the Ads SDK AAR tree (>=10 artifacts + res/manifest merging) cannot be
   hand-linked safely by this javac/d8/aapt2 pipeline. The Play (Gradle/Capacitor) build
   compiles the real AdMobManager.java instead. All calls no-op so the app runs identically. */
public final class AdMobManager {
    private AdMobManager() {}
    public static void init(Activity activity) {}
    public static void setBannerVisible(Activity activity, String unitId, boolean visible) {}
    public static void loadInterstitial(Activity activity, String unitId) {}
    public static void showInterstitialIfReady(Activity activity) {}
}
EOF
javac -cp "$ANDROID_JAR" -d "$WORK/classes" "$WORK/src/com/amgpickzappdev/app/MainActivity.java" "$WORK/src/com/amgpickzappdev/app/ArticleActivity.java" "$WORK/src/com/amgpickzappdev/app/AdMobManager.java"
d8 --lib "$ANDROID_JAR" --output "$WORK/dex" $(find "$WORK/classes" -name '*.class')
aapt2 compile --dir "$WORK/res" -o "$WORK/res.zip"
aapt2 link -o "$WORK/app-unsigned.apk" --version-code 266 --version-name 3.246 -I "$ANDROID_JAR" --manifest "$WORK/AndroidManifest.xml" \
  -A "$WORK/assets" --min-sdk-version 26 --target-sdk-version 35 --auto-add-overlay "$WORK/res.zip"
(cd "$WORK/dex" && zip -q "$WORK/app-unsigned.apk" classes.dex)
KS="$OUT_DIR/debug.keystore"
if [ ! -f "$KS" ]; then
  keytool -genkeypair -keystore "$KS" -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass android -keypass android -dname "CN=Android Debug,O=AMGPICKZ,C=US" >/dev/null 2>&1
fi
zipalign -f -p 4 "$WORK/app-unsigned.apk" "$WORK/app-aligned.apk"
apksigner sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
  --out "$OUT_DIR/PlayerPropsBoard-debug.apk" "$WORK/app-aligned.apk"
apksigner verify --print-certs "$OUT_DIR/PlayerPropsBoard-debug.apk" | head -3
echo "Built: $OUT_DIR/PlayerPropsBoard-debug.apk"
