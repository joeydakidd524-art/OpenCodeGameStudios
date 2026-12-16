package com.congoappdev.app;

import android.os.Bundle;
import androidx.activity.EdgeToEdge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try { AdMobManager.init(this); } catch (Exception ignored) {}
        try { EdgeToEdge.enable(this); } catch (Exception ignored) {}
        try { getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE); } catch (Exception ignored) {}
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
            }, "CongoNative");
        } catch (Exception ignored) {}
    }
}
