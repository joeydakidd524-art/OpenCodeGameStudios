package com.agentpayguard.mobile;

import android.app.Activity;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

public class MainActivity extends Activity {
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        WebView webView = new WebView(this);
        setContentView(webView);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);

        webView.setWebViewClient(new WebViewClient());
        webView.setWebChromeClient(new WebChromeClient());
        webView.addJavascriptInterface(new Bridge(), "AgentPayGuard");
        webView.loadUrl("file:///android_asset/index.html");
    }

    public static class Bridge {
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
    }
}
