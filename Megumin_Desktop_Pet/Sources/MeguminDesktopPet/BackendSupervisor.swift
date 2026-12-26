import Darwin
import Foundation

public protocol ManagedProcessProtocol: AnyObject, Sendable {
    var pid: Int32 { get }
    var isRunning: Bool { get }
    func terminate()
    func kill()
}

public protocol ProcessLauncherProtocol: Sendable {
    func launch(
        executableURL: URL,
        arguments: [String],
        environment: [String: String],
        currentDirectoryURL: URL?,
        logFileURL: URL?
    ) throws -> any ManagedProcessProtocol
}

/// Thread-safe handle wrapping a launched `Foundation.Process` and its optional log `FileHandle`.
public final class SystemManagedProcess: ManagedProcessProtocol, @unchecked Sendable {
    private let process: Process
    private let lock = NSLock()
    private var logHandle: FileHandle?

    public init(process: Process, logHandle: FileHandle? = nil) {
        self.process = process
        self.logHandle = logHandle
        process.terminationHandler = { [weak self] _ in
            self?.closeLogHandle()
        }
    }

    deinit {
        closeLogHandle()
    }

    public var pid: Int32 {
        process.processIdentifier
    }

    public var isRunning: Bool {
        process.isRunning
    }

    public func terminate() {
        guard process.isRunning else { return }
        process.terminate()
    }

    public func kill() {
        let targetPID = process.processIdentifier
        guard targetPID > 0, process.isRunning else { return }
        _ = Darwin.kill(targetPID, SIGKILL)
    }

    func closeLogHandle() {
        lock.lock()
        let handle = logHandle
        logHandle = nil
        lock.unlock()
        if let handle {
            try? handle.close()
        }
    }
}

public struct SystemProcessLauncher: ProcessLauncherProtocol {
    public init() {}

    public func launch(
        executableURL: URL,
        arguments: [String],
        environment: [String: String],
        currentDirectoryURL: URL?,
        logFileURL: URL?
    ) throws -> any ManagedProcessProtocol {
        let process = Process()
        process.executableURL = executableURL
        process.arguments = arguments
        process.environment = environment
        process.currentDirectoryURL = currentDirectoryURL
        process.standardInput = FileHandle.nullDevice

        var openedHandle: FileHandle?
        if let logFileURL {
            let fm = FileManager.default
            let parent = logFileURL.deletingLastPathComponent()
            if !fm.fileExists(atPath: parent.path) {
                try? fm.createDirectory(at: parent, withIntermediateDirectories: true)
            }
            if !fm.fileExists(atPath: logFileURL.path) {
                _ = fm.createFile(atPath: logFileURL.path, contents: nil, attributes: nil)
            }
            if let handle = try? FileHandle(forWritingTo: logFileURL) {
                _ = try? handle.truncate(atOffset: 0)
                process.standardOutput = handle
                process.standardError = handle
                openedHandle = handle
            }
        }

        let managed = SystemManagedProcess(process: process, logHandle: openedHandle)
        do {
            try process.run()
        } catch {
            managed.closeLogHandle()
            throw error
        }
        return managed
    }
}

/// Pure incremental Server-Sent Events parser supporting `\r\n` and `\n`, `id:`, `event:`,
/// multi-line `data:`, and `: comment` lines (such as `realtime_hub.py`'s 8s `: ping` heartbeats).
public struct SSELineParser: Sendable {
    private var byteBuffer = Data()
    private var currentEvent: String?
    private var currentId: String?
    private var dataLines: [String] = []

    public init() {}

    /// Feeds raw UTF-8 bytes (safe when multi-byte characters or `\r\n` span chunk boundaries).
    public mutating func feed(data: Data) -> [SSEEnvelope] {
        guard !data.isEmpty else { return [] }
        byteBuffer.append(data)
        var envelopes: [SSEEnvelope] = []
        while let newlineIndex = byteBuffer.firstIndex(of: 0x0A) {
            let slice = byteBuffer[..<newlineIndex]
            byteBuffer.removeSubrange(...newlineIndex)
            let line = String(data: Data(slice), encoding: .utf8) ?? String(decoding: slice, as: UTF8.self)
            if let envelope = feedLine(line) {
                envelopes.append(envelope)
            }
        }
        return envelopes
    }

    /// Feeds a UTF-8 text chunk and emits any complete envelopes terminated by a blank line.
    public mutating func feed(text: String) -> [SSEEnvelope] {
        feed(data: Data(text.utf8))
    }

    /// Feeds a single line (with or without trailing `\r` / `\n`). Emits an envelope on a blank line.
    public mutating func feedLine(_ rawLine: String) -> SSEEnvelope? {
        var line = rawLine
        if line.hasSuffix("\n") {
            line.removeLast()
        }
        if line.hasSuffix("\r") {
            line.removeLast()
        }

        if line.isEmpty {
            return dispatchCurrentEvent()
        }

        if line.hasPrefix(":") {
            return nil
        }

        let field: String
        var value: String
        if let colon = line.firstIndex(of: ":") {
            field = String(line[..<colon])
            value = String(line[line.index(after: colon)...])
            if value.hasPrefix(" ") {
                value.removeFirst()
            }
        } else {
            field = line
            value = ""
        }

        switch field {
        case "event":
            currentEvent = value
        case "id":
            if !value.contains("\0") {
                currentId = value
            }
        case "data":
            dataLines.append(value)
        case "retry":
            break
        default:
            break
        }
        return nil
    }

    /// Flushes any trailing unterminated event buffer (e.g. on clean EOF).
    public mutating func flush() -> SSEEnvelope? {
        if !byteBuffer.isEmpty {
            let line = String(data: byteBuffer, encoding: .utf8) ?? String(decoding: byteBuffer, as: UTF8.self)
            byteBuffer.removeAll(keepingCapacity: false)
            if let envelope = feedLine(line) {
                return envelope
            }
        }
        return dispatchCurrentEvent()
    }

