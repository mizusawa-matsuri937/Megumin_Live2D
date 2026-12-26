import AppKit
import XCTest
import ScreenCaptureKit
@testable import MeguminDesktopPet

// The only source is a new test helper running one fixed, local movie.
// Never attach to a pre-existing app or a user-selected window.
private final class FixtureInput: NSObject, SCStreamOutput, VideoAudioCaptureProviderProtocol, @unchecked Sendable {
    private let lock = NSLock()
    let pid: Int32
    var stream: SCStream?
    var handler: VideoAudioChunkHandler?
    var peak: Float = 0
    init(pid:Int32) { self.pid=pid }
    func startCapture(targetBundleId:String?,excludedBundleIds:Set<String>,onSamples:@escaping VideoAudioChunkHandler) async throws {
        let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly:false)
        guard let source = content.applications.first(where: { $0.processID == pid && $0.bundleIdentifier == "local.qa.L3Fixture" }),
              let display = content.displays.first else { throw VideoASRError.serviceRejected }
        let filter = SCContentFilter(display:display,including:[source],exceptingWindows:[])
        let config = SCStreamConfiguration()
        config.capturesAudio=true
        config.excludesCurrentProcessAudio=true
        config.width=2
        config.height=2
        config.sampleRate=16000
        config.channelCount=1
        config.minimumFrameInterval=CMTime(value:1,timescale:1)
        let s = SCStream(filter:filter,configuration:config,delegate:nil)
        try s.addStreamOutput(self,type:.audio,sampleHandlerQueue:DispatchQueue(label:"test.fixture"))
        lock.withLock { self.handler=onSamples; self.stream=s }
        try await s.startCapture()
    }
    func stopCapture() async {
        let s=lock.withLock { let old=stream;handler=nil;stream=nil;return old }
        try? await s?.stopCapture()
    }
    func stream(_ stream:SCStream,didOutputSampleBuffer sampleBuffer:CMSampleBuffer,of type:SCStreamOutputType) {
        guard type == .audio, let result=SystemVideoAudioCaptureProvider.extractMonoFloatSamples(from:sampleBuffer) else {return}
        lock.withLock {
            peak=max(peak, result.samples.map { abs($0) }.max() ?? 0)
            handler?(result.samples,result.sampleRate,Date())
        }
    }
}

extension LocalChecks {
    @MainActor func testOwnMovie() async throws {
        guard CGPreflightScreenCaptureAccess(), NSRunningApplication.runningApplications(withBundleIdentifier:"local.qa.L3Fixture").isEmpty else {
            XCTFail("No permission or an existing helper"); return
        }
        let root=URL(fileURLWithPath:env["QA_MEDIA"]!)
        let proc=Process(), go=Pipe()
        proc.executableURL=root.deletingLastPathComponent().appendingPathComponent("Fixture.app/Contents/MacOS/Fixture")
        proc.arguments=[root.appendingPathComponent("L3Fixture.mp4").path]
        proc.standardInput=go
        try proc.run()
        defer { if proc.isRunning { proc.terminate() } }
        try await Task.sleep(for:.seconds(1))
        let input=FixtureInput(pid:proc.processIdentifier)
        let source=VideoAudioCaptionEngine(captureProvider:input,asrClient:LocalVideoASRClient(baseURL:config.videoASRBaseURL,studioBaseURL:config.studioBaseURL))
        // The player's identity at the system-audio layer is verified above. The scheduler
        // is exercised separately with the existing synthetic IINA context.
        let video=MockFrontmostContextProvider(app:.init(bundleId:"com.colliderli.iina",appName:"IINA",windowTitle:"L3Fixture 第1集",category:"video",isFullscreen:false))
        let capture=MockScreenCaptureProvider(image:makeSolidImage(width:896,height:504,gray:34))
        let engine=ScreenPerceptionEngine(config:config,contextProvider:video,captureProvider:capture,ocrProvider:MockOCRProvider(result:.empty),initialMode:.L3,videoAudioCaptionEngine:source)
        await engine.setL3ModelProfile("openai_terra")
        await engine.setL3VideoAudioCaptionEnabled(true)
        _ = await engine.runSampleTick()
        guard await source.isCaptureRunning,proc.isRunning else {
            await engine.stop(); XCTFail("No isolated system source"); return
        }
        try go.fileHandleForWriting.write(contentsOf:Data([1]))
        for _ in 0..<30 {
            try await Task.sleep(for:.milliseconds(450))
            guard proc.isRunning else { break }
            _ = await engine.runSampleTick()
            if L3Diagnostics.shared.lines(enabled:true).joined().contains("入模 1 句") { break }
        }
        let rows=L3Diagnostics.shared.lines(enabled:true)
        print("LOOP",rows)
        await engine.stop()
        print("SYSTEM_VOICE",input.peak>0.01)
        XCTAssertTrue(rows.joined().contains("入模 1 句"))
    }
}
