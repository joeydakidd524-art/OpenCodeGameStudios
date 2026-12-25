package com.amgpickz.posts;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentValues;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.FileObserver;
import android.provider.MediaStore;
import android.provider.Settings;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;

/**
 * AMGPICKZ Posts - a one-tap wrapper around the drafts gallery that the
 * breaking-card generator writes to Download/amgpickz-drafts/cards.
 * The gallery's "Post to Facebook" button calls the AndroidPosts bridge:
 * caption to the clipboard, image into the share sheet.
 */
public class MainActivity extends Activity {

    /** Where breaking.py exports cards, captions and index.html. */
    static final String CARDS_DIR = "/sdcard/Download/amgpickz-drafts/cards";

    private static final int REQ_STORAGE = 1001;
    private static final int REQ_NOTIFY = 1002;

    private WebView web;
    private FileObserver watcher;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        // Honour the page's <meta name="viewport" content="width=device-width">,
        // otherwise WebView lays the gallery out at physical-pixel width and
        // everything (text and card images) renders ~3x too large.
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setSupportZoom(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, android.webkit.WebResourceRequest r) {
                return handleFileNav(r.getUrl());
            }

            @SuppressWarnings("deprecation")
            @Override public boolean shouldOverrideUrlLoading(WebView v, String url) {
                return handleFileNav(Uri.parse(url));
            }

