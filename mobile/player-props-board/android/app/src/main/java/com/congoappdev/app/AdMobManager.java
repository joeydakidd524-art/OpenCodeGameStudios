package com.congoappdev.app;

import android.app.Activity;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebView;
import android.widget.FrameLayout;

import com.google.android.gms.ads.AdRequest;
import com.google.android.gms.ads.AdSize;
import com.google.android.gms.ads.AdView;
import com.google.android.gms.ads.FullScreenContentCallback;
import com.google.android.gms.ads.MobileAds;
import com.google.android.gms.ads.interstitial.InterstitialAd;
import com.google.android.gms.ads.interstitial.InterstitialAdLoadCallback;
import com.google.android.gms.ads.rewarded.RewardedAd;
import com.google.android.gms.ads.rewarded.RewardedAdLoadCallback;
import com.google.android.gms.ads.OnUserEarnedRewardListener;
import com.google.android.ump.ConsentInformation;
import com.google.android.ump.ConsentRequestParameters;
import com.google.android.ump.UserMessagingPlatform;

/**
 * Google AdMob integration (Play Store build).
 * Banner: anchored adaptive banner pinned to the bottom of MainActivity;
 *         the WebView gets a bottom margin so app content (bottom nav) is never covered.
 * Interstitial: preloaded silently, shown only from JS at natural breaks
 *               (leaving the Oddsmaker tab after real dwell; JS enforces frequency caps).
 * Consent: UMP consent-info update + form when required (EEA/UK etc.).
 * The sideload (hand-built) APK compiles a no-op stub of this same API instead,
 * because the Ads SDK AAR tree cannot be linked safely by hand — see docs/ADMOB.md.
 */
public final class AdMobManager {

    private static boolean initialized = false;
    private static AdView bannerView = null;
    private static InterstitialAd interstitial = null;
    private static boolean interstitialLoading = false;
    private static RewardedAd rewarded = null;
    private static boolean rewardedLoading = false;
    private static View shiftedWebView = null;
    private static int savedBottomMargin = 0;
    private static boolean marginsShifted = false;

    private AdMobManager() {}

    public static synchronized void init(Activity activity) {
        if (initialized || activity == null) return;
        initialized = true;
        try {
            MobileAds.initialize(activity, status -> { });
        } catch (Exception ignored) {}
        requestConsent(activity);
    }

    private static void requestConsent(Activity activity) {
        try {
            ConsentInformation consentInformation = UserMessagingPlatform.getConsentInformation(activity);
            ConsentRequestParameters params = new ConsentRequestParameters.Builder().build();
            consentInformation.requestConsentInfoUpdate(
                    activity,
                    params,
                    () -> {
                        try {
                            UserMessagingPlatform.loadAndShowConsentFormIfRequired(
                                    activity,
                                    formError -> { }
                            );
                        } catch (Exception ignored) {}
                    },
                    error -> { }
            );
        } catch (Exception ignored) {}
    }

    public static void setBannerVisible(Activity activity, String unitId, boolean visible) {
        if (activity == null) return;
        activity.runOnUiThread(() -> {
            try {
                if (visible) showBanner(activity, unitId);
                else hideBanner();
            } catch (Exception ignored) {}
        });
    }