    public mutating func reset() {
        byteBuffer.removeAll(keepingCapacity: false)
        resetEventBuffer()
    }

    private mutating func dispatchCurrentEvent() -> SSEEnvelope? {
        defer { resetEventBuffer() }
        guard !dataLines.isEmpty else { return nil }
        let joined = dataLines.joined(separator: "\n")
        guard let data = joined.data(using: .utf8) else { return nil }
        return SSEEnvelope.parse(eventName: currentEvent, eventId: currentId, data: data)
    }

    private mutating func resetEventBuffer() {
        currentEvent = nil
        currentId = nil
        dataLines.removeAll(keepingCapacity: true)
    }
}

private final class SupervisorLifecycleBox: @unchecked Sendable {
    private let lock = NSLock()
    private var sseTask: Task<Void, Never>?
    private var healthTimerTask: Task<Void, Never>?
    private var startupPollSleepTask: Task<Void, Never>?
    private var sseSession: URLSession?

    deinit {
        cancelAll()
    }

    var hasSSETask: Bool {
        lock.lock()
        defer { lock.unlock() }
        return sseTask != nil
    }

    func setSSE(task: Task<Void, Never>?, session: URLSession?) {
        lock.lock()
        let oldTask = sseTask
        let oldSession = sseSession
        sseTask = task
        sseSession = session
        lock.unlock()
        oldTask?.cancel()
        oldSession?.invalidateAndCancel()
    }

    func stopSSE() {
        setSSE(task: nil, session: nil)
    }

    func setHealthTimer(_ task: Task<Void, Never>?) {
        lock.lock()
        let oldTask = healthTimerTask
        healthTimerTask = task
        lock.unlock()
        oldTask?.cancel()
    }

    func setStartupPollSleep(_ task: Task<Void, Never>?) {
        lock.lock()
        let oldTask = startupPollSleepTask
        startupPollSleepTask = task
        lock.unlock()
        oldTask?.cancel()
    }

    func cancelAll() {
        lock.lock()
        let t1 = sseTask
        let t2 = healthTimerTask
        let t3 = startupPollSleepTask
        let s = sseSession
        sseTask = nil
        healthTimerTask = nil
        startupPollSleepTask = nil
        sseSession = nil
        lock.unlock()
        t1?.cancel()
        t2?.cancel()
        t3?.cancel()
        s?.invalidateAndCancel()
    }
}

