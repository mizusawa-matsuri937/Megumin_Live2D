import CoreAudio
import Foundation
import XCTest
@testable import MeguminDesktopPet

/// No test here opens a tap or launches an application.
final class ChromeProcessAudioTests: XCTestCase {
    private let browser = ChromeProcessIdentity(
        pid: 30, parent: 1, started: 900, path: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    private func helper(
        _ name: String = "Google Chrome Helper", parent: pid_t = 30,
        started: UInt64 = 910, folder: String = "Google Chrome"
    ) -> ChromeProcessIdentity {
        let base = "/Applications/\(folder).app/Contents/Frameworks/Google Chrome Framework.framework"
        return .init(pid: 40, parent: parent, started: started,
                     path: "\(base)/Versions/145.0.1/Helpers/\(name).app/Contents/MacOS/\(name)")
    }

    func testOnlyEmbeddedDirectHelperMatchesBrowserInstance() {
        XCTAssertTrue(helper().isHelper(of: browser))
        XCTAssertTrue(helper("Google Chrome Helper (Aperitif)").isHelper(of: browser))
        XCTAssertFalse(helper("Google Chrome Helper (GPU)").isHelper(of: browser))
        XCTAssertFalse(helper("Google Chrome Helper (Renderer)").isHelper(of: browser))
        XCTAssertFalse(helper(parent: 31).isHelper(of: browser))
        XCTAssertFalse(helper(started: 800).isHelper(of: browser))
        XCTAssertFalse(helper(folder: "Other").isHelper(of: browser))
    }

    func testOnlyPrivateSpecificUnmutedProcessCanBeConfigured() throws {
        guard #available(macOS 14.2, *) else { throw XCTSkip("Needs process tap description API") }
        XCTAssertThrowsError(try ChromeOutputTap.description(for: AudioObjectID(kAudioObjectUnknown)))
        XCTAssertThrowsError(try ChromeOutputTap.description(for: AudioObjectID(kAudioObjectSystemObject)))
        let desc = try ChromeOutputTap.description(for: 73)
        XCTAssertEqual(desc.processes, [73])
        XCTAssertTrue(desc.isPrivate)
        XCTAssertFalse(desc.isExclusive)
        XCTAssertEqual(desc.muteBehavior, .unmuted)
        if #available(macOS 26, *) {
            XCTAssertTrue(desc.bundleIDs.isEmpty)
            XCTAssertFalse(desc.isProcessRestoreEnabled)
        }
        let spec = ChromeOutputTap.composition(desc.uuid)
        XCTAssertEqual(spec[kAudioAggregateDeviceIsPrivateKey] as? Bool, true)
        XCTAssertNil(spec[kAudioAggregateDeviceSubDeviceListKey])
        let items = try XCTUnwrap(spec[kAudioAggregateDeviceTapListKey] as? [[String: String]])
        XCTAssertEqual(items, [[kAudioSubTapUIDKey: desc.uuid.uuidString]])
    }

    func testNoDirectTargetWhenParentIsAbsentOrWrongApp() {
        for bid in ["com.google.Chrome", "org.chromium.Chromium", "com.google.Chrome.helper"] {
            let target = VideoAudioCaptureTarget(bundleId: bid, appName: "Fixture", windowTitleHash: 4,
                generation: 1, processID: nil, windowID: 2, displayID: 1)
            XCTAssertThrowsError(try ChromeProcessAudio(target: target))
        }
    }

    func testOnlyExpectedMonoFloatDataIsDrainedOnce() {
        let queue = ChromeAudioBuffer(sampleRate: 16_000)
        var data = [Float](repeating: 0.04, count: 320)
        data.withUnsafeMutableBytes { bytes in
            var buf = AudioBuffer(mNumberChannels: 2, mDataByteSize: UInt32(bytes.count), mData: bytes.baseAddress)
            queue.append(buf)
            XCTAssertNil(queue.drain())
            buf.mNumberChannels = 1
            queue.append(buf)
        }
        let batch = queue.drain()
        XCTAssertEqual(batch?.0, data)
        XCTAssertEqual(batch?.1, 16_000)
        XCTAssertNil(queue.drain())
    }