    private static void showBanner(Activity activity, String unitId) {
        FrameLayout content = activity.findViewById(android.R.id.content);
        if (content == null) return;
        if (bannerView == null) {
            bannerView = new AdView(activity);
            bannerView.setAdUnitId(unitId);
            int widthDp = (int) (activity.getResources().getDisplayMetrics().widthPixels
                    / activity.getResources().getDisplayMetrics().density);
            AdSize size = AdSize.getCurrentOrientationAnchoredAdaptiveBannerAdSize(activity, widthDp);
            bannerView.setAdSize(size);
            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    Gravity.BOTTOM
            );
            content.addView(bannerView, lp);
            bannerView.loadAd(new AdRequest.Builder().build());
            bannerView.post(() -> {
                int h = bannerView.getHeight();
                if (h <= 0) h = bannerView.getMeasuredHeight();
                if (h <= 0) h = Math.round(56 * activity.getResources().getDisplayMetrics().density);
                shiftWebView(activity, h);
            });
        } else {
            if (bannerView.getParent() == null) {
                FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        Gravity.BOTTOM
                );
                content.addView(bannerView, lp);
            }
            bannerView.setVisibility(View.VISIBLE);
            final int bannerHeightPx = bannerView.getHeight() > 0 ? bannerView.getHeight()
                    : Math.round(50 * activity.getResources().getDisplayMetrics().density);
            bannerView.post(() -> shiftWebView(activity, bannerHeightPx));
        }
    }

    private static void hideBanner() {
        if (bannerView != null) bannerView.setVisibility(View.GONE);
        restoreWebViewMargins();
    }

    private static WebView findWebView(View root) {
        if (root instanceof WebView) return (WebView) root;
        if (root instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) root;
            for (int i = 0; i < group.getChildCount(); i++) {
                WebView found = findWebView(group.getChildAt(i));
                if (found != null) return found;
            }
        }
        return null;
    }

    private static void shiftWebView(Activity activity, int bottomMarginPx) {
        try {
            if (marginsShifted) return;
            ViewGroup content = activity.findViewById(android.R.id.content);
            if (content == null) return;
            WebView web = findWebView(content);
            if (web == null) return;
            ViewGroup.LayoutParams raw = web.getLayoutParams();
            if (!(raw instanceof FrameLayout.MarginLayoutParams)) return;
            FrameLayout.MarginLayoutParams lp = (FrameLayout.MarginLayoutParams) raw;
            shiftedWebView = web;
            savedBottomMargin = lp.bottomMargin;
            lp.bottomMargin = bottomMarginPx;
            web.setLayoutParams(lp);
            marginsShifted = true;
        } catch (Exception ignored) {}
    }

    private static void restoreWebViewMargins() {
        try {
            if (!marginsShifted || shiftedWebView == null) return;
            ViewGroup.LayoutParams raw = shiftedWebView.getLayoutParams();
            if (raw instanceof FrameLayout.MarginLayoutParams) {
                ((FrameLayout.MarginLayoutParams) raw).bottomMargin = savedBottomMargin;
                shiftedWebView.setLayoutParams(raw);
            }
        } catch (Exception ignored) {}
        marginsShifted = false;
        shiftedWebView = null;
    }

    public static void loadInterstitial(Activity activity, String unitId) {
        if (activity == null || unitId == null || unitId.isEmpty()) return;
        if (!initialized) init(activity);
        synchronized (AdMobManager.class) {
            if (interstitial != null || interstitialLoading) return;
            interstitialLoading = true;
        }
        activity.runOnUiThread(() -> {
            try {
                InterstitialAd.load(activity, unitId, new AdRequest.Builder().build(),
                        new InterstitialAdLoadCallback() {
                            @Override
                            public void onAdLoaded(InterstitialAd ad) {
                                interstitial = ad;
                                interstitialLoading = false;
                                ad.setFullScreenContentCallback(new FullScreenContentCallback() {
                                    @Override
                                    public void onAdDismissedFullScreenContent() {
                                        interstitial = null;
                                    }

                                    @Override
                                    public void onAdFailedToShowFullScreenContent(com.google.android.gms.ads.AdError error) {
                                        interstitial = null;
                                    }
                                });
                            }

                            @Override
                            public void onAdFailedToLoad(com.google.android.gms.ads.LoadAdError error) {
                                interstitial = null;
                                interstitialLoading = false;
                            }
                        });
            } catch (Exception ignored) {
                interstitialLoading = false;
            }
        });
    }

    public static void showInterstitialIfReady(Activity activity) {
        if (activity == null) return;
        activity.runOnUiThread(() -> {
            try {
                InterstitialAd ad = interstitial;
                if (ad == null) return;
                interstitial = null;
                ad.show(activity);
            } catch (Exception ignored) {}
        });
    }

    /** Loads a rewarded ad in the background; safe to call repeatedly. */
    public static void loadRewarded(Activity activity, String unitId) {
        if (activity == null || unitId == null || unitId.isEmpty()) return;
        if (rewarded != null || rewardedLoading) return;
        rewardedLoading = true;
        try {
            RewardedAd.load(activity, unitId, new AdRequest.Builder().build(), new RewardedAdLoadCallback() {
                @Override
                public void onAdLoaded(RewardedAd ad) {
                    rewarded = ad;
                    rewardedLoading = false;
                }

                @Override
                public void onAdFailedToLoad(com.google.android.gms.ads.LoadAdError error) {
                    rewarded = null;
                    rewardedLoading = false;
                }
            });
        } catch (Exception ignored) {
            rewardedLoading = false;
        }
    }

    /**
     * Shows a rewarded ad and, only when the user actually earns the reward,
     * calls window.__congoReward(rewardKey) in the web app. Loads first if needed.
     */
    public static void showRewarded(Activity activity, String unitId, String rewardKey, WebView web) {
        if (activity == null || unitId == null || unitId.isEmpty()) return;
        final String key = String.valueOf(rewardKey == null ? "" : rewardKey).replaceAll("[^A-Za-z0-9_-]", "");
        final Runnable grant = () -> {
            if (web == null) return;
            try {
                web.post(() -> web.evaluateJavascript(
                        "try{window.__congoReward&&window.__congoReward('" + key + "')}catch(e){}", null));
            } catch (Exception ignored) {}
        };
        activity.runOnUiThread(() -> {
            try {
                final RewardedAd ad = rewarded;
                if (ad == null) {
                    // Load, then show as soon as it is ready.
                    if (rewardedLoading) return;
                    rewardedLoading = true;
                    RewardedAd.load(activity, unitId, new AdRequest.Builder().build(), new RewardedAdLoadCallback() {
                        @Override
                        public void onAdLoaded(RewardedAd loaded) {
                            rewarded = null;
                            rewardedLoading = false;
                            showLoaded(activity, loaded, unitId, grant);
                        }

                        @Override
                        public void onAdFailedToLoad(com.google.android.gms.ads.LoadAdError error) {
                            rewardedLoading = false;
                        }
                    });
                    return;
                }
                rewarded = null;
                showLoaded(activity, ad, unitId, grant);
            } catch (Exception ignored) {}
        });
    }

    private static void showLoaded(Activity activity, RewardedAd ad, String unitId, Runnable grant) {
        ad.setFullScreenContentCallback(new FullScreenContentCallback() {
            @Override
            public void onAdDismissedFullScreenContent() {
                loadRewarded(activity, unitId);
            }

            @Override
            public void onAdFailedToShowFullScreenContent(com.google.android.gms.ads.AdError error) {
                loadRewarded(activity, unitId);
            }
        });
        ad.show(activity, rewardItem -> grant.run());
    }
}
