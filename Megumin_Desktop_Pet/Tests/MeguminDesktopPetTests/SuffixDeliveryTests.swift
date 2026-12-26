import XCTest
@testable import MeguminDesktopPet

private actor SuffixFeed: VideoAudioCaptionEngineProtocol {
    private var snapshot = VideoAudioCaptionSnapshot.empty
    private var wake: (@Sendable () async -> Void)?

    func record(sustained: Bool) {
        snapshot = .init(entries: [], hasNewCaption: false, hasPendingSpeech: true,
                         hasSustainedSpeech: sustained)
    }
    func offer(count: Int, pending: Bool, hardCut: Bool = false, age: Double = 0.1,
               gap: Double = 2, closing: Bool = false) async {
        let entries = (1...count).map {
            AudioCaptionEntry(secondsAgo: age + Double(count - $0) * gap, text: "fixture-\($0)")
        }
        snapshot = .init(entries: entries, hasNewCaption: true, version: UInt64(count),
                         hasPendingSpeech: pending, endsMidSpeech: hardCut, hasClosingSpeech: closing)
        await wake?()
    }

    func updateScope(enabled: Bool, screenMode: ScreenWatchMode, category: ScreenAppCategory,
                     app: FrontmostAppInfo?, excludedBundleIds: Set<String>, generation: UInt64,
                     windowTitleHash: Int?, now: Date) {
        if !enabled { invalidateAndClear() }
    }
    func updateSpeakingState(isSpeaking: Bool, at now: Date) {}
    func setCaptionWakeHandler(_ handler: (@Sendable () async -> Void)?) { wake = handler }
    func consumeSnapshot(forGeneration generation: UInt64, bundleId: String, appName: String,
                         titleHash: Int, now: Date) -> VideoAudioCaptionSnapshot {
        defer { invalidateAndClear() }
        return snapshot
    }
    func peekSnapshot(forGeneration generation: UInt64, bundleId: String, appName: String,
                      titleHash: Int, now: Date) -> VideoAudioCaptionSnapshot { snapshot }
    func acknowledgeCaption(version: UInt64) {
        if snapshot.version == version { invalidateAndClear() }
    }
    func invalidateAndClear() { snapshot = .empty }
    func stop() { invalidateAndClear() }
}

final class SuffixDeliveryTests: XCTestCase, @unchecked Sendable {
    private let path = "/api/proactive/trigger"
    private let context = MockFrontmostContextProvider(app: .init(
        bundleId: "com.colliderli.iina", appName: "IINA", windowTitle: "Fixture",
        category: "video", isFullscreen: false
    ))
    private let capture = MockScreenCaptureProvider(image: makeSolidImage(width: 128, height: 72, gray: 110))
    private let clock = MockClock()
    private let feed = SuffixFeed()
    private let http = PerceptionHTTPClient()

    private func warm(_ budget: L3ObservationBudget = .responsive, speaking: Bool = false) async -> ScreenPerceptionEngine {
        http.setHandler(forPath: path) { _ in
            (200, Data(#"{"ok":true,"accepted":false,"outcome":"observed","skip_reason":"observed"}"#.utf8))
        }
        let engine = ScreenPerceptionEngine(config: makeTestConfig(), httpClient: http,
            contextProvider: context, captureProvider: capture, ocrProvider: MockOCRProvider(result: .empty),
            clock: clock, initialMode: .L3, videoAudioCaptionEngine: feed)
        await engine.setL3VideoAudioCaptionEnabled(true)
        await engine.setL3Budget(budget)
        for tick in 0..<2 {
            if tick == 1 && speaking { await feed.record(sustained: true) }
            _ = await engine.runSampleTick()
            clock.advance(by: 0.5)
        }
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        return engine
    }

    private func assertLastCount(_ count: Int) throws {
        let requests = http.requests(forPath: path)
        XCTAssertEqual(requests.count, 2)
        let body = try decodeJSONDict(try XCTUnwrap(requests.last).bodyData)
        XCTAssertEqual((body["audio_captions"] as? [[String:Any]])?.count, count)
        XCTAssertEqual(body["caption_version"] as? Int, count)
    }

    func testLastCreditWaitsForSuffixThroughMotionThenSendsOnce() async throws {
        let engine = await warm()
        await feed.offer(count: 1, pending: true)
        _ = await engine.runSampleTick()
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 0))
        clock.advance(by: 1.5)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        await feed.offer(count: 2, pending: false)
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        try assertLastCount(2)
        clock.advance(by: 0.5)
        await feed.offer(count: 3, pending: false)
        _ = await engine.runSampleTick()
        try assertLastCount(2)
    }

