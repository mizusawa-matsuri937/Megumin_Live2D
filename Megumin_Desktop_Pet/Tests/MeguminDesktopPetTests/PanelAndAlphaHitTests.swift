import AppKit
import CoreGraphics
import Foundation
import WebKit
import XCTest
@testable import MeguminDesktopPet

@MainActor
private final class DummyScriptMessageHandler: NSObject, WKScriptMessageHandler {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {}
}

private func makeMaskBytes(cols: Int = 96, rows: Int = 144, setPixels: [(Int, Int)]) -> [UInt8] {
    var bytes = [UInt8](repeating: 0, count: (cols * rows + 7) / 8)
    for (x, y) in setPixels where x >= 0 && x < cols && y >= 0 && y < rows {
        let idx = y * cols + x
        bytes[idx >> 3] |= UInt8(1 << (idx & 7))
    }
    return bytes
}

@MainActor
private func makeTestController(
    defaults: UserDefaults,
    prefix: String = "test.pet.",
    handler: DummyScriptMessageHandler = DummyScriptMessageHandler()
) -> PetPanelController {
    _ = NSApplication.shared
    let config = PetRuntimeConfig(
        studioPort: 8791,
        ttsPort: 18761,
        repoRoot: URL(fileURLWithPath: "/tmp", isDirectory: true)
    )
    let controller = PetPanelController(
        config: config,
        scriptHandler: handler,
        navigationDelegate: nil,
        uiDelegate: nil,
        userDefaults: defaults,
        userDefaultsKeyPrefix: prefix
    )
    controller.selfActivator = {}
    controller.appActivator = { _ in }
    return controller
}

// MARK: - AC03: PanelGeometryAndResizeTests

@MainActor
final class PanelGeometryAndResizeTests: XCTestCase {
    private var suiteName: String!
    private var defaults: UserDefaults!

    override func setUp() async throws {
        try await super.setUp()
        _ = NSApplication.shared
        suiteName = "com.megumin.desktop-pet.tests.\(UUID().uuidString)"
        defaults = UserDefaults(suiteName: suiteName)!
    }

    override func tearDown() async throws {
        if let suiteName {
            UserDefaults().removePersistentDomain(forName: suiteName)
        }
        defaults = nil
        suiteName = nil
        try await super.tearDown()
    }

    func testPetPanelTransparencyShadowAndAlwaysOnTop() {
        let panel = PetPanel(initialRect: CGRect(x: 100, y: 100, width: 420, height: 630))
        defer { panel.orderOut(nil) }

        XCTAssertTrue(panel.styleMask.contains(.borderless))
        XCTAssertTrue(panel.styleMask.contains(.nonactivatingPanel))
        XCTAssertFalse(panel.isOpaque)
        XCTAssertEqual(panel.backgroundColor, .clear)
        XCTAssertFalse(panel.hasShadow)
        XCTAssertEqual(panel.alphaValue, 1.0, accuracy: 1e-6)
        XCTAssertFalse(panel.hidesOnDeactivate)
        XCTAssertFalse(panel.isMovableByWindowBackground)
        XCTAssertFalse(panel.canBecomeKey)
        XCTAssertFalse(panel.canBecomeMain)

        // Default is always-on-top
        XCTAssertEqual(panel.level, .statusBar)
        XCTAssertTrue(panel.collectionBehavior.contains(.canJoinAllSpaces))
        XCTAssertTrue(panel.collectionBehavior.contains(.fullScreenAuxiliary))
        XCTAssertTrue(panel.collectionBehavior.contains(.stationary))
        XCTAssertTrue(panel.collectionBehavior.contains(.ignoresCycle))

        panel.applyAlwaysOnTop(false)
        XCTAssertEqual(panel.level, .normal)
        XCTAssertTrue(panel.collectionBehavior.contains(.canJoinAllSpaces))
        XCTAssertTrue(panel.collectionBehavior.contains(.stationary))
        XCTAssertTrue(panel.collectionBehavior.contains(.ignoresCycle))
        XCTAssertFalse(panel.collectionBehavior.contains(.moveToActiveSpace))
        XCTAssertFalse(panel.collectionBehavior.contains(.fullScreenAuxiliary))

        panel.applyAlwaysOnTop(true)
        XCTAssertEqual(panel.level, .statusBar)
        XCTAssertTrue(panel.collectionBehavior.contains(.fullScreenAuxiliary))
    }

    func testWebViewConfigMediaPlaybackAndTransparentGuard() {
        let handler = DummyScriptMessageHandler()
        let cfg = PetPanelController.makeWebViewConfiguration(scriptHandler: handler)
        XCTAssertEqual(cfg.mediaTypesRequiringUserActionForPlayback, [])

        let webView = PetWebView(frame: CGRect(x: 0, y: 0, width: 420, height: 630), configuration: cfg)
        defer { cfg.userContentController.removeScriptMessageHandler(forName: "meguminPet") }

        PetPanelController.configureTransparentWebView(webView)
        XCTAssertFalse(webView.allowsMagnification)
        let underPage = try? XCTUnwrap(webView.underPageBackgroundColor?.usingColorSpace(.sRGB))
        XCTAssertEqual(underPage?.redComponent ?? -1, 0.0, accuracy: 1e-6)
        XCTAssertEqual(underPage?.greenComponent ?? -1, 0.0, accuracy: 1e-6)
        XCTAssertEqual(underPage?.blueComponent ?? -1, 0.0, accuracy: 1e-6)
        XCTAssertEqual(underPage?.alphaComponent ?? -1, 0.0, accuracy: 1e-6)
        XCTAssertTrue(webView.acceptsFirstMouse(for: nil))

        // Unconditional transparency assertions (never skipped on macOS 26.5.1 SDK)
        XCTAssertTrue(
            webView.responds(to: Selector(("_setDrawsBackground:")))
                || webView.responds(to: Selector(("setDrawsBackground:")))
        )
        XCTAssertEqual(webView.value(forKey: "drawsBackground") as? Bool, false)
        XCTAssertFalse(webView.isOpaque)

        // Bridge didCommit / didFinish idempotently re-asserts drawsBackground == false.
        let bridge = PetWebBridge(config: PetRuntimeConfig(studioPort: 8791, ttsPort: 18761, repoRoot: URL(fileURLWithPath: "/tmp", isDirectory: true)))
        webView.setValue(true, forKey: "drawsBackground")
        XCTAssertEqual(webView.value(forKey: "drawsBackground") as? Bool, true)
        bridge.webView(webView, didCommit: nil)
        XCTAssertEqual(webView.value(forKey: "drawsBackground") as? Bool, false)
        webView.setValue(true, forKey: "drawsBackground")
        bridge.webView(webView, didFinish: nil)
        XCTAssertEqual(webView.value(forKey: "drawsBackground") as? Bool, false)
        XCTAssertFalse(webView.isOpaque)

        // Controller container & resize overlay layers are also explicitly non-opaque.
        let controller = makeTestController(defaults: defaults, prefix: "trans.")
        defer { controller.shutdown() }
        XCTAssertEqual(controller.panel.contentView?.layer?.isOpaque, false)
        XCTAssertEqual(controller.resizeOverlayView.layer?.isOpaque, false)
        XCTAssertEqual(controller.webView.value(forKey: "drawsBackground") as? Bool, false)
        XCTAssertFalse(controller.webView.isOpaque)
    }

    func testTransparencyProbeSyntheticAndLiveWKWebViewTakeSnapshot() async throws {
        // 1. Pure analyzer on synthetic transparent-corner + opaque-center CGImage.
        let w = 200
        let h = 240
        var pixels = [UInt8](repeating: 0, count: w * h * 4)
        for y in 80..<160 {
            for x in 60..<140 {
                let off = (y * w + x) * 4
                pixels[off] = 220
                pixels[off + 1] = 38
                pixels[off + 2] = 38
                pixels[off + 3] = 255
            }
        }
        let provider = CGDataProvider(data: Data(pixels) as CFData)!
        let transparentCG = CGImage(
            width: w,
            height: h,
            bitsPerComponent: 8,
            bitsPerPixel: 32,
            bytesPerRow: w * 4,
            space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
            provider: provider,
            decode: nil,
            shouldInterpolate: false,
            intent: .defaultIntent
        )!
        let analysis = try XCTUnwrap(PetTransparencyProbe.analyzeImage(transparentCG))
        XCTAssertTrue(analysis.allCornersTransparent)
        XCTAssertEqual(analysis.maxCornerAlpha, 0.0, accuracy: 1e-6)
        XCTAssertEqual(analysis.whiteCornerPixels, 0)
        XCTAssertGreaterThan(analysis.centerAlpha, 0.9)

        // White opaque background fails transparency check.
        let whitePixels = [UInt8](repeating: 255, count: w * h * 4)
        let whiteCG = CGImage(
            width: w,
            height: h,
            bitsPerComponent: 8,
            bitsPerPixel: 32,
            bytesPerRow: w * 4,
            space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
            provider: CGDataProvider(data: Data(whitePixels) as CFData)!,
            decode: nil,
            shouldInterpolate: false,
            intent: .defaultIntent
        )!
        let whiteAnalysis = try XCTUnwrap(PetTransparencyProbe.analyzeImage(whiteCG))
        XCTAssertFalse(whiteAnalysis.allCornersTransparent)
        XCTAssertEqual(whiteAnalysis.whiteCornerPixels, 4)

        // 2. Live WKWebView.takeSnapshot in-memory RGBA proof (zero TCC, zero disk images).
        final class LoadWaiter: NSObject, WKNavigationDelegate {
            var onFinish: (() -> Void)?
            func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
                onFinish?()
            }
        }

        let controller = makeTestController(defaults: defaults, prefix: "snap.")
        defer { controller.shutdown() }

        let navDelegate = LoadWaiter()
        let loadExp = expectation(description: "transparent html loaded")
        navDelegate.onFinish = { loadExp.fulfill() }
        controller.webView.navigationDelegate = navDelegate
        controller.panel.setFrame(CGRect(x: 120, y: 120, width: 240, height: 320), display: true)
        controller.panel.orderBack(nil)

