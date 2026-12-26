import AppKit
import CoreGraphics
import CoreText
import Foundation
import XCTest
@testable import MeguminDesktopPet

// MARK: - Shared Test Doubles

struct RecordedHTTPRequest: Sendable {
    let method: String
    let path: String
    let bodyData: Data
    let timeout: TimeInterval
}

final class PerceptionHTTPClient: PetHTTPClientProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var _requests: [RecordedHTTPRequest] = []
    private var handlers: [String: @Sendable (Data) -> (Int, Data)] = [:]
    private var defaultResponse: (Int, Data) = (200, Data(#"{"ok":true}"#.utf8))

    var requests: [RecordedHTTPRequest] {
        lock.withLock { _requests }
    }

    func requests(forPath path: String) -> [RecordedHTTPRequest] {
        lock.withLock { _requests.filter { $0.path == path } }
    }

    func clearRequests() {
        lock.withLock { _requests.removeAll() }
    }

    func setHandler(forPath path: String, handler: @escaping @Sendable (Data) -> (Int, Data)) {
        lock.withLock { handlers[path] = handler }
    }

    func setDefaultResponse(status: Int, body: String) {
        lock.withLock { defaultResponse = (status, Data(body.utf8)) }
    }

    func get(url: URL, timeout: TimeInterval) async throws -> (Int, Data) {
        return lock.withLock {
            _requests.append(RecordedHTTPRequest(method: "GET", path: url.path, bodyData: Data(), timeout: timeout))
            return defaultResponse
        }
    }

    func postJSON(url: URL, bodyData: Data, timeout: TimeInterval) async throws -> (Int, Data) {
        let (handler, fallback) = lock.withLock { () -> ((@Sendable (Data) -> (Int, Data))?, (Int, Data)) in
            _requests.append(RecordedHTTPRequest(method: "POST", path: url.path, bodyData: bodyData, timeout: timeout))
            return (handlers[url.path], defaultResponse)
        }
        return handler?(bodyData) ?? fallback
    }
}

final class MockFrontmostContextProvider: FrontmostContextProviderProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var app: FrontmostAppInfo
    private var idle: TimeInterval

    init(
        app: FrontmostAppInfo = FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: "ScreenPerceptionEngine.swift",
            category: "ide",
            isFullscreen: false
        ),
        idle: TimeInterval = 1.0
    ) {
        self.app = app
        self.idle = idle
    }

    func set(app: FrontmostAppInfo? = nil, idle: TimeInterval? = nil) {
        lock.withLock {
            if let app { self.app = app }
            if let idle { self.idle = idle }
        }
    }

    func currentFrontmostApp() async -> FrontmostAppInfo {
        lock.withLock { app }
    }

    func hidIdleSeconds() async -> TimeInterval {
        lock.withLock { idle }
    }
}

final class MockScreenCaptureProvider: ScreenCaptureProviderProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var permitted: Bool
    private var requestGrantResult: Bool
    private var nextImage: CGImage
    private var nextError: (any Error)?
    private var _captureCalls = 0
    private var captureHook: (@Sendable () async -> Void)?

    func onCapture(_ hook: @escaping @Sendable () async -> Void) {
        lock.withLock { captureHook = hook }
    }
    private var _requestCalls = 0
    private var _invalidationCalls = 0
    private var _recordedMaxLongEdges: [Int] = []

    init(
        permitted: Bool = true,
        requestGrantResult: Bool = false,
        image: CGImage = makeSolidImage(width: 128, height: 72, gray: 0)
    ) {
        self.permitted = permitted
        self.requestGrantResult = requestGrantResult
        self.nextImage = image
    }

    var captureCalls: Int { lock.withLock { _captureCalls } }
    var requestCalls: Int { lock.withLock { _requestCalls } }
    var invalidationCalls: Int { lock.withLock { _invalidationCalls } }
    var recordedMaxLongEdges: [Int] { lock.withLock { _recordedMaxLongEdges } }

    func setPermitted(_ value: Bool) { lock.withLock { permitted = value } }
    func setRequestGrantResult(_ value: Bool) { lock.withLock { requestGrantResult = value } }
    func setImage(_ image: CGImage) { lock.withLock { nextImage = image } }
    func setError(_ error: (any Error)?) { lock.withLock { nextError = error } }

    func hasPermission() -> Bool {
        lock.withLock { permitted }
    }

    func requestPermissionOnce() -> Bool {
        lock.withLock {
            _requestCalls += 1
            if requestGrantResult { permitted = true }
            return requestGrantResult
        }
    }

    func captureSingleFrame(maxLongEdge: Int) async throws -> CGImage {
        let hook = lock.withLock { captureHook }
        await hook?()
        return try lock.withLock {
            _captureCalls += 1
            _recordedMaxLongEdges.append(maxLongEdge)
            if let nextError { throw nextError }
            return nextImage
        }
    }

    func invalidateFilterCache() {
        lock.withLock { _invalidationCalls += 1 }
    }
}

final class MockOCRProvider: OCRProviderProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var nextResult: OCRResult
    private var _callCount = 0
    private var _recordedSpeeds: [OCRRecognitionSpeed] = []

    init(result: OCRResult = OCRResult(text: "func sampleCode() { let greeting = \"hello world from swift\" }", charCount: 59, charDensity: 0.6)) {
        self.nextResult = result
    }

    var callCount: Int { lock.withLock { _callCount } }
    var recordedSpeeds: [OCRRecognitionSpeed] { lock.withLock { _recordedSpeeds } }

    func setResult(_ result: OCRResult) {
        lock.withLock { nextResult = result }
    }

    func recognizeText(in image: CGImage) async throws -> OCRResult {
        try await recognizeText(in: image, speed: .accurate)
    }

    func recognizeText(in image: CGImage, speed: OCRRecognitionSpeed) async throws -> OCRResult {
        _ = image
        return lock.withLock {
            _callCount += 1
            _recordedSpeeds.append(speed)
            return nextResult
        }
    }
}

final class MockClock: ClockProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var currentDate: Date
    private var fixedHourMinute: (Int, Int)?
    private var calendar: Calendar

    init(date: Date = Date(timeIntervalSince1970: 1_765_800_000), hourMinute: (Int, Int)? = (14, 0)) {
        self.currentDate = date
        self.fixedHourMinute = hourMinute
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(secondsFromGMT: 0) ?? .current
        self.calendar = cal
    }

    var now: Date { lock.withLock { currentDate } }

    func advance(by seconds: TimeInterval) {
        lock.withLock { currentDate = currentDate.addingTimeInterval(seconds) }
    }

    func set(date: Date, hourMinute: (Int, Int)? = nil) {
        lock.withLock {
            currentDate = date
            if let hourMinute { fixedHourMinute = hourMinute }
        }
    }

    func setHourMinute(_ hm: (Int, Int)) {
        lock.withLock { fixedHourMinute = hm }
    }

    func hourMinute(of date: Date) -> (hour: Int, minute: Int) {
        lock.withLock {
            if let fixedHourMinute { return fixedHourMinute }
            let c = calendar.dateComponents([.hour, .minute], from: date)
            return (c.hour ?? 0, c.minute ?? 0)
        }
    }
}

private final class CounterBox: @unchecked Sendable {
    private let lock = NSLock()
    private var _value = 0
    var value: Int { lock.withLock { _value } }
    func increment() { lock.withLock { _value += 1 } }
}

func makeTestConfig() -> PetRuntimeConfig {
    PetRuntimeConfig(
        studioPort: 18790,
        ttsPort: 18761,
        repoRoot: URL(fileURLWithPath: "/tmp/megumin-test-repo", isDirectory: true)
    )
}

func makeSolidImage(width: Int, height: Int, gray: UInt8) -> CGImage {
    let colorSpace = CGColorSpaceCreateDeviceGray()
    let ctx = CGContext(
        data: nil,
        width: width,
        height: height,
        bitsPerComponent: 8,
        bytesPerRow: width,
        space: colorSpace,
        bitmapInfo: CGImageAlphaInfo.none.rawValue
    )!
    let value = CGFloat(gray) / 255.0
    ctx.setFillColor(gray: value, alpha: 1.0)
    ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
    return ctx.makeImage()!
}

private func makeTextImage(text: String, width: Int = 800, height: Int = 220, fontSize: CGFloat = 52) -> CGImage {
    let colorSpace = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()
    let ctx = CGContext(
        data: nil,
        width: width,
        height: height,
        bitsPerComponent: 8,
        bytesPerRow: 0,
        space: colorSpace,
        bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue
    )!
    ctx.setFillColor(red: 1, green: 1, blue: 1, alpha: 1)
    ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))

    let font = CTFontCreateWithName("Helvetica-Bold" as CFString, fontSize, nil)
    let attrs: [NSAttributedString.Key: Any] = [
        .font: font,
        .foregroundColor: CGColor(red: 0, green: 0, blue: 0, alpha: 1),
    ]
    let attrString = NSAttributedString(string: text, attributes: attrs)
    let line = CTLineCreateWithAttributedString(attrString)
    let bounds = CTLineGetBoundsWithOptions(line, .useOpticalBounds)
    let x = (CGFloat(width) - bounds.width) / 2.0
    let y = (CGFloat(height) - bounds.height) / 2.0 - bounds.origin.y
    ctx.textMatrix = .identity
    ctx.textPosition = CGPoint(x: x, y: y)
    CTLineDraw(line, ctx)
    return ctx.makeImage()!
}

func decodeJSONDict(_ data: Data) throws -> [String: Any] {
    try XCTUnwrap(JSONSerialization.jsonObject(with: data, options: []) as? [String: Any])
}

func tempImageFilesSnapshot() -> Set<String> {
    let tmpURL = FileManager.default.temporaryDirectory
    guard let items = try? FileManager.default.contentsOfDirectory(atPath: tmpURL.path) else {
        return []
    }
    let imageExts: Set<String> = ["jpg", "jpeg", "png", "webp", "bmp", "tiff"]
    return Set(items.filter { imageExts.contains(($0 as NSString).pathExtension.lowercased()) })
}

// MARK: - 1. AC09: ScreenPerceptionAndRedactionTests

