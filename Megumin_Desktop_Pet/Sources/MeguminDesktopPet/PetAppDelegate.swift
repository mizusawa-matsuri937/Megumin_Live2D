import AppKit
import CoreGraphics
import Darwin
import Foundation

/// Thread-safe one-shot latch coordinating graceful AppKit termination with the off-main-thread
/// safety timeout so `reply(toApplicationShouldTerminate:)` and `Darwin._exit(0)` never race.
public final class TerminationCompletionLatch: @unchecked Sendable {
    private let lock = NSLock()
    private var completed: Bool = false

    public init() {}

    public var isCompleted: Bool {
        lock.lock()
        defer { lock.unlock() }
        return completed
    }

    /// Atomically marks the latch completed. Returns `true` strictly for the first caller.
    @discardableResult
    public func tryComplete() -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard !completed else { return false }
        completed = true
        return true
    }
}

/// Thread-safe holder storing background shutdown actor references, signal sources, and the
/// off-main-thread safety timer so `beginGracefulShutdown()` can run idempotently from any
/// thread (including `SIGINT`/`SIGTERM` dispatch sources) without crossing `MainActor` or
/// assuming main-actor isolation.
private final class ShutdownStateBox: @unchecked Sendable {
    struct Snapshot: Sendable {
        let perception: ScreenPerceptionEngine?
        let eventKit: EventKitBridgeService?
        let supervisor: BackendSupervisor?
        let guardLock: SingleInstanceGuard?
        let latch: TerminationCompletionLatch
    }

    private let lock = NSLock()
    private var started: Bool = false
    private var completed: Bool = false
    private var perception: ScreenPerceptionEngine?
    private var eventKit: EventKitBridgeService?
    private var supervisor: BackendSupervisor?
    private var singleInstanceGuard: SingleInstanceGuard?
    private var signalSources: [any DispatchSourceSignal] = []
    private var safetyWorkItem: DispatchWorkItem?
    private var latch: TerminationCompletionLatch?

    var isStarted: Bool {
        lock.lock()
        defer { lock.unlock() }
        return started || completed
    }

    func registerGuard(_ guardLock: SingleInstanceGuard?) {
        lock.lock()
        singleInstanceGuard = guardLock
        lock.unlock()
    }

    func registerServices(
        perception: ScreenPerceptionEngine,
        eventKit: EventKitBridgeService,
        supervisor: BackendSupervisor
    ) {
        lock.lock()
        self.perception = perception
        self.eventKit = eventKit
        self.supervisor = supervisor
        lock.unlock()
    }

    func setSignalSources(_ sources: [any DispatchSourceSignal]) {
        lock.lock()
        let old = signalSources
        signalSources = sources
        lock.unlock()
        for source in old {
            source.cancel()
        }
    }

    func cancelSignalSources() {
        setSignalSources([])
    }

    /// Transitions `started` from `false` to `true` exactly once, cancelling signal sources and
    /// scheduling the off-main-thread fallback `Darwin._exit(0)` timer.
    func tryStart(timeout: TimeInterval) -> Snapshot? {
        let newLatch = TerminationCompletionLatch()
        lock.lock()
        guard !started, !completed else {
            lock.unlock()
            return nil
        }
        started = true
        latch = newLatch
        let guardLock = singleInstanceGuard
        let snap = Snapshot(
            perception: perception,
            eventKit: eventKit,
            supervisor: supervisor,
            guardLock: guardLock,
            latch: newLatch
        )
        let sourcesToCancel = signalSources
        signalSources = []
        let item = DispatchWorkItem {
            guard newLatch.tryComplete() else { return }
            guardLock?.release()
            Darwin._exit(0)
        }
        safetyWorkItem = item
        lock.unlock()

        for source in sourcesToCancel {
            source.cancel()
        }
        DispatchQueue.global(qos: .userInitiated).asyncAfter(
            deadline: .now() + timeout,
            execute: item
        )
        return snap
    }

    func markCompletedAndReleaseAll() {
        lock.lock()
        completed = true
        let item = safetyWorkItem
        safetyWorkItem = nil
        let activeLatch = latch
        let sources = signalSources
        signalSources = []
        let guardLock = singleInstanceGuard
        singleInstanceGuard = nil
        perception = nil
        eventKit = nil
        supervisor = nil
        lock.unlock()

        _ = activeLatch?.tryComplete()
        item?.cancel()
        for source in sources {
            source.cancel()
        }
        guardLock?.release()
    }
}

/// Per-port advisory file lock ensuring two pet instances cannot attach to the same Studio port
/// while allowing independent ports (e.g. `:8790` production and `:8791` verification) to coexist.
public final class SingleInstanceGuard: @unchecked Sendable {
    public let port: Int
    public let lockFilePath: String

    private let stateLock = NSLock()
    private var fileDescriptor: Int32 = -1

    public init(port: Int, directory: URL = URL(fileURLWithPath: "/tmp", isDirectory: true)) {
        self.port = port
        self.lockFilePath = directory
            .appendingPathComponent("megumin_desktop_pet_\(port).lock")
            .path
    }

    deinit {
        release()
    }

    public var isHeld: Bool {
        stateLock.lock()
        defer { stateLock.unlock() }
        return fileDescriptor >= 0
    }

    @discardableResult
    public func tryAcquire() -> Bool {
        stateLock.lock()
        defer { stateLock.unlock() }

        if fileDescriptor >= 0 {
            return true
        }

        // Atomically acquire an exclusive BSD flock(2)-compatible lock without blocking.
        let fd = Darwin.open(lockFilePath, O_CREAT | O_RDWR | O_EXLOCK | O_NONBLOCK, mode_t(0o600))
        guard fd >= 0 else {
            return false
        }

        // Record PID for operator diagnostics without unlinking on release (avoids flock inode races).
        _ = Darwin.ftruncate(fd, 0)
        _ = Darwin.lseek(fd, 0, SEEK_SET)
        let pidText = "\(getpid())\n"
        pidText.withCString { ptr in
            _ = Darwin.write(fd, ptr, strlen(ptr))
        }

        fileDescriptor = fd
        return true
    }

