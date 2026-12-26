import XCTest
@testable import MeguminDesktopPet

private actor AudioProbe: VideoAudioCaptureProviderProtocol, VideoASRClientProtocol {
    var frames: [Int] = []
    var starts = 0
    var stops = 0
    var handler: VideoAudioChunkHandler?
    var holdFirst = false
    var first: CheckedContinuation<Void, Never>?
    var onStopped: (@Sendable () -> Void)?
    func startCapture(target: VideoAudioCaptureTarget, excludedBundleIds: Set<String>, onSamples: @escaping VideoAudioChunkHandler, onStopped: @escaping @Sendable () -> Void) async throws {
        self.onStopped = onStopped
        try await startCapture(targetBundleId: target.bundleId, excludedBundleIds: excludedBundleIds, onSamples: onSamples)
    }
    func pauseStart() { holdFirst = true }
    func resumeStart() { first?.resume(); first = nil }
    func startCapture(targetBundleId: String?, excludedBundleIds: Set<String>, onSamples: @escaping VideoAudioChunkHandler) async throws {
        starts += 1
        handler = onSamples
        if starts == 1 && holdFirst { await withCheckedContinuation { first = $0 } }
    }
    func stopCapture() async { stops += 1; handler = nil }
    func transcribe(pcm16Data: Data, sampleRate: Int, language: String) async throws -> VideoASRTranscriptionResult {
        frames.append(pcm16Data.count / 2)
        return .init(text: "合成测试第\(frames.count)句", speech: true)
    }
}

final class CaptureRepairTests: XCTestCase {
    private let app = FrontmostAppInfo(bundleId: "com.example.player", appName: "Player", windowTitle: "EP 1", category: "video", isFullscreen: false)
    private let clock = MockClock()
    private let probe = AudioProbe()
    private lazy var engine = VideoAudioCaptionEngine(captureProvider: probe, asrClient: probe, clock: clock)

    private func scope(_ generation: UInt64 = 1, _ target: FrontmostAppInfo? = nil) async {
        await engine.updateScope(enabled: true, screenMode: .L3, category: .video, app: target ?? app,
                                 excludedBundleIds: [], generation: generation, windowTitleHash: nil, now: clock.now)
    }

    func testExcludedWebKitProcessNeverStarts() async {
        await scope(1, FrontmostAppInfo(bundleId: "com.apple.WebKit.GPU", appName: "GPU", windowTitle: "Video", category: "video", isFullscreen: true))
        let starts = await probe.starts
        XCTAssertEqual(starts, 0)
    }

    func testSystemProviderRefusesAnonymousTargetsBeforeLookingUpDisplays() async {
        let provider = SystemVideoAudioCaptureProvider()
        for (pid, window, display): (Int32?, UInt32?, UInt32?) in [
            (nil, nil, nil), (nil, 11, 22), (1, nil, 22), (1, 11, nil),
            (ProcessInfo.processInfo.processIdentifier, 11, 22),
        ] {
            let target = VideoAudioCaptureTarget(bundleId: app.bundleId, appName: app.appName,
                                                 windowTitleHash: 0, generation: 0,
                                                 processID: pid, windowID: window, displayID: display)
            do {
                try await provider.startCapture(target: target, excludedBundleIds: [],
                                                onSamples: { _, _, _ in XCTFail("No audio expected") },
                                                onStopped: {})
                XCTFail("Missing identity must never start a stream")
            } catch ScreenCaptureError.captureFailed(let code) {
                XCTAssertEqual(code, "unverified_target")
            } catch { XCTFail("Must reject before querying ScreenCaptureKit") }
        }
    }

    func testLateStartCannotStopNewGeneration() async throws {
        await probe.pauseStart()
        let audio = engine
        let player = app
        let now = clock.now
        let first = Task { await audio.updateScope(enabled: true, screenMode: .L3, category: .video, app: player,
                                                   excludedBundleIds: [], generation: 1, windowTitleHash: nil, now: now) }
        for _ in 0..<100 where await probe.starts == 0 { try await Task.sleep(for: .milliseconds(2)) }
        await scope(2)
        let stops = await probe.stops
        await probe.resumeStart()
        await first.value
        let active = await audio.isCaptureRunning
        let finalStops = await probe.stops
        XCTAssertTrue(active)
        XCTAssertEqual(finalStops, stops)
    }

    func testFrameGapCannotRefreshPreviousSpeech() async throws {
        await scope()
        await engine.ingestPCM(samples: .init(repeating: 0.2, count: 24000), sampleRate: 16000, at: clock.now)
        clock.advance(by: 30)
        await engine.ingestPCM(samples: .init(repeating: 0.2, count: 16000) + .init(repeating: 0, count: 6400), sampleRate: 16000, at: clock.now)
        try await Task.sleep(for: .milliseconds(60))
        let frames = await probe.frames
        XCTAssertEqual(frames.count, 1)
        XCTAssertLessThanOrEqual(frames.first ?? Int.max, 22400)
    }

