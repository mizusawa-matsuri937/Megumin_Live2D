import AppKit
import Foundation
import UniformTypeIdentifiers
import WebKit

/// Weak proxy for `WKScriptMessageHandler` that breaks the
/// `WKUserContentController -> handler -> WKWebView` retain cycle and locks
/// incoming messages to the local loopback origin `127.0.0.1` (and optional port).
@MainActor
public final class WeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    public weak var delegate: (any WKScriptMessageHandler)?
    public let allowedPort: Int?

    public init(delegate: any WKScriptMessageHandler, allowedPort: Int? = nil) {
        self.delegate = delegate
        self.allowedPort = allowedPort
        super.init()
    }

    public nonisolated static func isAllowedOrigin(host: String, port: Int, expectedPort: Int?) -> Bool {
        guard host == "127.0.0.1" else { return false }
        guard let expectedPort else { return true }
        if port == 0 {
            return expectedPort == 80 || expectedPort == 443
        }
        return port == expectedPort
    }

    public func userContentController(
        _ userContentController: WKUserContentController,
        didReceive message: WKScriptMessage
    ) {
        guard message.frameInfo.securityOrigin.host == "127.0.0.1" else { return }
        guard Self.isAllowedOrigin(
            host: message.frameInfo.securityOrigin.host,
            port: message.frameInfo.securityOrigin.port,
            expectedPort: allowedPort
        ) else {
            return
        }
        delegate?.userContentController(userContentController, didReceive: message)
    }
}

/// Bidirectional WebKit bridge between the native macOS shell and `?mode=pet`.
@MainActor
public final class PetWebBridge: NSObject, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate {
    public enum NavigationDecision: Equatable, Sendable {
        case allow
        case openExternally(URL)
        case cancel
    }

    public nonisolated static let messageHandlerName = "meguminPet"
    public nonisolated static let nativeEventName = "megumin:native"
    public static let allowedImageContentTypes: [UTType] = [.png, .jpeg, .webP]

    public let config: PetRuntimeConfig
    public weak var webView: WKWebView?
    public private(set) var isPetReady: Bool = false

    public var externalURLOpener: @MainActor (URL) -> Void
    public var openPanelPresenter: (@MainActor (@escaping @MainActor ([URL]?) -> Void) -> Void)?
    public var jsEvaluator: (@MainActor (String) -> Void)?

    public var onPetReady: ((_ clientId: String, _ outfit: String) -> Void)?
    public var onAlphaMaskUpdate: (([String: Any]) -> Void)?
    public var onInputFocusChanged: ((Bool) -> Void)?
    var onPlaybackActivity: ((Bool?, Bool?, String?, Int?, String?) -> Void)?
    public var onActivityStateChanged: ((_ userTyping: Bool?, _ audioPlaying: Bool?) -> Void)?
    public var onDidStartProvisionalNavigation: (() -> Void)?
    public var onRequestRegionCapture: (() -> Void)?
    public var onRequestClipboardImagePaste: ((_ fallbackText: String?) -> Void)?
    public var onOpenFullStudio: ((Bool) -> Void)?
    public var onPetPointerHook: ((_ eventType: String, _ zone: String, _ normX: Double, _ normY: Double) -> Void)?

    public init(
        config: PetRuntimeConfig,
        webView: WKWebView? = nil,
        externalURLOpener: (@MainActor (URL) -> Void)? = nil,
        openPanelPresenter: (@MainActor (@escaping @MainActor ([URL]?) -> Void) -> Void)? = nil,
        jsEvaluator: (@MainActor (String) -> Void)? = nil
    ) {
        self.config = config
        self.webView = webView
        self.externalURLOpener = externalURLOpener ?? { url in
            _ = NSWorkspace.shared.open(url)
        }
        self.openPanelPresenter = openPanelPresenter
        self.jsEvaluator = jsEvaluator
        super.init()
    }