final class ScreenPerceptionAndRedactionTests: XCTestCase {
    func testAppCategoryClassifierCoversAllTwelveCategoriesAndBrowserHints() {
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.apple.dt.Xcode", appName: "Xcode"), .ide)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.googlecode.iterm2", appName: "iTerm2"), .terminal)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.apple.Safari", appName: "Safari", windowTitle: "Apple Documentation"), .browser)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.apple.iWork.Pages", appName: "Pages"), .office)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "jp.co.celsys.CLIPSTUDIOPAINT", appName: "Clip Studio Paint"), .drawing)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.apple.Preview", appName: "Preview"), .imageViewer)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.valvesoftware.steam", appName: "Steam"), .game)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.colliderli.iina", appName: "IINA"), .video)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.tencent.xinWeChat", appName: "WeChat"), .chat)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.tapbots.Ivory", appName: "Ivory"), .social)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.apple.AppStore", appName: "App Store"), .shopping)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.example.unknown", appName: "RandomTool"), .other)

        // Browser title hints
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.google.Chrome", windowTitle: "Konosuba EP01 - Bilibili"), .video)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.google.Chrome", windowTitle: "Swift Tutorial - YouTube"), .video)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.apple.Safari", windowTitle: "Netflix - Watch TV"), .video)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.google.Chrome", windowTitle: "机械键盘 - 淘宝网 Taobao"), .shopping)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.google.Chrome", windowTitle: "Amazon.com: GPU"), .shopping)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.google.Chrome", windowTitle: "京东 JD.COM"), .shopping)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "company.thebrowser.Browser", windowTitle: "Home / X"), .social)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "company.thebrowser.Browser", windowTitle: "r/swift - Reddit"), .social)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "company.thebrowser.Browser", windowTitle: "Design System - Figma"), .drawing)
        XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.google.Chrome", windowTitle: "apple/swift - GitHub"), .browser)
    }

    func testSelfWindowExclusionHelperAlwaysExcludesPetBundleAndSelfPID() {
        let selfPID: Int32 = 4242
        let apps: [ScreenCaptureFilterHelper.ShareableAppDescriptor] = [
            .init(bundleIdentifier: PetConstants.bundleIdentifier, processID: 1001),
            .init(bundleIdentifier: "com.other.helper", processID: selfPID),
            .init(bundleIdentifier: PetConstants.bundleIdentifier, processID: selfPID),
            .init(bundleIdentifier: "com.apple.dt.Xcode", processID: 2002),
            .init(bundleIdentifier: "com.google.Chrome", processID: 3003),
        ]
        let excluded = ScreenCaptureFilterHelper.excludedApplications(
            from: apps,
            selfBundleId: PetConstants.bundleIdentifier,
            selfPID: selfPID
        )
        XCTAssertEqual(excluded.count, 3)
        let alsoExcluded = ScreenCaptureFilterHelper.excludedApplications(
            from: apps, selfPID: selfPID, excludedBundleIds: ["com.apple.dt.Xcode"])
        XCTAssertEqual(alsoExcluded, excluded + [apps[3]])
        XCTAssertTrue(excluded.contains(.init(bundleIdentifier: "com.megumin.desktop-pet", processID: 1001)))
        XCTAssertTrue(excluded.contains(.init(bundleIdentifier: "com.other.helper", processID: selfPID)))
        XCTAssertTrue(excluded.contains(.init(bundleIdentifier: "com.megumin.desktop-pet", processID: selfPID)))
    }

    func testFrameDiffAnalyzerGridAndScores() {
        XCTAssertEqual(FrameDiffAnalyzer.gridWidth, 64)
        XCTAssertEqual(FrameDiffAnalyzer.gridHeight, 36)
        XCTAssertEqual(FrameDiffAnalyzer.staticFrameSkipThreshold, 0.015)

        let black = makeSolidImage(width: 256, height: 144, gray: 0)
        let white = makeSolidImage(width: 256, height: 144, gray: 255)
        let blackGrid = FrameDiffAnalyzer.lumaGrid(from: black)
        let whiteGrid = FrameDiffAnalyzer.lumaGrid(from: white)

        XCTAssertEqual(blackGrid.count, 2304)
        XCTAssertEqual(whiteGrid.count, 2304)
        XCTAssertEqual(FrameDiffAnalyzer.diffScore(previous: nil, current: blackGrid), 1.0)
        XCTAssertEqual(FrameDiffAnalyzer.diffScore(previous: [0, 1, 2], current: blackGrid), 1.0)
        XCTAssertEqual(FrameDiffAnalyzer.diffScore(previous: blackGrid, current: blackGrid), 0.0, accuracy: 0.0001)
        XCTAssertEqual(FrameDiffAnalyzer.diffScore(previous: blackGrid, current: whiteGrid), 1.0, accuracy: 0.0001)
    }

    func testStaticFrameSkipsOCRAndReusesCachedResult() async {
        let http = PerceptionHTTPClient()
        let img = makeSolidImage(width: 128, height: 72, gray: 80)
        let capture = MockScreenCaptureProvider(image: img)
        let ocr = MockOCRProvider(result: OCRResult(
            text: "This is cached OCR content with plenty of characters to avoid low-OCR escalation.",
            charCount: 81,
            charDensity: 1.2
        ))
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: capture,
            ocrProvider: ocr,
            clock: clock,
            initialMode: .L2
        )

        let first = await engine.runSampleTick()
        if case let .sampled(_, _, cacheHit, degraded) = first {
            XCTAssertFalse(cacheHit)
            XCTAssertFalse(degraded)
        } else {
            XCTFail("Expected .sampled on first tick, got \(first)")
        }
        XCTAssertEqual(ocr.callCount, 1)

        // Identical frame + unchanged window -> diff 0.0 < 0.015 -> skip OCR!
        clock.advance(by: 20)
        let second = await engine.runSampleTick()
        if case let .sampled(_, diff, cacheHit, _) = second {
            XCTAssertTrue(cacheHit)
            XCTAssertLessThan(diff, FrameDiffAnalyzer.staticFrameSkipThreshold)
        } else {
            XCTFail("Expected .sampled with cache hit, got \(second)")
        }
        XCTAssertEqual(ocr.callCount, 1)
        let hitCount = await engine.ocrCacheHitCount
        XCTAssertEqual(hitCount, 1)

        // Visually identical frame but slightly shifted brightness (>= 0.015) triggers OCR again
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 200))
        clock.advance(by: 20)
        _ = await engine.runSampleTick()
        XCTAssertEqual(ocr.callCount, 2)
    }

    func testVisionOCRProviderRecognizesSyntheticCrispText() async throws {
        let img = makeTextImage(text: "HELLO MEGUMIN 2026")
        let provider = VisionOCRProvider()
        let result = try await provider.recognizeText(in: img)
        XCTAssertGreaterThan(result.charCount, 0)
        XCTAssertGreaterThan(result.charDensity, 0)
        let upper = result.text.uppercased()
        XCTAssertTrue(upper.contains("HELLO") || upper.contains("MEGUMIN"), "Unexpected OCR: \(result.text)")
    }

    func testSecretRedactorRedactsAllPatternsAndPreservesNormalText() async throws {
        let skToken = "sk-AbCdEfGhIjKlMnOpQrStUv1234"
        let aizaToken = "AIzaSyDaGmWKa4JsXZ-HjGw7ISLn_3namBGewQe"
        let bearerToken = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.sig"
        let ghpToken = "ghp_1234567890abcdefghijklmnopqrstuv"
        let ghPat = "github_pat_11AAAAAA0123456789abcdef_XYZ1234567890"
        let xoxb = "xoxb-1234567890-abcdef123456"
        let pem = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n-----END PRIVATE KEY-----"
        let apiKeyAssign = "DEEPSEEK_API_KEY=dskey_9988776655443322"
        let passwordAssign = "password=MySuperSecret99"
        let highEntropy = "aB3dE9fG2hJ7kL5mN8pQ4rS6tU1vW0xY"
        let normal = "今天在写 Swift 6 桌面宠物代码，Progress looks great!"

        let raw = [
            normal, skToken, aizaToken, "Bearer \(bearerToken)", ghpToken, ghPat, xoxb,
            pem, apiKeyAssign, passwordAssign, highEntropy,
        ].joined(separator: "\n")

        let redacted = SecretRedactor.redact(raw)
        XCTAssertTrue(redacted.contains(normal))
        XCTAssertTrue(redacted.contains(SecretRedactor.placeholder))
        for secret in [skToken, aizaToken, bearerToken, ghpToken, ghPat, xoxb, "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC", "dskey_9988776655443322", "MySuperSecret99", highEntropy] {
            XCTAssertFalse(redacted.contains(secret), "Leaked secret: \(secret)")
        }

        // Verify engine redacts outbound /api/perception/screen payload
        let http = PerceptionHTTPClient()
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: ".env - \(skToken)",
            category: "ide",
            isFullscreen: false
        ))
        let ocr = MockOCRProvider(result: OCRResult(text: raw, charCount: raw.count, charDensity: 2.0))
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(),
            ocrProvider: ocr,
            clock: MockClock(),
            initialMode: .L1
        )
        _ = await engine.runSampleTick()
        let req = try XCTUnwrap(http.requests(forPath: "/api/perception/screen").first)
        let body = try decodeJSONDict(req.bodyData)
        let sentOCR = try XCTUnwrap(body["ocr_text"] as? String)
        let front = try XCTUnwrap(body["frontmost_app"] as? [String: Any])
        let sentTitle = try XCTUnwrap(front["window_title"] as? String)
        XCTAssertFalse(sentOCR.contains(skToken))
        XCTAssertFalse(sentTitle.contains(skToken))
        XCTAssertTrue(sentTitle.contains(SecretRedactor.placeholder))
        XCTAssertEqual(body["ocr_char_count"] as? Int, raw.count)
    }

    func testExcludedBundleIdsAndMissingPermissionDegradation() async throws {
        let http = PerceptionHTTPClient()
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.1password.1password",
            appName: "1Password",
            windowTitle: "Vault",
            category: "other",
            isFullscreen: false
        ))
        let capture = MockScreenCaptureProvider()
        let ocr = MockOCRProvider()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: capture,
            ocrProvider: ocr,
            clock: MockClock(),
            initialMode: .L2
        )

        // Default excludedBundleIds is empty per R10
        let defaultExcluded = await engine.excludedBundleIds
        XCTAssertTrue(defaultExcluded.isEmpty)

        await engine.setExcludedBundleIds(["com.1password.1password"])
        let excludedOutcome = await engine.runSampleTick()
        XCTAssertEqual(excludedOutcome, .excludedApp(bundleId: "com.1password.1password"))
        XCTAssertEqual(capture.captureCalls, 0)
        XCTAssertEqual(ocr.callCount, 0)
        XCTAssertTrue(http.requests.isEmpty)

        // Missing permission degrades cleanly to metadata-only without popping TCC dialog
        ctx.set(app: FrontmostAppInfo(
            bundleId: "com.apple.Safari",
            appName: "Safari",
            windowTitle: "Docs",
            category: "browser",
            isFullscreen: false
        ))
        capture.setPermitted(false)
        let degradedOutcome = await engine.runSampleTick()
        if case let .sampled(_, diff, _, degraded) = degradedOutcome {
            XCTAssertTrue(degraded)
            XCTAssertEqual(diff, 0.25, accuracy: 0.001)
        } else {
            XCTFail("Expected degraded .sampled, got \(degradedOutcome)")
        }
        XCTAssertEqual(capture.captureCalls, 0)
        XCTAssertEqual(capture.requestCalls, 0)
        let isDegraded = await engine.captureDegraded
        XCTAssertTrue(isDegraded)

        // requestScreenCapturePermissionIfNeeded prompts at most once
        _ = await engine.requestScreenCapturePermissionIfNeeded()
        _ = await engine.requestScreenCapturePermissionIfNeeded()
        XCTAssertEqual(capture.requestCalls, 1)

        // Capture throwing permission error sets captureDegraded without crashing
        capture.setPermitted(true)
        capture.setError(ScreenCaptureError.permissionDenied)
        _ = await engine.runSampleTick()
        let degradedAfterThrow = await engine.captureDegraded
        XCTAssertTrue(degradedAfterThrow)
    }

    func testThreeEscalationPathsZeroDiskFilesAndZeroClipboardTouch() async throws {
        let beforeFiles = tempImageFilesSnapshot()
        let beforePasteboard = NSPasteboard.general.changeCount

        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_auto_01","expires_in_s":120}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }
        http.setHandler(forPath: "/api/perception/screen_frame") { _ in
            (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }

        let flashCounter = CounterBox()
        let ctx = MockFrontmostContextProvider()
        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 2000, height: 1000, gray: 160))
        let ocr = MockOCRProvider(result: OCRResult(text: String(repeating: "A", count: 80), charCount: 80, charDensity: 1.0))
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: capture,
            ocrProvider: ocr,
            clock: clock,
            initialMode: .L2,
            onWatchSampleTriggered: { flashCounter.increment() }
        )

        // Path 1: visual-dominant app in L2
        ctx.set(app: FrontmostAppInfo(
            bundleId: "jp.co.celsys.CLIPSTUDIOPAINT",
            appName: "Clip Studio Paint",
            windowTitle: "Illustration.clip",
            category: "drawing",
            isFullscreen: false
        ))
        let out1 = await engine.runSampleTick()
        XCTAssertEqual(out1, .triggered(event: .visualChange, attachmentId: "att_auto_01", accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, 1)
        let stageBody = try decodeJSONDict(http.requests(forPath: "/api/attachments/stage")[0].bodyData)
        XCTAssertEqual(stageBody["source"] as? String, "screen_auto")
        XCTAssertEqual(stageBody["mime_type"] as? String, "image/jpeg")
        XCTAssertEqual(stageBody["width"] as? Int, 896)
        XCTAssertEqual(stageBody["height"] as? Int, 448)
        let b64 = try XCTUnwrap(stageBody["data_b64"] as? String)
        let jpegData = try XCTUnwrap(Data(base64Encoded: b64))
        XCTAssertEqual(jpegData.prefix(2), Data([0xFF, 0xD8]))

        // Path 2: non-visual app with ocr < 35 and diff >= 0.18 in L2
        clock.advance(by: 700)
        ctx.set(app: FrontmostAppInfo(
            bundleId: "com.apple.Safari",
            appName: "Safari",
            windowTitle: "Art Gallery",
            category: "browser",
            isFullscreen: false
        ))
        capture.setImage(makeSolidImage(width: 640, height: 360, gray: 10))
        ocr.setResult(OCRResult(text: "Hi", charCount: 2, charDensity: 0.05))
        let out2 = await engine.runSampleTick()
        XCTAssertEqual(out2, .triggered(event: .visualChange, attachmentId: "att_auto_01", accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, 2)

        // Path 3: SSE screen_capture_requested -> POST /api/perception/screen_frame
        let ok = await engine.handleScreenCaptureRequest(
            ScreenCaptureRequestedPayload(requestId: "scr_xyz", reason: "user_asked", maxLongEdge: 720)
        )
        XCTAssertTrue(ok)
        let frameReqs = http.requests(forPath: "/api/perception/screen_frame")
        XCTAssertEqual(frameReqs.count, 1)
        let frameBody = try decodeJSONDict(frameReqs[0].bodyData)
        XCTAssertEqual(frameBody["client_id"] as? String, "pet-main")
        XCTAssertEqual(frameBody["request_id"] as? String, "scr_xyz")
        XCTAssertEqual(frameBody["mime_type"] as? String, "image/jpeg")
        XCTAssertEqual(flashCounter.value, 3)

        XCTAssertEqual(tempImageFilesSnapshot().subtracting(beforeFiles), [])
        XCTAssertEqual(NSPasteboard.general.changeCount, beforePasteboard)
    }

    func testNotchScreenFullscreenDetectionInFrontmostContextProvider() {
        let macbook = SystemFrontmostContextProvider.ScreenQuartzMetrics(
            appKitFrame: CGRect(x: 0, y: 0, width: 1512, height: 982),
            visibleFrame: CGRect(x: 0, y: 84, width: 1512, height: 865),
            safeAreaTop: 32,
            primaryHeight: 982
        )
        // Native fullscreen window under 32pt notch -> true
        XCTAssertTrue(SystemFrontmostContextProvider.isWindowFullscreen(
            windowBounds: CGRect(x: 0, y: 32, width: 1512, height: 950),
            screens: [macbook]
        ))
        // Maximized desktop window above 84pt Dock -> false
        XCTAssertFalse(SystemFrontmostContextProvider.isWindowFullscreen(
            windowBounds: CGRect(x: 0, y: 33, width: 1512, height: 865),
            screens: [macbook]
        ))

        // Standard non-notched screen with auto-hidden dock
        let standard = SystemFrontmostContextProvider.ScreenQuartzMetrics(
            appKitFrame: CGRect(x: 0, y: 0, width: 1440, height: 900),
            visibleFrame: CGRect(x: 0, y: 0, width: 1440, height: 875),
            safeAreaTop: 0,
            primaryHeight: 900
        )
        XCTAssertTrue(SystemFrontmostContextProvider.isWindowFullscreen(
            windowBounds: CGRect(x: 0, y: 0, width: 1440, height: 900),
            screens: [standard]
        ))
        XCTAssertFalse(SystemFrontmostContextProvider.isWindowFullscreen(
            windowBounds: CGRect(x: 0, y: 25, width: 1440, height: 875),
            screens: [standard]
        ))
    }

    func testCachedOCRImmediateRedactionAndClearOnL0SleepAndStop() async throws {
        let skToken = "sk-CacheRedactionTest0123456789AbCd"
        let aizaToken = "AIzaSyCacheRedactionTest0123456789_xyz"
        let http = PerceptionHTTPClient()
        let ocr = MockOCRProvider(result: OCRResult(
            text: "Config \(skToken) and \(aizaToken)",
            charCount: 80,
            charDensity: 1.0
        ))
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 120)),
            ocrProvider: ocr,
            clock: MockClock(),
            initialMode: .L2
        )

        _ = await engine.runSampleTick()
        let rawCached = await engine.cachedOCRText
        let cached = try XCTUnwrap(rawCached)
        XCTAssertFalse(cached.contains(skToken), "cachedOCRResult must redact sk-* before storing")
        XCTAssertFalse(cached.contains(aizaToken), "cachedOCRResult must redact AIza* before storing")
        XCTAssertTrue(cached.contains(SecretRedactor.placeholder))
        let hasLumaAfterTick = await engine.hasCachedLumaGrid
        XCTAssertTrue(hasLumaAfterTick)

        // Switching to L0 immediately clears both OCR and luma caches.
        await engine.setScreenMode(.L0)
        let cachedAfterL0 = await engine.cachedOCRText
        let hasLumaAfterL0 = await engine.hasCachedLumaGrid
        XCTAssertNil(cachedAfterL0)
        XCTAssertFalse(hasLumaAfterL0)

        // Re-populate, then verify sleep/lock clears caches.
        await engine.setScreenMode(.L2)
        _ = await engine.runSampleTick()
        let cachedBeforeSleep = await engine.cachedOCRText
        XCTAssertNotNil(cachedBeforeSleep)
        await engine.notifyScreenSleepOrLock()
        let cachedAfterSleep = await engine.cachedOCRText
        let hasLumaAfterSleep = await engine.hasCachedLumaGrid
        XCTAssertNil(cachedAfterSleep)
        XCTAssertFalse(hasLumaAfterSleep)

        // Wake alone cannot bypass the lock. Re-populate after unlock, then verify stop.
        await engine.notifyScreenWake()
        let locked = await engine.runSampleTick()
        XCTAssertEqual(locked, .disabledL0)
        await engine.notifyScreenUnlock()
        _ = await engine.runSampleTick()
        let cachedBeforeStop = await engine.cachedOCRText
        XCTAssertNotNil(cachedBeforeStop)
        await engine.stop()
        let cachedAfterStop = await engine.cachedOCRText
        let hasLumaAfterStop = await engine.hasCachedLumaGrid
        XCTAssertNil(cachedAfterStop)
        XCTAssertFalse(hasLumaAfterStop)
    }
}

// MARK: - 2. AC10: WatchTierStateMachineTests

final class WatchTierStateMachineTests: XCTestCase {
    func testL0StopsPollingTimerAndBlocksAllCapturesAndHTTP() async {
        let http = PerceptionHTTPClient()
        let capture = MockScreenCaptureProvider()
        let ocr = MockOCRProvider()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: capture,
            ocrProvider: ocr,
            clock: MockClock(),
            initialMode: .L2
        )

        await engine.start()
        let activeInL2 = await engine.isPollingTimerActive
        XCTAssertTrue(activeInL2)

        await engine.setScreenMode(.L0)
        let activeInL0 = await engine.isPollingTimerActive
        XCTAssertFalse(activeInL0)

        let outcome = await engine.runSampleTick()
        XCTAssertEqual(outcome, .disabledL0)
        let onDemand = await engine.handleScreenCaptureRequest(
            ScreenCaptureRequestedPayload(requestId: "scr_l0")
        )
        XCTAssertFalse(onDemand)
        XCTAssertEqual(capture.captureCalls, 0)
        XCTAssertEqual(ocr.callCount, 0)
        XCTAssertTrue(http.requests.isEmpty)