        let html = """
        <!doctype html>
        <html style="background: transparent !important;">
        <body style="margin:0; width:100vw; height:100vh; background: transparent !important; overflow:hidden;">
          <div style="position:fixed; left:30%; top:30%; width:40%; height:40%; background:#dc2626;"></div>
        </body>
        </html>
        """
        controller.webView.loadHTMLString(html, baseURL: nil)
        await fulfillment(of: [loadExp], timeout: 5.0)
        try? await Task.sleep(for: .milliseconds(250))

        let report = try await PetTransparencyProbe.captureReport(
            webView: controller.webView,
            panel: controller.panel,
            layout: PetViewportLayout(
                panelFrame: controller.panel.frame,
                characterSize: controller.panel.frame.size,
                stageFrameInPanel: CGRect(origin: .zero, size: controller.panel.frame.size),
                normalizedStageRect: .fullViewport,
                safeBottomInsetPt: 10,
                bubblePlacement: .aboveHat
            )
        )
        XCTAssertFalse(report.drawsBackground)
        XCTAssertFalse(report.webViewIsOpaque)
        XCTAssertFalse(report.panelIsOpaque)
        XCTAssertFalse(report.panelHasShadow)
        XCTAssertFalse(report.contentLayerIsOpaque)
        XCTAssertTrue(report.underPageClear)
        XCTAssertTrue(report.allCornersTransparent, "Expected transparent corners, got maxCornerAlpha=\(report.maxCornerAlpha), corners=\(report.corners)")
        XCTAssertLessThanOrEqual(report.maxCornerAlpha, 1.0 / 255.0 + 1e-6)
        XCTAssertEqual(report.whiteCornerPixels, 0)
        XCTAssertGreaterThan(report.centerAlpha, 0.9)
    }

    func testZeroPtPhysicalBottomDockingAndStageOffsetXSliding() {
        let macbook = PetScreenMetrics(
            frame: CGRect(x: 0, y: 0, width: 1512, height: 982),
            visibleFrame: CGRect(x: 0, y: 84, width: 1512, height: 865),
            safeAreaTop: 32
        )
        let bounds = NormalizedCharacterBounds(minX: 0.22, minY: 0.06, maxX: 0.78, maxY: 0.95)

        // Default 420x630 dragged to y=-12 and y=-200 both dock feet flush at 0.0pt (100% >= 60% height onscreen).
        for dragY in [CGFloat(-12), CGFloat(-200)] {
            let layout = PetPanelGeometry.computeViewportLayout(
                characterSize: CGSize(width: 420, height: 630),
                footAnchor: CGPoint(x: 756, y: dragY),
                characterBounds: bounds,
                screens: [macbook]
            )
            XCTAssertEqual(layout.characterScreenRect.minY, 0.0, accuracy: 1e-4, "dragY=\(dragY)")
            XCTAssertEqual(layout.panelFrame.minY, -31.5, accuracy: 1e-4)
            XCTAssertEqual(layout.safeBottomInsetPt, 41.5, accuracy: 1e-4)
            let visibleH = layout.characterScreenRect.intersection(macbook.frame).height
            XCTAssertGreaterThanOrEqual(visibleH / layout.characterScreenRect.height, 0.60)
        }

        // Minimum 160x240 dragged down docks feet at 0.0pt with panelFrame.minY == -12.0 and safeBottom == 22.0.
        let minDocked = PetPanelGeometry.computeViewportLayout(
            characterSize: CGSize(width: 160, height: 240),
            footAnchor: CGPoint(x: 756, y: -200),
            characterBounds: bounds,
            screens: [macbook]
        )
        XCTAssertEqual(minDocked.characterScreenRect.minY, 0.0, accuracy: 1e-4)
        XCTAssertEqual(minDocked.panelFrame.size, CGSize(width: 364, height: 460))
        XCTAssertEqual(minDocked.panelFrame.minY, -12.0, accuracy: 1e-4)
        XCTAssertEqual(minDocked.safeBottomInsetPt, 22.0, accuracy: 1e-4)

        // Dragging up near menu bar clamps hat tip <= visibleFrame.maxY (949pt) and flips bubble to side placement
        // with >= 324pt real side clearance whenever screen headroom above hat < 220pt.
        let nearTopRight = PetPanelGeometry.computeViewportLayout(
            characterSize: CGSize(width: 220, height: 330),
            footAnchor: CGPoint(x: 1300, y: 900),
            characterBounds: bounds,
            screens: [macbook]
        )
        XCTAssertLessThanOrEqual(nearTopRight.characterScreenRect.maxY, 949.0 + 1e-4)
        XCTAssertEqual(nearTopRight.bubblePlacement, .sideLeft)
        XCTAssertTrue(nearTopRight.preferLeftOnFlip)
        XCTAssertGreaterThanOrEqual(nearTopRight.panelFrame.width, 520.0)
        XCTAssertGreaterThanOrEqual(nearTopRight.stageLeft, 324.0)

        let nearTopLeft = PetPanelGeometry.computeViewportLayout(
            characterSize: CGSize(width: 220, height: 330),
            footAnchor: CGPoint(x: 200, y: 900),
            characterBounds: bounds,
            screens: [macbook]
        )
        XCTAssertLessThanOrEqual(nearTopLeft.characterScreenRect.maxY, 949.0 + 1e-4)
        XCTAssertEqual(nearTopLeft.bubblePlacement, .sideRight)
        XCTAssertFalse(nearTopLeft.preferLeftOnFlip)
        XCTAssertGreaterThanOrEqual(nearTopLeft.panelFrame.width - (nearTopLeft.stageLeft + nearTopLeft.characterSize.width), 324.0)

        // Verify `.aboveHat` mode reserves `hatTopPx >= 230pt` across 160x240, 220x330, and 420x630
        // so tall 176px bubbles and 210px dual bubble+L2 cards never overlap Megumin's face.
        for (cw, ch, expPanelW, expPanelH) in [
            (CGFloat(160), CGFloat(240), CGFloat(364), CGFloat(460)),
            (CGFloat(220), CGFloat(330), CGFloat(364), CGFloat(550)),
            (CGFloat(420), CGFloat(630), CGFloat(420), CGFloat(850)),
        ] {
            let aboveLayout = PetPanelGeometry.computeViewportLayout(
                characterSize: CGSize(width: cw, height: ch),
                footAnchor: CGPoint(x: 756, y: 0),
                characterBounds: bounds,
                screens: [macbook]
            )
            XCTAssertEqual(aboveLayout.bubblePlacement, .aboveHat, "size=\(cw)x\(ch)")
            XCTAssertEqual(aboveLayout.panelFrame.width, expPanelW, accuracy: 1e-4, "size=\(cw)x\(ch)")
            XCTAssertEqual(aboveLayout.panelFrame.height, expPanelH, accuracy: 1e-4, "size=\(cw)x\(ch)")
            XCTAssertGreaterThanOrEqual(aboveLayout.hatTopPx, 230.0, "size=\(cw)x\(ch)")
        }

        // Verify `screenHeadroomAboveHat < 220pt` on 420x630 switches to side placement with >= 324pt clearance.
        let nearTopDefault = PetPanelGeometry.computeViewportLayout(
            characterSize: CGSize(width: 420, height: 630),
            footAnchor: CGPoint(x: 1200, y: 200),
            characterBounds: bounds,
            screens: [macbook]
        )
        XCTAssertEqual(nearTopDefault.bubblePlacement, .sideLeft)
        XCTAssertGreaterThanOrEqual(nearTopDefault.stageLeft, 324.0)

        // Task 12 P1-A unified clamping: small 160x240 shoulders dock flush at x=0 and x=1512
        // (zero air-cushion gap) while fixed-width 340px/336px cards stay 100% inside [8, 1504].
        let farLeftSmall = PetPanelGeometry.computeViewportLayout(
            characterSize: CGSize(width: 160, height: 240),
            footAnchor: CGPoint(x: -50, y: 120),
            characterBounds: bounds,
            screens: [macbook]
        )
        XCTAssertEqual(farLeftSmall.characterScreenRect.minX, 0.0, accuracy: 1e-4)
        XCTAssertLessThanOrEqual(farLeftSmall.panelFrame.maxX, 1512.0 + 1e-4)
        XCTAssertEqual(farLeftSmall.stageLeft, 0.0, accuracy: 1e-4)
        let farLeftSmallCardCenterX = farLeftSmall.panelFrame.minX + farLeftSmall.charCenterX
        XCTAssertGreaterThanOrEqual(farLeftSmallCardCenterX - 170.0, 8.0 - 1e-4)
        XCTAssertLessThanOrEqual(farLeftSmallCardCenterX + 170.0, 1504.0 + 1e-4)

        let farRightSmall = PetPanelGeometry.computeViewportLayout(
            characterSize: CGSize(width: 160, height: 240),
            footAnchor: CGPoint(x: 1600, y: 120),
            characterBounds: bounds,
            screens: [macbook]
        )
        XCTAssertEqual(farRightSmall.characterScreenRect.maxX, 1512.0, accuracy: 1e-4)
        XCTAssertGreaterThanOrEqual(farRightSmall.panelFrame.minX, 0.0 - 1e-4)
        let farRightSmallCardCenterX = farRightSmall.panelFrame.minX + farRightSmall.charCenterX
        XCTAssertGreaterThanOrEqual(farRightSmallCardCenterX - 170.0, 8.0 - 1e-4)
        XCTAssertLessThanOrEqual(farRightSmallCardCenterX + 170.0, 1504.0 + 1e-4)

        // When panel.width == charWidth (420), character visible edges touch x=0 and x=1512 with >= 60% width onscreen.
        let farLeftDefault = PetPanelGeometry.computeViewportLayout(
            characterSize: CGSize(width: 420, height: 630),
            footAnchor: CGPoint(x: -100, y: 120),
            characterBounds: bounds,
            screens: [macbook]
        )
        XCTAssertEqual(farLeftDefault.characterScreenRect.minX, 0.0, accuracy: 1e-4)
        let farRightDefault = PetPanelGeometry.computeViewportLayout(
            characterSize: CGSize(width: 420, height: 630),
            footAnchor: CGPoint(x: 1700, y: 120),
            characterBounds: bounds,
            screens: [macbook]
        )
        XCTAssertEqual(farRightDefault.characterScreenRect.maxX, 1512.0, accuracy: 1e-4)
    }

    func testSubStageIndependentScalingZeroFootDriftAndLegacyMigration() {
        let bigDisplay = PetScreenMetrics(
            frame: CGRect(x: 0, y: 0, width: 2560, height: 1440),
            visibleFrame: CGRect(x: 0, y: 60, width: 2560, height: 1350),
            safeAreaTop: 0
        )
        // Seed centered foot anchor so scaling all the way to 840x1260 stays well away from display edges.
        defaults.set(420.0, forKey: "substage.character.w")
        defaults.set(630.0, forKey: "substage.character.h")
        defaults.set(1280.0, forKey: "substage.foot.x")
        defaults.set(84.0, forKey: "substage.foot.y")

        let controller = makeTestController(defaults: defaults, prefix: "substage.")
        defer { controller.shutdown() }
        controller.screensProvider = { [bigDisplay] }
        controller.mainScreenProvider = { bigDisplay }
        controller.clampFrameToVisibleScreens(persist: false)

        var layouts: [PetViewportLayout] = []
        controller.onViewportLayoutChanged = { layouts.append($0) }

        let initialFoot = controller.currentLayout.characterFootAnchor
        XCTAssertEqual(controller.characterSize, PetConstants.defaultCharacterSize)
        XCTAssertEqual(initialFoot.x, 1280.0, accuracy: 1e-3)
        XCTAssertEqual(initialFoot.y, 84.0, accuracy: 1e-3)

        // Shrink all the way to minimum [160x240]: foot anchor invariant, outer panel stays >= 364x460.
        controller.applyFootAnchoredScale(0.1)
        XCTAssertEqual(controller.characterSize.width, 160, accuracy: 1e-4)
        XCTAssertEqual(controller.characterSize.height, 240, accuracy: 1e-4)
        XCTAssertGreaterThanOrEqual(controller.panel.frame.width, 364.0)
        XCTAssertGreaterThanOrEqual(controller.panel.frame.height, 460.0)
        XCTAssertEqual(controller.currentLayout.characterFootAnchor.x, initialFoot.x, accuracy: 1e-3)
        XCTAssertEqual(controller.currentLayout.characterFootAnchor.y, initialFoot.y, accuracy: 1e-3)
        XCTAssertEqual(controller.resizeOverlayView.frame, controller.currentLayout.stageFrameInPanel)

        // Grow all the way to maximum [840x1260] (fits on 2560x1440 screen).
        controller.applyFootAnchoredScale(10.0)
        XCTAssertEqual(controller.characterSize.width, 840, accuracy: 1e-4)
        XCTAssertEqual(controller.characterSize.height, 1260, accuracy: 1e-4)
        XCTAssertEqual(controller.currentLayout.characterFootAnchor.x, initialFoot.x, accuracy: 1e-3)
        XCTAssertEqual(controller.currentLayout.characterFootAnchor.y, initialFoot.y, accuracy: 1e-3)

        // All 8 handles keep foot anchor invariant while locking 2:3 aspect.
        controller.resetToDefaultSize()
        let baseSize = controller.characterSize
        let baseFoot = controller.currentLayout.characterFootAnchor
        for handle in ResizeHandle.allCases {
            let delta = CGSize(width: 40, height: 60)
            controller.applyHandleResize(handle: handle, delta: delta, initialSize: baseSize, initialFootAnchor: baseFoot, persist: false)
            XCTAssertEqual(controller.characterSize.width / controller.characterSize.height, 2.0 / 3.0, accuracy: 1e-5)
            XCTAssertEqual(controller.currentLayout.characterFootAnchor.x, baseFoot.x, accuracy: 1e-3)
            XCTAssertEqual(controller.currentLayout.characterFootAnchor.y, baseFoot.y, accuracy: 1e-3)
        }
        XCTAssertFalse(layouts.isEmpty)

        // Legacy `frame.{x,y,w,h}` migrates cleanly without `character.*` keys.
        let legacyPrefix = "legacy."
        defaults.set(500.0, forKey: "\(legacyPrefix)frame.x")
        defaults.set(120.0, forKey: "\(legacyPrefix)frame.y")
        defaults.set(300.0, forKey: "\(legacyPrefix)frame.w")
        defaults.set(450.0, forKey: "\(legacyPrefix)frame.h")
        let migrated = makeTestController(defaults: defaults, prefix: legacyPrefix)
        defer { migrated.shutdown() }
        XCTAssertEqual(migrated.characterSize.width, 300, accuracy: 1.0)
        XCTAssertEqual(migrated.characterSize.height, 450, accuracy: 1.0)
    }

    func testNotchFullscreenDetectionAndPortUserDefaultsIsolation() {
        let macbookQuartz = CGRect(x: 0, y: 0, width: 1512, height: 982)
        // Native fullscreen window below 32pt notch: (0, 32, 1512, 950) -> true
        XCTAssertTrue(PetPanelController.isWindowRectFullscreen(
            windowBounds: CGRect(x: 0, y: 32, width: 1512, height: 950),
            screenQuartzFrame: macbookQuartz,
            topMenuOrNotchInset: 33,
            bottomDockInset: 84,
            safeAreaTop: 32
        ))
        // Edge-to-edge fullscreen: (0, 0, 1512, 982) -> true
        XCTAssertTrue(PetPanelController.isWindowRectFullscreen(
            windowBounds: CGRect(x: 0, y: 0, width: 1512, height: 982),
            screenQuartzFrame: macbookQuartz,
            topMenuOrNotchInset: 33,
            bottomDockInset: 84,
            safeAreaTop: 32
        ))
        // Normal maximized desktop window above 84pt Dock: (0, 33, 1512, 865) -> false
        XCTAssertFalse(PetPanelController.isWindowRectFullscreen(
            windowBounds: CGRect(x: 0, y: 33, width: 1512, height: 865),
            screenQuartzFrame: macbookQuartz,
            topMenuOrNotchInset: 33,
            bottomDockInset: 84,
            safeAreaTop: 32
        ))

        // UserDefaults port isolation
        let prodCfg = PetRuntimeConfig.fromEnvironment(["MEGUMIN_STUDIO_PORT": "8790"])
        XCTAssertNil(prodCfg.userDefaultsSuiteName)

        let e2eCfg = PetRuntimeConfig.fromEnvironment(["MEGUMIN_STUDIO_PORT": "8791"])
        XCTAssertEqual(e2eCfg.userDefaultsSuiteName, "com.megumin.desktop-pet.port.8791")

        let customSuite = "com.megumin.desktop-pet.custom.\(UUID().uuidString)"
        let customCfg = PetRuntimeConfig.fromEnvironment([
            "MEGUMIN_STUDIO_PORT": "8790",
            "MEGUMIN_USER_DEFAULTS_SUITE": customSuite,
        ])
        XCTAssertEqual(customCfg.userDefaultsSuiteName, customSuite)
        defer { UserDefaults().removePersistentDomain(forName: customSuite) }

        let suiteA = "com.megumin.desktop-pet.isoA.\(UUID().uuidString)"
        let suiteB = "com.megumin.desktop-pet.isoB.\(UUID().uuidString)"
        defer {
            UserDefaults().removePersistentDomain(forName: suiteA)
            UserDefaults().removePersistentDomain(forName: suiteB)
        }
        let cfgA = PetRuntimeConfig(studioPort: 8790, ttsPort: 18761, repoRoot: URL(fileURLWithPath: "/tmp"), userDefaultsSuiteName: suiteA)
        let cfgB = PetRuntimeConfig(studioPort: 8791, ttsPort: 18761, repoRoot: URL(fileURLWithPath: "/tmp"), userDefaultsSuiteName: suiteB)
        let ctrlB = PetPanelController(
            config: cfgB,
            scriptHandler: DummyScriptMessageHandler(),
            navigationDelegate: nil,
            uiDelegate: nil
        )
        ctrlB.setAlwaysOnTop(false)
        ctrlB.shutdown()

        let ctrlA = PetPanelController(
            config: cfgA,
            scriptHandler: DummyScriptMessageHandler(),
            navigationDelegate: nil,
            uiDelegate: nil
        )
        defer { ctrlA.shutdown() }
        XCTAssertTrue(ctrlA.isAlwaysOnTop, "Isolated :8791 writes must never pollute :8790 default alwaysOnTop=true")
    }

    func testFootAnchoredScaledFrameInvariantAndClamping() {
        let screen = CGRect(x: 0, y: 0, width: 2560, height: 1440)
        let current = CGRect(x: 800, y: 120, width: 420, height: 630)
        let footX = current.midX
        let footY = current.minY

        let grown = PetPanelGeometry.footAnchoredScaledFrame(current: current, factor: 1.5, visibleFrame: screen)
        XCTAssertEqual(grown.height, 945, accuracy: 1e-6)
        XCTAssertEqual(grown.width, 630, accuracy: 1e-6)
        XCTAssertEqual(grown.width / grown.height, 2.0 / 3.0, accuracy: 1e-6)
        XCTAssertEqual(grown.midX, footX, accuracy: 1e-6)
        XCTAssertEqual(grown.minY, footY, accuracy: 1e-6)

        // Clamp to minimum [220x330]
        let tiny = PetPanelGeometry.footAnchoredScaledFrame(current: current, factor: 0.1, visibleFrame: screen)
        XCTAssertEqual(tiny.width, 220, accuracy: 1e-6)
        XCTAssertEqual(tiny.height, 330, accuracy: 1e-6)
        XCTAssertEqual(tiny.midX, footX, accuracy: 1e-6)
        XCTAssertEqual(tiny.minY, footY, accuracy: 1e-6)

        // Clamp to maximum [840x1260]
        let huge = PetPanelGeometry.footAnchoredScaledFrame(current: current, factor: 5.0, visibleFrame: screen)
        XCTAssertEqual(huge.width, 840, accuracy: 1e-6)
        XCTAssertEqual(huge.height, 1260, accuracy: 1e-6)
        XCTAssertEqual(huge.midX, footX, accuracy: 1e-6)
        XCTAssertEqual(huge.minY, footY, accuracy: 1e-6)
    }

    func testOptionScrollScaleFactor() {
        XCTAssertEqual(PetPanelGeometry.optionScrollScaleFactor(deltaY: 0, hasPrecise: true), 1.0, accuracy: 1e-6)
        XCTAssertGreaterThan(PetPanelGeometry.optionScrollScaleFactor(deltaY: 20, hasPrecise: true), 1.0)
        XCTAssertLessThan(PetPanelGeometry.optionScrollScaleFactor(deltaY: -20, hasPrecise: true), 1.0)
        XCTAssertEqual(
            PetPanelGeometry.optionScrollScaleFactor(deltaY: 2, hasPrecise: false),
            PetPanelGeometry.optionScrollScaleFactor(deltaY: 24, hasPrecise: true),
            accuracy: 1e-6
        )
        XCTAssertEqual(PetPanelGeometry.optionScrollScaleFactor(deltaY: 10_000, hasPrecise: true), 1.35, accuracy: 1e-6)
        XCTAssertEqual(PetPanelGeometry.optionScrollScaleFactor(deltaY: -10_000, hasPrecise: true), 0.75, accuracy: 1e-6)
    }

    func testHandleResizedFrameAllEightHandles() {
        let initial = CGRect(x: 600, y: 200, width: 420, height: 630)
        let screen = CGRect(x: 0, y: 0, width: 2560, height: 1440)

        let deltas: [(ResizeHandle, CGSize)] = [
            (.north, CGSize(width: 0, height: 90)),
            (.south, CGSize(width: 0, height: -90)),
            (.east, CGSize(width: 60, height: 0)),
            (.west, CGSize(width: -60, height: 0)),
            (.northEast, CGSize(width: 60, height: 30)),
            (.northWest, CGSize(width: -60, height: 30)),
            (.southEast, CGSize(width: 60, height: -30)),
            (.southWest, CGSize(width: -60, height: -30)),
        ]

        XCTAssertEqual(deltas.count, ResizeHandle.allCases.count)
        for (handle, delta) in deltas {
            let resized = PetPanelGeometry.handleResizedFrame(
                initial: initial,
                handle: handle,
                delta: delta,
                visibleFrame: screen
            )
            XCTAssertEqual(resized.width / resized.height, 2.0 / 3.0, accuracy: 1e-6, "aspect for \(handle)")
            XCTAssertEqual(resized.height, 720, accuracy: 1e-6, "height for \(handle)")
            XCTAssertEqual(resized.width, 480, accuracy: 1e-6, "width for \(handle)")
            switch handle {
            case .north:
                XCTAssertEqual(resized.midX, initial.midX, accuracy: 1e-6)
                XCTAssertEqual(resized.minY, initial.minY, accuracy: 1e-6)
            case .south:
                XCTAssertEqual(resized.midX, initial.midX, accuracy: 1e-6)
                XCTAssertEqual(resized.maxY, initial.maxY, accuracy: 1e-6)
            case .east, .northEast:
                XCTAssertEqual(resized.minX, initial.minX, accuracy: 1e-6)
                XCTAssertEqual(resized.minY, initial.minY, accuracy: 1e-6)
            case .west, .northWest:
                XCTAssertEqual(resized.maxX, initial.maxX, accuracy: 1e-6)
                XCTAssertEqual(resized.minY, initial.minY, accuracy: 1e-6)
            case .southEast:
                XCTAssertEqual(resized.minX, initial.minX, accuracy: 1e-6)
                XCTAssertEqual(resized.maxY, initial.maxY, accuracy: 1e-6)
            case .southWest:
                XCTAssertEqual(resized.maxX, initial.maxX, accuracy: 1e-6)
                XCTAssertEqual(resized.maxY, initial.maxY, accuracy: 1e-6)
            }
        }
    }

    func testClampFrameAfterMonitorDisconnectAndPersistence() {
        let main = CGRect(x: 0, y: 25, width: 1440, height: 875)
        let secondary = CGRect(x: -1920, y: 0, width: 1920, height: 1080)
        let onSecondary = CGRect(x: -1200, y: 100, width: 420, height: 630)

        // While connected, stays on secondary screen.
        let connected = PetPanelGeometry.clampFrame(onSecondary, toVisibleFrames: [main, secondary], fallback: main)
        XCTAssertEqual(connected, onSecondary)

        // After disconnect, clamped back onto main screen visibleFrame.
        let disconnected = PetPanelGeometry.clampFrame(onSecondary, toVisibleFrames: [main], fallback: main)
        XCTAssertTrue(main.contains(disconnected))
        XCTAssertEqual(disconnected.width, 420, accuracy: 1e-6)
        XCTAssertEqual(disconnected.height, 630, accuracy: 1e-6)

        // UserDefaults persistence round-trip.
        let c1 = makeTestController(defaults: defaults, prefix: "persist.")
        c1.setAlwaysOnTop(false)
        c1.applyFootAnchoredScale(0.7)
        let savedFrame = c1.panel.frame
        c1.shutdown()

        let c2 = makeTestController(defaults: defaults, prefix: "persist.")
        defer { c2.shutdown() }
        XCTAssertFalse(c2.isAlwaysOnTop)
        XCTAssertEqual(c2.panel.level, .normal)
        XCTAssertEqual(c2.panel.frame.width, savedFrame.width, accuracy: 1.0)
        XCTAssertEqual(c2.panel.frame.height, savedFrame.height, accuracy: 1.0)
    }
}