    func testOverflowPauseAndDrainEraseCallbackStorage() {
        let queue = ChromeAudioBuffer(sampleRate: 16_000)
        var data = [Float](repeating: 0.05, count: 2000)
        func append() {
            data.withUnsafeMutableBytes { bytes in
                queue.append(.init(mNumberChannels: 1, mDataByteSize: UInt32(bytes.count), mData: bytes.baseAddress))
            }
        }
        func checkCleared() throws {
            let field = Mirror(reflecting: queue).children.first { $0.label == "data" }
            let samples = try XCTUnwrap(field?.value as? [Float])
            XCTAssertFalse(samples.contains { $0 != 0 })
            XCTAssertNil(queue.drain())
        }
        append()
        append()
        XCTAssertNoThrow(try checkCleared())
        append()
        queue.clear()
        XCTAssertNoThrow(try checkCleared())
        append()
        XCTAssertEqual(queue.drain()?.0, data)
        XCTAssertNoThrow(try checkCleared())
    }
}

private actor ChromeWaitProbe: VideoAudioCaptureProviderProtocol, VideoASRClientProtocol {
    private(set) var starts = 0
    private(set) var stops = 0
    private var waiting = true
    func setWaiting(_ value: Bool) { waiting = value }
    func isWaitingForPlayback(target: VideoAudioCaptureTarget) async -> Bool { waiting }
    func startCapture(targetBundleId: String?, excludedBundleIds: Set<String>,
                      onSamples: @escaping VideoAudioChunkHandler) async throws { starts += 1 }
    func stopCapture() async { stops += 1 }
    func transcribe(pcm16Data: Data, sampleRate: Int, language: String) async throws -> VideoASRTranscriptionResult {
        .init(text: "fixture", speech: true)
    }
}

final class ChromePlaybackWaitTests: XCTestCase, @unchecked Sendable {
    func testLongAuthorizedPauseDoesNotConsumeStreamRetries() async throws {
        let clock = MockClock()
        let probe = ChromeWaitProbe()
        let engine = VideoAudioCaptionEngine(captureProvider: probe, asrClient: probe, clock: clock)
        let browser = FrontmostAppInfo(bundleId: "com.google.Chrome", appName: "Chrome", windowTitle: "Fixture",
                                       category: "video", isFullscreen: false)
        func tick(_ enabled: Bool = true) async {
            await engine.updateScope(enabled: enabled, screenMode: .L3, category: .video, app: browser,
                                     excludedBundleIds: [], generation: 1, windowTitleHash: 9, now: clock.now)
        }
        await tick()
        for _ in 0..<8 {
            clock.advance(by: 6.5)
            await tick()
        }
        let attempts = await probe.starts
        let active = await engine.isCaptureRunning
        XCTAssertEqual(attempts, 1)
        XCTAssertTrue(active)
        let empty = await engine.bufferedPCMSampleCount
        XCTAssertEqual(empty, 0)
        await probe.setWaiting(false)
        await engine.ingestPCM(samples: Array(repeating: 0.05, count: 16_000), sampleRate: 16_000, at: clock.now)
        await engine.ingestPCM(samples: Array(repeating: 0, count: 6_400), sampleRate: 16_000, at: clock.now)
        for _ in 0..<100 where await engine.hasInFlightASR { try await Task.sleep(for: .milliseconds(2)) }
        let captions = await engine.captionCount
        XCTAssertEqual(captions, 1)
        clock.advance(by: 6.5)
        await tick()
        let stalled = await engine.isCaptureRunning
        XCTAssertFalse(stalled)
        let failures = await probe.stops
        XCTAssertEqual(failures, 1)
        await tick(false)
        let cleared = await engine.captionCount
        XCTAssertEqual(cleared, 0)
    }
}