    public func makeWeakHandler(enforcePort: Bool = true) -> WeakScriptMessageHandler {
        WeakScriptMessageHandler(
            delegate: self,
            allowedPort: enforcePort ? config.studioPort : nil
        )
    }

    public nonisolated static func navigationPolicy(for url: URL?, expectedPort: Int) -> NavigationDecision {
        guard let url, let scheme = url.scheme?.lowercased(), !scheme.isEmpty else {
            return .cancel
        }
        guard scheme == "http" || scheme == "https" else {
            return .cancel
        }
        guard let host = url.host?.lowercased(), !host.isEmpty else {
            return .cancel
        }
        if host == "127.0.0.1" {
            let effectivePort = url.port ?? (scheme == "https" ? 443 : 80)
            return effectivePort == expectedPort ? .allow : .cancel
        }
        return .openExternally(url)
    }

    // MARK: - WKNavigationDelegate

    public func webView(
        _ webView: WKWebView,
        didStartProvisionalNavigation navigation: WKNavigation!
    ) {
        isPetReady = false
        onActivityStateChanged?(false, false)
        onPlaybackActivity?(false, false, nil, nil, nil)
        onDidStartProvisionalNavigation?()
    }

    public func webView(
        _ webView: WKWebView,
        didCommit navigation: WKNavigation!
    ) {
        PetPanelController.configureTransparentWebView(webView)
    }

    public func webView(
        _ webView: WKWebView,
        didFinish navigation: WKNavigation!
    ) {
        PetPanelController.configureTransparentWebView(webView)
    }

