import AudioToolbox
import CoreAudio
import CoreMedia
import Foundation
import ScreenCaptureKit
import Network

// MARK: - Protocols & Models

public struct VideoAudioCaptureTarget: Sendable, Equatable {
    public let bundleId: String
    public let appName: String
    public let windowTitleHash: Int
    public let generation: UInt64
    public let processID: Int32?
    public let windowID: UInt32?
    public let displayID: UInt32?

    fileprivate func isStillFrontmost() async -> Bool {
        guard processID != nil, windowID != nil, displayID != nil, CGPreflightScreenCaptureAccess() else { return false }
        let app = await SystemFrontmostContextProvider().currentFrontmostApp()
        return app.localProcessID == processID && app.localWindowID == windowID
            && app.localDisplayID == displayID && app.bundleId == bundleId
            && app.windowTitle.hashValue == windowTitleHash
    }

    public init(
        bundleId: String,
        appName: String,
        windowTitleHash: Int,
        generation: UInt64,
        processID: Int32? = nil,
        windowID: UInt32? = nil,
        displayID: UInt32? = nil
    ) {
        self.bundleId = bundleId
        self.appName = appName
        self.windowTitleHash = windowTitleHash
        self.generation = generation
        self.processID = processID
        self.windowID = windowID
        self.displayID = displayID
    }
}

public typealias VideoAudioChunkHandler = @Sendable (_ samples: [Float], _ sampleRate: Int, _ timestamp: Date) -> Void

public protocol VideoAudioCaptureProviderProtocol: Sendable {
    func startCapture(
        targetBundleId: String?,
        excludedBundleIds: Set<String>,
        onSamples: @escaping VideoAudioChunkHandler
    ) async throws
    func startCapture(
        target: VideoAudioCaptureTarget, excludedBundleIds: Set<String>,
        onSamples: @escaping VideoAudioChunkHandler, onStopped: @escaping @Sendable () -> Void
    ) async throws
    func isWaitingForPlayback(target: VideoAudioCaptureTarget) async -> Bool
    func stopCapture() async
}

public extension VideoAudioCaptureProviderProtocol {
    func isWaitingForPlayback(target: VideoAudioCaptureTarget) async -> Bool { false }

    func startCapture(
        target: VideoAudioCaptureTarget, excludedBundleIds: Set<String>,
        onSamples: @escaping VideoAudioChunkHandler, onStopped: @escaping @Sendable () -> Void
    ) async throws {
        try await startCapture(targetBundleId: target.bundleId, excludedBundleIds: excludedBundleIds, onSamples: onSamples)
    }
}

public struct VideoASRTranscriptionResult: Sendable, Equatable {
    public let text: String
    public let speech: Bool
    public let language: String?

    fileprivate let diagnostic: String

    public init(text: String, speech: Bool, language: String? = nil) {
        self.text = text
        self.speech = speech
        self.language = language
        self.diagnostic = speech ? "speech" : "filtered"
    }

    fileprivate init(droppedReason: String, language: String?) {
        self.text = ""
        self.speech = false
        self.language = language
        // Retain only bounded local codes. Record once, after the actor checks ownership.
        switch droppedReason {
        case "queue_superseded", "expired": self.diagnostic = "dropped"
        case "vad_no_speech", "silence", "no_speech": self.diagnostic = "asr_silent"
        default: self.diagnostic = "filtered"
        }
    }
}

public enum VideoASRError: Error, Sendable, Equatable {
    case httpStatus(Int)
    case serviceRejected
    case invalidResponse
}

public protocol VideoASRClientProtocol: Sendable {
    func transcribe(
        pcm16Data: Data,
        sampleRate: Int,
        language: String
    ) async throws -> VideoASRTranscriptionResult
}

public struct VideoAudioCaptionSnapshot: Sendable, Equatable {
    public let entries: [AudioCaptionEntry]
    public let hasNewCaption: Bool
    public let version: UInt64
    /// A new local segment is forming or still being transcribed within this scope.
    public let hasPendingSpeech: Bool
    /// The latest caption came from the four-second limit with a voiced overlap.
    public let endsMidSpeech: Bool
    /// Before a first caption, brief onsets alone should not postpone visual observations.
    public let hasSustainedSpeech: Bool
    /// Allow the scheduler to protect a near-complete segment at its observation deadline.
    public let hasClosingSpeech: Bool

    public static let empty = VideoAudioCaptionSnapshot(entries: [], hasNewCaption: false)

    public init(
        entries: [AudioCaptionEntry], hasNewCaption: Bool, version: UInt64 = 0,
        hasPendingSpeech: Bool = false, endsMidSpeech: Bool = false,
        hasSustainedSpeech: Bool = false, hasClosingSpeech: Bool = false
    ) {
        self.version = version
        self.entries = entries
        self.hasNewCaption = hasNewCaption
        self.hasPendingSpeech = hasPendingSpeech
        self.endsMidSpeech = endsMidSpeech
        self.hasSustainedSpeech = hasSustainedSpeech
        self.hasClosingSpeech = hasClosingSpeech
    }
}

public protocol VideoAudioCaptionEngineProtocol: Sendable {
    func updateScope(
        enabled: Bool,
        screenMode: ScreenWatchMode,
        category: ScreenAppCategory,
        app: FrontmostAppInfo?,
        excludedBundleIds: Set<String>,
        generation: UInt64,
        windowTitleHash: Int?,
        now: Date
    ) async
    func updateSpeakingState(isSpeaking: Bool, at now: Date) async
    func consumeSnapshot(
        forGeneration generation: UInt64,
        bundleId: String,
        appName: String,
        titleHash: Int,
        now: Date
    ) async -> VideoAudioCaptionSnapshot
    func peekSnapshot(
        forGeneration generation: UInt64, bundleId: String, appName: String,
        titleHash: Int, now: Date
    ) async -> VideoAudioCaptionSnapshot
    func acknowledgeCaption(version: UInt64) async
    func setCaptionWakeHandler(_ handler: (@Sendable () async -> Void)?) async
    func invalidateAndClear() async
    func stop() async
}

// MARK: - Local Video ASR HTTP Client

/// One local TCP connection per exchange. The successful identity check and the PCM
/// write share a socket. Redirects, proxies and transparent HTTP retries are impossible.
private struct ASRLoopbackExchange: Sendable {
    let port: Int
    private let socket: NWConnection

    init(url: URL) throws {
        guard url.scheme == "http", url.host == "127.0.0.1",
              let port = url.port, let number = UInt16(exactly: port), number > 0,
              let endpoint = NWEndpoint.Port(rawValue: number)
        else { throw VideoASRError.serviceRejected }
        self.port = port
        socket = NWConnection(host: .ipv4(.loopback), port: endpoint, using: .tcp)
    }

    func run<T: Sendable>(until deadline: TimeInterval, _ exchange: () async throws -> T) async throws -> T {
        try Task.checkCancellation()
        let remaining = deadline - ProcessInfo.processInfo.systemUptime
        guard remaining > 0 else { throw URLError(.timedOut) }
        let timer = DispatchWorkItem { socket.cancel() }
        DispatchQueue.global().asyncAfter(deadline: .now() + remaining, execute: timer)
        defer { timer.cancel(); socket.cancel() }
        socket.start(queue: .global(qos: .utility))
        return try await withTaskCancellationHandler {
            try await exchange()
        } onCancel: { socket.cancel() }
    }