// MARK: - AC04: AlphaHitAndImeFocusTests

@MainActor
final class AlphaHitAndImeFocusTests: XCTestCase {
    private var suiteName: String!
    private var defaults: UserDefaults!

    override func setUp() async throws {
        try await super.setUp()
        _ = NSApplication.shared
        suiteName = "com.megumin.desktop-pet.hit.\(UUID().uuidString)"
        defaults = UserDefaults(suiteName: suiteName)!
    }

    override func tearDown() async throws {
        if let suiteName {
            UserDefaults().removePersistentDomain(forName: suiteName)
        }
        defaults = nil
        suiteName = nil
        try await super.tearDown()
    }

    func testYAxisFlipTopVsBottomOfMask() {
        let tracker = AlphaHitMaskTracker()
        let frame = CGRect(x: 100, y: 200, width: 480, height: 720)
        // Set a single pixel near the Web TOP edge (gy = 5 -> AppKit near maxY).
        let bytes = makeMaskBytes(setPixels: [(48, 5)])
        let b64 = Data(bytes).base64EncodedString()
        XCTAssertTrue(tracker.updateSnapshot(fromPayload: [
            "cols": 96,
            "rows": 144,
            "maskB64": b64,
            "hash": 0x811c9dc5 as UInt32,
            "nonZeroCount": 1,
            "hitRatio": 1.0 / (96.0 * 144.0),
            "fallbackUsed": false,
        ]))

        // Web (nx=0.505, ny=5.5/144) -> AppKit y = frame.minY + (1 - ny) * frame.height (near top)
        let topY = frame.minY + (1.0 - 5.5 / 144.0) * frame.height
        let centerX = frame.minX + 48.5 / 96.0 * frame.width
        let topEval = tracker.evaluate(screenPoint: CGPoint(x: centerX, y: topY), panelFrame: frame)
        XCTAssertEqual(topEval.kind, .characterBody)
        XCTAssertFalse(topEval.shouldIgnoreMouse)
        XCTAssertEqual(topEval.normalizedPoint?.y ?? -1, 5.5 / 144.0, accuracy: 1e-6)

        // Mirrored point near AppKit bottom (minY) must be transparent.
        let bottomY = frame.minY + (5.5 / 144.0) * frame.height
        let bottomEval = tracker.evaluate(screenPoint: CGPoint(x: centerX, y: bottomY), panelFrame: frame)
        XCTAssertEqual(bottomEval.kind, .transparent)
        XCTAssertTrue(bottomEval.shouldIgnoreMouse)
    }

