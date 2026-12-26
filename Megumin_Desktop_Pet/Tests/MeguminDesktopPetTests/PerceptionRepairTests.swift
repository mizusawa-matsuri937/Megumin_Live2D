import CoreGraphics
import XCTest
@testable import MeguminDesktopPet

private actor CaptionFixture: VideoAudioCaptionEngineProtocol {
    private(set) var enabled = false
    var pending = false
    var version: UInt64 = 0
    var captions: [AudioCaptionEntry] = []
    var wake: (@Sendable () async -> Void)?
    var title: Int?

    func updateScope(enabled: Bool, screenMode: ScreenWatchMode, category: ScreenAppCategory, app: FrontmostAppInfo?, excludedBundleIds: Set<String>, generation: UInt64, windowTitleHash: Int?, now: Date) {
        self.enabled = enabled
        self.title = windowTitleHash
    }
    func updateSpeakingState(isSpeaking: Bool, at now: Date) {}
    func consumeSnapshot(forGeneration generation: UInt64, bundleId: String, appName: String, titleHash: Int, now: Date) -> VideoAudioCaptionSnapshot {
        defer { pending = false }
        return pending ? .init(entries: [.init(secondsAgo: 1, text: "七点")], hasNewCaption: true) : .empty
    }
    func newCaption(_ text: String = "七点") async {
        pending = true
        version += 1
        captions.append(.init(secondsAgo: 1, text: text))
        await wake?()
    }
    func peekSnapshot(forGeneration generation: UInt64, bundleId: String, appName: String, titleHash: Int, now: Date) -> VideoAudioCaptionSnapshot {
        pending ? .init(entries: captions, hasNewCaption: true, version: version) : .empty
    }
    func acknowledgeCaption(version: UInt64) { if version == self.version { pending = false } }
    func setCaptionWakeHandler(_ handler: (@Sendable () async -> Void)?) { wake = handler }
    func invalidateAndClear() { enabled = false; pending = false; captions = [] }
    func stop() { invalidateAndClear() }
}

final class PerceptionRepairTests: XCTestCase, @unchecked Sendable {
    let path = "/api/proactive/trigger"
    let app = FrontmostAppInfo(bundleId: "com.colliderli.iina", appName: "IINA", windowTitle: "EP7", category: "video", isFullscreen: false)

    func testClassifier() {
        for title in ["哔哩哔哩 - 搜索", "首页 - 西瓜视频", "YouTube 首页", "YouTube", "西瓜视频", ""] {
            XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.apple.Safari", windowTitle: title), .browser)
        }
        for title in ["动画 - B站", "动画 第1集", "动画 - 西瓜视频"] {
            XCTAssertEqual(AppCategoryClassifier.classify(bundleId: "com.apple.Safari", windowTitle: title), .video)
        }
    }