        // Switching back to L3 while started restarts polling timer
        await engine.setScreenMode(.L3)
        let activeInL3 = await engine.isPollingTimerActive
        XCTAssertTrue(activeInL3)
        await engine.stop()
        let activeAfterStop = await engine.isPollingTimerActive
        XCTAssertFalse(activeAfterStop)
    }

    func testCooldownClampingAndL1ZeroAutoImageUploadsWithOnDemandAllowed() async {
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }
        http.setHandler(forPath: "/api/perception/screen_frame") { _ in
            (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }

        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.valvesoftware.steam",
            appName: "Steam",
            windowTitle: "Elden Ring",
            category: "game",
            isFullscreen: true
        ))
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 200, height: 120, gray: 220)),
            ocrProvider: MockOCRProvider(result: .empty),
            clock: clock,
            initialMode: .L1
        )

        // Cooldown clamping
        await engine.setCooldownOverride(100, for: .L1)
        let l1Min = await engine.effectiveCooldownSeconds(for: .L1)
        XCTAssertEqual(l1Min, 900)
        await engine.setCooldownOverride(5000, for: .L1)
        let l1Max = await engine.effectiveCooldownSeconds(for: .L1)
        XCTAssertEqual(l1Max, 1200)
        await engine.setCooldownOverride(nil, for: .L1)
        let l1Default = await engine.effectiveCooldownSeconds(for: .L1)
        XCTAssertEqual(l1Default, 1020)

        await engine.setCooldownOverride(100, for: .L2)
        let l2Min = await engine.effectiveCooldownSeconds(for: .L2)
        XCTAssertEqual(l2Min, 480)
        await engine.setCooldownOverride(999, for: .L3)
        let l3Max = await engine.effectiveCooldownSeconds(for: .L3)
        XCTAssertEqual(l3Max, 0) // L3 budgets observations rather than spacing utterances

        // L1 proactive trigger (welcome_back on a game) sends NO auto image upload
        await engine.notifyScreenWake()
        let out1 = await engine.runSampleTick()
        XCTAssertEqual(out1, .triggered(event: .welcomeBack, attachmentId: nil, accepted: true, voiceOverride: "silent_bubble"))
        XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty)

        // Second event inside 1020s L1 cooldown is blocked
        clock.advance(by: 500)
        await engine.notifyScreenWake()
        let out2 = await engine.runSampleTick()
        if case let .cooldownActive(event, remaining) = out2 {
            XCTAssertEqual(event, .welcomeBack)
            XCTAssertEqual(remaining, 520, accuracy: 0.1)
        } else {
            XCTFail("Expected .cooldownActive, got \(out2)")
        }

        // On-demand screen_capture_requested still works in L1!
        let onDemandOK = await engine.handleScreenCaptureRequest(
            ScreenCaptureRequestedPayload(requestId: "scr_l1_ok", reason: "user_query", screenMode: "L1")
        )
        XCTAssertTrue(onDemandOK)
        XCTAssertEqual(http.requests(forPath: "/api/perception/screen_frame").count, 1)
    }

    func testOnDemandChecksModeExclusionsAndRevocationAtUpload() async throws {
        let http = PerceptionHTTPClient()
        let capture = MockScreenCaptureProvider()
        let ctx = MockFrontmostContextProvider()
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http, contextProvider: ctx,
            captureProvider: capture, ocrProvider: MockOCRProvider(), clock: MockClock(), initialMode: .L1)
        let autonomous = ScreenCaptureRequestedPayload(requestId: "auto", reason: "assistant_query", screenMode: "L2")
        let explicit = ScreenCaptureRequestedPayload(requestId: "asked", reason: "user_query", screenMode: "L1")
        for req in [autonomous,
                    ScreenCaptureRequestedPayload(requestId: "late", reason: "user_query", screenMode: "L3"),
                    ScreenCaptureRequestedPayload(requestId: "auto_l1", reason: "assistant_query", screenMode: "L1")] {
            let ok = await engine.handleScreenCaptureRequest(req)
            XCTAssertFalse(ok)
        }
        await engine.setExcludedBundleIds(["com.apple.dt.Xcode"])
        let excluded = await engine.handleScreenCaptureRequest(explicit)
        XCTAssertFalse(excluded)
        await engine.setExcludedBundleIds([])
        await engine.notifyScreenSleepOrLock()
        let locked = await engine.handleScreenCaptureRequest(explicit)
        XCTAssertFalse(locked)
        XCTAssertEqual(capture.captureCalls, 0)
        await engine.notifyScreenUnlock()
        await engine.setScreenMode(.L2)
        capture.onCapture { [weak engine] in await engine?.setScreenMode(.L1) }
        let downgraded = await engine.handleScreenCaptureRequest(autonomous)
        XCTAssertFalse(downgraded)
        capture.onCapture { [weak capture] in capture?.setPermitted(false) }
        let revoked = await engine.handleScreenCaptureRequest(explicit)
        XCTAssertFalse(revoked)
        capture.setPermitted(true)
        capture.onCapture { ctx.set(app: FrontmostAppInfo(bundleId: "com.apple.dt.Xcode", appName: "Xcode",
            windowTitle: "different", category: "ide", isFullscreen: false)) }
        let switched = await engine.handleScreenCaptureRequest(explicit)
        XCTAssertFalse(switched)
        let failures = http.requests(forPath: "/api/perception/screen_frame")
        XCTAssertEqual(failures.count, 8)
        for req in failures {
            let body = try decodeJSONDict(req.bodyData)
            XCTAssertEqual(body["ok"] as? Bool, false)
            XCTAssertNil(body["data_b64"])
        }
    }

    func testWindowChangeDuringGenerationDiscardsLateTriggerWithoutWindowData() async throws {
        let http = PerceptionHTTPClient()
        let ctx = MockFrontmostContextProvider()
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http, contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(), ocrProvider: MockOCRProvider(), clock: clock, initialMode: .L4)
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            clock.advance(by: 1)
            ctx.set(app: FrontmostAppInfo(bundleId: "com.apple.dt.Xcode", appName: "Xcode",
                windowTitle: "private", category: "ide", isFullscreen: false))
            Thread.sleep(forTimeInterval: 0.7)
            return (200, Data(#"{"ok":true,"accepted":true,"emitted":true}"#.utf8))
        }
        let started = clock.now.timeIntervalSince1970
        let outcome = await engine.runSampleTick()
        XCTAssertEqual(outcome, .disabledL0)
        let trigger = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").first).bodyData)
        XCTAssertEqual(trigger["captured_at"] as? Double, started)
        let marker = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/perception/screen").last).bodyData)
        XCTAssertEqual(marker["invalidated"] as? Bool, true)
        XCTAssertEqual(marker["captured_at"] as? Double, started + 1)
        XCTAssertEqual(Set(marker.keys), ["screen_mode","client_id","captured_at","invalidated"])
        let lastTrigger = await engine.lastProactiveTriggerAt
        XCTAssertNil(lastTrigger)
    }

    func testL3ImmediateLocalSampleOnStartAndModeEntryThenStaticDeduplication() async throws {
        for initial in [ScreenWatchMode.L3, .L0] {
            let http = PerceptionHTTPClient()
            http.setHandler(forPath: "/api/attachments/stage") { _ in
                (200, Data(#"{"attachment_id":"att_play"}"#.utf8))
            }
            http.setHandler(forPath: "/api/proactive/trigger") { _ in
                (200, Data(#"{"accepted":true,"emitted":true}"#.utf8))
            }
            let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
                bundleId: "test.game", appName: "Game", windowTitle: "Match", category: "game", isFullscreen: false))
            let clock = MockClock()
            let startTime = clock.now.timeIntervalSince1970
            let capture = MockScreenCaptureProvider()
            let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http, contextProvider: ctx,
                captureProvider: capture, ocrProvider: MockOCRProvider(), clock: clock, initialMode: initial)
            let start = ContinuousClock.now
            await engine.start()
            await engine.setScreenMode(.L3)
            await engine.start() // repeated synchronization cannot create another sample
            while await engine.sampleTickCount == 0 && start.duration(to: .now) < .seconds(1) {
                try await Task.sleep(for: .milliseconds(2))
            }
            let elapsed = start.duration(to: .now)
            XCTAssertLessThan(elapsed, .seconds(1))
            XCTAssertEqual(capture.captureCalls, 1)
            XCTAssertTrue(http.requests.isEmpty)
            for _ in 1...9 {
                clock.advance(by: 5)
                _ = await engine.runSampleTick()
            }
            await engine.stop()
            let offsets = try http.requests(forPath: "/api/proactive/trigger").map {
                try XCTUnwrap(decodeJSONDict($0.bodyData)["captured_at"] as? Double) - startTime
            }
            XCTAssertEqual(offsets, [5]) // first stable observation only, even in games
            XCTAssertEqual(capture.captureCalls, 10)
            XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty)
            let triggerReq = try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").first)
            let triggerBody = try decodeJSONDict(triggerReq.bodyData)
            let batch = try XCTUnwrap(triggerBody["inline_frame"] as? [String: Any])
            XCTAssertNil(batch["preceding_frames"])
            XCTAssertNotNil(batch["data_b64"])
            print("L3 mock \(initial.rawValue) -> L3 first local sample \(elapsed), trigger offsets \(offsets)")
        }
    }

    func testL3ImmediateSampleRespectsBusyLockPermissionAndDowngradeDuringCapture() async throws {
        let http = PerceptionHTTPClient()
        let capture = MockScreenCaptureProvider(permitted: false)
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
            contextProvider: MockFrontmostContextProvider(), captureProvider: capture,
            ocrProvider: MockOCRProvider(), clock: MockClock(), initialMode: .L3)
        await engine.start()
        try await Task.sleep(for: .milliseconds(30))
        XCTAssertEqual(capture.requestCalls, 0)
        await engine.setScreenMode(.L0)
        capture.setPermitted(true)
        await engine.notifyScreenSleepOrLock()
        await engine.setScreenMode(.L3)
        try await Task.sleep(for: .milliseconds(30))
        await engine.setScreenMode(.L0)
        await engine.notifyScreenUnlock()
        await engine.updateBusyState(PetBusyState(isUserTyping: true))
        await engine.setScreenMode(.L3)
        try await Task.sleep(for: .milliseconds(30))
        XCTAssertEqual(capture.captureCalls, 0)
        await engine.setScreenMode(.L0)
        await engine.updateBusyState(PetBusyState())
        capture.onCapture { [weak engine] in await engine?.setScreenMode(.L0) }
        await engine.setScreenMode(.L3)
        let deadline = ContinuousClock.now + .seconds(1)
        while await engine.screenMode != .L0 && ContinuousClock.now < deadline {
            try await Task.sleep(for: .milliseconds(2))
        }
        await engine.stop()
        let sampled = await engine.sampleTickCount
        XCTAssertEqual(capture.captureCalls, 1)
        XCTAssertEqual(sampled, 0)
        XCTAssertTrue(http.requests.isEmpty)
    }

    func testL3OrderedUploadOnBurstAndOnChangeThatSettles() async throws {
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"attachment_id":"att_play"}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"accepted":true,"emitted":true}"#.utf8))
        }
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "test.game", appName: "Game", windowTitle: "Match", category: "game", isFullscreen: true))
        let clock = MockClock()
        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 0))
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http, contextProvider: ctx,
            captureProvider: capture, ocrProvider: MockOCRProvider(), clock: clock, initialMode: .L3)
        for round in 0..<2 {
            if round == 1 {
                // Fresh window so round 1 exercises cold-window change-that-settles behavior cleanly.
                ctx.set(app: FrontmostAppInfo(
                    bundleId: "test.game", appName: "Game", windowTitle: "Match 2", category: "game", isFullscreen: true))
            }
            let levels: [UInt8] = round == 0 ? [10, 155, 80] : [240, 233, 233]
            var expected: [String] = []
            for (index, gray) in levels.enumerated() {
                let image = makeSolidImage(width: 128, height: 72, gray: gray)
                capture.setImage(image)
                let encoded = try XCTUnwrap(ScreenPerceptionEngine.encodeFrameJPEG(
                    image, maxLongEdge: 896, compressionFactor: 0.74, maxBytes: 262_144))
                expected.append(encoded.data.base64EncodedString())
                clock.advance(by: 0.5)
                _ = await engine.runSampleTick()
                let count = round + (index == 2 ? 1 : 0)
                XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty)
                XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, count)
            }
            let trigger = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
            let staged = try XCTUnwrap(trigger["inline_frame"] as? [String: Any])
            let prior = try XCTUnwrap(staged["preceding_frames"] as? [[String: Any]])
            let ages = round == 0 ? [1.0, 0.5] : [1.0]
            XCTAssertEqual(prior.compactMap { $0["seconds_ago"] as? Double }, ages)
            XCTAssertEqual(prior.compactMap { $0["data_b64"] as? String }, Array(expected.prefix(ages.count)))
            XCTAssertEqual(staged["data_b64"] as? String, expected.last)
            XCTAssertNil(trigger["attachment_id"])
            XCTAssertEqual(trigger["reuse_last_vision"] as? Bool, false)
            XCTAssertEqual(trigger["voice_override"] as? String, "allow_voice")
        }
    }

    func testL3ResetsAtPrivacyBoundariesAndToleratesMissedSamples() async throws {
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"attachment_id":"att_new"}"#.utf8))
        }
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "test.game", appName: "Game", windowTitle: "A", category: "game", isFullscreen: false))
        let clock = MockClock()
        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 100))
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http, contextProvider: ctx,
            captureProvider: capture, ocrProvider: MockOCRProvider(), clock: clock, initialMode: .L3)
        func tick(_ n: Int) async {
            for _ in 0..<n {
                clock.advance(by: 5)
                _ = await engine.runSampleTick()
            }
        }
        // A single image starts a batch; each privacy boundary must discard it.
        await tick(1)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 120))
        ctx.set(app: FrontmostAppInfo(bundleId: "test.game", appName: "Game", windowTitle: "B", category: "game", isFullscreen: false))
        await tick(1)
        await engine.setScreenMode(.L0)
        await engine.setScreenMode(.L3)
        await tick(1)
        capture.setPermitted(false)
        await tick(1)
        capture.setPermitted(true)
        await tick(1)
        await engine.setExcludedBundleIds(["test.game"])
        await tick(1)
        await engine.setExcludedBundleIds([])
        // Busy state must not trigger while user is typing.
        await engine.updateBusyState(PetBusyState(isUserTyping: true))
        await tick(1)
        await engine.updateBusyState(PetBusyState())
        XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty)
        XCTAssertTrue(http.requests(forPath: "/api/proactive/trigger").isEmpty)
        let newFrame = makeSolidImage(width: 128, height: 72, gray: 175)
        capture.setImage(newFrame)
        await tick(1)
        capture.setError(ScreenCaptureError.noDisplayAvailable)
        await tick(2)
        capture.setError(nil)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 250))
        await tick(2)
        XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty)
        let triggers = http.requests(forPath: "/api/proactive/trigger")
        XCTAssertEqual(triggers.count, 1)
        let triggerBody = try decodeJSONDict(try XCTUnwrap(triggers.last).bodyData)
        let stage = try XCTUnwrap(triggerBody["inline_frame"] as? [String: Any])
        let prior = try XCTUnwrap(stage["preceding_frames"] as? [[String: Any]])
        XCTAssertEqual(prior.compactMap { $0["seconds_ago"] as? Double }, [20])
        let encoded = try XCTUnwrap(ScreenPerceptionEngine.encodeFrameJPEG(
            newFrame, maxLongEdge: 896, compressionFactor: 0.74, maxBytes: 262_144))
        XCTAssertEqual(prior.first?["data_b64"] as? String, encoded.data.base64EncodedString())
    }

    func testFullscreenVoicePoliciesAcrossL2AndL3IncludingFrontmostCategory() async throws {
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }
        let ctx = MockFrontmostContextProvider()
        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 10))
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: capture,
            ocrProvider: MockOCRProvider(result: .empty),
            clock: clock,
            initialMode: .L2
        )

        // L2 fullscreen video -> silent_bubble
        ctx.set(app: FrontmostAppInfo(bundleId: "com.colliderli.iina", appName: "IINA", windowTitle: "EP1", category: "video", isFullscreen: true))
        let l2Video = await engine.runSampleTick()
        XCTAssertEqual(l2Video, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "silent_bubble"))

        // L2 fullscreen game -> silent_bubble (default)
        clock.advance(by: 601)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 240))
        ctx.set(app: FrontmostAppInfo(bundleId: "com.valvesoftware.steam", appName: "Steam", windowTitle: "Game", category: "game", isFullscreen: true))
        let l2Game = await engine.runSampleTick()
        XCTAssertEqual(l2Game, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "silent_bubble"))

        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_sequence"}"#.utf8))
        }
        func observeWindow() async -> SampleTickOutcome {
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
            return await engine.runSampleTick()
        }

        // L3 fullscreen game -> allow_voice (default), merged inline_frame (attachmentId == nil)
        await engine.setScreenMode(.L3)
        clock.advance(by: 35)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 20))
        let l3Game = await observeWindow()
        XCTAssertEqual(l3Game, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "allow_voice"))

        // L3 fullscreen video -> silent_bubble AND frontmost_category == "video" (board #4!)
        clock.advance(by: 35)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 250))
        ctx.set(app: FrontmostAppInfo(bundleId: "com.colliderli.iina", appName: "IINA", windowTitle: "EP2", category: "video", isFullscreen: true))
        let l3Video = await observeWindow()
        XCTAssertEqual(l3Video, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "silent_bubble"))
        let lastTriggerReq = try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last)
        let lastBody = try decodeJSONDict(lastTriggerReq.bodyData)
        XCTAssertEqual(lastBody["is_fullscreen"] as? Bool, true)
        XCTAssertEqual(lastBody["frontmost_category"] as? String, "video")
        XCTAssertEqual(lastBody["voice_override"] as? String, "silent_bubble")
        XCTAssertNotNil(lastBody["inline_frame"] as? [String: Any])

        // Configurable policy override
        await engine.updateFullscreenVoicePolicy(FullscreenVoicePolicy(video: "allow_voice", gameL2: "allow_voice", gameL3: "silent_bubble"))
        clock.advance(by: 35)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 30))
        let l3VideoCustom = await observeWindow()
        XCTAssertEqual(l3VideoCustom, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "allow_voice"))
    }

    func testAllFiveBusyStatesTriggerLocalDropOnBusyWithZeroUploadOrQueue() async {
        let baseNow = Date(timeIntervalSince1970: 1_765_800_000)
        let busyCases: [(String, PetBusyState)] = [
            ("streaming", PetBusyState(isStreamingTurn: true)),
            ("speaking", PetBusyState(isSpeaking: true)),
            ("pending_l2", PetBusyState(hasPendingL2Confirm: true)),
            ("typing", PetBusyState(isUserTyping: true)),
            ("quiet_window", PetBusyState(lastInteractionEndedAt: baseNow.addingTimeInterval(-5))),
        ]

        for (label, busyState) in busyCases {
            let http = PerceptionHTTPClient()
            let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
                bundleId: "com.valvesoftware.steam",
                appName: "Steam",
                windowTitle: "Boss Fight",
                category: "game",
                isFullscreen: false
            ))
            let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 200))
            let clock = MockClock(date: baseNow)
            let engine = ScreenPerceptionEngine(
                config: makeTestConfig(),
                httpClient: http,
                contextProvider: ctx,
                captureProvider: capture,
                ocrProvider: MockOCRProvider(result: .empty),
                clock: clock,
                initialMode: .L3
            )
            await engine.updateBusyState(busyState)
            await engine.notifyScreenWake()

            let dropped = await engine.runSampleTick()
            XCTAssertEqual(dropped, .droppedBusy(event: .welcomeBack), "Failed Drop-on-Busy for \(label)")
            XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty, "Uploaded attachment while busy (\(label))")
            XCTAssertTrue(http.requests(forPath: "/api/proactive/trigger").isEmpty, "Triggered proactive while busy (\(label))")

            // Becoming idle later on an identical frame MUST NOT replay the dropped welcome_back event (0 queue!)
            clock.advance(by: 20)
            await engine.updateBusyState(PetBusyState())
            let afterIdle = await engine.runSampleTick()
            if case let .sampled(ev, _, _, _) = afterIdle {
                XCTAssertNil(ev, "Queued stale event replayed after \(label)")
            } else {
                XCTFail("Expected .sampled(nil) with zero queue replay after \(label), got \(afterIdle)")
            }
        }
    }

    func testRejectedBackendTriggerUsesShortGuardWithoutConsumingFullCooldown() async {
        let http = PerceptionHTTPClient()
        let toggle = CounterBox()
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            let idx = toggle.value
            toggle.increment()
            if idx == 0 {
                return (200, Data(#"{"ok":true,"accepted":false,"skip_reason":"busy"}"#.utf8))
            }
            return (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(),
            clock: clock,
            initialMode: .L2
        )

        await engine.notifyScreenWake()
        let first = await engine.runSampleTick()
        XCTAssertEqual(first, .triggered(event: .welcomeBack, attachmentId: nil, accepted: false, voiceOverride: "auto"))

        // Within 15s rejection guard -> held back
        clock.advance(by: 5)
        await engine.notifyScreenWake()
        let guarded = await engine.runSampleTick()
        if case let .cooldownActive(ev, remaining) = guarded {
            XCTAssertEqual(ev, .welcomeBack)
            XCTAssertEqual(remaining, 10, accuracy: 0.1)
        } else {
            XCTFail("Expected 15s guard, got \(guarded)")
        }

        // After 16s (< 600s L2 full cooldown) -> allowed because first was rejected
        clock.advance(by: 11)
        await engine.notifyScreenWake()
        let second = await engine.runSampleTick()
        XCTAssertEqual(second, .triggered(event: .welcomeBack, attachmentId: nil, accepted: true, voiceOverride: "auto"))
    }

    func testLongSpeechAudioPlayingActivityKeepsDropOnBusyBeyondQuietWindow() async throws {
        let http = PerceptionHTTPClient()
        let baseNow = Date(timeIntervalSince1970: 1_765_800_000)
        let clock = MockClock(date: baseNow)
        let supervisor = BackendSupervisor(
            config: makeTestConfig(),
            httpClient: http,
            nowProvider: { clock.now }
        )
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.valvesoftware.steam",
            appName: "Steam",
            windowTitle: "Long Dialogue Boss Fight",
            category: "game",
            isFullscreen: false
        ))
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 210)),
            ocrProvider: MockOCRProvider(result: .empty),
            clock: clock,
            initialMode: .L3
        )

        // Turn ended 15s ago (> 12s quiet window), but multi-segment TTS is still playing (`audio_playing: true`).
        await supervisor.postActivity(audioPlaying: true)
        clock.advance(by: 15)
        let busyWhileSpeaking = await supervisor.busyState
        XCTAssertTrue(busyWhileSpeaking.isSpeaking)
        XCTAssertTrue(busyWhileSpeaking.isBusy(now: clock.now))

        await engine.updateBusyState(busyWhileSpeaking)
        await engine.notifyScreenWake()
        let dropped = await engine.runSampleTick()
        XCTAssertEqual(dropped, .droppedBusy(event: .welcomeBack))
        XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty)
        XCTAssertTrue(http.requests(forPath: "/api/proactive/trigger").isEmpty)

        // Verify /api/sync/activity carried `audio_playing: true`.
        let activityReqs = http.requests(forPath: "/api/sync/activity")
        XCTAssertEqual(activityReqs.count, 1)
        let firstBody = try decodeJSONDict(activityReqs[0].bodyData)
        XCTAssertEqual(firstBody["audio_playing"] as? Bool, true)

        // Speech finishes -> `audio_playing: false` clears `isSpeaking` and starts quiet window.
        await supervisor.postActivity(audioPlaying: false)
        let afterStop = await supervisor.busyState
        XCTAssertFalse(afterStop.isSpeaking)
        XCTAssertTrue(afterStop.isBusy(now: clock.now))
        clock.advance(by: 13)
        XCTAssertFalse(afterStop.isBusy(now: clock.now))
    }
}