    public func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping @MainActor @Sendable (WKNavigationActionPolicy) -> Void
    ) {
        let isMainFrame = navigationAction.targetFrame?.isMainFrame ?? true
        let decision = Self.navigationPolicy(for: navigationAction.request.url, expectedPort: config.studioPort)
        switch decision {
        case .allow:
            decisionHandler(.allow)
        case .openExternally(let externalURL):
            if isMainFrame {
                externalURLOpener(externalURL)
            }
            decisionHandler(.cancel)
        case .cancel:
            decisionHandler(.cancel)
        }
    }

    // MARK: - WKUIDelegate

    public func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if let url = navigationAction.request.url {
            switch Self.navigationPolicy(for: url, expectedPort: config.studioPort) {
            case .openExternally(let externalURL):
                externalURLOpener(externalURL)
            case .allow:
                externalURLOpener(url)
            case .cancel:
                break
            }
        }
        return nil
    }

    public func webView(
        _ webView: WKWebView,
        runOpenPanelWith parameters: WKOpenPanelParameters,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping @MainActor @Sendable ([URL]?) -> Void
    ) {
        presentOpenPanel { urls in
            completionHandler(urls)
        }
    }

    /// Presents the image-selection panel (or invokes `openPanelPresenter` when injected)
    /// and guarantees `completionHandler` is invoked exactly once, returning `nil` on cancel.
    public func presentOpenPanel(completionHandler: @escaping @MainActor ([URL]?) -> Void) {
        var didComplete = false
        let finish: @MainActor ([URL]?) -> Void = { urls in
            guard !didComplete else { return }
            didComplete = true
            completionHandler(urls)
        }

        if let openPanelPresenter {
            openPanelPresenter(finish)
            return
        }

        let panel = NSOpenPanel()
        panel.allowedContentTypes = Self.allowedImageContentTypes
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        panel.resolvesAliases = true
        panel.level = .modalPanel
        panel.begin { response in
            let completeOnMain: @MainActor () -> Void = {
                if response == .OK, let url = panel.url {
                    finish([url])
                } else {
                    finish(nil)
                }
            }
            if Thread.isMainThread {
                MainActor.assumeIsolated {
                    completeOnMain()
                }
            } else {
                Task { @MainActor in
                    completeOnMain()
                }
            }
        }
    }

    // MARK: - WKScriptMessageHandler (JS -> Swift)

    public func userContentController(
        _ userContentController: WKUserContentController,
        didReceive message: WKScriptMessage
    ) {
        guard message.frameInfo.securityOrigin.host == "127.0.0.1" else { return }
        guard WeakScriptMessageHandler.isAllowedOrigin(
            host: message.frameInfo.securityOrigin.host,
            port: message.frameInfo.securityOrigin.port,
            expectedPort: config.studioPort
        ) else {
            return
        }
        guard let body = message.body as? [String: Any] else { return }
        handleMessageBody(body)
    }

    public func handleMessageBody(_ body: [String: Any]) {
        guard let rawType = body["type"] as? String else { return }
        let messageType = rawType.trimmingCharacters(in: .whitespacesAndNewlines)

        switch messageType {
        case "petReady":
            isPetReady = true
            let clientId = (body["clientId"] as? String) ?? config.webClientId
            let outfit = (body["outfit"] as? String) ?? CostumeItem.defaultOutfit
            onPetReady?(clientId, outfit)

        case "alphaMaskUpdate":
            onAlphaMaskUpdate?(body)

        case "inputFocusChanged":
            guard let focused = body["focused"] as? Bool else { return }
            onInputFocusChanged?(focused)

        case "activityStateChanged":
            let userTyping = Self.boolValue(body["userTyping"] ?? body["user_typing"])
            let audioPlaying = Self.boolValue(body["audioPlaying"] ?? body["audio_playing"])
            if let observation = body["observation_id"] as? String,
               let state = body["playback_state"] as? String {
                L3Diagnostics.shared.playback(observationID: observation, state: state)
            }
            if userTyping != nil || audioPlaying != nil {
                onPlaybackActivity?(userTyping, audioPlaying, body["utterance_id"] as? String, body["lease_epoch"] as? Int, body["observation_id"] as? String)
                onActivityStateChanged?(userTyping, audioPlaying)
            }

        case "requestRegionCapture":
            onRequestRegionCapture?()

        case "requestClipboardImagePaste":
            let fallbackText = (body["fallbackText"] as? String) ?? (body["fallback_text"] as? String)
            onRequestClipboardImagePaste?(fallbackText)

        case "openFullStudio":
            let inWindow = (body["inWindow"] as? Bool) ?? (body["in_window"] as? Bool) ?? false
            onOpenFullStudio?(inWindow)

        case "petPointerHook":
            guard let eventType = (body["eventType"] as? String) ?? (body["event_type"] as? String),
                  !eventType.isEmpty else {
                return
            }
            let zone = (body["zone"] as? String) ?? "none"
            let normX = Self.doubleValue(body["normX"] ?? body["x"]) ?? 0.0
            let normY = Self.doubleValue(body["normY"] ?? body["y"]) ?? 0.0
            onPetPointerHook?(eventType, zone, normX, normY)

        default:
            break
        }
    }

    // MARK: - Swift -> JS

    public nonisolated static func serializeSafeJSON(_ detail: [String: Any]) -> String? {
        guard JSONSerialization.isValidJSONObject(detail),
              let data = try? JSONSerialization.data(withJSONObject: detail, options: [.sortedKeys]),
              var json = String(data: data, encoding: .utf8) else {
            return nil
        }
        json = json
            .replacingOccurrences(of: "<", with: "\\u003c")
            .replacingOccurrences(of: ">", with: "\\u003e")
            .replacingOccurrences(of: "&", with: "\\u0026")
            .replacingOccurrences(of: "\u{2028}", with: "\\u2028")
            .replacingOccurrences(of: "\u{2029}", with: "\\u2029")
        return json
    }

    public nonisolated static func makeNativeEventScript(_ detail: [String: Any]) -> String? {
        guard let json = serializeSafeJSON(detail) else { return nil }
        return "window.dispatchEvent(new CustomEvent('\(nativeEventName)', { detail: \(json) }));"
    }

    @discardableResult
    public func dispatchNativeEvent(_ detail: [String: Any]) -> Bool {
        guard let script = Self.makeNativeEventScript(detail) else { return false }
        if let jsEvaluator {
            jsEvaluator(script)
            return true
        }
        guard let webView else { return false }
        // Never log `script` because `regionCaptureCompleted` embeds `dataB64`.
        webView.evaluateJavaScript(script, completionHandler: nil)
        return true
    }

    @discardableResult
    public func sendToggleMiniInput(visible: Bool? = nil) -> Bool {
        var detail: [String: Any] = ["type": "toggleMiniInput"]
        if let visible {
            detail["visible"] = visible
        }
        return dispatchNativeEvent(detail)
    }

    @discardableResult
    public func sendSetResizeMode(active: Bool) -> Bool {
        dispatchNativeEvent([
            "type": "setResizeMode",
            "active": active,
            "visible": active,
        ])
    }

    @discardableResult
    public func sendRegionCaptureCompleted(
        mimeType: String,
        dataB64: String,
        width: Int,
        height: Int
    ) -> Bool {
        dispatchNativeEvent([
            "type": "regionCaptureCompleted",
            "mimeType": mimeType,
            "dataB64": dataB64,
            "width": width,
            "height": height,
        ])
    }

    @discardableResult
    public func sendRegionCaptureFailed(reason: String, message: String) -> Bool {
        dispatchNativeEvent([
            "type": "regionCaptureFailed",
            "reason": reason,
            "message": message,
        ])
    }

    @discardableResult
    public func sendClipboardImagePasted(images: [ClipboardPastedImage]) -> Bool {
        guard let first = images.first else { return false }
        return dispatchNativeEvent([
            "type": "clipboardImagePasted",
            "mimeType": first.mimeType,
            "dataB64": first.dataB64,
            "width": first.width,
            "height": first.height,
            "images": images.map { $0.toEventDictionary() },
        ])
    }

    @discardableResult
    public func sendClipboardImagePasteFailed(message: String) -> Bool {
        dispatchNativeEvent([
            "type": "clipboardImagePasteFailed",
            "message": message,
        ])
    }

    @discardableResult
    public func sendClipboardPasteFallbackText(_ text: String) -> Bool {
        dispatchNativeEvent([
            "type": "clipboardPasteFallbackText",
            "text": text,
        ])
    }

    @discardableResult
    public func sendScreenPermissionAlert(mode: ScreenWatchMode, message: String) -> Bool {
        dispatchNativeEvent([
            "type": "screenPermissionAlert",
            "mode": mode.rawValue,
            "message": message,
        ])
    }

    @discardableResult
    public func sendViewportLayoutChanged(_ layout: PetViewportLayout) -> Bool {
        dispatchNativeEvent(layout.toEventDetail())
    }

    @discardableResult
    public func sendApplyMenuAction(action: String, payload: [String: Any]) -> Bool {
        dispatchNativeEvent([
            "type": "applyMenuAction",
            "action": action,
            "payload": payload,
        ])
    }

    @discardableResult
    public func applyCostume(outfit: String) -> Bool {
        sendApplyMenuAction(action: "setCostume", payload: ["outfit": outfit])
    }

    @discardableResult
    public func applyCostumeSlot(slot: String, target: String) -> Bool {
        sendApplyMenuAction(action: "setCostume", payload: ["slot": slot, "target": target])
    }

    @discardableResult
    public func applyModel(_ profile: ModelProfile) -> Bool {
        sendApplyMenuAction(action: "setModel", payload: ["modelProfile": profile.rawValue])
    }

    @discardableResult
    public func applyFocusMute(focusMode: PetFocusMode, globalMuted: Bool) -> Bool {
        sendApplyMenuAction(action: "setFocusMute", payload: [
            "focusMode": focusMode.rawValue,
            "globalMuted": globalMuted,
            "global_muted": globalMuted,
        ])
    }

    @discardableResult
    public func applyScreenMode(
        _ mode: ScreenWatchMode,
        forceWarn: Bool = true,
        permissionDenied: Bool = false
    ) -> Bool {
        var payload: [String: Any] = ["screenMode": mode.rawValue]
        if !forceWarn || permissionDenied {
            payload["forceWarn"] = false
            payload["silent"] = true
            if permissionDenied {
                payload["permissionDenied"] = true
            }
        }
        return sendApplyMenuAction(action: "setScreenMode", payload: payload)
    }

    @discardableResult
    public func sendGazeOverride(normX: Double, normY: Double) -> Bool {
        dispatchNativeEvent([
            "type": "gazeOverride",
            "normX": normX,
            "normY": normY,
        ])
    }

    private nonisolated static func boolValue(_ raw: Any?) -> Bool? {
        if let value = raw as? Bool {
            return value
        }
        return nil
    }

    private nonisolated static func doubleValue(_ raw: Any?) -> Double? {
        if let value = raw as? Double, value.isFinite {
            return value
        }
        if let number = raw as? NSNumber {
            let value = number.doubleValue
            return value.isFinite ? value : nil
        }
        return nil
    }
}