    func request(_ path: String, body: Data? = nil) async throws -> Data {
        let method = body == nil ? "GET" : "POST"
        let header = "\(method) \(path) HTTP/1.1\r\nHost: 127.0.0.1:\(port)\r\n"
            + "Content-Type: application/json\r\nContent-Length: \(body?.count ?? 0)\r\n\r\n"
        var request = Data(header.utf8)
        if let body { request.append(body) }
        try Task.checkCancellation()
        try await withCheckedThrowingContinuation { (next: CheckedContinuation<Void, Error>) in
            socket.send(content: request, completion: .contentProcessed { error in
                if let error { next.resume(throwing: error) } else { next.resume() }
            })
        }
        var response = Data()
        while response.count < 65_536 {
            let packet: Data = try await withCheckedThrowingContinuation { next in
                socket.receive(minimumIncompleteLength: 1, maximumLength: 65_536) { data, _, _, error in
                    if let error { next.resume(throwing: error) }
                    else if let data, !data.isEmpty { next.resume(returning: data) }
                    else { next.resume(throwing: VideoASRError.invalidResponse) }
                }
            }
            response.append(packet)
            guard let boundary = response.range(of: Data("\r\n\r\n".utf8)) else { continue }
            let lines = String(decoding: response[..<boundary.lowerBound], as: UTF8.self).components(separatedBy: "\r\n")
            guard let status = lines.first?.split(separator: " ").dropFirst().first.flatMap({ Int($0) })
            else { throw VideoASRError.invalidResponse }
            guard status == 200 else { throw VideoASRError.httpStatus(status) }
            let lengths = lines.filter { $0.lowercased().hasPrefix("content-length:") }
            guard lengths.count == 1,
                  let length = Int(lengths[0].dropFirst(15).trimmingCharacters(in: .whitespaces)),
                  (0...65_536).contains(length),
                  !lines.contains(where: { $0.lowercased().hasPrefix("transfer-encoding:") })
            else { throw VideoASRError.invalidResponse }
            let bytes = response[boundary.upperBound...]
            if bytes.count == length { return Data(bytes) }
            if bytes.count > length { throw VideoASRError.invalidResponse }
        }
        throw VideoASRError.invalidResponse
    }
}

public struct LocalVideoASRClient: VideoASRClientProtocol {
    private struct Identity: Decodable {
        let service: String
        let `protocol`: Int
        let port: Int
        let pid: Int
        let instance_id: String
        let loaded: Bool?
        let loading: Bool?
        let ready: Bool?
        let vad_active: String?
        let vad_degraded: Bool?
    }

    private struct TranscribeRequest: Encodable, Sendable {
        let pcm16B64: String
        let sampleRate: Int
        let language: String?
        let timeout_ms: Int?

        enum CodingKeys: String, CodingKey {
            case pcm16B64 = "pcm16_b64"
            case sampleRate = "sample_rate"
            case language
            case timeout_ms
        }
    }

    private struct TranscribeResponse: Decodable, Sendable {
        let ok: Bool?
        let text: String?
        let speech: Bool?
        let dropped_reason: String?
        let language: String?
    }

    public let baseURL: URL
    public let timeout: TimeInterval
    private let studioBaseURL: URL?
    private let injectedTransport: (any PetHTTPClientProtocol)?

    public init(baseURL: URL, studioBaseURL: URL, timeout: TimeInterval = 5.0) {
        self.baseURL = baseURL
        self.timeout = timeout
        self.studioBaseURL = studioBaseURL
        self.injectedTransport = nil
    }

    // Internal wire-format tests inject an in-process transport. A network client
    // must always go through the production initializer and the identity handshake.
    init(baseURL: URL, httpClient: any PetHTTPClientProtocol, timeout: TimeInterval = 5.0) {
        self.baseURL = baseURL
        self.timeout = timeout
        self.studioBaseURL = nil
        self.injectedTransport = httpClient
    }

    private func validatedExchange(
        request: TranscribeRequest?, target: VideoAudioCaptureTarget?
    ) async throws -> Data {
        guard let studioBaseURL else { throw VideoASRError.serviceRejected }
        let studio = try ASRLoopbackExchange(url: studioBaseURL)
        let worker = try ASRLoopbackExchange(url: baseURL)
        guard studio.port != worker.port else { throw VideoASRError.serviceRejected }
        let deadline = ProcessInfo.processInfo.systemUptime + min(5, timeout)
        let identity = try await studio.run(until: deadline) {
            try await studio.request("/api/video-asr/identity")
        }
        let expected = try JSONDecoder().decode(Identity.self, from: identity)
        guard expected.service == "video_asr", expected.protocol == 2,
              expected.port == worker.port, expected.pid > 0, !expected.instance_id.isEmpty
        else { throw VideoASRError.serviceRejected }
        return try await worker.run(until: deadline) {
            var requestedLoad = false
            while true {
                try Task.checkCancellation()
                guard ProcessInfo.processInfo.systemUptime < deadline else { throw URLError(.timedOut) }
                let health = try await worker.request("/health")
                let actual = try JSONDecoder().decode(Identity.self, from: health)
                guard actual.service == expected.service, actual.protocol == expected.protocol,
                      actual.port == expected.port, actual.pid == expected.pid,
                      actual.instance_id == expected.instance_id,
                      let loaded = actual.loaded, let loading = actual.loading, let ready = actual.ready,
                      let vad = actual.vad_active
                else { throw VideoASRError.serviceRejected }
                if ready {
                    guard loaded, !loading, vad == "energy" || vad == "silero" else {
                        throw VideoASRError.serviceRejected
                    }
                    if actual.vad_degraded == true { L3Diagnostics.shared.capture("vad_degraded") }
                    else if request == nil { L3Diagnostics.shared.capture("asr_ready") }
                    break
                }
                L3Diagnostics.shared.capture("loading")
                if loading {
                    try await Task.sleep(for: .milliseconds(100))
                    continue
                }
                guard !requestedLoad else { throw VideoASRError.serviceRejected }
                if let target, !(await target.isStillFrontmost()) { throw CancellationError() }
                requestedLoad = true
                _ = try await worker.request("/load", body: Data("{}".utf8))
            }
            guard let request else { return Data() }
            if let target, !(await target.isStillFrontmost()) { throw CancellationError() }
            let ms = Int(1000 * (deadline - ProcessInfo.processInfo.systemUptime))
            guard ms > 0 else { throw URLError(.timedOut) }
            let payload = TranscribeRequest(pcm16B64: request.pcm16B64, sampleRate: request.sampleRate,
                                            language: request.language, timeout_ms: ms)
            return try await worker.request("/transcribe", body: JSONEncoder().encode(payload))
        }
    }

    fileprivate func prewarm(target: VideoAudioCaptureTarget?) async throws {
        guard studioBaseURL != nil else { return }
        _ = try await validatedExchange(request: nil, target: target)
    }

    public func transcribe(
        pcm16Data: Data, sampleRate: Int, language: String
    ) async throws -> VideoASRTranscriptionResult {
        try await transcribe(pcm16Data: pcm16Data, sampleRate: sampleRate, language: language, target: nil)
    }

    fileprivate func transcribe(
        pcm16Data: Data, sampleRate: Int, language: String, target: VideoAudioCaptureTarget?
    ) async throws -> VideoASRTranscriptionResult {
        let request = TranscribeRequest(
            pcm16B64: pcm16Data.base64EncodedString(), sampleRate: sampleRate,
            language: language.isEmpty ? nil : language, timeout_ms: nil
        )
        let data: Data
        if let injectedTransport {
            guard !(injectedTransport is URLSessionPetHTTPClient) else { throw VideoASRError.serviceRejected }
            let response = try await injectedTransport.postJSON(
                url: baseURL.appendingPathComponent("transcribe"), body: request, timeout: timeout
            )
            guard response.0 == 200 else { throw VideoASRError.httpStatus(response.0) }
            data = response.1
        } else {
            data = try await validatedExchange(request: request, target: target)
        }
        guard let decoded = try? JSONDecoder().decode(TranscribeResponse.self, from: data) else {
            throw VideoASRError.invalidResponse
        }
        guard decoded.ok == true else { throw VideoASRError.serviceRejected }
        let text = decoded.text ?? ""
        if let reason = decoded.dropped_reason {
            return VideoASRTranscriptionResult(droppedReason: reason, language: decoded.language)
        }
        let speech = decoded.speech ?? !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        return VideoASRTranscriptionResult(text: text, speech: speech, language: decoded.language)
    }
}

