import Foundation
import XCTest
@testable import MeguminDesktopPet

/// Never starts a real capture or retains the submitted PCM.
private actor SegmentLengths: VideoAudioCaptureProviderProtocol, VideoASRClientProtocol {
    private(set) var frames: [Int] = []
    private(set) var markerSamples = 0

    func startCapture(
        targetBundleId: String?, excludedBundleIds: Set<String>, onSamples: @escaping VideoAudioChunkHandler
    ) async throws {}

    func stopCapture() async {}

    func transcribe(
        pcm16Data: Data, sampleRate: Int, language: String
    ) async throws -> VideoASRTranscriptionResult {
        frames.append(pcm16Data.count / 2)
        markerSamples += pcm16Data.withUnsafeBytes { raw in
            raw.bindMemory(to: Int16.self).filter { abs(Int($0)) > 5_000 }.count
        }
        return .init(text: "", speech: false)
    }
}

final class SpeechLatencyTests: XCTestCase, @unchecked Sendable {
    private let clock = MockClock()
    private let probe = SegmentLengths()
    private lazy var engine = VideoAudioCaptionEngine(captureProvider: probe, asrClient: probe, clock: clock)

    private func start() async {
        let app = FrontmostAppInfo(
            bundleId: "com.colliderli.iina", appName: "IINA", windowTitle: "Fixture",
            category: "video", isFullscreen: false
        )
        await engine.updateScope(
            enabled: true, screenMode: .L3, category: .video, app: app, excludedBundleIds: [],
            generation: 1, windowTitleHash: nil, now: clock.now
        )
    }

    private func feed(_ amplitude: Float, packets: Int) async {
        let block = [Float](repeating: amplitude, count: 320)
        for _ in 0..<packets {
            await engine.ingestPCM(samples: block, sampleRate: 16_000, at: clock.now)
            clock.advance(by: 0.02)
        }
    }

    private func lengths() async throws -> [Int] {
        for _ in 0..<100 where await engine.hasInFlightASR {
            try await Task.sleep(for: .milliseconds(2))
        }
        return await probe.frames
    }

    func testStableRoomToneAfterLongLineUsesNormalSilenceDeadline() async throws {
        await start()
        await feed(0.05, packets: 155)
        await feed(0.006, packets: 20)
        let sizes = try await lengths()
        XCTAssertEqual(sizes.count, 1)
        XCTAssertEqual(sizes.first, 56_000)
        await feed(0, packets: 30)
        let afterSilence = try await lengths()
        XCTAssertEqual(afterSilence, sizes)
        await engine.stop()
    }

    func testSteadyBackgroundDoesNotHoldTheLineUntilHardLimit() async throws {
        await start()
        await feed(0.05, packets: 50)
        await feed(0.006, packets: 20)
        let sizes = try await lengths()
        XCTAssertEqual(sizes.count, 1)
        XCTAssertLessThanOrEqual(try XCTUnwrap(sizes.first), 22_400)
        await engine.stop()
    }

    func testWeakMidSentencePauseDoesNotSplitTheFact() async throws {
        await start()
        await feed(0.007, packets: 77)
        await feed(0, packets: 18)
        let atPause = try await lengths()
        XCTAssertTrue(atPause.isEmpty)
        await feed(0.007, packets: 80)
        await feed(0, packets: 22)
        let sizes = try await lengths()
        XCTAssertEqual(sizes.count, 1)
        XCTAssertGreaterThanOrEqual(try XCTUnwrap(sizes.first), 56_000)
        await engine.stop()
    }

    func testContinuationRetainsOverlapAndEndsOnSteadyRoomTone() async throws {
        await start()
        await feed(0.045, packets: 200)
        let first = try await lengths()
        XCTAssertEqual(first, [64_000])
        await feed(0.045, packets: 60)
        await feed(0.006, packets: 20)
        let sizes = try await lengths()
        XCTAssertEqual(sizes.count, 2)
        let last = try XCTUnwrap(sizes.last)
        // 200 ms overlap + 1.2 s voiced + 400 ms room tone
        XCTAssertEqual(last, 28_800)
        await engine.stop()
    }

    func testOrdinaryPauseKeepsShortSuffixInOneSegment() async throws {
        var totalMarkers = 0
        for floor: Float in [0, 0.006] {
            for packets in [6, 8, 11, 14] {
                await start()
                let previous = try await lengths()
                await feed(0.075, packets: 154)
                await feed(floor, packets: 16)
                let duringPause = try await lengths()
                XCTAssertEqual(duringPause, previous, "Do not spend a credit on the prefix")
                await feed(0.20, packets: packets)
                await feed(0, packets: 50)
                let complete = try await lengths()
                XCTAssertEqual(complete.count, previous.count + 1)
                totalMarkers += packets * 320
                let received = await probe.markerSamples
                XCTAssertEqual(received, totalMarkers, "All suffix frames must be submitted exactly once")
                await engine.stop()
            }
        }
    }

    func testInterruptedTailDoesNotRestartTheFullSilenceWait() async throws {
        await start()
        await feed(0.05, packets: 50)
        await feed(0, packets: 15)
        let before = try await lengths()
        XCTAssertTrue(before.isEmpty)
        try await Task.sleep(for: .milliseconds(290))
        let after = try await lengths()
        XCTAssertEqual(after, [20_800])
        await engine.stop()
    }

    func testNoiseDipsAndRevocationCannotPublishStaleTail() async throws {
        await start()
        await feed(0.045, packets: 55)
        for _ in 0..<4 {
            await feed(0.005, packets: 9)
            await feed(0.04, packets: 3)
        }
        await feed(0, packets: 13)
        await engine.updateSpeakingState(isSpeaking: true, at: clock.now)
        try await Task.sleep(for: .milliseconds(320))
        let after = try await lengths()
        XCTAssertTrue(after.isEmpty)
        await engine.stop()
    }
}