    func testDecodeMaskPayloadUint32HashAboveInt32Max() throws {
        let bigHash: UInt32 = 0xDEAD_BEEF // 3,735,928,559 > Int32.max
        let bytes = makeMaskBytes(setPixels: [(0, 0), (95, 143)])
        let payload: [String: Any] = [
            "cols": 96,
            "rows": 144,
            "maskB64": Data(bytes).base64EncodedString(),
            "hash": NSNumber(value: Double(bigHash)),
            "nonZeroCount": 2,
            "hitRatio": 2.0 / 13824.0,
            "uiRects": [["id": "petBubbleCard", "x": 0.1, "y": 0.2, "w": 0.5, "h": 0.1]],
            "fallbackUsed": true,
        ]
        let snap = try XCTUnwrap(AlphaHitMaskTracker.decodeMaskPayload(payload))
        XCTAssertEqual(snap.hash, bigHash)
        XCTAssertEqual(snap.bytes.count, 1728)
        XCTAssertEqual(snap.nonZeroCount, 2)
        XCTAssertTrue(snap.fallbackUsed)
        XCTAssertEqual(snap.uiRects.count, 1)

        // Reject truncated mask payload.
        let badPayload: [String: Any] = [
            "cols": 96,
            "rows": 144,
            "maskB64": Data([UInt8](repeating: 0, count: 100)).base64EncodedString(),
        ]
        XCTAssertNil(AlphaHitMaskTracker.decodeMaskPayload(badPayload))
    }

