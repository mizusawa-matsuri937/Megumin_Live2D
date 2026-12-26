import Foundation
import XCTest
@testable import MeguminDesktopPet

private struct RecordedSupervisorRequest: Sendable {
    let method: String
    let url: URL
    let bodyData: Data?
    let timeout: TimeInterval

    func jsonObject() -> [String: Any]? {
        guard let bodyData else { return nil }
        return (try? JSONSerialization.jsonObject(with: bodyData, options: [])) as? [String: Any]
    }
}

private enum MockSupervisorTransportError: Error, Sendable {
    case connectionRefused
}

private final class MockSupervisorHTTPClient: PetHTTPClientProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var getHandler: @Sendable (URL) throws -> (Int, Data)
    private var postHandler: @Sendable (URL, Data) throws -> (Int, Data)
    private var recorded: [RecordedSupervisorRequest] = []

    init(
        getHandler: @escaping @Sendable (URL) throws -> (Int, Data) = { _ in throw MockSupervisorTransportError.connectionRefused },
        postHandler: @escaping @Sendable (URL, Data) throws -> (Int, Data) = { _, _ in (200, Data("{}".utf8)) }
    ) {
        self.getHandler = getHandler
        self.postHandler = postHandler
    }

    func setGetHandler(_ handler: @escaping @Sendable (URL) throws -> (Int, Data)) {
        lock.lock()
        getHandler = handler
        lock.unlock()
    }

    func setPostHandler(_ handler: @escaping @Sendable (URL, Data) throws -> (Int, Data)) {
        lock.lock()
        postHandler = handler
        lock.unlock()
    }

    var requests: [RecordedSupervisorRequest] {
        lock.lock()
        defer { lock.unlock() }
        return recorded
    }

    func get(url: URL, timeout: TimeInterval) async throws -> (Int, Data) {
        let handler = lock.withLock {
            recorded.append(RecordedSupervisorRequest(method: "GET", url: url, bodyData: nil, timeout: timeout))
            return getHandler
        }
        return try handler(url)
    }

    func postJSON(url: URL, bodyData: Data, timeout: TimeInterval) async throws -> (Int, Data) {
        let handler = lock.withLock {
            recorded.append(RecordedSupervisorRequest(method: "POST", url: url, bodyData: bodyData, timeout: timeout))
            return postHandler
        }
        return try handler(url, bodyData)
    }
}

private final class MockManagedProcess: ManagedProcessProtocol, @unchecked Sendable {
    let pid: Int32
    private let lock = NSLock()
    private var running: Bool
    private let stubborn: Bool
    private var _terminateCount = 0
    private var _killCount = 0

    init(pid: Int32, isRunning: Bool = true, stubborn: Bool = false) {
        self.pid = pid
        self.running = isRunning
        self.stubborn = stubborn
    }

    var isRunning: Bool {
        lock.lock()
        defer { lock.unlock() }
        return running
    }

    var terminateCount: Int {
        lock.lock()
        defer { lock.unlock() }
        return _terminateCount
    }

    var killCount: Int {
        lock.lock()
        defer { lock.unlock() }
        return _killCount
    }

    func markExited() {
        lock.lock()
        running = false
        lock.unlock()
    }

    func terminate() {
        lock.lock()
        _terminateCount += 1
        if !stubborn {
            running = false
        }
        lock.unlock()
    }

    func kill() {
        lock.lock()
        _killCount += 1
        running = false
        lock.unlock()
    }
}

private struct RecordedLaunchCall: Sendable {
    let executableURL: URL
    let arguments: [String]
    let environment: [String: String]
    let currentDirectoryURL: URL?
    let logFileURL: URL?
}

private final class MockProcessLauncher: ProcessLauncherProtocol, @unchecked Sendable {
    private let lock = NSLock()
    private var calls: [RecordedLaunchCall] = []
    private let handler: @Sendable (RecordedLaunchCall) throws -> any ManagedProcessProtocol

    init(handler: @escaping @Sendable (RecordedLaunchCall) throws -> any ManagedProcessProtocol) {
        self.handler = handler
    }

    var launchCalls: [RecordedLaunchCall] {
        lock.lock()
        defer { lock.unlock() }
        return calls
    }

    func launch(
        executableURL: URL,
        arguments: [String],
        environment: [String: String],
        currentDirectoryURL: URL?,
        logFileURL: URL?
    ) throws -> any ManagedProcessProtocol {
        let call = RecordedLaunchCall(
            executableURL: executableURL,
            arguments: arguments,
            environment: environment,
            currentDirectoryURL: currentDirectoryURL,
            logFileURL: logFileURL
        )
        lock.lock()
        calls.append(call)
        lock.unlock()
        return try handler(call)
    }
}

private final class LockedBox<T: Sendable>: @unchecked Sendable {
    private let lock = NSLock()
    private var value: T

    init(_ value: T) {
        self.value = value
    }

    func get() -> T {
        lock.lock()
        defer { lock.unlock() }
        return value
    }

    func set(_ newValue: T) {
        lock.lock()
        value = newValue
        lock.unlock()
    }

    func mutate(_ fn: (inout T) -> Void) {
        lock.lock()
        fn(&value)
        lock.unlock()
    }
}

final class BackendSupervisorAndLeaseTests: XCTestCase {
    private let dummyRepoRoot = URL(fileURLWithPath: "/tmp/megumin-test-repo", isDirectory: true)

    private func makeConfig(studioPort: Int = 19790, ttsPort: Int = 19761) -> PetRuntimeConfig {
        PetRuntimeConfig(studioPort: studioPort, ttsPort: ttsPort, repoRoot: dummyRepoRoot)
    }

