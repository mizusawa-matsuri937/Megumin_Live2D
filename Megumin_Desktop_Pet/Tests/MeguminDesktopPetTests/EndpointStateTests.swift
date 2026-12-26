import Foundation
import XCTest
@testable import MeguminDesktopPet

private actor EndpointProbe: VideoAudioCaptureProviderProtocol, VideoASRClientProtocol {
    var sent = 0
    var hold = false
    var drop = false
    var wakes = 0
    func noteWake() { wakes += 1 }
    func setHold(_ value: Bool, drop: Bool = false) {
        hold = value
        self.drop = drop
    }
    func startCapture(
        targetBundleId: String?, excludedBundleIds: Set<String>, onSamples: @escaping VideoAudioChunkHandler
    ) async throws {}
    func stopCapture() async {}
    func transcribe(
        pcm16Data: Data, sampleRate: Int, language: String
    ) async throws -> VideoASRTranscriptionResult {
        sent += 1
        while hold { try await Task.sleep(for: .milliseconds(1)) }
        return drop ? .init(text: "", speech: false) : .init(text: "fragment-\(sent)", speech: true)
    }
}

final class EndpointStateTests: XCTestCase, @unchecked Sendable {
    private let probe = EndpointProbe()
    private let clock = MockClock()
    private lazy var engine = VideoAudioCaptionEngine(captureProvider: probe, asrClient: probe, clock: clock)
    private let app = FrontmostAppInfo(bundleId: "com.colliderli.iina", appName: "IINA",
                                       windowTitle: "Fixture", category: "video", isFullscreen: false)

    private func start() async {
        await engine.setCaptionWakeHandler { [probe] in await probe.noteWake() }
        await engine.updateScope(enabled: true, screenMode: .L3, category: .video, app: app, excludedBundleIds: [],
                                 generation: 1, windowTitleHash: 7, now: clock.now)
    }

    private func feed(_ amplitude: Float, _ packets: Int) async {
        for _ in 0..<packets {
            await engine.ingestPCM(samples: [Float](repeating: amplitude, count: 320), sampleRate: 16000, at: clock.now)
            clock.advance(by: 0.02)
        }
    }

    private func snap(_ generation: UInt64 = 1) async -> VideoAudioCaptionSnapshot {
        await engine.peekSnapshot(forGeneration: generation, bundleId: app.bundleId, appName: app.appName,
                                  titleHash: 7, now: clock.now)
    }

    private func settled() async throws -> VideoAudioCaptionSnapshot {
        for _ in 0..<100 where await engine.hasInFlightASR {
            try await Task.sleep(for: .milliseconds(2))
        }
        return await snap()
    }

    func testContinuationStateSurvivesCaptureToASRThenClears() async throws {
        await start()
        await feed(0.06, 200)
        let prefix = try await settled()
        XCTAssertTrue(prefix.endsMidSpeech)
        await feed(0.035, 20)
        let active = await snap()
        XCTAssertTrue(active.hasPendingSpeech)
        XCTAssertEqual(active.version, prefix.version)
        let foreign = await snap(2)
        XCTAssertEqual(foreign, .empty)
        await probe.setHold(true)
        await feed(0, 20)
        let decoding = await snap()
        XCTAssertTrue(decoding.hasPendingSpeech)
        await probe.setHold(false)
        let complete = try await settled()
        XCTAssertFalse(complete.endsMidSpeech)
        XCTAssertFalse(complete.hasPendingSpeech)
        XCTAssertEqual(complete.entries.count, 2)
        await engine.stop()
    }

    func testRejectedFollowUpDoesNotDiscardPendingCaption() async throws {
        await start()
        await feed(0.06, 200)
        let prefix = try await settled()
        await probe.setHold(false, drop: true)
        await feed(0.04, 40)
        await feed(0, 20)
        let rejected = try await settled()
        XCTAssertTrue(rejected.hasNewCaption)
        XCTAssertEqual(rejected.version, prefix.version)
        XCTAssertFalse(rejected.hasPendingSpeech)
        for _ in 0..<100 where await probe.wakes < 2 { try await Task.sleep(for: .milliseconds(2)) }
        let count = await probe.wakes
        XCTAssertEqual(count, 2)
        await engine.stop()
    }