    func testOutsideFastPathUiRectPaddingResizeRingAndDragLock() {
        let tracker = AlphaHitMaskTracker(resizeEdgeThicknessPt: 10.0, uiRectPaddingPt: 4.0)
        let frame = CGRect(x: 100, y: 100, width: 400, height: 600)
        let panel = PetPanel(initialRect: frame)
        defer { panel.orderOut(nil) }
        panel.ignoresMouseEvents = true

        // Fast-path outside shortcut skips full evaluation.
        let ignored = tracker.updateIgnoresMouseEvents(screenPoint: CGPoint(x: 10, y: 10), panelFrame: frame, panel: panel)
        XCTAssertTrue(ignored)
        XCTAssertEqual(tracker.fastPathSkipCount, 1)
        XCTAssertNil(tracker.lastEvaluation)

        // Full-opaque mask with a UI rect in Web top-left [0.25..0.75, 0.80..0.90] -> AppKit y [0.10..0.20] = [160..220].
        // Also verify UI rect beats opaque character pixels inside it.
        let emptyBytes = makeMaskBytes(setPixels: [(48, 122)])
        tracker.updateSnapshot(AlphaMaskSnapshot(
            cols: 96,
            rows: 144,
            bytes: emptyBytes,
            hash: 1,
            nonZeroCount: 0,
            hitRatio: 0,
            uiRects: [NormalizedUIRect(id: "petMiniInputBar", x: 0.25, y: 0.80, w: 0.50, h: 0.10)],
            fallbackUsed: false
        ))

        // UI rect takes priority over opaque character body pixel at center of rect.
        let overlapHit = tracker.evaluate(screenPoint: CGPoint(x: 300, y: 190), panelFrame: frame)
        XCTAssertEqual(overlapHit.kind, .uiOverlay(id: "petMiniInputBar"))

        // Inside 4pt padding just below rect bottom edge (AppKit y = 160 - 3 = 157).
        let paddedHit = tracker.evaluate(screenPoint: CGPoint(x: 300, y: 157), panelFrame: frame)
        XCTAssertEqual(paddedHit.kind, .uiOverlay(id: "petMiniInputBar"))
        XCTAssertFalse(paddedHit.shouldIgnoreMouse)

        // Outside 4pt padding (AppKit y = 160 - 6 = 154).
        let miss = tracker.evaluate(screenPoint: CGPoint(x: 300, y: 154), panelFrame: frame)
        XCTAssertEqual(miss.kind, .transparent)
        XCTAssertTrue(miss.shouldIgnoreMouse)

        // Resize handle ring beats transparent pixels and UI rects when active.
        tracker.isResizeModeActive = true
        let nw = tracker.evaluate(screenPoint: CGPoint(x: frame.minX + 3, y: frame.maxY - 3), panelFrame: frame)
        XCTAssertEqual(nw.kind, .resizeHandle(.northWest))
        XCTAssertFalse(nw.shouldIgnoreMouse)

        let se = tracker.evaluate(screenPoint: CGPoint(x: frame.maxX - 5, y: frame.minY + 5), panelFrame: frame)
        XCTAssertEqual(se.kind, .resizeHandle(.southEast))
        XCTAssertFalse(se.shouldIgnoreMouse)

        // Drag lock keeps panel non-passthrough even outside panelFrame.
        tracker.isDraggingPanel = true
        let locked = tracker.updateIgnoresMouseEvents(screenPoint: CGPoint(x: 0, y: 0), panelFrame: frame, panel: panel)
        XCTAssertFalse(locked)
        XCTAssertFalse(panel.ignoresMouseEvents)
        XCTAssertEqual(tracker.lastEvaluation?.kind, .lockedDragOrResize)
    }

    func testBodyPointerGestureStateMachine() {
        var sm = BodyPointerGestureStateMachine(dragThresholdPt: 4.0)
        let origin = CGPoint(x: 200, y: 300)

        // <= 4pt -> click
        XCTAssertEqual(sm.handleLeftMouseDown(at: CGPoint(x: 250, y: 350), panelOrigin: origin), .consumedLock)
        XCTAssertEqual(sm.handleLeftMouseDragged(to: CGPoint(x: 253, y: 352)), .consumedLock) // hypot(3,2) = 3.605 <= 4
        XCTAssertFalse(sm.isDragging)
        XCTAssertEqual(sm.handleLeftMouseUp(at: CGPoint(x: 254, y: 350)), .emitClick) // exactly 4.0 <= 4
        XCTAssertFalse(sm.isActive)

        // > 4pt -> drag
        XCTAssertEqual(sm.handleLeftMouseDown(at: CGPoint(x: 250, y: 350), panelOrigin: origin), .consumedLock)
        XCTAssertEqual(
            sm.handleLeftMouseDragged(to: CGPoint(x: 255, y: 350)),
            .beginDrag(newOrigin: CGPoint(x: 205, y: 300))
        )
        XCTAssertTrue(sm.isDragging)
        XCTAssertEqual(
            sm.handleLeftMouseDragged(to: CGPoint(x: 260, y: 340)),
            .updateDrag(newOrigin: CGPoint(x: 210, y: 290))
        )
        XCTAssertEqual(sm.handleLeftMouseUp(at: CGPoint(x: 260, y: 340)), .endDrag)
        XCTAssertFalse(sm.isActive)

        // Right-click
        XCTAssertEqual(sm.handleRightMouseDown(), .emitRightClick)
    }

    func testWindowDidResignKeyAndDoubleEmitPreservesSavedFrontApp() {
        let controller = makeTestController(defaults: defaults, prefix: "ime.")
        defer { controller.shutdown() }

        let externalApps = NSWorkspace.shared.runningApplications.filter {
            $0.bundleIdentifier != nil && $0.bundleIdentifier != PetConstants.bundleIdentifier
        }
        let firstApp = externalApps.first
        let secondApp = externalApps.dropFirst().first ?? firstApp
        var callIndex = 0
        controller.frontmostAppProvider = {
            defer { callIndex += 1 }
            return callIndex == 0 ? firstApp : secondApp
        }

        var closeCount = 0
        controller.onRequestCloseMiniInput = { closeCount += 1 }

        controller.setInputFocused(true)
        XCTAssertTrue(controller.panel.allowsKeyStatus)
        XCTAssertTrue(controller.panel.canBecomeKey)
        XCTAssertEqual(controller.frontmostCaptureCount, 1)
        let captured = controller.savedFrontApp

        // Duplicate `inputFocusChanged { focused: true }` must NOT overwrite `savedFrontApp`.
        controller.setInputFocused(true)
        XCTAssertEqual(controller.frontmostCaptureCount, 1)
        XCTAssertEqual(controller.savedFrontApp, captured)

        // `windowDidResignKey` (e.g., CJK IME candidate popup) must NOT clear key status or close mini input.
        controller.windowDidResignKey(Notification(name: NSWindow.didResignKeyNotification, object: controller.panel))
        XCTAssertEqual(controller.resignKeyCount, 1)
        XCTAssertTrue(controller.panel.allowsKeyStatus)
        XCTAssertEqual(closeCount, 0)

        // Clicking inside an IME candidate window must NOT close mini input.
        controller.imeWindowHitChecker = { _ in true }
        controller.handleOutsideClick(at: CGPoint(x: 50, y: 50))
        XCTAssertTrue(controller.panel.allowsKeyStatus)
        XCTAssertEqual(closeCount, 0)

        // Clicking outside on desktop closes mini input and restores saved app.
        controller.imeWindowHitChecker = { _ in false }
        controller.handleOutsideClick(at: CGPoint(x: 50, y: 50))
        XCTAssertFalse(controller.panel.allowsKeyStatus)
        XCTAssertNil(controller.savedFrontApp)
        XCTAssertEqual(closeCount, 1)
    }

    func testSuppressOutsideClickPreservesFocusAndResizeMode() {
        let controller = makeTestController(defaults: defaults, prefix: "suppress.")
        defer { controller.shutdown() }

        var closeCount = 0
        controller.onRequestCloseMiniInput = { closeCount += 1 }
        controller.imeWindowHitChecker = { _ in false }

        controller.setInputFocused(true)
        controller.setResizeMode(true)
        controller.suppressOutsideClick = true
        XCTAssertTrue(controller.panel.allowsKeyStatus)
        XCTAssertTrue(controller.isResizeModeActive)

        // While region capture overlay is active, outside clicks must not close mini input or resize mode.
        controller.handleOutsideClick(at: CGPoint(x: 10, y: 10))
        XCTAssertTrue(controller.panel.allowsKeyStatus)
        XCTAssertTrue(controller.isResizeModeActive)
        XCTAssertEqual(closeCount, 0)

        // Defense-in-depth helper ignores `.screenSaver` overlay windows even when flag is false.
        XCTAssertTrue(PetPanelController.shouldIgnoreExternalWindowClick(suppressOutsideClick: false, windowLevel: .screenSaver))
        XCTAssertTrue(PetPanelController.shouldIgnoreExternalWindowClick(suppressOutsideClick: true, windowLevel: .normal))
        XCTAssertFalse(PetPanelController.shouldIgnoreExternalWindowClick(suppressOutsideClick: false, windowLevel: .normal))

        // Clearing `suppressOutsideClick` restores normal outside-click dismissal.
        controller.suppressOutsideClick = false
        controller.handleOutsideClick(at: CGPoint(x: 10, y: 10))
        XCTAssertFalse(controller.panel.allowsKeyStatus)
        XCTAssertFalse(controller.isResizeModeActive)
        XCTAssertEqual(closeCount, 1)
    }

