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
            }, "CongoNative");
        } catch (Exception ignored) {}
    }
}
