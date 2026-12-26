import AppKit
import CoreAudio
import CoreGraphics
import CoreMedia
import Foundation
import XCTest
@testable import MeguminDesktopPet

// MARK: - Deterministic Test Doubles

private final class VideoAudioAsyncGate: @unchecked Sendable {
    private let lock = NSLock()
    private var released = false
    private var waiters: [CheckedContinuation<Void, Never>] = []

    func wait() async {
        await withCheckedContinuation { continuation in
            let immediate = lock.withLock { () -> Bool in
                if released { return true }
                waiters.append(continuation)
                return false
            }
            if immediate {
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

private final class MockVideoAudioCaptureProvider: VideoAudioCaptureProviderProtocol, @unchecked Sendable {
    struct StartRecord: Sendable, Equatable {
        let targetBundleId: String?
        let excludedBundleIds: Set<String>
    }

    private let lock = NSLock()
    private var _startCalls: [StartRecord] = []
    private var _stopCount: Int = 0
    private var _isCapturing: Bool = false
    private var _handler: VideoAudioChunkHandler?
    private var _startError: (any Error)?

    var startCalls: [StartRecord] { lock.withLock { _startCalls } }
    var startCount: Int { lock.withLock { _startCalls.count } }
    var stopCount: Int { lock.withLock { _stopCount } }
    var isCapturing: Bool { lock.withLock { _isCapturing } }

    func setStartError(_ error: (any Error)?) {
        lock.withLock { _startError = error }
    }

    func startCapture(
        targetBundleId: String?,
        excludedBundleIds: Set<String>,
        onSamples: @escaping VideoAudioChunkHandler
    ) async throws {
        let err = lock.withLock { () -> (any Error)? in
            _startCalls.append(StartRecord(targetBundleId: targetBundleId, excludedBundleIds: excludedBundleIds))
            if let err = _startError {
                _isCapturing = false
                _handler = nil
                return err
            }
            _isCapturing = true
            _handler = onSamples
            return nil
        }
        if let err {
            throw err
        }
    }

    func stopCapture() async {
        lock.withLock {
            _stopCount += 1
            _isCapturing = false
            _handler = nil
        }
    }

    func emitSamples(_ samples: [Float], sampleRate: Int = 16000, at timestamp: Date) {
        let handler = lock.withLock { _handler }
        handler?(samples, sampleRate, timestamp)
    }
}

private final class MockVideoASRClient: VideoASRClientProtocol, @unchecked Sendable {
    struct CallRecord: Sendable {
        let pcm16ByteCount: Int
        let sampleRate: Int
        let language: String
    }

    private let lock = NSLock()
    private var _calls: [CallRecord] = []
    private var _responses: [VideoASRTranscriptionResult] = []
    private var _defaultResponse: VideoASRTranscriptionResult
    private var _gate: VideoAudioAsyncGate?
    private var _onStartCall: (@Sendable () -> Void)?

    init(defaultResponse: VideoASRTranscriptionResult = VideoASRTranscriptionResult(text: "默认视频台词", speech: true, language: "zh")) {
        self._defaultResponse = defaultResponse
    }

    var calls: [CallRecord] { lock.withLock { _calls } }
    var callCount: Int { lock.withLock { _calls.count } }

    func configure(
        defaultResponse: VideoASRTranscriptionResult? = nil,
        queuedResponses: [VideoASRTranscriptionResult]? = nil,
        gate: VideoAudioAsyncGate? = nil,
        clearGate: Bool = false,
        onStartCall: (@Sendable () -> Void)? = nil
    ) {
        lock.withLock {
            if let defaultResponse { _defaultResponse = defaultResponse }
            if let queuedResponses { _responses = queuedResponses }
            if clearGate {
                _gate = nil
            } else if let gate {
                _gate = gate
            }
            if let onStartCall { _onStartCall = onStartCall }
        }
    }

    func transcribe(
        pcm16Data: Data,
        sampleRate: Int,
        language: String
    ) async throws -> VideoASRTranscriptionResult {
        let (response, activeGate, hook) = lock.withLock { () -> (VideoASRTranscriptionResult, VideoAudioAsyncGate?, (@Sendable () -> Void)?) in
            _calls.append(CallRecord(pcm16ByteCount: pcm16Data.count, sampleRate: sampleRate, language: language))
            let next = _responses.isEmpty ? _defaultResponse : _responses.removeFirst()
            return (next, _gate, _onStartCall)
        }
        hook?()
        if let activeGate {
            await activeGate.wait()
        }
        return response
    }
}

private func makeVoicedSinePCM(
    seconds: Double,
    sampleRate: Int = 16000,
    amplitude: Float = 0.25,
    frequency: Double = 440.0
) -> [Float] {
    let count = max(1, Int((seconds * Double(sampleRate)).rounded()))
    var samples = [Float](repeating: 0, count: count)
    let twoPi = 2.0 * Double.pi
    for i in 0..<count {
        let t = Double(i) / Double(sampleRate)
        samples[i] = amplitude * Float(sin(twoPi * frequency * t))
    }
    return samples
}

private func makeSilencePCM(seconds: Double, sampleRate: Int = 16000) -> [Float] {
    let count = max(1, Int((seconds * Double(sampleRate)).rounded()))
    return [Float](repeating: 0.0, count: count)
}

private func tempAudioOrTextFilesSnapshot() -> Set<String> {
    let tmpURL = FileManager.default.temporaryDirectory
    guard let items = try? FileManager.default.contentsOfDirectory(atPath: tmpURL.path) else {
        return []
    }
    let watchedExts: Set<String> = ["wav", "pcm", "raw", "mp3", "m4a", "aac", "flac", "txt", "srt", "vtt", "json"]
    return Set(items.filter { watchedExts.contains(URL(fileURLWithPath: $0).pathExtension.lowercased()) })
}

@MainActor
private func findAudioMenuItem(in menu: NSMenu, id: String) -> (NSMenu, Int, NSMenuItem)? {
    for (idx, item) in menu.items.enumerated() {
        if item.identifier?.rawValue == id {
            return (menu, idx, item)
        }
        if let submenu = item.submenu, let found = findAudioMenuItem(in: submenu, id: id) {
            return found
        }
    }
    return nil
}

@MainActor
private func triggerAudioMenuItem(_ entry: (NSMenu, Int, NSMenuItem)) {
    let (menu, index, item) = entry
    menu.performActionForItem(at: index)
    _ = item
}

private func waitUntil(
    timeoutSeconds: Double = 2.0,
    condition: @escaping @Sendable () async -> Bool
) async throws {
    let deadline = ContinuousClock.now + .seconds(timeoutSeconds)
    while ContinuousClock.now < deadline {
        if await condition() {
            return
        }
        try await Task.sleep(for: .milliseconds(5))
    }
    XCTFail("Condition not met within \(timeoutSeconds)s")
}

// MARK: - VideoAudioCaptionTests

final class VideoAudioCaptionTests: XCTestCase {
    private let triggerPath = "/api/proactive/trigger"

    // MARK: 1. Hard Scope Gate

    func testHardScopeGateOnlyCapturesL3EnabledVideoWindowsAndClearsOnExit() async throws {
        let captureProvider = MockVideoAudioCaptureProvider()
        let asrClient = MockVideoASRClient(
            defaultResponse: VideoASRTranscriptionResult(text: "这是一段视频台词", speech: true, language: "zh")
        )
        let clock = MockClock()
        let audioEngine = VideoAudioCaptionEngine(
            captureProvider: captureProvider,
            asrClient: asrClient,
            clock: clock
        )

        let videoApp = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Konosuba EP01",
            category: "video",
            isFullscreen: false
        )
        let browserApp = FrontmostAppInfo(
            bundleId: "com.apple.Safari",
            appName: "Safari",
            windowTitle: "Apple Developer Docs",
            category: "browser",
            isFullscreen: false
        )
        let chatApp = FrontmostAppInfo(
            bundleId: "com.tencent.xinWeChat",
            appName: "WeChat",
            windowTitle: "Chat",
            category: "chat",
            isFullscreen: false
        )
        let ideApp = FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: "Project.swift",
            category: "ide",
            isFullscreen: false
        )

        // 1a. Switch disabled -> zero capture starts
        await audioEngine.updateScope(
            enabled: false,
            screenMode: .L3,
            category: .video,
            app: videoApp,
            excludedBundleIds: [],
            generation: 1,
            windowTitleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertEqual(captureProvider.startCount, 0)

        // 1b. Non-L3 modes (L0/L1/L2/L4) -> zero capture starts
        for mode in [ScreenWatchMode.L0, .L1, .L2, .L4] {
            await audioEngine.updateScope(
                enabled: true,
                screenMode: mode,
                category: .video,
                app: videoApp,
                excludedBundleIds: [],
                generation: 1,
                windowTitleHash: videoApp.windowTitle.hashValue,
                now: clock.now
            )
        }
        XCTAssertEqual(captureProvider.startCount, 0)

        // 1c. Non-video categories (.browser / .chat / .ide) -> zero capture starts
        for (cat, app) in [(ScreenAppCategory.browser, browserApp), (.chat, chatApp), (.ide, ideApp)] {
            await audioEngine.updateScope(
                enabled: true,
                screenMode: .L3,
                category: cat,
                app: app,
                excludedBundleIds: [],
                generation: 1,
                windowTitleHash: app.windowTitle.hashValue,
                now: clock.now
            )
        }
        XCTAssertEqual(captureProvider.startCount, 0)

        // 1d. Excluded video app -> zero capture starts
        await audioEngine.updateScope(
            enabled: true,
            screenMode: .L3,
            category: .video,
            app: videoApp,
            excludedBundleIds: [videoApp.bundleId],
            generation: 1,
            windowTitleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertEqual(captureProvider.startCount, 0)

        // 1e. Eligible L3 + video + enabled -> starts capture & transcribes!
        await audioEngine.updateScope(
            enabled: true,
            screenMode: .L3,
            category: .video,
            app: videoApp,
            excludedBundleIds: [],
            generation: 1,
            windowTitleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertEqual(captureProvider.startCount, 1)
        XCTAssertEqual(captureProvider.startCalls.last?.targetBundleId, videoApp.bundleId)
        XCTAssertTrue(captureProvider.isCapturing)

        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.3), sampleRate: 16000, at: clock.now)
        clock.advance(by: 1.3)
        await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.4), sampleRate: 16000, at: clock.now)
        try await waitUntil { await audioEngine.captionCount == 1 }

        // 1f. Switch to non-video (.browser) -> immediate stop + empty caption ring
        await audioEngine.updateScope(
            enabled: true,
            screenMode: .L3,
            category: .browser,
            app: browserApp,
            excludedBundleIds: [],
            generation: 2,
            windowTitleHash: browserApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertFalse(captureProvider.isCapturing)
        XCTAssertEqual(captureProvider.stopCount, 1)
        let countAfterBrowser = await audioEngine.captionCount
        XCTAssertEqual(countAfterBrowser, 0)

        // 1g. Integrate with ScreenPerceptionEngine: lock/sleep & mode change & excluded app stop immediately
        let http = PerceptionHTTPClient()
        let ctx = MockFrontmostContextProvider(app: videoApp)
        let capture = MockScreenCaptureProvider()
        let perception = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: capture,
            ocrProvider: MockOCRProvider(),
            clock: clock,
            initialMode: .L3,
            videoAudioCaptionEngine: audioEngine
        )
        await perception.setL3VideoAudioCaptionEnabled(true)
        _ = await perception.runSampleTick()
        XCTAssertTrue(captureProvider.isCapturing)

        // Screen lock clears and stops immediately
        await perception.notifyScreenSleepOrLock(locked: true)
        XCTAssertFalse(captureProvider.isCapturing)
        let countAfterLock = await audioEngine.captionCount
        XCTAssertEqual(countAfterLock, 0)

        // Unlock + wake -> re-activates on next L3 video tick
        await perception.notifyScreenUnlock()
        clock.advance(by: 1.0)
        _ = await perception.runSampleTick()
        XCTAssertTrue(captureProvider.isCapturing)

        // Display sleep stops immediately
        await perception.notifyScreenSleepOrLock(locked: false)
        XCTAssertFalse(captureProvider.isCapturing)
        await perception.notifyScreenWake()
        clock.advance(by: 1.0)
        _ = await perception.runSampleTick()
        XCTAssertTrue(captureProvider.isCapturing)

        // Leaving L3 stops immediately
        await perception.setScreenMode(.L2)
        XCTAssertFalse(captureProvider.isCapturing)

        // Re-enter L3, start capture, then disable switch -> immediate stop
        await perception.setScreenMode(.L3)
        clock.advance(by: 1.0)
        _ = await perception.runSampleTick()
        XCTAssertTrue(captureProvider.isCapturing)
        await perception.setL3VideoAudioCaptionEnabled(false)
        XCTAssertFalse(captureProvider.isCapturing)
    }

    // MARK: 2. Half-Duplex Anti-Echo Gate

    func testHalfDuplexAntiEchoGateDropsSpeakingAndTailGuardAndAllowsPostGuard() async throws {
        let captureProvider = MockVideoAudioCaptureProvider()
        let asrClient = MockVideoASRClient(
            defaultResponse: VideoASRTranscriptionResult(text: "真正的视频角色台词", speech: true, language: "zh")
        )
        let clock = MockClock()
        let audioEngine = VideoAudioCaptionEngine(
            captureProvider: captureProvider,
            asrClient: asrClient,
            clock: clock
        )
        let videoApp = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Anime EP03",
            category: "video",
            isFullscreen: false
        )
        await audioEngine.updateScope(
            enabled: true,
            screenMode: .L3,
            category: .video,
            app: videoApp,
            excludedBundleIds: [],
            generation: 1,
            windowTitleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )

        // 2a. Mid-utterance speaking start drops buffered PCM immediately!
        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 0.9), sampleRate: 16000, at: clock.now)
        let bufferedBeforeSpeak = await audioEngine.bufferedPCMSampleCount
        XCTAssertGreaterThan(bufferedBeforeSpeak, 0)

        clock.advance(by: 0.9)
        await audioEngine.updateSpeakingState(isSpeaking: true, at: clock.now)
        let bufferedAfterSpeak = await audioEngine.bufferedPCMSampleCount
        XCTAssertEqual(bufferedAfterSpeak, 0, "Speaking start must immediately drop accumulated PCM buffer")
        let gatedWhileSpeaking = await audioEngine.isEchoGated(at: clock.now)
        XCTAssertTrue(gatedWhileSpeaking)

        // 2b. Loud PCM during isSpeaking == true -> 0 ASR calls, 0 captions
        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.5), sampleRate: 16000, at: clock.now)
        clock.advance(by: 1.5)
        await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.5), sampleRate: 16000, at: clock.now)
        XCTAssertEqual(asrClient.callCount, 0)
        let bufferedDuringSpeak = await audioEngine.bufferedPCMSampleCount
        XCTAssertEqual(bufferedDuringSpeak, 0)

        // 2c. Speaking ends -> at +0.25s (< 0.4s tailGuardSeconds), still echo-gated -> 0 ASR calls!
        await audioEngine.updateSpeakingState(isSpeaking: false, at: clock.now)
        clock.advance(by: 0.25)
        let gatedAt250ms = await audioEngine.isEchoGated(at: clock.now)
        XCTAssertTrue(gatedAt250ms, "0.25s after speaking ends must still be within 0.4s tail guard")
        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.4), sampleRate: 16000, at: clock.now)
        await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.4), sampleRate: 16000, at: clock.now)
        XCTAssertEqual(asrClient.callCount, 0)
        let countDuringTailGuard = await audioEngine.captionCount
        XCTAssertEqual(countDuringTailGuard, 0)

        // 2d. At +0.45s after speaking ended (0.20s more -> total +0.45s >= 0.4s) -> NOT gated, transcribes normally!
        clock.advance(by: 0.20)
        let gatedAt450ms = await audioEngine.isEchoGated(at: clock.now)
        XCTAssertFalse(gatedAt450ms, "0.45s after speaking ends must pass 0.4s tail guard")

        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.3), sampleRate: 16000, at: clock.now)
        clock.advance(by: 1.3)
        await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.4), sampleRate: 16000, at: clock.now)

        try await waitUntil { await audioEngine.captionCount == 1 }
        XCTAssertEqual(asrClient.callCount, 1)
        let snap = await audioEngine.consumeSnapshot(
            forGeneration: 1,
            bundleId: videoApp.bundleId,
            appName: videoApp.appName,
            titleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertTrue(snap.hasNewCaption)
        XCTAssertEqual(snap.entries, [AudioCaptionEntry(secondsAgo: 0.0, text: "真正的视频角色台词")])
    }

    // MARK: 3. Late ASR Callback Cross-Window Guard

    func testLateASRCallbackDiscardedAfterWindowSwitchGenerationChangeOrSpeaking() async throws {
        let captureProvider = MockVideoAudioCaptureProvider()
        let gate1 = VideoAudioAsyncGate()
        defer { gate1.release() }

        let asrClient = MockVideoASRClient()
        asrClient.configure(
            defaultResponse: VideoASRTranscriptionResult(text: "EP01_OLD_WINDOW_TRANSCRIPT", speech: true, language: "zh"),
            gate: gate1
        )
        let clock = MockClock()
        let audioEngine = VideoAudioCaptionEngine(
            captureProvider: captureProvider,
            asrClient: asrClient,
            clock: clock
        )

        let ep1 = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Show EP01",
            category: "video",
            isFullscreen: false
        )
        let ep2 = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Show EP02",
            category: "video",
            isFullscreen: false
        )

        await audioEngine.updateScope(
            enabled: true,
            screenMode: .L3,
            category: .video,
            app: ep1,
            excludedBundleIds: [],
            generation: 1,
            windowTitleHash: ep1.windowTitle.hashValue,
            now: clock.now
        )

        // Trigger an ASR request on EP01 and wait until it enters MockVideoASRClient (suspended on gate1).
        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.3), sampleRate: 16000, at: clock.now)
        clock.advance(by: 1.3)
        await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.4), sampleRate: 16000, at: clock.now)
        try await waitUntil { asrClient.callCount == 1 }

        // Switch window to EP02 (generation 2, different titleHash) BEFORE gate1 releases!
        await audioEngine.updateScope(
            enabled: true,
            screenMode: .L3,
            category: .video,
            app: ep2,
            excludedBundleIds: [],
            generation: 2,
            windowTitleHash: ep2.windowTitle.hashValue,
            now: clock.now
        )

        // Release gate1 so EP01's late ASR response arrives on EP02!
        gate1.release()
        try await Task.sleep(for: .milliseconds(40))

        let snapAfterSwitch = await audioEngine.consumeSnapshot(
            forGeneration: 2,
            bundleId: ep2.bundleId,
            appName: ep2.appName,
            titleHash: ep2.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertFalse(snapAfterSwitch.hasNewCaption)
        XCTAssertTrue(snapAfterSwitch.entries.isEmpty, "Late EP01 ASR callback must NEVER leak into EP02")

        // Also test late ASR callback discarded if Megumin starts speaking while ASR is in flight.
        let gate2 = VideoAudioAsyncGate()
        defer { gate2.release() }
        asrClient.configure(
            defaultResponse: VideoASRTranscriptionResult(text: "ECHO_DURING_INFLIGHT_SPEECH", speech: true, language: "zh"),
            gate: gate2
        )
        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.3), sampleRate: 16000, at: clock.now)
        clock.advance(by: 1.3)
        await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.4), sampleRate: 16000, at: clock.now)
        try await waitUntil { asrClient.callCount == 2 }

        await audioEngine.updateSpeakingState(isSpeaking: true, at: clock.now)
        gate2.release()
        try await Task.sleep(for: .milliseconds(40))

        let snapWhileSpeaking = await audioEngine.consumeSnapshot(
            forGeneration: 2,
            bundleId: ep2.bundleId,
            appName: ep2.appName,
            titleHash: ep2.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertTrue(snapWhileSpeaking.entries.isEmpty, "ASR callback completing while speaking must be discarded")
    }

    // MARK: 4. Redaction, Ring Buffer Caps & Zero Disk Writes

    func testRedactionRingTTLAndCharCapsWithZeroDiskWrites() async throws {
        let tmpBefore = tempAudioOrTextFilesSnapshot()
        let captureProvider = MockVideoAudioCaptureProvider()
        let asrClient = MockVideoASRClient()
        let clock = MockClock()
        let audioEngine = VideoAudioCaptionEngine(
            captureProvider: captureProvider,
            asrClient: asrClient,
            clock: clock
        )
        let videoApp = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Tech Talk",
            category: "video",
            isFullscreen: false
        )
        await audioEngine.updateScope(
            enabled: true,
            screenMode: .L3,
            category: .video,
            app: videoApp,
            excludedBundleIds: [],
            generation: 1,
            windowTitleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )

        let secretSk = "sk-ant-videoSecret9876543210abcdef"
        let secretBearer = "Bearer eyJhbGciOiJIUzI1NiJ9SuperSecretToken12345"
        let secretKeyVal = "api_key=mySuperSecretVideoKey999"

        func feedUtterance(text: String, expectedCalls: Int) async throws {
            asrClient.configure(defaultResponse: VideoASRTranscriptionResult(text: text, speech: true, language: "zh"))
            await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.3), sampleRate: 16000, at: clock.now)
            clock.advance(by: 1.3)
            await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.4), sampleRate: 16000, at: clock.now)
            try await waitUntil {
                let inFlight = await audioEngine.hasInFlightASR
                return asrClient.callCount == expectedCalls && !inFlight
            }
        }

        // 4a. Redaction of sk-ant-..., Bearer ..., api_key=...
        try await feedUtterance(
            text: "  配置 \(secretSk) 以及 \(secretBearer) 还有 \(secretKeyVal)  ",
            expectedCalls: 1
        )
        let snap1 = await audioEngine.consumeSnapshot(
            forGeneration: 1,
            bundleId: videoApp.bundleId,
            appName: videoApp.appName,
            titleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertEqual(snap1.entries.count, 1)
        let text1 = try XCTUnwrap(snap1.entries.first?.text)
        XCTAssertFalse(text1.contains(secretSk))
        XCTAssertFalse(text1.contains("eyJhbGciOiJIUzI1NiJ9SuperSecretToken12345"))
        XCTAssertFalse(text1.contains("mySuperSecretVideoKey999"))
        XCTAssertTrue(text1.contains(SecretRedactor.placeholder))

        // 4b. Duplicate consecutive utterance skipped
        try await feedUtterance(
            text: "  配置 \(secretSk) 以及 \(secretBearer) 还有 \(secretKeyVal)  ",
            expectedCalls: 2
        )
        let snapDup = await audioEngine.consumeSnapshot(
            forGeneration: 1,
            bundleId: videoApp.bundleId,
            appName: videoApp.appName,
            titleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertFalse(snapDup.hasNewCaption, "Duplicate consecutive caption must not re-arm hasNewCaption")
        XCTAssertEqual(snapDup.entries.count, 1)

        // 4c. 15s TTL pruning
        clock.advance(by: 16.0)
        let snapExpired = await audioEngine.consumeSnapshot(
            forGeneration: 1,
            bundleId: videoApp.bundleId,
            appName: videoApp.appName,
            titleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertTrue(snapExpired.entries.isEmpty, "Captions older than 15s must be pruned")

        // 4d. 6-entry cap (push 7 short entries within 15s -> keep newest 6)
        for i in 1...7 {
            try await feedUtterance(text: "短句编号\(i)", expectedCalls: 2 + i)
        }
        let snapCap6 = await audioEngine.consumeSnapshot(
            forGeneration: 1,
            bundleId: videoApp.bundleId,
            appName: videoApp.appName,
            titleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertEqual(snapCap6.entries.count, 6)
        XCTAssertEqual(snapCap6.entries.first?.text, "短句编号2")
        XCTAssertEqual(snapCap6.entries.last?.text, "短句编号7")

        // 4e. 120-char single entry cap + 320-char total ring cap
        clock.advance(by: 16.0) // Expire old entries cleanly
        let longLineA = "甲" + String(repeating: "爆裂魔法咏唱台词测试", count: 16) // > 120 chars
        let longLineB = "乙" + String(repeating: "红魔族天才大魔法师", count: 16)
        let longLineC = "丙" + String(repeating: "冒险者公会任务简报", count: 16)
        let longLineD = "丁" + String(repeating: "魔王军干部来袭警报", count: 16)
        for (offset, line) in [longLineA, longLineB, longLineC, longLineD].enumerated() {
            try await feedUtterance(text: line, expectedCalls: 10 + offset)
        }
        let snapCharCap = await audioEngine.consumeSnapshot(
            forGeneration: 1,
            bundleId: videoApp.bundleId,
            appName: videoApp.appName,
            titleHash: videoApp.windowTitle.hashValue,
            now: clock.now
        )
        XCTAssertTrue(snapCharCap.entries.allSatisfy { $0.text.count <= 120 })
        let totalChars = snapCharCap.entries.reduce(0) { $0 + $1.text.count }
        XCTAssertLessThanOrEqual(totalChars, 320)
        XCTAssertEqual(snapCharCap.entries.count, 2, "4 x 120-char entries must evict oldest down to <= 320 chars (2 x 120)")
        XCTAssertTrue(snapCharCap.entries.first?.text.hasPrefix("丙") == true)
        XCTAssertTrue(snapCharCap.entries.last?.text.hasPrefix("丁") == true)

        // 4f. Zero temp audio or text files written to disk
        XCTAssertEqual(tempAudioOrTextFilesSnapshot().subtracting(tmpBefore), [])
    }

    // MARK: 5. Golden-Beat L3 Static-Video Trigger + Rolling History + Budget

    func testGoldenBeatL3StaticVideoTriggerWithRollingHistoryBudgetAndNonVideoIsolation() async throws {
        let captureProvider = MockVideoAudioCaptureProvider()
        let asrClient = MockVideoASRClient(
            defaultResponse: VideoASRTranscriptionResult(text: "等等，犯人其实一直都在门后！", speech: true, language: "zh")
        )
        let clock = MockClock()
        let audioEngine = VideoAudioCaptionEngine(
            captureProvider: captureProvider,
            asrClient: asrClient,
            clock: clock
        )
        let http = PerceptionHTTPClient()
        http.setHandler(forPath: triggerPath) { _ in
            (200, Data(#"{"ok":true,"accepted":true,"emitted":true}"#.utf8))
        }
        let videoApp = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Mystery Anime EP07",
            category: "video",
            isFullscreen: false
        )
        let ctx = MockFrontmostContextProvider(app: videoApp)
        let screenCapture = MockScreenCaptureProvider()
        let perception = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: http,
            contextProvider: ctx,
            captureProvider: screenCapture,
            ocrProvider: MockOCRProvider(result: .empty),
            clock: clock,
            initialMode: .L3,
            videoAudioCaptionEngine: audioEngine
        )
        await perception.setL3VideoAudioCaptionEnabled(true)
        await perception.setL3Budget(.economy) // 2/min to also test budget enforcement cleanly

        // 5a. Cold window: 1st tick starts capture; even with a new audio caption on tick 2,
        //     cold window has no prior history so it still gathers a multi-frame arc before firing!
        screenCapture.setImage(makeSolidImage(width: 128, height: 72, gray: 20))
        _ = await perception.runSampleTick()
        XCTAssertEqual(http.requests(forPath: triggerPath).count, 0)
        XCTAssertTrue(captureProvider.isCapturing)

        // Feed audio caption before tick 2 on cold window
        clock.advance(by: 0.5)
        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.3), sampleRate: 16000, at: clock.now)
        clock.advance(by: 1.3)
        await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.4), sampleRate: 16000, at: clock.now)
        try await waitUntil { await audioEngine.captionCount == 1 }

        screenCapture.setImage(makeSolidImage(width: 128, height: 72, gray: 180))
        _ = await perception.runSampleTick()
        XCTAssertEqual(http.requests(forPath: triggerPath).count, 0, "Cold window must still gather multi-frame arc (count=2 < 3)")

        // 3rd frame completes cold arc -> triggers #1 (spends 1 credit, leaves 1 credit + rolling prior history!)
        clock.advance(by: 0.5)
        screenCapture.setImage(makeSolidImage(width: 128, height: 72, gray: 60))
        let coldOutcome = await perception.runSampleTick()
        XCTAssertEqual(coldOutcome, .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"))
        XCTAssertEqual(http.requests(forPath: triggerPath).count, 1)
        let firstBody = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: triggerPath).last).bodyData)
        let firstCaptions = try XCTUnwrap(firstBody["audio_captions"] as? [[String: Any]])
        XCTAssertEqual(firstCaptions.count, 1)
        XCTAssertEqual(firstCaptions[0]["text"] as? String, "等等，犯人其实一直都在门后！")

        // 5b. Warm window with visually STATIC video frame (diff == 0):
        //     Without new audio caption -> stays silent and backs off!
        clock.advance(by: 0.5)
        _ = await perception.runSampleTick()
        XCTAssertEqual(http.requests(forPath: triggerPath).count, 1, "Static video without new caption must not trigger")

        //     Now inject a golden-beat audio caption while the video image stays 100% STATIC (same gray 60 -> diff == 0)!
        asrClient.configure(
            defaultResponse: VideoASRTranscriptionResult(text: "不可能，那把钥匙明明在我手里！", speech: true, language: "zh")
        )
        clock.advance(by: 0.5)
        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.3), sampleRate: 16000, at: clock.now)
        clock.advance(by: 1.3)
        await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.4), sampleRate: 16000, at: clock.now)
        try await waitUntil { await audioEngine.captionCount == 2 }

        clock.advance(by: 0.5)
        let goldenOutcome = await perception.runSampleTick()
        XCTAssertEqual(
            goldenOutcome,
            .triggered(event: .visualChange, attachmentId: nil, accepted: true, voiceOverride: "auto"),
            "Golden-beat new audio caption on static warm video must trigger immediately!"
        )
        XCTAssertEqual(http.requests(forPath: triggerPath).count, 2)
        let goldenBody = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: triggerPath).last).bodyData)
        XCTAssertEqual(try XCTUnwrap(goldenBody["frame_diff_score"] as? Double), 0.0, accuracy: 1e-6)
        let goldenInline = try XCTUnwrap(goldenBody["inline_frame"] as? [String: Any])
        let goldenPrior = try XCTUnwrap(goldenInline["preceding_frames"] as? [[String: Any]])
        XCTAssertGreaterThanOrEqual(goldenPrior.count, 1, "Golden-beat trigger must include >= 1 preceding frame (>= 2 frames total)")
        let goldenCaptions = try XCTUnwrap(goldenBody["audio_captions"] as? [[String: Any]])
        XCTAssertEqual(goldenCaptions.count, 2)
        XCTAssertEqual(goldenCaptions.last?["text"] as? String, "不可能，那把钥匙明明在我手里！")
        let lastSecondsAgo = try XCTUnwrap(goldenCaptions.last?["seconds_ago"] as? Double)
        XCTAssertEqual(lastSecondsAgo, 0.5, accuracy: 0.11)

        // 5c. Budget exhausted (2 credits spent, economy = 2/min -> ~0.04 credits):
        //     Another golden-beat audio caption MUST be blocked by L3 budget!
        asrClient.configure(
            defaultResponse: VideoASRTranscriptionResult(text: "这句应该被 L3 预算拦住", speech: true, language: "zh")
        )
        clock.advance(by: 0.5)
        await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 1.3), sampleRate: 16000, at: clock.now)
        clock.advance(by: 1.3)
        await audioEngine.ingestPCM(samples: makeSilencePCM(seconds: 0.4), sampleRate: 16000, at: clock.now)
        try await waitUntil { await audioEngine.captionCount == 3 }

        clock.advance(by: 0.5)
        let budgetBlockedOutcome = await perception.runSampleTick()
        if case .sampled(let ev, _, _, _) = budgetBlockedOutcome {
            XCTAssertNil(ev)
        } else {
            XCTFail("Expected budget-blocked sampled(event: nil), got \(budgetBlockedOutcome)")
        }
        XCTAssertEqual(http.requests(forPath: triggerPath).count, 2, "Exhausted L3 budget must block extra audio-triggered posts")

        // 5d. Non-video window NEVER captures audio and NEVER attaches audio_captions!
        let ideApp = FrontmostAppInfo(
            bundleId: "com.apple.dt.Xcode",
            appName: "Xcode",
            windowTitle: "Main.swift",
            category: "ide",
            isFullscreen: false
        )
        ctx.set(app: ideApp)
        clock.advance(by: 35.0) // Recharge >= 1 credit
        for gray: UInt8 in [10, 200, 30] {
            screenCapture.setImage(makeSolidImage(width: 128, height: 72, gray: gray))
            _ = await perception.runSampleTick()
            clock.advance(by: 0.5)
        }
        XCTAssertFalse(captureProvider.isCapturing, "Non-video window must stop audio capture")
        XCTAssertEqual(http.requests(forPath: triggerPath).count, 3)
        let ideBody = try decodeJSONDict(try XCTUnwrap(http.requests(forPath: triggerPath).last).bodyData)
        XCTAssertNil(ideBody["audio_captions"], "Non-video window must never attach audio_captions")
    }

    // MARK: 6. Menu Invariants, Persistence, Zero Studio POSTs, Config & Info.plist

    @MainActor
    func testMenuSwitchPersistenceZeroStudioPostsAndInfoPlistNoMicPermission() async throws {
        _ = NSApplication.shared  // NSMenu dispatch needs an AppKit responder chain even when run alone.
        let suite = "test.l3.videoAudioCaption.\(UUID().uuidString)"
        let config = PetRuntimeConfig(
            studioPort: 8791,
            repoRoot: URL(fileURLWithPath: "/tmp"),
            userDefaultsSuiteName: suite
        )
        let defaults = config.makeUserDefaults()
        defer { defaults.removePersistentDomain(forName: suite) }

        let statusBar = StatusBarController(config: config)
        let http = PerceptionHTTPClient()
        let engine = ScreenPerceptionEngine(
            config: config,
            httpClient: http,
            contextProvider: MockFrontmostContextProvider(),
            captureProvider: MockScreenCaptureProvider(),
            initialMode: .L2
        )
        let delegate = PetAppDelegate(config: config)
        delegate.attachRuntimeForTesting(
            bridge: nil,
            panelController: nil,
            statusBar: statusBar,
            perception: engine
        )

        // Default is false
        XCTAssertFalse(statusBar.l3VideoAudioCaptionEnabled)
        let initialEngineFlag = await engine.l3VideoAudioCaptionEnabled
        XCTAssertFalse(initialEngineFlag)

        // Not shown for L0/L1/L2/L4
        for mode in ScreenWatchMode.allCases where mode != .L3 {
            statusBar.updateSyncState(SharedSyncState(screenMode: mode.rawValue))
            XCTAssertNil(findAudioMenuItem(in: statusBar.buildContextMenu(), id: "context.screenMode.videoAudioCaption"))
            XCTAssertNil(findAudioMenuItem(in: statusBar.buildStatusMenu(), id: "status.screenMode.videoAudioCaption"))
        }

        // Switch to L3 -> right-click menu still keeps STRICTLY 8 top-level non-separator items!
        delegate.applySyncStateToUIAndPerception(SharedSyncState(screenMode: "L3"))
        await delegate.drainPendingPerceptionSync()

        let contextMenu = statusBar.buildContextMenu()
        let topLevel = contextMenu.items.filter { !$0.isSeparatorItem }
        XCTAssertEqual(topLevel.count, 8, "Right-click context menu must keep strictly 8 top-level items in L3")

        let screenSub = try XCTUnwrap(topLevel[2].submenu)
        let tierItems = screenSub.items.filter { ($0.identifier?.rawValue ?? "").hasPrefix("context.screenMode.L") }
        let fsItems = screenSub.items.filter { ($0.identifier?.rawValue ?? "").hasPrefix("context.screenMode.fs.") }
        XCTAssertEqual(tierItems.count, 5, "New item must not pollute tier items")
        XCTAssertEqual(fsItems.count, 2, "New item must not pollute fullscreen policy items")

        let ctxEntry = try XCTUnwrap(findAudioMenuItem(in: contextMenu, id: "context.screenMode.videoAudioCaption"))
        XCTAssertEqual(ctxEntry.2.title, "视频音频字幕助攻（仅视频窗口）")
        XCTAssertEqual(ctxEntry.2.state, .off)
        XCTAssertNil(ctxEntry.2.title.range(of: #"^L[0-4]\b"#, options: .regularExpression))

        // Toggle ON via context menu -> persists to isolated UserDefaults & syncs to ScreenPerceptionEngine with ZERO Studio POSTs
        triggerAudioMenuItem(ctxEntry)
        await delegate.drainPendingPerceptionSync()
        XCTAssertTrue(statusBar.l3VideoAudioCaptionEnabled)
        let engineOn = await engine.l3VideoAudioCaptionEnabled
        XCTAssertTrue(engineOn)
        XCTAssertTrue(StatusBarController(config: config).l3VideoAudioCaptionEnabled)
        XCTAssertEqual(
            findAudioMenuItem(in: statusBar.buildContextMenu(), id: "context.screenMode.videoAudioCaption")?.2.state,
            .on
        )
        XCTAssertEqual(
            findAudioMenuItem(in: statusBar.buildStatusMenu(), id: "status.screenMode.videoAudioCaption")?.2.state,
            .on
        )

        // Toggle OFF via status bar menu
        let statusEntry = try XCTUnwrap(findAudioMenuItem(in: statusBar.buildStatusMenu(), id: "status.screenMode.videoAudioCaption"))
        triggerAudioMenuItem(statusEntry)
        await delegate.drainPendingPerceptionSync()
        XCTAssertFalse(statusBar.l3VideoAudioCaptionEnabled)
        let engineOff = await engine.l3VideoAudioCaptionEnabled
        XCTAssertFalse(engineOff)
        XCTAssertFalse(StatusBarController(config: config).l3VideoAudioCaptionEnabled)

        // Zero HTTP POSTs to Studio!
        XCTAssertTrue(http.requests.isEmpty, "Toggling local L3 video audio caption pref must send zero Studio HTTP POSTs")

        // Verify PetRuntimeConfig videoASRPort & env precedence
        let defaultCfg = PetRuntimeConfig.fromEnvironment([:])
        XCTAssertEqual(defaultCfg.videoASRPort, 18763)
        XCTAssertEqual(defaultCfg.videoASRBaseURL.absoluteString, "http://127.0.0.1:18763")
        let fallbackEnvCfg = PetRuntimeConfig.fromEnvironment(["VIDEO_ASR_PORT": "19001"])
        XCTAssertEqual(fallbackEnvCfg.videoASRPort, 19001)
        let primaryEnvCfg = PetRuntimeConfig.fromEnvironment([
            "MEGUMIN_VIDEO_ASR_PORT": "19002",
            "VIDEO_ASR_PORT": "19001",
        ])
        XCTAssertEqual(primaryEnvCfg.videoASRPort, 19002)
        XCTAssertEqual(primaryEnvCfg.videoASRBaseURL.absoluteString, "http://127.0.0.1:19002")

        // Verify LocalVideoASRClient wire format
        let asrHTTP = PerceptionHTTPClient()
        asrHTTP.setHandler(forPath: "/transcribe") { _ in
            (200, Data(#"{"ok":true,"text":"测试识别结果","speech":true,"language":"zh"}"#.utf8))
        }
        let client = LocalVideoASRClient(baseURL: defaultCfg.videoASRBaseURL, httpClient: asrHTTP)
        let pcmData = VideoAudioCaptionEngine.encodePCM16LE([0.0, 0.5, -0.5, 1.0, -1.0])
        let transcription = try await client.transcribe(pcm16Data: pcmData, sampleRate: 16000, language: "auto")
        XCTAssertEqual(transcription, VideoASRTranscriptionResult(text: "测试识别结果", speech: true, language: "zh"))
        let recordedReq = try XCTUnwrap(asrHTTP.requests(forPath: "/transcribe").first)
        let reqBody = try decodeJSONDict(recordedReq.bodyData)
        XCTAssertEqual(reqBody["pcm16_b64"] as? String, pcmData.base64EncodedString())
        XCTAssertEqual(reqBody["sample_rate"] as? Int, 16000)
        XCTAssertEqual(reqBody["language"] as? String, "auto")
        XCTAssertEqual(recordedReq.timeout, 5.0, accuracy: 1e-6)

        // Verify Resources/Info.plist has ZERO microphone / speech recognition permissions
        let testFileURL = URL(fileURLWithPath: #filePath)
        let packageRoot = testFileURL
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
        let infoPlistURL = packageRoot.appendingPathComponent("Resources/Info.plist")
        let plistContent = try String(contentsOf: infoPlistURL, encoding: .utf8)
        XCTAssertFalse(
            plistContent.contains("NSMicrophoneUsageDescription"),
            "Info.plist MUST NOT request NSMicrophoneUsageDescription"
        )
        XCTAssertFalse(
            plistContent.contains("NSSpeechRecognitionUsageDescription"),
            "Info.plist MUST NOT request NSSpeechRecognitionUsageDescription"
        )
        XCTAssertTrue(plistContent.contains("NSScreenCaptureUsageDescription"))
    }

    // MARK: 7. Busy State Forwarding, Backlog Cap, Resampling & CMSampleBuffer Extraction

    func testPerceptionSpeakingForwardingBacklogCapAndCMSampleBufferExtraction() async throws {
        // 7a. ScreenPerceptionEngine forwards updateBusyState & resetLocalActivityBusyState to VideoAudioCaptionEngine
        let captureProvider = MockVideoAudioCaptureProvider()
        let asrClient = MockVideoASRClient(
            defaultResponse: VideoASRTranscriptionResult(text: "放行后的台词", speech: true, language: "zh")
        )
        let clock = MockClock()
        let audioEngine = VideoAudioCaptionEngine(
            captureProvider: captureProvider,
            asrClient: asrClient,
            clock: clock
        )
        let videoApp = FrontmostAppInfo(
            bundleId: "com.colliderli.iina",
            appName: "IINA",
            windowTitle: "Live Episode",
            category: "video",
            isFullscreen: false
        )
        let perception = ScreenPerceptionEngine(
            config: makeTestConfig(),
            httpClient: PerceptionHTTPClient(),
            contextProvider: MockFrontmostContextProvider(app: videoApp),
            captureProvider: MockScreenCaptureProvider(),
            ocrProvider: MockOCRProvider(result: .empty),
            clock: clock,
            initialMode: .L3,
            videoAudioCaptionEngine: audioEngine
        )
        await perception.setL3VideoAudioCaptionEnabled(true)
        _ = await perception.runSampleTick()

        await perception.updateBusyState(PetBusyState(isSpeaking: true, speakingStartedAt: clock.now))
        let gatedWhenPerceptionSpeaking = await audioEngine.isEchoGated(at: clock.now)
        XCTAssertTrue(gatedWhenPerceptionSpeaking)

        await perception.resetLocalActivityBusyState()
        let gatedRightAfterReset = await audioEngine.isEchoGated(at: clock.now)
        XCTAssertTrue(gatedRightAfterReset, "Tail guard must remain active right after speaking reset")
        clock.advance(by: 0.45)
        let gatedAfterTail = await audioEngine.isEchoGated(at: clock.now)
        XCTAssertFalse(gatedAfterTail)

        // 7b. Backlog cap: 1 in-flight + 1 latest pending (4 rapid utterances while ASR blocked -> only 2 ASR calls total)
        let gate = VideoAudioAsyncGate()
        defer { gate.release() }
        asrClient.configure(
            queuedResponses: [
                VideoASRTranscriptionResult(text: "第一句", speech: true, language: "zh"),
                VideoASRTranscriptionResult(text: "第四句最新", speech: true, language: "zh"),
            ],
            gate: gate
        )
        for _ in 0..<4 {
            await audioEngine.ingestPCM(samples: makeVoicedSinePCM(seconds: 4.1), sampleRate: 16000, at: clock.now)
            clock.advance(by: 0.1)
        }
        try await waitUntil { asrClient.callCount == 1 }
        gate.release()
        try await waitUntil {
            let inFlight = await audioEngine.hasInFlightASR
            return asrClient.callCount == 2 && !inFlight
        }
        XCTAssertEqual(asrClient.callCount, 2, "Must keep at most 1 in-flight + 1 latest pending ASR segment")

        // 7c. Resampling 48 kHz -> 16 kHz preserves duration cleanly
        let resampled = VideoAudioCaptionEngine.resampleLinear(
            makeVoicedSinePCM(seconds: 1.0, sampleRate: 48000),
            from: 48000,
            to: 16000
        )
        XCTAssertEqual(resampled.count, 16000)

        // 7d. CMSampleBuffer extraction handles Float32 stereo interleaved downmix & Int16 mono
        let stereoFloats: [Float] = [0.2, 0.6, -0.4, 0.0, 0.8, 0.4] // 3 stereo frames -> mono [0.4, -0.2, 0.6]
        let stereoBuffer = try makeAudioCMSampleBuffer(
            rawData: stereoFloats.withUnsafeBytes { Data($0) },
            sampleRate: 48000,
            channels: 2,
            bitsPerChannel: 32,
            formatFlags: kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked,
            frameCount: 3
        )
        let extractedStereo = try XCTUnwrap(SystemVideoAudioCaptureProvider.extractMonoFloatSamples(from: stereoBuffer))
        XCTAssertEqual(extractedStereo.sampleRate, 48000)
        XCTAssertEqual(extractedStereo.samples.count, 3)
        XCTAssertEqual(extractedStereo.samples[0], 0.4, accuracy: 1e-5)
        XCTAssertEqual(extractedStereo.samples[1], -0.2, accuracy: 1e-5)
        XCTAssertEqual(extractedStereo.samples[2], 0.6, accuracy: 1e-5)

        let int16Samples: [Int16] = ([16384, -16384, 0] as [Int16]).map(\.littleEndian)
        let int16Buffer = try makeAudioCMSampleBuffer(
            rawData: int16Samples.withUnsafeBytes { Data($0) },
            sampleRate: 16000,
            channels: 1,
            bitsPerChannel: 16,
            formatFlags: kAudioFormatFlagIsSignedInteger | kAudioFormatFlagIsPacked,
            frameCount: 3
        )
        let extractedInt16 = try XCTUnwrap(SystemVideoAudioCaptureProvider.extractMonoFloatSamples(from: int16Buffer))
        XCTAssertEqual(extractedInt16.sampleRate, 16000)
        XCTAssertEqual(extractedInt16.samples.count, 3)
        XCTAssertEqual(extractedInt16.samples[0], 0.5, accuracy: 1e-4)
        XCTAssertEqual(extractedInt16.samples[1], -0.5, accuracy: 1e-4)
        XCTAssertEqual(extractedInt16.samples[2], 0.0, accuracy: 1e-4)
    }

    private func makeAudioCMSampleBuffer(
        rawData: Data,
        sampleRate: Double,
        channels: UInt32,
        bitsPerChannel: UInt32,
        formatFlags: AudioFormatFlags,
        frameCount: Int
    ) throws -> CMSampleBuffer {
        let bytesPerFrame = channels * (bitsPerChannel / 8)
        var asbd = AudioStreamBasicDescription(
            mSampleRate: sampleRate,
            mFormatID: kAudioFormatLinearPCM,
            mFormatFlags: formatFlags,
            mBytesPerPacket: bytesPerFrame,
            mFramesPerPacket: 1,
            mBytesPerFrame: bytesPerFrame,
            mChannelsPerFrame: channels,
            mBitsPerChannel: bitsPerChannel,
            mReserved: 0
        )
        var formatDesc: CMAudioFormatDescription?
        let fmtStatus = CMAudioFormatDescriptionCreate(
            allocator: kCFAllocatorDefault,
            asbd: &asbd,
            layoutSize: 0,
            layout: nil,
            magicCookieSize: 0,
            magicCookie: nil,
            extensions: nil,
            formatDescriptionOut: &formatDesc
        )
        XCTAssertEqual(fmtStatus, noErr)
        let unwrappedFormat = try XCTUnwrap(formatDesc)

        var blockBuffer: CMBlockBuffer?
        let createStatus = CMBlockBufferCreateWithMemoryBlock(
            allocator: kCFAllocatorDefault,
            memoryBlock: nil,
            blockLength: rawData.count,
            blockAllocator: kCFAllocatorDefault,
            customBlockSource: nil,
            offsetToData: 0,
            dataLength: rawData.count,
            flags: 0,
            blockBufferOut: &blockBuffer
        )
        XCTAssertEqual(createStatus, kCMBlockBufferNoErr)
        let unwrappedBlock = try XCTUnwrap(blockBuffer)
        let replaceStatus = rawData.withUnsafeBytes { rawPtr in
            CMBlockBufferReplaceDataBytes(
                with: rawPtr.baseAddress!,
                blockBuffer: unwrappedBlock,
                offsetIntoDestination: 0,
                dataLength: rawData.count
            )
        }
        XCTAssertEqual(replaceStatus, kCMBlockBufferNoErr)

        var sampleBuffer: CMSampleBuffer?
        var timing = CMSampleTimingInfo(
            duration: CMTime(value: 1, timescale: CMTimeScale(sampleRate)),
            presentationTimeStamp: .zero,
            decodeTimeStamp: .invalid
        )
        var sampleSize = Int(bytesPerFrame)
        let sbStatus = CMSampleBufferCreate(
            allocator: kCFAllocatorDefault,
            dataBuffer: unwrappedBlock,
            dataReady: true,
            makeDataReadyCallback: nil,
            refcon: nil,
            formatDescription: unwrappedFormat,
            sampleCount: frameCount,
            sampleTimingEntryCount: 1,
            sampleTimingArray: &timing,
            sampleSizeEntryCount: 1,
            sampleSizeArray: &sampleSize,
            sampleBufferOut: &sampleBuffer
        )
        XCTAssertEqual(sbStatus, noErr)
        return try XCTUnwrap(sampleBuffer)
    }
}