    func testSubStage160x240HitMaskPrecisionAndOuterTransparentPassthrough() {
        let tracker = AlphaHitMaskTracker(resizeEdgeThicknessPt: 10.0, uiRectPaddingPt: 4.0)
        // Outer envelope 364x460, character sub-stage 160x240 at bottom-center (stageLeft=102, stageBottom=0).
        let panelFrame = CGRect(x: 100, y: 100, width: 364, height: 460)
        let stageLocal = CGRect(x: 102, y: 0, width: 160, height: 240)
        tracker.stageFrameInPanel = stageLocal

        let stageRect = NormalizedStageRect(
            x: Double(stageLocal.minX / panelFrame.width),
            y: Double((panelFrame.height - stageLocal.maxY) / panelFrame.height),
            w: Double(stageLocal.width / panelFrame.width),
            h: Double(stageLocal.height / panelFrame.height)
        )
        // Single hit pixel at (48, 72) in 96x144 (~1.67pt x 1.67pt inside 160x240 stage).
        let bytes = makeMaskBytes(setPixels: [(48, 72)])
        let payload: [String: Any] = [
            "cols": 96,
            "rows": 144,
            "maskB64": Data(bytes).base64EncodedString(),
            "hash": 0x1234_5678 as UInt32,
            "nonZeroCount": 1,
            "hitRatio": 1.0 / 13824.0,
            "stageRect": ["x": stageRect.x, "y": stageRect.y, "w": stageRect.w, "h": stageRect.h],
            "characterBounds": ["minX": 0.22, "minY": 0.06, "maxX": 0.78, "maxY": 0.95],
            "uiRects": [["id": "petBubbleCard", "x": 0.04, "y": 0.05, "w": 0.92, "h": 0.18]],
            "fallbackUsed": false,
        ]
        XCTAssertTrue(tracker.updateSnapshot(fromPayload: payload))

        // Hit inside the exact 1.67pt cell at stage center.
        let stageCenterX = panelFrame.minX + stageLocal.minX + (48.5 / 96.0) * stageLocal.width
        let stageCenterY = panelFrame.minY + stageLocal.minY + (1.0 - 72.5 / 144.0) * stageLocal.height
        let bodyHit = tracker.evaluate(screenPoint: CGPoint(x: stageCenterX, y: stageCenterY), panelFrame: panelFrame)
        XCTAssertEqual(bodyHit.kind, .characterBody)
        XCTAssertFalse(bodyHit.shouldIgnoreMouse)

        // 3pt away (> 1.67pt cell size) inside stage -> transparent.
        let nearMiss = tracker.evaluate(screenPoint: CGPoint(x: stageCenterX + 3.0, y: stageCenterY), panelFrame: panelFrame)
        XCTAssertEqual(nearMiss.kind, .transparent)
        XCTAssertTrue(nearMiss.shouldIgnoreMouse)

        // Outer extended transparent padding (left & right of 160px stage) -> O(1) transparent passthrough.
        let leftPad = tracker.evaluate(screenPoint: CGPoint(x: panelFrame.minX + 20, y: panelFrame.minY + 120), panelFrame: panelFrame)
        XCTAssertEqual(leftPad.kind, .transparent)
        XCTAssertTrue(leftPad.shouldIgnoreMouse)

        let rightPad = tracker.evaluate(screenPoint: CGPoint(x: panelFrame.maxX - 20, y: panelFrame.minY + 120), panelFrame: panelFrame)
        XCTAssertEqual(rightPad.kind, .transparent)
        XCTAssertTrue(rightPad.shouldIgnoreMouse)

        // UI overlay above hat still hits.
        let bubbleY = panelFrame.minY + (1.0 - 0.12) * panelFrame.height
        let uiHit = tracker.evaluate(screenPoint: CGPoint(x: panelFrame.midX, y: bubbleY), panelFrame: panelFrame)
        XCTAssertEqual(uiHit.kind, .uiOverlay(id: "petBubbleCard"))
        XCTAssertFalse(uiHit.shouldIgnoreMouse)

        // Resize mode ring hugs `stageLocal` (160x240), NOT outer panelFrame (364x460).
        tracker.isResizeModeActive = true
        let outerCorner = tracker.evaluate(screenPoint: CGPoint(x: panelFrame.minX + 3, y: panelFrame.maxY - 3), panelFrame: panelFrame)
        XCTAssertEqual(outerCorner.kind, .transparent)
        XCTAssertTrue(outerCorner.shouldIgnoreMouse)

        let stageNW = tracker.evaluate(
            screenPoint: CGPoint(x: panelFrame.minX + stageLocal.minX + 3, y: panelFrame.minY + stageLocal.maxY - 3),
            panelFrame: panelFrame
        )
        XCTAssertEqual(stageNW.kind, .resizeHandle(.northWest))
        XCTAssertFalse(stageNW.shouldIgnoreMouse)
    }

    func testResizeCursorResetsToArrowWhenLeavingHandleOrExitingResizeMode() {
        let controller = makeTestController(defaults: defaults, prefix: "cursor.")
        defer { controller.shutdown() }

        controller.setResizeMode(true)
        let stageScreen = controller.currentLayout.characterStageScreenFrame
        let nwPoint = CGPoint(x: stageScreen.minX + 3, y: stageScreen.maxY - 3)
        let outsidePoint = CGPoint(x: stageScreen.minX - 40, y: stageScreen.minY - 40)

        controller.updatePointerHoverCursor(at: nwPoint)
        XCTAssertTrue(controller.hasCustomResizeCursor)

        controller.updatePointerHoverCursor(at: outsidePoint)
        XCTAssertFalse(controller.hasCustomResizeCursor)
        XCTAssertEqual(NSCursor.current, NSCursor.arrow)

        controller.updatePointerHoverCursor(at: nwPoint)
        XCTAssertTrue(controller.hasCustomResizeCursor)

        controller.setResizeMode(false)
        XCTAssertFalse(controller.hasCustomResizeCursor)
        XCTAssertEqual(NSCursor.current, NSCursor.arrow)
    }
}

// MARK: - T10-03 Integrated: PanelAndAlphaHitTests

@MainActor
final class PanelAndAlphaHitTests: XCTestCase {
    func testIntegratedResizeOverlayAndFullscreenActivationGuard() async {
        _ = NSApplication.shared
        let suite = "com.megumin.desktop-pet.int.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suite)!
        defer { UserDefaults().removePersistentDomain(forName: suite) }

        let controller = makeTestController(defaults: defaults, prefix: "int.")
        defer { controller.shutdown() }

        // Overlay starts hidden, passes hitTest through, and computes 8 distinct handle centers.
        XCTAssertTrue(controller.resizeOverlayView.isHidden)
        XCTAssertNil(controller.resizeOverlayView.hitTest(CGPoint(x: 10, y: 10)))
        let centers = ResizeHandlesOverlayView.handleCenters(in: CGRect(x: 0, y: 0, width: 420, height: 630))
        XCTAssertEqual(centers.count, 8)

        // Monitor masks never include keyboard event bits (rawValue 1<<10, 1<<11).
        let keyboardDownBit: UInt64 = 1 << 10
        let keyboardUpBit: UInt64 = 1 << 11
        XCTAssertEqual(AlphaHitMaskTracker.globalEventMask.rawValue & (keyboardDownBit | keyboardUpBit), 0)
        XCTAssertEqual(AlphaHitMaskTracker.localEventMask.rawValue & (keyboardDownBit | keyboardUpBit), 0)

        // Fullscreen frontmost app suppresses `NSApp.activate()` to avoid jumping Spaces.
        var selfActivateCalls = 0
        controller.selfActivator = { selfActivateCalls += 1 }
        controller.fullscreenAppChecker = { _ in true }
        controller.setInputFocused(true)
        XCTAssertEqual(selfActivateCalls, 0)
        controller.setInputFocused(false)

        controller.fullscreenAppChecker = { _ in false }
        controller.setInputFocused(true)
        XCTAssertEqual(selfActivateCalls, 1)
        controller.setInputFocused(false)

        // IME owner detection helper.
        XCTAssertTrue(PetPanelController.isIMECandidateWindow(ownerName: "SCIM_Extension", layer: 20))
        XCTAssertFalse(PetPanelController.isIMECandidateWindow(ownerName: "SCIM_Extension", layer: 0))
        XCTAssertFalse(PetPanelController.isIMECandidateWindow(ownerName: "Finder", layer: 20))

        // Resize mode toggles overlay and auto-dismisses after idle timeout.
        var resizeEvents: [Bool] = []
        controller.onResizeModeChanged = { resizeEvents.append($0) }
        controller.resizeAutoDismissSeconds = 0.08
        controller.setResizeMode(true)
        XCTAssertTrue(controller.isResizeModeActive)
        XCTAssertFalse(controller.resizeOverlayView.isHidden)
        XCTAssertTrue(controller.tracker.isResizeModeActive)

        try? await Task.sleep(for: .milliseconds(200))
        XCTAssertFalse(controller.isResizeModeActive)
        XCTAssertTrue(controller.resizeOverlayView.isHidden)
        XCTAssertEqual(resizeEvents, [true, false])

        // `cancelOperation` and outside click both exit resize mode cleanly.
        controller.resizeAutoDismissSeconds = 10.0
        controller.setResizeMode(true)
        controller.panel.cancelOperation(nil)
        XCTAssertFalse(controller.isResizeModeActive)

        controller.setResizeMode(true)
        controller.handleOutsideClick(at: CGPoint(x: 0, y: 0))
        XCTAssertFalse(controller.isResizeModeActive)

        // `restoreInputFocusIfNeeded` only activates when `allowsKeyStatus == true`.
        selfActivateCalls = 0
        controller.restoreInputFocusIfNeeded()
        XCTAssertEqual(selfActivateCalls, 0)
        controller.setInputFocused(true)
        XCTAssertEqual(selfActivateCalls, 1)
        controller.restoreInputFocusIfNeeded()
        XCTAssertEqual(selfActivateCalls, 2)
        controller.setInputFocused(false)
    }

