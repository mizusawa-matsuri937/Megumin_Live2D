import CoreGraphics
import Foundation
import XCTest
@testable import MeguminDesktopPet

private final class AsyncGate: @unchecked Sendable {
    private let lock = NSLock()
    private var released = false
    private var waiters: [CheckedContinuation<Void, Never>] = []

    func wait() async {
        await withCheckedContinuation { continuation in
            let shouldResumeNow = lock.withLock { () -> Bool in
                if released { return true }
                waiters.append(continuation)
                return false
            }
            if shouldResumeNow {
                continuation.resume()
            }
        }
    }

    func release() {
        let toResume = lock.withLock { () -> [CheckedContinuation<Void, Never>] in
            released = true
            let current = waiters
            waiters.removeAll()
            return current
        }
        for continuation in toResume {
            continuation.resume()
        }
    }
}

private final class DelayedVideoOCRProvider: OCRProviderProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var nextResult: OCRResult
    private var delayNanoseconds: UInt64
    private var gate: AsyncGate?
    private var _callCount = 0
    private var _recordedSpeeds: [OCRRecognitionSpeed] = []
    private var _recordedROIs: [CGRect?] = []

    init(
        result: OCRResult,
        delayNanoseconds: UInt64 = 0,
        gate: AsyncGate? = nil
    ) {
        self.nextResult = result
        self.delayNanoseconds = delayNanoseconds
        self.gate = gate
    }

    var callCount: Int { lock.withLock { _callCount } }
    var recordedSpeeds: [OCRRecognitionSpeed] { lock.withLock { _recordedSpeeds } }
    var recordedROIs: [CGRect?] { lock.withLock { _recordedROIs } }

    func configure(
        result: OCRResult? = nil,
        delayNanoseconds: UInt64? = nil,
        gate: AsyncGate? = nil,
        clearGate: Bool = false
    ) {
        lock.withLock {
            if let result { self.nextResult = result }
            if let delayNanoseconds { self.delayNanoseconds = delayNanoseconds }
            if clearGate {
                self.gate = nil
            } else if let gate {
                self.gate = gate
            }
        }
    }

    func recognizeText(in image: CGImage) async throws -> OCRResult {
        try await recognizeText(in: image, speed: .accurate, regionOfInterest: nil)
    }

    func recognizeText(in image: CGImage, speed: OCRRecognitionSpeed) async throws -> OCRResult {
        try await recognizeText(in: image, speed: speed, regionOfInterest: nil)
    }

    func recognizeText(
        in image: CGImage,
        speed: OCRRecognitionSpeed,
        regionOfInterest: CGRect?
    ) async throws -> OCRResult {
        _ = image
        let (result, delay, activeGate) = lock.withLock { () -> (OCRResult, UInt64, AsyncGate?) in
            _callCount += 1
            _recordedSpeeds.append(speed)
            _recordedROIs.append(regionOfInterest)
            return (nextResult, delayNanoseconds, gate)
        }
        if let activeGate {
            await activeGate.wait()
        } else if delay > 0 {
            try await Task.sleep(nanoseconds: delay)
        }
        return result
    }
}

final class AdaptiveL3Tests: XCTestCase {
    private let stage = "/api/attachments/stage"
    private let perception = "/api/perception/screen"
    private let trigger = "/api/proactive/trigger"