public struct ProbePixelRGBA: Codable, Equatable, Sendable {
    public let r: Double
    public let g: Double
    public let b: Double
    public let a: Double

    public init(r: Double, g: Double, b: Double, a: Double) {
        self.r = r
        self.g = g
        self.b = b
        self.a = a
    }

    public var isNearWhiteOpaque: Bool {
        a > 0.01 && r > 0.95 && g > 0.95 && b > 0.95
    }
}

public struct ProbeRectMetrics: Codable, Equatable, Sendable {
    public let x: Double
    public let y: Double
    public let w: Double
    public let h: Double

    public init(_ rect: CGRect) {
        self.x = Double(rect.minX)
        self.y = Double(rect.minY)
        self.w = Double(rect.width)
        self.h = Double(rect.height)
    }
}

public struct TransparencyImageAnalysis: Equatable, Sendable {
    public let width: Int
    public let height: Int
    public let stageRect: NormalizedStageRect
    public let corners: [String: ProbePixelRGBA]
    public let center: ProbePixelRGBA
    public let maxCornerAlpha: Double
    public let centerAlpha: Double
    public let whiteCornerPixels: Int
    public let allCornersTransparent: Bool
}

public struct TransparencyProbeReport: Codable, Equatable, Sendable {
    public let drawsBackground: Bool
    public let webViewIsOpaque: Bool
    public let panelIsOpaque: Bool
    public let panelHasShadow: Bool
    public let contentLayerIsOpaque: Bool
    public let underPageClear: Bool
    public let width: Int
    public let height: Int
    public let stageRect: NormalizedStageRect
    public let corners: [String: ProbePixelRGBA]
    public let center: ProbePixelRGBA
    public let maxCornerAlpha: Double
    public let centerAlpha: Double
    public let whiteCornerPixels: Int
    public let allCornersTransparent: Bool
    public let panelFrame: ProbeRectMetrics
    public let characterScreenRect: ProbeRectMetrics
    public let screenFrame: ProbeRectMetrics
    public let screenVisibleFrame: ProbeRectMetrics
    public let timestamp: Double
}