    func testAC07EdgeClampingContinuityAndCardScreenContainment() {
        let macbook = PetScreenMetrics(
            frame: CGRect(x: 0, y: 0, width: 1512, height: 982),
            visibleFrame: CGRect(x: 0, y: 84, width: 1512, height: 865),
            safeAreaTop: 32
        )
        let bigScreen = PetScreenMetrics(
            frame: CGRect(x: 0, y: 0, width: 2560, height: 1440),
            visibleFrame: CGRect(x: 0, y: 60, width: 2560, height: 1350),
            safeAreaTop: 0
        )
        let bounds = NormalizedCharacterBounds.defaultFullBody

        // 1. Center-screen 160x240 preserves exact Task 11 geometry (`panelW=364, stageLeft=102, charCenterX=182`).
        let centerSmall = PetPanelGeometry.computeViewportLayout(
            characterSize: CGSize(width: 160, height: 240),
            footAnchor: CGPoint(x: 756, y: 120),
            characterBounds: bounds,
            screens: [macbook]
        )
        XCTAssertEqual(centerSmall.panelFrame.width, 364.0, accuracy: 1e-4)
        XCTAssertEqual(centerSmall.stageLeft, 102.0, accuracy: 1e-4)
        XCTAssertEqual(centerSmall.charCenterX, 182.0, accuracy: 1e-4)

        // 2. Traverse all AC07 widths {160, 220, 363, 364, 365, 420, 720} at extreme left & right.
        let testWidths: [CGFloat] = [160, 220, 363, 364, 365, 420, 720]
        var leftLayouts: [CGFloat: PetViewportLayout] = [:]
        var rightLayouts: [CGFloat: PetViewportLayout] = [:]

        for charW in testWidths {
            let charH = charW / PetPanelGeometry.aspectRatio
            let screen = (charH > macbook.physicalToMenuHeight) ? bigScreen : macbook

            let left = PetPanelGeometry.computeViewportLayout(
                characterSize: CGSize(width: charW, height: charH),
                footAnchor: CGPoint(x: -500, y: 80),
                characterBounds: bounds,
                screens: [screen]
            )
            let right = PetPanelGeometry.computeViewportLayout(
                characterSize: CGSize(width: charW, height: charH),
                footAnchor: CGPoint(x: screen.frame.maxX + 500, y: 80),
                characterBounds: bounds,
                screens: [screen]
            )
            leftLayouts[charW] = left
            rightLayouts[charW] = right

            // Visible character shoulders dock flush at screen edges across ALL sizes.
            XCTAssertEqual(left.characterScreenRect.minX, screen.frame.minX, accuracy: 1e-4, "left shoulder charW=\(charW)")
            XCTAssertEqual(right.characterScreenRect.maxX, screen.frame.maxX, accuracy: 1e-4, "right shoulder charW=\(charW)")

            // Both 340px mini input bar (half=170) & 336px bubble/L2 cards (half=168) stay 100% inside [minX+8, maxX-8].
            for (tag, layout) in [("left", left), ("right", right)] {
                let uiScreenCenterX = layout.panelFrame.minX + layout.charCenterX
                XCTAssertGreaterThanOrEqual(uiScreenCenterX - 170.0, screen.frame.minX + 8.0 - 1e-4, "\(tag) 340px left edge charW=\(charW)")
                XCTAssertLessThanOrEqual(uiScreenCenterX + 170.0, screen.frame.maxX - 8.0 + 1e-4, "\(tag) 340px right edge charW=\(charW)")
                XCTAssertGreaterThanOrEqual(uiScreenCenterX - 168.0, screen.frame.minX + 8.0 - 1e-4, "\(tag) 336px left edge charW=\(charW)")
                XCTAssertLessThanOrEqual(uiScreenCenterX + 168.0, screen.frame.maxX - 8.0 + 1e-4, "\(tag) 336px right edge charW=\(charW)")
            }
        }

        // 3. Zero discontinuity across charW = 363 -> 364 -> 365pt (< 1.5pt).
        for (tag, map) in [("left", leftLayouts), ("right", rightLayouts)] {
            let l363 = map[363]!
            let l364 = map[364]!
            let l365 = map[365]!
            XCTAssertLessThan(abs(l364.panelFrame.minX - l363.panelFrame.minX), 1.5, "\(tag) panelMinX 363->364")
            XCTAssertLessThan(abs(l365.panelFrame.minX - l364.panelFrame.minX), 1.5, "\(tag) panelMinX 364->365")
            XCTAssertLessThan(abs(l364.characterStageScreenFrame.minX - l363.characterStageScreenFrame.minX), 1.5, "\(tag) stageMinX 363->364")
            XCTAssertLessThan(abs(l365.characterStageScreenFrame.minX - l364.characterStageScreenFrame.minX), 1.5, "\(tag) stageMinX 364->365")
            let c363 = l363.panelFrame.minX + l363.charCenterX
            let c364 = l364.panelFrame.minX + l364.charCenterX
            let c365 = l365.panelFrame.minX + l365.charCenterX
            XCTAssertLessThan(abs(c364 - c363), 1.5, "\(tag) uiCenterX 363->364")
            XCTAssertLessThan(abs(c365 - c364), 1.5, "\(tag) uiCenterX 364->365")
        }

        // 4. Direct ScreenSafeEnvelopeMath verification at 720pt on 1512pt screen.
        let env720Left = ScreenSafeEnvelopeMath.computeHorizontalEnvelope(
            stageMinX: -720.0 * 0.22,
            charW: 720.0,
            charBoundsMinX: 0.22,
            charBoundsMaxX: 0.78,
            screenMinX: 0.0,
            screenMaxX: 1512.0
        )
        let center720ScreenX = env720Left.panelMinX + env720Left.uiCenterX
        XCTAssertGreaterThanOrEqual(center720ScreenX - 170.0, 8.0 - 1e-4)
        XCTAssertLessThanOrEqual(center720ScreenX + 170.0, 1504.0 + 1e-4)

        // 5. Narrow-screen (< 364pt) verification: uiSpan shrinks to screenW (320pt) without negative panel drift.
        let envNarrow = ScreenSafeEnvelopeMath.computeHorizontalEnvelope(
            stageMinX: 80.0,
            charW: 160.0,
            charBoundsMinX: 0.22,
            charBoundsMaxX: 0.78,
            screenMinX: 0.0,
            screenMaxX: 320.0
        )
        XCTAssertEqual(envNarrow.panelMinX, 0.0, accuracy: 1e-4)
        XCTAssertEqual(envNarrow.panelW, 320.0, accuracy: 1e-4)
        XCTAssertEqual(envNarrow.stageLeft, 80.0, accuracy: 1e-4)
        XCTAssertEqual(envNarrow.uiCenterX, 160.0, accuracy: 1e-4)
        let narrowHalfCard = min(170.0, (envNarrow.panelW - 16.0) * 0.5)
        let narrowCenterScreenX = envNarrow.panelMinX + envNarrow.uiCenterX
        XCTAssertGreaterThanOrEqual(narrowCenterScreenX - narrowHalfCard, 8.0 - 1e-4)
        XCTAssertLessThanOrEqual(narrowCenterScreenX + narrowHalfCard, 312.0 + 1e-4)
    }

    func testAC08LiveStageRectOverrideZeroLatencyHitAndZeroDragReleaseJump() {
        _ = NSApplication.shared
        let suite = "com.megumin.desktop-pet.ac08.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: suite)!
        defer { UserDefaults().removePersistentDomain(forName: suite) }

        let macbook = PetScreenMetrics(
            frame: CGRect(x: 0, y: 0, width: 1512, height: 982),
            visibleFrame: CGRect(x: 0, y: 84, width: 1512, height: 865),
            safeAreaTop: 32
        )
        defaults.set(420.0, forKey: "ac08.character.w")
        defaults.set(630.0, forKey: "ac08.character.h")
        defaults.set(756.0, forKey: "ac08.foot.x")
        defaults.set(120.0, forKey: "ac08.foot.y")

        let controller = makeTestController(defaults: defaults, prefix: "ac08.")
        defer { controller.shutdown() }
        controller.screensProvider = { [macbook] }
        controller.mainScreenProvider = { macbook }
        controller.clampFrameToVisibleScreens(persist: false)

        // Feed a full-opaque alpha mask whose `snap.stageRect` reflects the OLD 420x630 layout.
        let fullOpaqueBytes = [UInt8](repeating: 0xFF, count: PetConstants.alphaMaskByteLength)
        let oldStageRect = controller.currentLayout.normalizedStageRect
        XCTAssertTrue(controller.handleAlphaMaskUpdate([
            "cols": 96,
            "rows": 144,
            "maskB64": Data(fullOpaqueBytes).base64EncodedString(),
            "hash": 0xCAFE_BABE as UInt32,
            "nonZeroCount": 96 * 144,
            "hitRatio": 1.0,
            "stageRect": ["x": oldStageRect.x, "y": oldStageRect.y, "w": oldStageRect.w, "h": oldStageRect.h],
            "fallbackUsed": false,
        ]))

        // Shrink 420 -> 160pt WITHOUT sending any new async JS `alphaMaskUpdate`!
        controller.applyFootAnchoredScale(160.0 / 420.0)
        XCTAssertEqual(controller.characterSize.width, 160.0, accuracy: 1e-3)
        XCTAssertEqual(controller.tracker.liveStageRectOverride, controller.currentLayout.normalizedStageRect)

        // Synchronously (0ms before JS responds): center of new 160x240 stage hits `.characterBody`,
        // while outer left/right padding inside the 364pt panel immediately passes through as `.transparent`!
        let newPanel = controller.panel.frame
        let newStageScreen = controller.currentLayout.characterStageScreenFrame
        let hitNewStage = controller.tracker.evaluate(
            screenPoint: CGPoint(x: newStageScreen.midX, y: newStageScreen.midY),
            panelFrame: newPanel
        )
        XCTAssertEqual(hitNewStage.kind, .characterBody)
        XCTAssertFalse(hitNewStage.shouldIgnoreMouse)

        let leftPaddingPoint = CGPoint(x: newPanel.minX + 12.0, y: newStageScreen.midY)
        XCTAssertFalse(newStageScreen.contains(leftPaddingPoint))
        let missOldRegion = controller.tracker.evaluate(screenPoint: leftPaddingPoint, panelFrame: newPanel)
        XCTAssertEqual(missOldRegion.kind, .transparent)
        XCTAssertTrue(missOldRegion.shouldIgnoreMouse)

        // Drag across left edge and bubble-flip threshold -> `.leftMouseUp` (`endCharacterMove`) has 0.0pt jump!
        var layoutNotifications = 0
        controller.onViewportLayoutChanged = { _ in layoutNotifications += 1 }
        let startDragPt = CGPoint(x: 900, y: 200)
        controller.beginCharacterMove(at: startDragPt)

        // Pure mid-screen translation on the same half of screen (`x: 756 -> 786`, no size/stageLeft/placement change)
        // avoids redundant WebView layout messages.
        controller.updateCharacterMove(to: CGPoint(x: 930, y: 210))
        XCTAssertEqual(layoutNotifications, 0)

        // Drag all the way to extreme left edge and near top menu bar (triggers stageLeft & sideRight flip live).
        let finalDragPt = CGPoint(x: -100, y: 820)
        controller.updateCharacterMove(to: finalDragPt)
        XCTAssertGreaterThan(layoutNotifications, 0)

        let panelBeforeRelease = controller.panel.frame
        let stageBeforeRelease = controller.currentLayout.characterStageScreenFrame
        let charBeforeRelease = controller.currentLayout.characterScreenRect

        controller.endCharacterMove(at: finalDragPt)

        let panelAfterRelease = controller.panel.frame
        let stageAfterRelease = controller.currentLayout.characterStageScreenFrame
        let charAfterRelease = controller.currentLayout.characterScreenRect

        XCTAssertEqual(panelAfterRelease.minX, panelBeforeRelease.minX, accuracy: 1e-6)
        XCTAssertEqual(panelAfterRelease.minY, panelBeforeRelease.minY, accuracy: 1e-6)
        XCTAssertEqual(panelAfterRelease.width, panelBeforeRelease.width, accuracy: 1e-6)
        XCTAssertEqual(panelAfterRelease.height, panelBeforeRelease.height, accuracy: 1e-6)
        XCTAssertEqual(stageAfterRelease.minX, stageBeforeRelease.minX, accuracy: 1e-6)
        XCTAssertEqual(stageAfterRelease.minY, stageBeforeRelease.minY, accuracy: 1e-6)
        XCTAssertEqual(charAfterRelease.minX, charBeforeRelease.minX, accuracy: 1e-6)
        XCTAssertEqual(charAfterRelease.minY, charBeforeRelease.minY, accuracy: 1e-6)
    }