    func testDoneEdgeOrder() async throws {
        for edge in 0...2 {
            let clock = MockClock()
            let supervisor = BackendSupervisor(config: makeTestConfig(), httpClient: PerceptionHTTPClient(), nowProvider: { clock.now })
            func send(_ name: String, _ value: String) async throws {
                let envelope = try XCTUnwrap(SSEEnvelope.parse(eventName: name, data: Data(value.utf8)))
                await supervisor.processSSEEnvelope(envelope)
            }
            try await send("snapshot", #"{"screen_mode":"L3"}"#)
            try await send("proactive_utterance", #"{"source":"screen_proactive","utterance_id":"u1","lease_epoch":1,"audio_target_client_id":"pet-main","should_speak":true}"#)
            let done = #"{"phase":"stream_done","source":"screen_proactive","utterance_id":"u1","lease_epoch":1}"#
            let audio = CaptionFixture(), http = PerceptionHTTPClient()
            let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
                contextProvider: MockFrontmostContextProvider(app: app), captureProvider: MockScreenCaptureProvider(),
                ocrProvider: MockOCRProvider(result: .empty), clock: clock, initialMode: .L3, videoAudioCaptionEngine: audio)
            await engine.setL3VideoAudioCaptionEnabled(true)
            http.setHandler(forPath: path) { _ in (200, Data(#"{"ok":true,"accepted":true}"#.utf8)) }
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
            _ = await engine.runSampleTick()
            if edge == 0 { try await send("proactive_utterance", done) }
            await supervisor.postActivity(audioPlaying: true, utteranceID: "u1", leaseEpoch: 1)
            await engine.updateBusyState(await supervisor.busyState)
            if edge == 1 { try await send("proactive_utterance", done) }
            await supervisor.postActivity(audioPlaying: false, utteranceID: "u1", leaseEpoch: 1)
            await engine.updateBusyState(await supervisor.busyState)
            if edge == 2 { try await send("proactive_utterance", done) }
            clock.advance(by: 2.2)
            let busy = await supervisor.busyState
            XCTAssertFalse(busy.isBusy(now: clock.now))
            await audio.newCaption()
            _ = await engine.runSampleTick()
            XCTAssertEqual(http.requests(forPath: path).count, 2)
            let payload = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: path).last).bodyData)
            XCTAssertEqual((payload["audio_captions"] as? [[String: Any]])?.last?["text"] as? String, "七点")
            XCTAssertEqual(payload["caption_version"] as? Int, 1)
        }
    }

    func testStaticOCRAndPetForeground() async throws {
        let clock = MockClock(), audio = CaptionFixture(), ocr = MockOCRProvider(result: .empty)
        let ctx = MockFrontmostContextProvider(app: app)
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: PerceptionHTTPClient(), contextProvider: ctx, captureProvider: MockScreenCaptureProvider(), ocrProvider: ocr, clock: clock, initialMode: .L3, videoAudioCaptionEngine: audio)
        await engine.setL3VideoAudioCaptionEnabled(true)
        for _ in 0...9 {
            _ = await engine.runSampleTick()
            while await engine.hasPendingL3VideoOCRTask { await Task.yield() }
            clock.advance(by: 3)
        }
        XCTAssertGreaterThan(ocr.callCount, 1)
        ctx.set(app: .init(bundleId: PetConstants.bundleIdentifier, appName: "Pet", windowTitle: "", category: "other", isFullscreen: false))
        _ = await engine.runSampleTick()
        let enabled = await audio.enabled
        XCTAssertFalse(enabled)
    }