    private func fixture(
        reply: String = #"{"ok":true,"accepted":false,"skip_reason":"observed"}"#,
        app: FrontmostAppInfo = FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: "ScreenPerceptionEngine.swift",
            category: "ide",
            isFullscreen: false
        ),
        ocr: any OCRProviderProtocol = MockOCRProvider()
    ) -> (ScreenPerceptionEngine, MockClock, MockScreenCaptureProvider, PerceptionHTTPClient, MockFrontmostContextProvider) {
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: stage) { _ in (200, Data(#"{"attachment_id":"stage_1"}"#.utf8)) }
        http.setHandler(forPath: trigger) { _ in (200, Data(reply.utf8)) }
        let clock = MockClock()
        let capture = MockScreenCaptureProvider()
        let ctx = MockFrontmostContextProvider(app: app)
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
            contextProvider: ctx, captureProvider: capture,
            ocrProvider: ocr, clock: clock, initialMode: .L3)
        return (engine, clock, capture, http, ctx)
    }

    private func decodeInlineFrame(from triggerDict: [String: Any]) throws -> [String: Any] {
        try XCTUnwrap(triggerDict["inline_frame"] as? [String: Any])
    }

    func testFastAndStaticMeasurementsWithRollingBudgetAndSilentObservations() async throws {
        let files = tempImageFilesSnapshot()
        for motion in [false, true] {
            let (engine, clock, capture, http, _) = fixture()
            let start = clock.now
            await engine.setL3ModelProfile("openai_terra")
            var index = 0
            while clock.now.timeIntervalSince(start) < 120 {
                if motion {
                    capture.setImage(makeSolidImage(width: 128, height: 72, gray: UInt8(index.isMultiple(of: 2) ? 15 : 230)))
                }
                _ = await engine.runSampleTick()
                index += 1
                clock.advance(by: await engine.l3SampleInterval)
            }
            let requests = try http.requests(forPath: trigger).map { try decodeJSONDict($0.bodyData) }
            let offsets = try requests.map { try XCTUnwrap($0["captured_at"] as? Double) - start.timeIntervalSince1970 }
            XCTAssertTrue(requests.allSatisfy { $0["model_profile"] as? String == "openai_terra" })
            XCTAssertTrue(http.requests(forPath: stage).isEmpty, "L3 must merge frame inline and skip /api/attachments/stage")
            let rejected = await engine.lastRejectedTriggerAt
            XCTAssertNil(rejected)
            var counts: [Int] = []
            for req in requests {
                let inline = try decodeInlineFrame(from: req)
                XCTAssertEqual(inline["source"] as? String, "screen_auto")
                XCTAssertEqual(inline["mime_type"] as? String, "image/jpeg")
                let prior = inline["preceding_frames"] as? [[String: Any]] ?? []
                let ages = try prior.map { try XCTUnwrap($0["seconds_ago"] as? Double) }
                XCTAssertEqual(ages.sorted(by: >), ages)
                XCTAssertTrue(ages.allSatisfy { $0 > 0 && $0 <= 30 })
                XCTAssertEqual(Set(ages).count, ages.count)
                counts.append(ages.count + 1)
            }
            XCTAssertTrue(counts.allSatisfy { (1...5).contains($0) })
            let ocrCalls = await engine.ocrExecutionCount
            if motion {
                XCTAssertLessThanOrEqual(try XCTUnwrap(offsets.first), 2)
                XCTAssertGreaterThanOrEqual(offsets.count, 5)
                XCTAssertLessThanOrEqual(offsets.count, 2 + 2 * L3ObservationBudget.standard.rawValue)
                // Second trigger fires on the very next 0.5s sample using retained prior history (zero extra wait).
                XCTAssertEqual(offsets[1] - offsets[0], 0.5, accuracy: 1e-6)
                XCTAssertTrue(counts.contains(5))
                XCTAssertLessThan(ocrCalls, capture.captureCalls / 2)
            } else {
                XCTAssertEqual(counts, [1])
                XCTAssertLessThan(capture.captureCalls, 60)
            }
            print("L3 simulated 120s motion=\(motion) samples=\(capture.captureCalls) OCR=\(ocrCalls) trigger_s=\(offsets) frames=\(counts)")
        }
        XCTAssertEqual(tempImageFilesSnapshot().subtracting(files), [])
    }

    func testModelDeferralDoesNotForceStaticUploadOrBlockNewActivity() async throws {
        let (engine, clock, capture, http, _) = fixture(
            reply: #"{"ok":true,"accepted":false,"skip_reason":"observed","next_look_s":1000000}"#)
        for level: UInt8 in [0, 50, 100, 150, 200, 250] {
            capture.setImage(makeSolidImage(width: 128, height: 72, gray: level))
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
        }
        XCTAssertTrue(http.requests(forPath: stage).isEmpty)
        XCTAssertEqual(http.requests(forPath: trigger).count, 1)
        _ = await engine.runSampleTick()
        clock.advance(by: 1)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 0))
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 2)
        // Even if next_look_s expires while retained prior frames are still < 30s, static scene stays local.
        clock.advance(by: 20)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 2)
        clock.advance(by: 60)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 2)
    }

    func testSmoothInterpolationKeepsReversalAndDropsOldMotionWhenBudgetRecovers() async throws {
        let (engine, clock, capture, http, ctx) = fixture()
        func burst(_ levels: [UInt8]) async {
            for gray in levels {
                capture.setImage(makeSolidImage(width: 128, height: 72, gray: gray))
                _ = await engine.runSampleTick()
                clock.advance(by: 0.5)
            }
        }
        // Cold window smooth fade [10, 100, 190] -> interior linear frame 100 compacted out (1 preceding frame).
        await burst([10, 100, 190])
        // Switch window to verify reversal [10, 250, 10] preserves interior peak frame 250 (2 preceding frames).
        ctx.set(app: FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: "Reversal.swift",
            category: "ide",
            isFullscreen: false
        ))
        await burst([10, 250, 10])
        XCTAssertTrue(http.requests(forPath: stage).isEmpty)
        let triggers = http.requests(forPath: trigger)
        XCTAssertEqual(triggers.count, 2)
        let fade = try decodeInlineFrame(from: try decodeJSONDict(triggers[0].bodyData))
        let reversal = try decodeInlineFrame(from: try decodeJSONDict(triggers[1].bodyData))
        XCTAssertEqual((fade["preceding_frames"] as? [[String: Any]])?.count, 1)
        XCTAssertEqual((reversal["preceding_frames"] as? [[String: Any]])?.count, 2)

        // Credits exhausted -> motion burst followed by full 4s static backoff must NOT replay stale motion.
        await burst([80, 140, 200])
        for _ in 0..<10 {
            _ = await engine.runSampleTick()
            clock.advance(by: await engine.l3SampleInterval)
        }
        XCTAssertEqual(http.requests(forPath: trigger).count, 2, "Do not replay stale motion")
        // Fresh evidence resumes immediately (zero extra wait if prior frames still within 30s).
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 40))
        _ = await engine.runSampleTick()
        if http.requests(forPath: trigger).count == 2 {
            // If > 30s elapsed and prior frames expired, cold-window arc resumes on fresh burst.
            clock.advance(by: 0.5)
            await burst([80, 240])
        }
        XCTAssertEqual(http.requests(forPath: trigger).count, 3, "Resume on fresh evidence")
    }

    func testChangingModelCannotSubmitEarlierModelsFramesOrRefillBudget() async throws {
        let (engine, clock, capture, http, _) = fixture()
        await engine.setL3Budget(.economy)
        for (i, profile) in ["openai_chat", "deepseek", "gemini_flash"].enumerated() {
            await engine.setL3ModelProfile(profile)
            capture.setImage(makeSolidImage(width: 128, height: 72, gray: UInt8(20 * i)))
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
        }
        XCTAssertTrue(http.requests(forPath: stage).isEmpty)
        let requests = try http.requests(forPath: trigger).map { try decodeJSONDict($0.bodyData) }
        XCTAssertEqual(requests.count, 2)
        for req in requests {
            let inline = try decodeInlineFrame(from: req)
            XCTAssertNil(inline["preceding_frames"])
        }
        XCTAssertEqual(requests.compactMap { $0["model_profile"] as? String }, ["openai_chat", "deepseek"])
    }

    func testWindowChangeAfterStagingDiscardsFrameWithoutModelCall() async throws {
        // L4 still uses /api/attachments/stage -> window change during stage sends discard_only without model call.
        let client = PerceptionHTTPClient()
        let app = MockFrontmostContextProvider()
        let clock = MockClock()
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: client,
            contextProvider: app, captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(), clock: clock, initialMode: .L4)
        client.setHandler(forPath: stage) { _ in
            app.set(app: FrontmostAppInfo(bundleId: "test.window", appName: "Other",
                                          windowTitle: "Other", category: "other", isFullscreen: false))
            return (200, Data(#"{"attachment_id":"drop_me"}"#.utf8))
        }
        _ = await engine.runSampleTick()
        let deadline = ContinuousClock.now + .seconds(1)
        while client.requests(forPath: trigger).isEmpty && ContinuousClock.now < deadline {
            try await Task.sleep(for: .milliseconds(5))
        }
        let requests = client.requests(forPath: trigger)
        XCTAssertEqual(requests.count, 1)
        let body = try decodeJSONDict(try XCTUnwrap(requests.first).bodyData)
        XCTAssertEqual(body["discard_only"] as? Bool, true)
        XCTAssertEqual(body["attachment_id"] as? String, "drop_me")
        XCTAssertNil(body["event_type"])
        XCTAssertNil(body["data_b64"])

        // L3 skips staging completely: window change during in-flight /api/proactive/trigger sends invalidated: true.
        let l3Client = PerceptionHTTPClient()
        let l3App = MockFrontmostContextProvider()
        let l3Clock = MockClock()
        let l3Engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: l3Client,
            contextProvider: l3App, captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(), clock: l3Clock, initialMode: .L3)
        l3Client.setHandler(forPath: trigger) { _ in
            l3Clock.advance(by: 1)
            l3App.set(app: FrontmostAppInfo(bundleId: "test.window", appName: "Other",
                                            windowTitle: "Private", category: "other", isFullscreen: false))
            Thread.sleep(forTimeInterval: 0.4)
            return (200, Data(#"{"ok":true,"accepted":true,"emitted":true}"#.utf8))
        }
        _ = await l3Engine.runSampleTick()
        l3Clock.advance(by: 0.5)
        let outcome = await l3Engine.runSampleTick()
        XCTAssertEqual(outcome, .disabledL0)
        XCTAssertTrue(l3Client.requests(forPath: stage).isEmpty)
        let invReq = try XCTUnwrap(l3Client.requests(forPath: perception).last)
        let invBody = try decodeJSONDict(invReq.bodyData)
        XCTAssertEqual(invBody["invalidated"] as? Bool, true)
        let lastTriggerAt = await l3Engine.lastProactiveTriggerAt
        XCTAssertNil(lastTriggerAt)
    }

    func testPollerContinuesDuringOneSlowRequestWithoutQueuingAnother() async throws {
        let (engine, clock, capture, http, _) = fixture()
        let gate = DispatchSemaphore(value: 0)
        defer { gate.signal() }
        http.setHandler(forPath: trigger) { _ in
            _ = gate.wait(timeout: .now() + 5)
            return (200, Data(#"{"ok":true,"accepted":false,"skip_reason":"observed"}"#.utf8))
        }
        capture.onCapture {
            clock.advance(by: 0.5)
            capture.setImage(makeSolidImage(width: 128, height: 72, gray: UInt8((capture.captureCalls * 57) % 256)))
        }
        await engine.start()
        let deadline = ContinuousClock.now + .seconds(4)
        while capture.captureCalls < 6 && ContinuousClock.now < deadline {
            try await Task.sleep(for: .milliseconds(20))
        }
        await engine.stop()
        capture.onCapture {}
        XCTAssertGreaterThanOrEqual(capture.captureCalls, 6)
        XCTAssertTrue(http.requests(forPath: stage).isEmpty)
        XCTAssertEqual(http.requests(forPath: trigger).count, 1)
    }

    // MARK: - WP-3 Targeted Tests

    func testRollingHistoryGalleryZeroWaitWithPriorFramesColdWindowProtectionAndPrivacyClear() async throws {
        let gameApp = FrontmostAppInfo(
            bundleId: "com.valvesoftware.steam",
            appName: "Steam",
            windowTitle: "Boss Arena",
            category: "game",
            isFullscreen: false
        )
        let (engine, clock, capture, http, ctx) = fixture(
            reply: #"{"ok":true,"accepted":true,"emitted":true}"#,
            app: gameApp
        )

        // 1. Cold window NEVER fires an isolated single frame mid-motion; gathers multi-frame arc first.
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 20))
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 0, "Cold window must not fire isolated 1st frame")
        clock.advance(by: 0.5)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 150))
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 0, "Cold window continues gathering before firing")
        clock.advance(by: 0.5)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 60))
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 1)
        let firstInline = try decodeInlineFrame(from: try decodeJSONDict(try XCTUnwrap(http.requests(forPath: trigger).last).bodyData))
        let firstPrior = try XCTUnwrap(firstInline["preceding_frames"] as? [[String: Any]])
        XCTAssertEqual(firstPrior.count, 2)
        let historyAfterFirst = await engine.l3HistoryCount
        XCTAssertGreaterThanOrEqual(historyAfterFirst, 1, "Rolling history must retain prior frames after send")

        // 2. Reach full 4s static idle backoff on same window -> zero re-triggers, yet prior frames remain warm!
        for _ in 0..<4 {
            clock.advance(by: await engine.l3SampleInterval)
            _ = await engine.runSampleTick()
        }
        let idleInterval = await engine.l3SampleInterval
        XCTAssertEqual(idleInterval, 4.0, accuracy: 1e-6)
        XCTAssertEqual(http.requests(forPath: trigger).count, 1, "Static backoff must not re-trigger")
        let historyAfterIdle = await engine.l3HistoryCount
        XCTAssertGreaterThanOrEqual(historyAfterIdle, 1, "Static idle backoff must retain prior context frames")

        // 3. Sudden visual change on same warm window -> ZERO extra wait, triggers on this very tick with >= 2 frames!
        clock.advance(by: 2.0)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 245))
        let immediateOutcome = await engine.runSampleTick()
        XCTAssertEqual(immediateOutcome, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: trigger).count, 2)
        let secondInline = try decodeInlineFrame(from: try decodeJSONDict(try XCTUnwrap(http.requests(forPath: trigger).last).bodyData))
        let secondPrior = try XCTUnwrap(secondInline["preceding_frames"] as? [[String: Any]])
        XCTAssertGreaterThanOrEqual(secondPrior.count, 1, "Zero-wait trigger must include >= 1 preceding frame (>= 2 total)")
        let secondAges = try secondPrior.map { try XCTUnwrap($0["seconds_ago"] as? Double) }
        XCTAssertEqual(secondAges.sorted(by: >), secondAges)
        XCTAssertTrue(secondAges.allSatisfy { $0 > 0 && $0 <= 30.0 })

        // 4. Busy state (speaking) clears pending change without wiping prior history; fresh change after idle fires with 0 wait.
        clock.advance(by: 21.0) // Recharge 1+ credit while keeping prior frame within 30s
        await engine.updateBusyState(PetBusyState(isSpeaking: true, speakingStartedAt: clock.now))
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 180))
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 2, "Must not trigger while speaking")
        let historyDuringBusy = await engine.l3HistoryCount
        XCTAssertGreaterThanOrEqual(historyDuringBusy, 1, "Busy state must retain rolling prior history")

        await engine.updateBusyState(PetBusyState())
        clock.advance(by: 1.0)
        // Identical frame after busy ends must NOT trigger stale motion.
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 2)
        // Fresh change after busy ends triggers on the very first tick with >= 2 continuous frames!
        clock.advance(by: 1.0)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 15))
        let postBusyOutcome = await engine.runSampleTick()
        XCTAssertEqual(postBusyOutcome, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: trigger).count, 3)
        let thirdInline = try decodeInlineFrame(from: try decodeJSONDict(try XCTUnwrap(http.requests(forPath: trigger).last).bodyData))
        let thirdPrior = try XCTUnwrap(thirdInline["preceding_frames"] as? [[String: Any]])
        XCTAssertGreaterThanOrEqual(thirdPrior.count, 1)

        // 5. Privacy boundaries MUST immediately clear 100% of rolling history and restore cold-window protection.
        // 5a. Window switch (including title hash change)
        ctx.set(app: FrontmostAppInfo(
            bundleId: "com.valvesoftware.steam",
            appName: "Steam",
            windowTitle: "New Match",
            category: "game",
            isFullscreen: false
        ))
        clock.advance(by: 25.0) // Ensure credit >= 1
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 200))
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 3, "Fresh window after switch must NOT fire isolated 1st frame")
        let historyAfterSwitch = await engine.l3HistoryCount
        XCTAssertEqual(historyAfterSwitch, 1, "Only the new window's 1st frame should be buffered")

        // 5b. Lock screen clears 100%
        await engine.notifyScreenSleepOrLock()
        let historyAfterLock = await engine.l3HistoryCount
        XCTAssertEqual(historyAfterLock, 0)
        await engine.notifyScreenUnlock()
        // Consume welcome_back cleanly via mode reset before checking permission & model switch
        await engine.setScreenMode(.L0)
        await engine.setScreenMode(.L3)

        // 5c. Permission revocation clears 100%
        clock.advance(by: 1.0)
        _ = await engine.runSampleTick()
        let historyBeforeRevoke = await engine.l3HistoryCount
        XCTAssertEqual(historyBeforeRevoke, 1)
        capture.setPermitted(false)
        clock.advance(by: 1.0)
        _ = await engine.runSampleTick()
        let historyAfterRevoke = await engine.l3HistoryCount
        XCTAssertEqual(historyAfterRevoke, 0)
        capture.setPermitted(true)

        // 5d. Model profile switch clears 100%
        clock.advance(by: 1.0)
        _ = await engine.runSampleTick()
        let historyBeforeModel = await engine.l3HistoryCount
        XCTAssertEqual(historyBeforeModel, 1)
        await engine.setL3ModelProfile("gemini_flash")
        let historyAfterModel = await engine.l3HistoryCount
        XCTAssertEqual(historyAfterModel, 0)
    }

    func testVideoModeL3AsyncSubtitleFastOCRZeroBlockingAndNoCrossWindowLeak() async throws {
        let secret = "sk-VideoSubtitleSecret9876543210abcd"
        let gate1 = AsyncGate()
        defer { gate1.release() }

        let delayedOCR = DelayedVideoOCRProvider(
            result: OCRResult(
                text: "吾名惠惠！爆裂魔法 \(secret)",
                charCount: 46,
                charDensity: 1.8
            ),
            gate: gate1
        )

        let videoApp = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Konosuba EP01",
            category: "video",
            isFullscreen: false
        )
        let (engine, clock, capture, http, ctx) = fixture(
            reply: #"{"ok":true,"accepted":true,"emitted":true}"#,
            app: videoApp,
            ocr: delayedOCR
        )

        // 1. Main tick returns immediately without blocking on slow OCR (gate1 is still held!).
        capture.setImage(makeSolidImage(width: 896, height: 504, gray: 30))
        let t0 = ContinuousClock.now
        _ = await engine.runSampleTick()
        let elapsed = t0.duration(to: .now)
        XCTAssertLessThan(elapsed, .milliseconds(100), "L3 video main tick must not block on OCR")
        let startDeadline1 = ContinuousClock.now + .seconds(2)
        while delayedOCR.callCount < 1 && ContinuousClock.now < startDeadline1 {
            try await Task.sleep(for: .milliseconds(5))
        }
        XCTAssertEqual(delayedOCR.callCount, 1)
        XCTAssertEqual(delayedOCR.recordedSpeeds, [.fast])
        XCTAssertEqual(delayedOCR.recordedROIs, [ScreenPerceptionEngine.videoSubtitleOCRRegion])

        // 2. Another tick while videoOCRTask is still running must NOT spawn a duplicate OCR task.
        clock.advance(by: 0.5)
        capture.setImage(makeSolidImage(width: 896, height: 504, gray: 180))
        _ = await engine.runSampleTick()
        XCTAssertEqual(delayedOCR.callCount, 1)

        // 3. Release gate1 -> sanitized subtitle lands in cachedOCRResult and is sent in next merged trigger!
        gate1.release()
        let deadline1 = ContinuousClock.now + .seconds(2)
        while await engine.ocrExecutionCount < 1 && ContinuousClock.now < deadline1 {
            try await Task.sleep(for: .milliseconds(5))
        }
        let execCount = await engine.ocrExecutionCount
        XCTAssertEqual(execCount, 1)
        let rawCached = await engine.cachedOCRText
        let cached = try XCTUnwrap(rawCached)
        XCTAssertTrue(cached.contains("吾名惠惠"))
        XCTAssertFalse(cached.contains(secret), "Async subtitle OCR must be redacted before caching")
        XCTAssertTrue(cached.contains(SecretRedactor.placeholder))

        // Trigger on 3rd tick carries cached subtitle text in the single merged /api/proactive/trigger payload.
        clock.advance(by: 0.5)
        capture.setImage(makeSolidImage(width: 896, height: 504, gray: 40))
        let trigOut = await engine.runSampleTick()
        XCTAssertEqual(trigOut, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        let triggerBody = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: trigger).last).bodyData)
        let sentOCR = try XCTUnwrap(triggerBody["ocr_text"] as? String)
        XCTAssertTrue(sentOCR.contains("吾名惠惠"))
        XCTAssertFalse(sentOCR.contains(secret))
        XCTAssertEqual(triggerBody["ocr_char_count"] as? Int, 46)
        XCTAssertNotNil(triggerBody["ocr_char_density"] as? Double)

        // 4. Cross-window isolation: an in-flight subtitle OCR from EP01 must NEVER leak into EP02!
        let gate2 = AsyncGate()
        defer { gate2.release() }
        delayedOCR.configure(
            result: OCRResult(text: "EP01_STALE_SUBTITLE_LEAK", charCount: 24, charDensity: 0.9),
            gate: gate2
        )
        clock.advance(by: 3.0) // Past 2.5s cooldown
        capture.setImage(makeSolidImage(width: 896, height: 504, gray: 220))
        _ = await engine.runSampleTick()
        let startDeadline2 = ContinuousClock.now + .seconds(2)
        while delayedOCR.callCount < 2 && ContinuousClock.now < startDeadline2 {
            try await Task.sleep(for: .milliseconds(5))
        }
        XCTAssertEqual(delayedOCR.callCount, 2)

        // Switch to EP02 before gate2 finishes (configure clean EP02 result first so EP02's own OCR does not block).
        delayedOCR.configure(
            result: OCRResult(text: "EP02_CLEAN_SUBTITLE", charCount: 19, charDensity: 0.7),
            clearGate: true
        )
        ctx.set(app: FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Konosuba EP02",
            category: "video",
            isFullscreen: false
        ))
        clock.advance(by: 0.5)
        capture.setImage(makeSolidImage(width: 896, height: 504, gray: 90))
        _ = await engine.runSampleTick()
        // Now let the old EP01 OCR task complete after the window switch!
        gate2.release()
        let deadline2 = ContinuousClock.now + .seconds(2)
        while await engine.cachedOCRText != "EP02_CLEAN_SUBTITLE" && ContinuousClock.now < deadline2 {
            try await Task.sleep(for: .milliseconds(5))
        }
        // Give the released EP01 task a brief beat to settle and prove it cannot overwrite EP02's cache.
        try await Task.sleep(for: .milliseconds(30))
        let ep2Cached = await engine.cachedOCRText
        XCTAssertEqual(ep2Cached, "EP02_CLEAN_SUBTITLE")
        XCTAssertFalse((ep2Cached ?? "").contains("EP01_STALE_SUBTITLE_LEAK"))
    }

    func testL3SingleMergedHTTPRequestSkipsPerceptionAndStageAndFlushesDeferredOnNonTrigger() async throws {
        let secret = "sk-MergedPayloadSecret0123456789abcd"
        let ocr = MockOCRProvider(result: OCRResult(
            text: "func castExplosion() { /* \(secret) */ }",
            charCount: 64,
            charDensity: 1.25
        ))
        let (engine, clock, capture, http, ctx) = fixture(
            reply: #"{"ok":true,"accepted":true,"emitted":true}"#,
            ocr: ocr
        )
        capture.setImage(makeSolidImage(width: 2000, height: 1000, gray: 110))

        // 1. Non-trigger tick (cold window 1st sample) flushes deferred /api/perception/screen only.
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: perception).count, 1)
        XCTAssertTrue(http.requests(forPath: stage).isEmpty)
        XCTAssertTrue(http.requests(forPath: trigger).isEmpty)

        // 2. Trigger tick merges perception + frame into ONE single POST /api/proactive/trigger!
        http.clearRequests()
        clock.advance(by: 0.5)
        let outcome = await engine.runSampleTick()
        XCTAssertEqual(outcome, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests.count, 1, "L3 trigger must perform exactly 1 merged HTTP request")
        XCTAssertTrue(http.requests(forPath: perception).isEmpty, "L3 trigger must skip /api/perception/screen")
        XCTAssertTrue(http.requests(forPath: stage).isEmpty, "L3 trigger must skip /api/attachments/stage")
        XCTAssertEqual(http.requests(forPath: trigger).count, 1)

        let body = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: trigger).first).bodyData)
        XCTAssertNil(body["attachment_id"])
        let inline = try decodeInlineFrame(from: body)
        XCTAssertEqual(inline["client_id"] as? String, "pet-main")
        XCTAssertEqual(inline["source"] as? String, "screen_auto")
        XCTAssertEqual(inline["mime_type"] as? String, "image/jpeg")
        XCTAssertEqual(inline["width"] as? Int, 896)
        XCTAssertEqual(inline["height"] as? Int, 448)
        let b64 = try XCTUnwrap(inline["data_b64"] as? String)
        let jpeg = try XCTUnwrap(Data(base64Encoded: b64))
        XCTAssertEqual(jpeg.prefix(2), Data([0xFF, 0xD8]))
        XCTAssertLessThanOrEqual(jpeg.count, ScreenPerceptionEngine.l2L3AutoMaxJPEGBytes)

        let sentOCR = try XCTUnwrap(body["ocr_text"] as? String)
        XCTAssertTrue(sentOCR.contains("func castExplosion()"))
        XCTAssertFalse(sentOCR.contains(secret))
        XCTAssertTrue(sentOCR.contains(SecretRedactor.placeholder))
        XCTAssertEqual(body["ocr_char_count"] as? Int, 64)
        XCTAssertEqual(try XCTUnwrap(body["ocr_char_density"] as? Double), 1.25, accuracy: 1e-6)

        // 3. L2 retains existing /api/attachments/stage path with attachment_id and nil inline_frame.
        http.clearRequests()
        await engine.setScreenMode(.L2)
        clock.advance(by: 700)
        ctx.set(app: FrontmostAppInfo(
            bundleId: "jp.co.celsys.CLIPSTUDIOPAINT",
            appName: "Clip Studio Paint",
            windowTitle: "Canvas.clip",
            category: "drawing",
            isFullscreen: false
        ))
        capture.setImage(makeSolidImage(width: 1200, height: 600, gray: 220))
        let l2Out = await engine.runSampleTick()
        XCTAssertEqual(l2Out, .triggered(event: .visualChange, attachmentId: "stage_1", accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: stage).count, 1)
        XCTAssertEqual(http.requests(forPath: perception).count, 1)
        let l2Body = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: trigger).first).bodyData)
        XCTAssertEqual(l2Body["attachment_id"] as? String, "stage_1")
        XCTAssertNil(l2Body["inline_frame"])
    }

    func testL3InlineFramePreSendRecheckBlocksWindowChangeAfterEncodingWithoutSpendingBudget() async throws {
        // Switch frontmost window right on the post-encoding stillCurrent recheck call inside a trigger tick.
        final class PostEncodeSwitchContextProvider: FrontmostContextProviderProtocol, @unchecked Sendable {
            private let lock = NSLock()
            private let initial: FrontmostAppInfo
            private let switched: FrontmostAppInfo
            private var switchOnCall: Int?
            private var _calls = 0

            init(initial: FrontmostAppInfo, switched: FrontmostAppInfo) {
                self.initial = initial
                self.switched = switched
            }

            var callCount: Int { lock.withLock { _calls } }

            func armSwitch(onCallIndex index: Int) {
                lock.withLock { switchOnCall = index }
            }

            func currentFrontmostApp() async -> FrontmostAppInfo {
                lock.withLock {
                    _calls += 1
                    if let target = switchOnCall, _calls >= target {
                        return switched
                    }
                    return initial
                }
            }

            func hidIdleSeconds() async -> TimeInterval { 0 }
        }

        let initialApp = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Starlight EP01",
            category: "video",
            isFullscreen: false
        )
        let privateApp = FrontmostAppInfo(
            bundleId: "com.apple.Safari",
            appName: "Safari",
            windowTitle: "Private Banking",
            category: "browser",
            isFullscreen: false
        )
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: trigger) { _ in (200, Data(#"{"ok":true,"accepted":true,"emitted":true}"#.utf8)) }
        let clock = MockClock()
        let capture = MockScreenCaptureProvider()
        let ctx = PostEncodeSwitchContextProvider(initial: initialApp, switched: privateApp)
        let engine = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: capture,
            ocrProvider: MockOCRProvider(),
            clock: clock,
            initialMode: .L3
        )

        // Gather first two cold-window frames cleanly (neither triggers yet).
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 20))
        _ = await engine.runSampleTick()
        clock.advance(by: 0.5)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 210))
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 0)
        let creditsBefore = await engine.l3AvailableCredits
        XCTAssertEqual(creditsBefore, 2.0, accuracy: 1e-6)

        // On the 3rd tick (which triggers L3 inline_frame), contextProvider is queried:
        //   +1 initial frontmost check
        //   +2 post-capture stillCurrent
        //   +3 pre-encode stillCurrent
        //   +4 post-encode stillCurrent (the newly fixed inlineFrame != nil recheck!)
        let baseCalls = ctx.callCount
        ctx.armSwitch(onCallIndex: baseCalls + 4)
        clock.advance(by: 0.5)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 40))
        let outcome = await engine.runSampleTick()

        XCTAssertEqual(outcome, .disabledL0, "Window switch during inline_frame encoding must abort send")
        XCTAssertEqual(ctx.callCount, baseCalls + 4, "Post-encode stillCurrent recheck must run for inlineFrame")
        XCTAssertTrue(http.requests(forPath: trigger).isEmpty, "Aborted inline_frame must never be posted")
        XCTAssertTrue(http.requests(forPath: stage).isEmpty)
        let creditsAfter = await engine.l3AvailableCredits
        XCTAssertEqual(creditsAfter, 2.0, accuracy: 1e-6, "Aborted trigger must not spend L3 credit")
        let remainingHistory = await engine.l3HistoryCount
        XCTAssertEqual(remainingHistory, 0, "Window switch must leave zero stale frames in rolling history")
        // invalidateObservation() dispatches the lightweight invalidated:true notice in an async Task.
        let invDeadline = ContinuousClock.now + .seconds(1)
        var sawInvalidated = false
        while ContinuousClock.now < invDeadline {
            if let lastReq = http.requests(forPath: perception).last,
               let body = try? decodeJSONDict(lastReq.bodyData),
               body["invalidated"] as? Bool == true
            {
                sawInvalidated = true
                break
            }
            try await Task.sleep(for: .milliseconds(5))
        }
        XCTAssertTrue(sawInvalidated, "Window switch must emit invalidated:true notification")
    }

    func testRollingHistoryDistinguishesSignificantJumpZeroWaitFromGentleDriftMultiFrameArc() async throws {
        let videoApp = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Starlight EP02",
            category: "video",
            isFullscreen: false
        )
        let ocr = DelayedVideoOCRProvider(result: OCRResult(text: "初始字幕：平静的前奏", charCount: 10, charDensity: 0.5))
        let (engine, clock, capture, http, _) = fixture(
            reply: #"{"ok":true,"accepted":true,"emitted":true}"#,
            app: videoApp,
            ocr: ocr
        )
        await engine.setL3Budget(.responsive) // 6/min so credits are never the limiting factor

        // Warm up the window with an initial 3-frame cold arc -> triggers #1 and retains rolling prior history.
        for gray: UInt8 in [20, 180, 40] {
            capture.setImage(makeSolidImage(width: 128, height: 72, gray: gray))
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
        }
        XCTAssertEqual(http.requests(forPath: trigger).count, 1)
        let warmPriorCount = await engine.l3HistoryCount
        XCTAssertGreaterThanOrEqual(warmPriorCount, 1)

        // 1. Gentle visual drift (< visualChangeL3Threshold 0.14, > static 0.018):
        //    gray 40 -> 50 gives diff = 10/255 ≈ 0.039 (< 0.14). Must NOT trigger on just 1 fresh frame!
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 50))
        let gentle1 = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: trigger).count, 1, "Gentle 3.9% drift should wait for >= 2 fresh frames")
        if case .sampled(let ev, _, _, _) = gentle1 {
            XCTAssertNil(ev)
        } else {
            XCTFail("Expected non-trigger sampled outcome on 1st gentle drift frame, got \(gentle1)")
        }

        //    2nd gentle drift frame: gray 50 -> 60 (diff ≈ 0.039) -> now newFrameCount == 2 and total >= 3 -> triggers #2!
        clock.advance(by: 0.5)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 60))
        let gentle2 = await engine.runSampleTick()
        XCTAssertEqual(gentle2, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: trigger).count, 2)
        let gentleInline = try decodeInlineFrame(from: try decodeJSONDict(try XCTUnwrap(http.requests(forPath: trigger).last).bodyData))
        let gentlePrior = try XCTUnwrap(gentleInline["preceding_frames"] as? [[String: Any]])
        XCTAssertGreaterThanOrEqual(gentlePrior.count, 1, "Gentle arc trigger carries multi-frame progression")

        // 2. Significant visual jump (>= visualChangeL3Threshold 0.14) on warm window -> ZERO extra wait!
        //    Advance 12s to recharge credit while prior frames stay fresh (< 30s), then jump gray 60 -> 230 (diff ≈ 0.667).
        clock.advance(by: 12.0)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 230))
        let sharpOutcome = await engine.runSampleTick()
        XCTAssertEqual(sharpOutcome, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: trigger).count, 3)
        let sharpInline = try decodeInlineFrame(from: try decodeJSONDict(try XCTUnwrap(http.requests(forPath: trigger).last).bodyData))
        let sharpPrior = try XCTUnwrap(sharpInline["preceding_frames"] as? [[String: Any]])
        XCTAssertGreaterThanOrEqual(sharpPrior.count, 1, "Zero-wait sharp jump still includes prior context frame")

        // 3. Significant new subtitle change on warm window (even with zero visual diff & only 1 fresh frame) -> ZERO extra wait!
        let newSubtitle = String(repeating: "莉娜挥动翠绿法杖念出爆裂真言逆转战局", count: 3)
        ocr.configure(result: OCRResult(text: newSubtitle, charCount: newSubtitle.count, charDensity: 2.0))
        clock.advance(by: 11.0) // Recharge credit & pass 2.5s subtitle OCR cooldown while prior frames stay fresh (< 30s)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 220)) // Gentle 3.9% drift starts async subtitle OCR without triggering
        _ = await engine.runSampleTick()
        let ocrDone = ContinuousClock.now + .seconds(2)
        while await engine.cachedOCRText != newSubtitle && ContinuousClock.now < ocrDone {
            try await Task.sleep(for: .milliseconds(5))
        }
        XCTAssertEqual(http.requests(forPath: trigger).count, 3, "Gentle 1st frame must not trigger before subtitle update")
        // Convert that pending gentle frame into prior history via brief busy toggle so newFrameCount resets to 0
        // while l3PendingSubtitleChange stays armed!
        await engine.updateBusyState(PetBusyState(isSpeaking: true, speakingStartedAt: clock.now))
        await engine.updateBusyState(PetBusyState())
        clock.advance(by: 0.5)
        // Next tick has frameDiffScore == 0.0 (identical gray 220) yet textChanged == true -> adds 1 fresh frame (newFrameCount == 1)
        // and triggers IMMEDIATELY with zero extra wait!
        let subtitleOutcome = await engine.runSampleTick()
        XCTAssertEqual(subtitleOutcome, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: trigger).count, 4)
    }
}