    func testPausedWithoutSilentPacketsFlushesTail() async throws {
        await scope()
        await engine.ingestPCM(samples: .init(repeating: 0.2, count: 24000), sampleRate: 16000, at: clock.now)
        clock.advance(by: 2)
        try await Task.sleep(for: .milliseconds(700))
        let frames = await probe.frames
        XCTAssertEqual(frames.count, 1)
    }

    func testQuietPulsesAboveNoiseStillReachVAD() async throws {
        await scope()
        let pulses: [Float] = (0..<24000).map { i in (i / 1120).isMultiple(of: 2) ? 0.009 : 0.003 }
        await engine.ingestPCM(samples: pulses + .init(repeating: 0, count: 7200), sampleRate: 16000, at: clock.now)
        try await Task.sleep(for: .milliseconds(60))
        let frames = await probe.frames
        XCTAssertEqual(frames.count, 1)
    }

    func testSystemStopBoundedRecoveryAndStaleCallbacks() async throws {
        await scope()
        let firstStop = await probe.onStopped
        let firstSamples = await probe.handler
        XCTAssertNotNil(firstStop)
        for attempt in 0..<4 {
            let interrupt = await probe.onStopped
            interrupt?()
            for _ in 0..<100 where await engine.isCaptureRunning { try await Task.sleep(for: .milliseconds(2)) }
            let stopped = await engine.isCaptureRunning
            XCTAssertFalse(stopped)
            await scope()
            let count = await probe.starts
            XCTAssertEqual(count, attempt + 1, "Backoff is required")
            clock.advance(by: 5)
            await scope()
            firstStop?()
            firstSamples?(.init(repeating: 0.25, count: 64_000), 16_000, clock.now)
            try await Task.sleep(for: .milliseconds(20))
            let active = await engine.isCaptureRunning
            XCTAssertEqual(active, attempt < 3)
        }
        let count = await probe.starts
        let requests = await probe.frames
        XCTAssertEqual(count, 4)
        XCTAssertTrue(requests.isEmpty)
    }

    func testLossOfCallbacksIsNotDigitalSilence() async throws {
        await scope()
        clock.advance(by: 7)
        await engine.ingestPCM(samples: .init(repeating: 0, count: 8000), sampleRate: 16_000, at: clock.now)
        await scope()
        let running = await engine.isCaptureRunning
        XCTAssertTrue(running)
        clock.advance(by: 7)
        await scope()
        let dead = await engine.isCaptureRunning
        XCTAssertFalse(dead)
        clock.advance(by: 1)
        await scope()
        let starts = await probe.starts
        let calls = await probe.frames
        XCTAssertEqual(starts, 2)
        XCTAssertTrue(calls.isEmpty)
    }

    func testRevokeBeforeTimeoutDropsTail() async throws {
        await scope()
        await engine.ingestPCM(samples: .init(repeating: 0.25, count: 24000), sampleRate: 16000, at: clock.now)
        await engine.invalidateAndClear()
        try await Task.sleep(for: .milliseconds(500))
        let frames = await probe.frames
        XCTAssertTrue(frames.isEmpty)
    }

    func testNonDestructivePeekAndOutOfOrderAck() async throws {
        await scope()
        func peek() async -> VideoAudioCaptionSnapshot {
            await engine.peekSnapshot(forGeneration: 1, bundleId: app.bundleId, appName: app.appName,
                                      titleHash: app.windowTitle.hashValue, now: clock.now)
        }
        func feed() async throws {
            let speech: [Float] = .init(repeating: 0.1, count: 7300)
            await engine.ingestPCM(samples: speech + .init(repeating: 0, count: 7200), sampleRate: 16000, at: clock.now)
            for _ in 0..<100 where await engine.hasInFlightASR { try await Task.sleep(for: .milliseconds(2)) }
        }
        try await feed()
        let first = await peek()
        let again = await peek()
        XCTAssertTrue(first.hasNewCaption)
        XCTAssertEqual(first, again)
        clock.advance(by: 1)
        try await feed()
        await engine.acknowledgeCaption(version: first.version)
        let second = await peek()
        XCTAssertGreaterThan(second.version, first.version)
        XCTAssertTrue(second.hasNewCaption)
        XCTAssertEqual(second.entries.count, 2)
        await engine.acknowledgeCaption(version: second.version)
        let final = await peek()
        XCTAssertFalse(final.hasNewCaption)
        XCTAssertEqual(final.entries.count, 2)
    }
}