    func testPortEnvironmentOverrides() {
        let cfg = PetRuntimeConfig.fromEnvironment([
            "MEGUMIN_STUDIO_PORT": "18791",
            "MEGUMIN_TTS_PORT": "19762",
            "MEGUMIN_REPO_ROOT": dummyRepoRoot.path,
        ])
        XCTAssertEqual(cfg.studioPort, 18791)
        XCTAssertEqual(cfg.ttsPort, 19762)
        XCTAssertEqual(cfg.studioURL(path: "/api/status").absoluteString, "http://127.0.0.1:18791/api/status")
        XCTAssertEqual(cfg.ttsURL(path: "/health").absoluteString, "http://127.0.0.1:19762/health")
        XCTAssertEqual(
            cfg.sseStreamURL.absoluteString,
            "http://127.0.0.1:18791/api/events/stream?client_id=pet-main-native&client_kind=studio"
        )
        XCTAssertEqual(cfg.webClientId, "pet-main")
    }

    func testProbeStudioRequiresStudioOkField() async {
        let http = MockSupervisorHTTPClient()
        let launcher = MockProcessLauncher { _ in MockManagedProcess(pid: 999) }
        let supervisor = BackendSupervisor(config: makeConfig(), httpClient: http, processLauncher: launcher)

        // Rejects `{"ok": true}` without `studio == "ok"`
        http.setGetHandler { _ in (200, Data(#"{"ok":true}"#.utf8)) }
        let missingStudio = await supervisor.probeStudio()
        XCTAssertFalse(missingStudio.reachable)

        // Rejects wrong studio status string
        http.setGetHandler { _ in (200, Data(#"{"studio":"starting"}"#.utf8)) }
        let wrongStudio = await supervisor.probeStudio()
        XCTAssertFalse(wrongStudio.reachable)

        // Rejects non-200 even with studio == "ok"
        http.setGetHandler { _ in (503, Data(#"{"studio":"ok"}"#.utf8)) }
        let badStatus = await supervisor.probeStudio()
        XCTAssertFalse(badStatus.reachable)

        // Accepts HTTP 200 + `studio == "ok"` without top-level `ok` bool
        http.setGetHandler { _ in
            (200, Data(#"{"studio":"ok","qwen":{"loaded":true,"model":"qwen3_sft_ep4_8bit"}}"#.utf8))
        }
        let okStudio = await supervisor.probeStudio()
        XCTAssertTrue(okStudio.reachable)
        XCTAssertTrue(okStudio.qwenLoaded)
        XCTAssertEqual(okStudio.qwenModel, "qwen3_sft_ep4_8bit")

        // TTS probe
        http.setGetHandler { _ in
            (200, Data(#"{"ok":true,"loaded":false,"model":"qwen3_sft_ep4_8bit"}"#.utf8))
        }
        let tts = await supervisor.probeTTS()
        XCTAssertTrue(tts.reachable)
        XCTAssertFalse(tts.loaded)
        XCTAssertEqual(tts.model, "qwen3_sft_ep4_8bit")

        http.setGetHandler { _ in (500, Data()) }
        let ttsDown = await supervisor.probeTTS()
        XCTAssertFalse(ttsDown.reachable)
    }

    func testExternalPreExistingNeverSpawnedOrSignaled() async {
        let http = MockSupervisorHTTPClient { url in
            if url.path == "/health" {
                return (200, Data(#"{"ok":true,"loaded":true,"model":"qwen3_sft_ep4_8bit"}"#.utf8))
            }
            if url.path == "/api/status" {
                return (200, Data(#"{"studio":"ok","qwen":{"loaded":true,"model":"qwen3_sft_ep4_8bit"}}"#.utf8))
            }
            throw MockSupervisorTransportError.connectionRefused
        }
        let launcher = MockProcessLauncher { _ in
            XCTFail("Must not spawn when external services are already reachable")
            return MockManagedProcess(pid: 1)
        }
        let supervisor = BackendSupervisor(
            config: makeConfig(),
            httpClient: http,
            processLauncher: launcher,
            healthRefreshIntervalSeconds: 600
        )

        let healthEvents = LockedBox<[BackendHealthStatus]>([])
        await supervisor.setCallbacks(onHealthChanged: { status in
            healthEvents.mutate { $0.append(status) }
        })

        let status = await supervisor.startAndEnsureBackends(autoSpawn: true)
        XCTAssertEqual(status.studio, .externalPreExisting)
        XCTAssertEqual(status.tts, .externalPreExisting)
        XCTAssertTrue(status.qwenLoaded)
        XCTAssertEqual(status.qwenModel, "qwen3_sft_ep4_8bit")
        XCTAssertEqual(launcher.launchCalls.count, 0)
        XCTAssertEqual(healthEvents.get().last, status)

        await supervisor.shutdown(graceTimeoutSeconds: 0.1)
        let afterShutdown = await supervisor.healthStatus
        XCTAssertEqual(afterShutdown.studio, .offline)
        XCTAssertEqual(afterShutdown.tts, .offline)
        XCTAssertEqual(launcher.launchCalls.count, 0)
    }

    func testAutoSpawnStripsAllTTSSecretsAndShutdownGraceAndKill() async {
        let ttsProc = MockManagedProcess(pid: 41001, isRunning: true, stubborn: false)
        let studioProc = MockManagedProcess(pid: 41002, isRunning: true, stubborn: true)
        let studioSpawned = LockedBox(false)
        let studioPollCount = LockedBox(0)

        let http = MockSupervisorHTTPClient { url in
            if url.path == "/api/status" && studioSpawned.get() {
                let count = studioPollCount.get() + 1
                studioPollCount.set(count)
                if count >= 2 {
                    return (200, Data(#"{"studio":"ok","qwen":{"loaded":false}}"#.utf8))
                }
            }
            throw MockSupervisorTransportError.connectionRefused
        }

        let launcher = MockProcessLauncher { call in
            if call.executableURL.lastPathComponent == "python" {
                return ttsProc
            }
            studioSpawned.set(true)
            return studioProc
        }

        var syntheticEnv: [String: String] = [
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "LANG": "en_US.UTF-8",
        ]
        for key in PetConstants.strippedTTSEnvKeys {
            syntheticEnv[key] = "synthetic_" + "placeholder_" + key.lowercased()
        }
        let frozenEnv = syntheticEnv

        let supervisor = BackendSupervisor(
            config: makeConfig(studioPort: 19790, ttsPort: 19761),
            httpClient: http,
            processLauncher: launcher,
            environmentProvider: { frozenEnv },
            studioReadyTimeoutSeconds: 2.0,
            studioPollIntervalSeconds: 0.01,
            healthRefreshIntervalSeconds: 600
        )

        let status = await supervisor.startAndEnsureBackends(autoSpawn: true)
        XCTAssertEqual(status.tts, .spawnedByPet(pid: 41001))
        XCTAssertEqual(status.studio, .spawnedByPet(pid: 41002))
        XCTAssertEqual(launcher.launchCalls.count, 2)

        let ttsCall = launcher.launchCalls[0]
        XCTAssertEqual(
            ttsCall.executableURL.path,
            dummyRepoRoot.appendingPathComponent("Megumin_Live_Playground/.venv_qwen/bin/python").path
        )
        XCTAssertEqual(ttsCall.arguments, ["-u", "worker_qwen.py"])
        XCTAssertEqual(ttsCall.environment["QWEN_PORT"], "19761")
        XCTAssertEqual(ttsCall.environment["PATH"], "/usr/local/bin:/usr/bin:/bin")
        XCTAssertEqual(ttsCall.logFileURL?.path, "/tmp/megumin_pet_tts_19761.log")
        for secretKey in PetConstants.strippedTTSEnvKeys {
            XCTAssertNil(ttsCall.environment[secretKey], "TTS env leaked stripped key: \(secretKey)")
        }

        let studioCall = launcher.launchCalls[1]
        XCTAssertEqual(
            studioCall.executableURL.path,
            dummyRepoRoot.appendingPathComponent("Megumin_Live2D_Studio/start.sh").path
        )
        XCTAssertEqual(
            studioCall.arguments,
            ["--host", "127.0.0.1", "--port", "19790", "--worker-port", "19761"]
        )
        XCTAssertEqual(studioCall.environment["STUDIO_PORT"], "19790")
        XCTAssertEqual(studioCall.environment["VIDEO_ASR_PORT"], String(PetConstants.defaultVideoASRPort))
        XCTAssertEqual(studioCall.environment["MEGUMIN_VIDEO_ASR_PORT"], String(PetConstants.defaultVideoASRPort))
        XCTAssertEqual(studioCall.logFileURL?.path, "/tmp/megumin_pet_studio_19790.log")

        let t0 = Date()
        await supervisor.shutdown(graceTimeoutSeconds: 0.15)
        let elapsed = Date().timeIntervalSince(t0)

        // Responsive TTS stops on SIGTERM without SIGKILL
        XCTAssertEqual(ttsProc.terminateCount, 1)
        XCTAssertEqual(ttsProc.killCount, 0)
        XCTAssertFalse(ttsProc.isRunning)

        // Stubborn Studio receives SIGTERM then SIGKILL after grace period
        XCTAssertEqual(studioProc.terminateCount, 1)
        XCTAssertEqual(studioProc.killCount, 1)
        XCTAssertFalse(studioProc.isRunning)
        XCTAssertGreaterThanOrEqual(elapsed, 0.10)

        let after = await supervisor.healthStatus
        XCTAssertEqual(after.studio, .offline)
        XCTAssertEqual(after.tts, .offline)
    }

    func testSanitizedTTSEnvironmentAndEarlyStudioExit() async {
        var env = ["PATH": "/usr/bin", "HOME": "/tmp/test"]
        for key in PetConstants.strippedTTSEnvKeys {
            env[key] = "dummy_" + key
        }
        let cleaned = BackendSupervisor.sanitizedTTSEnvironment(base: env)
        XCTAssertEqual(cleaned["PATH"], "/usr/bin")
        XCTAssertEqual(cleaned["HOME"], "/tmp/test")
        for key in PetConstants.strippedTTSEnvKeys {
            XCTAssertNil(cleaned[key])
        }

        // TTS external, Studio dies immediately on spawn
        let deadStudio = MockManagedProcess(pid: 42000, isRunning: false)
        let http = MockSupervisorHTTPClient { url in
            if url.path == "/health" {
                return (200, Data(#"{"loaded":true}"#.utf8))
            }
            throw MockSupervisorTransportError.connectionRefused
        }
        let launcher = MockProcessLauncher { _ in deadStudio }
        let supervisor = BackendSupervisor(
            config: makeConfig(),
            httpClient: http,
            processLauncher: launcher,
            studioReadyTimeoutSeconds: 5.0,
            studioPollIntervalSeconds: 0.05,
            healthRefreshIntervalSeconds: 600
        )

        let t0 = Date()
        let status = await supervisor.startAndEnsureBackends(autoSpawn: true)
        XCTAssertLessThan(Date().timeIntervalSince(t0), 1.0)
        XCTAssertEqual(status.tts, .externalPreExisting)
        XCTAssertEqual(status.studio, .offline)

        await supervisor.shutdown(graceTimeoutSeconds: 0.05)
        XCTAssertEqual(deadStudio.terminateCount, 0)
        XCTAssertEqual(deadStudio.killCount, 0)
    }

    func testShutdownMidStartupPollTerminatesSpawnedAndLeavesExternalUntouched() async {
        // Case A: Both TTS and Studio spawned; shutdown arrives while awaiting Studio readiness poll.
        let ttsProc = MockManagedProcess(pid: 51001, isRunning: true, stubborn: false)
        let studioProc = MockManagedProcess(pid: 51002, isRunning: true, stubborn: true)
        let studioSpawned = LockedBox(false)
        let postSpawnPolls = LockedBox(0)

        let httpA = MockSupervisorHTTPClient { url in
            if url.path == "/api/status" && studioSpawned.get() {
                postSpawnPolls.mutate { $0 += 1 }
            }
            throw MockSupervisorTransportError.connectionRefused
        }
        let launcherA = MockProcessLauncher { call in
            if call.executableURL.lastPathComponent == "python" {
                return ttsProc
            }
            studioSpawned.set(true)
            return studioProc
        }
        let supervisorA = BackendSupervisor(
            config: makeConfig(),
            httpClient: httpA,
            processLauncher: launcherA,
            studioReadyTimeoutSeconds: 15.0,
            studioPollIntervalSeconds: 2.0,
            healthRefreshIntervalSeconds: 600
        )

        let startTaskA = Task {
            await supervisorA.startAndEnsureBackends(autoSpawn: true)
        }
        let waitDeadlineA = Date().addingTimeInterval(2.0)
        while postSpawnPolls.get() == 0 && Date() < waitDeadlineA {
            try? await Task.sleep(nanoseconds: 2_000_000)
        }
        try? await Task.sleep(nanoseconds: 15_000_000)
        XCTAssertGreaterThanOrEqual(postSpawnPolls.get(), 1)
        XCTAssertEqual(launcherA.launchCalls.count, 2)

        let midStatusA = await supervisorA.healthStatus
        XCTAssertEqual(midStatusA.tts, .spawnedByPet(pid: 51001))
        XCTAssertEqual(midStatusA.studio, .spawnedByPet(pid: 51002))

        let shutdownStartA = Date()
        await supervisorA.shutdown(graceTimeoutSeconds: 0.15)
        let startResultA = await startTaskA.value
        let elapsedA = Date().timeIntervalSince(shutdownStartA)

        XCTAssertLessThan(elapsedA, 1.0, "shutdown() should abort startup poll sleep immediately")
        XCTAssertEqual(ttsProc.terminateCount, 1)
        XCTAssertEqual(ttsProc.killCount, 0)
        XCTAssertFalse(ttsProc.isRunning)
        XCTAssertEqual(studioProc.terminateCount, 1)
        XCTAssertEqual(studioProc.killCount, 1)
        XCTAssertFalse(studioProc.isRunning)
        XCTAssertEqual(startResultA.studio, .offline)
        XCTAssertEqual(startResultA.tts, .offline)
        let afterA = await supervisorA.healthStatus
        XCTAssertEqual(afterA.studio, .offline)
        XCTAssertEqual(afterA.tts, .offline)

        // Case B: TTS is externalPreExisting while Studio is spawned; mid-poll shutdown leaves TTS untouched.
        let studioProcB = MockManagedProcess(pid: 52002, isRunning: true, stubborn: false)
        let studioSpawnedB = LockedBox(false)
        let postSpawnPollsB = LockedBox(0)

        let httpB = MockSupervisorHTTPClient { url in
            if url.path == "/health" {
                return (200, Data(#"{"ok":true,"loaded":true}"#.utf8))
            }
            if url.path == "/api/status" && studioSpawnedB.get() {
                postSpawnPollsB.mutate { $0 += 1 }
            }
            throw MockSupervisorTransportError.connectionRefused
        }
        let launcherB = MockProcessLauncher { _ in
            studioSpawnedB.set(true)
            return studioProcB
        }
        let supervisorB = BackendSupervisor(
            config: makeConfig(),
            httpClient: httpB,
            processLauncher: launcherB,
            studioReadyTimeoutSeconds: 15.0,
            studioPollIntervalSeconds: 2.0,
            healthRefreshIntervalSeconds: 600
        )

        let startTaskB = Task {
            await supervisorB.startAndEnsureBackends(autoSpawn: true)
        }
        let waitDeadlineB = Date().addingTimeInterval(2.0)
        while postSpawnPollsB.get() == 0 && Date() < waitDeadlineB {
            try? await Task.sleep(nanoseconds: 2_000_000)
        }
        try? await Task.sleep(nanoseconds: 15_000_000)

        let midStatusB = await supervisorB.healthStatus
        XCTAssertEqual(midStatusB.tts, .externalPreExisting)
        XCTAssertEqual(midStatusB.studio, .spawnedByPet(pid: 52002))

        await supervisorB.shutdown(graceTimeoutSeconds: 0.1)
        let startResultB = await startTaskB.value

        XCTAssertEqual(launcherB.launchCalls.count, 1)
        XCTAssertEqual(studioProcB.terminateCount, 1)
        XCTAssertEqual(studioProcB.killCount, 0)
        XCTAssertFalse(studioProcB.isRunning)
        XCTAssertEqual(startResultB.studio, .offline)
        XCTAssertEqual(startResultB.tts, .offline)
    }

    func testSSELineParserAll18EventsCommentsCRLFAndNullableFields() throws {
        var parser = SSELineParser()

        // Comments & blank lines produce nothing
        XCTAssertTrue(parser.feed(text: ": ping 1700000000.123\r\n\r\n: keepalive\n\n").isEmpty)

        // CRLF + flattened + nested payload with nullable `max_long_edge`
        let crlfFrame = "id: 101\r\nevent: screen_capture_requested\r\ndata: {\"request_id\":\"scr_1\",\"seq\":101,\"type\":\"screen_capture_requested\",\"payload\":{\"request_id\":\"scr_1\",\"reason\":\"look\",\"timeout_ms\":3500,\"max_long_edge\":null}}\r\n\r\n"
        let parsedCRLF = parser.feed(text: crlfFrame)
        XCTAssertEqual(parsedCRLF.count, 1)
        XCTAssertEqual(parsedCRLF[0].seq, 101)
        XCTAssertEqual(parsedCRLF[0].typedEvent, .screenCaptureRequested)
        let scr = try XCTUnwrap(parsedCRLF[0].decodePayload(ScreenCaptureRequestedPayload.self))
        XCTAssertEqual(scr.requestId, "scr_1")
        XCTAssertNil(scr.maxLongEdge)

        // Multi-line `data:` with split UTF-8 chunk containing Chinese text & nullable `eventkit_uid`
        let ekFull = Data("id: 102\nevent: eventkit_action_requested\ndata: {\"bridge_req_id\":\"ek_9\",\ndata: \"target\":\"reminders\",\"op\":\"create\",\"title\":\"爆裂魔法练习\",\"eventkit_uid\":null}\n\n".utf8)
        let splitIdx = ekFull.count / 2
        var ekResults = parser.feed(data: ekFull[..<splitIdx])
        ekResults.append(contentsOf: parser.feed(data: ekFull[splitIdx...]))
        XCTAssertEqual(ekResults.count, 1)
        let ek = try XCTUnwrap(ekResults[0].decodePayload(EventKitActionRequestedPayload.self))
        XCTAssertEqual(ek.bridgeReqId, "ek_9")
        XCTAssertEqual(ek.title, "爆裂魔法练习")
        XCTAssertNil(ek.eventkitUid)

        // Nullable `event_type` / `timer_id` / `audio_target_client_id` on `proactive_utterance`
        let proFrame = "id: 103\nevent: proactive_utterance\ndata: {\"utterance_id\":\"pro_1\",\"source\":\"timer\",\"event_type\":null,\"timer_id\":null,\"should_speak\":false,\"audio_target_client_id\":null}\n\n"
        let proParsed = parser.feed(text: proFrame)
        XCTAssertEqual(proParsed.count, 1)
        let pro = try XCTUnwrap(proParsed[0].decodePayload(ProactiveUtterancePayload.self))
        XCTAssertEqual(pro.utteranceId, "pro_1")
        XCTAssertNil(pro.eventType)
        XCTAssertNil(pro.timerId)
        XCTAssertNil(pro.audioTargetClientId)

        // All 18 frozen SSEEventType names
        XCTAssertEqual(SSEEventType.allCases.count, 18)
        for (idx, eventType) in SSEEventType.allCases.enumerated() {
            let seq = 200 + idx
            let raw = "id: \(seq)\nevent: \(eventType.rawValue)\ndata: {\"seq\":\(seq),\"type\":\"\(eventType.rawValue)\",\"ts\":1700000000.0,\"origin_client_id\":\"server\",\"payload\":{}}\n\n"
            let envs = parser.feed(text: raw)
            XCTAssertEqual(envs.count, 1, "Failed to parse SSE event \(eventType.rawValue)")
            XCTAssertEqual(envs[0].typedEvent, eventType)
            XCTAssertEqual(envs[0].seq, seq)
        }
    }

    func testPlanANativeLeaseGuardReleasesOncePerEpoch() async throws {
        let http = MockSupervisorHTTPClient(postHandler: { url, body in
            if url.path == "/api/sync/lease" {
                let obj = (try? JSONSerialization.jsonObject(with: body)) as? [String: Any]
                if (obj?["action"] as? String) == "release" {
                    return (200, Data(#"{"ok":true,"audio_lease":{"owner_client_id":"","owner_kind":"","lease_epoch":0,"lease_expires_at":0}}"#.utf8))
                }
            }
            return (200, Data("{}".utf8))
        })
        let supervisor = BackendSupervisor(config: makeConfig(), httpClient: http)

        let snapEpoch3 = try XCTUnwrap(SSEEnvelope.parse(
            eventName: "snapshot",
            eventId: "1",
            data: Data(#"{"seq":1,"type":"snapshot","payload":{"audio_lease":{"owner_client_id":"pet-main-native","owner_kind":"studio","lease_epoch":3}}}"#.utf8)
        ))
        await supervisor.processSSEEnvelope(snapEpoch3)

        func leasePosts() -> [RecordedSupervisorRequest] {
            http.requests.filter { $0.method == "POST" && $0.url.path == "/api/sync/lease" }
        }

        XCTAssertEqual(leasePosts().count, 1)
        let firstBody = try XCTUnwrap(leasePosts()[0].jsonObject())
        XCTAssertEqual(firstBody["client_id"] as? String, "pet-main-native")
        XCTAssertEqual(firstBody["client_kind"] as? String, "studio")
        XCTAssertEqual(firstBody["action"] as? String, "release")
        XCTAssertEqual(firstBody["reason"] as? String, "native_bridge_non_audio")

        // Duplicate same epoch -> 0 extra POSTs
        let dupEpoch3 = try XCTUnwrap(SSEEnvelope.parse(
            eventName: "audio_lease_changed",
            eventId: "2",
            data: Data(#"{"seq":2,"type":"audio_lease_changed","payload":{"audio_lease":{"owner_client_id":"pet-main-native","owner_kind":"studio","lease_epoch":3}}}"#.utf8)
        ))
        await supervisor.processSSEEnvelope(dupEpoch3)
        XCTAssertEqual(leasePosts().count, 1)

        // New epoch -> releases again
        let epoch4 = try XCTUnwrap(SSEEnvelope.parse(
            eventName: "audio_lease_changed",
            eventId: "3",
            data: Data(#"{"seq":3,"type":"audio_lease_changed","payload":{"audio_lease":{"owner_client_id":"pet-main-native","owner_kind":"studio","lease_epoch":4}}}"#.utf8)
        ))
        await supervisor.processSSEEnvelope(epoch4)
        XCTAssertEqual(leasePosts().count, 2)

        // Owned by `pet-main` -> 0 release POSTs
        let webOwned = try XCTUnwrap(SSEEnvelope.parse(
            eventName: "audio_lease_changed",
            eventId: "4",
            data: Data(#"{"seq":4,"type":"audio_lease_changed","payload":{"audio_lease":{"owner_client_id":"pet-main","owner_kind":"pet","lease_epoch":5}}}"#.utf8)
        ))
        await supervisor.processSSEEnvelope(webOwned)
        XCTAssertEqual(leasePosts().count, 2)
    }

    func testHandlePetWebReadyAcquiresOnlyWhenUnownedOrNative() async throws {
        let http = MockSupervisorHTTPClient(postHandler: { _, _ in
            (200, Data(#"{"ok":true,"audio_lease":{"owner_client_id":"pet-main","owner_kind":"pet","lease_epoch":1}}"#.utf8))
        })
        let supervisor = BackendSupervisor(config: makeConfig(), httpClient: http)

        func acquirePosts() -> [RecordedSupervisorRequest] {
            http.requests.filter {
                $0.method == "POST"
                    && $0.url.path == "/api/sync/lease"
                    && ($0.jsonObject()?["action"] as? String) == "acquire"
            }
        }

        // Case 1: currentLease is nil -> acquires for pet-main
        await supervisor.handlePetWebReady()
        XCTAssertEqual(acquirePosts().count, 1)
        let body1 = try XCTUnwrap(acquirePosts()[0].jsonObject())
        XCTAssertEqual(body1["client_id"] as? String, "pet-main")
        XCTAssertEqual(body1["client_kind"] as? String, "pet")
        XCTAssertEqual(body1["action"] as? String, "acquire")
        XCTAssertEqual(body1["reason"] as? String, "pet_ready")

        // Case 2: already owned by pet-main -> does not re-acquire
        await supervisor.handlePetWebReady()
        XCTAssertEqual(acquirePosts().count, 1)

        // Case 3: owned by pet-main-native (simulate release failing so owner stays pet-main-native)
        http.setPostHandler { _, body in
            let obj = (try? JSONSerialization.jsonObject(with: body)) as? [String: Any]
            if (obj?["action"] as? String) == "release" {
                return (500, Data())
            }
            return (200, Data(#"{"ok":true,"audio_lease":{"owner_client_id":"pet-main","owner_kind":"pet","lease_epoch":3}}"#.utf8))
        }
        let nativeOwned = try XCTUnwrap(SSEEnvelope.parse(
            eventName: "audio_lease_changed",
            data: Data(#"{"type":"audio_lease_changed","payload":{"audio_lease":{"owner_client_id":"pet-main-native","owner_kind":"studio","lease_epoch":2}}}"#.utf8)
        ))
        await supervisor.processSSEEnvelope(nativeOwned)
        await supervisor.handlePetWebReady()
        XCTAssertEqual(acquirePosts().count, 2)

        // Case 4: empty owner -> acquires
        let emptyOwner = try XCTUnwrap(SSEEnvelope.parse(
            eventName: "audio_lease_changed",
            data: Data(#"{"type":"audio_lease_changed","payload":{"audio_lease":{"owner_client_id":"","owner_kind":"","lease_epoch":4}}}"#.utf8)
        ))
        await supervisor.processSSEEnvelope(emptyOwner)
        await supervisor.handlePetWebReady()
        XCTAssertEqual(acquirePosts().count, 3)

        // Case 5: owned by studio-abc -> MUST NOT hijack
        let studioOwned = try XCTUnwrap(SSEEnvelope.parse(
            eventName: "audio_lease_changed",
            data: Data(#"{"type":"audio_lease_changed","payload":{"audio_lease":{"owner_client_id":"studio-abc","owner_kind":"studio","lease_epoch":5}}}"#.utf8)
        ))
        await supervisor.processSSEEnvelope(studioOwned)
        await supervisor.handlePetWebReady()
        XCTAssertEqual(acquirePosts().count, 3)
    }

    func testL3AutonomousSpeechBlocksOnlyWhilePlayingAndPreservesUserQuietTime() async throws {
        let start = Date(timeIntervalSince1970: 1000)
        let clock = LockedBox(start)
        let supervisor = BackendSupervisor(config: makeConfig(), httpClient: MockSupervisorHTTPClient(),
                                           nowProvider: { clock.get() })
        func send(_ name: String, _ payload: String) async throws {
            let envelope = try XCTUnwrap(SSEEnvelope.parse(eventName: name, data: Data(payload.utf8)))
            await supervisor.processSSEEnvelope(envelope)
        }
        try await send("snapshot", #"{"screen_mode":"L3"}"#)
        try await send("turn_started", "{}")
        try await send("turn_done", "{}")
        clock.set(start.addingTimeInterval(3))
        for message in [
            #"{"phase":"prefetch","should_speak":true}"#,
            #"{"phase":"cancel","should_speak":false}"#,
            #"{"source":"screen_proactive","should_speak":false}"#,
            #"{"source":"screen_proactive","should_speak":true,"audio_target_client_id":"pet-main"}"#
        ] {
            try await send("proactive_utterance", message)
            let busy = await supervisor.busyState
            XCTAssertEqual(busy.lastInteractionEndedAt, start)
        }
        for offset in [5.0, 15.0] {
            clock.set(start.addingTimeInterval(offset))
            await supervisor.postActivity(audioPlaying: true)
            let playing = await supervisor.busyState
            XCTAssertTrue(playing.isSpeaking)
            XCTAssertTrue(playing.isBusy(now: clock.get()))
            await supervisor.postActivity(audioPlaying: false)
            let stopped = await supervisor.busyState
            XCTAssertFalse(stopped.isSpeaking)
            XCTAssertEqual(stopped.lastInteractionEndedAt, start)
            XCTAssertEqual(stopped.isBusy(now: clock.get()), offset < 12)
        }
        try await send("turn_started", "{}")
        try await send("turn_done", "{}")
        await supervisor.postActivity(audioPlaying: true)
        clock.set(start.addingTimeInterval(25))
        await supervisor.postActivity(audioPlaying: false)
        let afterUser = await supervisor.busyState
        XCTAssertEqual(afterUser.lastInteractionEndedAt, clock.get())
        XCTAssertTrue(afterUser.isBusy(now: clock.get().addingTimeInterval(11.9)))
        XCTAssertFalse(afterUser.isBusy(now: clock.get().addingTimeInterval(12)))
    }

    func testL3AudioExemptionDoesNotCarryOverToOtherSourcesOrModes() async throws {
        let clock = LockedBox(Date(timeIntervalSince1970: 1000))
        for (event, payload) in [
            ("proactive_utterance", #"{"source":"timer","should_speak":true}"#),
            ("proactive_utterance", #"{"source":"screen_proactive","should_speak":true,"audio_target_client_id":"other"}"#),
            ("turn_interrupted", "{}"),
            ("audio_lease_changed", #"{"audio_lease":{"owner_client_id":"other","lease_epoch":2}}"#),
            ("settings_changed", #"{"screen_mode":"L2"}"#)
        ] {
            let supervisor = BackendSupervisor(config: makeConfig(), httpClient: MockSupervisorHTTPClient(),
                                               nowProvider: { clock.get() })
            for (name, data) in [
                ("snapshot", #"{"screen_mode":"L3"}"#),
                ("proactive_utterance", #"{"source":"screen_proactive","should_speak":true,"audio_target_client_id":"pet-main"}"#),
                (event, payload)
            ] {
                let envelope = try XCTUnwrap(SSEEnvelope.parse(eventName: name, data: Data(data.utf8)))
                await supervisor.processSSEEnvelope(envelope)
            }
            await supervisor.postActivity(audioPlaying: true)
            clock.set(clock.get().addingTimeInterval(20))
            await supervisor.postActivity(audioPlaying: false)
            let ended = await supervisor.busyState.lastInteractionEndedAt
            XCTAssertEqual(ended, clock.get(), "after \(event) \(payload)")
        }
    }

    func testPostActivitySyncStateAndBusyStateLifecycle() async throws {
        let clock = LockedBox(Date(timeIntervalSince1970: 1_000))
        let http = MockSupervisorHTTPClient(postHandler: { url, _ in
            if url.path == "/api/sync/state" {
                return (200, Data(#"{"screen_mode":"L3","model_profile":"deepseek"}"#.utf8))
            }
            if url.path == "/api/sync/lease" {
                return (409, Data(#"{"ok":false,"audio_lease":{"owner_client_id":"studio-xyz","owner_kind":"studio","lease_epoch":9}}"#.utf8))
            }
            return (200, Data(#"{"ok":true}"#.utf8))
        })
        let supervisor = BackendSupervisor(
            config: makeConfig(),
            httpClient: http,
            nowProvider: { clock.get() }
        )

        let capturedRPC = LockedBox<String?>(nil)
        let eventkitRPC = LockedBox<String?>(nil)
        let observedEvents = LockedBox<[String]>([])
        await supervisor.setCallbacks(
            onSSEEvent: { env in observedEvents.mutate { $0.append(env.eventType) } },
            onScreenCaptureRequested: { payload in capturedRPC.set(payload.requestId) },
            onEventKitActionRequested: { payload in eventkitRPC.set(payload.bridgeReqId) }
        )

        await supervisor.postActivity(userTyping: true, hostIdleSeconds: 1.5, audioPlaying: true)
        let activityReq = try XCTUnwrap(http.requests.first { $0.url.path == "/api/sync/activity" })
        let actBody = try XCTUnwrap(activityReq.jsonObject())
        XCTAssertEqual(actBody["client_id"] as? String, "pet-main")
        XCTAssertEqual(actBody["user_typing"] as? Bool, true)
        XCTAssertEqual(actBody["host_idle_seconds"] as? Double, 1.5)
        XCTAssertEqual(actBody["audio_playing"] as? Bool, true)
        var busy = await supervisor.busyState
        XCTAssertTrue(busy.isUserTyping)
        XCTAssertTrue(busy.isSpeaking)

        await supervisor.postActivity(userTyping: false, audioPlaying: false)
        busy = await supervisor.busyState
        XCTAssertFalse(busy.isUserTyping)
        XCTAssertFalse(busy.isSpeaking)
        XCTAssertEqual(busy.lastInteractionEndedAt, Date(timeIntervalSince1970: 1_000))

        let patched = await supervisor.postSyncState(["screen_mode": "L3"])
        XCTAssertEqual(patched?.screenMode, "L3")
        let syncReq = try XCTUnwrap(http.requests.first { $0.url.path == "/api/sync/state" })
        XCTAssertEqual(syncReq.jsonObject()?["client_id"] as? String, "pet-main")

        // 409 conflict on renew updates currentLease without crashing
        let (code, conflictLease) = await supervisor.acquireOrRenewLease(action: "renew", reason: "test")
        XCTAssertEqual(code, 409)
        XCTAssertEqual(conflictLease?.ownerClientId, "studio-xyz")

        // SSE transitions
        func send(_ name: String, _ payloadJSON: String) async throws {
            let env = try XCTUnwrap(SSEEnvelope.parse(
                eventName: name,
                data: Data("{\"type\":\"\(name)\",\"payload\":\(payloadJSON)}".utf8)
            ))
            await supervisor.processSSEEnvelope(env)
        }

        try await send("turn_started", "{}")
        busy = await supervisor.busyState
        XCTAssertTrue(busy.isStreamingTurn)

        try await send("l2_confirm_required", #"{"confirm_id":"cfm_1","tool_name":"manage_todo_calendar","status":"pending"}"#)
        try await send("turn_done", #"{"awaiting_confirmation":true}"#)
        busy = await supervisor.busyState
        XCTAssertFalse(busy.isStreamingTurn)
        XCTAssertTrue(busy.hasPendingL2Confirm)

        clock.set(Date(timeIntervalSince1970: 1_050))
        try await send("l2_confirm_resolved", #"{"confirm_id":"cfm_1","status":"executed"}"#)
        busy = await supervisor.busyState
        XCTAssertFalse(busy.hasPendingL2Confirm)
        XCTAssertEqual(busy.lastInteractionEndedAt, Date(timeIntervalSince1970: 1_050))

        clock.set(Date(timeIntervalSince1970: 1_100))
        try await send("turn_started", "{}")
        try await send("turn_interrupted", #"{"cancelled_confirm_ids":[]}"#)
        busy = await supervisor.busyState
        XCTAssertFalse(busy.isStreamingTurn)
        XCTAssertEqual(busy.lastInteractionEndedAt, Date(timeIntervalSince1970: 1_100))

        clock.set(Date(timeIntervalSince1970: 1_200))
        try await send("proactive_utterance", #"{"utterance_id":"pro_7","should_speak":false}"#)
        busy = await supervisor.busyState
        XCTAssertEqual(busy.lastInteractionEndedAt, Date(timeIntervalSince1970: 1_200))

        try await send("costume_changed", #"{"costume_state":{"outfit":"maid"}}"#)
        try await send("settings_changed", #"{"global_muted":true,"model_profile":"gemini_flash"}"#)
        try await send("memory_updated", #"{"ltm_epoch":42}"#)
        try await send("timer_updated", #"{"active_timers_count":2}"#)
        let state = await supervisor.currentSyncState
        XCTAssertEqual(state?.costumeState?.outfit, "maid")
        XCTAssertEqual(state?.globalMuted, true)
        XCTAssertEqual(state?.modelProfile, "gemini_flash")
        XCTAssertEqual(state?.ltmEpoch, 42)
        XCTAssertEqual(state?.activeTimersCount, 2)

        try await send("screen_capture_requested", #"{"request_id":"scr_77"}"#)
        try await send("eventkit_action_requested", #"{"bridge_req_id":"ek_88","target":"calendar","op":"create","title":"Demo"}"#)
        XCTAssertEqual(capturedRPC.get(), "scr_77")
        XCTAssertEqual(eventkitRPC.get(), "ek_88")
        XCTAssertTrue(observedEvents.get().contains("screen_capture_requested"))
        XCTAssertTrue(observedEvents.get().contains("eventkit_action_requested"))
    }

    func testTask14FetchSyncStateReleasesNativeBridgeLeaseOncePerEpoch() async throws {
        let http = MockSupervisorHTTPClient(
            getHandler: { url in
                if url.path == "/api/sync/state" {
                    return (200, Data(#"{"screen_mode":"L4","audio_lease":{"owner_client_id":"pet-main-native","owner_kind":"studio","lease_epoch":11}}"#.utf8))
                }
                return (404, Data())
            },
            postHandler: { url, _ in
                if url.path == "/api/sync/lease" {
                    return (200, Data(#"{"ok":true,"audio_lease":{"owner_client_id":"","owner_kind":"","lease_epoch":12}}"#.utf8))
                }
                return (200, Data("{}".utf8))
            }
        )
        let supervisor = BackendSupervisor(config: makeConfig(), httpClient: http)
        let observedLeases = LockedBox<[AudioLeaseState]>([])
        await supervisor.setCallbacks(onAudioLeaseChanged: { lease in
            observedLeases.mutate { $0.append(lease) }
        })

        let state = await supervisor.fetchSyncState()
        XCTAssertEqual(state?.screenMode, "L4")
        let releasePosts = http.requests.filter {
            $0.method == "POST" && $0.url.path == "/api/sync/lease"
        }
        XCTAssertEqual(releasePosts.count, 1)
        let body = try XCTUnwrap(releasePosts.first?.jsonObject())
        XCTAssertEqual(body["client_id"] as? String, "pet-main-native")
        XCTAssertEqual(body["action"] as? String, "release")
        XCTAssertEqual(body["reason"] as? String, "native_bridge_non_audio")
        XCTAssertGreaterThanOrEqual(observedLeases.get().count, 1)

        // Same epoch fetched again does NOT emit a duplicate release POST.
        _ = await supervisor.fetchSyncState()
        let releasePostsAfter = http.requests.filter {
            $0.method == "POST" && $0.url.path == "/api/sync/lease"
        }
        XCTAssertEqual(releasePostsAfter.count, 1)
    }

    func testTask14SpeakingStartedAtWatchdogAndResetLocalActivity() async {
        let t0 = Date(timeIntervalSince1970: 5_000)
        let clock = LockedBox(t0)
        let http = MockSupervisorHTTPClient()
        let supervisor = BackendSupervisor(
            config: makeConfig(),
            httpClient: http,
            nowProvider: { clock.get() }
        )

        await supervisor.postActivity(audioPlaying: true)
        var busy = await supervisor.busyState
        XCTAssertTrue(busy.isSpeaking)
        XCTAssertEqual(busy.speakingStartedAt, t0)

        // Repeated heartbeat preserves original speakingStartedAt so 45s watchdog cannot be bypassed.
        clock.set(t0.addingTimeInterval(20.0))
        await supervisor.postActivity(audioPlaying: true)
        busy = await supervisor.busyState
        XCTAssertEqual(busy.speakingStartedAt, t0)
        XCTAssertTrue(busy.isBusy(now: t0.addingTimeInterval(44.0), quietSeconds: 0.0))
        XCTAssertFalse(busy.isBusy(now: t0.addingTimeInterval(45.0), quietSeconds: 0.0))

        // Reset local activity clears speaking & typing immediately without changing streaming state.
        await supervisor.postActivity(userTyping: true)
        await supervisor.resetLocalActivityBusyState()
        busy = await supervisor.busyState
        XCTAssertFalse(busy.isSpeaking)
        XCTAssertNil(busy.speakingStartedAt)
        XCTAssertFalse(busy.isUserTyping)
    }
}