    func testOrdinarySpeechIsNotAHardCutAndNoPendingStateLeaks() async throws {
        await start()
        await feed(0.06, 50)
        await feed(0, 20)
        let complete = try await settled()
        XCTAssertFalse(complete.hasPendingSpeech)
        XCTAssertFalse(complete.endsMidSpeech)
        await feed(0.03, 8)
        let active = await snap()
        XCTAssertTrue(active.hasPendingSpeech)
        await engine.updateSpeakingState(isSpeaking: true, at: clock.now)
        let gated = await snap()
        XCTAssertFalse(gated.hasPendingSpeech)
        await engine.invalidateAndClear()
        let revoked = await snap()
        XCTAssertEqual(revoked, .empty)
    }

    func testSpikeAndRejectedSuffixCannotRearmAnAcknowledgedVersion() async throws {
        await start()
        await feed(0.06, 200)
        let prefix = try await settled()
        await engine.acknowledgeCaption(version: prefix.version)
        await probe.setHold(false, drop: true)
        await feed(0.06, 1)
        let spike = await snap()
        XCTAssertFalse(spike.hasPendingSpeech)
        await feed(0.06, 40)
        await feed(0, 20)
        let end = try await settled()
        XCTAssertFalse(end.hasNewCaption)
        XCTAssertFalse(end.hasPendingSpeech)
        for _ in 0..<100 where await probe.wakes < 1 { try await Task.sleep(for: .milliseconds(2)) }
        let count = await probe.wakes
        XCTAssertEqual(count, 1)
        await engine.stop()
    }

    func testScopeSwitchDiscardsRecognitionAndStrongCutHint() async throws {
        await start()
        await feed(0.06, 200)
        let prefix = try await settled()
        XCTAssertTrue(prefix.endsMidSpeech)
        await probe.setHold(true)
        await feed(0.04, 40)
        await feed(0, 20)
        let decoding = await snap()
        XCTAssertTrue(decoding.hasPendingSpeech)
        await engine.updateScope(enabled: true, screenMode: .L3, category: .video, app: app, excludedBundleIds: [],
                                 generation: 2, windowTitleHash: 7, now: clock.now)
        await probe.setHold(false)
        let after = await snap(2)
        XCTAssertFalse(after.hasPendingSpeech)
        XCTAssertFalse(after.endsMidSpeech)
        XCTAssertTrue(after.entries.isEmpty)
        XCTAssertFalse(after.hasNewCaption)
        await engine.stop()
    }

    func testBeforeFirstCaptionDistinguishesShortOnsetFromSustainedSpeech() async throws {
        await start()
        await feed(0.05, 4)
        let short = await snap()
        XCTAssertTrue(short.hasPendingSpeech)
        XCTAssertFalse(short.hasSustainedSpeech)
        await feed(0.05, 7)
        let sustained = await snap()
        XCTAssertTrue(sustained.entries.isEmpty)
        XCTAssertTrue(sustained.hasSustainedSpeech)
        let foreign = await snap(2)
        XCTAssertFalse(foreign.hasSustainedSpeech)
        await probe.setHold(true)
        await feed(0.05, 20)
        await feed(0, 20)
        let decoding = await snap()
        XCTAssertTrue(decoding.hasSustainedSpeech)
        XCTAssertTrue(decoding.entries.isEmpty)
        await probe.setHold(false)
        let complete = try await settled()
        XCTAssertFalse(complete.hasSustainedSpeech)
        XCTAssertEqual(complete.entries.count, 1)
        await engine.stop()
    }

    func testTailNearDynamicObservationLimitStaysProtectedUntilRecognitionEnds() async throws {
        await start()
        await feed(0.04, 50)
        await feed(0, 2)
        let shortGap = await snap()
        XCTAssertFalse(shortGap.hasClosingSpeech)
        await feed(0, 1)
        let atThreshold = await snap()
        XCTAssertTrue(atThreshold.hasClosingSpeech)
        await feed(0.06, 3)
        let resumed = await snap()
        XCTAssertFalse(resumed.hasClosingSpeech)
        await probe.setHold(true)
        await feed(0, 20)
        let decoding = await snap()
        XCTAssertTrue(decoding.hasClosingSpeech)
        let foreign = await snap(2)
        XCTAssertFalse(foreign.hasClosingSpeech)
        await probe.setHold(false)
        let final = try await settled()
        XCTAssertFalse(final.hasClosingSpeech)
        XCTAssertEqual(final.entries.count, 1)
        await engine.stop()
    }
}