/// Supervises Studio (`:8790`) and Qwen3-TTS (`:18761`) backends with strict external-PID safety,
/// maintains the non-audio native SSE stream (`Plan A`: `pet-main-native` / `studio`), guards
/// against stealing the `audio_owner` lease from `WKWebView`'s `pet-main`, and exposes REST helpers.
public actor BackendSupervisor {
    public static let defaultProbeTimeoutSeconds: TimeInterval = 1.5
    public static let defaultStudioReadyTimeoutSeconds: TimeInterval = 15.0
    public static let defaultStudioPollIntervalSeconds: TimeInterval = 0.25
    public static let defaultHealthRefreshIntervalSeconds: TimeInterval = 20.0
    public static let sseReconnectBackoffSeconds: [TimeInterval] = [0.5, 1.0, 2.0, 4.0, 8.0, 15.0]
    private static let maxSSELineBytes = 2 * 1024 * 1024

    public let config: PetRuntimeConfig

    public private(set) var healthStatus: BackendHealthStatus = BackendHealthStatus()
    public private(set) var currentSyncState: SharedSyncState? {
        didSet {
            if currentSyncState?.screenMode != "L3" || oldValue?.modelProfile != currentSyncState?.modelProfile {
                localL3Audio = nil
            }
        }
    }
    // The WebView reports playback for every segment, including multiple
    // start/stop edges within one turn. The next turn determines the source.
    private var localL3Audio: ProactiveUtterancePayload?
    private var playingL3Audio = false
    private var playingUtteranceID: String?
    private var playingLease: Int?
    public private(set) var currentLease: AudioLeaseState? {
        didSet {
            if currentLease?.ownerClientId != config.webClientId
                || (localL3Audio?.leaseEpoch != nil && localL3Audio?.leaseEpoch != currentLease?.leaseEpoch) {
                localL3Audio = nil
            }
        }
    }
    public private(set) var busyState: PetBusyState = PetBusyState()
    public private(set) var lastEventId: String?
    public private(set) var isSSEConnected: Bool = false

    private let httpClient: any PetHTTPClientProtocol
    private let processLauncher: any ProcessLauncherProtocol
    private let environmentProvider: @Sendable () -> [String: String]
    private let nowProvider: @Sendable () -> Date
    private let probeTimeoutSeconds: TimeInterval
    private let studioReadyTimeoutSeconds: TimeInterval
    private let studioPollIntervalSeconds: TimeInterval
    private let healthRefreshIntervalSeconds: TimeInterval
    private let lifecycle = SupervisorLifecycleBox()

    private var ttsProcess: (any ManagedProcessProtocol)?
    private var studioProcess: (any ManagedProcessProtocol)?
    private var lastReleasedLeaseEpoch: Int?
    private var hasReleasedNilEpoch: Bool = false
    private var isShuttingDown: Bool = false
    private var startupGeneration: UInt64 = 0

    private var onHealthChanged: (@Sendable (BackendHealthStatus) -> Void)?
    private var onSyncStateChanged: (@Sendable (SharedSyncState) -> Void)?
    private var onAudioLeaseChanged: (@Sendable (AudioLeaseState) -> Void)?
    private var onBusyStateChanged: (@Sendable (PetBusyState) -> Void)?
    private var onSSEEvent: (@Sendable (SSEEnvelope) -> Void)?
    private var onScreenCaptureRequested: (@Sendable (ScreenCaptureRequestedPayload) -> Void)?
    private var onEventKitActionRequested: (@Sendable (EventKitActionRequestedPayload) -> Void)?

    public init(
        config: PetRuntimeConfig,
        httpClient: any PetHTTPClientProtocol = URLSessionPetHTTPClient(),
        processLauncher: any ProcessLauncherProtocol = SystemProcessLauncher(),
        environmentProvider: @escaping @Sendable () -> [String: String] = { ProcessInfo.processInfo.environment },
        nowProvider: @escaping @Sendable () -> Date = { Date() },
        probeTimeoutSeconds: TimeInterval = BackendSupervisor.defaultProbeTimeoutSeconds,
        studioReadyTimeoutSeconds: TimeInterval = BackendSupervisor.defaultStudioReadyTimeoutSeconds,
        studioPollIntervalSeconds: TimeInterval = BackendSupervisor.defaultStudioPollIntervalSeconds,
        healthRefreshIntervalSeconds: TimeInterval = BackendSupervisor.defaultHealthRefreshIntervalSeconds
    ) {
        self.config = config
        self.httpClient = httpClient
        self.processLauncher = processLauncher
        self.environmentProvider = environmentProvider
        self.nowProvider = nowProvider
        self.probeTimeoutSeconds = probeTimeoutSeconds
        self.studioReadyTimeoutSeconds = studioReadyTimeoutSeconds
        self.studioPollIntervalSeconds = studioPollIntervalSeconds
        self.healthRefreshIntervalSeconds = healthRefreshIntervalSeconds
    }

    /// Strips all 6 `PetConstants.strippedTTSEnvKeys` before launching the local Qwen3-TTS worker.
    public static func sanitizedTTSEnvironment(
        base: [String: String] = ProcessInfo.processInfo.environment
    ) -> [String: String] {
        var env = base
        for key in PetConstants.strippedTTSEnvKeys {
            env.removeValue(forKey: key)
        }
        return env
    }

    /// Registers any non-nil callbacks without clobbering previously installed ones.
    /// Call `clearCallbacks()` to remove all callbacks.
    public func setCallbacks(
        onHealthChanged: (@Sendable (BackendHealthStatus) -> Void)? = nil,
        onSyncStateChanged: (@Sendable (SharedSyncState) -> Void)? = nil,
        onAudioLeaseChanged: (@Sendable (AudioLeaseState) -> Void)? = nil,
        onBusyStateChanged: (@Sendable (PetBusyState) -> Void)? = nil,
        onSSEEvent: (@Sendable (SSEEnvelope) -> Void)? = nil,
        onScreenCaptureRequested: (@Sendable (ScreenCaptureRequestedPayload) -> Void)? = nil,
        onEventKitActionRequested: (@Sendable (EventKitActionRequestedPayload) -> Void)? = nil
    ) {
        if let onHealthChanged { self.onHealthChanged = onHealthChanged }
        if let onSyncStateChanged { self.onSyncStateChanged = onSyncStateChanged }
        if let onAudioLeaseChanged { self.onAudioLeaseChanged = onAudioLeaseChanged }
        if let onBusyStateChanged { self.onBusyStateChanged = onBusyStateChanged }
        if let onSSEEvent { self.onSSEEvent = onSSEEvent }
        if let onScreenCaptureRequested { self.onScreenCaptureRequested = onScreenCaptureRequested }
        if let onEventKitActionRequested { self.onEventKitActionRequested = onEventKitActionRequested }
    }

    public func clearCallbacks() {
        onHealthChanged = nil
        onSyncStateChanged = nil
        onAudioLeaseChanged = nil
        onBusyStateChanged = nil
        onSSEEvent = nil
        onScreenCaptureRequested = nil
        onEventKitActionRequested = nil
    }

    // MARK: - Health Probing

    public func probeTTS() async -> (reachable: Bool, loaded: Bool, model: String?) {
        let url = config.ttsURL(path: "/health")
        do {
            let (status, data) = try await httpClient.get(url: url, timeout: probeTimeoutSeconds)
            guard status == 200 else {
                return (false, false, nil)
            }
            let obj = (try? JSONSerialization.jsonObject(with: data, options: [])) as? [String: Any]
            let loaded = (obj?["loaded"] as? Bool) ?? false
            let rawModel = obj?["model"] as? String
            let model = (rawModel?.isEmpty == false) ? rawModel : nil
            return (true, loaded, model)
        } catch {
            return (false, false, nil)
        }
    }

    public func probeStudio() async -> (reachable: Bool, qwenLoaded: Bool, qwenModel: String?) {
        let url = config.studioURL(path: "/api/status")
        do {
            let (status, data) = try await httpClient.get(url: url, timeout: probeTimeoutSeconds)
            guard status == 200,
                  let obj = (try? JSONSerialization.jsonObject(with: data, options: [])) as? [String: Any],
                  (obj["studio"] as? String) == "ok" else {
                return (false, false, nil)
            }
            let qwen = obj["qwen"] as? [String: Any]
            let qwenLoaded = (qwen?["loaded"] as? Bool) ?? false
            let rawModel = qwen?["model"] as? String
            let qwenModel = (rawModel?.isEmpty == false) ? rawModel : nil
            return (true, qwenLoaded, qwenModel)
        } catch {
            return (false, false, nil)
        }
    }

    // MARK: - Lifecycle

    @discardableResult
    public func startAndEnsureBackends(autoSpawn: Bool = true) async -> BackendHealthStatus {
        isShuttingDown = false
        startupGeneration &+= 1
        let generation = startupGeneration

        async let ttsProbeTask = probeTTS()
        async let studioProbeTask = probeStudio()
        let ttsProbe = await ttsProbeTask
        let studioProbe = await studioProbeTask

        guard !isShuttingDown, !Task.isCancelled, startupGeneration == generation else {
            return healthStatus
        }

        let ttsOwnership: ServiceOwnership
        if ttsProbe.reachable {
            if let existing = ttsProcess, existing.isRunning {
                ttsOwnership = .spawnedByPet(pid: existing.pid)
            } else {
                ttsProcess = nil
                ttsOwnership = .externalPreExisting
            }
        } else if let existing = ttsProcess, existing.isRunning {
            ttsOwnership = .spawnedByPet(pid: existing.pid)
        } else if autoSpawn {
            ttsOwnership = spawnTTSWorker()
        } else {
            ttsProcess = nil
            ttsOwnership = .offline
        }
        healthStatus.tts = ttsOwnership

        var latestStudioProbe = studioProbe
        var studioOwnership: ServiceOwnership
        if studioProbe.reachable {
            if let existing = studioProcess, existing.isRunning {
                studioOwnership = .spawnedByPet(pid: existing.pid)
            } else {
                studioProcess = nil
                studioOwnership = .externalPreExisting
            }
            healthStatus.studio = studioOwnership
        } else if let existing = studioProcess, existing.isRunning {
            studioOwnership = .spawnedByPet(pid: existing.pid)
            healthStatus.studio = studioOwnership
        } else if autoSpawn {
            studioOwnership = spawnStudioServer()
            healthStatus.studio = studioOwnership
            if case .spawnedByPet = studioOwnership, let proc = studioProcess {
                let deadline = nowProvider().addingTimeInterval(max(0.0, studioReadyTimeoutSeconds))
                while !Task.isCancelled && !isShuttingDown && startupGeneration == generation {
                    if !proc.isRunning {
                        studioProcess = nil
                        studioOwnership = .offline
                        healthStatus.studio = .offline
                        break
                    }
                    let polled = await probeStudio()
                    if Task.isCancelled || isShuttingDown || startupGeneration != generation {
                        break
                    }
                    if polled.reachable {
                        latestStudioProbe = polled
                        break
                    }
                    if nowProvider() >= deadline {
                        break
                    }
                    let sleepNs = UInt64(max(0.01, studioPollIntervalSeconds) * 1_000_000_000)
                    let sleeper = Task<Void, Never> {
                        try? await Task.sleep(nanoseconds: sleepNs)
                    }
                    lifecycle.setStartupPollSleep(sleeper)
                    await withTaskCancellationHandler {
                        await sleeper.value
                    } onCancel: {
                        sleeper.cancel()
                    }
                    if startupGeneration == generation {
                        lifecycle.setStartupPollSleep(nil)
                    }
                }
            }
        } else {
            studioProcess = nil
            studioOwnership = .offline
            healthStatus.studio = .offline
        }

        guard !isShuttingDown, !Task.isCancelled, startupGeneration == generation else {
            return healthStatus
        }

        let qwenLoaded = ttsProbe.loaded || latestStudioProbe.qwenLoaded
        let qwenModel = ttsProbe.model ?? latestStudioProbe.qwenModel
        let updated = BackendHealthStatus(
            studio: studioOwnership,
            tts: ttsOwnership,
            qwenLoaded: qwenLoaded,
            qwenModel: qwenModel
        )
        healthStatus = updated
        onHealthChanged?(updated)
        startHealthRefreshLoop()
        return updated
    }

    @discardableResult
    public func refreshHealth() async -> BackendHealthStatus {
        guard !isShuttingDown else { return healthStatus }

        async let ttsProbeTask = probeTTS()
        async let studioProbeTask = probeStudio()
        let ttsProbe = await ttsProbeTask
        let studioProbe = await studioProbeTask

        guard !isShuttingDown else { return healthStatus }

        let nextTTS: ServiceOwnership
        if let proc = ttsProcess, proc.isRunning {
            nextTTS = .spawnedByPet(pid: proc.pid)
        } else {
            ttsProcess = nil
            nextTTS = ttsProbe.reachable ? .externalPreExisting : .offline
        }

        let nextStudio: ServiceOwnership
        if let proc = studioProcess, proc.isRunning {
            nextStudio = .spawnedByPet(pid: proc.pid)
        } else {
            studioProcess = nil
            nextStudio = studioProbe.reachable ? .externalPreExisting : .offline
        }

        let updated = BackendHealthStatus(
            studio: nextStudio,
            tts: nextTTS,
            qwenLoaded: ttsProbe.loaded || studioProbe.qwenLoaded,
            qwenModel: ttsProbe.model ?? studioProbe.qwenModel
        )
        if updated != healthStatus {
            healthStatus = updated
            onHealthChanged?(updated)
        }
        return updated
    }

    /// Safely stops SSE, periodic health polling, and ONLY child processes with `.spawnedByPet` ownership.
    /// Processes marked `.externalPreExisting` (e.g. live `:8790` / `:18761`) receive ZERO signals.
    public func shutdown(graceTimeoutSeconds: TimeInterval = 3.0) async {
        isShuttingDown = true
        startupGeneration &+= 1
        stopSSEStream()
        lifecycle.setHealthTimer(nil)
        lifecycle.setStartupPollSleep(nil)

        var ownedToStop: [any ManagedProcessProtocol] = []
        if let proc = studioProcess, healthStatus.studio != .externalPreExisting {
            ownedToStop.append(proc)
        }
        if let proc = ttsProcess, healthStatus.tts != .externalPreExisting {
            ownedToStop.append(proc)
        }
        studioProcess = nil
        ttsProcess = nil
        let offlineStatus = BackendHealthStatus(studio: .offline, tts: .offline, qwenLoaded: false, qwenModel: nil)
        healthStatus = offlineStatus

        for proc in ownedToStop where proc.isRunning {
            proc.terminate()
        }

        if ownedToStop.contains(where: { $0.isRunning }) {
            let deadline = Date().addingTimeInterval(max(0.0, graceTimeoutSeconds))
            while Date() < deadline && ownedToStop.contains(where: { $0.isRunning }) {
                try? await Task.sleep(nanoseconds: 50_000_000)
            }
            for proc in ownedToStop where proc.isRunning {
                proc.kill()
            }
        }

        onHealthChanged?(offlineStatus)
    }

    private func spawnTTSWorker() -> ServiceOwnership {
        let playgroundDir = config.repoRoot
            .appendingPathComponent("Megumin_Live_Playground", isDirectory: true)
        let executableURL = playgroundDir
            .appendingPathComponent(".venv_qwen/bin/python")
        let logURL = URL(fileURLWithPath: "/tmp/megumin_pet_tts_\(config.ttsPort).log")

        // `worker_qwen.py` reads `QWEN_PORT` from the environment (no CLI `--port` argparse flag).
        var env = Self.sanitizedTTSEnvironment(base: environmentProvider())
        env["QWEN_PORT"] = String(config.ttsPort)
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        if env["QWEN_PRECISION"] == nil {
            env["QWEN_PRECISION"] = "8bit"
        }
        if env["PRELOAD"] == nil {
            env["PRELOAD"] = "1"
        }

        do {
            let proc = try processLauncher.launch(
                executableURL: executableURL,
                arguments: ["-u", "worker_qwen.py"],
                environment: env,
                currentDirectoryURL: playgroundDir,
                logFileURL: logURL
            )
            ttsProcess = proc
            healthStatus.tts = .spawnedByPet(pid: proc.pid)
            return .spawnedByPet(pid: proc.pid)
        } catch {
            ttsProcess = nil
            return .offline
        }
    }

    private func spawnStudioServer() -> ServiceOwnership {
        let studioDir = config.repoRoot
            .appendingPathComponent("Megumin_Live2D_Studio", isDirectory: true)
        let executableURL = studioDir.appendingPathComponent("start.sh")
        let logURL = URL(fileURLWithPath: "/tmp/megumin_pet_studio_\(config.studioPort).log")

        var env = environmentProvider()
        env["STUDIO_PORT"] = String(config.studioPort)
        env["VIDEO_ASR_PORT"] = String(config.videoASRPort)
        env["MEGUMIN_VIDEO_ASR_PORT"] = String(config.videoASRPort)
        env["QWEN_PORT"] = String(config.ttsPort)

        do {
            let proc = try processLauncher.launch(
                executableURL: executableURL,
                arguments: [
                    "--host", "127.0.0.1",
                    "--port", "\(config.studioPort)",
                    "--worker-port", "\(config.ttsPort)",
                ],
                environment: env,
                currentDirectoryURL: studioDir,
                logFileURL: logURL
            )
            studioProcess = proc
            healthStatus.studio = .spawnedByPet(pid: proc.pid)
            return .spawnedByPet(pid: proc.pid)
        } catch {
            studioProcess = nil
            return .offline
        }
    }

    private func startHealthRefreshLoop() {
        let interval = max(1.0, healthRefreshIntervalSeconds)
        let task = Task { [weak self] in
            while !Task.isCancelled {
                let ns = UInt64(interval * 1_000_000_000)
                try? await Task.sleep(nanoseconds: ns)
                guard !Task.isCancelled, let self else { break }
                _ = await self.refreshHealth()
            }
        }
        lifecycle.setHealthTimer(task)
    }

    // MARK: - SSE Stream (Plan A)

    public func startSSEStream() {
        guard !lifecycle.hasSSETask else { return }
        isShuttingDown = false

        let cfg = URLSessionConfiguration.ephemeral
        cfg.connectionProxyDictionary = [:]
        cfg.waitsForConnectivity = false
        cfg.requestCachePolicy = .reloadIgnoringLocalCacheData
        cfg.timeoutIntervalForRequest = 30.0
        cfg.timeoutIntervalForResource = 0
        let session = URLSession(configuration: cfg)
        let streamURL = config.sseStreamURL
        let backoffs = Self.sseReconnectBackoffSeconds

        let task = Task.detached(priority: .utility) { [weak self] in
            var backoffIndex = 0
            while !Task.isCancelled {
                guard let supervisor = self else { break }
                var request = URLRequest(
                    url: streamURL,
                    cachePolicy: .reloadIgnoringLocalCacheData,
                    timeoutInterval: 30.0
                )
                request.httpMethod = "GET"
                request.setValue("text/event-stream", forHTTPHeaderField: "Accept")
                request.setValue("no-cache", forHTTPHeaderField: "Cache-Control")
                if let lastId = await supervisor.currentLastEventId(), !lastId.isEmpty {
                    request.setValue(lastId, forHTTPHeaderField: "Last-Event-ID")
                }

                do {
                    let (bytes, response) = try await session.bytes(for: request)
                    guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                        throw PetHTTPError.invalidResponse
                    }
                    backoffIndex = 0
                    await supervisor.setSSEConnected(true)

                    var parser = SSELineParser()
                    var lineBytes: [UInt8] = []
                    lineBytes.reserveCapacity(512)

                    for try await byte in bytes {
                        if Task.isCancelled { break }
                        if byte == 0x0A {
                            let line = String(decoding: lineBytes, as: UTF8.self)
                            lineBytes.removeAll(keepingCapacity: true)
                            if let envelope = parser.feedLine(line) {
                                backoffIndex = 0
                                await supervisor.processSSEEnvelope(envelope)
                            }
                        } else if lineBytes.count < BackendSupervisor.maxSSELineBytes {
                            lineBytes.append(byte)
                        }
                    }

                    if !Task.isCancelled {
                        if !lineBytes.isEmpty {
                            let tail = String(decoding: lineBytes, as: UTF8.self)
                            if let envelope = parser.feedLine(tail) {
                                await supervisor.processSSEEnvelope(envelope)
                            }
                        }
                        if let envelope = parser.flush() {
                            await supervisor.processSSEEnvelope(envelope)
                        }
                    }
                } catch {
                    if Task.isCancelled { break }
                }

                await supervisor.setSSEConnected(false)
                if Task.isCancelled { break }
                let delay = backoffs[min(backoffIndex, backoffs.count - 1)]
                backoffIndex = min(backoffIndex + 1, backoffs.count - 1)
                try? await Task.sleep(nanoseconds: UInt64(delay * 1_000_000_000))
            }
            if let supervisor = self {
                await supervisor.setSSEConnected(false)
            }
        }

        lifecycle.setSSE(task: task, session: session)
    }

    public func stopSSEStream() {
        lifecycle.stopSSE()
        isSSEConnected = false
    }

    private func currentLastEventId() -> String? {
        lastEventId
    }

    private func setSSEConnected(_ connected: Bool) {
        isSSEConnected = connected
    }

    /// Processes a single parsed SSE envelope across all 18 frozen `SSEEventType` cases.
    /// Exposed publicly for deterministic offline unit testing.
    public func processSSEEnvelope(_ envelope: SSEEnvelope) async {
        if let seq = envelope.seq {
            // Reconnect sends an authoritative snapshot before history. Replay
            // must not downgrade settings, ownership or the next resume cursor.
            let previous = lastEventId.flatMap(Int.init)
            if envelope.typedEvent == .snapshot {
                if let previous, seq < previous {
                    // The server restarted and has a new sequence space.
                    lastReleasedLeaseEpoch = nil
                    hasReleasedNilEpoch = false
                    localL3Audio = nil
                    currentLease = nil
                }
                lastEventId = String(seq)
            } else if let previous, seq <= previous {
                switch envelope.typedEvent {
                case .settingsChanged, .audioLeaseChanged, .costumeChanged, .timerUpdated, .memoryUpdated:
                    return
                case .proactiveUtterance:
                    guard envelope.decodePayload(ProactiveUtterancePayload.self)?.phase == "cancel" else { return }
                default:
                    break // Keep discrete turn and action notifications.
                }
            } else {
                lastEventId = String(seq)
            }
        }

        switch envelope.typedEvent {
        case .snapshot:
            if let state = envelope.decodePayload(SharedSyncState.self) {
                currentSyncState = state
                onSyncStateChanged?(state)
                if let pending = state.pendingL2Confirm {
                    let isPending = (pending.status == nil || pending.status == "pending")
                    updateBusyState { $0.hasPendingL2Confirm = isPending }
                } else {
                    updateBusyState { $0.hasPendingL2Confirm = false }
                }
                if let lease = state.audioLease {
                    await handleObservedLease(lease)
                }
            }

        case .costumeChanged:
            let wrapper = envelope.decodePayload(CostumeChangedPayload.self)
            let direct = wrapper?.costumeState ?? envelope.decodePayload(CostumeState.self)
            if let costume = direct {
                var next = currentSyncState ?? SharedSyncState()
                next.costumeState = costume
                currentSyncState = next
                onSyncStateChanged?(next)
            }

        case .settingsChanged:
            if let patch = envelope.decodePayload(SettingsChangedPayload.self) {
                var next = currentSyncState ?? SharedSyncState()
                var modified = false
                if let v = patch.modelProfile { next.modelProfile = v; modified = true }
                if let v = patch.voiceLangMode { next.voiceLangMode = v; modified = true }
                if let v = patch.screenMode { next.screenMode = v; modified = true }
                if let v = patch.globalMuted { next.globalMuted = v; modified = true }
                if let v = patch.petFocusMode { next.petFocusMode = v; modified = true }
                if let v = patch.fullscreenVoicePolicy { next.fullscreenVoicePolicy = v; modified = true }
                if modified {
                    currentSyncState = next
                    onSyncStateChanged?(next)
                }
            }

        case .audioLeaseChanged:
            if let payload = envelope.decodePayload(AudioLeaseChangedPayload.self),
               let lease = payload.audioLease {
                await handleObservedLease(lease)
            }

        case .turnStarted, .turnTransition, .turnToolStatus, .turnSegment:
            localL3Audio = nil
            updateBusyState { $0.isStreamingTurn = true }

        case .turnDone:
            localL3Audio = nil
            let done = envelope.decodePayload(TurnDonePayload.self)
            let now = nowProvider()
            updateBusyState { state in
                state.isStreamingTurn = false
                if done?.awaitingConfirmation == true {
                    state.hasPendingL2Confirm = true
                } else {
                    state.lastInteractionEndedAt = now
                }
            }

        case .turnInterrupted:
            localL3Audio = nil
            let interrupted = envelope.decodePayload(TurnInterruptedPayload.self)
            let now = nowProvider()
            let cancelledAny = !(interrupted?.cancelledConfirmIds ?? []).isEmpty
            updateBusyState { state in
                state.isStreamingTurn = false
                state.isSpeaking = false
                state.speakingStartedAt = nil
                if cancelledAny {
                    state.hasPendingL2Confirm = false
                }
                state.lastInteractionEndedAt = now
            }
            if cancelledAny, var next = currentSyncState, next.pendingL2Confirm != nil {
                next.pendingL2Confirm = nil
                currentSyncState = next
                onSyncStateChanged?(next)
            }

        case .l2ConfirmRequired:
            localL3Audio = nil
            let wrapper = envelope.decodePayload(L2ConfirmRequiredWrapper.self)
            let confirm = wrapper?.confirm ?? envelope.decodePayload(PendingL2Confirm.self)
            if let confirm {
                var next = currentSyncState ?? SharedSyncState()
                next.pendingL2Confirm = confirm
                currentSyncState = next
                onSyncStateChanged?(next)
            }
            updateBusyState { $0.hasPendingL2Confirm = true }

        case .l2ConfirmResolved:
            localL3Audio = nil
            if var next = currentSyncState, next.pendingL2Confirm != nil {
                next.pendingL2Confirm = nil
                currentSyncState = next
                onSyncStateChanged?(next)
            }
            let now = nowProvider()
            updateBusyState { state in
                state.hasPendingL2Confirm = false
                state.lastInteractionEndedAt = now
            }

        case .timerUpdated:
            if let obj = (try? JSONSerialization.jsonObject(with: envelope.payloadData, options: [])) as? [String: Any],
               let count = (obj["active_timers_count"] as? NSNumber)?.intValue {
                var next = currentSyncState ?? SharedSyncState()
                next.activeTimersCount = count
                currentSyncState = next
                onSyncStateChanged?(next)
            }

        case .timerFired:
            _ = envelope.decodePayload(TimerFiredPayload.self)

        case .proactiveUtterance:
            guard let message = envelope.decodePayload(ProactiveUtterancePayload.self) else { break }
            // Generation end is independent of playback. Keep ownership through
            // the final falling edge, even when done arrived before any sound.
            if message.phase == "prefetch" || message.phase == "stream_done" { break }
            if message.phase == "cancel" {
                if let id = message.utteranceId, localL3Audio?.utteranceId == id {
                    localL3Audio = nil
                }
                break
            }
            if let expiry = message.expiresAt, expiry < nowProvider().timeIntervalSince1970 { break }
            if let epoch = message.leaseEpoch, let live = currentLease?.leaseEpoch, epoch < live { break }
            if currentSyncState?.screenMode == "L3", message.source == "screen_proactive" {
                if message.shouldSpeak == true && message.audioTargetClientId == config.webClientId,
                   currentLease == nil || currentLease?.ownerClientId == config.webClientId {
                    localL3Audio = message
                    // WKWebView and native SSE can arrive in either order.
                    if busyState.isSpeaking, let id = message.utteranceId, playingUtteranceID == id,
                       playingLease == message.leaseEpoch {
                        playingL3Audio = true
                    }
                } else if message.shouldSpeak == true {
                    localL3Audio = nil
                }
            } else {
                localL3Audio = nil
                let now = nowProvider()
                updateBusyState { $0.lastInteractionEndedAt = now }
            }

        case .screenCaptureRequested:
            if let payload = envelope.decodePayload(ScreenCaptureRequestedPayload.self) {
                onScreenCaptureRequested?(payload)
            }

        case .eventkitActionRequested:
            if let payload = envelope.decodePayload(EventKitActionRequestedPayload.self) {
                onEventKitActionRequested?(payload)
            }

        case .memoryUpdated:
            if let obj = (try? JSONSerialization.jsonObject(with: envelope.payloadData, options: [])) as? [String: Any],
               let epoch = ((obj["ltm_epoch"] ?? obj["memory_epoch"]) as? NSNumber)?.intValue {
                var next = currentSyncState ?? SharedSyncState()
                next.ltmEpoch = epoch
                currentSyncState = next
                onSyncStateChanged?(next)
            }

        case nil:
            break
        }

        onSSEEvent?(envelope)
    }

    private func handleObservedLease(_ lease: AudioLeaseState) async {
        currentLease = lease
        if currentSyncState != nil {
            currentSyncState?.audioLease = lease
        }
        onAudioLeaseChanged?(lease)

        guard lease.ownerClientId == config.sseClientId else {
            hasReleasedNilEpoch = false
            return
        }

        if let epoch = lease.leaseEpoch {
            hasReleasedNilEpoch = false
            guard epoch != lastReleasedLeaseEpoch else { return }
            lastReleasedLeaseEpoch = epoch
        } else {
            guard !hasReleasedNilEpoch else { return }
            hasReleasedNilEpoch = true
        }

        _ = await acquireOrRenewLease(
            clientId: config.sseClientId,
            clientKind: config.sseClientKind,
            action: "release",
            reason: "native_bridge_non_audio"
        )
    }

    /// Called when `WKWebView`'s `?mode=pet` signals `petReady`. Acquires the audio lease for
    /// `config.webClientId` (`"pet-main"`) only if currently unowned or held by the native bridge.
    public func handlePetWebReady() async {
        let owner = currentLease?.ownerClientId
        if owner == nil || owner?.isEmpty == true || owner == config.sseClientId {
            _ = await acquireOrRenewLease(
                clientId: config.webClientId,
                clientKind: "pet",
                action: "acquire",
                reason: "pet_ready"
            )
        }
    }

    // MARK: - REST Helpers

    public func fetchSyncState() async -> SharedSyncState? {
        let url = config.studioURL(path: "/api/sync/state")
        do {
            let (status, data) = try await httpClient.get(url: url, timeout: 5.0)
            guard status == 200 else { return nil }
            let state = try JSONDecoder().decode(SharedSyncState.self, from: data)
            currentSyncState = state
            onSyncStateChanged?(state)
            if let lease = state.audioLease {
                await handleObservedLease(lease)
            }
            return state
        } catch {
            return nil
        }
    }

    public func postSyncState(_ patch: sending [String: Any]) async -> SharedSyncState? {
        var body = patch
        if body["client_id"] == nil {
            body["client_id"] = config.webClientId
        }
        guard JSONSerialization.isValidJSONObject(body),
              let bodyData = try? JSONSerialization.data(withJSONObject: body, options: []) else {
            return nil
        }
        let url = config.studioURL(path: "/api/sync/state")
        do {
            let (status, data) = try await httpClient.postJSON(url: url, bodyData: bodyData, timeout: 5.0)
            guard status == 200 else { return nil }
            let state = try JSONDecoder().decode(SharedSyncState.self, from: data)
            currentSyncState = state
            onSyncStateChanged?(state)
            return state
        } catch {
            return nil
        }
    }

    public func postActivity(
        userTyping: Bool? = nil,
        hostIdleSeconds: Double? = nil,
        audioPlaying: Bool? = nil,
        utteranceID: String? = nil,
        leaseEpoch: Int? = nil,
        observationID: String? = nil
    ) async {
        if audioPlaying == false, let id = utteranceID, let playing = playingUtteranceID,
           busyState.isSpeaking && (playing != id || (leaseEpoch != nil && playingLease != leaseEpoch)) {
            return // Delayed stop from a superseded lease or utterance.
        }
        if userTyping != nil || audioPlaying != nil {
            let now = nowProvider()
            updateBusyState { state in
                if let userTyping {
                    state.isUserTyping = userTyping
                }
                if let audioPlaying {
                    let wasSpeaking = state.isSpeaking
                    state.isSpeaking = audioPlaying
                    if audioPlaying {
                        if !wasSpeaking || state.speakingStartedAt == nil
                            || (utteranceID != nil && (playingUtteranceID != utteranceID || playingLease != leaseEpoch)) {
                            state.speakingStartedAt = now
                            playingUtteranceID = utteranceID
                            playingLease = leaseEpoch
                            let fromNative = localL3Audio != nil
                                && (utteranceID == nil || localL3Audio?.utteranceId == utteranceID)
                                && (leaseEpoch == nil || localL3Audio?.leaseEpoch == leaseEpoch)
                                && (localL3Audio?.expiresAt ?? .infinity) >= now.timeIntervalSince1970
                            // The web client can finish before the native SSE
                            // connection delivers its first utterance event.
                            // Join the local request and the current lease. Never
                            // move or clear an earlier user interaction timestamp.
                            let fromBridge = currentSyncState?.screenMode == "L3"
                                && !state.isStreamingTurn && !state.hasPendingL2Confirm && !state.isUserTyping
                                && utteranceID?.isEmpty == false && (leaseEpoch ?? 0) > 0
                                && currentLease?.ownerClientId == config.webClientId
                                && currentLease?.leaseEpoch == leaseEpoch
                                && (currentLease?.leaseExpiresAt ?? .infinity) >= now.timeIntervalSince1970
                                && observationID.map { L3Diagnostics.shared.isCurrent($0) } == true
                            playingL3Audio = fromNative || fromBridge
                        }
                    } else {
                        state.speakingStartedAt = nil
                        if wasSpeaking && !playingL3Audio {
                            state.lastInteractionEndedAt = now
                        }
                        playingUtteranceID = nil
                        playingLease = nil
                        playingL3Audio = false
                    }
                }
            }
        }

        var body: [String: Any] = ["client_id": config.webClientId]
        if let userTyping {
            body["user_typing"] = userTyping
        }
        if let hostIdleSeconds, hostIdleSeconds.isFinite {
            body["host_idle_seconds"] = max(0.0, hostIdleSeconds)
        }
        if let audioPlaying {
            body["audio_playing"] = audioPlaying
        }

        guard let bodyData = try? JSONSerialization.data(withJSONObject: body, options: []) else {
            return
        }
        let url = config.studioURL(path: "/api/sync/activity")
        _ = try? await httpClient.postJSON(url: url, bodyData: bodyData, timeout: 3.0)
    }

    public func acquireOrRenewLease(
        clientId: String? = nil,
        clientKind: String? = nil,
        action: String,
        reason: String
    ) async -> (Int, AudioLeaseState?) {
        let cid = clientId ?? config.webClientId
        let kind: String
        if let clientKind {
            kind = clientKind
        } else if cid == config.sseClientId {
            kind = config.sseClientKind
        } else if cid == config.webClientId || cid.hasPrefix("pet-") {
            kind = "pet"
        } else {
            kind = "studio"
        }

        let payload = LeaseRequestPayload(clientId: cid, clientKind: kind, action: action, reason: reason)
        guard let bodyData = try? JSONEncoder().encode(payload) else {
            return (0, nil)
        }
        let url = config.studioURL(path: "/api/sync/lease")
        do {
            let (status, data) = try await httpClient.postJSON(url: url, bodyData: bodyData, timeout: 5.0)
            let lease = (try? JSONDecoder().decode(LeaseResponsePayload.self, from: data))?.audioLease
            if let lease, status == 200 || status == 409 {
                currentLease = lease
                if currentSyncState != nil {
                    currentSyncState?.audioLease = lease
                }
                onAudioLeaseChanged?(lease)
            }
            return (status, lease)
        } catch {
            return (0, nil)
        }
    }

    public func resetLocalActivityBusyState() {
        localL3Audio = nil
        updateBusyState { state in
            state.isSpeaking = false
            state.speakingStartedAt = nil
            state.isUserTyping = false
        }
    }

    private func updateBusyState(_ mutate: (inout PetBusyState) -> Void) {
        var next = busyState
        mutate(&next)
        if next != busyState {
            busyState = next
            onBusyStateChanged?(next)
        }
    }
}