// MARK: - 3. AC11: ProactiveEventDetectorsTests

final class ProactiveEventDetectorsTests: XCTestCase {
    private func makeAcceptingHTTP() -> PerceptionHTTPClient {
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }
        return http
    }

    func testWelcomeBackFromWakeUnlockAndLongIdle() async {
        let http = makeAcceptingHTTP()
        let ctx = MockFrontmostContextProvider(idle: 1.0)
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(),
            clock: clock,
            initialMode: .L2
        )

        await engine.notifyScreenWake()
        let wakeOut = await engine.runSampleTick()
        XCTAssertEqual(wakeOut, .triggered(event: .welcomeBack, attachmentId: nil, accepted: true, voiceOverride: "auto"))

        clock.advance(by: 700)
        await engine.notifyScreenUnlock()
        let unlockOut = await engine.runSampleTick()
        XCTAssertEqual(unlockOut, .triggered(event: .welcomeBack, attachmentId: nil, accepted: true, voiceOverride: "auto"))

        // 20-minute idle -> active (< 30s)
        clock.advance(by: 700)
        ctx.set(idle: 1200)
        let whileIdle = await engine.runSampleTick()
        if case .sampled = whileIdle {} else { XCTFail("Should not fire while still idle: \(whileIdle)") }

        clock.advance(by: 10)
        ctx.set(idle: 5)
        let returnOut = await engine.runSampleTick()
        XCTAssertEqual(returnOut, .triggered(event: .welcomeBack, attachmentId: nil, accepted: true, voiceOverride: "auto"))
    }

    func testLateNightWindowAnd45MinuteCooldown() async {
        let http = makeAcceptingHTTP()
        let ctx = MockFrontmostContextProvider(idle: 10)
        let clock = MockClock(hourMinute: (23, 50))
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(),
            clock: clock,
            initialMode: .L2
        )

        // Before 00:30 -> no trigger
        let early = await engine.runSampleTick()
        if case .sampled = early {} else { XCTFail("Unexpected trigger before 00:30: \(early)") }

        // 01:15 -> triggers late_night
        clock.advance(by: 1000)
        clock.setHourMinute((1, 15))
        let fired = await engine.runSampleTick()
        XCTAssertEqual(fired, .triggered(event: .lateNight, attachmentId: nil, accepted: true, voiceOverride: "auto"))

        // 30 min later (L2 cooldown 10m passed, but late_night 45m cooldown has NOT passed)
        clock.advance(by: 1800)
        clock.setHourMinute((1, 45))
        let suppressed = await engine.runSampleTick()
        if case .sampled = suppressed {} else { XCTFail("Expected late_night suppressed inside 45m cooldown: \(suppressed)") }

        // 46 min after first trigger -> fires again
        clock.advance(by: 960)
        clock.setHourMinute((2, 1))
        let firedAgain = await engine.runSampleTick()
        XCTAssertEqual(firedAgain, .triggered(event: .lateNight, attachmentId: nil, accepted: true, voiceOverride: "auto"))
    }

    func testSceneSwitchWorkToLeisureAndBack() async {
        let http = makeAcceptingHTTP()
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: "App.swift",
            category: "ide",
            isFullscreen: false
        ))
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(),
            clock: clock,
            initialMode: .L2
        )

        _ = await engine.runSampleTick()

        // Switch after only 5 min -> no scene_switch
        clock.advance(by: 300)
        ctx.set(app: FrontmostAppInfo(bundleId: "com.colliderli.iina", appName: "IINA", windowTitle: "Movie", category: "video", isFullscreen: false))
        let tooSoon = await engine.runSampleTick()
        if case .triggered(let ev, _, _, _) = tooSoon {
            XCTAssertNotEqual(ev, .sceneSwitch)
        }

        // Stay in leisure for 10 min then switch back to work -> scene_switch!
        clock.advance(by: 700)
        ctx.set(app: FrontmostAppInfo(bundleId: "com.apple.dt.Xcode", appName: "Xcode", windowTitle: "App.swift", category: "ide", isFullscreen: false))
        let backToWork = await engine.runSampleTick()
        XCTAssertEqual(backToWork, .triggered(event: .sceneSwitch, attachmentId: nil, accepted: true, voiceOverride: "auto"))

        // Stay in work for 10 min then switch to leisure -> scene_switch!
        clock.advance(by: 650)
        ctx.set(app: FrontmostAppInfo(bundleId: "com.colliderli.iina", appName: "IINA", windowTitle: "Movie", category: "video", isFullscreen: false))
        let toLeisure = await engine.runSampleTick()
        XCTAssertEqual(toLeisure, .triggered(event: .sceneSwitch, attachmentId: nil, accepted: true, voiceOverride: "auto"))
    }

    func testLongFocus60MinutesAndStuckErrorOCR3Minutes() async {
        // 1. 60-minute continuous focus
        let http1 = makeAcceptingHTTP()
        let clock1 = MockClock()
        let engine1 = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http1,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(),
            clock: clock1,
            initialMode: .L2
        )
        _ = await engine1.runSampleTick()
        clock1.advance(by: 3500)
        let before60 = await engine1.runSampleTick()
        if case .sampled = before60 {} else { XCTFail("Should not fire before 60 min: \(before60)") }

        clock1.advance(by: 120)
        let at60 = await engine1.runSampleTick()
        XCTAssertEqual(at60, .triggered(event: .longFocusOrStuck, attachmentId: nil, accepted: true, voiceOverride: "auto"))

        // 2. 3-minute stuck on same IDE/terminal window with error OCR
        let http2 = makeAcceptingHTTP()
        let clock2 = MockClock()
        let errorText = "Traceback (most recent call last):\n  File \"server.py\", line 42\nRuntimeError: connection refused"
        let engine2 = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http2,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(result: OCRResult(text: errorText, charCount: errorText.count, charDensity: 1.5)),
            clock: clock2,
            initialMode: .L2
        )
        _ = await engine2.runSampleTick()
        clock2.advance(by: 120)
        let at2Min = await engine2.runSampleTick()
        if case .sampled = at2Min {} else { XCTFail("Should not fire stuck before 3 min: \(at2Min)") }

        clock2.advance(by: 70)
        let at3Min = await engine2.runSampleTick()
        XCTAssertEqual(at3Min, .triggered(event: .longFocusOrStuck, attachmentId: nil, accepted: true, voiceOverride: "auto"))
    }

    func testL3RefreshesTextOnSimilarFramesWithoutPayingForStaticContent() async throws {
        let http = makeAcceptingHTTP()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"attachment_id":"att_text"}"#.utf8))
        }
        let clock = MockClock()
        let capture = MockScreenCaptureProvider()
        let ocr = MockOCRProvider()
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
            contextProvider: MockFrontmostContextProvider(), captureProvider: capture,
            ocrProvider: ocr, clock: clock, initialMode: .L3)
        func sample(_ count: Int, _ text: String) async {
            ocr.setResult(OCRResult(text: text, charCount: text.count, charDensity: 1))
            for _ in 0..<count {
                clock.advance(by: 5)
                _ = await engine.runSampleTick()
            }
        }
        let first = "Landscape and perspective\nThere are many ways to measure distance from the horizon."
        let next = "Landscape and perspective\n画面中远处的山峰渐渐融进了天色，近处的树叶和草地却能够清晰地看见每一处细节。"
        let third = "Three different lenses can each give the scene a distinctive new shape."
        await sample(5, first)
        let baseline = http.requests(forPath: "/api/proactive/trigger").count
        XCTAssertEqual(baseline, 1)
        XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 1))
        await sample(5, next)
        XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, baseline + 1)
        await sample(5, next.replacingOccurrences(of: "山峰", with: "山峯") + " 11:44")
        await sample(20, next + " 11:45")
        XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, baseline + 1)
        XCTAssertLessThan(ocr.callCount, 35)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 18))
        await sample(2, third)
        let last = try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last)
        XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty)
        let lastInline = try XCTUnwrap(try decodeJSONDict(last.bodyData)["inline_frame"] as? [String: Any])
        XCTAssertNil(lastInline["preceding_frames"],
                     "A settled page should not retransmit identical history.")
        XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, baseline + 2)
    }

    func testVisualChangeThresholdsInL2AndL3() async {
        let http = makeAcceptingHTTP()
        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 0))
        let ocr = MockOCRProvider(result: OCRResult(text: String(repeating: "code ", count: 20), charCount: 100, charDensity: 2.0))
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: capture,
            ocrProvider: ocr,
            clock: clock,
            initialMode: .L2
        )

        // L2 on IDE with high OCR (>= 35) does NOT trigger visual_change even with huge diff
        _ = await engine.runSampleTick()
        clock.advance(by: 20)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 255))
        let l2IDE = await engine.runSampleTick()
        if case .sampled = l2IDE {} else { XCTFail("L2 IDE with dense OCR should not fire visual_change: \(l2IDE)") }

        // Dense text stabilizes after one observation and resumes on a fresh change.
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"attachment_id":"att_ide"}"#.utf8))
        }
        await engine.setScreenMode(.L3)
        clock.advance(by: 40)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 230)) // diff ~0.098 < 0.14
        for _ in 0..<4 {
            _ = await engine.runSampleTick()
            clock.advance(by: 5)
        }
        let l3Small = await engine.runSampleTick()
        if case .sampled = l3Small {} else { XCTFail("L3 small diff should not fire: \(l3Small)") }

        clock.advance(by: 5)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 170)) // diff ~0.235 >= 0.14
        // Rolling history retains the prior settled frame (< 30s), so fresh visual change fires with zero wait.
        let l3Big = await engine.runSampleTick()
        XCTAssertEqual(l3Big, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
    }
}