// MARK: - Native ScreenCaptureKit System Audio Capture Provider

private final class SystemVideoAudioStreamDelegate: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    private let lock = NSLock()
    private var active: Bool = true
    private let onSamples: VideoAudioChunkHandler
    private let clock: any ClockProtocol

    private let onStopped: @Sendable () -> Void

    init(onSamples: @escaping VideoAudioChunkHandler, clock: any ClockProtocol, onStopped: @escaping @Sendable () -> Void) {
        self.onStopped = onStopped
        self.onSamples = onSamples
        self.clock = clock
        super.init()
    }

    func deactivate() {
        lock.withLock { active = false }
    }

    func stream(
        _ stream: SCStream,
        didOutputSampleBuffer sampleBuffer: CMSampleBuffer,
        of type: SCStreamOutputType
    ) {
        _ = stream
        // Ignore `.screen` outputs completely — zero video retention or encoding.
        guard type == .audio else { return }
        let isActive = lock.withLock { active }
        guard isActive else { return }
        guard let extracted = SystemVideoAudioCaptureProvider.extractMonoFloatSamples(from: sampleBuffer) else {
            return
        }
        // Timestamp the start of this block using the capture clock, not its queue dequeue time.
        let pts = CMSampleBufferGetPresentationTimeStamp(sampleBuffer).seconds
        let delay = CMClockGetTime(CMClockGetHostTimeClock()).seconds - pts
        guard delay.isFinite, delay < VideoAudioCaptionEngine.captionTTLSeconds, delay > -1 else {
            L3Diagnostics.shared.capture("dropped")
            return
        }
        onSamples(extracted.samples, extracted.sampleRate, clock.now.addingTimeInterval(-max(0, delay)))
    }

    func stream(_ stream: SCStream, didStopWithError error: any Error) {
        _ = stream
        _ = error
        let notify = lock.withLock { let notify = active; active = false; return notify }
        if notify { onStopped() }
    }
}

