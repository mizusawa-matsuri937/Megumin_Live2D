import Foundation
import XCTest
@testable import MeguminDesktopPet

final class ScaffoldSmokeTests: XCTestCase {
    func testRuntimeConfigDefaultsAndOverrides() throws {
        let tmp = FileManager.default.temporaryDirectory
            .appendingPathComponent("megumin-cfg-\(UUID().uuidString)", isDirectory: true)
        let nested = tmp.appendingPathComponent("Megumin_Desktop_Pet/build/MeguminDesktopPet.app", isDirectory: true)
        let startScript = tmp.appendingPathComponent("Megumin_Live2D_Studio/start.sh")
        try FileManager.default.createDirectory(at: nested, withIntermediateDirectories: true)
        try FileManager.default.createDirectory(at: startScript.deletingLastPathComponent(), withIntermediateDirectories: true)
        try Data("#!/usr/bin/env bash\n".utf8).write(to: startScript)
        defer { try? FileManager.default.removeItem(at: tmp) }

        let defaults = PetRuntimeConfig.fromEnvironment([:], bundleURL: nested)
        XCTAssertEqual(defaults.studioPort, 8790)
        XCTAssertEqual(defaults.ttsPort, 18761)
        XCTAssertEqual(defaults.repoRoot.standardizedFileURL, tmp.standardizedFileURL)
        XCTAssertEqual(defaults.webClientId, "pet-main")
        XCTAssertEqual(defaults.sseClientId, "pet-main-native")
        XCTAssertEqual(defaults.sseClientKind, "studio")
        XCTAssertFalse(defaults.allowMultipleInstances)
        XCTAssertEqual(defaults.studioBaseURL.absoluteString, "http://127.0.0.1:8790")
        XCTAssertEqual(defaults.petPageURL.absoluteString, "http://127.0.0.1:8790/?mode=pet&client_id=pet-main")
        XCTAssertEqual(defaults.studioPageURL.absoluteString, "http://127.0.0.1:8790/")
        XCTAssertEqual(defaults.ttsBaseURL.absoluteString, "http://127.0.0.1:18761")
        XCTAssertEqual(
            defaults.sseStreamURL.absoluteString,
            "http://127.0.0.1:8790/api/events/stream?client_id=pet-main-native&client_kind=studio"
        )

        let customRoot = tmp.appendingPathComponent("explicit-root", isDirectory: true)
        let overridden = PetRuntimeConfig.fromEnvironment([
            "MEGUMIN_STUDIO_PORT": "8791",
            "MEGUMIN_TTS_PORT": "18762",
            "MEGUMIN_REPO_ROOT": customRoot.path,
            "MEGUMIN_ALLOW_MULTIPLE_INSTANCES": "true",
        ], bundleURL: nested)
        XCTAssertEqual(overridden.studioPort, 8791)
        XCTAssertEqual(overridden.ttsPort, 18762)
        XCTAssertEqual(overridden.repoRoot.standardizedFileURL, customRoot.standardizedFileURL)
        XCTAssertTrue(overridden.allowMultipleInstances)
    }

    func testCostumeCatalogAndSlotsMutex() {
        XCTAssertEqual(CostumeCatalog.allEleven.count, 11)
        XCTAssertEqual(CostumeItem.allEleven.count, 11)
        let expectedIds = [
            "standard", "school_outfit", "winter_outfit", "swimsuit", "bath",
            "pajamas", "cafe_worker", "evening_dress", "legendary_adventurer",
            "maid", "new_year_kimono",
        ]
        XCTAssertEqual(CostumeCatalog.allEleven.map(\.id), expectedIds)
        XCTAssertEqual(CostumeCatalog.allEleven.filter(\.supportsSlots).map(\.id), ["standard"])

        let initial = CostumeSlots()
        let withHat = initial.applying(slot: "headgear", target: "wizard_hat")
        XCTAssertEqual(withHat.headgear, "wizard_hat")
        let withEars = withHat.applying(slot: "headgear", target: "beast_ears")
        XCTAssertEqual(withEars.headgear, "beast_ears")
        let cleared = withEars.applying(slot: "headgear", target: "none")
        XCTAssertEqual(cleared.headgear, "none")

        let styled = cleared
            .applying(slot: "cape", target: "on")
            .applying(slot: "eyepatch", target: "on")
            .applying(slot: "headgear", target: "invalid_value")
        XCTAssertEqual(styled.cape, "on")
        XCTAssertEqual(styled.eyepatch, "on")
        XCTAssertEqual(styled.headgear, "none")
    }

