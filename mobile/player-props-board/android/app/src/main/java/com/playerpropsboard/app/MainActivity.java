package com.playerpropsboard.app;

import android.os.Bundle;
import androidx.activity.EdgeToEdge;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        EdgeToEdge.enable(this);
        getWindow().setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        try {
            getBridge().getWebView().setFocusable(true);
            getBridge().getWebView().setFocusableInTouchMode(true);
            getBridge().getWebView().addJavascriptInterface(new Object() {
                @android.webkit.JavascriptInterface
                public void openArticle(String url) {
                    try {
                        android.content.Intent i = new android.content.Intent(MainActivity.this, ArticleActivity.class);
                        i.putExtra("url", url);
                        startActivity(i);
                    } catch (Exception ignored) {}
                }
                @android.webkit.JavascriptInterface
                public void openExternal(String url) {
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
                        String r = ArticleActivity.bookResultId + "|" + (ArticleActivity.bookResultLoggedIn ? "1" : "0") + "|" + ArticleActivity.bookResultUrl;
                        ArticleActivity.bookResultId = "";
                        ArticleActivity.bookResultUrl = "";
                        ArticleActivity.bookResultLoggedIn = false;
                        return r;
                    } catch (Exception e) { return ""; }
                }
            }, "CongoNative");
        } catch (Exception ignored) {}
    }
}
