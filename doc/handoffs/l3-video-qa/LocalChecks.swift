import Foundation
import AppKit
import XCTest
@testable import MeguminDesktopPet

private struct SyntheticSource: VideoAudioCaptureProviderProtocol {
    func startCapture(targetBundleId: String?, excludedBundleIds: Set<String>, onSamples: @escaping VideoAudioChunkHandler) async throws {}
    func stopCapture() async {}
}

final class LocalChecks: XCTestCase, @unchecked Sendable {
    let env = ProcessInfo.processInfo.environment
    var config: PetRuntimeConfig {
        .init(studioPort:Int(env["QA_STUDIO"]!)!, repoRoot:URL(fileURLWithPath:"/tmp"),
              userDefaultsSuiteName:"l3.qa." + UUID().uuidString, videoASRPort:Int(env["QA_ASR"]!)!)
    }

    func testSamples() async throws {
        let client = LocalVideoASRClient(baseURL:config.videoASRBaseURL, studioBaseURL:config.studioBaseURL)
        let engine = VideoAudioCaptionEngine(captureProvider:SyntheticSource(), asrClient:client)
        let app = FrontmostAppInfo(bundleId:"com.colliderli.iina", appName:"IINA", windowTitle:"local", category:"video", isFullscreen:false)
        let cases: [(Int,Float,Bool,[String])] = [(1,1,true,["石桥"]),(2,1,true,["七点","蓝色","雨伞"]),(2,0.055,true,["七点","蓝色","雨伞"]),(3,1,true,["别去"]),(4,1,true,["本集完全"]),(1,1,false,["石桥"]),(5,1,true,["雨伞"]),(1,0,true,[])]
        for (idx,c) in cases.enumerated() {
            let (n,gain,pad,keywords) = c
            let bytes = try Data(contentsOf: URL(fileURLWithPath:env["QA_MEDIA"]! + "/line\(n).pcm"))
            var pcm = bytes.withUnsafeBytes { $0.bindMemory(to:Int16.self).map { Float($0) / 32768 * gain } }
            if pad { pcm += [Float](repeating:0,count:16000) }
            let generation = UInt64(idx+1)
            await engine.updateScope(enabled:true, screenMode:.L3, category:.video, app:app, excludedBundleIds:[], generation:generation, windowTitleHash:1, now:Date())
            for offset in stride(from:0,to:pcm.count,by:320) {
                await engine.ingestPCM(samples:Array(pcm[offset..<min(offset+320,pcm.count)]),sampleRate:16000,at:Date())
                if n == 5 && offset % 16000 == 0 { try await Task.sleep(for:.milliseconds(100)) }
            }
            try await Task.sleep(for:.milliseconds(pad ? 100 : 680))
            for _ in 0..<150 {
                if !(await engine.hasInFlightASR) { break }
                try await Task.sleep(for:.milliseconds(45))
            }
            let snap = await engine.consumeSnapshot(forGeneration:generation,bundleId:app.bundleId,appName:app.appName,titleHash:1,now:Date())
            let value = snap.entries.map(\.text).joined().replacingOccurrences(of:"7点",with:"七点").replacingOccurrences(of:"7:00",with:"七点").replacingOccurrences(of:"7：00",with:"七点")
            let matches = keywords.map { value.contains($0) }
            print("CONTROL sample=\(idx+1) entries=\(snap.entries.count) keywords=\(matches)")
            XCTAssertTrue(matches.allSatisfy { $0 } && (keywords.isEmpty == value.isEmpty), "sample \(idx+1)")
            await engine.invalidateAndClear()
        }
        await engine.stop()
    }

}
