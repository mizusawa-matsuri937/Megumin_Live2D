import Foundation
import XCTest
@testable import MeguminDesktopPet

final class LongBudget: XCTestCase, @unchecked Sendable {
    func testLongBudget() async throws {
        let trigger = "/api/proactive/trigger"
        for motion in [false,true] {
            let clock = MockClock(), http = PerceptionHTTPClient(), capture = MockScreenCaptureProvider()
            let context = MockFrontmostContextProvider(app:.init(bundleId:"com.colliderli.iina",appName:"IINA",windowTitle:"L3Fixture",category:"video",isFullscreen:false))
            let engine = ScreenPerceptionEngine(config:makeTestConfig(),httpClient:http,contextProvider:context,
                captureProvider:capture,ocrProvider:MockOCRProvider(result:.empty),clock:clock,initialMode:.L3)
            http.setHandler(forPath:trigger){_ in (200, Data(#"{"ok":true,"accepted":false,"outcome":"observed","skip_reason":"observed"}"#.utf8))}
            await engine.setL3ModelProfile("openai_terra")
            await engine.setL3Budget(.responsive)
            let start=clock.now
            while clock.now.timeIntervalSince(start) < 2700 {
                if motion { capture.setImage(makeSolidImage(width:128,height:72,gray:capture.captureCalls % 2 == 0 ? 24 : 225)) }
                _ = await engine.runSampleTick()
                clock.advance(by: await engine.l3SampleInterval)
            }
            let requests = try http.requests(forPath:trigger).map { try decodeJSONDict($0.bodyData) }
            let offsets = try requests.map { try XCTUnwrap($0["captured_at"] as? Double) - start.timeIntervalSince1970 }
            var credit=2.0, last=0.0
            for offset in offsets {
                credit = min(2,credit+(offset-last)/10) - 1
                XCTAssertGreaterThanOrEqual(credit,-1e-6)
                last=offset
            }
            XCTAssertTrue(motion ? (270...272).contains(requests.count) : requests.count==1)
            XCTAssertFalse(requests.contains { $0["audio_captions"] != nil })
            print("LONG seconds=2700 motion=\(motion) samples=\(capture.captureCalls) requests=\(requests.count)")
            await engine.stop()
        }
    }
}
