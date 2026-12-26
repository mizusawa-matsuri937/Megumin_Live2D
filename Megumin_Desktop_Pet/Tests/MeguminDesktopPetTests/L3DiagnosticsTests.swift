import AppKit
import XCTest
@testable import MeguminDesktopPet

final class L3DiagnosticsTests: XCTestCase {
    func testChromeSourceAndPermissionFailuresDoNotReportEarlierSuccess() {
        let state = L3Diagnostics()
        for (reason, label) in [("chrome_wait","等待 Chrome 输出声音"),
                                ("chrome_unavailable","未确认 Chrome 音源"),
                                ("chrome_permission","系统音频未获授权")] {
            state.capture("pcm")
            state.capture("transcribed")
            state.capture(reason)
            state.capture("no_frames")
            let detail = state.lines(enabled:true).joined()
            XCTAssertTrue(detail.contains(label))
            XCTAssertFalse(detail.contains("已转写"))
            XCTAssertFalse(detail.contains("秒前有样本"))
            state.capture("pcm")
            XCTAssertTrue(state.lines(enabled:true).joined().contains("正在采集"))
            state.capture("no_frames")
            XCTAssertTrue(state.lines(enabled:true).joined().contains("未收到样本"))
        }
    }

    func testLocalIdentityNeverEncodedAndScopeRoundTrips() throws {
        let app = FrontmostAppInfo(bundleId:"b", appName:"a", windowTitle:"v", category:"video",
                                   isFullscreen:false, localProcessID:20, localWindowID:30, localDisplayID:40)
        let encoded = try JSONEncoder().encode(app)
        XCTAssertEqual(try decodeJSONDict(encoded).count, 5)
        XCTAssertNil(try JSONDecoder().decode(FrontmostAppInfo.self, from: encoded).localProcessID)
        let payload = ProactiveTriggerPayload(clientId:"pet-main", eventType:"visual_change", screenMode:"L3",
                                             eventContext:"", isFullscreen:false, voiceOverride:"auto",
                                             frontmostCategory:"video", observationID: UUID().uuidString,
                                             audioScope:UUID().uuidString, captionVersion:3,
                                             permissionDenied:false, captureDegraded:false)
        let wire = try JSONEncoder().encode(payload)
        XCTAssertEqual(try JSONDecoder().decode(ProactiveTriggerPayload.self, from:wire), payload)
        XCTAssertEqual(try decodeJSONDict(wire)["caption_version"] as? Int, 3)
    }

    func testReasonsPrivacyAndOutOfOrderPlayback() {
        let state = L3Diagnostics()
        let id = UUID().uuidString
        let marker = "private-diagnostic-marker"
        func view() -> String { state.lines(enabled:true).joined() }
        XCTAssertTrue(state.lines(enabled:false).joined().contains("未启用"))
        XCTAssertTrue(view().contains("未收到样本"))
        state.capture("ineligible")
        XCTAssertTrue(view().contains("窗口不符"))
        state.capture("pcm")
        state.capture("filtered")
        XCTAssertTrue(view().contains("没有有效对白"))
        state.capture("loading")
        XCTAssertTrue(view().contains("加载中"))
        state.capture("asr_error")
        XCTAssertTrue(view().contains("转写服务异常"))
        state.capture("transcribed")
        state.scheduling("joining")
        XCTAssertTrue(view().contains("等待同段后续对白"))
        state.scheduling("budget")
        XCTAssertTrue(view().contains("等待额度"))
        state.begin(observationID:id, version:8, count:2)
        state.finish(observationID:id, response:["outcome":"observed","caption_count":1])
        XCTAssertTrue(view().contains("入模 1 句"))
        XCTAssertTrue(view().contains("模型选择静默"))
        for (voice, label) in [(false,"仅气泡"),(true,"无播音目标")] {
            state.begin(observationID:id, version:nil, count:0)
            state.finish(observationID:id, response:["outcome":"published","should_speak":voice])
            XCTAssertTrue(view().contains(label))
        }
        state.playback(observationID:id, state:"failed")
        XCTAssertTrue(view().contains("播放失败"))
        let second = UUID().uuidString
        state.begin(observationID:second, version:9, count:1)
        state.playback(observationID:second, state:"playing")
        state.finish(observationID:second, response:["outcome":"tail_timeout","first_segment_ms":421,
                                                      "error":marker,"should_speak":true])
        state.finish(observationID:id, response:["outcome":"cancelled"])
        state.playback(observationID:id, state:"ended")
        state.capture(marker)
        state.scheduling(marker)
        XCTAssertTrue(view().contains("首句后超时 · 播放中"))
        XCTAssertTrue(view().contains("首段 421 ms"))
        XCTAssertFalse(view().contains("起播 —"))
        XCTAssertFalse(view().contains(marker))
        XCTAssertFalse(view().contains(second))
    }
}