/// Captures system audio strictly via `ScreenCaptureKit` (`SCStream`), reusing the existing
/// Screen & System Audio Recording permission with zero microphone permission.
public actor SystemVideoAudioCaptureProvider: VideoAudioCaptureProviderProtocol {
    public static let alwaysExcludedBundleIds: Set<String> = [
        PetConstants.bundleIdentifier,
        "com.apple.WebKit.WebContent",
        "com.apple.WebKit.Networking",
        "com.apple.WebKit.GPU",
    ]

    private let clock: any ClockProtocol
    private let sampleQueue = DispatchQueue(
        label: "com.megumin.desktop-pet.video-audio-capture",
        qos: .utility
    )
    private var activeStream: SCStream?
    private var activeDelegate: SystemVideoAudioStreamDelegate?
    private var captureEpoch: UInt64 = 0
    private var chromeScope: ChromeProcessAudio?
    private var chromeTask: Task<Void, Never>?

    public init(clock: any ClockProtocol = SystemClock()) {
        self.clock = clock
    }

    deinit { chromeTask?.cancel() }

    public func isWaitingForPlayback(target: VideoAudioCaptureTarget) async -> Bool {
        guard let scope = chromeScope, scope.target == target, chromeTask != nil else { return false }
        let epoch = captureEpoch
        let waiting = await scope.recentlyIdle
        return epoch == captureEpoch && waiting
    }

    public func startCapture(
        targetBundleId: String?,
        excludedBundleIds: Set<String>,
        onSamples: @escaping VideoAudioChunkHandler
    ) async throws {
        // A bundle name alone cannot authorize a concrete running application.
        throw ScreenCaptureError.captureFailed("unverified_target")
    }

    public func startCapture(
        target: VideoAudioCaptureTarget, excludedBundleIds: Set<String>,
        onSamples: @escaping VideoAudioChunkHandler, onStopped: @escaping @Sendable () -> Void
    ) async throws {
        captureEpoch &+= 1
        let epoch = captureEpoch
        await detachStream()
        guard epoch == captureEpoch, !Task.isCancelled,
              !Self.alwaysExcludedBundleIds.union(excludedBundleIds).contains(target.bundleId),
              !target.bundleId.isEmpty,
              let pid = target.processID, pid > 0, pid != ProcessInfo.processInfo.processIdentifier,
              let windowID = target.windowID, let displayID = target.displayID,
              await target.isStillFrontmost()
        else { throw ScreenCaptureError.captureFailed("unverified_target") }

        let content: SCShareableContent
        do {
            content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        } catch {
            if ScreenCaptureError.isPermissionError(error) {
                throw ScreenCaptureError.permissionDenied
            }
            throw ScreenCaptureError.captureFailed(error.localizedDescription)
        }

        guard epoch == captureEpoch, !Task.isCancelled else { return }

        guard let display = content.displays.first(where: { $0.displayID == displayID }),
              let window = content.windows.first(where: { $0.windowID == windowID }),
              window.isOnScreen, display.frame.intersects(window.frame),
              let owner = window.owningApplication, owner.processID == pid,
              owner.bundleIdentifier == target.bundleId,
              let app = content.applications.first(where: {
                  $0.processID == pid && $0.bundleIdentifier == target.bundleId
              }),
              await target.isStillFrontmost(), epoch == captureEpoch, !Task.isCancelled
        else { throw ScreenCaptureError.captureFailed("unverified_target") }

        // Chrome renders audio in a direct helper omitted by SCShareableContent.
        // Keep the exact foreground window proof above. There is no fallback
        // to a global tap, a bundle-wide query or an exclusion filter.
        if target.bundleId == "com.google.Chrome" {
            guard #available(macOS 14.2, *),
                  !excludedBundleIds.contains("com.google.Chrome.helper")
            else { throw ScreenCaptureError.captureFailed("chrome_unavailable") }
            let scope: ChromeProcessAudio
            if let existing = chromeScope, existing.target == target {
                scope = existing
            } else {
                do { scope = try ChromeProcessAudio(target: target) }
                catch {
                    L3Diagnostics.shared.capture("chrome_unavailable")
                    throw error
                }
                chromeScope = scope
            }
            chromeTask = Task { [clock] in
                await scope.run(clock: clock, isFrontmost: { await target.isStillFrontmost() },
                                onSamples: onSamples, onStopped: onStopped)
            }
            return
        }
        chromeScope = nil
        // SCK isolates an application, not individual tabs. Never fall back to an exclusion filter.
        let filter = SCContentFilter(display: display, including: [app], exceptingWindows: [])

        let streamConfig = SCStreamConfiguration()
        streamConfig.capturesAudio = true
        streamConfig.excludesCurrentProcessAudio = true
        streamConfig.sampleRate = VideoAudioCaptionEngine.targetSampleRate
        streamConfig.channelCount = 1
        streamConfig.width = 2
        streamConfig.height = 2
        streamConfig.minimumFrameInterval = CMTime(value: 1, timescale: 1)
        streamConfig.showsCursor = false

        let delegate = SystemVideoAudioStreamDelegate(onSamples: onSamples, clock: clock, onStopped: onStopped)
        let stream = SCStream(filter: filter, configuration: streamConfig, delegate: delegate)
        try stream.addStreamOutput(delegate, type: .audio, sampleHandlerQueue: sampleQueue)

        do {
            try await stream.startCapture()
        } catch {
            delegate.deactivate()
            try? stream.removeStreamOutput(delegate, type: .audio)
            if ScreenCaptureError.isPermissionError(error) {
                throw ScreenCaptureError.permissionDenied
            }
            throw ScreenCaptureError.captureFailed(error.localizedDescription)
        }

        guard epoch == captureEpoch, !Task.isCancelled else {
            delegate.deactivate()
            try? stream.removeStreamOutput(delegate, type: .audio)
            try? await stream.stopCapture()
            return
        }

        activeStream = stream
        activeDelegate = delegate
    }

    public func stopCapture() async {
        captureEpoch &+= 1
        await detachStream()
    }

    private func detachStream() async {
        let chrome = chromeTask
        chromeTask = nil
        chrome?.cancel()
        let stream = activeStream
        let delegate = activeDelegate
        activeStream = nil
        activeDelegate = nil

        delegate?.deactivate()
        await chrome?.value
        if let stream {
            if let delegate {
                try? stream.removeStreamOutput(delegate, type: .audio)
            }
            try? await stream.stopCapture()
        }
    }

    /// Extracts mono Float32 samples cleanly from a CoreMedia audio `CMSampleBuffer`,
    /// handling Float32 and Int16 formats as well as interleaved/non-interleaved multi-channel downmix.
    public nonisolated static func extractMonoFloatSamples(
        from sampleBuffer: CMSampleBuffer
    ) -> (samples: [Float], sampleRate: Int)? {
        guard CMSampleBufferIsValid(sampleBuffer),
              CMSampleBufferDataIsReady(sampleBuffer),
              CMSampleBufferGetNumSamples(sampleBuffer) > 0,
              let formatDesc = CMSampleBufferGetFormatDescription(sampleBuffer),
              let asbdPtr = CMAudioFormatDescriptionGetStreamBasicDescription(formatDesc)
        else {
            return nil
        }

        let asbd = asbdPtr.pointee
        let sampleRate = Int(asbd.mSampleRate.rounded())
        guard sampleRate > 0 else { return nil }

        var neededSize = 0
        let sizeStatus = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sampleBuffer,
            bufferListSizeNeededOut: &neededSize,
            bufferListOut: nil,
            bufferListSize: 0,
            blockBufferAllocator: nil,
            blockBufferMemoryAllocator: nil,
            flags: 0,
            blockBufferOut: nil
        )
        guard sizeStatus == noErr || neededSize > 0 else { return nil }

        let allocSize = max(neededSize, MemoryLayout<AudioBufferList>.size)
        let rawPtr = UnsafeMutableRawPointer.allocate(
            byteCount: allocSize,
            alignment: MemoryLayout<AudioBufferList>.alignment
        )
        defer { rawPtr.deallocate() }

        let ablPtr = rawPtr.assumingMemoryBound(to: AudioBufferList.self)
        var blockBuffer: CMBlockBuffer?
        let status = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sampleBuffer,
            bufferListSizeNeededOut: nil,
            bufferListOut: ablPtr,
            bufferListSize: allocSize,
            blockBufferAllocator: kCFAllocatorDefault,
            blockBufferMemoryAllocator: kCFAllocatorDefault,
            flags: kCMSampleBufferFlag_AudioBufferList_Assure16ByteAlignment,
            blockBufferOut: &blockBuffer
        )
        guard status == noErr else { return nil }

        return withExtendedLifetime(blockBuffer) {
            let buffers = UnsafeMutableAudioBufferListPointer(ablPtr)
            guard !buffers.isEmpty else { return nil }

            let isFloat = (asbd.mFormatFlags & kAudioFormatFlagIsFloat) != 0
            let isSignedInt = (asbd.mFormatFlags & kAudioFormatFlagIsSignedInteger) != 0
            let isNonInterleaved = (asbd.mFormatFlags & kAudioFormatFlagIsNonInterleaved) != 0
            let isBigEndian = (asbd.mFormatFlags & kAudioFormatFlagIsBigEndian) != 0
            let channels = max(1, Int(asbd.mChannelsPerFrame))

            if isFloat && asbd.mBitsPerChannel == 32 && !isBigEndian {
                if isNonInterleaved {
                    let channelCount = min(channels, buffers.count)
                    guard channelCount > 0,
                          let firstData = buffers[0].mData
                    else { return nil }
                    let frameCount = Int(buffers[0].mDataByteSize) / MemoryLayout<Float>.size
                    guard frameCount > 0 else { return nil }
                    if channelCount == 1 {
                        let ptr = firstData.bindMemory(to: Float.self, capacity: frameCount)
                        return (Array(UnsafeBufferPointer(start: ptr, count: frameCount)), sampleRate)
                    }
                    var mono = [Float](repeating: 0, count: frameCount)
                    let inv = 1.0 / Float(channelCount)
                    for ch in 0..<channelCount {
                        guard let chData = buffers[ch].mData else { continue }
                        let chCount = min(frameCount, Int(buffers[ch].mDataByteSize) / MemoryLayout<Float>.size)
                        let ptr = chData.bindMemory(to: Float.self, capacity: chCount)
                        for i in 0..<chCount {
                            mono[i] += ptr[i] * inv
                        }
                    }
                    return (mono, sampleRate)
                } else {
                    guard let rawData = buffers[0].mData else { return nil }
                    let totalSamples = Int(buffers[0].mDataByteSize) / MemoryLayout<Float>.size
                    let frameCount = totalSamples / channels
                    guard frameCount > 0 else { return nil }
                    let ptr = rawData.bindMemory(to: Float.self, capacity: totalSamples)
                    if channels == 1 {
                        return (Array(UnsafeBufferPointer(start: ptr, count: frameCount)), sampleRate)
                    }
                    var mono = [Float](repeating: 0, count: frameCount)
                    let inv = 1.0 / Float(channels)
                    for frame in 0..<frameCount {
                        let base = frame * channels
                        var sum: Float = 0
                        for ch in 0..<channels {
                            sum += ptr[base + ch]
                        }
                        mono[frame] = sum * inv
                    }
                    return (mono, sampleRate)
                }
            }

            if isSignedInt && asbd.mBitsPerChannel == 16 {
                let scale: Float = 1.0 / 32768.0
                if isNonInterleaved {
                    let channelCount = min(channels, buffers.count)
                    guard channelCount > 0,
                          buffers[0].mData != nil
                    else { return nil }
                    let frameCount = Int(buffers[0].mDataByteSize) / MemoryLayout<Int16>.size
                    guard frameCount > 0 else { return nil }
                    var mono = [Float](repeating: 0, count: frameCount)
                    let inv = 1.0 / Float(channelCount)
                    for ch in 0..<channelCount {
                        guard let chData = buffers[ch].mData else { continue }
                        let chCount = min(frameCount, Int(buffers[ch].mDataByteSize) / MemoryLayout<Int16>.size)
                        let ptr = chData.bindMemory(to: Int16.self, capacity: chCount)
                        for i in 0..<chCount {
                            let sample = isBigEndian ? Int16(bigEndian: ptr[i]) : Int16(littleEndian: ptr[i])
                            mono[i] += (Float(sample) * scale) * inv
                        }
                    }
                    return (mono, sampleRate)
                } else {
                    guard let rawData = buffers[0].mData else { return nil }
                    let totalSamples = Int(buffers[0].mDataByteSize) / MemoryLayout<Int16>.size
                    let frameCount = totalSamples / channels
                    guard frameCount > 0 else { return nil }
                    let ptr = rawData.bindMemory(to: Int16.self, capacity: totalSamples)
                    var mono = [Float](repeating: 0, count: frameCount)
                    let inv = 1.0 / Float(channels)
                    for frame in 0..<frameCount {
                        let base = frame * channels
                        var sum: Float = 0
                        for ch in 0..<channels {
                            let sample = isBigEndian ? Int16(bigEndian: ptr[base + ch]) : Int16(littleEndian: ptr[base + ch])
                            sum += Float(sample) * scale
                        }
                        mono[frame] = sum * inv
                    }
                    return (mono, sampleRate)
                }
            }

            return nil
        }
    }
}

