import Foundation
import Capacitor
import GoogleMobileAds

/**
 * iOS twin of the Android AdMobManager.
 *
 * The web app talks to the shell through window.CongoNative. On Android that
 * object is created by MainActivity; on iOS this Capacitor plugin registers
 * under the same JS name, so no web code has to change.
 *
 * Wiring in Xcode (needs a Mac):
 *  1. Add the Google Mobile Ads package (Swift Package Manager):
 *     https://github.com/googleads/swift-package-manager-google-mobile-ads
 *  2. Add this file to ios/App/App/ and register the plugin in
 *     ios/App/App/AppDelegate.swift:  bridge?.registerPluginInstance(AdsPlugin())
 *  3. Put your iOS AdMob app id in Info.plist (GADApplicationIdentifier).
 *  4. Replace the unit ids below with the real iOS ad units (the Android
 *     ids in www/index.html's AD_UNITS do not work on iOS).
 *
 * The JS side already guards every call (`typeof b.adsSetBannerVisible ===
 * "function"`), so a partially wired plugin can never crash the app.
 */
@objc(AdsPlugin)
public class AdsPlugin: CAPPlugin, CAPBridgedPlugin {
    public let identifier = "AdsPlugin"
    public let jsName = "CongoNative"
    public let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "adsSetBannerVisible", returnType: CAPPluginReturnNone),
        CAPPluginMethod(name: "adsLoadInterstitial", returnType: CAPPluginReturnNone),
        CAPPluginMethod(name: "adsShowInterstitial", returnType: CAPPluginReturnNone),
        CAPPluginMethod(name: "adsShowRewarded", returnType: CAPPluginReturnNone)
    ]

    private var banner: BannerView?
    private var interstitial: InterstitialAd?
    private var rewarded: RewardedAd?

    override public func load() {
        GADMobileAds.sharedInstance().start(completionHandler: nil)
    }

    @objc func adsSetBannerVisible(_ call: CAPPluginCall) {
        let unitId = call.getString("unitId") ?? call.getString("0") ?? ""
        let visible = call.getBool("visible") ?? call.getBool("1") ?? false
        DispatchQueue.main.async {
            guard let root = self.bridge?.viewController?.view else { call.resolve(); return }
            if !visible {
                self.banner?.removeFromSuperview()
                call.resolve()
                return
            }
            if self.banner == nil {
                self.banner = BannerView(adSize: AdSizeBanner)
                self.banner?.adUnitID = unitId
                self.banner?.rootViewController = self.bridge?.viewController
            }
            if let b = self.banner, b.superview == nil {
                b.translatesAutoresizingMaskIntoConstraints = false
                root.addSubview(b)
                NSLayoutConstraint.activate([
                    b.bottomAnchor.constraint(equalTo: root.safeAreaLayoutGuide.bottomAnchor),
                    b.centerXAnchor.constraint(equalTo: root.centerXAnchor)
                ])
            }
            self.banner?.load(Request())
            call.resolve()
        }
    }

    @objc func adsLoadInterstitial(_ call: CAPPluginCall) {
        let unitId = call.getString("unitId") ?? call.getString("0") ?? ""
        InterstitialAd.load(with: unitId, request: Request()) { ad, _ in
            self.interstitial = ad
            call.resolve()
        }
    }

    @objc func adsShowInterstitial(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            self.interstitial?.present(fromRootViewController: self.bridge?.viewController)
            self.interstitial = nil
            call.resolve()
        }
    }

    @objc func adsShowRewarded(_ call: CAPPluginCall) {
        let unitId = call.getString("unitId") ?? call.getString("0") ?? ""
        let rewardKey = call.getString("rewardKey") ?? call.getString("1") ?? ""
        RewardedAd.load(with: unitId, request: Request()) { ad, _ in
            guard let ad = ad else { call.resolve(); return }
            ad.fullScreenContentDelegate = nil
            DispatchQueue.main.async {
                ad.present(fromRootViewController: self.bridge?.viewController) {
                    /* Same contract as Android: only the earned reward counts. */
                    let js = "try{window.__congoReward&&window.__congoReward('\(rewardKey.replacingOccurrences(of: "'", with: ""))')}catch(e){}"
                    self.bridge?.webView?.evaluateJavaScript(js, completionHandler: nil)
                }
                call.resolve()
            }
        }
    }
}