// MARK: - 4. AC12: HabitDigestAggregatorTests

final class HabitDigestAggregatorTests: XCTestCase {
    func testBriefSingleVisitProducesZeroHintsAndZeroHTTP() async {
        let http = PerceptionHTTPClient()
        let aggregator = HabitDigestAggregator(config: makeTestConfig(), httpClient: http)
        let t0 = Date(timeIntervalSince1970: 1_765_800_000)

        await aggregator.recordObservation(
            app: FrontmostAppInfo(bundleId: "com.apple.dt.Xcode", appName: "Xcode", windowTitle: "main.swift", category: "ide", isFullscreen: false),
            ocrSampleForAllowlist: "import swift",
            durationSeconds: 180, // 3 min < 45 min
            at: t0,
            localHourMinute: (14, 0)
        )

        let pending = await aggregator.pendingHabitHints(now: t0)
        XCTAssertTrue(pending.isEmpty)
        let flushed = await aggregator.flushIfReady(now: t0)
        XCTAssertTrue(flushed.isEmpty)
        XCTAssertTrue(http.requests.isEmpty)
    }

    func testThreeSessionsSeparatedByFourHoursProducesHintAndRespectsSixHourCooldown() async throws {
        let http = PerceptionHTTPClient()
        let aggregator = HabitDigestAggregator(config: makeTestConfig(), httpClient: http)
        let t0 = Date(timeIntervalSince1970: 1_765_800_000)
        let app = FrontmostAppInfo(bundleId: "com.apple.dt.Xcode", appName: "Xcode", windowTitle: "main.swift", category: "ide", isFullscreen: false)

        // Session 1
        await aggregator.recordObservation(app: app, ocrSampleForAllowlist: "swift", durationSeconds: 60, at: t0, localHourMinute: (10, 0))
        // Only 2h later -> still session 1
        await aggregator.recordObservation(app: app, ocrSampleForAllowlist: "swift", durationSeconds: 60, at: t0.addingTimeInterval(7200), localHourMinute: (12, 0))
        // 4h after session 1 start -> session 2
        await aggregator.recordObservation(app: app, ocrSampleForAllowlist: "swift", durationSeconds: 60, at: t0.addingTimeInterval(14_400), localHourMinute: (14, 0))
        let afterTwo = await aggregator.pendingHabitHints(now: t0.addingTimeInterval(14_400))
        XCTAssertTrue(afterTwo.isEmpty)

        // 4h after session 2 start -> session 3 -> emits hint!
        let t3 = t0.addingTimeInterval(28_800)
        await aggregator.recordObservation(app: app, ocrSampleForAllowlist: "swift", durationSeconds: 60, at: t3, localHourMinute: (18, 0))
        let pending = await aggregator.pendingHabitHints(now: t3)
        XCTAssertEqual(pending.count, 1)
        let item = try XCTUnwrap(pending.first)
        XCTAssertEqual(item.topicSlug, "tech_stack_swift")
        XCTAssertTrue(HabitDigestAggregator.isValidTopicSlug(item.topicSlug))
        XCTAssertLessThanOrEqual(item.displayLabel.count, 32)
        XCTAssertLessThanOrEqual(item.valueText.count, 80)
        XCTAssertFalse(item.valueText.contains("\n"))
        XCTAssertGreaterThanOrEqual(item.confidence, 0.50)
        XCTAssertLessThanOrEqual(item.confidence, 0.95)

        // Flush uses "items" key and marks 6h cooldown
        let flushed = await aggregator.flushIfReady(now: t3)
        XCTAssertEqual(flushed.count, 1)
        let req = try XCTUnwrap(http.requests(forPath: "/api/memory/habit_hint").first)
        let body = try decodeJSONDict(req.bodyData)
        XCTAssertEqual(body["client_id"] as? String, "pet-main")
        let items = try XCTUnwrap(body["items"] as? [[String: Any]])
        XCTAssertEqual(items.count, 1)
        XCTAssertEqual(items[0]["topic_slug"] as? String, "tech_stack_swift")

        // Within 6h cooldown -> empty
        let insideCooldown = await aggregator.pendingHabitHints(now: t3.addingTimeInterval(10_000))
        XCTAssertTrue(insideCooldown.isEmpty)

        // After 6h cooldown -> eligible again
        let afterCooldown = await aggregator.pendingHabitHints(now: t3.addingTimeInterval(21_600))
        XCTAssertEqual(afterCooldown.count, 1)
    }

    func testFortyFiveMinutesDurationWholeWordAllowlistAndZeroLeakage() async {
        let http = PerceptionHTTPClient()
        let aggregator = HabitDigestAggregator(config: makeTestConfig(), httpClient: http)
        let t0 = Date(timeIntervalSince1970: 1_765_800_000)

        let secret = "sk-SecretLeakCheck1234567890"
        let url = "https://private.internal.example/repo/token?a=1"
        let path = "/Users/alice/Documents/secret_notes.txt"
        let rawOCR = """
        import python
        javascript is great and javascripter
        \(secret)
        \(url)
        \(path)
        password=TopSecretPassword
        """

        // IDE with 45 min active duration at 02:00 (also records schedule_late_night)
        await aggregator.recordObservation(
            app: FrontmostAppInfo(
                bundleId: "com.microsoft.VSCode",
                appName: "Visual Studio Code",
                windowTitle: "app.py \(secret) \(url)",
                category: "ide",
                isFullscreen: false
            ),
            ocrSampleForAllowlist: rawOCR,
            durationSeconds: 2700,
            at: t0,
            localHourMinute: (2, 0)
        )

        // Creative tool & game & malicious secret-bearing game name
        await aggregator.recordObservation(
            app: FrontmostAppInfo(bundleId: "com.figma.Desktop", appName: "Figma", windowTitle: url, category: "drawing", isFullscreen: false),
            ocrSampleForAllowlist: secret,
            durationSeconds: 2700,
            at: t0,
            localHourMinute: (15, 0)
        )
        await aggregator.recordObservation(
            app: FrontmostAppInfo(bundleId: "com.fromsoftware.eldenring", appName: "Elden Ring", windowTitle: "Boss \(secret)", category: "game", isFullscreen: true),
            ocrSampleForAllowlist: path,
            durationSeconds: 2700,
            at: t0,
            localHourMinute: (20, 0)
        )
        await aggregator.recordObservation(
            app: FrontmostAppInfo(bundleId: "com.evil.app", appName: secret, windowTitle: url, category: "game", isFullscreen: false),
            ocrSampleForAllowlist: rawOCR,
            durationSeconds: 3600,
            at: t0,
            localHourMinute: (20, 0)
        )

        let hints = await aggregator.pendingHabitHints(now: t0)
        let slugs = Set(hints.map(\.topicSlug))
        XCTAssertTrue(slugs.contains("tech_stack_python"))
        XCTAssertTrue(slugs.contains("tech_stack_javascript"))
        XCTAssertFalse(slugs.contains("tech_stack_java"), "Whole-word matching must not match 'java' inside 'javascript'")
        XCTAssertTrue(slugs.contains("schedule_late_night"))
        XCTAssertTrue(slugs.contains("creative_figma"))
        XCTAssertTrue(slugs.contains("game_elden_ring"))

        // Check zero leakage across all buckets and hints
        let buckets = await aggregator.allBuckets()
        for (slug, stats) in buckets {
            XCTAssertTrue(HabitDigestAggregator.isValidTopicSlug(slug), "Invalid slug: \(slug)")
            for forbidden in [secret, url, path, "TopSecretPassword", "private.internal", "\n"] {
                XCTAssertFalse(slug.contains(forbidden))
                XCTAssertFalse(stats.label.contains(forbidden))
                XCTAssertFalse(stats.description.contains(forbidden))
            }
        }
    }

    func testSlugValidatorRejectsNonASCIIAndNewlines() {
        XCTAssertTrue(HabitDigestAggregator.isValidTopicSlug("tech_stack_swift"))
        XCTAssertTrue(HabitDigestAggregator.isValidTopicSlug("ab"))
        XCTAssertFalse(HabitDigestAggregator.isValidTopicSlug("a"))
        XCTAssertFalse(HabitDigestAggregator.isValidTopicSlug("非ASCII键名"))
        XCTAssertFalse(HabitDigestAggregator.isValidTopicSlug("UpperCase"))
        XCTAssertFalse(HabitDigestAggregator.isValidTopicSlug("has-dash"))
        XCTAssertFalse(HabitDigestAggregator.isValidTopicSlug("valid_slug\n"))
        XCTAssertFalse(HabitDigestAggregator.isValidTopicSlug(String(repeating: "a", count: 41)))
        XCTAssertNil(HabitDigestAggregator.sanitizeTopicSlug("https://example.com/a", prefix: "game_"))
        XCTAssertNil(HabitDigestAggregator.sanitizeTopicSlug("sk-1234567890abcdef", prefix: "game_"))
    }
}

// MARK: - 5. T10-07 Integrated: PerceptionProactiveAndHabitTests