// MARK: - VideoAudioCaptionEngine Actor

/// Manages scoped L3 video-window system audio capture, half-duplex anti-echo gating,
/// lightweight on-device RMS silence segmentation, local ASR submission, redaction,
/// and memory-only caption ring buffering.
public actor VideoAudioCaptionEngine: VideoAudioCaptionEngineProtocol {
    public static let targetSampleRate: Int = 16000
    public static let defaultLanguage: String = "" // Omit the key unless explicitly set.
    public static let tailGuardSeconds: TimeInterval = 0.4
    public static let speechRMSThreshold: Float = 0.012
    public static let preRollSeconds: TimeInterval = 0.25
    public static let minSegmentSeconds: TimeInterval = 1.2
    public static let maxSegmentSeconds: TimeInterval = 4.0
    public static let silenceFlushSeconds: TimeInterval = 0.4
    public static let minFlushedSpeechSeconds: TimeInterval = 0.2
    public static let minFlushedTotalSeconds: TimeInterval = 0.8
    public static let shortNoiseDiscardSilenceSeconds: TimeInterval = 0.8
    public static let captionTTLSeconds: TimeInterval = 15.0
    public static let maxCaptionEntries: Int = 6
    public static let maxCaptionTotalChars: Int = 320
    public static let maxSingleCaptionChars: Int = 120
    private static let subFrameSamples: Int = 320 // 20ms at 16 kHz

    private struct StoredAudioCaption: Sendable, Equatable {
        let recordedAt: Date
        let text: String
        let endsMidSpeech: Bool
    }

    private struct PendingASRSegment: Sendable {
        let pcm16Data: Data
        let sampleRate: Int
        let target: VideoAudioCaptureTarget
        let scopeEpoch: UInt64
        let speakingGeneration: UInt64
        let recordedAt: Date
        let endsMidSpeech: Bool
    }

    private let captureProvider: any VideoAudioCaptureProviderProtocol
    private let asrClient: any VideoASRClientProtocol
    private let clock: any ClockProtocol
    private let language: String

    public private(set) var isActive: Bool = false
    public private(set) var isCaptureRunning: Bool = false
    public private(set) var activeTarget: VideoAudioCaptureTarget?

    private var activeExcludedBundleIds: Set<String> = []
    private var scopeEpoch: UInt64 = 0
    private var starting = false
    private var failureCount = 0
    private var retryAfter: Date?
    private var lastCallback: Date?
    private var streamStartedAt: Date?
    private var warmup: Task<Void, Never>?
    private var wakeHandler: (@Sendable () async -> Void)?
    private var captionVersion: UInt64 = 0

    // Half-duplex anti-echo state
    private var isSpeaking: Bool = false
    private var speakingEndedAt: Date?
    private var speakingGeneration: UInt64 = 0

    // In-memory PCM segmentation buffers (zero disk persistence)
    private var preRollBuffer: [Float] = []
    private var noiseFloor: Float = 0.0005
    private var candidateDuration: TimeInterval = 0
    private var lastFrameEnd: Date?
    private var lastFrameTime: Date?
    private var flushTask: Task<Void, Never>?
    private var tailDeadline: ContinuousClock.Instant?
    private var roomTone = RoomToneDetector()
    private var segmentSamples: [Float] = []
    private var segmentHasVoice: Bool = false
    private var segmentVoicedDuration: TimeInterval = 0.0
    private var segmentTotalDuration: TimeInterval = 0.0
    private var trailingSilenceDuration: TimeInterval = 0.0

    // Audio stream chunk consumer (guarantees FIFO ordering from capture queue)
    private var chunkContinuation: AsyncStream<(samples: [Float], sampleRate: Int, timestamp: Date)>.Continuation?
    private var chunkConsumerTask: Task<Void, Never>?

    // ASR dispatch state (at most 1 in-flight + 1 latest pending)
    private var activeASRTaskId: UInt64 = 0
    private var asrTask: Task<Void, Never>?
    private var pendingSegment: PendingASRSegment?

    // Memory-only caption ring
    private var entries: [StoredAudioCaption] = []
    private var hasNewCaption: Bool = false

    public var captionCount: Int { entries.count }
    public var bufferedPCMSampleCount: Int { segmentSamples.count }
    public var hasPendingNewCaption: Bool { hasNewCaption }
    internal var hasInFlightASR: Bool { asrTask != nil }

    public init(
        captureProvider: any VideoAudioCaptureProviderProtocol = SystemVideoAudioCaptureProvider(),
        asrClient: any VideoASRClientProtocol,
        clock: any ClockProtocol = SystemClock(),
        language: String = VideoAudioCaptionEngine.defaultLanguage
    ) {
        self.captureProvider = captureProvider
        self.asrClient = asrClient
        self.clock = clock
        self.language = language
    }

    // MARK: - Scope Gate

    public func updateScope(
        enabled: Bool,
        screenMode: ScreenWatchMode,
        category: ScreenAppCategory,
        app: FrontmostAppInfo?,
        excludedBundleIds: Set<String>,
        generation: UInt64,
        windowTitleHash: Int?,
        now: Date
    ) async {
        let eligibleApp: FrontmostAppInfo? = {
            guard enabled,
                  screenMode == .L3,
                  category == .video,
                  let app,
                  !app.bundleId.isEmpty,
                  !SystemVideoAudioCaptureProvider.alwaysExcludedBundleIds.contains(app.bundleId),
                  !excludedBundleIds.contains(app.bundleId)
            else {
                return nil
            }
            return app
        }()

        guard let app = eligibleApp else {
            await invalidateAndClear()
            L3Diagnostics.shared.capture(enabled ? "ineligible" : "disabled")
            return
        }

        let resolvedHash = windowTitleHash ?? app.windowTitle.hashValue
        let nextTarget = VideoAudioCaptureTarget(
            bundleId: app.bundleId,
            appName: app.appName,
            windowTitleHash: resolvedHash,
            generation: generation,
            processID: app.localProcessID, windowID: app.localWindowID, displayID: app.localDisplayID
        )

        let replacingStream = starting || isCaptureRunning
        if nextTarget != activeTarget || activeExcludedBundleIds != excludedBundleIds {
            scopeEpoch &+= 1
            clearScopeData()
            failureCount = 0
            retryAfter = nil
            starting = false
            activeTarget = nextTarget
            activeExcludedBundleIds = excludedBundleIds
            isActive = true
        } else if isCaptureRunning, let last = lastCallback ?? streamStartedAt,
                  now.timeIntervalSince(last) >= 6 {
            if nextTarget.bundleId == "com.google.Chrome" {
                // The verified browser can stay paused for minutes. Only a fresh
                // no-output poll can extend the watchdog; never synthesize PCM.
                let epoch = scopeEpoch
                let waiting = await captureProvider.isWaitingForPlayback(target: nextTarget)
                guard scopeEpoch == epoch, isCaptureRunning, (lastCallback ?? streamStartedAt) == last else { return }
                if waiting {
                    lastCallback = nil
                    streamStartedAt = now
                    return
                }
            }
            await streamFailed(epoch: scopeEpoch)
            return
        } else if isCaptureRunning || starting {
            return
        }
        guard failureCount < 4, now >= (retryAfter ?? .distantPast) else { return }
        await startOrRestartCapture(target: nextTarget, excludedBundleIds: excludedBundleIds,
                                    expectedEpoch: scopeEpoch, replacingStream: replacingStream)
    }

    private func clearScopeData() {
        cancelInFlightASR()
        warmup?.cancel()
        warmup = nil
        resetSegmentBuffer()
        lastFrameEnd = nil
        lastFrameTime = nil
        lastCallback = nil
        streamStartedAt = nil
        noiseFloor = 0.0005
        entries.removeAll()
        hasNewCaption = false
        teardownChunkConsumer()
    }

    // Retry only on a fresh, eligible screen tick. A dead stream must not authorize its own restart.
    private func streamFailed(epoch: UInt64) async {
        guard scopeEpoch == epoch, isActive else { return }
        scopeEpoch &+= 1
        clearScopeData()
        isCaptureRunning = false
        starting = false
        failureCount += 1
        retryAfter = clock.now.addingTimeInterval(min(4, 0.5 * Double(1 << min(failureCount - 1, 3))))
        L3Diagnostics.shared.capture("no_frames")
        await captureProvider.stopCapture()
    }

    // MARK: - Half-Duplex Anti-Echo Gate

    public func isEchoGated(at now: Date) -> Bool {
        if isSpeaking {
            return true
        }
        if let endedAt = speakingEndedAt {
            let elapsed = now.timeIntervalSince(endedAt)
            if elapsed < Self.tailGuardSeconds {
                return true
            }
        }
        return false
    }

    public func updateSpeakingState(isSpeaking speaking: Bool, at now: Date) async {
        if speaking {
            if !isSpeaking {
                isSpeaking = true
                speakingEndedAt = nil
                speakingGeneration &+= 1
                resetSegmentBuffer()
                cancelInFlightASR()
            }
        } else if isSpeaking {
            isSpeaking = false
            speakingEndedAt = now
        }
    }

    // MARK: - PCM Ingestion & RMS Silence Segmenter

    public func ingestPCM(samples: [Float], sampleRate: Int, at now: Date) {
        guard !samples.isEmpty, sampleRate > 0 else { return }
        guard isActive, let target = activeTarget else {
            resetSegmentBuffer()
            return
        }
        lastCallback = now
        if let start = streamStartedAt, now.timeIntervalSince(start) >= 6 { failureCount = 0 }
        L3Diagnostics.shared.capture("pcm")
        guard !isEchoGated(at: now) else {
            resetSegmentBuffer()
            L3Diagnostics.shared.capture("echo")
            return
        }
        if let previous = lastFrameEnd,
           now.timeIntervalSince(previous) >= Self.silenceFlushSeconds || now < (lastFrameTime ?? now) {
            // A missing tail timer (e.g. process sleep) cannot make stale audio young again.
            resetSegmentBuffer()
            L3Diagnostics.shared.capture("dropped")
        }
        lastFrameTime = now
        lastFrameEnd = now.addingTimeInterval(Double(samples.count) / Double(sampleRate))

        let normalizedSamples: [Float]
        if sampleRate == Self.targetSampleRate {
            normalizedSamples = samples
        } else {
            normalizedSamples = Self.resampleLinear(
                samples,
                from: sampleRate,
                to: Self.targetSampleRate
            )
        }
        guard !normalizedSamples.isEmpty else { return }

        let maxPreRollSamples = Int(Self.preRollSeconds * Double(Self.targetSampleRate))
        var offset = 0
        while offset < normalizedSamples.count {
            let available = Int(Self.maxSegmentSeconds * Double(Self.targetSampleRate)) - segmentSamples.count
            let end = min(offset + min(available, Self.subFrameSamples), normalizedSamples.count)
            let frameSlice = normalizedSamples[offset..<end]
            let frameCount = end - offset
            let dt = Double(frameCount) / Double(Self.targetSampleRate)
            offset = end

            let rms = Self.computeRMS(frameSlice)
            // Strong onsets retain the old fast path. Weak speech needs 40 ms above
            // the noise floor. Hysteresis and pre-roll keep low-energy consonants.
            let onset = min(Self.speechRMSThreshold, max(0.0025, noiseFloor * 2.6))
            let threshold = segmentHasVoice ? onset * 0.56 : onset
            candidateDuration = rms >= threshold ? candidateDuration + dt : 0
            let isVoiced = rms >= Self.speechRMSThreshold
                || (rms >= threshold && (segmentHasVoice || candidateDuration >= 0.04))
            if !segmentHasVoice && rms < onset {
                noiseFloor += Float(min(1, dt * 3)) * (rms - noiseFloor)
            }

            if !segmentHasVoice {
                if isVoiced {
                    if !preRollBuffer.isEmpty {
                        segmentSamples.append(contentsOf: preRollBuffer)
                        preRollBuffer.removeAll(keepingCapacity: true)
                    }
                    segmentSamples.append(contentsOf: frameSlice)
                    segmentHasVoice = true
                    segmentVoicedDuration = dt
                    segmentTotalDuration = Double(segmentSamples.count) / Double(Self.targetSampleRate)
                    trailingSilenceDuration = 0.0
                } else {
                    preRollBuffer.append(contentsOf: frameSlice)
                    if preRollBuffer.count > maxPreRollSamples {
                        preRollBuffer.removeFirst(preRollBuffer.count - maxPreRollSamples)
                    }
                }
            } else {
                segmentSamples.append(contentsOf: frameSlice)
                segmentTotalDuration = Double(segmentSamples.count) / Double(Self.targetSampleRate)
                if isVoiced {
                    segmentVoicedDuration += dt
                    trailingSilenceDuration = 0.0
                } else {
                    trailingSilenceDuration += dt
                }

                let hitMaxDuration = segmentTotalDuration >= Self.maxSegmentSeconds
                let stableRoomTone = roomTone.update(rms: rms, duration: dt)
                let hitSilenceFlush = (trailingSilenceDuration >= Self.silenceFlushSeconds || stableRoomTone)
                    && (
                        segmentTotalDuration >= Self.minSegmentSeconds
                            || (segmentVoicedDuration >= Self.minFlushedSpeechSeconds
                                && segmentTotalDuration >= Self.minFlushedTotalSeconds)
                    )

                if hitMaxDuration || hitSilenceFlush {
                    // Don't re-trigger on the same background immediately after a cut.
                    if stableRoomTone { noiseFloor = rms }
                    flushSegment(target: target, recordedAt: now, overlap: hitMaxDuration && isVoiced && !stableRoomTone)
                } else if trailingSilenceDuration >= Self.shortNoiseDiscardSilenceSeconds {
                    resetSegmentBuffer()
                }
            }
        }
        scheduleTailFlush()
    }

    // A sustained noise floor above the onset gate can keep an utterance open for
    // four seconds. Treat a steady, low plateau after a clear level drop like
    // silence. Keep the full pause allowance in both cases to retain short suffixes.
    private struct RoomToneDetector {
        private var voiceLevel: Float = 0
        private var strongDuration: TimeInterval = 0
        private var quietDuration: TimeInterval = 0
        private var quietMin: Float = .infinity
        private var quietMax: Float = 0

        mutating func update(rms: Float, duration: TimeInterval) -> Bool {
            if rms >= VideoAudioCaptionEngine.speechRMSThreshold { strongDuration += duration }
            let weight = Float(min(1, duration * (rms > voiceLevel ? 12 : 1)))
            voiceLevel += weight * (min(rms, 0.1) - voiceLevel)
            guard strongDuration >= 0.4, rms >= 0.0025, rms <= min(0.008, voiceLevel * 0.20) else {
                quietDuration = 0
                quietMin = .infinity
                quietMax = 0
                return false
            }
            if rms < quietMax / 1.6 || rms > quietMin * 1.6 {
                quietDuration = 0
                quietMin = rms
                quietMax = rms
            }
            quietMin = min(quietMin, rms)
            quietMax = max(quietMax, rms)
            quietDuration += duration
            return quietDuration >= VideoAudioCaptionEngine.silenceFlushSeconds
        }
    }

    private func scheduleTailFlush() {
        guard segmentHasVoice else {
            L3Diagnostics.shared.capture("silent")
            return
        }
        // A stopped source need not pay for the silence it already delivered. Keep
        // one timer per active segment instead of making a new task per audio packet.
        let delay = max(0.10, 0.24 - trailingSilenceDuration)
        let next = ContinuousClock.now.advanced(by: .seconds(delay))
        if let previous = tailDeadline, next < previous - .milliseconds(10) {
            flushTask?.cancel()
            flushTask = nil
        }
        tailDeadline = next
        guard flushTask == nil, let deadline = tailDeadline else { return }
        flushTask = Task { [weak self] in
            var wake = deadline
            while !Task.isCancelled {
                do { try await Task.sleep(until: wake, clock: .continuous) } catch { return }
                guard let next = await self?.nextTailCheck() else { return }
                wake = next
            }
        }
    }

    private func nextTailCheck() -> ContinuousClock.Instant? {
        guard !Task.isCancelled, let deadline = tailDeadline else { return nil }
        if deadline > .now { return deadline }
        flushAfterPause()
        return nil
    }

    private func flushAfterPause() {
        guard !Task.isCancelled, isActive, let target = activeTarget, let last = lastFrameTime,
              !isEchoGated(at: clock.now), clock.now.timeIntervalSince(last) <= Self.captionTTLSeconds
        else { if !Task.isCancelled { resetSegmentBuffer() }; return }
        flushSegment(target: target, recordedAt: last, overlap: false)
    }

    private func flushSegment(target: VideoAudioCaptureTarget, recordedAt: Date, overlap: Bool) {
        guard segmentVoicedDuration >= 0.08 else {
            resetSegmentBuffer()
            L3Diagnostics.shared.capture("dropped")
            return
        }
        let pcm16 = Self.encodePCM16LE(segmentSamples)
        let tail = overlap ? Array(segmentSamples.suffix(Self.targetSampleRate / 5)) : []
        resetSegmentBuffer()
        preRollBuffer = tail
        L3Diagnostics.shared.capture("segment")
        submitSegment(.init(pcm16Data: pcm16, sampleRate: Self.targetSampleRate, target: target,
                            scopeEpoch: scopeEpoch, speakingGeneration: speakingGeneration,
                            recordedAt: recordedAt, endsMidSpeech: overlap))
    }

    // MARK: - Snapshot Consumption & Teardown

    public func setCaptionWakeHandler(_ handler: (@Sendable () async -> Void)?) {
        wakeHandler = handler
    }

    public func acknowledgeCaption(version: UInt64) {
        if version == captionVersion { hasNewCaption = false }
    }

    public func consumeSnapshot(
        forGeneration generation: UInt64, bundleId: String, appName: String, titleHash: Int, now: Date
    ) -> VideoAudioCaptionSnapshot {
        let snapshot = peekSnapshot(forGeneration: generation, bundleId: bundleId, appName: appName,
                                    titleHash: titleHash, now: now)
        acknowledgeCaption(version: snapshot.version)
        return snapshot
    }

    public func peekSnapshot(
        forGeneration generation: UInt64,
        bundleId: String,
        appName: String,
        titleHash: Int,
        now: Date
    ) -> VideoAudioCaptionSnapshot {
        guard isActive,
              let target = activeTarget,
              target.generation == generation,
              target.bundleId == bundleId,
              target.appName == appName,
              target.windowTitleHash == titleHash
        else {
            return .empty
        }

        // A caption may have landed between the caller's frame capture and this actor hop.
        let now = max(now, clock.now)
        pruneCaptions(now: now)
        let mapped = entries.map { entry -> AudioCaptionEntry in
            let age = max(0.0, now.timeIntervalSince(entry.recordedAt))
            let roundedAge = (age * 10.0).rounded() / 10.0
            return AudioCaptionEntry(secondsAgo: roundedAge, text: entry.text)
        }
        let hadNew = hasNewCaption && !mapped.isEmpty
        // A short spike by itself is insufficient. Include pending recognition so
        // the last observation credit cannot race the handoff from PCM to ASR.
        let recognizing = asrTask != nil || pendingSegment != nil
        return VideoAudioCaptionSnapshot(
            entries: mapped, hasNewCaption: hadNew, version: captionVersion,
            hasPendingSpeech: segmentVoicedDuration >= 0.04 || recognizing,
            endsMidSpeech: entries.last?.endsMidSpeech ?? false,
            hasSustainedSpeech: segmentVoicedDuration >= Self.minFlushedSpeechSeconds || recognizing,
            hasClosingSpeech: recognizing || trailingSilenceDuration >= 0.06
        )
    }

    public func invalidateAndClear() async {
        let shouldStopCapture = isCaptureRunning || starting || chunkContinuation != nil
        scopeEpoch &+= 1
        isActive = false
        starting = false
        isCaptureRunning = false
        activeTarget = nil
        activeExcludedBundleIds = []
        clearScopeData()
        if shouldStopCapture {
            L3Diagnostics.shared.capture("stopped")
            await captureProvider.stopCapture()
        }
    }

    public func stop() async {
        await invalidateAndClear()
        isSpeaking = false
        speakingEndedAt = nil
    }

    // MARK: - Static Pure Audio & Formatting Helpers

    public nonisolated static func computeRMS(_ samples: ArraySlice<Float>) -> Float {
        guard !samples.isEmpty else { return 0 }
        var sumSquares: Double = 0
        for sample in samples {
            let v = Double(sample)
            sumSquares += v * v
        }
        return Float(sqrt(sumSquares / Double(samples.count)))
    }

    public nonisolated static func encodePCM16LE(_ samples: [Float]) -> Data {
        guard !samples.isEmpty else { return Data() }
        var data = Data(count: samples.count * MemoryLayout<Int16>.size)
        data.withUnsafeMutableBytes { rawBuffer in
            guard let dst = rawBuffer.bindMemory(to: Int16.self).baseAddress else { return }
            for i in 0..<samples.count {
                let clamped = max(-1.0 as Float, min(1.0 as Float, samples[i]))
                let quantized: Int16
                if clamped >= 1.0 {
                    quantized = Int16.max
                } else if clamped <= -1.0 {
                    quantized = Int16.min
                } else {
                    quantized = Int16((clamped * 32767.0).rounded())
                }
                dst[i] = quantized.littleEndian
            }
        }
        return data
    }

    public nonisolated static func resampleLinear(
        _ samples: [Float],
        from sourceRate: Int,
        to targetRate: Int
    ) -> [Float] {
        guard !samples.isEmpty, sourceRate > 0, targetRate > 0 else { return [] }
        if sourceRate == targetRate { return samples }
        let ratio = Double(sourceRate) / Double(targetRate)
        let outputCount = max(1, Int((Double(samples.count) / ratio).rounded()))
        var output = [Float](repeating: 0, count: outputCount)
        let maxIndex = samples.count - 1
        for i in 0..<outputCount {
            let srcPos = Double(i) * ratio
            let idx0 = min(maxIndex, Int(srcPos))
            let idx1 = min(maxIndex, idx0 + 1)
            let frac = Float(srcPos - Double(idx0))
            output[i] = samples[idx0] * (1.0 - frac) + samples[idx1] * frac
        }
        return output
    }

    private nonisolated static func normalizeAndRedactCaption(_ rawText: String) -> String {
        let redacted = SecretRedactor.redact(rawText)
        let collapsed = redacted
            .split(whereSeparator: { $0.isWhitespace })
            .joined(separator: " ")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        guard !collapsed.isEmpty else { return "" }
        if collapsed.count > maxSingleCaptionChars {
            return String(collapsed.prefix(maxSingleCaptionChars))
        }
        return collapsed
    }

    // MARK: - Internal Helpers

    private func resetSegmentBuffer() {
        flushTask?.cancel()
        flushTask = nil
        tailDeadline = nil
        roomTone = RoomToneDetector()
        candidateDuration = 0
        preRollBuffer.removeAll()
        segmentSamples.removeAll()
        segmentHasVoice = false
        segmentVoicedDuration = 0.0
        segmentTotalDuration = 0.0
        trailingSilenceDuration = 0.0
    }

    private func cancelInFlightASR() {
        activeASRTaskId &+= 1
        asrTask?.cancel()
        asrTask = nil
        pendingSegment = nil
    }

    private func teardownChunkConsumer() {
        chunkContinuation?.finish()
        chunkContinuation = nil
        chunkConsumerTask?.cancel()
        chunkConsumerTask = nil
    }

    private func startOrRestartCapture(
        target: VideoAudioCaptureTarget, excludedBundleIds: Set<String>,
        expectedEpoch: UInt64, replacingStream: Bool
    ) async {
        starting = true
        L3Diagnostics.shared.capture("starting")
        // An interrupted startup may already own a native stream.
        if replacingStream {
            isCaptureRunning = false
            await captureProvider.stopCapture()
        }
        guard isActive, scopeEpoch == expectedEpoch else { return }
        guard !Task.isCancelled else { starting = false; return }

        let (stream, continuation) = AsyncStream<(samples: [Float], sampleRate: Int, timestamp: Date)>.makeStream(
            bufferingPolicy: .bufferingNewest(32)
        )
        chunkContinuation = continuation
        chunkConsumerTask = Task { [weak self] in
            for await chunk in stream {
                guard !Task.isCancelled else { break }
                await self?.receive(chunk.samples, chunk.sampleRate, chunk.timestamp, epoch: expectedEpoch)
            }
        }
        do {
            try await captureProvider.startCapture(
                target: target,
                excludedBundleIds: excludedBundleIds,
                onSamples: { samples, sampleRate, timestamp in
                    if case .dropped = continuation.yield((samples, sampleRate, timestamp)) {
                        L3Diagnostics.shared.capture("dropped")
                    }
                },
                onStopped: { [weak self] in Task { await self?.streamFailed(epoch: expectedEpoch) } }
            )
        } catch {
            await streamFailed(epoch: expectedEpoch)
            return
        }
        // Old completions never own the new delegate, continuation, or stream.
        guard scopeEpoch == expectedEpoch, isActive else { return }
        guard !Task.isCancelled else { await invalidateAndClear(); return }
        starting = false
        isCaptureRunning = true
        streamStartedAt = clock.now
        if lastCallback == nil { L3Diagnostics.shared.capture("no_frames") }
        if let local = asrClient as? LocalVideoASRClient {
            let source = captureProvider is SystemVideoAudioCaptureProvider ? target : nil
            warmup = Task {
                do { try await local.prewarm(target: source) }
                catch { if !Task.isCancelled { L3Diagnostics.shared.capture("asr_error") } }
            }
        }
    }

    private func receive(_ samples: [Float], _ rate: Int, _ timestamp: Date, epoch: UInt64) {
        guard scopeEpoch == epoch, !Task.isCancelled else { return }
        ingestPCM(samples: samples, sampleRate: rate, at: timestamp)
    }

    private func submitSegment(_ segment: PendingASRSegment) {
        if asrTask == nil {
            startASRTask(for: segment)
        } else {
            // Keep at most 1 in-flight + 1 latest pending segment so backlog never builds up.
            if pendingSegment != nil { L3Diagnostics.shared.capture("dropped") }
            pendingSegment = segment
        }
    }

    private func startASRTask(for segment: PendingASRSegment) {
        activeASRTaskId &+= 1
        let taskId = activeASRTaskId
        let client = asrClient
        let lang = language
        let source = captureProvider is SystemVideoAudioCaptureProvider ? segment.target : nil
        asrTask = Task { [weak self] in
            let result: VideoASRTranscriptionResult?
            do {
                try Task.checkCancellation()
                if let local = client as? LocalVideoASRClient {
                    result = try await local.transcribe(pcm16Data: segment.pcm16Data, sampleRate: segment.sampleRate,
                                                        language: lang, target: source)
                } else {
                    result = try await client.transcribe(pcm16Data: segment.pcm16Data,
                                                         sampleRate: segment.sampleRate, language: lang)
                }
            } catch {
                if !Task.isCancelled { L3Diagnostics.shared.capture(error is CancellationError ? "dropped" : "asr_error") }
                result = nil
            }
            await self?.handleASRCompletion(
                taskId: taskId,
                segment: segment,
                result: result
            )
        }
    }

    private func handleASRCompletion(
        taskId: UInt64,
        segment: PendingASRSegment,
        result: VideoASRTranscriptionResult?
    ) {
        let isCurrentTask = (taskId == activeASRTaskId)
        if isCurrentTask {
            asrTask = nil
        }

        let now = clock.now
        let passesGuards = !Task.isCancelled
            && isCurrentTask
            && isActive
            && scopeEpoch == segment.scopeEpoch
            && activeTarget == segment.target
            && speakingGeneration == segment.speakingGeneration
            && !isEchoGated(at: now)
            && !isEchoGated(at: segment.recordedAt)

        if passesGuards, let result {
            L3Diagnostics.shared.capture(result.diagnostic)
        }
        let previousVersion = captionVersion
        if passesGuards, let result, result.speech, now.timeIntervalSince(segment.recordedAt) <= Self.captionTTLSeconds {
            pruneCaptions(now: now)
            let cleaned = Self.normalizeAndRedactCaption(result.text)
            if !cleaned.isEmpty && entries.last?.text != cleaned {
                entries.append(StoredAudioCaption(recordedAt: segment.recordedAt, text: cleaned,
                                                  endsMidSpeech: segment.endsMidSpeech))
                pruneCaptions(now: max(now, segment.recordedAt))
                captionVersion &+= 1
                hasNewCaption = true
                L3Diagnostics.shared.capture("transcribed")
                if let wakeHandler { Task { await wakeHandler() } }
            } else { L3Diagnostics.shared.capture("filtered") }
        }

        if isCurrentTask, let next = pendingSegment {
            pendingSegment = nil
            if isActive,
               next.scopeEpoch == scopeEpoch,
               next.target == activeTarget,
               next.speakingGeneration == speakingGeneration,
               clock.now.timeIntervalSince(next.recordedAt) <= Self.captionTTLSeconds,
               !isEchoGated(at: clock.now),
               !isEchoGated(at: next.recordedAt)
            {
                startASRTask(for: next)
            }
        }
        // If a follow-up produced no usable words, release the pending prefix
        // without creating another caption or resurrecting an acknowledged one.
        if passesGuards, previousVersion == captionVersion, asrTask == nil, hasNewCaption,
           let wakeHandler {
            pruneCaptions(now: now)
            if hasNewCaption { Task { await wakeHandler() } }
        }
    }

    private func pruneCaptions(now: Date) {
        entries.removeAll { entry in
            let age = now.timeIntervalSince(entry.recordedAt)
            return !age.isFinite || age > Self.captionTTLSeconds || age < 0
        }
        if entries.isEmpty && hasNewCaption {
            hasNewCaption = false
            L3Diagnostics.shared.scheduling("expired")
        }
        if entries.count > Self.maxCaptionEntries {
            entries.removeFirst(entries.count - Self.maxCaptionEntries)
        }
        var totalChars = entries.reduce(0) { $0 + $1.text.count }
        while totalChars > Self.maxCaptionTotalChars && entries.count > 1 {
            let removed = entries.removeFirst()
            totalChars -= removed.text.count
        }
    }
}
