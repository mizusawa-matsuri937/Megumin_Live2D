import AppKit
import CoreGraphics
import Foundation
import UniformTypeIdentifiers
import WebKit
import XCTest
@testable import MeguminDesktopPet

// MARK: - Shared Test Helpers

private func makeTestConfig(studioPort: Int = 8790, ttsPort: Int = 18761) -> PetRuntimeConfig {
    PetRuntimeConfig(
        studioPort: studioPort,
        ttsPort: ttsPort,
        repoRoot: URL(fileURLWithPath: "/tmp", isDirectory: true)
    )
}

private func makeSyntheticCGImage(width: Int, height: Int, noisy: Bool = false) -> CGImage {
    let bytesPerRow = width * 4
    var pixels = [UInt8](repeating: 0, count: height * bytesPerRow)
    var state: UInt32 = 0x1357_9BDF
    for y in 0..<height {
        for x in 0..<width {
            let offset = y * bytesPerRow + x * 4
            if noisy {
                state = state &* 1_664_525 &+ 1_013_904_223
                pixels[offset] = UInt8((state >> 16) & 0xFF)
                pixels[offset + 1] = UInt8((state >> 8) & 0xFF)
                pixels[offset + 2] = UInt8(state & 0xFF)
            } else {
                pixels[offset] = UInt8((x * 255) / max(1, width - 1))
                pixels[offset + 1] = UInt8((y * 255) / max(1, height - 1))
                pixels[offset + 2] = UInt8(((x ^ y) * 3) & 0xFF)
            }
            pixels[offset + 3] = 255
        }
    }
    let data = Data(pixels) as CFData
    let provider = CGDataProvider(data: data)!
    return CGImage(
        width: width,
        height: height,
        bitsPerComponent: 8,
        bitsPerPixel: 32,
        bytesPerRow: bytesPerRow,
        space: CGColorSpaceCreateDeviceRGB(),
        bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
        provider: provider,
        decode: nil,
        shouldInterpolate: true,
        intent: .defaultIntent
    )!
}

private func extractDetailJSON(from script: String, file: StaticString = #filePath, line: UInt = #line) throws -> [String: Any] {
    let prefix = "window.dispatchEvent(new CustomEvent('megumin:native', { detail: "
    let suffix = " }));"
    XCTAssertTrue(script.hasPrefix(prefix), "Unexpected script prefix: \(script)", file: file, line: line)
    XCTAssertTrue(script.hasSuffix(suffix), "Unexpected script suffix: \(script)", file: file, line: line)
    let jsonString = String(script.dropFirst(prefix.count).dropLast(suffix.count))
    let data = Data(jsonString.utf8)
    return try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any], file: file, line: line)
}

@MainActor
private func findMenuItem(in menu: NSMenu, id: String) -> (NSMenu, Int, NSMenuItem)? {
    for (index, item) in menu.items.enumerated() {
        if item.identifier?.rawValue == id {
            return (menu, index, item)
        }
        if let submenu = item.submenu, let found = findMenuItem(in: submenu, id: id) {
            return found
        }
    }
    return nil
}

/// Dispatches an `NSMenuItem` action safely in both GUI and headless/sandboxed XCTest runs
/// (where `NSMenu.performActionForItem(at:)` is a no-op without a WindowServer connection).
@MainActor
private func triggerMenuItem(
    _ entry: (NSMenu, Int, NSMenuItem),
    observeCount: () -> Int
) {
    let before = observeCount()
    entry.0.performActionForItem(at: entry.1)
    if observeCount() == before,
       let action = entry.2.action,
       let target = entry.2.target
    {
        _ = target.perform(action, with: entry.2)
    }
}

private final class StubMenuCaptureProvider: ScreenCaptureProviderProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var permitted: Bool
    private var probeResult: Bool?

    init(permitted: Bool = true, probeResult: Bool? = nil) {
        self.permitted = permitted
        self.probeResult = probeResult
    }

    func set(permitted: Bool, probeResult: Bool? = nil) {
        lock.withLock {
            self.permitted = permitted
            self.probeResult = probeResult
        }
    }

    func hasPermission() -> Bool {
        lock.withLock { permitted }
    }

    func probeLiveCapturePermission() async -> Bool {
        lock.withLock { probeResult ?? permitted }
    }

    func requestPermissionOnce() -> Bool {
        lock.withLock { permitted }
    }

    func captureSingleFrame(maxLongEdge: Int) async throws -> CGImage {
        _ = maxLongEdge
        let ok = lock.withLock { probeResult ?? permitted }
        if !ok {
            throw ScreenCaptureError.permissionDenied
        }
        return makeSyntheticCGImage(width: 64, height: 36)
    }
}

private final class StubMenuContextProvider: FrontmostContextProviderProtocol, @unchecked Sendable {
    func currentFrontmostApp() async -> FrontmostAppInfo {
        FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: "Main.swift",
            category: "ide",
            isFullscreen: false
        )
    }

    func hidIdleSeconds() async -> TimeInterval { 1.0 }
}