final class PerceptionProactiveAndHabitTests: XCTestCase {
    func testEndToEndPerceptionFeedsHabitAggregatorWithoutLeakingSecrets() async throws {
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_int_1"}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }
        http.setHandler(forPath: "/api/memory/habit_hint") { _ in
            (200, Data(#"{"ok":true,"upserted":1}"#.utf8))
        }

        let config = makeTestConfig()
        let clock = MockClock(hourMinute: (15, 0))
        let aggregator = HabitDigestAggregator(config: config, httpClient: http)
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: "Engine.swift",
            category: "ide",
            isFullscreen: false
        ))
        let secret = "ghp_integratedTestSecretToken123456789"
        let ocr = MockOCRProvider(result: OCRResult(
            text: "import swift\n// token \(secret)\npublic actor ScreenPerceptionEngine { func run() {} }",
            charCount: 95,
            charDensity: 1.5
        ))
        let engine = ScreenPerceptionEngine(
            config: config,
            httpClient: http,
            contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 256, height: 144, gray: 100)),
            ocrProvider: ocr,
            clock: clock,
            initialMode: .L2
        )
        await engine.setCallbacks(onHabitObservation: { app, redactedOCR, duration, now in
            let hm = clock.hourMinute(of: now)
            await aggregator.recordObservation(
                app: app,
                ocrSampleForAllowlist: redactedOCR,
                durationSeconds: duration,
                at: now,
                localHourMinute: hm
            )
        })

        // Initial tick + 50 min later -> feeds aggregator (>= 45 min) -> flushes habit hint
        _ = await engine.runSampleTick()
        clock.advance(by: 3000)
        _ = await engine.runSampleTick()

        let flushed = await aggregator.flushIfReady(now: clock.now)
        XCTAssertEqual(flushed.map(\.topicSlug), ["tech_stack_swift"])

        // Switch to fullscreen game in L3 -> triggers proactive with attachment & allow_voice
        await engine.setScreenMode(.L3)
        clock.advance(by: 40)
        ctx.set(app: FrontmostAppInfo(
            bundleId: "com.fromsoftware.eldenring",
            appName: "Elden Ring",
            windowTitle: "Limgrave",
            category: "game",
            isFullscreen: true
        ))
        let triggerOut = await engine.runSampleTick()
        XCTAssertEqual(triggerOut, .triggered(event: .sceneSwitch, attachmentId: nil, accepted: true, voiceOverride: "allow_voice"))
        let lastTrigBody = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
        XCTAssertNotNil(lastTrigBody["inline_frame"] as? [String: Any])

        // Ensure zero secrets appeared in ANY outbound HTTP request
        for req in http.requests {
            let text = String(decoding: req.bodyData, as: UTF8.self)
            XCTAssertFalse(text.contains(secret), "Secret leaked on \(req.path)")
        }
    }

    func testAC05L4SuperModeZeroFrameDiffSilentChainingAndModeExitCancel() async throws {
        // Verify locked L4 constants
        XCTAssertEqual(ScreenPerceptionEngine.superModeSilentChainDelaySeconds, 0.35, accuracy: 1e-6)
        XCTAssertEqual(ScreenPerceptionEngine.superModePostSpeechChainDelaySeconds, 0.15, accuracy: 1e-6)
        XCTAssertEqual(ScreenPerceptionEngine.superModeSpeechStartGraceSeconds, 1.5, accuracy: 1e-6)
        XCTAssertEqual(ScreenPerceptionEngine.superModeErrorBackoffSeconds, 3.0, accuracy: 1e-6)

        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_l4_frame"}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":false}"#.utf8))
        }

        let baseNow = Date(timeIntervalSince1970: 1_765_850_000)
        let clock = MockClock(date: baseNow)
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Match Live",
            category: "video",
            isFullscreen: false
        ))
        // Identical static frame every tick -> frameDiffScore == 0.0 on tick #2+
        let staticImg = makeSolidImage(width: 128, height: 72, gray: 120)
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(image: staticImg),
            ocrProvider: MockOCRProvider(result: OCRResult(text: String(repeating: "code ", count: 20), charCount: 100, charDensity: 2.0)),
            clock: clock,
            initialMode: .L4
        )
        defer {
            Task { await engine.stop() }
        }

        // 1. Even 0.2s after previous turn ended (quiet window bypassed in L4),
        // L4 attaches sanitized frame on first tick and returns `auto` when windowed (respecting mute/fullscreen policy).
        await engine.updateBusyState(PetBusyState(lastInteractionEndedAt: baseNow.addingTimeInterval(-0.2)))
        let out1 = await engine.runSampleTick()
        XCTAssertEqual(out1, .triggered(event: .visualChange, attachmentId: "att_l4_frame", accepted: true, voiceOverride: "auto"))

        // Second tick immediately with frameDiff == 0.0 on the same window -> still triggers with 0s cooldown,
        // skips redundant upload (`attachmentId == nil`) and sets `reuse_last_vision == true`!
        let out2 = await engine.runSampleTick()
        XCTAssertEqual(out2, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        let lastDiff = await engine.lastFrameDiffScore
        XCTAssertEqual(lastDiff, 0.0, accuracy: 1e-6)
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, 1)
        XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, 2)
        let secondTriggerBody = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
        XCTAssertEqual(secondTriggerBody["reuse_last_vision"] as? Bool, true)
        XCTAssertEqual(secondTriggerBody["app_name"] as? String, "IINA")
        XCTAssertEqual(secondTriggerBody["bundle_id"] as? String, "com.colliderli.iina")

        // 2. Fullscreen game in L4 follows `policy.gameL3` (default `allow_voice`, switchable to `silent_bubble`),
        // and fullscreen video follows `policy.video` (default `silent_bubble`, switchable to `allow_voice`).
        ctx.set(app: FrontmostAppInfo(
            bundleId: "com.valvesoftware.steam",
            appName: "Steam",
            windowTitle: "Game",
            category: "game",
            isFullscreen: true
        ))
        let outGame = await engine.runSampleTick()
        XCTAssertEqual(outGame, .triggered(event: .visualChange, attachmentId: "att_l4_frame", accepted: true, voiceOverride: "allow_voice"))

        await engine.updateFullscreenVoicePolicy(FullscreenVoicePolicy(
            video: VoicePolicy.silentBubble.rawValue,
            gameL2: VoicePolicy.silentBubble.rawValue,
            gameL3: VoicePolicy.silentBubble.rawValue
        ))
        let outGameSilent = await engine.runSampleTick()
        XCTAssertEqual(outGameSilent, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "silent_bubble"))

        XCTAssertEqual(
            ScreenPerceptionEngine.resolveVoiceOverride(
                isFullscreen: true,
                category: .video,
                mode: .L4,
                policy: FullscreenVoicePolicy(video: "silent_bubble", gameL2: "silent_bubble", gameL3: "allow_voice")
            ),
            "silent_bubble"
        )
        XCTAssertEqual(
            ScreenPerceptionEngine.resolveVoiceOverride(
                isFullscreen: true,
                category: .video,
                mode: .L4,
                policy: FullscreenVoicePolicy(video: "allow_voice", gameL2: "silent_bubble", gameL3: "allow_voice")
            ),
            "allow_voice"
        )
        XCTAssertEqual(
            ScreenPerceptionEngine.resolveVoiceOverride(
                isFullscreen: true,
                category: .browser,
                mode: .L4,
                policy: FullscreenVoicePolicy(video: "allow_voice", gameL2: "allow_voice", gameL3: "allow_voice")
            ),
            "silent_bubble"
        )

        // 3. Silent bubble completion-driven chaining fires back-to-back automatically when started,
        // and switching out of L4 immediately cancels pending chain tasks.
        http.clearRequests()
        await engine.setSuperModeTimingForTesting(silentChainDelay: 0.05)
        await engine.start()
        try? await Task.sleep(for: .milliseconds(260))
        let chainedTriggers = http.requests(forPath: "/api/proactive/trigger").count
        XCTAssertGreaterThanOrEqual(chainedTriggers, 2, "Expected >= 2 chained L4 silent triggers, got \(chainedTriggers)")

        await engine.setScreenMode(.L2)
        let pendingAfterExit = await engine.hasPendingSuperModeChain
        XCTAssertFalse(pendingAfterExit)
        let countAtExit = http.requests(forPath: "/api/proactive/trigger").count
        try? await Task.sleep(for: .milliseconds(150))
        XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, countAtExit, "L4 chain must stop immediately on mode exit")
        await engine.stop()
    }

    func testAC05L4SuperModeSpokenFallingEdgeChainingAndSpeechStartGraceFallback() async {
        // Part A: Spoken mode waits for `isSpeaking: true -> false` falling edge before chaining.
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_l4_voice"}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":true}"#.utf8))
        }

        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 100)),
            ocrProvider: MockOCRProvider(result: .empty),
            clock: clock,
            initialMode: .L4
        )
        await engine.setSuperModeTimingForTesting(
            silentChainDelay: 0.05,
            postSpeechChainDelay: 0.04,
            speechStartGrace: 0.12,
            errorBackoff: 0.5
        )
        await engine.start()

        // Wait for initial L4 trigger
        try? await Task.sleep(for: .milliseconds(60))
        XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, 1)
        let awaitingBeforeSpeech = await engine.isSuperModeAwaitingSpeechEnd
        XCTAssertTrue(awaitingBeforeSpeech)

        // Speech starts -> grace timer is cancelled and NO second trigger fires while speaking!
        await engine.updateBusyState(PetBusyState(isSpeaking: true))
        try? await Task.sleep(for: .milliseconds(220))
        XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, 1, "Must NOT fire second trigger while isSpeaking == true")

        // Speech ends (`true -> false` falling edge, even with lastInteractionEndedAt = now) -> chains promptly!
        await engine.updateBusyState(PetBusyState(isSpeaking: false, lastInteractionEndedAt: clock.now))
        try? await Task.sleep(for: .milliseconds(120))
        XCTAssertGreaterThanOrEqual(http.requests(forPath: "/api/proactive/trigger").count, 2, "Must chain next L4 frame immediately after isSpeaking true -> false")
        await engine.stop()

        // Part B: Speech start grace fallback prevents deadlock if TTS never starts (`isSpeaking` stays false).
        let http2 = PerceptionHTTPClient()
        http2.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_l4_grace"}"#.utf8))
        }
        http2.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":true}"#.utf8))
        }
        let engine2 = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http2,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 140)),
            ocrProvider: MockOCRProvider(result: .empty),
            clock: MockClock(),
            initialMode: .L4
        )
        await engine2.setSuperModeTimingForTesting(
            silentChainDelay: 0.05,
            postSpeechChainDelay: 0.04,
            speechStartGrace: 0.10,
            errorBackoff: 0.5
        )
        await engine2.start()
        try? await Task.sleep(for: .milliseconds(280))
        XCTAssertGreaterThanOrEqual(http2.requests(forPath: "/api/proactive/trigger").count, 2, "Speech-start grace fallback must recover without deadlock")
        await engine2.stop()
    }

    func testAC05L4SuperModeSingleFlightBusyYieldAndErrorBackoff() async {
        let baseNow = Date(timeIntervalSince1970: 1_765_860_000)
        // 1. Strict single-flight yield on P0 streaming / speaking / pending L2 / user typing.
        let blockingStates: [(String, PetBusyState)] = [
            ("p0_streaming", PetBusyState(isStreamingTurn: true)),
            ("speaking", PetBusyState(isSpeaking: true)),
            ("pending_l2", PetBusyState(hasPendingL2Confirm: true)),
            ("user_typing", PetBusyState(isUserTyping: true)),
        ]
        for (label, state) in blockingStates {
            let http = PerceptionHTTPClient()
            let engine = ScreenPerceptionEngine(
                config: makeTestConfig(),
                httpClient: http,
                contextProvider: MockFrontmostContextProvider(),
                captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 180)),
                ocrProvider: MockOCRProvider(result: .empty),
                clock: MockClock(date: baseNow),
                initialMode: .L4
            )
            await engine.updateBusyState(state)
            let out = await engine.runSampleTick()
            XCTAssertEqual(out, .droppedBusy(event: .visualChange), "L4 must yield on \(label)")
            XCTAssertTrue(http.requests(forPath: "/api/attachments/stage").isEmpty, "L4 must not upload while \(label)")
            XCTAssertTrue(http.requests(forPath: "/api/proactive/trigger").isEmpty, "L4 must not trigger while \(label)")
        }

        // 2. 3.0s error backoff on VISION_NET_ERROR and emitted==false / accepted==false.
        let errorPayloads: [(String, (Int, Data))] = [
            ("VISION_NET_ERROR", (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"error_code":"VISION_NET_ERROR"}"#.utf8))),
            ("emitted_false", (200, Data(#"{"ok":true,"accepted":true,"emitted":false}"#.utf8))),
            ("accepted_false", (200, Data(#"{"ok":true,"accepted":false,"skip_reason":"busy"}"#.utf8))),
            ("http_500", (500, Data(#"{"ok":false,"error":"internal"}"#.utf8))),
        ]
        for (label, response) in errorPayloads {
            let http = PerceptionHTTPClient()
            http.setHandler(forPath: "/api/attachments/stage") { _ in
                (200, Data(#"{"ok":true,"attachment_id":"att_err"}"#.utf8))
            }
            let callIndex = CounterBox()
            http.setHandler(forPath: "/api/proactive/trigger") { _ in
                let idx = callIndex.value
                callIndex.increment()
                if idx == 0 {
                    return response
                }
                return (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":false}"#.utf8))
            }
            let clock = MockClock(date: baseNow)
            let engine = ScreenPerceptionEngine(
                config: makeTestConfig(),
                httpClient: http,
                contextProvider: MockFrontmostContextProvider(),
                captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 180)),
                ocrProvider: MockOCRProvider(result: .empty),
                clock: clock,
                initialMode: .L4
            )

            let errOut = await engine.runSampleTick()
            XCTAssertEqual(errOut, .triggered(event: .visualChange, attachmentId: "att_err", accepted: false, voiceOverride: "auto"), "Expected failure for \(label)")
            let backoffUntil = await engine.superModeBackoffUntil
            XCTAssertEqual(backoffUntil, baseNow.addingTimeInterval(3.0), "Expected exact 3.0s backoff for \(label)")

            // At +1.0s: still inside 3.0s backoff -> cooldownActive (~2.0s remaining), zero extra trigger call.
            clock.advance(by: 1.0)
            let held = await engine.runSampleTick()
            if case let .cooldownActive(ev, remaining) = held {
                XCTAssertEqual(ev, .visualChange)
                XCTAssertEqual(remaining, 2.0, accuracy: 0.05, "Wrong remaining backoff for \(label)")
            } else {
                XCTFail("Expected 3.0s backoff .cooldownActive for \(label), got \(held)")
            }
            XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, 1)

            // At +3.1s: backoff expired -> next trigger succeeds!
            clock.advance(by: 2.1)
            let recovered = await engine.runSampleTick()
            XCTAssertEqual(recovered, .triggered(event: .visualChange, attachmentId: "att_err", accepted: true, voiceOverride: "auto"), "Expected recovery after 3.0s backoff for \(label)")
            XCTAssertEqual(http.requests(forPath: "/api/proactive/trigger").count, 2)
        }
    }

    // MARK: - Task 13 Verification Tests

    func testTask13L4UnconditionalAllowVoiceAcrossAllCategoriesAndFullscreenPolicies() async throws {
        let strictSilentPolicy = FullscreenVoicePolicy(
            video: VoicePolicy.silentBubble.rawValue,
            gameL2: VoicePolicy.silentBubble.rawValue,
            gameL3: VoicePolicy.silentBubble.rawValue
        )
        let allowVideoAndGamePolicy = FullscreenVoicePolicy(
            video: VoicePolicy.allowVoice.rawValue,
            gameL2: VoicePolicy.silentBubble.rawValue,
            gameL3: VoicePolicy.allowVoice.rawValue
        )

        for category in ScreenAppCategory.allCases {
            // Windowed L4 returns `auto` so focus-mute/global-mute can silence L4.
            XCTAssertEqual(
                ScreenPerceptionEngine.resolveVoiceOverride(
                    isFullscreen: false,
                    category: category,
                    mode: .L4,
                    policy: strictSilentPolicy
                ),
                VoicePolicy.auto.rawValue,
                "Windowed L4 should return auto for \(category.rawValue)"
            )
            // Fullscreen L4 respects fullscreen voice policy (strict silent -> silent_bubble for all categories).
            XCTAssertEqual(
                ScreenPerceptionEngine.resolveVoiceOverride(
                    isFullscreen: true,
                    category: category,
                    mode: .L4,
                    policy: strictSilentPolicy
                ),
                VoicePolicy.silentBubble.rawValue,
                "Fullscreen L4 must respect silent policy for \(category.rawValue)"
            )
        }
        XCTAssertEqual(
            ScreenPerceptionEngine.resolveVoiceOverride(isFullscreen: true, category: .video, mode: .L4, policy: allowVideoAndGamePolicy),
            VoicePolicy.allowVoice.rawValue
        )
        XCTAssertEqual(
            ScreenPerceptionEngine.resolveVoiceOverride(isFullscreen: true, category: .game, mode: .L4, policy: allowVideoAndGamePolicy),
            VoicePolicy.allowVoice.rawValue
        )

        // End-to-end sample tick in L4 while playing fullscreen video with silent_bubble video policy.
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_fs_vid"}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":false}"#.utf8))
        }
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Champions League Final",
            category: "video",
            isFullscreen: true
        ))
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 768, height: 432, gray: 130)),
            ocrProvider: MockOCRProvider(),
            clock: MockClock(),
            initialMode: .L4,
            fullscreenVoicePolicy: strictSilentPolicy
        )
        let out = await engine.runSampleTick()
        XCTAssertEqual(out, .triggered(event: .visualChange, attachmentId: "att_fs_vid", accepted: true, voiceOverride: "silent_bubble"))
        let req = try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").first)
        let body = try decodeJSONDict(req.bodyData)
        XCTAssertEqual(body["voice_override"] as? String, "silent_bubble")
        XCTAssertEqual(body["is_fullscreen"] as? Bool, true)
        XCTAssertEqual(body["frontmost_category"] as? String, "video")
    }

    func testTask13TieredResolutionFastJPEGTranscoderAndOnDemand1440Retention() async throws {
        // 1. Direct single-pass FastJPEGTranscoder check on matching-size image.
        let exact768 = makeNoisyRGBImage(width: 768, height: 432)
        let directData = try XCTUnwrap(FastJPEGTranscoder.encodeSinglePass(cgImage: exact768, quality: 0.72))
        XCTAssertGreaterThan(directData.count, 500)
        XCTAssertEqual(directData.prefix(2), Data([0xFF, 0xD8]))

        // L4 profile enforces <= 768px and <= 220KB (225_280 bytes) even on high-entropy noisy frame.
        let hugeNoisy = makeNoisyRGBImage(width: 2400, height: 1350)
        let l4Profile = ScreenPerceptionEngine.autoCaptureProfile(for: .L4)
        XCTAssertEqual(l4Profile.maxLongEdge, 768)
        XCTAssertEqual(l4Profile.compressionFactor, 0.72, accuracy: 1e-6)
        XCTAssertEqual(l4Profile.maxBytes, 225_280)
        let l4Encoded = try XCTUnwrap(ScreenPerceptionEngine.encodeFrameJPEG(
            hugeNoisy,
            maxLongEdge: l4Profile.maxLongEdge,
            compressionFactor: l4Profile.compressionFactor,
            maxBytes: l4Profile.maxBytes
        ))
        XCTAssertLessThanOrEqual(max(l4Encoded.width, l4Encoded.height), 768)
        XCTAssertLessThanOrEqual(l4Encoded.data.count, 225_280)
        XCTAssertEqual(l4Encoded.data.prefix(2), Data([0xFF, 0xD8]))

        // L2/L3 profile enforces <= 896px and <= 256KB (262_144 bytes).
        let l2Profile = ScreenPerceptionEngine.autoCaptureProfile(for: .L2)
        let l3Profile = ScreenPerceptionEngine.autoCaptureProfile(for: .L3)
        XCTAssertEqual(l2Profile, l3Profile)
        XCTAssertEqual(l2Profile.maxLongEdge, 896)
        XCTAssertEqual(l2Profile.compressionFactor, 0.74, accuracy: 1e-6)
        XCTAssertEqual(l2Profile.maxBytes, 262_144)
        let l2Encoded = try XCTUnwrap(ScreenPerceptionEngine.encodeFrameJPEG(
            hugeNoisy,
            maxLongEdge: l2Profile.maxLongEdge,
            compressionFactor: l2Profile.compressionFactor,
            maxBytes: l2Profile.maxBytes
        ))
        XCTAssertLessThanOrEqual(max(l2Encoded.width, l2Encoded.height), 896)
        XCTAssertLessThanOrEqual(l2Encoded.data.count, 262_144)

        // 2. End-to-end verification of capture maxLongEdge tiering vs on-demand 1440px retention.
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_tiered"}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":false}"#.utf8))
        }
        http.setHandler(forPath: "/api/perception/screen_frame") { _ in
            (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }

        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 2000, height: 1000, gray: 150))
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "4K Video",
            category: "video",
            isFullscreen: false
        ))
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: capture,
            ocrProvider: MockOCRProvider(),
            clock: clock,
            initialMode: .L4
        )

        // L4 auto tick -> 768x384
        _ = await engine.runSampleTick()
        XCTAssertEqual(capture.recordedMaxLongEdges.last, 768)
        let l4Stage = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/attachments/stage").last).bodyData)
        XCTAssertEqual(l4Stage["width"] as? Int, 768)
        XCTAssertEqual(l4Stage["height"] as? Int, 384)
        let l4B64 = try XCTUnwrap(l4Stage["data_b64"] as? String)
        let l4Bytes = try XCTUnwrap(Data(base64Encoded: l4B64))
        XCTAssertLessThanOrEqual(l4Bytes.count, 225_280)

        // L3 auto tick -> 896x448 inline_frame in /api/proactive/trigger (zero extra /api/attachments/stage call)
        let stageCountBeforeL3 = http.requests(forPath: "/api/attachments/stage").count
        await engine.setScreenMode(.L3)
        clock.advance(by: 60)
        capture.setImage(makeSolidImage(width: 2000, height: 1000, gray: 20))
        for _ in 0..<5 {
            _ = await engine.runSampleTick()
            clock.advance(by: 5)
        }
        XCTAssertEqual(capture.recordedMaxLongEdges.last, 896)
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, stageCountBeforeL3)
        let l3Trig = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
        let l3Stage = try XCTUnwrap(l3Trig["inline_frame"] as? [String: Any])
        XCTAssertNil(l3Stage["preceding_frames"]) // all five frames identical
        XCTAssertEqual(l3Stage["width"] as? Int, 896)
        XCTAssertEqual(l3Stage["height"] as? Int, 448)

        // On-demand `handleScreenCaptureRequest` without maxLongEdge -> retains 1440px!
        let ok = await engine.handleScreenCaptureRequest(
            ScreenCaptureRequestedPayload(requestId: "scr_hd_1440", reason: "read_screen_context", maxLongEdge: nil)
        )
        XCTAssertTrue(ok)
        XCTAssertEqual(capture.recordedMaxLongEdges.last, 1440)
        let hdFrame = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/perception/screen_frame").last).bodyData)
        XCTAssertEqual(hdFrame["width"] as? Int, 1440)
        XCTAssertEqual(hdFrame["height"] as? Int, 720)
    }

    func testTask13StaticFrameZeroUploadVisionReuseAndSelfContainedPayload() async throws {
        let http = PerceptionHTTPClient()
        let stageCounter = CounterBox()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            stageCounter.increment()
            return (200, Data(#"{"ok":true,"attachment_id":"att_vis_\#(stageCounter.value)"}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":false}"#.utf8))
        }

        let secretToken = "sk-proj-WindowTitleLeakTest987654321"
        let clock = MockClock(date: Date(timeIntervalSince1970: 1_766_000_000))
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Match 88min \(secretToken)",
            category: "video",
            isFullscreen: true
        ))
        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 768, height: 432, gray: 100))
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: capture,
            ocrProvider: MockOCRProvider(),
            clock: clock,
            initialMode: .L4
        )

        // Tick 1: first visual trigger uploads frame, embeds redacted app metadata, skips redundant /api/perception/screen.
        let out1 = await engine.runSampleTick()
        XCTAssertEqual(out1, .triggered(event: .visualChange, attachmentId: "att_vis_1", accepted: true, voiceOverride: "silent_bubble"))
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, 1)
        XCTAssertEqual(http.requests(forPath: "/api/perception/screen").count, 0, "L4 self-contained trigger must merge redundant /api/perception/screen")
        let trig1 = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
        XCTAssertEqual(trig1["app_name"] as? String, "IINA")
        XCTAssertEqual(trig1["bundle_id"] as? String, "com.colliderli.iina")
        let title1 = try XCTUnwrap(trig1["window_title"] as? String)
        XCTAssertFalse(title1.contains(secretToken))
        XCTAssertTrue(title1.contains(SecretRedactor.placeholder))
        XCTAssertEqual(trig1["reuse_last_vision"] as? Bool, false)

        // Tick 2 (+12s, same window, tiny diff 0.008 < 0.018): 0 upload, reuse_last_vision == true!
        clock.advance(by: 12.0)
        capture.setImage(makeSolidImage(width: 768, height: 432, gray: 102)) // diff = 2/255 ≈ 0.0078 < 0.018
        let out2 = await engine.runSampleTick()
        XCTAssertEqual(out2, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "silent_bubble"))
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, 1, "Static frame within 45s must not call /api/attachments/stage")
        XCTAssertEqual(http.requests(forPath: "/api/perception/screen").count, 0)
        let reuseCountAfter2 = await engine.staticVisionReuseCount
        XCTAssertEqual(reuseCountAfter2, 1)
        let trig2 = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
        XCTAssertNil(trig2["attachment_id"])
        XCTAssertEqual(trig2["reuse_last_vision"] as? Bool, true)
        XCTAssertEqual(trig2["app_name"] as? String, "IINA")
        XCTAssertEqual(trig2["bundle_id"] as? String, "com.colliderli.iina")
        XCTAssertLessThan(trig2["frame_diff_score"] as? Double ?? 1.0, 0.018)

        // Tick 3 (+34s -> 46s since last visual upload > 45s): forces fresh frame upload!
        clock.advance(by: 34.0)
        let out3 = await engine.runSampleTick()
        XCTAssertEqual(out3, .triggered(event: .visualChange, attachmentId: "att_vis_2", accepted: true, voiceOverride: "silent_bubble"))
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, 2)
        let trig3 = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
        XCTAssertEqual(trig3["reuse_last_vision"] as? Bool, false)

        // Tick 4 (+5s, window changed even with 0 diff): forces fresh upload!
        clock.advance(by: 5.0)
        ctx.set(app: FrontmostAppInfo(
            bundleId: "com.apple.Safari",
            appName: "Safari",
            windowTitle: "Post-Match Stats",
            category: "browser",
            isFullscreen: false
        ))
        let out4 = await engine.runSampleTick()
        XCTAssertEqual(out4, .triggered(event: .visualChange, attachmentId: "att_vis_3", accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, 3)
        let trig4 = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
        XCTAssertEqual(trig4["app_name"] as? String, "Safari")
        XCTAssertEqual(trig4["bundle_id"] as? String, "com.apple.Safari")
        XCTAssertEqual(trig4["window_title"] as? String, "Post-Match Stats")
        XCTAssertEqual(trig4["reuse_last_vision"] as? Bool, false)

        // A failed new capture cannot keep the pre-change reference alive.
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":false,"skip_reason":"VISION_UNAVAILABLE"}"#.utf8))
        }
        capture.setImage(makeSolidImage(width: 768, height: 432, gray: 220))
        clock.advance(by: 5)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, 4)
        clock.advance(by: 10)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: "/api/attachments/stage").count, 5)
        let retry = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
        XCTAssertEqual(retry["reuse_last_vision"] as? Bool, false)
    }

    func testTask13L4SkipsOCRForVideoRunsFastOCRForIDEStuckAndCachesSCShareableFilter() async throws {
        // 1. L4 skips blocking OCR on video/browser/game frames (`ocrExecutionCount == 0`),
        //    but runs `.fast` OCR on `.ide` frames so 3-minute stuck-error detection still fires.
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_ocr_test"}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":false}"#.utf8))
        }

        let clock = MockClock(date: Date(timeIntervalSince1970: 1_766_100_000))
        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Anime EP1",
            category: "video",
            isFullscreen: true
        ))
        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 768, height: 432, gray: 60))
        let ocr = MockOCRProvider(result: OCRResult(
            text: "Traceback (most recent call last): RuntimeError: explosion failed",
            charCount: 64,
            charDensity: 1.4
        ))
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: capture,
            ocrProvider: ocr,
            clock: clock,
            initialMode: .L4
        )

        // Video & browser frames in L4 -> zero OCR calls.
        _ = await engine.runSampleTick()
        ctx.set(app: FrontmostAppInfo(bundleId: "com.apple.Safari", appName: "Safari", windowTitle: "News", category: "browser", isFullscreen: false))
        capture.setImage(makeSolidImage(width: 768, height: 432, gray: 180))
        _ = await engine.runSampleTick()
        let ocrAfterNonIDE = await engine.ocrExecutionCount
        XCTAssertEqual(ocrAfterNonIDE, 0)
        XCTAssertEqual(ocr.callCount, 0)

        // Switch to IDE with error OCR -> runs `.fast` OCR and triggers `.longFocusOrStuck` after 3 min!
        ctx.set(app: FrontmostAppInfo(bundleId: "com.apple.dt.Xcode", appName: "Xcode", windowTitle: "App.swift", category: "ide", isFullscreen: false))
        capture.setImage(makeSolidImage(width: 768, height: 432, gray: 40))
        _ = await engine.runSampleTick()
        let ocrAfterIDE1 = await engine.ocrExecutionCount
        XCTAssertEqual(ocrAfterIDE1, 1)
        XCTAssertEqual(ocr.recordedSpeeds, [.fast])

        clock.advance(by: 190) // > 180s stuck error threshold
        capture.setImage(makeSolidImage(width: 768, height: 432, gray: 220))
        let stuckOut = await engine.runSampleTick()
        XCTAssertEqual(stuckOut, .triggered(event: .longFocusOrStuck, attachmentId: "att_ocr_test", accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(ocr.recordedSpeeds, [.fast, .fast])

        // 2. SystemScreenCaptureProvider 10.0s filter cache TTL, explicit invalidation, and workspace switch invalidation.
        let cacheClock = MockClock(date: Date(timeIntervalSince1970: 1_766_200_000))
        let loaderCalls = CounterBox()
        let testFrame = makeSolidImage(width: 768, height: 432, gray: 90)
        let provider = SystemScreenCaptureProvider(
            filterCacheTTL: SystemScreenCaptureProvider.filterCacheTTLSeconds,
            clock: cacheClock,
            permissionChecker: { true },
            targetLoader: {
                loaderCalls.increment()
                return ShareableFilterTarget(displayID: 1, displayWidth: 1920, displayHeight: 1080, contentFilter: nil)
            },
            frameCapturer: { _, _ in testFrame },
            observeWorkspaceActivation: true
        )

        XCTAssertEqual(SystemScreenCaptureProvider.filterCacheTTLSeconds, 10.0)
        _ = try await provider.captureSingleFrame(maxLongEdge: 768)
        XCTAssertEqual(loaderCalls.value, 1)
        XCTAssertEqual(provider.filterCacheMissCount, 1)
        XCTAssertEqual(provider.filterCacheHitCount, 0)
        XCTAssertTrue(provider.hasCachedFilter)

        // Within 10.0s -> cache hit, 0 extra SCShareableContent lookup!
        cacheClock.advance(by: 4.5)
        _ = try await provider.captureSingleFrame(maxLongEdge: 768)
        cacheClock.advance(by: 4.5) // total 9.0s < 10.0s
        _ = try await provider.captureSingleFrame(maxLongEdge: 768)
        XCTAssertEqual(loaderCalls.value, 1)
        XCTAssertEqual(provider.filterCacheHitCount, 2)

        // Past 10.0s TTL -> refreshes cache.
        cacheClock.advance(by: 1.5) // total 10.5s >= 10.0s
        _ = try await provider.captureSingleFrame(maxLongEdge: 768)
        XCTAssertEqual(loaderCalls.value, 2)
        XCTAssertEqual(provider.filterCacheMissCount, 2)

        // Foreground app switch notification immediately invalidates filter cache.
        NSWorkspace.shared.notificationCenter.post(name: NSWorkspace.didActivateApplicationNotification, object: nil)
        XCTAssertFalse(provider.hasCachedFilter)
        _ = try await provider.captureSingleFrame(maxLongEdge: 768)
        XCTAssertEqual(loaderCalls.value, 3)

        // Explicit invalidateFilterCache() clears cache immediately.
        provider.invalidateFilterCache()
        XCTAssertFalse(provider.hasCachedFilter)
        _ = try await provider.captureSingleFrame(maxLongEdge: 768)
        XCTAssertEqual(loaderCalls.value, 4)
    }

    // MARK: - Task 14 Verification Tests

    func testPermissionSharedByWatchAndRegionAndRecoveredWithoutPrompt() async {
        let grants = CounterBox()
        let prompts = CounterBox()
        let provider = SystemScreenCaptureProvider(
            permissionChecker: { grants.value > 0 },
            permissionRequester: { prompts.increment(); return false },
            targetLoader: {
                ShareableFilterTarget(displayID: 1, displayWidth: 128, displayHeight: 72, contentFilter: nil)
            },
            observeWorkspaceActivation: false
        )
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(), httpClient: PerceptionHTTPClient(), captureProvider: provider
        )
        let denied = await engine.verifyAndRequestCapturePermission()
        XCTAssertFalse(denied)
        XCTAssertFalse(provider.requestPermissionOnce())
        XCTAssertEqual(prompts.value, 1)
        grants.increment()
        let recovered = await engine.verifyAndRequestCapturePermission()
        XCTAssertTrue(recovered)
        let degraded = await engine.captureDegraded
        XCTAssertFalse(degraded)
        XCTAssertTrue(provider.requestPermissionOnce())
        XCTAssertEqual(prompts.value, 1)
    }

    func testExistingPermissionNeverPrompts() {
        let calls = CounterBox()
        let provider = SystemScreenCaptureProvider(
            permissionChecker: { true },
            permissionRequester: { calls.increment(); return false },
            observeWorkspaceActivation: false
        )
        XCTAssertTrue(provider.requestPermissionOnce())
        XCTAssertEqual(calls.value, 0)
    }

    func testTask14LivePermissionProbeCatches3801AndZeroFakeFlash() async throws {
        // 1. CGPreflight=true false positive with SCShareableContent -3801 -> probeLiveCapturePermission() returns false & invalidates cache.
        let err3801 = NSError(domain: "com.apple.ScreenCaptureKit.SCStreamErrorDomain", code: -3801)
        let deniedProvider = SystemScreenCaptureProvider(
            permissionChecker: { true },
            targetLoader: { throw err3801 },
            observeWorkspaceActivation: false
        )
        let deniedProbe = await deniedProvider.probeLiveCapturePermission()
        XCTAssertFalse(deniedProbe)
        XCTAssertGreaterThanOrEqual(deniedProvider.filterCacheInvalidationCount, 1)
        XCTAssertFalse(deniedProvider.hasCachedFilter)

        // 2. Valid provider returns true and reuses filter cache within TTL.
        let loadCount = CounterBox()
        let okProvider = SystemScreenCaptureProvider(
            filterCacheTTL: 10.0,
            clock: MockClock(),
            permissionChecker: { true },
            targetLoader: {
                loadCount.increment()
                return ShareableFilterTarget(displayID: 1, displayWidth: 1920, displayHeight: 1080, contentFilter: nil)
            },
            observeWorkspaceActivation: false
        )
        let firstOk = await okProvider.probeLiveCapturePermission()
        let secondOk = await okProvider.probeLiveCapturePermission()
        XCTAssertTrue(firstOk)
        XCTAssertTrue(secondOk)
        XCTAssertEqual(loadCount.value, 1)

        // 3. Engine verifyAndRequestCapturePermission & zero fake flash + capture_degraded/permission_denied payload on -3801.
        let http = PerceptionHTTPClient()
        let flashCount = CounterBox()
        let degradedEvents = CounterBox()
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: deniedProvider,
            ocrProvider: MockOCRProvider(),
            clock: MockClock(),
            initialMode: .L2,
            onWatchSampleTriggered: { flashCount.increment() },
            onCaptureDegradedChanged: { if $0 { degradedEvents.increment() } }
        )
        let verified = await engine.verifyAndRequestCapturePermission()
        XCTAssertFalse(verified)
        let degraded = await engine.captureDegraded
        XCTAssertTrue(degraded)
        XCTAssertEqual(degradedEvents.value, 1)

        let capture = MockScreenCaptureProvider(permitted: true)
        capture.setError(err3801)
        let engine2 = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: capture,
            ocrProvider: MockOCRProvider(),
            clock: MockClock(),
            initialMode: .L2,
            onWatchSampleTriggered: { flashCount.increment() }
        )
        _ = await engine2.runSampleTick()
        XCTAssertEqual(flashCount.value, 0, "Failed capture (-3801) must NOT trigger fake watch indicator flash")
        let reqDenied = try XCTUnwrap(http.requests(forPath: "/api/perception/screen").last)
        let bodyDenied = try decodeJSONDict(reqDenied.bodyData)
        XCTAssertEqual(bodyDenied["capture_degraded"] as? Bool, true)
        XCTAssertEqual(bodyDenied["permission_denied"] as? Bool, true)

        // A transient capture failure following a denial is not another TCC denial.
        capture.setError(ScreenCaptureError.noDisplayAvailable)
        _ = await engine2.runSampleTick()
        let temporary = try XCTUnwrap(http.requests(forPath: "/api/perception/screen").last)
        let bodyTemporary = try decodeJSONDict(temporary.bodyData)
        XCTAssertEqual(bodyTemporary["capture_degraded"] as? Bool, true)
        XCTAssertEqual(bodyTemporary["permission_denied"] as? Bool, false)
        XCTAssertEqual(flashCount.value, 0)

        // Recovery flash fires once captureSingleFrame succeeds and clears degraded/permission_denied.
        capture.setError(nil)
        _ = await engine2.runSampleTick()
        XCTAssertEqual(flashCount.value, 1)
        let reqOk = try XCTUnwrap(http.requests(forPath: "/api/perception/screen").last)
        let bodyOk = try decodeJSONDict(reqOk.bodyData)
        XCTAssertEqual(bodyOk["capture_degraded"] as? Bool, false)
        XCTAssertEqual(bodyOk["permission_denied"] as? Bool, false)
    }

    func testTask14OnDemandScreenCaptureFastFail() async throws {
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/perception/screen_frame") { _ in
            (200, Data(#"{"ok":true,"accepted":true}"#.utf8))
        }
        let flashCount = CounterBox()
        let capture = MockScreenCaptureProvider(permitted: false)
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: capture,
            ocrProvider: MockOCRProvider(),
            clock: MockClock(),
            initialMode: .L2,
            onWatchSampleTriggered: { flashCount.increment() }
        )

        // 1. Missing permission -> immediate SCREEN_PERMISSION_DENIED fast-fail, 0 flash.
        let r1 = await engine.handleScreenCaptureRequest(ScreenCaptureRequestedPayload(requestId: "req_no_perm"))
        XCTAssertFalse(r1)
        XCTAssertEqual(flashCount.value, 0)
        let b1 = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/perception/screen_frame").last).bodyData)
        XCTAssertEqual(b1["client_id"] as? String, "pet-main")
        XCTAssertEqual(b1["request_id"] as? String, "req_no_perm")
        XCTAssertEqual(b1["ok"] as? Bool, false)
        XCTAssertEqual(b1["error_code"] as? String, "SCREEN_PERMISSION_DENIED")
        XCTAssertNil(b1["data_b64"])

        // 2. -3801 thrown during captureSingleFrame -> SCREEN_PERMISSION_DENIED, 0 flash.
        capture.setPermitted(true)
        capture.setError(NSError(domain: "com.apple.ScreenCaptureKit.SCStreamErrorDomain", code: -3801))
        let r2 = await engine.handleScreenCaptureRequest(ScreenCaptureRequestedPayload(requestId: "req_3801"))
        XCTAssertFalse(r2)
        XCTAssertEqual(flashCount.value, 0)
        let b2 = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/perception/screen_frame").last).bodyData)
        XCTAssertEqual(b2["request_id"] as? String, "req_3801")
        XCTAssertEqual(b2["ok"] as? Bool, false)
        XCTAssertEqual(b2["error_code"] as? String, "SCREEN_PERMISSION_DENIED")

        // 3. Non-permission capture error -> SCREEN_CAPTURE_FAILED, 0 flash.
        capture.setError(ScreenCaptureError.noDisplayAvailable)
        let r3 = await engine.handleScreenCaptureRequest(ScreenCaptureRequestedPayload(requestId: "req_nodisp"))
        XCTAssertFalse(r3)
        XCTAssertEqual(flashCount.value, 0)
        let b3 = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/perception/screen_frame").last).bodyData)
        XCTAssertEqual(b3["request_id"] as? String, "req_nodisp")
        XCTAssertEqual(b3["ok"] as? Bool, false)
        XCTAssertEqual(b3["error_code"] as? String, "SCREEN_CAPTURE_FAILED")
    }

    func testTask14ProactiveTriggerTimeoutSelfAppFallbackNudgeAndWatchdog() async throws {
        XCTAssertEqual(ScreenPerceptionEngine.proactiveTriggerTimeoutSeconds, 30.0)
        XCTAssertEqual(ScreenPerceptionEngine.superModeMaxSpeechDurationSeconds, 45.0)

        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_t14"}"#.utf8))
        }
        let failOnce = CounterBox()
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            let idx = failOnce.value
            failOnce.increment()
            if idx == 1 {
                return (500, Data(#"{"ok":false}"#.utf8))
            }
            return (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":false}"#.utf8))
        }

        let ctx = MockFrontmostContextProvider(app: FrontmostAppInfo(
            bundleId: PetConstants.bundleIdentifier,
            appName: "MeguminDesktopPet",
            windowTitle: "Alert",
            category: "other",
            isFullscreen: false
        ))
        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 768, height: 432, gray: 120))
        let clock = MockClock(date: Date(timeIntervalSince1970: 1_766_300_000))
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: capture,
            ocrProvider: MockOCRProvider(),
            clock: clock,
            initialMode: .L4
        )

        // 1. Self-app with no prior external app -> skipped (0 captures, 0 HTTP).
        let skipSelf = await engine.runSampleTick()
        XCTAssertEqual(skipSelf, .excludedApp(bundleId: PetConstants.bundleIdentifier))
        XCTAssertEqual(capture.captureCalls, 0)

        // 2. External app succeeds and verifies explicit 30.0s timeout on /api/proactive/trigger.
        ctx.set(app: FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: "PetAppDelegate.swift",
            category: "ide",
            isFullscreen: false
        ))
        let extOut = await engine.runSampleTick()
        XCTAssertEqual(extOut, .triggered(event: .visualChange, attachmentId: "att_t14", accepted: true, voiceOverride: "auto"))
        let triggerReq = try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last)
        XCTAssertEqual(triggerReq.timeout, 30.0, accuracy: 1e-6)

        // 3. Subsequent tick seeing com.megumin.desktop-pet falls back to last external app (Xcode).
        ctx.set(app: FrontmostAppInfo(
            bundleId: PetConstants.bundleIdentifier,
            appName: "MeguminDesktopPet",
            windowTitle: "MiniInput",
            category: "other",
            isFullscreen: false
        ))
        let fallbackOut = await engine.runSampleTick()
        XCTAssertEqual(fallbackOut, .triggered(event: .visualChange, attachmentId: nil, accepted: false, voiceOverride: "auto"))
        let fbBody = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: "/api/proactive/trigger").last).bodyData)
        XCTAssertEqual(fbBody["bundle_id"] as? String, "com.apple.dt.Xcode")

        // 4. nudgeSuperModeNow() clears lastRejectedTriggerAt & superModeBackoffUntil and triggers immediate re-capture.
        let rejectedBefore = await engine.lastRejectedTriggerAt
        let backoffBefore = await engine.superModeBackoffUntil
        XCTAssertNotNil(rejectedBefore)
        XCTAssertNotNil(backoffBefore)
        await engine.nudgeSuperModeNow()
        let rejectedAfter = await engine.lastRejectedTriggerAt
        let backoffAfter = await engine.superModeBackoffUntil
        XCTAssertNil(rejectedAfter)
        XCTAssertNil(backoffAfter)

        // 5. Watchdog unlocks stuck isSpeaking + isSuperModeAwaitingSpeechEnd when audioPlaying: false is missed.
        let httpW = PerceptionHTTPClient()
        httpW.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_wd"}"#.utf8))
        }
        httpW.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":true}"#.utf8))
        }
        let clockW = MockClock(date: Date(timeIntervalSince1970: 1_766_400_000))
        let wdEngine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: httpW,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 768, height: 432, gray: 90)),
            ocrProvider: MockOCRProvider(),
            clock: clockW,
            initialMode: .L4
        )
        await wdEngine.setSuperModeTimingForTesting(
            silentChainDelay: 0.5,
            postSpeechChainDelay: 0.5,
            speechStartGrace: 0.5,
            errorBackoff: 0.5,
            maxSpeechDuration: 0.09
        )
        await wdEngine.start()
        try? await Task.sleep(for: .milliseconds(35))
        XCTAssertEqual(httpW.requests(forPath: "/api/proactive/trigger").count, 1)
        await wdEngine.updateBusyState(PetBusyState(isSpeaking: true))
        // Never send audioPlaying: false — wait past maxSpeechDuration (0.09s) for watchdog recovery.
        try? await Task.sleep(for: .milliseconds(160))
        let wdBusy = await wdEngine.busyState
        XCTAssertFalse(wdBusy.isSpeaking, "Watchdog must clear stuck isSpeaking")
        XCTAssertGreaterThanOrEqual(httpW.requests(forPath: "/api/proactive/trigger").count, 2, "Watchdog must resume L4 chaining")
        await wdEngine.stop()
    }

    func testTask14VerifyPermissionInvalidatesCacheWithinTTLAndDelayedSpeechEndClearsWait() async {
        // 1. Revocation within < 10s TTL (without workspace activation) is caught by verifyAndRequestCapturePermission(),
        //    while probeLiveCapturePermission() itself still honors the 10s filter cache.
        final class RevocableFlag: @unchecked Sendable {
            private let lock = NSLock()
            private var revoked = false
            func setRevoked(_ v: Bool) { lock.withLock { revoked = v } }
            var isRevoked: Bool { lock.withLock { revoked } }
        }
        let flag = RevocableFlag()
        let err3801 = NSError(domain: "com.apple.ScreenCaptureKit.SCStreamErrorDomain", code: -3801)
        let probeClock = MockClock(date: Date(timeIntervalSince1970: 1_766_500_000))
        let provider = SystemScreenCaptureProvider(
            filterCacheTTL: 10.0,
            clock: probeClock,
            permissionChecker: { true },
            targetLoader: {
                if flag.isRevoked { throw err3801 }
                return ShareableFilterTarget(displayID: 1, displayWidth: 1920, displayHeight: 1080, contentFilter: nil)
            },
            observeWorkspaceActivation: false
        )
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: PerceptionHTTPClient(),
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: provider,
            ocrProvider: MockOCRProvider(),
            clock: probeClock,
            initialMode: .L2
        )

        let initialOk = await engine.verifyAndRequestCapturePermission()
        XCTAssertTrue(initialOk)
        XCTAssertTrue(provider.hasCachedFilter)

        // Revoke permission after only 2s (< 10s TTL), no workspace activation notification.
        probeClock.advance(by: 2.0)
        flag.setRevoked(true)
        let cachedProbe = await provider.probeLiveCapturePermission()
        XCTAssertTrue(cachedProbe, "Direct probeLiveCapturePermission() preserves 10s TTL cache")

        let explicitVerify = await engine.verifyAndRequestCapturePermission()
        XCTAssertFalse(explicitVerify, "Explicit verifyAndRequestCapturePermission() must invalidate cache and catch -3801 within < 10s")
        XCTAssertFalse(provider.hasCachedFilter)
        let degradedAfterRevoke = await engine.captureDegraded
        XCTAssertTrue(degradedAfterRevoke)

        // 2. Delayed audioPlaying: false arriving after 45.0s (when wasSpeaking is already false via clock)
        //    must still clear isSuperModeAwaitingSpeechEnd and cancel the watchdog.
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: "/api/attachments/stage") { _ in
            (200, Data(#"{"ok":true,"attachment_id":"att_delay"}"#.utf8))
        }
        http.setHandler(forPath: "/api/proactive/trigger") { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true,"should_speak":true}"#.utf8))
        }
        let delayClock = MockClock(date: Date(timeIntervalSince1970: 1_766_600_000))
        let delayEngine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: MockScreenCaptureProvider(image: makeSolidImage(width: 768, height: 432, gray: 110)),
            ocrProvider: MockOCRProvider(),
            clock: delayClock,
            initialMode: .L4
        )
        _ = await delayEngine.runSampleTick()
        let awaitingBefore = await delayEngine.isSuperModeAwaitingSpeechEnd
        XCTAssertTrue(awaitingBefore)
        await delayEngine.updateBusyState(PetBusyState(isSpeaking: true, speakingStartedAt: delayClock.now))

        // Advance mock clock past 45.0s so isSpeakingEffectively (wasSpeaking) becomes false.
        delayClock.advance(by: 46.0)
        let busyAt46 = await delayEngine.busyState
        XCTAssertFalse(busyAt46.isSpeakingEffectively(now: delayClock.now))

        // Delayed audioPlaying: false arrives -> must clear isSuperModeAwaitingSpeechEnd and watchdog.
        await delayEngine.updateBusyState(PetBusyState(isSpeaking: false, lastInteractionEndedAt: delayClock.now))
        let awaitingAfter = await delayEngine.isSuperModeAwaitingSpeechEnd
        let hasPendingAfter = await delayEngine.hasPendingSuperModeChain
        XCTAssertFalse(awaitingAfter, "Delayed isSpeaking=false past 45s must clear isSuperModeAwaitingSpeechEnd")
        XCTAssertFalse(hasPendingAfter)
    }
}

private func makeNoisyRGBImage(width: Int, height: Int) -> CGImage {
    let bytesPerRow = width * 4
    var pixels = [UInt8](repeating: 0, count: height * bytesPerRow)
    var state: UInt32 = 0x9E37_79B9
    for idx in stride(from: 0, to: pixels.count, by: 4) {
        state = state &* 1_664_525 &+ 1_013_904_223
        pixels[idx] = UInt8((state >> 16) & 0xFF)
        pixels[idx + 1] = UInt8((state >> 8) & 0xFF)
        pixels[idx + 2] = UInt8(state & 0xFF)
        pixels[idx + 3] = 255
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
        bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue),
        provider: provider,
        decode: nil,
        shouldInterpolate: true,
        intent: .defaultIntent
    )!
}