    func testStaticCaptionDeferred() async throws {
        let clock = MockClock(), audio = CaptionFixture(), http = PerceptionHTTPClient()
        let capture = MockScreenCaptureProvider()
        http.setHandler(forPath: path) { _ in (200, Data(#"{"ok":true,"accepted":false,"skip_reason":"observed","next_look_s":10}"#.utf8)) }
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http, contextProvider: MockFrontmostContextProvider(app: app), captureProvider: capture, ocrProvider: MockOCRProvider(result: .empty), clock: clock, initialMode: .L3, videoAudioCaptionEngine: audio)
        await engine.setL3VideoAudioCaptionEnabled(true)
        for gray: UInt8 in [0, 100, 200] {
            capture.setImage(makeSolidImage(width: 128, height: 72, gray: gray))
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
        }
        await audio.newCaption()
        for _ in 1...19 {
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
        }
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 2)
        let payload = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: path).last).bodyData)
        XCTAssertEqual((payload["audio_captions"] as? [[String: Any]])?.last?["text"] as? String, "七点")
    }

    func testBudgetRecoveryKeepsOnlyOnePendingChange() async throws {
        let clock = MockClock(), audio = CaptionFixture(), http = PerceptionHTTPClient()
        let capture = MockScreenCaptureProvider()
        http.setHandler(forPath: path) { _ in (200, Data(#"{"ok":true,"accepted":true}"#.utf8)) }
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
            contextProvider: MockFrontmostContextProvider(app: app), captureProvider: capture,
            ocrProvider: MockOCRProvider(result: .empty), clock: clock, initialMode: .L3, videoAudioCaptionEngine: audio)
        await engine.setL3VideoAudioCaptionEnabled(true)
        for gray: UInt8 in [0, 100, 200, 0] {
            capture.setImage(makeSolidImage(width: 128, height: 72, gray: gray))
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
        }
        XCTAssertEqual(http.requests(forPath: path).count, 2)
        clock.advance(by: 11)
        await audio.newCaption()
        for _ in 0..<16 {
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
        }
        XCTAssertEqual(http.requests(forPath: path).count, 2)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 3)
        let payload = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: path).last).bodyData)
        XCTAssertEqual((payload["audio_captions"] as? [[String: Any]])?.last?["text"] as? String, "七点")
        let pending = await audio.pending
        XCTAssertFalse(pending)
    }

    func testThreeCaptionsDuringFlightAndRevocation() async throws {
        for change in ["same", "window", "disable"] {
            let clock = MockClock(), audio = CaptionFixture(), http = PerceptionHTTPClient()
            let capture = MockScreenCaptureProvider(), ctx = MockFrontmostContextProvider(app: app)
            let gate = DispatchSemaphore(value: 0)
            defer { gate.signal() }
            http.setHandler(forPath: path) { _ in
                _ = gate.wait(timeout: .now() + 5)
                return (200, Data(#"{"ok":true,"accepted":true,"utterance_id":"u1"}"#.utf8))
            }
            let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
                contextProvider: ctx, captureProvider: capture, ocrProvider: MockOCRProvider(result: .empty),
                clock: clock, initialMode: .L3, videoAudioCaptionEngine: audio)
            await engine.setL3VideoAudioCaptionEnabled(true)
            capture.onCapture { clock.advance(by: 0.5) }
            await engine.start()
            let deadline = ContinuousClock.now + .seconds(4)
            while http.requests(forPath: path).isEmpty && ContinuousClock.now < deadline {
                try await Task.sleep(for: .milliseconds(10))
            }
            for word in ["七点", "蓝色", "雨伞"] { await audio.newCaption(word) }
            _ = await engine.runSampleTick()
            XCTAssertEqual(http.requests(forPath: path).count, 1)
            let first = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: path).first).bodyData)
            let scope = try XCTUnwrap(first["audio_scope"] as? String)
            if change == "window" {
                ctx.set(app: .init(bundleId: app.bundleId, appName: app.appName, windowTitle: app.windowTitle,
                    category: app.category, isFullscreen: false, localProcessID: 300, localWindowID: 42, localDisplayID: 2))
                _ = await engine.runSampleTick()
            }
            if change == "disable" { await engine.setL3VideoAudioCaptionEnabled(false) }
            http.setHandler(forPath: path) { _ in (200, Data(#"{"ok":true,"accepted":true}"#.utf8)) }
            gate.signal()
            if change == "same" {
                let wake = ContinuousClock.now + .seconds(0.8)
                while http.requests(forPath: path).count < 2 && ContinuousClock.now < wake {
                    try await Task.sleep(for: .milliseconds(10))
                }
                XCTAssertEqual(http.requests(forPath: path).count, 2)
                let payload = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: path).last).bodyData)
                let captions = try XCTUnwrap(payload["audio_captions"] as? [[String: Any]])
                XCTAssertEqual(captions.compactMap { $0["text"] as? String }, ["七点", "蓝色", "雨伞"])
                XCTAssertEqual(payload["caption_version"] as? Int, 3)
                XCTAssertEqual(payload["audio_scope"] as? String, scope)
            } else {
                try await Task.sleep(for: .milliseconds(100))
                for _ in 0..<3 { _ = await engine.runSampleTick() }
                let markers = try http.requests(forPath: "/api/perception/screen").map { try decodeJSONDict($0.bodyData) }
                let marker = try XCTUnwrap(markers.first { $0["invalidate_scope"] as? String == scope })
                XCTAssertEqual(marker["window_changed"] as? Bool, change == "window" ? true : nil)
                for request in http.requests(forPath: path).dropFirst() {
                    let body = try decodeJSONDict(request.bodyData)
                    XCTAssertNil(body["audio_captions"])
                    XCTAssertNotEqual(body["audio_scope"] as? String, scope)
                }
            }
            await engine.stop()
        }
    }

    func testWindowChangeIsDistinctFromHardRevocationAfterPublication() async throws {
        let terminal = FrontmostAppInfo(bundleId: "com.apple.Terminal", appName: "Terminal",
            windowTitle: "private-title", category: "terminal", isFullscreen: false)
        for reason in ["terminal", "duringCapture", "lock", "permission", "mode", "excluded", "stop"] {
            let clock = MockClock(), http = PerceptionHTTPClient()
            let context = MockFrontmostContextProvider(app: app), capture = MockScreenCaptureProvider()
            http.setHandler(forPath: path) { _ in
                (200, Data(#"{"ok":true,"accepted":true,"utterance_id":"u1","should_speak":true}"#.utf8))
            }
            let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
                contextProvider: context, captureProvider: capture, ocrProvider: MockOCRProvider(result: .empty),
                clock: clock, initialMode: .L3, excludedBundleIds: reason == "excluded" ? [terminal.bundleId] : [],
                videoAudioCaptionEngine: CaptionFixture())
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
            _ = await engine.runSampleTick()
            let request = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: path).first).bodyData)
            let scope = try XCTUnwrap(request["audio_scope"] as? String)
            switch reason {
            case "lock": await engine.notifyScreenSleepOrLock()
            case "mode": await engine.setScreenMode(.L0)
            case "stop": await engine.stop()
            default:
                if reason == "duringCapture" {
                    capture.onCapture { context.set(app: terminal) }
                } else {
                    if reason == "permission" { capture.setPermitted(false) }
                    context.set(app: terminal)
                }
                clock.advance(by: 1)
                _ = await engine.runSampleTick()
            }
            let deadline = ContinuousClock.now + .seconds(1)
            var event: [String:Any]?
            repeat {
                event = try http.requests(forPath: "/api/perception/screen")
                    .map { try decodeJSONDict($0.bodyData) }.first { $0["invalidate_scope"] as? String == scope }
                if event != nil { break }
                try await Task.sleep(for: .milliseconds(5))
            } while ContinuousClock.now < deadline
            let marker = try XCTUnwrap(event, reason)
            XCTAssertEqual(marker["invalidated"] as? Bool, true)
            XCTAssertEqual(marker["window_changed"] as? Bool, ["terminal","duringCapture"].contains(reason) ? true : nil, reason)
            XCTAssertNil(marker["frontmost_app"])
            XCTAssertNil(marker["audio_captions"])
            XCTAssertNil(marker["window_title"])
            if reason == "terminal" {
                context.set(app: app)
                _ = await engine.runSampleTick()
                func hardStops() throws -> Int {
                    try http.requests(forPath: "/api/perception/screen")
                        .map { try decodeJSONDict($0.bodyData) }
                        .filter { $0["invalidate_scope"] as? String == scope && $0["window_changed"] == nil }.count
                }
                XCTAssertEqual(try hardStops(), 0)
                await engine.notifyScreenSleepOrLock()
                let limit = ContinuousClock.now + .seconds(1)
                while try hardStops() == 0 && ContinuousClock.now < limit {
                    try await Task.sleep(for: .milliseconds(5))
                }
                XCTAssertEqual(try hardStops(), 1)
            }
            await engine.stop()
        }
    }

    func testWindowChangeDoesNotOverwriteActualPlaybackWithLateCancellation() {
        let state = L3Diagnostics(), id = UUID().uuidString
        state.begin(observationID: id, version: nil, count: 0)
        state.playback(observationID: id, state: "playing")
        state.scheduling("window_changed")
        state.finish(observationID: id, response: ["outcome": "cancelled"])
        XCTAssertTrue(state.lines(enabled: true).joined().contains("播放中"))
        state.playback(observationID: id, state: "ended")
        XCTAssertTrue(state.lines(enabled: true).joined().contains("已播毕"))
        state.scheduling("cancelled")
        XCTAssertFalse(state.isCurrent(id))
    }

    func testExplicitBrowserSelectionAndIdenticalTitleSwitch() async throws {
        let clock = MockClock(), audio = CaptionFixture(), http = PerceptionHTTPClient()
        func browser(_ id: UInt32) -> FrontmostAppInfo {
            .init(bundleId: "com.google.Chrome", appName: "Chrome", windowTitle: "动画第1集 - B站", category: "video",
                  isFullscreen: false, localProcessID: 100, localWindowID: id, localDisplayID: 2)
        }
        let ctx = MockFrontmostContextProvider(app: browser(12))
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
            contextProvider: ctx, captureProvider: MockScreenCaptureProvider(), ocrProvider: MockOCRProvider(result: .empty),
            clock: clock, initialMode: .L3, videoAudioCaptionEngine: audio)
        await engine.setL3VideoAudioCaptionEnabled(true)
        _ = await engine.runSampleTick()
        let before = await audio.enabled
        XCTAssertFalse(before)
        let allowed = await engine.authorizeCurrentBrowserAudio()
        XCTAssertTrue(allowed)
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        let enabled = await audio.enabled, hash = await audio.title
        XCTAssertTrue(enabled)
        XCTAssertEqual(hash, browser(12).windowTitle.hashValue)
        ctx.set(app: browser(13))
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        let after = await audio.enabled
        XCTAssertFalse(after)
        let encoded = try decodeJSONDict(JSONEncoder().encode(browser(12)))
        XCTAssertEqual(Set(encoded.keys), ["bundle_id", "app_name", "window_title", "category", "is_fullscreen"])
    }

    func testLateLeaseStopAndPlaybackPrecedingSSE() async throws {
        let clock = MockClock()
        let supervisor = BackendSupervisor(config: makeTestConfig(), httpClient: PerceptionHTTPClient(), nowProvider: { clock.now })
        func send(_ name: String, _ value: String) async throws {
            let envelope = try XCTUnwrap(SSEEnvelope.parse(eventName: name, data: Data(value.utf8)))
            await supervisor.processSSEEnvelope(envelope)
        }
        try await send("snapshot", #"{"screen_mode":"L3"}"#)
        await supervisor.postActivity(audioPlaying: true, utteranceID: "u2", leaseEpoch: 2)
        try await send("proactive_utterance", #"{"source":"screen_proactive","utterance_id":"u2","lease_epoch":2,"audio_target_client_id":"pet-main","should_speak":true}"#)
        await supervisor.postActivity(audioPlaying: false, utteranceID: "u1", leaseEpoch: 1)
        let active = await supervisor.busyState
        XCTAssertTrue(active.isSpeaking)
        await supervisor.postActivity(audioPlaying: false, utteranceID: "u2", leaseEpoch: 2)
        let idle = await supervisor.busyState
        XCTAssertFalse(idle.isBusy(now: clock.now))
        try await send("turn_started", "{}")
        try await send("turn_done", "{}")
        let user = await supervisor.busyState
        XCTAssertTrue(user.isBusy(now: clock.now.addingTimeInterval(11.9)))
        XCTAssertFalse(user.isBusy(now: clock.now.addingTimeInterval(12)))
    }

    func testSubtitleStripChangesBeforeCacheTimeout() async throws {
        let clock = MockClock(), audio = CaptionFixture(), http = PerceptionHTTPClient()
        let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 256, height: 144, gray: 0))
        let ocr = MockOCRProvider(result: .empty)
        http.setHandler(forPath: path) { _ in (200, Data(#"{"ok":true,"accepted":true}"#.utf8)) }
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
            contextProvider: MockFrontmostContextProvider(app: app), captureProvider: capture,
            ocrProvider: ocr, clock: clock, initialMode: .L3, videoAudioCaptionEngine: audio)
        _ = await engine.runSampleTick()
        while await engine.hasPendingL3VideoOCRTask { await Task.yield() }
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        let ctx = try XCTUnwrap(CGContext(data: nil, width: 256, height: 144, bitsPerComponent: 8, bytesPerRow: 256,
            space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue))
        ctx.setFillColor(gray: 1, alpha: 1)
        ctx.fill(CGRect(x: 90, y: 14, width: 70, height: 4))
        capture.setImage(try XCTUnwrap(ctx.makeImage()))
        ocr.setResult(.init(text: "看见那条石桥了吗", charCount: 8, charDensity: 0.1))
        clock.advance(by: 2.5)
        _ = await engine.runSampleTick()
        while await engine.hasPendingL3VideoOCRTask { await Task.yield() }
        let diff = await engine.lastFrameDiffScore
        XCTAssertLessThan(diff, FrameDiffAnalyzer.staticFrameSkipThreshold)
        XCTAssertEqual(ocr.callCount, 2)
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        let payload = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: path).last).bodyData)
        XCTAssertEqual(payload["ocr_text"] as? String, "看见那条石桥了吗")
    }

    func testTailTimeoutIsPublishedAndNoReplayOnStaticScene() async throws {
        let clock = MockClock(), http = PerceptionHTTPClient()
        http.setHandler(forPath: path) { _ in
            (200, Data(#"{"ok":true,"accepted":true,"outcome":"tail_timeout","error_code":"VISION_NET_ERROR","should_speak":true,"utterance_id":"u1"}"#.utf8))
        }
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
            contextProvider: MockFrontmostContextProvider(app: app), captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(result: .empty), clock: clock, initialMode: .L3, videoAudioCaptionEngine: CaptionFixture())
        _ = await engine.runSampleTick()
        clock.advance(by: 0.5)
        let result = await engine.runSampleTick()
        XCTAssertEqual(result, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        clock.advance(by: 15)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        let rejected = await engine.lastRejectedTriggerAt
        XCTAssertNil(rejected)
    }
}

extension PerceptionRepairTests {
    func testMissingNativeSSERequiresCurrentObservationAndOwnedLease() async throws {
        for scenario in ["current", "wrongID", "wrongLease", "otherOwner", "userTurn", "lowerMode"] {
            let clock = MockClock()
            let supervisor = BackendSupervisor(config: makeTestConfig(), httpClient: PerceptionHTTPClient(), nowProvider: { clock.now })
            func send(_ type: String, _ payload: [String: Any]) async throws {
                let data = try JSONSerialization.data(withJSONObject: payload)
                let ev = try XCTUnwrap(SSEEnvelope.parse(eventName: type, data: data))
                await supervisor.processSSEEnvelope(ev)
            }
            let id = UUID().uuidString
            L3Diagnostics.shared.begin(observationID: id, version: 1, count: 1)
            try await send("snapshot", ["screen_mode": scenario == "lowerMode" ? "L2" : "L3",
                                        "audio_lease": ["owner_client_id": scenario == "otherOwner" ? "remote" : "pet-main",
                                                        "lease_epoch": 7]])
            if scenario == "userTurn" { try await send("turn_started", [:]) }
            for playing in [true, false] {
                await supervisor.postActivity(audioPlaying: playing, utteranceID: "u1",
                                              leaseEpoch: scenario == "wrongLease" ? 5 : 7,
                                              observationID: scenario == "wrongID" ? UUID().uuidString : id)
                clock.advance(by: 0.35)
            }
            let state = await supervisor.busyState
            XCTAssertEqual(state.isBusy(now: clock.now.addingTimeInterval(2.2)), scenario != "current", scenario)
            XCTAssertEqual(state.lastInteractionEndedAt == nil, scenario == "current", scenario)
        }
    }

    func testReplayAfterSnapshotCannotRollBackSettingsOrLease() async throws {
        let supervisor = BackendSupervisor(config: makeTestConfig(), httpClient: PerceptionHTTPClient())
        func send(_ seq: Int, _ type: String, _ payload: [String: Any]) async throws {
            let wire = try JSONSerialization.data(withJSONObject: ["seq": seq, "type": type, "payload": payload])
            let ev = try XCTUnwrap(SSEEnvelope.parse(eventName: type, data: wire))
            await supervisor.processSSEEnvelope(ev)
        }
        try await send(118, "snapshot", ["screen_mode": "L0", "audio_lease": ["owner_client_id": "remote", "lease_epoch": 8]])
        try await send(111, "settings_changed", ["screen_mode": "L3"])
        try await send(112, "audio_lease_changed", ["audio_lease": ["owner_client_id": "pet-main", "lease_epoch": 7]])
        let mode = await supervisor.currentSyncState?.screenMode
        let epoch = await supervisor.currentLease?.leaseEpoch
        let seq = await supervisor.lastEventId
        XCTAssertEqual(mode, "L0")
        XCTAssertEqual(epoch, 8)
        XCTAssertEqual(seq, "118")
        try await send(1, "snapshot", ["screen_mode": "L2", "audio_lease": ["owner_client_id": "remote", "lease_epoch": 1]])
        let restartMode = await supervisor.currentSyncState?.screenMode
        let restarted = await supervisor.currentLease?.leaseEpoch
        XCTAssertEqual(restartMode, "L2")
        XCTAssertEqual(restarted, 1)
    }
}

extension PerceptionRepairTests {
    func testLastCreditCoalescesTwoBackToBackRecognitions() async throws {
        for budget in L3ObservationBudget.allCases {
            let http = PerceptionHTTPClient()
            let audio = CaptionFixture()
            http.setHandler(forPath: path) { _ in
                (200, Data(#"{"ok":true,"accepted":false,"outcome":"observed","skip_reason":"observed"}"#.utf8))
            }
            let engine = ScreenPerceptionEngine(
                config: makeTestConfig(), httpClient: http, contextProvider: MockFrontmostContextProvider(app: app),
                captureProvider: MockScreenCaptureProvider(), ocrProvider: MockOCRProvider(result: .empty),
                initialMode: .L3, videoAudioCaptionEngine: audio
            )
            await engine.setL3Budget(budget)
            await engine.setL3VideoAudioCaptionEnabled(true)
            await engine.start()
            let deadline = ContinuousClock.now + .seconds(2)
            while http.requests(forPath: path).isEmpty && ContinuousClock.now < deadline {
                try await Task.sleep(for: .milliseconds(10))
            }
            try await Task.sleep(for: .milliseconds(40))
            await audio.newCaption("A")
            try await Task.sleep(for: .milliseconds(50))
            await audio.newCaption("B")
            try await Task.sleep(for: .milliseconds(300))
            let outbound = http.requests(forPath: path)
            await engine.stop()
            XCTAssertEqual(outbound.count, 2)
            let payload = try decodeJSONDict(try XCTUnwrap(outbound.last).bodyData)
            let captions = try XCTUnwrap(payload["audio_captions"] as? [[String: Any]])
            XCTAssertEqual(captions.compactMap { $0["text"] as? String }, ["A", "B"])
        }
    }
}