    func testContinuousSpeechCannotExtendWaitByReplacingCaption() async throws {
        let engine = await warm(.economy)
        await feed.offer(count: 1, pending: true, hardCut: true)
        _ = await engine.runSampleTick()
        clock.advance(by: 2)
        await feed.offer(count: 2, pending: true)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        clock.advance(by: 2.3)
        _ = await engine.runSampleTick()
        try assertLastCount(2)
    }

    func testCompleteShortSentenceKeepsImmediateWake() async throws {
        let engine = await warm(.standard)
        await feed.offer(count: 1, pending: false)
        _ = await engine.runSampleTick()
        try assertLastCount(1)
    }

    func testHardCutHasBoundedOnsetGrace() async throws {
        let engine = await warm()
        await feed.offer(count: 1, pending: false, hardCut: true)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        clock.advance(by: 0.2)
        await feed.offer(count: 1, pending: false, hardCut: true, age: 0.3)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        clock.advance(by: 0.1)
        await feed.offer(count: 1, pending: false, hardCut: true, age: 0.4)
        _ = await engine.runSampleTick()
        try assertLastCount(1)
    }

    func testBriefReCutDoesNotSpendLastCreditAtHandoff() async throws {
        let engine = await warm()
        await feed.offer(count: 1, pending: true, hardCut: true)
        _ = await engine.runSampleTick()
        clock.advance(by: 0.6)
        await feed.offer(count: 2, pending: false, gap: 0.6)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        clock.advance(by: 2)
        await feed.offer(count: 3, pending: false)
        _ = await engine.runSampleTick()
        try assertLastCount(3)
    }

    func testSustainedSpeechReservesLastVisualCreditBeforeFirstASR() async throws {
        let engine = await warm(speaking: true)
        // Roll out every prior frame while the first caption is still pending.
        for gray: UInt8 in [0, 180, 64, 182, 69, 207, 100, 156] {
            capture.setImage(makeSolidImage(width: 128, height: 72, gray: gray))
            clock.advance(by: 0.5)
            _ = await engine.runSampleTick()
        }
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        await feed.offer(count: 1, pending: false)
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        try assertLastCount(1)
    }

    func testVisualAndCaptionWaitShareOneDeadline() async throws {
        let engine = await warm(speaking: true)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 0))
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        clock.advance(by: 3.7)
        await feed.offer(count: 1, pending: true, hardCut: true)
        _ = await engine.runSampleTick()
        clock.advance(by: 2.2)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        clock.advance(by: 0.11)
        _ = await engine.runSampleTick()
        try assertLastCount(1)
    }

    func testClosingGraceHasAHardLimit() async throws {
        let engine = await warm(speaking: true)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 0))
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        clock.advance(by: 3.7)
        await feed.offer(count: 1, pending: true, hardCut: true)
        _ = await engine.runSampleTick()
        clock.advance(by: 2.6)
        await feed.offer(count: 1, pending: true, age: 2.7, closing: true)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        clock.advance(by: 0.16)
        _ = await engine.runSampleTick()
        try assertLastCount(1)
    }

    func testSlowRefillKeepsSuffixUntilSecondHardCut() async throws {
        let engine = await warm(.economy, speaking: true)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 0))
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        clock.advance(by: 3.7)
        await feed.offer(count: 1, pending: true, hardCut: true)
        _ = await engine.runSampleTick()
        clock.advance(by: 3.6)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        clock.advance(by: 0.2)
        await feed.offer(count: 2, pending: true, hardCut: true, gap: 3.8)
        _ = await engine.runSampleTick()
        try assertLastCount(2)
    }

    func testTransientSoundDoesNotDelayVisualMotion() async throws {
        let engine = await warm()
        await feed.record(sustained: false)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 0))
        clock.advance(by: 0.5)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 2)
    }

    func testSustainedNoiseCannotSuppressSettledVisualChange() async throws {
        let engine = await warm()
        await feed.record(sustained: true)
        capture.setImage(makeSolidImage(width: 128, height: 72, gray: 0))
        for _ in 0..<9 {
            clock.advance(by: 0.5)
            _ = await engine.runSampleTick()
        }
        XCTAssertEqual(http.requests(forPath: path).count, 1)
        clock.advance(by: 0.3)
        _ = await engine.runSampleTick()
        XCTAssertEqual(http.requests(forPath: path).count, 2)
        XCTAssertNil(try decodeJSONDict(try XCTUnwrap(http.requests(forPath: path).last).bodyData)["audio_captions"])
    }

    func testRevocationDiscardsHeldCaption() async throws {
        let engine = await warm()
        await feed.offer(count: 1, pending: true)
        _ = await engine.runSampleTick()
        await engine.setL3VideoAudioCaptionEnabled(false)
        for _ in 0..<4 {
            clock.advance(by: 2)
            _ = await engine.runSampleTick()
        }
        for request in http.requests(forPath: path) {
            XCTAssertNil(try decodeJSONDict(request.bodyData)["audio_captions"])
        }
    }
}