            @Override public void onPageFinished(WebView v, String url) {
                // Safety net for the WebView viewport: if the page was laid out at
                // physical-pixel width (everything ~3x too large), scale it back.
                if (url != null && url.startsWith("file://")) {
                    v.evaluateJavascript("(function(){try{if(window.innerWidth>700){"
                            + "document.documentElement.style.zoom=(1/window.devicePixelRatio);}"
                            + "}catch(e){}})()", null);
                }
            }
        });
        web.addJavascriptInterface(new Bridge(), "AndroidPosts");
        web.setDownloadListener(new DownloadListener() {
            @Override public void onDownloadStart(String url, String userAgent, String disposition,
                                                  String mime, long length) {
                if (url == null || !url.startsWith("file://")) return;
                try {
                    File src = new File(Uri.parse(url).getPath());
                    saveToDownloads(src, src.getName());
                } catch (Exception e) {
                    toast("Could not save the image");
                }
            }
        });
        setContentView(web);
        getWindow().setStatusBarColor(0xFF04050D);
        getWindow().setNavigationBarColor(0xFF04050D);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS")
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] { "android.permission.POST_NOTIFICATIONS" }, REQ_NOTIFY);
        }
        NotifyReceiver.schedule(this);   // background check for new drafts
        startWatcher();
        showGallery();
    }

    /** Instant notification while the app is alive; the alarm covers the rest. */
    private void startWatcher() {
        if (watcher != null || !canReadStorage()) return;
        watcher = new FileObserver(CARDS_DIR, FileObserver.CREATE | FileObserver.CLOSE_WRITE) {
            @Override public void onEvent(int event, String path) {
                if (path != null && path.endsWith(".jpg")) NotifyReceiver.check(MainActivity.this);
            }
        };
        watcher.startWatching();
    }

    @Override protected void onResume() {
        super.onResume();
        startWatcher();
        showGallery();
    }

    @Override protected void onDestroy() {
        if (watcher != null) {
            watcher.stopWatching();
            watcher = null;
        }
        super.onDestroy();
    }

    @Override public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        if (code == REQ_STORAGE) showGallery();
    }

    private boolean canReadStorage() {
        if (Build.VERSION.SDK_INT >= 30) return Environment.isExternalStorageManager();
        return checkSelfPermission(android.Manifest.permission.READ_EXTERNAL_STORAGE)
                == PackageManager.PERMISSION_GRANTED;
    }

    /** Loads the live gallery, or an explanation page when it is not reachable yet. */
    private void showGallery() {
        if (!canReadStorage()) {
            web.loadDataWithBaseURL(null, page("Access needed",
                    "AMGPICKZ Posts needs to read the drafts folder in Download.",
                    "<p><a class=\"btn\" href=\"#\" onclick=\"AndroidPosts.requestStorage();return false\">Grant access</a></p>"),
                    "text/html", "utf-8", null);
            return;
        }
        File index = new File(CARDS_DIR, "index.html");
        if (!index.exists()) {
            web.loadDataWithBaseURL(null, page("No drafts yet",
                    "Run the draft generator (breaking.py make) and the cards will appear here.",
                    ""), "text/html", "utf-8", null);
            return;
        }
        web.loadUrl("file://" + index.getAbsolutePath());
    }

    private static String page(String title, String body, String extra) {
        return "<!doctype html><html><head><meta charset=\"utf-8\">"
                + "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"></head>"
                + "<body style=\"margin:0;background:#04050d;color:#eaf6ff;font:15px/1.5 system-ui,sans-serif;padding:28px 20px\">"
                + "<h2 style=\"margin:0 0 8px;font-size:20px\">" + title + "</h2>"
                + "<p style=\"color:#cfe3ff\">" + body + "</p>" + extra
                + "<style>.btn{display:inline-block;margin-top:12px;padding:12px 18px;border-radius:12px;"
                + "border:1px solid rgba(103,232,249,.55);background:rgba(21,60,80,.55);color:#eaf6ff;"
                + "text-decoration:none;font-weight:600}</style></body></html>";
    }

    private void toast(String msg) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show();
    }

    private void copyText(String text) {
        if (text == null || text.isEmpty()) return;
        try {
            ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
            cm.setPrimaryClip(ClipData.newPlainText("AMGPICKZ caption", text));
        } catch (Exception ignored) { }
    }

    /** Keeps raw card files from opening in the WebView - taps run the useful action. */
    private boolean handleFileNav(Uri u) {
        String path = u == null || u.getPath() == null ? "" : u.getPath();
        String name = path.substring(path.lastIndexOf('/') + 1);
        if (path.endsWith(".jpg") || path.endsWith(".jpeg")) {
            doPost(name, captionFor(name));
            return true;
        }
        if (path.endsWith(".txt")) {
            toast("Open the card and use Copy caption");
            return true;
        }
        return false;
    }

    private boolean isVideo(String name) {
        return name != null && name.toLowerCase().endsWith(".mp4");
    }

    private String mimeFor(String name) {
        return isVideo(name) ? "video/mp4" : "image/jpeg";
    }

    /** The caption text that sits next to a card image/reel. */
    private String captionFor(String name) {
        try {
            String base = name.replaceAll("\\.(jpe?g|mp4)$", "");
            File cap = new File(CARDS_DIR, base + ".txt");
            if (cap.isFile()) {
                return new String(java.nio.file.Files.readAllBytes(cap.toPath()), "UTF-8").trim();
            }
        } catch (Exception ignored) { }
        return "";
    }

    /** Post flow: caption on the clipboard, media into the share sheet. */
    private void doPost(String name, String text) {
        copyText(text);
        File f = new File(CARDS_DIR, name == null ? "" : name);
        if (!f.isFile()) {
            toast("Card not found - open the gallery again");
            return;
        }
        Uri uri = Uri.parse("content://" + CardsProvider.AUTHORITY + "/" + Uri.encode(f.getName()));
        Intent i = new Intent(Intent.ACTION_SEND);
        i.setType(mimeFor(name));
        i.putExtra(Intent.EXTRA_STREAM, uri);
        // Facebook drops the media when EXTRA_TEXT rides along with an image,
        // so share the file alone - the caption is already on the clipboard.
        i.setClipData(ClipData.newRawUri("card", uri));
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            startActivity(Intent.createChooser(i, isVideo(name) ? "Post the reel" : "Post the image"));
            toast("Caption copied - paste it in the post");
            logPosted(f.getName(), text);
        } catch (Exception e) {
            toast("No app can share this file");
        }
    }

    private void saveSetting(String key, String value) {
        try {
            File dir = new File(CARDS_DIR).getParentFile();
            if (dir == null) return;
            File f = new File(dir, "settings.json");
            String json = "{}";
            if (f.isFile()) json = new String(java.nio.file.Files.readAllBytes(f.toPath()), "UTF-8");
            // minimal JSON update
            String k = "\"" + key + "\""; String v = "\"" + (value==null?"":value.replace("\"","")) + "\"";
            if (json.contains(k)) {
                json = json.replaceAll(k + "\\s*:\\s*\"[^\"]*\"", k + ":" + v);
            } else {
                json = json.trim();
                if (json.endsWith("}")) json = json.substring(0, json.length()-1).trim();
                if (json.equals("{") || json.isEmpty()) json = "{" + k + ":" + v + "}";
                else json = json + "," + k + ":" + v + "}";
            }
            try (FileOutputStream out = new FileOutputStream(f)) { out.write(json.getBytes("UTF-8")); }
            toast("Voice set: " + value);
        } catch (Exception e) { toast("Could not save setting"); }
    }

    private void doUpdateApp() {
        try {
            File src = new File("/sdcard/Download/AMGPICKZ-Posts.apk");
            if (!src.isFile()) {
                // try build-local location via known path not available; tell user
                toast("No update APK found in Download. Build/copy AMGPICKZ-Posts.apk to /sdcard/Download first.");
                return;
            }
            File dst = new File(CARDS_DIR, "AMGPICKZ-Posts.apk");
            try (InputStream in = new FileInputStream(src);
                 OutputStream out = new FileOutputStream(dst)) {
                byte[] buf = new byte[8192]; int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
            Uri uri = Uri.parse("content://" + CardsProvider.AUTHORITY + "/" + Uri.encode(dst.getName()));
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(uri, "application/vnd.android.package-archive");
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            toast("Opening installer...");
        } catch (Exception e) {
            toast("Could not open installer: " + e.getMessage());
        }
    }

    private void markStatus(String name, String status) {
        try {
            File dir = new File(CARDS_DIR).getParentFile();
            if (dir == null) return;
            String safe = status == null ? "skipped" : status.replace("\"", "");
            String line = "{\"ts\":" + (System.currentTimeMillis() / 1000)
                    + ",\"name\":\"" + (name==null?"":name.replace("\"", "")) + "\",\"status\":\"" + safe + "\"}\n";
            try (FileOutputStream out = new FileOutputStream(new File(dir, "status.log"), true)) {
                out.write(line.getBytes("UTF-8"));
            }
            toast("Marked " + safe);
        } catch (Exception ignored) { }
    }

    /** Appends a shared card to posted.log - learner.py import-posted reads it. */
    private void logPosted(String name, String text) {
        try {
            File dir = new File(CARDS_DIR).getParentFile();
            if (dir == null) return;
            String cap = text == null ? "" : text.replace("\\", "\\\\")
                    .replace("\"", "\\\"").replace("\n", "\\n").replace("\r", "");
            String line = "{\"ts\":" + (System.currentTimeMillis() / 1000)
                    + ",\"name\":\"" + name.replace("\"", "") + "\",\"caption\":\"" + cap + "\"}\n";
            try (FileOutputStream out = new FileOutputStream(new File(dir, "posted.log"), true)) {
                out.write(line.getBytes("UTF-8"));
            }
        } catch (Exception ignored) { }
    }

    private void saveToDownloads(File src, String name) {
        if (src == null || !src.isFile()) {
            toast("File not found");
            return;
        }
        final String mime = mimeFor(name);
        final boolean video = isVideo(name);
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                ContentValues v = new ContentValues();
                v.put(MediaStore.Downloads.DISPLAY_NAME, name);
                v.put(MediaStore.Downloads.MIME_TYPE, mime);
                Uri target = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                if (target == null) throw new IllegalStateException("no target");
                try (InputStream in = new FileInputStream(src);
                     OutputStream out = getContentResolver().openOutputStream(target)) {
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                }
            } else {
                File dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
                File dst = new File(dir, name);
                for (int n = 1; dst.exists(); n++) {
                    String ext = video ? ".mp4" : ".jpg";
                    String base = name.endsWith(ext) ? name.substring(0, name.length() - ext.length()) : name;
                    dst = new File(dir, base + "-" + n + ext);
                }
                try (InputStream in = new FileInputStream(src);
                     OutputStream out = new FileOutputStream(dst)) {
                    byte[] buf = new byte[8192];
                    int k;
                    while ((k = in.read(buf)) > 0) out.write(buf, 0, k);
                }
            }
            toast((video ? "Reel" : "Image") + " saved to Download");
        } catch (Exception e) {
            toast("Could not save the file");
        }
    }

    /** Exposed to the gallery page as window.AndroidPosts. */
    private class Bridge {

        @JavascriptInterface public void requestStorage() {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    if (Build.VERSION.SDK_INT >= 30) {
                        try {
                            startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                                    Uri.parse("package:" + getPackageName())));
                        } catch (Exception e) {
                            startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
                        }
                    } else {
                        requestPermissions(new String[] { android.Manifest.permission.READ_EXTERNAL_STORAGE }, REQ_STORAGE);
                    }
                }
            });
        }

        @JavascriptInterface public void post(final String name, final String text) {
            runOnUiThread(new Runnable() {
                @Override public void run() { doPost(name, text); }
            });
        }

        @JavascriptInterface public void shareText(final String text) {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    Intent i = new Intent(Intent.ACTION_SEND);
                    i.setType("text/plain");
                    i.putExtra(Intent.EXTRA_TEXT, text);
                    startActivity(Intent.createChooser(i, "Share text"));
                }
            });
        }

        @JavascriptInterface public void copy(final String text) {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    copyText(text);
                    toast("Caption copied");
                }
            });
        }

        @JavascriptInterface public void save(final String name) {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    saveToDownloads(new File(CARDS_DIR, name == null ? "" : name), name);
                }
            });
        }

        @JavascriptInterface public void mark(final String name, final String status) {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    markStatus(name, status);
                }
            });
        }

        @JavascriptInterface public void updateApp() {
            runOnUiThread(new Runnable() {
                @Override public void run() { doUpdateApp(); }
            });
        }

        @JavascriptInterface public void setVoice(final String voice) {
            runOnUiThread(new Runnable() {
                @Override public void run() { saveSetting("voice", voice); }
            });
        }

        @JavascriptInterface public String getSetting(final String key) {
            try {
                File dir = new File(CARDS_DIR).getParentFile();
                if (dir == null) return "";
                File f = new File(dir, "settings.json");
                if (!f.isFile()) return "";
                String txt = new String(java.nio.file.Files.readAllBytes(f.toPath()), "UTF-8");
                // tiny parse: "key":"value"
                String needle = "\"" + key + "\"";
                int i = txt.indexOf(needle);
                if (i < 0) return "";
                int c = txt.indexOf(':', i);
                int q1 = txt.indexOf('"', c+1);
                int q2 = txt.indexOf('"', q1+1);
                if (q1 < 0 || q2 < 0) return "";
                return txt.substring(q1+1, q2);
            } catch (Exception e) { return ""; }
        }
    }
}