// MARK: - Private Wire Decoders/Encoders

private struct LeaseRequestPayload: Encodable, Sendable {
    let clientId: String
    let clientKind: String
    let action: String
    let reason: String

    enum CodingKeys: String, CodingKey {
        case clientId = "client_id"
        case clientKind = "client_kind"
        case action
        case reason
    }
}

private struct LeaseResponsePayload: Decodable, Sendable {
    let audioLease: AudioLeaseState?

    enum CodingKeys: String, CodingKey {
        case audioLease = "audio_lease"
    }
}

private struct CostumeChangedPayload: Decodable, Sendable {
    let costumeState: CostumeState?

    enum CodingKeys: String, CodingKey {
        case costumeState = "costume_state"
    }
}

private struct SettingsChangedPayload: Decodable, Sendable {
    let modelProfile: String?
    let voiceLangMode: String?
    let screenMode: String?
    let globalMuted: Bool?
    let petFocusMode: String?
    let fullscreenVoicePolicy: FullscreenVoicePolicy?

    enum CodingKeys: String, CodingKey {
        case modelProfile = "model_profile"
        case voiceLangMode = "voice_lang_mode"
        case screenMode = "screen_mode"
        case globalMuted = "global_muted"
        case petFocusMode = "pet_focus_mode"
        case fullscreenVoicePolicy = "fullscreen_voice_policy"
    }
}

private struct TurnDonePayload: Decodable, Sendable {
    let awaitingConfirmation: Bool?

    enum CodingKeys: String, CodingKey {
        case awaitingConfirmation = "awaiting_confirmation"
    }
}

private struct TurnInterruptedPayload: Decodable, Sendable {
    let cancelledConfirmIds: [String]?

    enum CodingKeys: String, CodingKey {
        case cancelledConfirmIds = "cancelled_confirm_ids"
    }
}

private struct L2ConfirmRequiredWrapper: Decodable, Sendable {
    let confirm: PendingL2Confirm?
}