    func testAC09HeightCappedDualCardAutoSidePlacementZeroTopClipping() {
        // 1512x982 screen with visibleFrame.height == 949 (33pt menu bar, no dock) & docked variant (same 949pt ceiling).
        let screensToTest: [PetScreenMetrics] = [
            PetScreenMetrics(
                frame: CGRect(x: 0, y: 0, width: 1512, height: 982),
                visibleFrame: CGRect(x: 0, y: 0, width: 1512, height: 949),
                safeAreaTop: 32
            ),
            PetScreenMetrics(
                frame: CGRect(x: 0, y: 0, width: 1512, height: 982),
                visibleFrame: CGRect(x: 0, y: 84, width: 1512, height: 865),
                safeAreaTop: 32
            ),
        ]
        let bounds = NormalizedCharacterBounds.defaultFullBody

        for screen in screensToTest {
            for charH in [CGFloat(780), CGFloat(795), CGFloat(808)] {
                let charW = charH * PetPanelGeometry.aspectRatio
                let layout = PetPanelGeometry.computeViewportLayout(
                    characterSize: CGSize(width: charW, height: charH),
                    footAnchor: CGPoint(x: 756, y: 0),
                    characterBounds: bounds,
                    screens: [screen]
                )
                XCTAssertLessThan(layout.panelFrame.minY, 0.0, "Feet-docked charH=\(charH) has negative panelMinY")
                XCTAssertEqual(layout.panelFrame.height, 949.0, accuracy: 1e-4, "Panel capped at 949pt for charH=\(charH)")
                XCTAssertNotEqual(layout.bubblePlacement, .aboveHat, "charH=\(charH) must auto-switch to side placement to avoid 20px top clip")
                if layout.bubblePlacement == .sideLeft {
                    XCTAssertGreaterThanOrEqual(layout.stageLeft, PetPanelGeometry.sideBubbleMinClearancePt, "charH=\(charH)")
                } else {
                    XCTAssertEqual(layout.bubblePlacement, .sideRight)
                    let rightClearance = layout.panelFrame.width - (layout.stageLeft + layout.characterSize.width)
                    XCTAssertGreaterThanOrEqual(rightClearance, PetPanelGeometry.sideBubbleMinClearancePt, "charH=\(charH)")
                }
            }

            // Default 420x630 at footAnchor.y = 0 still has >= 228pt headroom and stays `.aboveHat`.
            let defaultLayout = PetPanelGeometry.computeViewportLayout(
                characterSize: CGSize(width: 420, height: 630),
                footAnchor: CGPoint(x: 756, y: 0),
                characterBounds: bounds,
                screens: [screen]
            )
            XCTAssertEqual(defaultLayout.bubblePlacement, .aboveHat)
            XCTAssertGreaterThanOrEqual(defaultLayout.hatTopPx, PetPanelGeometry.requiredAboveHatHeadroomPt)
        }
    }
}

extension PanelAndAlphaHitTests {
    func testDragKeepsLocalStageAcrossScreenCenterInputAndMaskChanges() {
        let suite = "com.megumin.drag.\(UUID())"
        let defaults = UserDefaults(suiteName: suite)!
        defer { defaults.removePersistentDomain(forName: suite) }
        let screen = PetScreenMetrics(
            frame: CGRect(x: 0, y: 0, width: 1512, height: 982),
            visibleFrame: CGRect(x: 0, y: 84, width: 1512, height: 865))
        defaults.set(420.0, forKey: "drag.character.w")
        defaults.set(630.0, forKey: "drag.character.h")
        defaults.set(556.0, forKey: "drag.foot.x")
        defaults.set(345.0, forKey: "drag.foot.y")
        let c = makeTestController(defaults: defaults, prefix: "drag.")
        defer { c.shutdown() }
        c.screensProvider = { [screen] }
        c.mainScreenProvider = { screen }
        c.clampFrameToVisibleScreens(persist: false)
        let first = c.currentLayout
        XCTAssertEqual(first.bubblePlacement, .sideRight)
        var travel = CGSize.zero
        var samples = 0
        c.onCharacterMoved = {
            travel.width += $0.width
            travel.height += $0.height
            samples += 1
        }
        c.beginCharacterMove(at: .zero)
        for step in 1...100 {
            let point = CGPoint(x: step * 4, y: 0)
            c.updateCharacterMove(to: point)
            if step == 49 {
                c.setInputFocused(true)
                let bytes = Data(repeating: 0xff, count: PetConstants.alphaMaskByteLength)
                XCTAssertTrue(c.handleAlphaMaskUpdate([
                    "cols": 96, "rows": 144, "hash": 8848, "maskB64": bytes.base64EncodedString(),
                    "characterBounds": ["minX": 0.16, "minY": 0.01, "maxX": 0.89, "maxY": 0.74],
                    "uiRects": [["id": "petMiniInputBar", "x": 0.4, "y": 0.6, "w": 0.2, "h": 0.35]],
                ]))
                XCTAssertEqual(c.tracker.evaluate(screenPoint: CGPoint(x: c.panel.frame.midX, y: c.panel.frame.minY + 90),
                                                  panelFrame: c.panel.frame).kind, .lockedDragOrResize)
            }
            let layout = c.currentLayout
            XCTAssertEqual(layout.panelFrame.size, first.panelFrame.size)
            XCTAssertEqual(layout.stageFrameInPanel, first.stageFrameInPanel)
            XCTAssertEqual(layout.characterBounds, first.characterBounds)
            XCTAssertEqual(layout.characterStageScreenFrame.minX, first.characterStageScreenFrame.minX + point.x, accuracy: 0.01)
            XCTAssertEqual(layout.characterStageScreenFrame.minY, first.characterStageScreenFrame.minY, accuracy: 0.01)
        }
        XCTAssertEqual(c.currentLayout.bubblePlacement, .sideLeft)
        c.endCharacterMove(at: CGPoint(x: 400, y: 0))
        XCTAssertFalse(c.tracker.isDraggingPanel)
        XCTAssertEqual(samples, 100)
        XCTAssertEqual(travel, CGSize(width: 400, height: 0))
        c.beginCharacterMove(at: .zero)
        c.updateCharacterMove(to: CGPoint(x: 0, y: -2000))
        let countAtEdge = samples
        c.endCharacterMove(at: CGPoint(x: 0, y: -2500))
        XCTAssertEqual(samples, countAtEdge)
        XCTAssertEqual(c.currentLayout.characterScreenRect.minY, 0, accuracy: 0.01)
        XCTAssertEqual(c.currentLayout.stageFrameInPanel, first.stageFrameInPanel)
        XCTAssertGreaterThanOrEqual(c.currentLayout.panelFrame.minY + c.currentLayout.safeBottomInsetPt, screen.visibleFrame.minY + 88)
    }

    func testImeWindowLevelIsTemporaryAndRespectsPinChanges() {
        let suite = "com.megumin.ime.\(UUID())"
        let defaults = UserDefaults(suiteName: suite)!
        defer { defaults.removePersistentDomain(forName: suite) }
        let c = makeTestController(defaults: defaults, prefix: "level.")
        let pid = ProcessInfo.processInfo.processIdentifier
        XCTAssertTrue(PetPanelController.isIMECandidateWindow(ownerName: "惠惠桌宠", layer: 20, ownerPID: pid))
        XCTAssertTrue(PetPanelController.shouldIgnoreExternalWindowClick(suppressOutsideClick: false, windowLevel: .init(rawValue: 20)))
        XCTAssertFalse(PetPanelController.isIMECandidateWindow(ownerName: "Other", layer: 20, ownerPID: pid + 1))
        XCTAssertFalse(PetPanelController.isIMECandidateWindow(ownerName: "惠惠桌宠", layer: 25, ownerPID: pid))
        defer { c.shutdown() }
        let initial = c.currentLayout.characterStageScreenFrame
        XCTAssertEqual(c.panel.level, .statusBar)
        c.setInputFocused(true)
        c.setInputFocused(true)
        XCTAssertEqual(c.panel.level, .normal)
        XCTAssertEqual(c.currentLayout.characterStageScreenFrame, initial)
        c.setAlwaysOnTop(false)
        c.setAlwaysOnTop(true)
        XCTAssertEqual(c.panel.level, .normal)
        c.setInputFocused(false)
        XCTAssertEqual(c.panel.level, .statusBar)
        c.setAlwaysOnTop(false)
        c.setInputFocused(true)
        c.setInputFocused(false)
        XCTAssertEqual(c.panel.level, .normal)
        XCTAssertFalse(c.isAlwaysOnTop)
    }
}