public enum PetTransparencyProbe: Sendable {
    /// Analyzes an in-memory `CGImage` (zero disk writes) for corner transparency and stage-center opacity.
    public static func analyzeImage(
        _ image: CGImage,
        stageRect: NormalizedStageRect = .fullViewport
    ) -> TransparencyImageAnalysis? {
        let width = image.width
        let height = image.height
        guard width > 0, height > 0 else { return nil }

        let bytesPerRow = width * 4
        var rgba = [UInt8](repeating: 0, count: height * bytesPerRow)
        let colorSpace = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()
        let bitmapInfo = CGImageAlphaInfo.premultipliedLast.rawValue

        let drew: Bool = rgba.withUnsafeMutableBytes { rawBuffer in
            guard let baseAddress = rawBuffer.baseAddress,
                  let ctx = CGContext(
                      data: baseAddress,
                      width: width,
                      height: height,
                      bitsPerComponent: 8,
                      bytesPerRow: bytesPerRow,
                      space: colorSpace,
                      bitmapInfo: bitmapInfo
                  ) else {
                return false
            }
            ctx.clear(CGRect(x: 0, y: 0, width: width, height: height))
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
            return true
        }
        guard drew else { return nil }

        func sample(x: Int, y: Int) -> ProbePixelRGBA {
            let cx = min(max(x, 0), width - 1)
            let cy = min(max(y, 0), height - 1)
            let offset = cy * bytesPerRow + cx * 4
            let aByte = rgba[offset + 3]
            let a = Double(aByte) / 255.0
            if aByte == 0 {
                return ProbePixelRGBA(r: 0.0, g: 0.0, b: 0.0, a: 0.0)
            }
            let r = min(1.0, Double(rgba[offset]) / Double(aByte))
            let g = min(1.0, Double(rgba[offset + 1]) / Double(aByte))
            let b = min(1.0, Double(rgba[offset + 2]) / Double(aByte))
            return ProbePixelRGBA(r: r, g: g, b: b, a: a)
        }

        let padX = min(4, max(0, width - 1))
        let padY = min(4, max(0, height - 1))
        let rightX = max(0, width - 1 - padX)
        let bottomY = max(0, height - 1 - padY)

        let topLeft = sample(x: padX, y: padY)
        let topRight = sample(x: rightX, y: padY)
        let bottomLeft = sample(x: padX, y: bottomY)
        let bottomRight = sample(x: rightX, y: bottomY)
        let leftMid = sample(x: padX, y: height / 2)
        let rightMid = sample(x: rightX, y: height / 2)

        let sr = stageRect.isValid ? stageRect : .fullViewport
        let centerX = Int(((sr.x + sr.w * 0.5) * Double(width)).rounded())
        let centerY = Int(((sr.y + sr.h * 0.5) * Double(height)).rounded())
        let center = sample(x: centerX, y: centerY)

        let fourCorners = [topLeft, topRight, bottomLeft, bottomRight]
        let maxCornerAlpha = fourCorners.map(\.a).max() ?? 1.0
        let whiteCornerPixels = fourCorners.filter(\.isNearWhiteOpaque).count
        let allCornersTransparent = maxCornerAlpha <= (1.0 / 255.0 + 1e-6) && whiteCornerPixels == 0

        let cornerMap: [String: ProbePixelRGBA] = [
            "topLeft": topLeft,
            "topRight": topRight,
            "bottomLeft": bottomLeft,
            "bottomRight": bottomRight,
            "leftMid": leftMid,
            "rightMid": rightMid,
        ]

        return TransparencyImageAnalysis(
            width: width,
            height: height,
            stageRect: sr,
            corners: cornerMap,
            center: center,
            maxCornerAlpha: maxCornerAlpha,
            centerAlpha: center.a,
            whiteCornerPixels: whiteCornerPixels,
            allCornersTransparent: allCornersTransparent
        )
    }