private final class RecordingSyncHTTPClient: PetHTTPClientProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var _posts: [(path: String, body: Data)] = []

    var posts: [(path: String, body: Data)] {
        lock.withLock { _posts }
    }

    func get(url: URL, timeout: TimeInterval) async throws -> (Int, Data) {
        _ = (url, timeout)
        return (200, Data(#"{"ok":true}"#.utf8))
    }

    func postJSON(url: URL, bodyData: Data, timeout: TimeInterval) async throws -> (Int, Data) {
        _ = timeout
        lock.withLock {
            _posts.append((url.path, bodyData))
        }
        return (200, Data(#"{"ok":true}"#.utf8))
    }
}

@MainActor
private final class DummyScriptMessageHandler: NSObject, WKScriptMessageHandler {
    func userContentController(
        _ userContentController: WKUserContentController,
        didReceive message: WKScriptMessage
    ) {}
}

private final class StubLaunchAtLoginService: LaunchAtLoginServiceProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var _status: LaunchAtLoginStatus
    private var _nextError: Error?
    private var _setCalls: [Bool] = []
    let isInstalledInApplications: Bool

    init(status: LaunchAtLoginStatus, isInstalledInApplications: Bool = true) {
        self._status = status
        self.isInstalledInApplications = isInstalledInApplications
    }

    var setCalls: [Bool] {
        lock.withLock { _setCalls }
    }

    func setNextError(_ error: Error?) {
        lock.withLock { _nextError = error }
    }

    func setStatus(_ status: LaunchAtLoginStatus) {
        lock.withLock { _status = status }
    }

    func currentStatus() -> LaunchAtLoginStatus {
        lock.withLock { _status }
    }

    func setEnabled(_ enabled: Bool) throws -> LaunchAtLoginStatus {
        try lock.withLock {
            _setCalls.append(enabled)
            if let error = _nextError {
                throw error
            }
            _status = enabled ? .enabled : .notRegistered
            return _status
        }
    }
}

// MARK: - AC05: RegionCaptureAndBridgeTests

@MainActor
final class RegionCaptureAndBridgeTests: XCTestCase {
    func testWeakScriptMessageHandlerOriginLockAndNoRetainCycle() {
        XCTAssertTrue(WeakScriptMessageHandler.isAllowedOrigin(host: "127.0.0.1", port: 8790, expectedPort: 8790))
        XCTAssertFalse(WeakScriptMessageHandler.isAllowedOrigin(host: "127.0.0.1", port: 0, expectedPort: 8790))
        XCTAssertTrue(WeakScriptMessageHandler.isAllowedOrigin(host: "127.0.0.1", port: 0, expectedPort: 80))
        XCTAssertTrue(WeakScriptMessageHandler.isAllowedOrigin(host: "127.0.0.1", port: 0, expectedPort: 443))
        XCTAssertTrue(WeakScriptMessageHandler.isAllowedOrigin(host: "127.0.0.1", port: 0, expectedPort: nil))
        XCTAssertTrue(WeakScriptMessageHandler.isAllowedOrigin(host: "127.0.0.1", port: 9999, expectedPort: nil))

        XCTAssertFalse(WeakScriptMessageHandler.isAllowedOrigin(host: "evil.example", port: 0, expectedPort: 80))

        XCTAssertFalse(WeakScriptMessageHandler.isAllowedOrigin(host: "127.0.0.1", port: 8791, expectedPort: 8790))
        XCTAssertFalse(WeakScriptMessageHandler.isAllowedOrigin(host: "evil.example", port: 8790, expectedPort: 8790))
        XCTAssertFalse(WeakScriptMessageHandler.isAllowedOrigin(host: "127.0.0.1.evil.com", port: 8790, expectedPort: 8790))
        XCTAssertFalse(WeakScriptMessageHandler.isAllowedOrigin(host: "localhost", port: 8790, expectedPort: 8790))
        XCTAssertFalse(WeakScriptMessageHandler.isAllowedOrigin(host: "", port: 8790, expectedPort: nil))

        var delegate: DummyScriptMessageHandler? = DummyScriptMessageHandler()
        let weakProxy = WeakScriptMessageHandler(delegate: delegate!, allowedPort: 8790)
        XCTAssertNotNil(weakProxy.delegate)
        XCTAssertEqual(weakProxy.allowedPort, 8790)
        delegate = nil
        XCTAssertNil(weakProxy.delegate, "WeakScriptMessageHandler must not retain its delegate")
    }

    func testNavigationPolicyLocksLoopbackAndRoutesExternalLinks() {
        XCTAssertEqual(
            PetWebBridge.navigationPolicy(for: URL(string: "http://127.0.0.1:8790/?mode=pet&client_id=pet-main"), expectedPort: 8790),
            .allow
        )
        XCTAssertEqual(
            PetWebBridge.navigationPolicy(for: URL(string: "https://127.0.0.1:8790/"), expectedPort: 8790),
            .allow
        )
        XCTAssertEqual(
            PetWebBridge.navigationPolicy(for: URL(string: "http://127.0.0.1:8791/"), expectedPort: 8790),
            .cancel
        )
        XCTAssertEqual(
            PetWebBridge.navigationPolicy(for: URL(string: "http://127.0.0.1/"), expectedPort: 8790),
            .cancel
        )
        let external = URL(string: "https://example.com/docs?q=1")!
        XCTAssertEqual(
            PetWebBridge.navigationPolicy(for: external, expectedPort: 8790),
            .openExternally(external)
        )
        XCTAssertEqual(PetWebBridge.navigationPolicy(for: URL(string: "file:///etc/passwd"), expectedPort: 8790), .cancel)
        XCTAssertEqual(PetWebBridge.navigationPolicy(for: URL(string: "javascript:alert(1)"), expectedPort: 8790), .cancel)
        XCTAssertEqual(PetWebBridge.navigationPolicy(for: URL(string: "about:blank"), expectedPort: 8790), .cancel)
        XCTAssertEqual(PetWebBridge.navigationPolicy(for: nil, expectedPort: 8790), .cancel)
    }

    func testOpenPanelSelectionCancelAndSingleInvocation() {
        XCTAssertEqual(PetWebBridge.allowedImageContentTypes, [.png, .jpeg, .webP])

        let bridge = PetWebBridge(config: makeTestConfig())
        let chosenURL = URL(fileURLWithPath: "/tmp/sample.png")
        var results: [[URL]?] = []

        bridge.openPanelPresenter = { complete in
            complete([chosenURL])
            complete(nil) // duplicate call must be ignored
        }
        bridge.presentOpenPanel { urls in
            results.append(urls)
        }
        XCTAssertEqual(results.count, 1)
        XCTAssertEqual(results[0], [chosenURL])

        // Cancel must invoke completionHandler(nil) so WebKit never hangs.
        bridge.openPanelPresenter = { complete in
            complete(nil)
        }
        var cancelCalled = false
        var cancelURLs: [URL]? = [chosenURL]
        bridge.presentOpenPanel { urls in
            cancelCalled = true
            cancelURLs = urls
        }
        XCTAssertTrue(cancelCalled)
        XCTAssertNil(cancelURLs)
    }

    func testAllSixJSToSwiftMessages() {
        let bridge = PetWebBridge(config: makeTestConfig())
        var readyPayload: (String, String)?
        var maskPayload: [String: Any]?
        var focusEvents: [Bool] = []
        var regionCaptureCount = 0
        var openStudioEvents: [Bool] = []
        var pointerHook: (String, String, Double, Double)?

        bridge.onPetReady = { readyPayload = ($0, $1) }
        bridge.onAlphaMaskUpdate = { maskPayload = $0 }
        bridge.onInputFocusChanged = { focusEvents.append($0) }
        bridge.onRequestRegionCapture = { regionCaptureCount += 1 }
        bridge.onOpenFullStudio = { openStudioEvents.append($0) }
        bridge.onPetPointerHook = { pointerHook = ($0, $1, $2, $3) }

        XCTAssertFalse(bridge.isPetReady)
        bridge.handleMessageBody(["type": "petReady", "clientId": "pet-main", "outfit": "standard"])
        XCTAssertTrue(bridge.isPetReady)
        XCTAssertEqual(readyPayload?.0, "pet-main")
        XCTAssertEqual(readyPayload?.1, "standard")

        let highUInt32Hash: UInt32 = 0xDEAD_BEEF // > Int32.max
        bridge.handleMessageBody([
            "type": "alphaMaskUpdate",
            "cols": 96,
            "rows": 144,
            "byteLength": 1728,
            "hash": NSNumber(value: highUInt32Hash),
        ])
        XCTAssertEqual((maskPayload?["hash"] as? NSNumber)?.uint32Value, highUInt32Hash)

        bridge.handleMessageBody(["type": "inputFocusChanged", "focused": true])
        bridge.handleMessageBody(["type": "inputFocusChanged", "focused": false])
        bridge.handleMessageBody(["type": "inputFocusChanged", "focused": "not-a-bool"])
        XCTAssertEqual(focusEvents, [true, false])

        bridge.handleMessageBody(["type": "requestRegionCapture", "clientId": "pet-main"])
        XCTAssertEqual(regionCaptureCount, 1)

        bridge.handleMessageBody(["type": "openFullStudio"])
        bridge.handleMessageBody(["type": "openFullStudio", "inWindow": true])
        XCTAssertEqual(openStudioEvents, [false, true])

        bridge.handleMessageBody([
            "type": "petPointerHook",
            "eventType": "zone_click",
            "zone": "hat",
            "normX": 0.42,
            "normY": 0.18,
        ])
        XCTAssertEqual(pointerHook?.0, "zone_click")
        XCTAssertEqual(pointerHook?.1, "hat")
        XCTAssertEqual(pointerHook?.2 ?? -1, 0.42, accuracy: 1e-9)
        XCTAssertEqual(pointerHook?.3 ?? -1, 0.18, accuracy: 1e-9)

        // Unknown message type is ignored without side effects.
        bridge.handleMessageBody(["type": "unknownMessage"])
        XCTAssertEqual(regionCaptureCount, 1)

        // Starting a provisional navigation resets isPetReady and emits activity reset (false, false).
        var navActivityResets: [(Bool?, Bool?)] = []
        var navStartedCount = 0
        bridge.onActivityStateChanged = { navActivityResets.append(($0, $1)) }
        bridge.onDidStartProvisionalNavigation = { navStartedCount += 1 }
        bridge.webView(WKWebView(frame: .zero), didStartProvisionalNavigation: nil)
        XCTAssertFalse(bridge.isPetReady)
        XCTAssertEqual(navStartedCount, 1)
        XCTAssertEqual(navActivityResets.count, 1)
        XCTAssertEqual(navActivityResets.first?.0, false)
        XCTAssertEqual(navActivityResets.first?.1, false)
    }

    func testAllSwiftToJSDispatchesAndSafeJSONEscaping() throws {
        var scripts: [String] = []
        let bridge = PetWebBridge(config: makeTestConfig(), jsEvaluator: { scripts.append($0) })

        XCTAssertTrue(bridge.sendToggleMiniInput())
        let toggleNil = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(toggleNil["type"] as? String, "toggleMiniInput")
        XCTAssertNil(toggleNil["visible"])

        XCTAssertTrue(bridge.sendToggleMiniInput(visible: true))
        let toggleTrue = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(toggleTrue["visible"] as? Bool, true)

        XCTAssertTrue(bridge.sendSetResizeMode(active: true))
        let resize = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(resize["type"] as? String, "setResizeMode")
        XCTAssertEqual(resize["active"] as? Bool, true)
        XCTAssertEqual(resize["visible"] as? Bool, true)

        XCTAssertTrue(bridge.sendRegionCaptureCompleted(mimeType: "image/jpeg", dataB64: "AAAA", width: 320, height: 240))
        let capture = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(capture["type"] as? String, "regionCaptureCompleted")
        XCTAssertEqual(capture["mimeType"] as? String, "image/jpeg")
        XCTAssertEqual(capture["dataB64"] as? String, "AAAA")
        XCTAssertEqual(capture["width"] as? Int, 320)
        XCTAssertEqual(capture["height"] as? Int, 240)

        XCTAssertTrue(bridge.applyCostume(outfit: "maid"))
        let costume = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(costume["action"] as? String, "setCostume")
        XCTAssertEqual((costume["payload"] as? [String: Any])?["outfit"] as? String, "maid")

        XCTAssertTrue(bridge.applyCostumeSlot(slot: "headgear", target: "beast_ears"))
        let slot = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual((slot["payload"] as? [String: Any])?["slot"] as? String, "headgear")
        XCTAssertEqual((slot["payload"] as? [String: Any])?["target"] as? String, "beast_ears")

        XCTAssertTrue(bridge.applyModel(.geminiHydrogen))
        let model = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(model["action"] as? String, "setModel")
        XCTAssertEqual((model["payload"] as? [String: Any])?["modelProfile"] as? String, "gemini_hydrogen")

        XCTAssertTrue(bridge.applyFocusMute(focusMode: .silentBubble, globalMuted: true))
        let focusMute = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        let fmPayload = try XCTUnwrap(focusMute["payload"] as? [String: Any])
        XCTAssertEqual(focusMute["action"] as? String, "setFocusMute")
        XCTAssertEqual(fmPayload["focusMode"] as? String, "silent_bubble")
        XCTAssertEqual(fmPayload["globalMuted"] as? Bool, true)
        XCTAssertEqual(fmPayload["global_muted"] as? Bool, true)

        XCTAssertTrue(bridge.applyScreenMode(.L3))
        let screenMode = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(screenMode["action"] as? String, "setScreenMode")
        XCTAssertEqual((screenMode["payload"] as? [String: Any])?["screenMode"] as? String, "L3")
        XCTAssertNil((screenMode["payload"] as? [String: Any])?["silent"])

        XCTAssertTrue(bridge.applyScreenMode(.L4, forceWarn: false, permissionDenied: true))
        let silentMode = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        let silentPayload = try XCTUnwrap(silentMode["payload"] as? [String: Any])
        XCTAssertEqual(silentPayload["screenMode"] as? String, "L4")
        XCTAssertEqual(silentPayload["forceWarn"] as? Bool, false)
        XCTAssertEqual(silentPayload["silent"] as? Bool, true)
        XCTAssertEqual(silentPayload["permissionDenied"] as? Bool, true)

        XCTAssertTrue(bridge.sendScreenPermissionAlert(mode: .L4, message: "perm missing"))
        let permAlert = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(permAlert["type"] as? String, "screenPermissionAlert")
        XCTAssertEqual(permAlert["mode"] as? String, "L4")
        XCTAssertEqual(permAlert["message"] as? String, "perm missing")

        XCTAssertTrue(bridge.sendGazeOverride(normX: 0.75, normY: 0.25))
        let gaze = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(gaze["type"] as? String, "gazeOverride")
        XCTAssertEqual(gaze["normX"] as? Double, 0.75)
        XCTAssertEqual(gaze["normY"] as? Double, 0.25)

        // Safe JSON escaping for <, >, &, U+2028, U+2029.
        let tricky = "</script><img src=x>&\u{2028}line\u{2029}"
        XCTAssertTrue(bridge.dispatchNativeEvent(["type": "test", "text": tricky]))
        let escapedScript = try XCTUnwrap(scripts.last)
        XCTAssertFalse(escapedScript.contains("<"))
        XCTAssertFalse(escapedScript.contains(">"))
        XCTAssertFalse(escapedScript.contains("&"))
        XCTAssertFalse(escapedScript.contains("\u{2028}"))
        XCTAssertFalse(escapedScript.contains("\u{2029}"))
        XCTAssertTrue(escapedScript.contains("\\u003c"))
        XCTAssertTrue(escapedScript.contains("\\u003e"))
        XCTAssertTrue(escapedScript.contains("\\u0026"))
        XCTAssertTrue(escapedScript.contains("\\u2028"))
        XCTAssertTrue(escapedScript.contains("\\u2029"))
        let roundTripped = try extractDetailJSON(from: escapedScript)
        XCTAssertEqual(roundTripped["text"] as? String, tricky)
    }

    func testActivityStateViewportLayoutRegionCaptureFailedAndSlowStartReload() throws {
        var scripts: [String] = []
        let config = makeTestConfig(studioPort: 8791)
        let bridge = PetWebBridge(config: config, jsEvaluator: { scripts.append($0) })

        // 1. JS -> Swift `activityStateChanged` (camelCase & snake_case).
        var activityEvents: [(Bool?, Bool?)] = []
        bridge.onActivityStateChanged = { activityEvents.append(($0, $1)) }
        bridge.handleMessageBody(["type": "activityStateChanged", "userTyping": true, "audioPlaying": false])
        bridge.handleMessageBody(["type": "activityStateChanged", "user_typing": false, "audio_playing": true])
        XCTAssertEqual(activityEvents.count, 2)
        XCTAssertEqual(activityEvents[0].0, true)
        XCTAssertEqual(activityEvents[0].1, false)
        XCTAssertEqual(activityEvents[1].0, false)
        XCTAssertEqual(activityEvents[1].1, true)

        // 2. Swift -> JS `viewportLayoutChanged` locked schema.
        let layout = PetViewportLayout(
            panelFrame: CGRect(x: 100, y: -12, width: 364, height: 460),
            characterSize: CGSize(width: 160, height: 240),
            stageFrameInPanel: CGRect(x: 102, y: 0, width: 160, height: 240),
            normalizedStageRect: NormalizedStageRect(x: 102.0 / 364.0, y: 220.0 / 460.0, w: 160.0 / 364.0, h: 240.0 / 460.0),
            characterBounds: .defaultFullBody,
            safeBottomInsetPt: 22.0,
            bubblePlacement: .aboveHat,
            preferLeftOnFlip: true
        )
        XCTAssertTrue(bridge.sendViewportLayoutChanged(layout))
        let vpDetail = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(vpDetail["type"] as? String, "viewportLayoutChanged")
        XCTAssertEqual(vpDetail["panelWidth"] as? Double, 364.0)
        XCTAssertEqual(vpDetail["panelHeight"] as? Double, 460.0)
        XCTAssertEqual(vpDetail["charWidth"] as? Double, 160.0)
        XCTAssertEqual(vpDetail["charHeight"] as? Double, 240.0)
        XCTAssertEqual(vpDetail["stageLeft"] as? Double, 102.0)
        XCTAssertEqual(vpDetail["stageBottom"] as? Double, 0.0)
        XCTAssertEqual(vpDetail["safeBottom"] as? Double, 22.0)
        XCTAssertEqual(vpDetail["charCenterX"] as? Double, 182.0)
        XCTAssertEqual(vpDetail["hatTopFromBottom"] as? Double ?? -1, 225.6, accuracy: 1e-4)
        XCTAssertEqual(vpDetail["hatTopPx"] as? Double ?? -1, 234.4, accuracy: 1e-4)
        XCTAssertEqual(vpDetail["bubblePlacement"] as? String, "above")
        XCTAssertEqual(vpDetail["preferLeftOnFlip"] as? Bool, true)

        // 3. `regionCaptureFailed` on `.permissionDenied` & `.failed` restores input focus.
        let suite = "com.megumin.desktop-pet.rcfail.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suite)!
        defer { UserDefaults().removePersistentDomain(forName: suite) }
        let panelController = PetPanelController(
            config: config,
            scriptHandler: DummyScriptMessageHandler(),
            navigationDelegate: nil,
            uiDelegate: nil,
            userDefaults: defaults
        )
        defer { panelController.shutdown() }
        var restoreCalls = 0
        panelController.selfActivator = { restoreCalls += 1 }
        panelController.fullscreenAppChecker = { _ in false }
        panelController.setInputFocused(true)
        XCTAssertEqual(restoreCalls, 1)

        PetAppDelegate.dispatchRegionCaptureOutcome(
            .permissionDenied,
            wasFocused: true,
            isCurrent: true,
            bridge: bridge,
            panelController: panelController
        )
        let deniedDetail = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(deniedDetail["type"] as? String, "regionCaptureFailed")
        XCTAssertEqual(deniedDetail["reason"] as? String, "permission_denied")
        XCTAssertTrue((deniedDetail["message"] as? String ?? "").contains("屏幕录制"))
        XCTAssertEqual(restoreCalls, 2)

        PetAppDelegate.dispatchRegionCaptureOutcome(
            .failed("capture_timeout"),
            wasFocused: true,
            isCurrent: true,
            bridge: bridge,
            panelController: panelController
        )
        let failedDetail = try extractDetailJSON(from: XCTUnwrap(scripts.last))
        XCTAssertEqual(failedDetail["type"] as? String, "regionCaptureFailed")
        XCTAssertEqual(failedDetail["reason"] as? String, "failed")
        XCTAssertTrue((failedDetail["message"] as? String ?? "").contains("capture_timeout"))
        XCTAssertEqual(restoreCalls, 3)

        // 4. Slow-start auto-reload when Studio transitions offline -> online while !isPetReady.
        let delegate = PetAppDelegate(config: config)
        delegate.attachRuntimeForTesting(
            bridge: bridge,
            panelController: panelController,
            initialStudioOnline: false
        )
        XCTAssertEqual(panelController.reloadCount, 0)
        delegate.handleBackendHealthChanged(BackendHealthStatus(studio: .offline, tts: .offline))
        XCTAssertEqual(panelController.reloadCount, 0)
        delegate.handleBackendHealthChanged(BackendHealthStatus(studio: .externalPreExisting, tts: .externalPreExisting))
        XCTAssertEqual(panelController.reloadCount, 1)
        // Staying online does not reload again.
        delegate.handleBackendHealthChanged(BackendHealthStatus(studio: .externalPreExisting, tts: .externalPreExisting))
        XCTAssertEqual(panelController.reloadCount, 1)
        // If already petReady, offline -> online does not reload.
        bridge.handleMessageBody(["type": "petReady", "clientId": "pet-main", "outfit": "standard"])
        delegate.handleBackendHealthChanged(BackendHealthStatus(studio: .offline, tts: .externalPreExisting))
        delegate.handleBackendHealthChanged(BackendHealthStatus(studio: .externalPreExisting, tts: .externalPreExisting))
        XCTAssertEqual(panelController.reloadCount, 1)
    }

    func testRegionCaptureGeometryPrimarySecondaryRetinaAndClamping() throws {
        // Primary display (1x): AppKit bottom-left -> top-left flip.
        let primary = CGRect(x: 0, y: 0, width: 1440, height: 900)
        let sel1 = CGRect(x: 100, y: 600, width: 300, height: 200) // top edge = 800 -> localY = 100
        let res1 = try XCTUnwrap(RegionCaptureGeometry.computeSourceRect(
            selectionInScreenPoints: sel1,
            screenFrame: primary,
            backingScaleFactor: 1.0
        ))
        XCTAssertEqual(res1.sourceRectPoints, CGRect(x: 100, y: 100, width: 300, height: 200))
        XCTAssertEqual(res1.pixelWidth, 300)
        XCTAssertEqual(res1.pixelHeight, 200)
        XCTAssertEqual(res1.outputWidth, 300) // never upscaled
        XCTAssertEqual(res1.outputHeight, 200)

        // Secondary display on the left (negative X, vertical offset, Retina 2x) with downscale.
        let secondary = CGRect(x: -1920, y: 100, width: 1920, height: 1080) // maxY = 1180
        let sel2 = CGRect(x: -1520, y: 480, width: 1000, height: 500) // localX = 400, localY = 1180 - 980 = 200
        let res2 = try XCTUnwrap(RegionCaptureGeometry.computeSourceRect(
            selectionInScreenPoints: sel2,
            screenFrame: secondary,
            backingScaleFactor: 2.0,
            maxLongEdge: 1440
        ))
        XCTAssertEqual(res2.sourceRectPoints, CGRect(x: 400, y: 200, width: 1000, height: 500))
        XCTAssertEqual(res2.pixelWidth, 2000)
        XCTAssertEqual(res2.pixelHeight, 1000)
        XCTAssertEqual(res2.outputWidth, 1440)
        XCTAssertEqual(res2.outputHeight, 720)

        // Unstandardized rect dragged opposite way + clamped to screen edge.
        let sel3 = CGRect(x: 1500, y: -50, width: -100, height: 100) // standardized (1400, -50, 100, 100) -> clamped (1400, 850, 40, 50)
        let res3 = try XCTUnwrap(RegionCaptureGeometry.computeSourceRect(
            selectionInScreenPoints: sel3,
            screenFrame: primary,
            backingScaleFactor: 2.0
        ))
        XCTAssertEqual(res3.sourceRectPoints, CGRect(x: 1400, y: 850, width: 40, height: 50))
        XCTAssertEqual(res3.outputWidth, 80)
        XCTAssertEqual(res3.outputHeight, 100)

        // Tiny < 4pt selections are rejected.
        XCTAssertNil(RegionCaptureGeometry.computeSourceRect(
            selectionInScreenPoints: CGRect(x: 10, y: 10, width: 3.9, height: 40),
            screenFrame: primary,
            backingScaleFactor: 2.0
        ))
        XCTAssertNil(RegionCaptureGeometry.computeSourceRect(
            selectionInScreenPoints: CGRect(x: 10, y: 10, width: 40, height: 3.9),
            screenFrame: primary,
            backingScaleFactor: 2.0
        ))
        XCTAssertNil(RegionCaptureGeometry.computeSourceRect(
            selectionInScreenPoints: CGRect(x: 2000, y: 2000, width: 100, height: 100),
            screenFrame: primary,
            backingScaleFactor: 2.0
        ))

        // Self-app exclusion matches bundle ID or current PID.
        let pid = ProcessInfo.processInfo.processIdentifier
        XCTAssertTrue(RegionCaptureGeometry.shouldExcludeApplication(bundleIdentifier: PetConstants.bundleIdentifier, processID: 999_999))
        XCTAssertTrue(RegionCaptureGeometry.shouldExcludeApplication(bundleIdentifier: "com.other.app", processID: pid))
        XCTAssertFalse(RegionCaptureGeometry.shouldExcludeApplication(bundleIdentifier: "com.apple.Safari", processID: 999_999))
    }

    func testEncodeJPEGInMemoryZeroDiskAndZeroPasteboardSideEffects() throws {
        let fm = FileManager.default
        let watchDir = fm.temporaryDirectory.appendingPathComponent("megumin-cap-watch-\(UUID().uuidString)", isDirectory: true)
        try fm.createDirectory(at: watchDir, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: watchDir) }

        let beforeFiles = try Set(fm.contentsOfDirectory(atPath: watchDir.path))
        let beforeTempImages = Set(
            ((try? fm.contentsOfDirectory(atPath: fm.temporaryDirectory.path)) ?? [])
                .filter { $0.hasSuffix(".jpg") || $0.hasSuffix(".jpeg") || $0.hasSuffix(".png") }
        )
        let beforePasteboardCount = NSPasteboard.general.changeCount

        let largeImage = makeSyntheticCGImage(width: 2000, height: 1000)
        let encoded = try XCTUnwrap(RegionCaptureGeometry.encodeJPEGInMemory(largeImage, maxLongEdge: 1440))
        XCTAssertEqual(encoded.width, 1440)
        XCTAssertEqual(encoded.height, 720)
        XCTAssertGreaterThan(encoded.data.count, 100)
        XCTAssertEqual(encoded.data[0], 0xFF)
        XCTAssertEqual(encoded.data[1], 0xD8)

        let smallImage = makeSyntheticCGImage(width: 120, height: 80)
        let smallEncoded = try XCTUnwrap(RegionCaptureGeometry.encodeJPEGInMemory(smallImage, maxLongEdge: 1440))
        XCTAssertEqual(smallEncoded.width, 120)
        XCTAssertEqual(smallEncoded.height, 80)

        // Quality step-down handles tight maxDecodedBytes; impossible cap returns nil.
        let noisyImage = makeSyntheticCGImage(width: 400, height: 400, noisy: true)
        let fullQuality = try XCTUnwrap(RegionCaptureGeometry.encodeJPEGInMemory(noisyImage, compressionFactor: 0.84))
        let steppedCap = max(512, Int(Double(fullQuality.data.count) * 0.72))
        if let stepped = RegionCaptureGeometry.encodeJPEGInMemory(noisyImage, compressionFactor: 0.84, maxDecodedBytes: steppedCap) {
            XCTAssertLessThanOrEqual(stepped.data.count, steppedCap)
        }
        XCTAssertNil(RegionCaptureGeometry.encodeJPEGInMemory(noisyImage, maxDecodedBytes: 16))

        let afterFiles = try Set(fm.contentsOfDirectory(atPath: watchDir.path))
        let afterTempImages = Set(
            ((try? fm.contentsOfDirectory(atPath: fm.temporaryDirectory.path)) ?? [])
                .filter { $0.hasSuffix(".jpg") || $0.hasSuffix(".jpeg") || $0.hasSuffix(".png") }
        )
        XCTAssertEqual(afterFiles, beforeFiles)
        XCTAssertEqual(afterTempImages, beforeTempImages)
        XCTAssertEqual(NSPasteboard.general.changeCount, beforePasteboardCount)
    }

    func testOverlayControllerCompleteSelectionWithInjectedExecutor() async {
        let expectedImage = RegionCaptureImage(mimeType: "image/jpeg", dataB64: "AQID", width: 200, height: 100)
        var capturedRect: RegionCaptureGeometry.CaptureRectResult?
        var flashTriggered = 0

        let controller = RegionCaptureOverlayController { rect, _, _ in
            capturedRect = rect
            return .captured(expectedImage)
        }
        controller.overlayDismissDelayNanoseconds = 0
        controller.onCaptureSampleTriggered = { flashTriggered += 1 }

        let primary = CGRect(x: 0, y: 0, width: 1000, height: 800)
        let capturedResult = await withCheckedContinuation { continuation in
            controller.completeSelection(
                inScreenPoints: CGRect(x: 50, y: 650, width: 100, height: 50),
                screenFrame: primary,
                backingScaleFactor: 2.0,
                displayID: 1
            ) { result in
                continuation.resume(returning: result)
            }
        }
        XCTAssertEqual(capturedResult, .captured(expectedImage))
        XCTAssertEqual(capturedRect?.sourceRectPoints, CGRect(x: 50, y: 100, width: 100, height: 50))
        XCTAssertEqual(flashTriggered, 1)

        // Tiny selection cancels immediately without calling executor or flash.
        let cancelledResult = await withCheckedContinuation { continuation in
            controller.completeSelection(
                inScreenPoints: CGRect(x: 50, y: 50, width: 2, height: 2),
                screenFrame: primary,
                backingScaleFactor: 2.0,
                displayID: 1
            ) { result in
                continuation.resume(returning: result)
            }
        }
        XCTAssertEqual(cancelledResult, .cancelled)
        XCTAssertEqual(flashTriggered, 1)
    }

    func testOverlayControllerMidCaptureCancelInvokesCompletionOnce() async {
        let primary = CGRect(x: 0, y: 0, width: 1000, height: 800)
        var executorCalls = 0
        var delayResults: [RegionCaptureResult] = []

        // 1. Cancel during the pre-capture hide delay.
        let delayController = RegionCaptureOverlayController { _, _, _ in
            executorCalls += 1
            return .captured(RegionCaptureImage(dataB64: "AA==", width: 10, height: 10))
        }
        delayController.overlayDismissDelayNanoseconds = 200_000_000
        delayController.completeSelection(
            inScreenPoints: CGRect(x: 50, y: 50, width: 100, height: 100),
            screenFrame: primary,
            backingScaleFactor: 2.0,
            displayID: 1
        ) { result in
            delayResults.append(result)
        }
        XCTAssertTrue(delayController.isActive)
        delayController.cancel()
        delayController.cancel() // idempotent
        XCTAssertFalse(delayController.isActive)
        XCTAssertEqual(delayResults, [.cancelled])
        try? await Task.sleep(nanoseconds: 40_000_000)
        XCTAssertEqual(executorCalls, 0)
        XCTAssertEqual(delayResults, [.cancelled])

        // 2. Cancel while executor is suspended in flight.
        var releaseExecutor: CheckedContinuation<Void, Never>?
        var executorStarted = false
        var inflightResults: [RegionCaptureResult] = []
        let inflightController = RegionCaptureOverlayController { _, _, _ in
            executorStarted = true
            await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
                releaseExecutor = continuation
            }
            return .captured(RegionCaptureImage(dataB64: "BB==", width: 10, height: 10))
        }
        inflightController.overlayDismissDelayNanoseconds = 0
        inflightController.completeSelection(
            inScreenPoints: CGRect(x: 50, y: 50, width: 100, height: 100),
            screenFrame: primary,
            backingScaleFactor: 2.0,
            displayID: 1
        ) { result in
            inflightResults.append(result)
        }
        XCTAssertTrue(inflightController.isActive)
        await Task.yield()
        if !executorStarted {
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        XCTAssertTrue(executorStarted)
        XCTAssertTrue(inflightController.isActive)

        inflightController.cancel()
        XCTAssertFalse(inflightController.isActive)
        XCTAssertEqual(inflightResults, [.cancelled])

        releaseExecutor?.resume()
        await Task.yield()
        try? await Task.sleep(nanoseconds: 10_000_000)
        XCTAssertEqual(inflightResults, [.cancelled])
        XCTAssertFalse(inflightController.isActive)
    }
}

// MARK: - AC06: MenuAndStatusBarTests

@MainActor
final class MenuAndStatusBarTests: XCTestCase {
    func testContextMenuHasExactEightTopLevelItemsAndAllSubitems() throws {
        var syncState = SharedSyncState(
            costumeState: CostumeState(
                outfit: "standard",
                slots: CostumeSlots(headgear: "wizard_hat", cape: "on", eyepatch: "off")
            ),
            modelProfile: ModelProfile.geminiFlash.rawValue,
            screenMode: ScreenWatchMode.L2.rawValue,
            globalMuted: false,
            petFocusMode: PetFocusMode.silentBubble.rawValue,
            fullscreenVoicePolicy: FullscreenVoicePolicy(
                video: VoicePolicy.silentBubble.rawValue,
                gameL2: VoicePolicy.silentBubble.rawValue,
                gameL3: VoicePolicy.allowVoice.rawValue
            )
        )
        let controller = StatusBarController(
            config: makeTestConfig(),
            initialSyncState: syncState,
            isAlwaysOnTop: true,
            isResizeModeActive: false
        )
        var actions: [PetMenuAction] = []
        controller.onAction = { actions.append($0) }

        let menu = controller.buildContextMenu()
        let topLevel = menu.items.filter { !$0.isSeparatorItem }
        XCTAssertEqual(topLevel.count, 8)
        XCTAssertEqual(topLevel.map { $0.identifier?.rawValue }, [
            StatusBarController.MenuItemID.contextCostume,
            StatusBarController.MenuItemID.contextFocusMute,
            StatusBarController.MenuItemID.contextScreenMode,
            StatusBarController.MenuItemID.contextModel,
            StatusBarController.MenuItemID.contextAlwaysOnTop,
            StatusBarController.MenuItemID.contextResize,
            StatusBarController.MenuItemID.contextOpenStudio,
            StatusBarController.MenuItemID.contextQuit,
        ])

        // 11 outfits + standard active checkmark + 3 slots.
        let costumeSub = try XCTUnwrap(topLevel[0].submenu)
        let outfitItems = costumeSub.items.filter { ($0.identifier?.rawValue ?? "").hasPrefix("context.costume.outfit.") }
        XCTAssertEqual(outfitItems.count, 11)
        XCTAssertEqual(outfitItems.first(where: { $0.state == .on })?.identifier?.rawValue, "context.costume.outfit.standard")

        let hatEntry = try XCTUnwrap(findMenuItem(in: menu, id: "context.costume.slot.headgear.wizard_hat"))
        let earsEntry = try XCTUnwrap(findMenuItem(in: menu, id: "context.costume.slot.headgear.beast_ears"))
        let capeEntry = try XCTUnwrap(findMenuItem(in: menu, id: "context.costume.slot.cape"))
        let eyepatchEntry = try XCTUnwrap(findMenuItem(in: menu, id: "context.costume.slot.eyepatch"))
        XCTAssertEqual(hatEntry.2.state, .on)
        XCTAssertEqual(earsEntry.2.state, .off)
        XCTAssertEqual(capeEntry.2.state, .on)
        XCTAssertEqual(eyepatchEntry.2.state, .off)
        XCTAssertTrue(earsEntry.2.isEnabled)

        triggerMenuItem(earsEntry) { actions.count }
        triggerMenuItem(capeEntry) { actions.count }
        triggerMenuItem(eyepatchEntry) { actions.count }

        // Apply mutex transition and verify updated checkmarks.
        syncState.costumeState?.slots = controller.currentCostumeSlots.applying(slot: "headgear", target: "beast_ears")
        controller.updateSyncState(syncState)
        let updatedMenu = controller.buildContextMenu()
        XCTAssertEqual(findMenuItem(in: updatedMenu, id: "context.costume.slot.headgear.wizard_hat")?.2.state, .off)
        XCTAssertEqual(findMenuItem(in: updatedMenu, id: "context.costume.slot.headgear.beast_ears")?.2.state, .on)

        // 5 watch tiers (L0..L4) + section headers + 2 contextual fullscreen policy items (no duplicate L4).
        let screenSub = try XCTUnwrap(topLevel[2].submenu)
        let tierItems = screenSub.items.filter { ($0.identifier?.rawValue ?? "").hasPrefix("context.screenMode.L") }
        let fsItems = screenSub.items.filter { ($0.identifier?.rawValue ?? "").hasPrefix("context.screenMode.fs.") }
        XCTAssertEqual(tierItems.count, 5)
        XCTAssertEqual(tierItems.last?.identifier?.rawValue, "context.screenMode.L4")
        XCTAssertEqual(tierItems.last?.title, "L4 · 超级模式（极速连拍 · 全场景出声）")
        XCTAssertEqual(findMenuItem(in: screenSub, id: "context.screenMode.modeHeader")?.2.title, "看屏档位（五选一）")
        XCTAssertEqual(findMenuItem(in: screenSub, id: "context.screenMode.fsHeader")?.2.title, "全屏免打扰出声设置")
        XCTAssertNil(findMenuItem(in: screenSub, id: "context.screenMode.fs.allL4"))
        XCTAssertNil(findMenuItem(in: screenSub, id: "context.screenMode.fs.gameL2"))
        XCTAssertNil(findMenuItem(in: screenSub, id: "context.screenMode.fs.gameL3"))
        XCTAssertEqual(fsItems.count, 2)
        XCTAssertEqual(fsItems[0].identifier?.rawValue, "context.screenMode.fs.video")
        XCTAssertEqual(fsItems[0].title, "全屏看视频时允许出声")
        XCTAssertEqual(fsItems[0].state, .off)
        XCTAssertTrue(fsItems[0].isEnabled)
        XCTAssertEqual(fsItems[1].identifier?.rawValue, "context.screenMode.fs.game")
        XCTAssertEqual(fsItems[1].title, "全屏玩游戏时允许出声")
        XCTAssertEqual(fsItems[1].state, .off) // L2 uses gameL2 == silent_bubble
        XCTAssertTrue(fsItems[1].isEnabled)

        // Switching sync state to L4 checks contextual fs.video / fs.game as readonly .on and shows l4Hint.
        var l4State = syncState
        l4State.screenMode = ScreenWatchMode.L4.rawValue
        controller.updateSyncState(l4State)
        let l4Menu = controller.buildContextMenu()
        XCTAssertNil(findMenuItem(in: l4Menu, id: "context.screenMode.fs.allL4"))
        let l4Video = try XCTUnwrap(findMenuItem(in: l4Menu, id: "context.screenMode.fs.video")?.2)
        let l4Game = try XCTUnwrap(findMenuItem(in: l4Menu, id: "context.screenMode.fs.game")?.2)
        let l4Hint = try XCTUnwrap(findMenuItem(in: l4Menu, id: "context.screenMode.fs.l4Hint")?.2)
        XCTAssertEqual(l4Video.state, .on)
        XCTAssertFalse(l4Video.isEnabled)
        XCTAssertEqual(l4Game.state, .on)
        XCTAssertFalse(l4Game.isEnabled)
        XCTAssertEqual(l4Hint.state, .off)
        XCTAssertFalse(l4Hint.isEnabled)
        XCTAssertEqual(l4Hint.title, "L4 超级模式下所有场景（含视频/后台音）均强制出声")
        controller.updateSyncState(syncState)

        // 3 model profiles.
        let modelSub = try XCTUnwrap(topLevel[3].submenu)
        XCTAssertEqual(modelSub.items.count, 3)
        XCTAssertEqual(modelSub.items.first(where: { $0.state == .on })?.identifier?.rawValue, "context.model.gemini_flash")

        // Check top-level toggles and fire remaining actions.
        XCTAssertEqual(topLevel[1].state, .on) // silent_bubble
        XCTAssertEqual(topLevel[4].state, .on) // alwaysOnTop
        XCTAssertEqual(topLevel[5].state, .off) // resizeMode

        for id in [
            "context.costume.outfit.maid",
            StatusBarController.MenuItemID.contextFocusMute,
            "context.screenMode.L3",
            "context.screenMode.fs.video",
            "context.screenMode.fs.game",
            "context.screenMode.L4",
            "context.model.gemini_hydrogen",
            StatusBarController.MenuItemID.contextAlwaysOnTop,
            "context.resize.toggle",
            "context.resize.reset",
            "context.openStudio.browser",
            "context.openStudio.window",
            StatusBarController.MenuItemID.contextQuit,
        ] {
            let entry = try XCTUnwrap(findMenuItem(in: menu, id: id), "Missing menu item \(id)")
            triggerMenuItem(entry) { actions.count }
        }

        XCTAssertEqual(actions, [
            .setCostumeSlot(slot: "headgear", target: "beast_ears"),
            .setCostumeSlot(slot: "cape", target: "off"),
            .setCostumeSlot(slot: "eyepatch", target: "on"),
            .setCostume(outfit: "maid"),
            .toggleFocusMute,
            .setScreenMode(.L3),
            .setFullscreenPolicy(video: "allow_voice", gameL2: nil, gameL3: nil),
            .setFullscreenPolicy(video: nil, gameL2: "allow_voice", gameL3: nil),
            .setScreenMode(.L4),
            .setModelProfile(.geminiHydrogen),
            .toggleAlwaysOnTop,
            .toggleResizeMode,
            .resetDefaultSize,
            .openFullStudio(inWindow: false),
            .openFullStudio(inWindow: true),
            .quit,
        ])
    }

    func testWatchIndicatorFlashStateMachine() async {
        let defaultState = WatchIndicatorFlashState()
        XCTAssertEqual(defaultState.durationMs, 380)
        XCTAssertFalse(defaultState.isFlashing)
        XCTAssertEqual(defaultState.flashCount, 0)
        XCTAssertEqual(defaultState.flashAlpha, 0.90, accuracy: 1e-6)
        defaultState.screenMode = .L0
        XCTAssertEqual(defaultState.flashAlpha, 0.35, accuracy: 1e-6)

        var changes: [Bool] = []
        let fast = WatchIndicatorFlashState(durationMs: 25, screenMode: .L0) {
            // Captured lazily below.
        }
        fast.onChange = { [weak fast] in
            if let fast { changes.append(fast.isFlashing) }
        }
        fast.triggerFlash()
        XCTAssertTrue(fast.isFlashing)
        XCTAssertEqual(fast.flashCount, 1)
        XCTAssertEqual(fast.flashAlpha, 1.0, accuracy: 1e-6)

        try? await Task.sleep(nanoseconds: 80_000_000)
        XCTAssertFalse(fast.isFlashing)
        XCTAssertEqual(fast.flashCount, 1)
        XCTAssertEqual(fast.flashAlpha, 0.35, accuracy: 1e-6)
        XCTAssertEqual(changes, [true, false])
    }

    func testLaunchAtLoginStubStatesAndHints() throws {
        let stub = StubLaunchAtLoginService(status: .notRegistered, isInstalledInApplications: false)
        let controller = StatusBarController(config: makeTestConfig(), launchAtLoginService: stub)

        let menuBefore = controller.buildStatusMenu()
        let toggleBefore = try XCTUnwrap(findMenuItem(in: menuBefore, id: StatusBarController.MenuItemID.statusLaunchAtLogin))
        XCTAssertEqual(toggleBefore.2.state, .off)
        let hintBefore = try XCTUnwrap(findMenuItem(in: menuBefore, id: StatusBarController.MenuItemID.statusLaunchAtLoginHint))
        XCTAssertEqual(hintBefore.2.title, LaunchAtLoginStatus.moveToApplicationsHint)

        // Toggle via status menu: .notRegistered -> .enabled.
        var received: [PetMenuAction] = []
        controller.onAction = { received.append($0) }
        triggerMenuItem(toggleBefore) { received.count }
        XCTAssertEqual(stub.setCalls, [true])
        XCTAssertEqual(stub.currentStatus(), .enabled)
        XCTAssertEqual(received, [.toggleLaunchAtLogin])

        // .requiresApproval hint.
        let approvalStub = StubLaunchAtLoginService(status: .requiresApproval, isInstalledInApplications: true)
        let approvalController = StatusBarController(config: makeTestConfig(), launchAtLoginService: approvalStub)
        let approvalHint = try XCTUnwrap(findMenuItem(in: approvalController.buildStatusMenu(), id: StatusBarController.MenuItemID.statusLaunchAtLoginHint))
        XCTAssertEqual(approvalHint.2.title, LaunchAtLoginStatus.requiresApprovalHint)

        // .unavailable hint is non-crashing.
        let unavailStub = StubLaunchAtLoginService(status: .unavailable("当前环境不支持"), isInstalledInApplications: true)
        let unavailController = StatusBarController(config: makeTestConfig(), launchAtLoginService: unavailStub)
        let unavailHint = try XCTUnwrap(findMenuItem(in: unavailController.buildStatusMenu(), id: StatusBarController.MenuItemID.statusLaunchAtLoginHint))
        XCTAssertEqual(unavailHint.2.title, "当前环境不支持")

        // Throwing setEnabled records non-crashing hint.
        stub.setNextError(NSError(domain: "test", code: 1, userInfo: [NSLocalizedDescriptionKey: "denied"]))
        _ = controller.toggleLaunchAtLogin()
        let errHint = try XCTUnwrap(findMenuItem(in: controller.buildStatusMenu(), id: StatusBarController.MenuItemID.statusLaunchAtLoginHint))
        XCTAssertTrue(errHint.2.title.contains("denied"))
    }

    func testHealthBadgeAndStandaloneWindowReuse() throws {
        let badgeOnline = StatusBarController.formatHealthBadge(
            status: BackendHealthStatus(studio: .externalPreExisting, tts: .spawnedByPet(pid: 42204)),
            studioPort: 8791,
            ttsPort: 18762
        )
        XCTAssertEqual(badgeOnline, "Studio :8791 在线 · TTS :18762 托管中 (PID 42204)")

        let badgeOffline = StatusBarController.formatHealthBadge(
            status: BackendHealthStatus(studio: .offline, tts: .unknown),
            studioPort: 8790,
            ttsPort: 18761
        )
        XCTAssertEqual(badgeOffline, "Studio :8790 离线 · TTS :18761 检测中")

        let controller = StatusBarController(config: makeTestConfig(studioPort: 8791, ttsPort: 18762))
        controller.updateHealthStatus(BackendHealthStatus(studio: .externalPreExisting, tts: .externalPreExisting))
        let healthItem = try XCTUnwrap(findMenuItem(in: controller.buildStatusMenu(), id: StatusBarController.MenuItemID.statusHealth))
        XCTAssertFalse(healthItem.2.isEnabled)
        XCTAssertTrue(healthItem.2.title.contains("Studio :8791 在线"))
        XCTAssertTrue(healthItem.2.title.contains("TTS :18762 在线"))

        var createdCount = 0
        controller.standaloneWindowFactory = { _ in
            createdCount += 1
            return NSWindow(contentRect: NSRect(x: 0, y: 0, width: 800, height: 600), styleMask: [.titled, .closable], backing: .buffered, defer: false)
        }
        let w1 = controller.openStudioInStandaloneWindow(url: controller.config.studioPageURL)
        let w2 = controller.openStudioInStandaloneWindow(url: controller.config.studioPageURL)
        XCTAssertTrue(w1 === w2)
        XCTAssertEqual(createdCount, 1)

        // Status icons build cleanly for all tiers.
        for mode in ScreenWatchMode.allCases {
            let icon = controller.makeStatusIcon(mode: mode, isFlashing: mode == .L3, alpha: mode == .L0 ? 0.35 : 0.9)
            XCTAssertEqual(icon.size, NSSize(width: 22, height: 18))
            XCTAssertFalse(icon.isTemplate)
        }

        // Lowercase screenMode strings normalize defensively.
        let lowerController = StatusBarController(
            config: makeTestConfig(),
            initialSyncState: SharedSyncState(screenMode: "l3")
        )
        XCTAssertEqual(lowerController.currentScreenMode, .L3)
        XCTAssertEqual(lowerController.flashState.screenMode, .L3)
        lowerController.updateSyncState(SharedSyncState(screenMode: " l0 "))
        XCTAssertEqual(lowerController.currentScreenMode, .L0)
        XCTAssertEqual(lowerController.flashState.screenMode, .L0)
    }

    func testStatusMenuIncludesResetPositionAndSizeWhileContextMenuStaysEightItems() throws {
        let controller = StatusBarController(config: makeTestConfig())
        var actions: [PetMenuAction] = []
        controller.onAction = { actions.append($0) }

        // Context menu strictly keeps 8 non-separator top-level items.
        let contextMenu = controller.buildContextMenu()
        XCTAssertEqual(contextMenu.items.filter { !$0.isSeparatorItem }.count, 8)

        // Status bar menu includes "重置位置与默认大小" -> `.resetPositionAndSize`.
        let statusMenu = controller.buildStatusMenu()
        let resetEntry = try XCTUnwrap(
            findMenuItem(in: statusMenu, id: StatusBarController.MenuItemID.statusResetPositionAndSize)
        )
        XCTAssertEqual(resetEntry.2.title, "重置位置与默认大小")
        triggerMenuItem(resetEntry) { actions.count }
        XCTAssertEqual(actions, [.resetPositionAndSize])

        // Panel controller `resetPositionAndSize()` restores 420x630 and main-screen safe coordinates.
        let suite = "com.megumin.desktop-pet.reset.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suite)!
        defer { UserDefaults().removePersistentDomain(forName: suite) }
        let panelCtrl = PetPanelController(
            config: makeTestConfig(studioPort: 8791),
            scriptHandler: DummyScriptMessageHandler(),
            navigationDelegate: nil,
            uiDelegate: nil,
            userDefaults: defaults
        )
        defer { panelCtrl.shutdown() }
        let macbook = PetScreenMetrics(
            frame: CGRect(x: 0, y: 0, width: 1512, height: 982),
            visibleFrame: CGRect(x: 0, y: 84, width: 1512, height: 865),
            safeAreaTop: 32
        )
        panelCtrl.screensProvider = { [macbook] }
        panelCtrl.mainScreenProvider = { macbook }
        panelCtrl.applyFootAnchoredScale(0.3)
        XCTAssertLessThan(panelCtrl.characterSize.width, 200)

        panelCtrl.resetPositionAndSize()
        XCTAssertEqual(panelCtrl.characterSize, PetConstants.defaultCharacterSize)
        XCTAssertEqual(panelCtrl.currentLayout.characterScreenRect.minY, macbook.visibleFrame.minY + 24.0, accuracy: 1e-3)
    }
}

// MARK: - T10-04 Integrated: MenuStatusBarAndRegionCaptureTests

@MainActor
final class MenuStatusBarAndRegionCaptureTests: XCTestCase {
    func testIntegratedRegionCaptureBridgeAndStatusFlashFlow() async throws {
        let config = makeTestConfig(studioPort: 8791)
        var emittedScripts: [String] = []
        let bridge = PetWebBridge(config: config, jsEvaluator: { emittedScripts.append($0) })
        let statusBar = StatusBarController(config: config, flashDurationMs: 40)

        let synthetic = makeSyntheticCGImage(width: 160, height: 120)
        let encoded = try XCTUnwrap(RegionCaptureOverlayController.encodeJPEGInMemory(synthetic))
        let expectedB64 = encoded.data.base64EncodedString()
        let beforePasteboard = NSPasteboard.general.changeCount

        let captureDone = expectation(description: "region capture dispatched to web bridge")
        let overlay = RegionCaptureOverlayController { _, _, _ in
            .captured(RegionCaptureImage(
                mimeType: "image/jpeg",
                dataB64: expectedB64,
                width: encoded.width,
                height: encoded.height
            ))
        }
        overlay.overlayDismissDelayNanoseconds = 0
        overlay.onCaptureSampleTriggered = {
            statusBar.flashWatchIndicator()
        }

        bridge.onRequestRegionCapture = {
            overlay.completeSelection(
                inScreenPoints: CGRect(x: 20, y: 20, width: 160, height: 120),
                screenFrame: CGRect(x: 0, y: 0, width: 1440, height: 900),
                backingScaleFactor: 1.0,
                displayID: 1
            ) { result in
                if case .captured(let image) = result {
                    bridge.sendRegionCaptureCompleted(
                        mimeType: image.mimeType,
                        dataB64: image.dataB64,
                        width: image.width,
                        height: image.height
                    )
                }
                captureDone.fulfill()
            }
        }

        bridge.handleMessageBody(["type": "requestRegionCapture", "clientId": "pet-main"])
        await fulfillment(of: [captureDone], timeout: 2.0)

        XCTAssertEqual(statusBar.flashState.flashCount, 1)
        XCTAssertEqual(emittedScripts.count, 1)
        let detail = try extractDetailJSON(from: emittedScripts[0])
        XCTAssertEqual(detail["type"] as? String, "regionCaptureCompleted")
        XCTAssertEqual(detail["mimeType"] as? String, "image/jpeg")
        XCTAssertEqual(detail["dataB64"] as? String, expectedB64)
        XCTAssertEqual(detail["width"] as? Int, 160)
        XCTAssertEqual(detail["height"] as? Int, 120)
        XCTAssertEqual(NSPasteboard.general.changeCount, beforePasteboard)
    }

    func testIntegratedMenuActionDispatchesToBridge() throws {
        var scripts: [String] = []
        let bridge = PetWebBridge(config: makeTestConfig(), jsEvaluator: { scripts.append($0) })
        let statusBar = StatusBarController(
            config: makeTestConfig(),
            initialSyncState: SharedSyncState(
                costumeState: CostumeState(outfit: "standard"),
                screenMode: "L2",
                globalMuted: false,
                petFocusMode: "normal"
            )
        )

        statusBar.onAction = { action in
            switch action {
            case .setCostume(let outfit):
                bridge.applyCostume(outfit: outfit)
            case .setCostumeSlot(let slot, let target):
                bridge.applyCostumeSlot(slot: slot, target: target)
            case .toggleFocusMute:
                bridge.applyFocusMute(focusMode: .silentBubble, globalMuted: true)
            case .setScreenMode(let mode):
                bridge.applyScreenMode(mode)
            case .setModelProfile(let profile):
                bridge.applyModel(profile)
            case .toggleResizeMode:
                bridge.sendSetResizeMode(active: true)
            default:
                break
            }
        }

        let menu = statusBar.buildContextMenu()
        for id in [
            "context.costume.outfit.winter_outfit",
            "context.costume.slot.headgear.wizard_hat",
            StatusBarController.MenuItemID.contextFocusMute,
            "context.screenMode.L1",
            "context.model.deepseek",
            "context.resize.toggle",
        ] {
            let entry = try XCTUnwrap(findMenuItem(in: menu, id: id))
            triggerMenuItem(entry) { scripts.count }
        }

        XCTAssertEqual(scripts.count, 6)
        XCTAssertGreaterThanOrEqual(scripts.count, 6)
        guard scripts.count >= 6 else { return }
        let focusDetail = try extractDetailJSON(from: scripts[2])
        let focusPayload = try XCTUnwrap(focusDetail["payload"] as? [String: Any])
        XCTAssertEqual(focusPayload["globalMuted"] as? Bool, true)
        XCTAssertEqual(focusPayload["global_muted"] as? Bool, true)

        let resizeDetail = try extractDetailJSON(from: scripts[5])
        XCTAssertEqual(resizeDetail["type"] as? String, "setResizeMode")
        XCTAssertEqual(resizeDetail["active"] as? Bool, true)
        XCTAssertEqual(resizeDetail["visible"] as? Bool, true)
    }

    func testAC06L4SuperModePerClickConfirmationMagentaDotAndCancelPreservesMode() async throws {
        // 1. Bright magenta dot color for `.L4`
        let l4Color = try XCTUnwrap(StatusBarController.dotColor(for: .L4).usingColorSpace(.sRGB))
        XCTAssertEqual(l4Color.redComponent, 0.68, accuracy: 1e-3)
        XCTAssertEqual(l4Color.greenComponent, 0.20, accuracy: 1e-3)
        XCTAssertEqual(l4Color.blueComponent, 0.96, accuracy: 1e-3)
        XCTAssertEqual(l4Color.alphaComponent, 1.0, accuracy: 1e-3)

        // 2. Both context menu & status bar menu expose all 5 tiers including `.L4`.
        let config = makeTestConfig(studioPort: 8791)
        var scripts: [String] = []
        let bridge = PetWebBridge(config: config, jsEvaluator: { scripts.append($0) })
        bridge.handleMessageBody(["type": "petReady", "clientId": "pet-main", "outfit": "standard"])

        let statusBar = StatusBarController(
            config: config,
            initialSyncState: SharedSyncState(screenMode: "L2")
        )
        let captureStub = StubMenuCaptureProvider(permitted: true)
        let perception = ScreenPerceptionEngine(
            config: config,
            contextProvider: StubMenuContextProvider(),
            captureProvider: captureStub,
            initialMode: .L2
        )
        let delegate = PetAppDelegate(config: config)
        delegate.attachRuntimeForTesting(
            bridge: bridge,
            panelController: nil,
            statusBar: statusBar,
            perception: perception
        )

        var confirmResults = [false, true, false, true, true]
        var confirmCalls = 0
        delegate.superModeConfirmationHandler = {
            confirmCalls += 1
            return confirmResults.isEmpty ? false : confirmResults.removeFirst()
        }

        // Click 1: context menu L4 -> user cancels -> mode remains L2, zero bridge dispatch.
        let ctxMenu1 = statusBar.buildContextMenu()
        let ctxL4 = try XCTUnwrap(findMenuItem(in: ctxMenu1, id: "context.screenMode.L4"))
        XCTAssertEqual(ctxL4.2.title, "L4 · 超级模式（极速连拍 · 全场景出声）")
        triggerMenuItem(ctxL4) { confirmCalls }
        XCTAssertEqual(confirmCalls, 1)
        XCTAssertTrue(scripts.isEmpty, "Cancelling L4 confirmation must not notify WebView")
        XCTAssertEqual(statusBar.currentScreenMode, .L2)
        try? await Task.sleep(for: .milliseconds(40))
        let modeAfterCancel = await perception.screenMode
        XCTAssertEqual(modeAfterCancel, .L2)

        // Click 2: status bar menu L4 -> user confirms -> dispatches L4 to WebView & perception.
        let statusMenu1 = statusBar.buildStatusMenu()
        let statusL4 = try XCTUnwrap(findMenuItem(in: statusMenu1, id: "status.screenMode.L4"))
        XCTAssertEqual(statusL4.2.title, "L4 · 超级模式（极速连拍 · 全场景出声）")
        let statusTierCount = try XCTUnwrap(
            findMenuItem(in: statusMenu1, id: StatusBarController.MenuItemID.statusScreenMode)?.2.submenu
        ).items.filter { ($0.identifier?.rawValue ?? "").hasPrefix("status.screenMode.L") }.count
        XCTAssertEqual(statusTierCount, 5)

        triggerMenuItem(statusL4) { confirmCalls }
        XCTAssertEqual(confirmCalls, 2)
        XCTAssertEqual(statusBar.currentScreenMode, .L4) // optimistic update
        try? await Task.sleep(for: .milliseconds(50))
        await delegate.drainPendingPerceptionSync()
        XCTAssertEqual(scripts.count, 1)
        guard scripts.count >= 1 else { return }
        let detail1 = try extractDetailJSON(from: scripts[0])
        XCTAssertEqual(detail1["action"] as? String, "setScreenMode")
        XCTAssertEqual((detail1["payload"] as? [String: Any])?["screenMode"] as? String, "L4")
        let modeAfterConfirm = await perception.screenMode
        XCTAssertEqual(modeAfterConfirm, .L4)
        XCTAssertEqual(statusBar.flashState.flashAlpha, 0.90, accuracy: 1e-6)

        // Switch L4 -> L2 (must NOT trigger L4 confirmation).
        let ctxL2 = try XCTUnwrap(findMenuItem(in: statusBar.buildContextMenu(), id: "context.screenMode.L2"))
        triggerMenuItem(ctxL2) { statusBar.currentScreenMode == .L2 ? 1 : 0 }
        XCTAssertEqual(confirmCalls, 2)
        try? await Task.sleep(for: .milliseconds(50))
        await delegate.drainPendingPerceptionSync()
        let modeBackToL2 = await perception.screenMode
        XCTAssertEqual(modeBackToL2, .L2)

        // Click 3 (after L4 -> L2 -> L4): MUST invoke confirmation again; cancel keeps L2.
        let ctxL4Again = try XCTUnwrap(findMenuItem(in: statusBar.buildContextMenu(), id: "context.screenMode.L4"))
        triggerMenuItem(ctxL4Again) { confirmCalls }
        XCTAssertEqual(confirmCalls, 3)
        XCTAssertEqual(scripts.count, 2) // only L4 and L2 dispatched so far
        try? await Task.sleep(for: .milliseconds(40))
        let modeStillL2 = await perception.screenMode
        XCTAssertEqual(modeStillL2, .L2)

        // Click 4: status menu L4 confirm -> enters L4 again.
        let statusL4Again = try XCTUnwrap(findMenuItem(in: statusBar.buildStatusMenu(), id: "status.screenMode.L4"))
        triggerMenuItem(statusL4Again) { confirmCalls }
        XCTAssertEqual(confirmCalls, 4)
        try? await Task.sleep(for: .milliseconds(50))
        await delegate.drainPendingPerceptionSync()
        XCTAssertEqual(scripts.count, 3)
        guard scripts.count >= 3 else { return }
        let detail3 = try extractDetailJSON(from: scripts[2])
        XCTAssertEqual((detail3["payload"] as? [String: Any])?["screenMode"] as? String, "L4")

        // Click 5: clicking L4 while ALREADY in L4 skips modal alert and nudges super mode instead (Task 14 R07).
        var repeatActionCount = 0
        let origAction = statusBar.onAction
        statusBar.onAction = { action in
            repeatActionCount += 1
            origAction?(action)
        }
        defer { statusBar.onAction = origAction }
        let ctxL4Repeat = try XCTUnwrap(findMenuItem(in: statusBar.buildContextMenu(), id: "context.screenMode.L4"))
        triggerMenuItem(ctxL4Repeat) { repeatActionCount }
        XCTAssertEqual(repeatActionCount, 1)
        XCTAssertEqual(confirmCalls, 4)
        try? await Task.sleep(for: .milliseconds(50))
        let nudgeReason = await perception.superModeLastChainReason
        XCTAssertEqual(nudgeReason, "l4_nudge")
    }

    func testTask13L4AndFocusMuteBidirectionalInterlock() async throws {
        let config = makeTestConfig(studioPort: 8791)
        var scripts: [String] = []
        let bridge = PetWebBridge(config: config, jsEvaluator: { scripts.append($0) })
        bridge.handleMessageBody(["type": "petReady", "clientId": "pet-main", "outfit": "standard"])

        let http = RecordingSyncHTTPClient()
        let supervisor = BackendSupervisor(config: config, httpClient: http)
        let statusBar = StatusBarController(
            config: config,
            initialSyncState: SharedSyncState(
                screenMode: "L2",
                globalMuted: true,
                petFocusMode: PetFocusMode.silentBubble.rawValue
            )
        )
        let captureStub = StubMenuCaptureProvider(permitted: true)
        let perception = ScreenPerceptionEngine(
            config: config,
            contextProvider: StubMenuContextProvider(),
            captureProvider: captureStub,
            initialMode: .L2
        )
        let delegate = PetAppDelegate(config: config)
        delegate.attachRuntimeForTesting(
            bridge: bridge,
            panelController: nil,
            statusBar: statusBar,
            supervisor: supervisor,
            perception: perception
        )

        var confirmCount = 0
        delegate.superModeConfirmationHandler = {
            confirmCount += 1
            return true
        }

        // 1. Entering L4 while focus-muted via unique context.screenMode.L4 clears mute, syncs UI/bridge/backend, and acquires pet-main lease.
        XCTAssertTrue(statusBar.isFocusMuted)
        let menuMuted = statusBar.buildContextMenu()
        XCTAssertNil(findMenuItem(in: menuMuted, id: "context.screenMode.fs.allL4"))
        let l4Item = try XCTUnwrap(findMenuItem(in: menuMuted, id: "context.screenMode.L4"))
        XCTAssertEqual(l4Item.2.title, "L4 · 超级模式（极速连拍 · 全场景出声）")
        XCTAssertEqual(l4Item.2.state, .off)

        triggerMenuItem(l4Item) { confirmCount }
        XCTAssertFalse(statusBar.isFocusMuted, "Activating L4 must clear focus mute automatically")
        XCTAssertEqual(statusBar.currentScreenMode, .L4)
        XCTAssertEqual(statusBar.syncState.petFocusMode, PetFocusMode.normal.rawValue)
        XCTAssertEqual(statusBar.syncState.globalMuted, false)

        try? await Task.sleep(for: .milliseconds(60))
        await delegate.drainPendingPerceptionSync()
        XCTAssertGreaterThanOrEqual(scripts.count, 2)
        guard scripts.count >= 2 else { return }
        let modeDetail = try extractDetailJSON(from: scripts[0])
        XCTAssertEqual(modeDetail["action"] as? String, "setScreenMode")
        XCTAssertEqual((modeDetail["payload"] as? [String: Any])?["screenMode"] as? String, "L4")
        let unmuteDetail = try extractDetailJSON(from: scripts[1])
        XCTAssertEqual(unmuteDetail["action"] as? String, "setFocusMute")
        XCTAssertEqual((unmuteDetail["payload"] as? [String: Any])?["focusMode"] as? String, "normal")
        XCTAssertEqual((unmuteDetail["payload"] as? [String: Any])?["globalMuted"] as? Bool, false)

        let modeNowL4 = await perception.screenMode
        XCTAssertEqual(modeNowL4, .L4)
        let syncPostsAfterL4 = http.posts.filter { $0.path == "/api/sync/state" }
        XCTAssertGreaterThanOrEqual(syncPostsAfterL4.count, 1)
        if let lastData = syncPostsAfterL4.last?.body,
           let json = try JSONSerialization.jsonObject(with: lastData) as? [String: Any]
        {
            XCTAssertEqual(json["screen_mode"] as? String, "L4")
            XCTAssertEqual(json["pet_focus_mode"] as? String, "normal")
            XCTAssertEqual(json["global_muted"] as? Bool, false)
        }
        let leasePostsAfterL4 = http.posts.filter { $0.path == "/api/sync/lease" }
        XCTAssertEqual(leasePostsAfterL4.count, 1)
        let leaseJSON = try XCTUnwrap(JSONSerialization.jsonObject(with: XCTUnwrap(leasePostsAfterL4.first?.body)) as? [String: Any])
        XCTAssertEqual(leaseJSON["client_id"] as? String, "pet-main")
        XCTAssertEqual(leaseJSON["client_kind"] as? String, "pet")
        XCTAssertEqual(leaseJSON["action"] as? String, "acquire")
        XCTAssertEqual(leaseJSON["reason"] as? String, "enter_l4")

        // 2. Clicking focus-mute while in L4 smoothly downgrades screenMode back to L2 and syncs UI/perception/backend.
        let menuInL4 = statusBar.buildContextMenu()
        XCTAssertEqual(findMenuItem(in: menuInL4, id: "context.screenMode.L4")?.2.state, .on)
        XCTAssertEqual(findMenuItem(in: menuInL4, id: "context.screenMode.fs.video")?.2.state, .on)
        XCTAssertEqual(findMenuItem(in: menuInL4, id: "context.screenMode.fs.video")?.2.isEnabled, false)
        let muteItem = try XCTUnwrap(findMenuItem(in: menuInL4, id: StatusBarController.MenuItemID.contextFocusMute))
        let scriptsBeforeMute = scripts.count
        triggerMenuItem(muteItem) { scripts.count }

        XCTAssertTrue(statusBar.isFocusMuted)
        XCTAssertEqual(statusBar.currentScreenMode, .L2, "Enabling focus mute during L4 must downgrade screen mode to L2")
        XCTAssertGreaterThanOrEqual(scripts.count, scriptsBeforeMute + 2)
        guard scripts.count >= scriptsBeforeMute + 2 else { return }
        let muteDetail = try extractDetailJSON(from: scripts[scriptsBeforeMute])
        XCTAssertEqual(muteDetail["action"] as? String, "setFocusMute")
        XCTAssertEqual((muteDetail["payload"] as? [String: Any])?["focusMode"] as? String, "silent_bubble")
        XCTAssertEqual((muteDetail["payload"] as? [String: Any])?["globalMuted"] as? Bool, true)
        let downgradeDetail = try extractDetailJSON(from: scripts[scriptsBeforeMute + 1])
        XCTAssertEqual(downgradeDetail["action"] as? String, "setScreenMode")
        XCTAssertEqual((downgradeDetail["payload"] as? [String: Any])?["screenMode"] as? String, "L2")

        try? await Task.sleep(for: .milliseconds(50))
        await delegate.drainPendingPerceptionSync()
        let modeDowngraded = await perception.screenMode
        XCTAssertEqual(modeDowngraded, .L2)
        let syncPostsAfterMute = http.posts.filter { $0.path == "/api/sync/state" }
        XCTAssertGreaterThanOrEqual(syncPostsAfterMute.count, 2)
        if let lastData = syncPostsAfterMute.last?.body,
           let json = try JSONSerialization.jsonObject(with: lastData) as? [String: Any]
        {
            XCTAssertEqual(json["screen_mode"] as? String, "L2")
            XCTAssertEqual(json["pet_focus_mode"] as? String, "silent_bubble")
            XCTAssertEqual(json["global_muted"] as? Bool, true)
        }

        // 3. Cancelling L4 confirmation preserves muted L2 state unchanged.
        let scriptsBeforeCancel = scripts.count
        let retryL4 = try XCTUnwrap(findMenuItem(in: statusBar.buildContextMenu(), id: "context.screenMode.L4"))
        var cancelledTriggered = false
        delegate.superModeConfirmationHandler = {
            cancelledTriggered = true
            return false
        }
        triggerMenuItem(retryL4) { cancelledTriggered ? 1 : 0 }
        XCTAssertTrue(cancelledTriggered)
        XCTAssertEqual(scripts.count, scriptsBeforeCancel)
        XCTAssertTrue(statusBar.isFocusMuted)
        XCTAssertEqual(statusBar.currentScreenMode, .L2)
    }

    func testTask14SingleL4MenuMatrixAndDegradedAlertItem() throws {
        let policy = FullscreenVoicePolicy(
            video: VoicePolicy.allowVoice.rawValue,
            gameL2: VoicePolicy.silentBubble.rawValue,
            gameL3: VoicePolicy.allowVoice.rawValue
        )
        let controller = StatusBarController(
            config: makeTestConfig(studioPort: 8791),
            initialSyncState: SharedSyncState(screenMode: "L2", fullscreenVoicePolicy: policy)
        )
        var emittedActions: [PetMenuAction] = []
        controller.onAction = { emittedActions.append($0) }

        for mode in ScreenWatchMode.allCases {
            for degraded in [false, true] {
                controller.updateSyncState(SharedSyncState(screenMode: mode.rawValue, fullscreenVoicePolicy: policy))
                controller.updateCaptureDegraded(degraded)

                let ctxMenu = controller.buildContextMenu()
                XCTAssertEqual(ctxMenu.items.filter { !$0.isSeparatorItem }.count, 8)
                let statusMenu = controller.buildStatusMenu()

                let expectAlert = degraded && mode != .L0
                if expectAlert {
                    let topStatusAlert = try XCTUnwrap(statusMenu.items.first)
                    XCTAssertEqual(topStatusAlert.identifier?.rawValue, StatusBarController.MenuItemID.statusOpenScreenCaptureSettings)
                    XCTAssertEqual(topStatusAlert.title, "⚠️ 录屏权限未生效（点击打开系统设置重开开关）")
                    XCTAssertTrue(topStatusAlert.isEnabled)
                } else {
                    XCTAssertNil(findMenuItem(in: statusMenu, id: StatusBarController.MenuItemID.statusOpenScreenCaptureSettings))
                }

                for (menu, prefix) in [(ctxMenu, StatusBarController.MenuItemID.contextScreenMode), (statusMenu, StatusBarController.MenuItemID.statusScreenMode)] {
                    let sub = try XCTUnwrap(findMenuItem(in: menu, id: prefix)?.2.submenu)
                    XCTAssertNil(findMenuItem(in: sub, id: "\(prefix).fs.allL4"))
                    XCTAssertNil(findMenuItem(in: sub, id: "\(prefix).fs.gameL2"))
                    XCTAssertNil(findMenuItem(in: sub, id: "\(prefix).fs.gameL3"))

                    if expectAlert {
                        XCTAssertEqual(sub.items.first?.identifier?.rawValue, "\(prefix).openScreenCaptureSettings")
                    } else {
                        XCTAssertNil(findMenuItem(in: sub, id: "\(prefix).openScreenCaptureSettings"))
                    }

                    XCTAssertEqual(findMenuItem(in: sub, id: "\(prefix).modeHeader")?.2.title, "看屏档位（五选一）")
                    XCTAssertEqual(findMenuItem(in: sub, id: "\(prefix).fsHeader")?.2.title, "全屏免打扰出声设置")

                    let tierItems = sub.items.filter { ($0.identifier?.rawValue ?? "").hasPrefix("\(prefix).L") }
                    XCTAssertEqual(tierItems.count, 5)
                    let checkedTiers = tierItems.filter { $0.state == .on }
                    XCTAssertEqual(checkedTiers.count, 1)
                    XCTAssertEqual(checkedTiers.first?.identifier?.rawValue, "\(prefix).\(mode.rawValue)")

                    // Strictly only the 5 enabled tier items carry L0..L4 prefixes (no L2/L3/L4 duplicate toggles).
                    let prefixedActionItems = sub.items.filter {
                        $0.isEnabled && $0.title.range(of: "^L[0-4]\\b", options: .regularExpression) != nil
                    }
                    XCTAssertEqual(prefixedActionItems.count, 5)

                    let video = try XCTUnwrap(findMenuItem(in: sub, id: "\(prefix).fs.video")?.2)
                    let game = try XCTUnwrap(findMenuItem(in: sub, id: "\(prefix).fs.game")?.2)
                    XCTAssertEqual(video.title, "全屏看视频时允许出声")
                    XCTAssertEqual(game.title, "全屏玩游戏时允许出声")

                    switch mode {
                    case .L0:
                        XCTAssertEqual(video.state, .off); XCTAssertFalse(video.isEnabled)
                        XCTAssertEqual(game.state, .off); XCTAssertFalse(game.isEnabled)
                    case .L1:
                        XCTAssertEqual(video.state, .on); XCTAssertTrue(video.isEnabled)
                        XCTAssertEqual(game.state, .off); XCTAssertFalse(game.isEnabled)
                    case .L2:
                        XCTAssertEqual(video.state, .on); XCTAssertTrue(video.isEnabled)
                        XCTAssertEqual(game.state, .off); XCTAssertTrue(game.isEnabled)
                    case .L3:
                        XCTAssertEqual(video.state, .on); XCTAssertTrue(video.isEnabled)
                        XCTAssertEqual(game.state, .on); XCTAssertTrue(game.isEnabled)
                    case .L4:
                        XCTAssertEqual(video.state, .on); XCTAssertFalse(video.isEnabled)
                        XCTAssertEqual(game.state, .on); XCTAssertFalse(game.isEnabled)
                    }

                    let hint = findMenuItem(in: sub, id: "\(prefix).fs.l4Hint")?.2
                    if mode == .L4 {
                        XCTAssertNotNil(hint)
                        XCTAssertEqual(hint?.state, .off)
                        XCTAssertEqual(hint?.isEnabled, false)
                    } else {
                        XCTAssertNil(hint)
                    }
                }
            }
        }

        // Verify L3 fs.game toggles gameL3 and L2 fs.game toggles gameL2.
        emittedActions.removeAll()
        controller.updateSyncState(SharedSyncState(screenMode: "L3", fullscreenVoicePolicy: policy))
        let l3Game = try XCTUnwrap(findMenuItem(in: controller.buildStatusMenu(), id: "status.screenMode.fs.game"))
        triggerMenuItem(l3Game) { emittedActions.count }
        XCTAssertEqual(emittedActions.last, .setFullscreenPolicy(video: nil, gameL2: nil, gameL3: "silent_bubble"))

        controller.updateSyncState(SharedSyncState(screenMode: "L2", fullscreenVoicePolicy: policy))
        let l2Game = try XCTUnwrap(findMenuItem(in: controller.buildContextMenu(), id: "context.screenMode.fs.game"))
        triggerMenuItem(l2Game) { emittedActions.count }
        XCTAssertEqual(emittedActions.last, .setFullscreenPolicy(video: nil, gameL2: "allow_voice", gameL3: nil))

        // Verify openScreenCaptureSettings delegates URL to PetAppDelegate.externalURLOpener.
        var openedURLs: [URL] = []
        let delegate = PetAppDelegate(config: makeTestConfig(studioPort: 8791))
        delegate.externalURLOpener = { openedURLs.append($0) }
        delegate.attachRuntimeForTesting(bridge: nil, panelController: nil, statusBar: controller)
        controller.updateCaptureDegraded(true)
        let alertEntry = try XCTUnwrap(findMenuItem(in: controller.buildStatusMenu(), id: "status.openScreenCaptureSettings"))
        triggerMenuItem(alertEntry) { openedURLs.count }
        XCTAssertEqual(openedURLs.map(\.absoluteString), [PetConstants.screenCaptureSettingsURLString])
    }

    func testTask14PermissionDeniedAlertBubbleFocusRestoreAndWindowCloseCleanup() async throws {
        let config = makeTestConfig(studioPort: 8791)
        var scripts: [String] = []
        let bridge = PetWebBridge(config: config, jsEvaluator: { scripts.append($0) })
        bridge.handleMessageBody(["type": "petReady", "clientId": "pet-main", "outfit": "standard"])
        let http = RecordingSyncHTTPClient()
        let supervisor = BackendSupervisor(config: config, httpClient: http)
        let statusBar = StatusBarController(config: config, initialSyncState: SharedSyncState(screenMode: "L2"))
        // Simulate CGPreflight=true false positive with SCShareableContent -3801 (probeResult: false).
        let captureStub = StubMenuCaptureProvider(permitted: true, probeResult: false)
        let perception = ScreenPerceptionEngine(
            config: config,
            httpClient: http,
            contextProvider: StubMenuContextProvider(),
            captureProvider: captureStub,
            initialMode: .L2
        )
        let delegate = PetAppDelegate(config: config)
        delegate.superModeConfirmationHandler = { true }
        delegate.attachRuntimeForTesting(
            bridge: bridge,
            panelController: nil,
            statusBar: statusBar,
            supervisor: supervisor,
            perception: perception
        )

        delegate.handleMenuAction(.setScreenMode(.L4))
        try? await Task.sleep(for: .milliseconds(60))
        await delegate.drainPendingPerceptionSync()

        XCTAssertTrue(statusBar.isCaptureDegraded)
        XCTAssertEqual(scripts.count, 2)
        let applyDetail = try extractDetailJSON(from: scripts[0])
        XCTAssertEqual(applyDetail["action"] as? String, "setScreenMode")
        let applyPayload = try XCTUnwrap(applyDetail["payload"] as? [String: Any])
        XCTAssertEqual(applyPayload["screenMode"] as? String, "L4")
        XCTAssertEqual(applyPayload["forceWarn"] as? Bool, false)
        XCTAssertEqual(applyPayload["silent"] as? Bool, true)
        XCTAssertEqual(applyPayload["permissionDenied"] as? Bool, true)

        let alertDetail = try extractDetailJSON(from: scripts[1])
        XCTAssertEqual(alertDetail["type"] as? String, "screenPermissionAlert")
        XCTAssertEqual(alertDetail["mode"] as? String, "L4")
        XCTAssertEqual(alertDetail["message"] as? String, PetConstants.screenPermissionAlertMessage)

        // Mid-run degraded transition notifies alert when active mode != L0, and stays silent in L0.
        delegate.handleCaptureDegradedChanged(false)
        XCTAssertFalse(statusBar.isCaptureDegraded)
        let beforeL0Degrade = scripts.count
        statusBar.updateSyncState(SharedSyncState(screenMode: "L0"))
        delegate.handleCaptureDegradedChanged(true)
        XCTAssertTrue(statusBar.isCaptureDegraded)
        XCTAssertEqual(scripts.count, beforeL0Degrade)

        // Focus restore helper restores external apps only.
        var restoreCount = 0
        let confirmedExt = PetAppDelegate.runWithExternalFocusRestore(
            frontmostBundleId: { "com.apple.Safari" },
            restoreFocus: { restoreCount += 1 },
            body: { true }
        )
        XCTAssertTrue(confirmedExt)
        XCTAssertEqual(restoreCount, 1)

        _ = PetAppDelegate.runWithExternalFocusRestore(
            frontmostBundleId: { PetConstants.bundleIdentifier },
            restoreFocus: { restoreCount += 1 },
            body: { false }
        )
        XCTAssertEqual(restoreCount, 1)

        // Standalone window close clears contentView.
        statusBar.standaloneWindowFactory = { _ in
            let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 640, height: 480), styleMask: [.titled, .closable], backing: .buffered, defer: false)
            w.contentView = NSView(frame: NSRect(x: 0, y: 0, width: 640, height: 480))
            return w
        }
        let win = statusBar.openStudioInStandaloneWindow(url: config.studioPageURL)
        XCTAssertNotNil(win.contentView)
        statusBar.windowWillClose(Notification(name: NSWindow.willCloseNotification, object: win))
        XCTAssertNil(win.contentView)
    }

    func testTask14OptimisticSyncStateNonStickyQueueAndNavReset() async throws {
        let config = makeTestConfig(studioPort: 8791)
        let bridge = PetWebBridge(config: config, jsEvaluator: { _ in })
        bridge.handleMessageBody(["type": "petReady", "clientId": "pet-main", "outfit": "standard"])
        let http = RecordingSyncHTTPClient()
        let supervisor = BackendSupervisor(config: config, httpClient: http)
        let statusBar = StatusBarController(
            config: config,
            initialSyncState: SharedSyncState(
                costumeState: CostumeState(outfit: "standard", slots: CostumeSlots()),
                modelProfile: "deepseek",
                screenMode: "L2",
                globalMuted: false,
                petFocusMode: "normal",
                fullscreenVoicePolicy: FullscreenVoicePolicy()
            )
        )
        let perception = ScreenPerceptionEngine(
            config: config,
            httpClient: http,
            contextProvider: StubMenuContextProvider(),
            captureProvider: StubMenuCaptureProvider(permitted: true),
            initialMode: .L2
        )
        let delegate = PetAppDelegate(config: config)
        delegate.attachRuntimeForTesting(
            bridge: bridge,
            panelController: nil,
            statusBar: statusBar,
            supervisor: supervisor,
            perception: perception
        )

        // Optimistic updates on every menu action.
        delegate.handleMenuAction(.setCostume(outfit: "maid"))
        XCTAssertEqual(statusBar.currentOutfit, "maid")
        delegate.handleMenuAction(.setCostume(outfit: "standard"))
        delegate.handleMenuAction(.setCostumeSlot(slot: "headgear", target: "wizard_hat"))
        XCTAssertEqual(statusBar.currentCostumeSlots.headgear, "wizard_hat")
        delegate.handleMenuAction(.setModelProfile(.geminiHydrogen))
        XCTAssertEqual(statusBar.currentModelProfile, .geminiHydrogen)
        delegate.handleMenuAction(.setFullscreenPolicy(video: "allow_voice", gameL2: nil, gameL3: nil))
        XCTAssertEqual(statusBar.currentFullscreenPolicy.video, "allow_voice")
        delegate.handleMenuAction(.setScreenMode(.L3))
        XCTAssertEqual(statusBar.currentScreenMode, .L3)

        try? await Task.sleep(for: .milliseconds(50))
        await delegate.drainPendingPerceptionSync()
        let modeAfterL3 = await perception.screenMode
        XCTAssertEqual(modeAfterL3, .L3)

        // Non-sticky enqueuePerceptionSync: direct mode change to L1 must NOT be reverted by a subsequent policy-only sync.
        await perception.setScreenMode(.L1)
        delegate.enqueuePerceptionSync(mode: nil, policy: FullscreenVoicePolicy(video: "silent_bubble", gameL2: "allow_voice", gameL3: "silent_bubble"))
        await delegate.drainPendingPerceptionSync()
        let modeAfterPolicyOnly = await perception.screenMode
        XCTAssertEqual(modeAfterPolicyOnly, .L1)
        let policyAfter = await perception.fullscreenVoicePolicy
        XCTAssertEqual(policyAfter.gameL2, "allow_voice")

        // Provisional navigation resets PetBusyState on both supervisor and perception.
        await supervisor.postActivity(userTyping: true, audioPlaying: true)
        await perception.updateBusyState(PetBusyState(isSpeaking: true, isUserTyping: true))
        bridge.webView(WKWebView(frame: .zero), didStartProvisionalNavigation: nil)
        try? await Task.sleep(for: .milliseconds(40))
        let supBusy = await supervisor.busyState
        let percBusy = await perception.busyState
        XCTAssertFalse(supBusy.isSpeaking)
        XCTAssertFalse(supBusy.isUserTyping)
        XCTAssertFalse(percBusy.isSpeaking)
        XCTAssertFalse(percBusy.isUserTyping)
    }
}