    public func release() {
        stateLock.lock()
        defer { stateLock.unlock() }

        guard fileDescriptor >= 0 else { return }
        _ = Darwin.close(fileDescriptor)
        fileDescriptor = -1
    }
}

@MainActor
public final class PetAppDelegate: NSObject, NSApplicationDelegate {
    private static let hidIdleReportIntervalSeconds: TimeInterval = 15.0
    private nonisolated static let terminationSafetyTimeoutSeconds: TimeInterval = 4.5

    public let config: PetRuntimeConfig
    private let environment: [String: String]

    /// Mandatory per-entry high-token confirmation handler invoked when entering `.L4` from another mode.
    /// Re-clicking `.L4` while already in `.L4` skips the modal alert and nudges super mode instead.
    /// Never offers a "don't ask again" skip; returns `true` only when the user explicitly confirms.
    public var superModeConfirmationHandler: @MainActor () -> Bool = {
        PetAppDelegate.presentDefaultSuperModeConfirmationAlert()
    }
    public var externalURLOpener: @MainActor (URL) -> Void = { url in
        _ = NSWorkspace.shared.open(url)
    }
    public var clipboardImageExtractor: @MainActor () -> ClipboardImagePasteResult = {
        PetClipboardImageExtractor.extractImages(from: .general)
    }

    private var singleInstanceGuard: SingleInstanceGuard?
    private var bridge: PetWebBridge?
    private var panelController: PetPanelController?
    private var regionCapture: RegionCaptureOverlayController?
    private var statusBar: StatusBarController?
    private var supervisor: BackendSupervisor?
    private var eventKit: EventKitBridgeService?
    private var habitAggregator: HabitDigestAggregator?
    private var perception: ScreenPerceptionEngine?

    private let shutdownState = ShutdownStateBox()
    private var launchTask: Task<Void, Never>?
    private var hidIdleReporterTask: Task<Void, Never>?
    private var perceptionSyncTask: Task<Void, Never>?
    private var transparencyProbeTask: Task<Void, Never>?
    private var perceptionSyncGeneration: UInt64 = 0
    private var pendingPerceptionMode: ScreenWatchMode?
    private var pendingPerceptionPolicy: FullscreenVoicePolicy?
    private var pendingL3Budget: L3ObservationBudget?
    private var pendingL3Profile: String?
    private var pendingL3VideoAudioCaption: Bool?
    private var lastKnownScreenMode: ScreenWatchMode?
    private var screenModeActionGeneration: UInt64 = 0
    private var isProbingScreenPermission: Bool = false
    private var lastPermissionAlertAt: Date?
    private var regionCaptureGeneration: UInt64 = 0
    private var wasStudioOnline: Bool = false
    private var isTerminating: Bool = false
    private var hasCompletedCleanup: Bool = false
    private var awaitingTerminateReply: Bool = false
    private weak var pendingTerminateSender: NSApplication?

    public init(
        config: PetRuntimeConfig = .fromEnvironment(),
        environment: [String: String] = ProcessInfo.processInfo.environment
    ) {
        self.config = config
        self.environment = environment
        super.init()
    }