    @MainActor
    public static func readDrawsBackground(_ webView: WKWebView) -> Bool {
        let privGetter = Selector(("_drawsBackground"))
        let pubGetter = Selector(("drawsBackground"))
        guard webView.responds(to: privGetter) || webView.responds(to: pubGetter) else {
            return true
        }
        return (webView.value(forKey: "drawsBackground") as? Bool) ?? true
    }

    @MainActor
    public static func isUnderPageClear(_ webView: WKWebView) -> Bool {
        guard let srgb = webView.underPageBackgroundColor?.usingColorSpace(.sRGB) else {
            return false
        }
        return srgb.alphaComponent <= 1e-6
    }

    /// Captures an in-memory `WKWebView.takeSnapshot` (no ScreenCapture TCC required, zero image files written)
    /// and returns structured transparency diagnostics.
    @MainActor
    public static func captureReport(
        webView: WKWebView,
        panel: NSPanel?,
        layout: PetViewportLayout?,
        screenFrame: CGRect? = nil,
        screenVisibleFrame: CGRect? = nil
    ) async throws -> TransparencyProbeReport {
        let config = WKSnapshotConfiguration()
        if webView.bounds.width > 0, webView.bounds.height > 0 {
            config.rect = webView.bounds
        }
        let snapshotImage: NSImage = try await withCheckedThrowingContinuation { continuation in
            webView.takeSnapshot(with: config) { image, error in
                if let error {
                    continuation.resume(throwing: error)
                } else if let image {
                    continuation.resume(returning: image)
                } else {
                    continuation.resume(throwing: NSError(
                        domain: "MeguminDesktopPet.TransparencyProbe",
                        code: 1,
                        userInfo: [NSLocalizedDescriptionKey: "WKWebView.takeSnapshot returned nil image"]
                    ))
                }
            }
        }

        var proposedRect = NSRect(origin: .zero, size: snapshotImage.size)
        guard let cgImage = snapshotImage.cgImage(forProposedRect: &proposedRect, context: nil, hints: nil) else {
            throw NSError(
                domain: "MeguminDesktopPet.TransparencyProbe",
                code: 2,
                userInfo: [NSLocalizedDescriptionKey: "Failed to extract CGImage from snapshot"]
            )
        }

        let stageRect = layout?.normalizedStageRect ?? .fullViewport
        guard let analysis = analyzeImage(cgImage, stageRect: stageRect) else {
            throw NSError(
                domain: "MeguminDesktopPet.TransparencyProbe",
                code: 3,
                userInfo: [NSLocalizedDescriptionKey: "Failed to analyze snapshot RGBA pixels"]
            )
        }

        let resolvedPanelFrame = layout?.panelFrame ?? panel?.frame ?? webView.frame
        let resolvedCharRect = layout?.characterScreenRect ?? resolvedPanelFrame
        let activeScreen = panel?.screen ?? NSScreen.main ?? NSScreen.screens.first
        let resolvedScreenFrame = screenFrame ?? activeScreen?.frame ?? .zero
        let resolvedVisibleFrame = screenVisibleFrame ?? activeScreen?.visibleFrame ?? .zero

        return TransparencyProbeReport(
            drawsBackground: readDrawsBackground(webView),
            webViewIsOpaque: webView.isOpaque,
            panelIsOpaque: panel?.isOpaque ?? false,
            panelHasShadow: panel?.hasShadow ?? false,
            contentLayerIsOpaque: panel?.contentView?.layer?.isOpaque ?? false,
            underPageClear: isUnderPageClear(webView),
            width: analysis.width,
            height: analysis.height,
            stageRect: analysis.stageRect,
            corners: analysis.corners,
            center: analysis.center,
            maxCornerAlpha: analysis.maxCornerAlpha,
            centerAlpha: analysis.centerAlpha,
            whiteCornerPixels: analysis.whiteCornerPixels,
            allCornersTransparent: analysis.allCornersTransparent,
            panelFrame: ProbeRectMetrics(resolvedPanelFrame),
            characterScreenRect: ProbeRectMetrics(resolvedCharRect),
            screenFrame: ProbeRectMetrics(resolvedScreenFrame),
            screenVisibleFrame: ProbeRectMetrics(resolvedVisibleFrame),
            timestamp: Date().timeIntervalSince1970
        )
    }

    public static func encodeReportJSON(_ report: TransparencyProbeReport) throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        return try encoder.encode(report)
    }
}