    func testSharedContractsAndSSEEnvelope() throws {
        XCTAssertEqual(SSEEventType.allCases.count, 18)
        XCTAssertEqual(ModelProfile.allCases.map(\.rawValue), [
            "deepseek", "gemini_flash", "gemini_helium", "openai_luna", "openai_terra", "openai_chat"
        ])
        XCTAssertEqual(ModelProfile.geminiHelium.rawValue, "gemini_helium")
        XCTAssertEqual(ModelProfile.geminiHelium.displayName, "Gemini Helium")
        XCTAssertEqual(ModelProfile.geminiHelium.shortLabel, "Helium")
        XCTAssertEqual(ScreenAppCategory.allCases.count, 12)
        XCTAssertEqual(ProactiveEventType.allCases.count, 5)
        XCTAssertEqual(ScreenWatchMode.allCases.count, 5)
        XCTAssertNil(ScreenWatchMode.L0.pollIntervalSeconds)
        XCTAssertEqual(ScreenWatchMode.L1.pollIntervalSeconds, 45)
        XCTAssertEqual(ScreenWatchMode.L2.pollIntervalSeconds, 20)
        let fastest = try XCTUnwrap(ScreenWatchMode.L3.pollIntervalSeconds)
        XCTAssertGreaterThan(fastest, 0)
        XCTAssertLessThan(fastest, 1)
        XCTAssertEqual(ScreenWatchMode.L3.defaultCooldownSeconds, 0)
        XCTAssertEqual(ScreenWatchMode.L3.cooldownRangeSeconds, 0...0)
        XCTAssertEqual(ScreenWatchMode.L4.pollIntervalSeconds, 1.5)
        XCTAssertEqual(ScreenWatchMode.L4.displayName, "L4 · 超级模式（极速连拍）")
        XCTAssertEqual(ScreenWatchMode.L4.defaultCooldownSeconds, 0.0)
        XCTAssertEqual(ScreenWatchMode.L4.cooldownRangeSeconds, 0...0)
        XCTAssertTrue(ScreenWatchMode.L0.defaultCooldownSeconds.isInfinite)
        XCTAssertEqual(ScreenWatchMode.L1.cooldownRangeSeconds, 900...1200)
        XCTAssertFalse(ScreenWatchMode.L1.allowsAutoVisualUpload)
        XCTAssertTrue(ScreenWatchMode.L1.allowsOnDemandCapture)
        XCTAssertTrue(ScreenWatchMode.L2.allowsAutoVisualUpload)
        XCTAssertTrue(ScreenWatchMode.L4.allowsAutoVisualUpload)
        XCTAssertTrue(ScreenWatchMode.L4.allowsOnDemandCapture)

        // Flattened + nested realtime_hub frame with omitted max_long_edge
        let frameJSON = """
        {"request_id":"scr_123","reason":"user_query","seq":42,"type":"screen_capture_requested","ts":1700000000.5,"origin_client_id":"pet-main","payload":{"request_id":"scr_123","reason":"user_query","timeout_ms":3500}}
        """
        let env = try XCTUnwrap(SSEEnvelope.parse(eventName: "screen_capture_requested", eventId: "42", data: Data(frameJSON.utf8)))
        XCTAssertEqual(env.seq, 42)
        XCTAssertEqual(env.typedEvent, .screenCaptureRequested)
        XCTAssertEqual(env.originClientId, "pet-main")
        let scr = try XCTUnwrap(env.decodePayload(ScreenCaptureRequestedPayload.self))
        XCTAssertEqual(scr.requestId, "scr_123")
        XCTAssertEqual(scr.timeoutMs, 3500)
        XCTAssertNil(scr.maxLongEdge)

        // EventKit payload with nullable subfields
        let ekJSON = """
        {"bridge_req_id":"ek_1","target":"reminders","op":"create","title":"Buy snacks","eventkit_uid":null}
        """
        let ekEnv = try XCTUnwrap(SSEEnvelope.parse(eventName: "eventkit_action_requested", data: Data(ekJSON.utf8)))
        let ek = try XCTUnwrap(ekEnv.decodePayload(EventKitActionRequestedPayload.self))
        XCTAssertEqual(ek.bridgeReqId, "ek_1")
        XCTAssertNil(ek.eventkitUid)

        // ProactiveTriggerPayload always emits frontmost_category and supports optional self-contained metadata
        let trigger = ProactiveTriggerPayload(
            clientId: "pet-main",
            eventType: ProactiveEventType.visualChange.rawValue,
            screenMode: ScreenWatchMode.L3.rawValue,
            eventContext: "watching anime",
            attachmentId: nil,
            isFullscreen: true,
            voiceOverride: VoicePolicy.auto.rawValue,
            frontmostCategory: ScreenAppCategory.video.rawValue,
            modelProfile: ModelProfile.openAILuna.rawValue
        )
        let encoded = try JSONEncoder().encode(trigger)
        let dict = try XCTUnwrap(JSONSerialization.jsonObject(with: encoded) as? [String: Any])
        XCTAssertEqual(dict["frontmost_category"] as? String, "video")
        XCTAssertEqual(dict["model_profile"] as? String, "openai_luna")
        XCTAssertEqual(dict["is_fullscreen"] as? Bool, true)
        XCTAssertNil(dict["app_name"])
        XCTAssertNil(dict["reuse_last_vision"])

        let selfContained = ProactiveTriggerPayload(
            clientId: "pet-main",
            eventType: ProactiveEventType.visualChange.rawValue,
            screenMode: ScreenWatchMode.L4.rawValue,
            eventContext: "watching match",
            attachmentId: nil,
            isFullscreen: true,
            voiceOverride: VoicePolicy.allowVoice.rawValue,
            frontmostCategory: ScreenAppCategory.video.rawValue,
            appName: "IINA",
            bundleId: "com.colliderli.iina",
            windowTitle: "Match Live",
            reuseLastVision: true,
            frameDiffScore: 0.004
        )
        let encodedFull = try JSONEncoder().encode(selfContained)
        let fullDict = try XCTUnwrap(JSONSerialization.jsonObject(with: encodedFull) as? [String: Any])
        XCTAssertNil(fullDict["model_profile"])
        XCTAssertEqual(fullDict["app_name"] as? String, "IINA")
        XCTAssertEqual(fullDict["bundle_id"] as? String, "com.colliderli.iina")
        XCTAssertEqual(fullDict["window_title"] as? String, "Match Live")
        XCTAssertEqual(fullDict["reuse_last_vision"] as? Bool, true)
        XCTAssertEqual(fullDict["frame_diff_score"] as? Double ?? -1, 0.004, accuracy: 1e-6)
        let decodedFull = try JSONDecoder().decode(ProactiveTriggerPayload.self, from: encodedFull)
        XCTAssertEqual(decodedFull, selfContained)

        // Merged L3 inline_frame + inline OCR optional fields roundtrip cleanly while staying nil by default
        let mergedL3 = ProactiveTriggerPayload(
            clientId: "pet-main",
            capturedAt: 1700000001.5,
            eventType: ProactiveEventType.visualChange.rawValue,
            screenMode: ScreenWatchMode.L3.rawValue,
            eventContext: "IINA 的近期画面",
            attachmentId: nil,
            isFullscreen: false,
            voiceOverride: VoicePolicy.auto.rawValue,
            frontmostCategory: ScreenAppCategory.video.rawValue,
            appName: "IINA",
            bundleId: "com.colliderli.iina",
            windowTitle: "Konosuba EP01",
            reuseLastVision: false,
            frameDiffScore: 0.22,
            modelProfile: ModelProfile.geminiFlash.rawValue,
            inlineFrame: InlineScreenFramePayload(
                clientId: "pet-main",
                source: "screen_auto",
                mimeType: "image/jpeg",
                dataB64: "/9j/4AAQ",
                width: 896,
                height: 504,
                precedingFrames: [InlinePriorScreenFrame(secondsAgo: 1.5, dataB64: "/9j/4AAQ")]
            ),
            ocrText: "吾名惠惠",
            ocrCharCount: 4,
            ocrCharDensity: 0.35
        )
        let encodedMerged = try JSONEncoder().encode(mergedL3)
        let mergedDict = try XCTUnwrap(JSONSerialization.jsonObject(with: encodedMerged) as? [String: Any])
        XCTAssertEqual(mergedDict["ocr_text"] as? String, "吾名惠惠")
        XCTAssertEqual(mergedDict["ocr_char_count"] as? Int, 4)
        XCTAssertEqual(mergedDict["ocr_char_density"] as? Double ?? -1, 0.35, accuracy: 1e-6)
        let inlineDict = try XCTUnwrap(mergedDict["inline_frame"] as? [String: Any])
        XCTAssertEqual(inlineDict["width"] as? Int, 896)
        XCTAssertEqual((inlineDict["preceding_frames"] as? [[String: Any]])?.count, 1)
        let decodedMerged = try JSONDecoder().decode(ProactiveTriggerPayload.self, from: encodedMerged)
        XCTAssertEqual(decodedMerged, mergedL3)

        // PetBusyState quiet window (including L4 quietSeconds = 0.0 bypass while keeping strict active blocks)
        let t0 = Date(timeIntervalSince1970: 1000)
        let idle = PetBusyState(lastInteractionEndedAt: t0)
        XCTAssertTrue(idle.isBusy(now: t0.addingTimeInterval(11.9)))
        XCTAssertFalse(idle.isBusy(now: t0.addingTimeInterval(12.0)))
        XCTAssertFalse(idle.isBusy(now: t0.addingTimeInterval(0.1), quietSeconds: 0.0))
        XCTAssertTrue(PetBusyState(isUserTyping: true).isBusy(now: t0.addingTimeInterval(100), quietSeconds: 0.0))
        XCTAssertTrue(PetBusyState(isSpeaking: true).isBusy(now: t0.addingTimeInterval(100), quietSeconds: 0.0))
        XCTAssertTrue(PetBusyState(isStreamingTurn: true).isBusy(now: t0.addingTimeInterval(100), quietSeconds: 0.0))
        XCTAssertTrue(PetBusyState(hasPendingL2Confirm: true).isBusy(now: t0.addingTimeInterval(100), quietSeconds: 0.0))

        // PetBusyState 45.0s speakingStartedAt watchdog
        XCTAssertEqual(PetBusyState.maxSpeakingDurationSeconds, 45.0)
        let timedSpeaking = PetBusyState(isSpeaking: true, speakingStartedAt: t0)
        XCTAssertTrue(timedSpeaking.isSpeakingEffectively(now: t0.addingTimeInterval(44.9)))
        XCTAssertTrue(timedSpeaking.isBusy(now: t0.addingTimeInterval(44.9), quietSeconds: 0.0))
        XCTAssertFalse(timedSpeaking.isSpeakingEffectively(now: t0.addingTimeInterval(45.0)))
        XCTAssertFalse(timedSpeaking.isBusy(now: t0.addingTimeInterval(45.0), quietSeconds: 0.0))

        // ScreenPerceptionPayload capture_degraded / permission_denied + backward-compatible decode
        let diag = ScreenCaptureDiagnosticSnapshot(captureDegraded: true, permissionDenied: true)
        let diagData = try JSONEncoder().encode(diag)
        let diagDict = try XCTUnwrap(JSONSerialization.jsonObject(with: diagData) as? [String: Any])
        XCTAssertEqual(diagDict["capture_degraded"] as? Bool, true)
        XCTAssertEqual(diagDict["permission_denied"] as? Bool, true)

        let perceptionPayload = ScreenPerceptionPayload(
            clientId: "pet-main",
            capturedAt: 1000,
            screenMode: "L4",
            frontmostApp: FrontmostAppInfo(bundleId: "com.apple.Safari", appName: "Safari", windowTitle: "Home", category: "browser", isFullscreen: false),
            frameDiffScore: 0.25,
            ocrText: "",
            ocrCharCount: 0,
            ocrCharDensity: 0.0,
            captureDegraded: true,
            permissionDenied: true
        )
        let pDict = try XCTUnwrap(JSONSerialization.jsonObject(with: try JSONEncoder().encode(perceptionPayload)) as? [String: Any])
        XCTAssertEqual(pDict["capture_degraded"] as? Bool, true)
        XCTAssertEqual(pDict["permission_denied"] as? Bool, true)

        let legacyPerceptionJSON = Data(#"{"client_id":"pet-main","captured_at":1000,"screen_mode":"L2","frontmost_app":{"bundle_id":"com.apple.Safari","app_name":"Safari","window_title":"","category":"browser","is_fullscreen":false},"frame_diff_score":0.0,"ocr_text":"","ocr_char_count":0,"ocr_char_density":0.0}"#.utf8)
        let decodedLegacy = try JSONDecoder().decode(ScreenPerceptionPayload.self, from: legacyPerceptionJSON)
        XCTAssertFalse(decodedLegacy.captureDegraded)
        XCTAssertFalse(decodedLegacy.permissionDenied)
        XCTAssertEqual(
            PetConstants.screenCaptureSettingsURLString,
            "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"
        )

        // Loopback session disables system proxies
        let session = PetLoopbackHTTP.makeSession(timeout: 2.0)
        defer { session.invalidateAndCancel() }
        XCTAssertNotNil(session.configuration.connectionProxyDictionary)
        XCTAssertTrue(session.configuration.connectionProxyDictionary?.isEmpty == true)
    }

    func testSingleInstanceGuardSameAndDifferentPorts() throws {
        let tmp = FileManager.default.temporaryDirectory
            .appendingPathComponent("megumin-lock-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: tmp, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: tmp) }

        let g1 = SingleInstanceGuard(port: 8790, directory: tmp)
        let g2 = SingleInstanceGuard(port: 8790, directory: tmp)
        let gOther = SingleInstanceGuard(port: 8791, directory: tmp)
        defer {
            g1.release()
            g2.release()
            gOther.release()
        }

        XCTAssertTrue(g1.tryAcquire())
        XCTAssertTrue(g1.tryAcquire()) // idempotent on owner
        XCTAssertFalse(g2.tryAcquire())
        XCTAssertTrue(gOther.tryAcquire())

        g1.release()
        XCTAssertFalse(g1.isHeld)
        XCTAssertTrue(g2.tryAcquire())
    }

    func testSecretRedactorSmoke() {
        let skToken = "sk-proj-" + "SyntheticKey0123456789AbCd"
        let aizaToken = "AIza" + "SyDummyFakeKey0123456789_abcd"
        let bearerToken = "eyJhbGciOiJIUzI1NiJ9.dummyPayload12345"
        let ghpToken = "ghp_" + "0123456789abcdefABCDEF987654"
        let ghPat = "github_pat_" + "0123456789abcdefABCDEF_98765"
        let slackToken = "xoxb-" + "1234567890-abcdef123456"
        let pem = "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA " + "PRIVATE KEY-----"
        let hexSecret = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
        let b64Secret = "dGhpcyBpcyBhIHNlY3JldA/123+abc=="

        for sample in [
            "key=\(skToken)",
            "google \(aizaToken)",
            "Authorization: Bearer \(bearerToken)",
            "tok \(ghpToken)",
            "pat \(ghPat)",
            "slack \(slackToken)",
            pem,
            "DEEPSEEK_API_KEY=" + "fake_value_998877",
            "password=" + "MyS3cr3tPass!",
            "digest \(hexSecret)",
            "blob \(b64Secret)",
        ] {
            let redacted = SecretRedactor.redact(sample)
            XCTAssertTrue(SecretRedactor.containsSecret(sample), "Expected secret detection for: \(sample)")
            XCTAssertTrue(redacted.contains(SecretRedactor.placeholder), "Missing placeholder in: \(redacted)")
            XCTAssertEqual(SecretRedactor.redact(redacted), redacted, "Redaction must be idempotent: \(redacted)")
            XCTAssertFalse(SecretRedactor.containsSecret(redacted), "Redacted output must be clean: \(redacted)")
        }

        for benign in [
            "今天也在写 Swift 和 Python，惠惠准备释放爆裂魔法！",
            "RegionCaptureOverlayController",
            "Megumin_Live2D_Studio_Tests",
            "Sources/MeguminDesktopPet/ScreenPerceptionEngine.swift",
            "/Users/example/codex_project/Megumin_Live2D/README.md",
            "http://127.0.0.1:8790/api/status",
            "550e8400-e29b-41d4-a716-446655440000",
            "task-123456789012",
            "T10_00_AC00_PLAN_GATE_OK",
        ] {
            XCTAssertFalse(SecretRedactor.containsSecret(benign), "False positive on benign input: \(benign)")
            XCTAssertEqual(SecretRedactor.redact(benign), benign)
        }
    }

    func testTerminationCompletionLatchOneShotAndConcurrent() {
        let latch = TerminationCompletionLatch()
        XCTAssertFalse(latch.isCompleted)
        XCTAssertTrue(latch.tryComplete())
        XCTAssertTrue(latch.isCompleted)
        XCTAssertFalse(latch.tryComplete())

        final class WinnerCounter: @unchecked Sendable {
            private let lock = NSLock()
            private var count = 0
            func increment() {
                lock.lock()
                count += 1
                lock.unlock()
            }
            var value: Int {
                lock.lock()
                defer { lock.unlock() }
                return count
            }
        }

        let concurrent = TerminationCompletionLatch()
        let winners = WinnerCounter()
        let group = DispatchGroup()
        for _ in 0..<32 {
            group.enter()
            DispatchQueue.global(qos: .userInitiated).async {
                if concurrent.tryComplete() {
                    winners.increment()
                }
                group.leave()
            }
        }
        XCTAssertEqual(group.wait(timeout: .now() + 2.0), .success)
        XCTAssertTrue(concurrent.isCompleted)
        XCTAssertEqual(winners.value, 1)
    }
}