    public func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)

        if !config.allowMultipleInstances {
            let guardLock = SingleInstanceGuard(port: config.studioPort)
            guard guardLock.tryAcquire() else {
                let msg = "MeguminDesktopPet: another instance already owns Studio port \(config.studioPort); exiting.\n"
                if let data = msg.data(using: .utf8) {
                    FileHandle.standardError.write(data)
                }
                NSApp.terminate(nil)
                return
            }
            singleInstanceGuard = guardLock
            shutdownState.registerGuard(guardLock)
        }

        let httpClient = URLSessionPetHTTPClient()
        let bridge = PetWebBridge(config: config)
        let isolatedDefaults = config.makeUserDefaults()
        let panelController = PetPanelController(
            config: config,
            scriptHandler: bridge.makeWeakHandler(),
            navigationDelegate: bridge,
            uiDelegate: bridge,
            userDefaults: isolatedDefaults
        )
        bridge.webView = panelController.webView

        // Region capture and automatic watch share one system consent request.
        let captureProvider = SystemScreenCaptureProvider()
        let regionCapture = RegionCaptureOverlayController(permissionProvider: captureProvider)
        let statusBar = StatusBarController(
            config: config,
            isAlwaysOnTop: panelController.isAlwaysOnTop,
            isResizeModeActive: panelController.isResizeModeActive
        )
        let supervisor = BackendSupervisor(config: config, httpClient: httpClient)
        let eventKit = EventKitBridgeService(config: config, httpClient: httpClient)
        let habitAggregator = HabitDigestAggregator(config: config, httpClient: httpClient)
        let perception = ScreenPerceptionEngine(config: config, httpClient: httpClient, captureProvider: captureProvider)

        self.bridge = bridge
        self.panelController = panelController
        self.regionCapture = regionCapture
        self.statusBar = statusBar
        self.supervisor = supervisor
        self.eventKit = eventKit
        self.habitAggregator = habitAggregator
        self.perception = perception
        shutdownState.registerServices(
            perception: perception,
            eventKit: eventKit,
            supervisor: supervisor
        )
        installSignalSources()

        wireMainActorCallbacks(
            bridge: bridge,
            panelController: panelController,
            regionCapture: regionCapture,
            statusBar: statusBar,
            supervisor: supervisor
        )

        statusBar.setupStatusItem()

        let autoSpawn = Self.shouldAutoSpawnBackends(environment)
        launchTask = Task { @MainActor [weak self] in
            guard let self else { return }
            await self.bootstrapServices(
                supervisor: supervisor,
                eventKit: eventKit,
                habitAggregator: habitAggregator,
                perception: perception,
                autoSpawn: autoSpawn
            )
        }
    }

    public func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        false
    }

    public func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        let hasRuntimeComponents = supervisor != nil || panelController != nil || statusBar != nil
            || perception != nil || eventKit != nil || regionCapture != nil
        if hasCompletedCleanup || !hasRuntimeComponents {
            isTerminating = true
            hasCompletedCleanup = true
            cancelMainActorTasksForShutdown()
            shutdownState.markCompletedAndReleaseAll()
            singleInstanceGuard?.release()
            singleInstanceGuard = nil
            return .terminateNow
        }

        isTerminating = true
        awaitingTerminateReply = true
        pendingTerminateSender = sender
        cancelMainActorTasksForShutdown()
        beginGracefulShutdown()
        return .terminateLater
    }

    public func applicationWillTerminate(_ notification: Notification) {
        cancelMainActorTasksForShutdown()
        shutdownState.markCompletedAndReleaseAll()
        singleInstanceGuard?.release()
        singleInstanceGuard = nil
    }

    /// Idempotent, thread-safe entry point for two-phase graceful shutdown (`SIGTERM`, `SIGINT`,
    /// menu `.quit`, and `applicationShouldTerminate`). Stops background actors off-main first,
    /// then completes AppKit teardown on `@MainActor` before calling `NSApp.terminate(nil)`
    /// (which returns `.terminateNow`) or replying to a pending `applicationShouldTerminate`.
    public nonisolated func beginGracefulShutdown() {
        guard let snapshot = shutdownState.tryStart(timeout: Self.terminationSafetyTimeoutSeconds) else {
            return
        }

        Task { @MainActor [weak self] in
            guard let self else { return }
            self.isTerminating = true
            self.cancelMainActorTasksForShutdown()
        }

        Task.detached(priority: .userInitiated) { [weak self] in
            if let perception = snapshot.perception {
                await perception.stop()
            }
            if let eventKit = snapshot.eventKit {
                await eventKit.stop()
            }
            if let supervisor = snapshot.supervisor {
                await supervisor.clearCallbacks()
                await supervisor.shutdown()
            }

            Task { @MainActor [weak self] in
                if let self {
                    self.completeGracefulShutdownOnMain(latch: snapshot.latch)
                } else if snapshot.latch.tryComplete() {
                    snapshot.guardLock?.release()
                    NSApp?.terminate(nil)
                }
            }
        }
    }

    private func cancelMainActorTasksForShutdown() {
        launchTask?.cancel()
        launchTask = nil
        hidIdleReporterTask?.cancel()
        hidIdleReporterTask = nil
        perceptionSyncGeneration &+= 1
        perceptionSyncTask?.cancel()
        perceptionSyncTask = nil
        pendingPerceptionMode = nil
        pendingPerceptionPolicy = nil
        pendingL3VideoAudioCaption = nil
        screenModeActionGeneration &+= 1
        isProbingScreenPermission = false
        transparencyProbeTask?.cancel()
        transparencyProbeTask = nil
        regionCaptureGeneration &+= 1
        panelController?.suppressOutsideClick = false
        regionCapture?.cancel()
        shutdownState.cancelSignalSources()
    }

    private func completeGracefulShutdownOnMain(latch: TerminationCompletionLatch) {
        guard !hasCompletedCleanup else { return }
        isTerminating = true
        cancelMainActorTasksForShutdown()
        panelController?.shutdown()
        statusBar?.teardownStatusItem()
        singleInstanceGuard?.release()
        singleInstanceGuard = nil
        hasCompletedCleanup = true
        shutdownState.markCompletedAndReleaseAll()
        _ = latch.tryComplete()

        if awaitingTerminateReply {
            awaitingTerminateReply = false
            let sender = pendingTerminateSender
            pendingTerminateSender = nil
            Self.replyAndWake(app: sender ?? NSApp)
        } else {
            // Cleanup already completed; `applicationShouldTerminate` returns `.terminateNow`
            // immediately with no nested `.terminateLater` runloop or GCD main-queue deadlock.
            NSApp?.terminate(nil)
        }
    }

    // MARK: - Wiring & Bootstrap

    private func wireMainActorCallbacks(
        bridge: PetWebBridge,
        panelController: PetPanelController,
        regionCapture: RegionCaptureOverlayController,
        statusBar: StatusBarController,
        supervisor: BackendSupervisor
    ) {
        bridge.onPetReady = { [weak self, weak supervisor] _, _ in
            if let self, let layout = self.panelController?.currentLayout {
                _ = self.bridge?.sendViewportLayoutChanged(layout)
            }
            self?.scheduleTransparencyProbeIfConfigured()
            guard let supervisor else { return }
            Task {
                await supervisor.handlePetWebReady()
            }
        }
        bridge.onAlphaMaskUpdate = { [weak self] payload in
            _ = self?.panelController?.handleAlphaMaskUpdate(payload)
        }
        bridge.onInputFocusChanged = { [weak self] focused in
            self?.panelController?.setInputFocused(focused)
        }
        bridge.onPlaybackActivity = { [weak supervisor] userTyping, audioPlaying, utteranceID, leaseEpoch, observationID in
            guard let supervisor else { return }
            Task {
                await supervisor.postActivity(
                    userTyping: userTyping,
                    audioPlaying: audioPlaying, utteranceID: utteranceID, leaseEpoch: leaseEpoch,
                    observationID: observationID
                )
            }
        }
        bridge.onDidStartProvisionalNavigation = { [weak self, weak supervisor] in
            let perception = self?.perception
            Task {
                await supervisor?.resetLocalActivityBusyState()
                await perception?.resetLocalActivityBusyState()
            }
        }
        bridge.onRequestRegionCapture = { [weak self] in
            self?.startRegionCapture()
        }
        bridge.onRequestClipboardImagePaste = { [weak self] fallbackText in
            _ = self?.handleClipboardImagePaste(fallbackText: fallbackText)
        }
        bridge.onOpenFullStudio = { [weak self] inWindow in
            self?.openFullStudio(inWindow: inWindow)
        }
        bridge.onPetPointerHook = { _, _, _, _ in
            // Reserved hook; intentionally silent to avoid log spam.
        }

        regionCapture.onCaptureSampleTriggered = { [weak self] in
            self?.statusBar?.flashWatchIndicator()
        }

        panelController.onBodyClicked = { [weak self] in
            _ = self?.bridge?.sendToggleMiniInput(visible: nil)
        }
        panelController.onCharacterMoved = { [weak bridge] delta in
            _ = bridge?.dispatchNativeEvent([
                "type": "characterMoved",
                "dx": Double(delta.width),
                "dy": Double(delta.height),
            ])
        }
        panelController.onBodyRightClicked = { [weak self] event, view in
            self?.statusBar?.popUpContextMenu(with: event, for: view)
        }
        panelController.onRequestCloseMiniInput = { [weak self] in
            _ = self?.bridge?.sendToggleMiniInput(visible: false)
        }
        panelController.onResizeModeChanged = { [weak self] active in
            _ = self?.bridge?.sendSetResizeMode(active: active)
            self?.statusBar?.updateResizeMode(active)
        }
        panelController.onAlwaysOnTopChanged = { [weak self] enabled in
            self?.statusBar?.updateAlwaysOnTop(enabled)
        }
        panelController.onViewportLayoutChanged = { [weak self] layout in
            _ = self?.bridge?.sendViewportLayoutChanged(layout)
        }
        panelController.onPasteClipboardImage = { [weak self] in
            self?.handleClipboardImagePaste(fallbackText: nil) ?? false
        }

        statusBar.onAction = { [weak self] action in
            self?.handleMenuAction(action)
        }
    }

    private func bootstrapServices(
        supervisor: BackendSupervisor,
        eventKit: EventKitBridgeService,
        habitAggregator: HabitDigestAggregator,
        perception: ScreenPerceptionEngine,
        autoSpawn: Bool
    ) async {
        await supervisor.setCallbacks(
            onHealthChanged: { [weak self] status in
                Task { @MainActor in
                    self?.handleBackendHealthChanged(status)
                }
            },
            onSyncStateChanged: { [weak self] state in
                Task { @MainActor in
                    self?.applySyncStateToUIAndPerception(state)
                }
            },
            onBusyStateChanged: { [weak perception] busy in
                guard let perception else { return }
                Task {
                    await perception.updateBusyState(busy)
                }
            },
            onScreenCaptureRequested: { [weak perception] request in
                guard let perception else { return }
                Task {
                    _ = await perception.handleScreenCaptureRequest(request)
                }
            },
            onEventKitActionRequested: { [weak eventKit] request in
                guard let eventKit else { return }
                Task {
                    _ = await eventKit.handleActionRequest(request)
                }
            }
        )

        await perception.setL3Budget(statusBar?.l3Budget ?? .standard)
        await perception.setL3VideoAudioCaptionEnabled(statusBar?.l3VideoAudioCaptionEnabled ?? false)
        await perception.setCallbacks(
            onWatchSampleTriggered: { [weak self] in
                Task { @MainActor in
                    self?.statusBar?.flashWatchIndicator()
                }
            },
            onHabitObservation: { [weak habitAggregator] app, ocrSample, duration, now in
                guard let habitAggregator else { return }
                let comps = Calendar.current.dateComponents([.hour, .minute], from: now)
                let hourMinute = (comps.hour ?? 0, comps.minute ?? 0)
                await habitAggregator.recordObservation(
                    app: app,
                    ocrSampleForAllowlist: ocrSample,
                    durationSeconds: duration,
                    at: now,
                    localHourMinute: hourMinute
                )
                _ = await habitAggregator.flushIfReady(now: now)
            },
            onCaptureDegradedChanged: { [weak self] degraded in
                Task { @MainActor in
                    self?.handleCaptureDegradedChanged(degraded)
                }
            }
        )

        guard !shouldAbortBootstrap else { return }
        let health = await supervisor.startAndEnsureBackends(autoSpawn: autoSpawn)
        guard !shouldAbortBootstrap else { return }
        wasStudioOnline = health.studio.isOnline
        statusBar?.updateHealthStatus(health)

        panelController?.showAndLoad()
        await supervisor.startSSEStream()
        guard !shouldAbortBootstrap else { return }

        if let initialState = await supervisor.fetchSyncState() {
            guard !shouldAbortBootstrap else { return }
            applySyncStateToUIAndPerception(initialState)
        }
        await drainPendingPerceptionSync()

        guard !shouldAbortBootstrap else { return }
        await eventKit.syncReadOnlySnapshot()
        guard !shouldAbortBootstrap else { return }
        await eventKit.startPeriodicSync()
        guard !shouldAbortBootstrap else { return }
        await perception.start()
        guard !shouldAbortBootstrap else { return }
        startHIDIdleReporter(supervisor: supervisor)
    }

    private var shouldAbortBootstrap: Bool {
        Task.isCancelled || isTerminating || shutdownState.isStarted
    }

    internal func applySyncStateToUIAndPerception(_ state: SharedSyncState) {
        statusBar?.updateSyncState(state)
        let parsedMode = state.screenMode.flatMap { ScreenWatchMode(rawValue: $0.uppercased()) }
        if let parsedMode { lastKnownScreenMode = parsedMode }
        let policy = state.fullscreenVoicePolicy
        enqueuePerceptionSync(mode: parsedMode, policy: policy, modelProfile: state.modelProfile)
    }

    internal func handleCaptureDegradedChanged(_ degraded: Bool) {
        let wasDegraded = statusBar?.isCaptureDegraded ?? false
        statusBar?.updateCaptureDegraded(degraded)
        if degraded && !wasDegraded && !isProbingScreenPermission {
            let activeMode = statusBar?.currentScreenMode ?? lastKnownScreenMode ?? .L2
            if activeMode != .L0 {
                emitScreenPermissionAlert(mode: activeMode, force: false)
            }
        }
    }

    private func emitScreenPermissionAlert(mode: ScreenWatchMode, force: Bool) {
        let now = Date()
        if !force, let last = lastPermissionAlertAt, now.timeIntervalSince(last) < 2.0 {
            return
        }
        lastPermissionAlertAt = now
        _ = bridge?.sendScreenPermissionAlert(
            mode: mode,
            message: PetConstants.screenPermissionAlertMessage
        )
    }

    internal func drainPendingPerceptionSync() async {
        while !Task.isCancelled {
            guard let task = perceptionSyncTask else { return }
            let gen = perceptionSyncGeneration
            await task.value
            if perceptionSyncGeneration == gen {
                return
            }
        }
    }

    /// Serializes `ScreenPerceptionEngine` settings updates so rapid `settings_changed` events
    /// and local menu toggles cannot land out of order across actor hops, without replaying
    /// already-applied fields on subsequent partial updates.
    internal func enqueuePerceptionSync(
        mode: ScreenWatchMode?, policy: FullscreenVoicePolicy?,
        budget: L3ObservationBudget? = nil, modelProfile: String? = nil,
        videoAudioCaptionEnabled: Bool? = nil
    ) {
        guard let perception,
              mode != nil || policy != nil || budget != nil || modelProfile != nil || videoAudioCaptionEnabled != nil
        else { return }
        if let modelProfile { pendingL3Profile = modelProfile }
        if let budget { pendingL3Budget = budget }
        if let videoAudioCaptionEnabled { pendingL3VideoAudioCaption = videoAudioCaptionEnabled }
        if let mode {
            pendingPerceptionMode = mode
            lastKnownScreenMode = mode
        }
        if let policy { pendingPerceptionPolicy = policy }
        perceptionSyncGeneration &+= 1
        let generation = perceptionSyncGeneration
        let previous = perceptionSyncTask
        previous?.cancel()
        perceptionSyncTask = Task { @MainActor [weak self] in
            await previous?.value
            defer {
                if let self, self.perceptionSyncGeneration == generation {
                    self.perceptionSyncTask = nil
                }
            }
            guard let self,
                  !Task.isCancelled,
                  self.perceptionSyncGeneration == generation else {
                return
            }
            if let targetProfile = self.pendingL3Profile {
                self.pendingL3Profile = nil
                await perception.setL3ModelProfile(targetProfile)
            }
            guard !Task.isCancelled, self.perceptionSyncGeneration == generation else { return }
            if let targetBudget = self.pendingL3Budget {
                self.pendingL3Budget = nil
                await perception.setL3Budget(targetBudget)
            }
            guard !Task.isCancelled, self.perceptionSyncGeneration == generation else { return }
            if let targetVideoAudioCaption = self.pendingL3VideoAudioCaption {
                self.pendingL3VideoAudioCaption = nil
                await perception.setL3VideoAudioCaptionEnabled(targetVideoAudioCaption)
            }
            guard !Task.isCancelled, self.perceptionSyncGeneration == generation else { return }
            if let targetMode = self.pendingPerceptionMode {
                self.pendingPerceptionMode = nil
                await perception.setScreenMode(targetMode)
            }
            guard !Task.isCancelled, self.perceptionSyncGeneration == generation else { return }
            if let targetPolicy = self.pendingPerceptionPolicy {
                self.pendingPerceptionPolicy = nil
                await perception.updateFullscreenVoicePolicy(targetPolicy)
            }
        }
    }

    private func startHIDIdleReporter(supervisor: BackendSupervisor) {
        hidIdleReporterTask?.cancel()
        let interval = Self.hidIdleReportIntervalSeconds
        hidIdleReporterTask = Task { [weak supervisor] in
            while !Task.isCancelled {
                do {
                    try await Task.sleep(for: .seconds(interval))
                } catch {
                    return
                }
                guard !Task.isCancelled, let supervisor else { return }
                let idleSeconds = CGEventSource.secondsSinceLastEventType(.combinedSessionState, eventType: .null)
                await supervisor.postActivity(hostIdleSeconds: idleSeconds)
            }
        }
    }

    // MARK: - User Actions & Diagnostics

    public nonisolated static func shouldReloadWebView(
        wasStudioOnline: Bool,
        isStudioOnline: Bool,
        isPetReady: Bool
    ) -> Bool {
        !wasStudioOnline && isStudioOnline && !isPetReady
    }

    public func handleBackendHealthChanged(_ status: BackendHealthStatus) {
        let isNowOnline = status.studio.isOnline
        let shouldReload = Self.shouldReloadWebView(
            wasStudioOnline: wasStudioOnline,
            isStudioOnline: isNowOnline,
            isPetReady: bridge?.isPetReady ?? false
        )
        wasStudioOnline = isNowOnline
        statusBar?.updateHealthStatus(status)
        if shouldReload {
            panelController?.reload()
        }
    }

    public static func dispatchRegionCaptureOutcome(
        _ result: RegionCaptureResult,
        wasFocused: Bool,
        isCurrent: Bool,
        bridge: PetWebBridge?,
        panelController: PetPanelController?
    ) {
        switch result {
        case .captured(let image):
            _ = bridge?.sendRegionCaptureCompleted(
                mimeType: image.mimeType,
                dataB64: image.dataB64,
                width: image.width,
                height: image.height
            )
            if wasFocused && isCurrent {
                panelController?.restoreInputFocusIfNeeded()
            }
        case .cancelled:
            if wasFocused && isCurrent {
                panelController?.restoreInputFocusIfNeeded()
            }
        case .permissionDenied:
            _ = bridge?.sendRegionCaptureFailed(
                reason: "permission_denied",
                message: "未获得屏幕录制权限，请在「系统设置 → 隐私与安全性 → 屏幕录制」中允许惠惠桌宠后重试。"
            )
            if wasFocused && isCurrent {
                panelController?.restoreInputFocusIfNeeded()
            }
        case .failed(let reason):
            let trimmed = reason.trimmingCharacters(in: .whitespacesAndNewlines)
            let msg = trimmed.isEmpty ? "区域截图失败，请稍后重试。" : "区域截图失败：\(trimmed)"
            _ = bridge?.sendRegionCaptureFailed(
                reason: "failed",
                message: msg
            )
            if wasFocused && isCurrent {
                panelController?.restoreInputFocusIfNeeded()
            }
        }
    }

    internal func attachRuntimeForTesting(
        bridge: PetWebBridge?,
        panelController: PetPanelController?,
        statusBar: StatusBarController? = nil,
        supervisor: BackendSupervisor? = nil,
        perception: ScreenPerceptionEngine? = nil,
        initialStudioOnline: Bool = false
    ) {
        self.bridge = bridge
        self.panelController = panelController
        self.statusBar = statusBar
        self.supervisor = supervisor
        self.perception = perception
        self.wasStudioOnline = initialStudioOnline
        self.lastKnownScreenMode = statusBar?.currentScreenMode
        statusBar?.onAction = { [weak self] action in
            self?.handleMenuAction(action)
        }
        if let bridge, bridge.onDidStartProvisionalNavigation == nil {
            bridge.onDidStartProvisionalNavigation = { [weak self, weak supervisor] in
                let activePerception = self?.perception
                Task {
                    await supervisor?.resetLocalActivityBusyState()
                    await activePerception?.resetLocalActivityBusyState()
                }
            }
        }
    }

    internal static func runWithExternalFocusRestore<T>(
        frontmostBundleId: () -> String?,
        restoreFocus: () -> Void,
        body: () -> T
    ) -> T {
        let shouldRestore: Bool
        if let bid = frontmostBundleId(), !bid.isEmpty, bid != PetConstants.bundleIdentifier {
            shouldRestore = true
        } else {
            shouldRestore = false
        }
        let result = body()
        if shouldRestore {
            restoreFocus()
        }
        return result
    }

    public static func presentDefaultSuperModeConfirmationAlert() -> Bool {
        let frontmost = NSWorkspace.shared.frontmostApplication
        let previousApp = (frontmost?.bundleIdentifier != PetConstants.bundleIdentifier) ? frontmost : nil
        return runWithExternalFocusRestore(
            frontmostBundleId: { frontmost?.bundleIdentifier },
            restoreFocus: { previousApp?.activate() }
        ) {
            let alert = NSAlert()
            alert.alertStyle = .warning
            alert.messageText = "开启 L4 超级看图模式？"
            alert.informativeText = "开启后，惠惠会在上一句吐槽刚结束时立即连拍并解析下一张画面（零冷却等待），API Token 消耗速度极快。\n\nL4 会遵循当前的静音 / 纯气泡与全屏出声设置，可随时切换为不出声；不用时请及时通过右键菜单或顶部状态栏切回 L2 日常档或 L0 闭眼模式。"
            alert.showsSuppressionButton = false
            alert.addButton(withTitle: "开启超级模式")
            alert.addButton(withTitle: "取消")
            NSApp?.activate()
            return alert.runModal() == .alertFirstButtonReturn
        }
    }

    public func confirmSuperModeActivation() -> Bool {
        superModeConfirmationHandler()
    }

    private func scheduleTransparencyProbeIfConfigured() {
        guard let rawPath = environment["MEGUMIN_PET_TRANSPARENCY_PROBE_PATH"]?
            .trimmingCharacters(in: .whitespacesAndNewlines),
              !rawPath.isEmpty else {
            return
        }
        transparencyProbeTask?.cancel()
        transparencyProbeTask = Task { @MainActor [weak self] in
            do {
                try await Task.sleep(for: .milliseconds(1200))
            } catch {
                return
            }
            guard let self, !Task.isCancelled, !self.isTerminating, let controller = self.panelController else {
                return
            }
            do {
                let report = try await controller.runTransparencyProbe()
                let jsonData = try PetTransparencyProbe.encodeReportJSON(report)
                let outputURL = URL(fileURLWithPath: rawPath)
                try FileManager.default.createDirectory(
                    at: outputURL.deletingLastPathComponent(),
                    withIntermediateDirectories: true
                )
                try jsonData.write(to: outputURL, options: [.atomic])
            } catch {
                // Diagnostic-only probe: ignore errors silently so normal pet operation is unaffected.
            }
        }
    }

    @discardableResult
    internal func handleClipboardImagePaste(fallbackText: String?) -> Bool {
        switch clipboardImageExtractor() {
        case .images(let images):
            _ = bridge?.sendClipboardImagePasted(images: images)
            return true
        case .failed(let message):
            _ = bridge?.sendClipboardImagePasteFailed(message: message)
            return true
        case .noImage:
            if let fallbackText, !fallbackText.isEmpty {
                _ = bridge?.sendClipboardPasteFallbackText(fallbackText)
            }
            return false
        }
    }

    private func startRegionCapture() {
        guard let regionCapture, let panelController else { return }
        let wasFocused = panelController.panel.allowsKeyStatus
        regionCaptureGeneration &+= 1
        let generation = regionCaptureGeneration
        panelController.suppressOutsideClick = true
        regionCapture.beginCapture { [weak self] result in
            guard let self else { return }
            let isCurrent = (self.regionCaptureGeneration == generation)
            if isCurrent {
                self.panelController?.suppressOutsideClick = false
            }
            Self.dispatchRegionCaptureOutcome(
                result,
                wasFocused: wasFocused,
                isCurrent: isCurrent,
                bridge: self.bridge,
                panelController: self.panelController
            )
        }
    }

    private func openFullStudio(inWindow: Bool) {
        let url = config.studioPageURL
        if inWindow {
            _ = statusBar?.openStudioInStandaloneWindow(url: url)
            NSApp?.activate()
        } else {
            _ = NSWorkspace.shared.open(url)
        }
    }

    internal func handleMenuAction(_ action: PetMenuAction) {
        let sseClientId = config.sseClientId

        switch action {
        case .setCostume(let outfit):
            if let statusBar {
                var nextSync = statusBar.syncState
                let preservedSlots = (outfit == "standard") ? statusBar.syncState.costumeState?.slots : nil
                nextSync.costumeState = CostumeState(
                    outfit: outfit,
                    slots: preservedSlots,
                    vfxPreset: statusBar.syncState.costumeState?.vfxPreset
                )
                statusBar.updateSyncState(nextSync)
            }
            if bridge?.isPetReady == true {
                _ = bridge?.applyCostume(outfit: outfit)
            } else if let supervisor {
                Task {
                    _ = await supervisor.postSyncState([
                        "client_id": sseClientId,
                        "costume_state": ["outfit": outfit],
                    ])
                }
            }

        case .setCostumeSlot(let slot, let target):
            let currentOutfit = statusBar?.currentOutfit ?? "standard"
            let nextSlots = (statusBar?.currentCostumeSlots ?? CostumeSlots()).applying(slot: slot, target: target)
            if let statusBar {
                var nextSync = statusBar.syncState
                nextSync.costumeState = CostumeState(
                    outfit: currentOutfit,
                    slots: nextSlots,
                    vfxPreset: statusBar.syncState.costumeState?.vfxPreset
                )
                statusBar.updateSyncState(nextSync)
            }
            if bridge?.isPetReady == true {
                _ = bridge?.applyCostumeSlot(slot: slot, target: target)
            } else if let supervisor {
                let headgear = nextSlots.headgear
                let cape = nextSlots.cape
                let eyepatch = nextSlots.eyepatch
                Task {
                    _ = await supervisor.postSyncState([
                        "client_id": sseClientId,
                        "costume_state": [
                            "outfit": currentOutfit,
                            "slots": [
                                "headgear": headgear,
                                "cape": cape,
                                "eyepatch": eyepatch,
                            ],
                        ],
                    ])
                }
            }

        case .toggleFocusMute:
            let currentlyMuted = statusBar?.isFocusMuted ?? false
            let nextMode: PetFocusMode = currentlyMuted ? .normal : .silentBubble
            let nextMuted = !currentlyMuted

            if let statusBar {
                var nextSync = statusBar.syncState
                nextSync.petFocusMode = nextMode.rawValue
                nextSync.globalMuted = nextMuted
                statusBar.updateSyncState(nextSync)
            }

            if bridge?.isPetReady == true {
                _ = bridge?.applyFocusMute(focusMode: nextMode, globalMuted: nextMuted)
            } else if let supervisor {
                let modeRaw = nextMode.rawValue
                Task {
                    _ = await supervisor.postSyncState([
                        "client_id": sseClientId,
                        "pet_focus_mode": modeRaw,
                        "global_muted": nextMuted,
                    ])
                }
            }

        case .setScreenMode(let mode):
            let webClientId = config.webClientId
            if mode == .L4 {
                let alreadyInL4 = (statusBar?.currentScreenMode ?? lastKnownScreenMode) == .L4
                if alreadyInL4 {
                    screenModeActionGeneration &+= 1
                    let nudgeGen = screenModeActionGeneration
                    if let perception {
                        isProbingScreenPermission = true
                        Task { @MainActor [weak self] in
                            let granted = await perception.verifyAndRequestCapturePermission()
                            guard let self else { return }
                            if self.screenModeActionGeneration == nudgeGen {
                                self.isProbingScreenPermission = false
                            }
                            guard !self.isTerminating, self.screenModeActionGeneration == nudgeGen else {
                                return
                            }
                            self.statusBar?.updateCaptureDegraded(!granted)
                            if !granted {
                                self.emitScreenPermissionAlert(mode: .L4, force: true)
                            }
                            await perception.nudgeSuperModeNow()
                        }
                    }
                    if let supervisor {
                        Task {
                            _ = await supervisor.acquireOrRenewLease(
                                clientId: webClientId,
                                clientKind: "pet",
                                action: "acquire",
                                reason: "enter_l4"
                            )
                        }
                    }
                    return
                }
                guard confirmSuperModeActivation() else {
                    statusBar?.refreshStatusMenu()
                    return
                }
            }

            screenModeActionGeneration &+= 1
            let actionGen = screenModeActionGeneration
            lastKnownScreenMode = mode
            if let statusBar {
                var nextSync = statusBar.syncState
                nextSync.screenMode = mode.rawValue
                statusBar.updateSyncState(nextSync)
            }

            let finalizeModeDispatch: @MainActor (Bool) -> Void = { [weak self] permissionGranted in
                guard let self, !self.isTerminating, self.screenModeActionGeneration == actionGen else {
                    return
                }
                if mode != .L0 {
                    self.statusBar?.updateCaptureDegraded(!permissionGranted)
                }
                let denied = (mode != .L0 && !permissionGranted)
                if self.bridge?.isPetReady == true {
                    _ = self.bridge?.applyScreenMode(
                        mode,
                        forceWarn: !denied,
                        permissionDenied: denied
                    )
                    if denied {
                        self.emitScreenPermissionAlert(mode: mode, force: true)
                    }
                }
                if let supervisor = self.supervisor {
                    let modeRaw = mode.rawValue
                    if self.bridge?.isPetReady != true {
                        Task {
                            _ = await supervisor.postSyncState([
                                "client_id": sseClientId,
                                "screen_mode": modeRaw,
                            ])
                        }
                    }
                    if mode == .L4 {
                        Task {
                            _ = await supervisor.acquireOrRenewLease(
                                clientId: webClientId,
                                clientKind: "pet",
                                action: "acquire",
                                reason: "enter_l4"
                            )
                        }
                    }
                }
                self.enqueuePerceptionSync(mode: mode, policy: nil)
            }

            if mode != .L0, let perception {
                isProbingScreenPermission = true
                Task { @MainActor [weak self] in
                    let granted = await perception.verifyAndRequestCapturePermission()
                    guard let self else { return }
                    if self.screenModeActionGeneration == actionGen {
                        self.isProbingScreenPermission = false
                    }
                    finalizeModeDispatch(granted)
                }
            } else {
                isProbingScreenPermission = false
                finalizeModeDispatch(true)
            }

        case .setL3Budget(let budget):
            statusBar?.updateL3Budget(budget)
            enqueuePerceptionSync(mode: nil, policy: nil, budget: budget)

        case .authorizeBrowserAudio:
            guard let perception, statusBar?.l3VideoAudioCaptionEnabled == true else { return }
            Task {
                if !(await perception.authorizeCurrentBrowserAudio()) {
                    L3Diagnostics.shared.capture("browser")
                    NSSound.beep()
                }
            }

        case .setL3VideoAudioCaption(let enabled):
            statusBar?.updateL3VideoAudioCaptionEnabled(enabled)
            enqueuePerceptionSync(mode: nil, policy: nil, videoAudioCaptionEnabled: enabled)

        case .setFullscreenPolicy(let video, let gameL2, let gameL3):
            var merged = statusBar?.currentFullscreenPolicy ?? FullscreenVoicePolicy()
            if let video { merged.video = video }
            if let gameL2 { merged.gameL2 = gameL2 }
            if let gameL3 { merged.gameL3 = gameL3 }
            let finalPolicy = merged
            if let statusBar {
                var nextSync = statusBar.syncState
                nextSync.fullscreenVoicePolicy = finalPolicy
                statusBar.updateSyncState(nextSync)
            }
            enqueuePerceptionSync(mode: nil, policy: finalPolicy)
            if let supervisor {
                let v = finalPolicy.video
                let g2 = finalPolicy.gameL2
                let g3 = finalPolicy.gameL3
                Task {
                    _ = await supervisor.postSyncState([
                        "client_id": sseClientId,
                        "fullscreen_voice_policy": [
                            "video": v,
                            "game_l2": g2,
                            "game_l3": g3,
                        ],
                    ])
                }
            }

        case .openScreenCaptureSettings:
            if let url = URL(string: PetConstants.screenCaptureSettingsURLString) {
                externalURLOpener(url)
            }

        case .setModelProfile(let profile):
            if statusBar?.syncState.modelProfile != profile.rawValue {
                enqueuePerceptionSync(mode: nil, policy: nil, modelProfile: profile.rawValue)
            }
            if let statusBar {
                var nextSync = statusBar.syncState
                nextSync.modelProfile = profile.rawValue
                statusBar.updateSyncState(nextSync)
            }
            if bridge?.isPetReady == true {
                _ = bridge?.applyModel(profile)
            } else if let supervisor {
                let profileRaw = profile.rawValue
                Task {
                    _ = await supervisor.postSyncState([
                        "client_id": sseClientId,
                        "model_profile": profileRaw,
                    ])
                }
            }

        case .toggleAlwaysOnTop:
            if let panelController {
                panelController.setAlwaysOnTop(!panelController.isAlwaysOnTop)
            }

        case .toggleResizeMode:
            if let panelController {
                panelController.setResizeMode(!panelController.isResizeModeActive)
            }

        case .resetDefaultSize:
            panelController?.resetToDefaultSize()

        case .resetPositionAndSize:
            panelController?.resetPositionAndSize()

        case .requestRegionCapture:
            startRegionCapture()

        case .openFullStudio(let inWindow):
            openFullStudio(inWindow: inWindow)

        case .toggleLaunchAtLogin:
            // Already executed by `StatusBarController.handleMenuItem(_:)` before firing `onAction`.
            break

        case .quit:
            beginGracefulShutdown()
        }
    }

    // MARK: - Signals & Termination Helpers

    private nonisolated func installSignalSources() {
        let signalQueue = DispatchQueue.global(qos: .userInitiated)
        let sources = Self.createSignalSources(for: self, queue: signalQueue)
        shutdownState.setSignalSources(sources)
    }

    /// Creates signal sources in a `nonisolated` lexical scope so Swift 6 does not infer
    /// `@MainActor` isolation (and inject `swift_task_checkIsolated`) on the `libdispatch` handler.
    private nonisolated static func createSignalSources(
        for delegate: PetAppDelegate,
        queue: DispatchQueue
    ) -> [any DispatchSourceSignal] {
        var sources: [any DispatchSourceSignal] = []
        for sig in [SIGINT, SIGTERM] {
            Darwin.signal(sig, SIG_IGN)
            let source = DispatchSource.makeSignalSource(signal: sig, queue: queue)
            let workItem = DispatchWorkItem { [weak delegate] in
                delegate?.beginGracefulShutdown()
            }
            source.setEventHandler(handler: workItem)
            source.resume()
            sources.append(source)
        }
        return sources
    }

    private static func replyAndWake(app: NSApplication?) {
        guard let app else { return }
        app.reply(toApplicationShouldTerminate: true)
        if let wakeEvent = NSEvent.otherEvent(
            with: .applicationDefined,
            location: .zero,
            modifierFlags: [],
            timestamp: 0,
            windowNumber: 0,
            context: nil,
            subtype: 0,
            data1: 0,
            data2: 0
        ) {
            app.postEvent(wakeEvent, atStart: true)
        }
    }

    public nonisolated static func shouldAutoSpawnBackends(_ env: [String: String]) -> Bool {
        guard let raw = env["MEGUMIN_PET_AUTO_SPAWN"]?.trimmingCharacters(in: .whitespacesAndNewlines).lowercased(),
              !raw.isEmpty else {
            return true
        }
        return raw != "0" && raw != "false" && raw != "no"
    }
}

@MainActor
public enum PetAppEntry {
    private static var retainedDelegate: PetAppDelegate?

    public static func run() {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let delegate = PetAppDelegate(config: .fromEnvironment())
        retainedDelegate = delegate
        app.delegate = delegate
        app.run()
    }
}
