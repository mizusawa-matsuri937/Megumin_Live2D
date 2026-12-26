import CoreAudio
import Darwin
import Foundation
import Security

/// An immutable process instance, not merely a reusable PID or a bundle identifier.
struct ChromeProcessIdentity: Equatable, Sendable {
    let pid: pid_t
    let parent: pid_t
    let started: UInt64
    let path: String

    static func read(_ pid: pid_t) -> Self? {
        var info = proc_bsdinfo()
        let size = Int32(MemoryLayout<proc_bsdinfo>.stride)
        guard pid > 0, proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, size) == size,
              info.pbi_pid == UInt32(pid), info.pbi_uid == geteuid(),
              let parent = pid_t(exactly: info.pbi_ppid), info.pbi_start_tvsec > 0 else { return nil }
        var path = [CChar](repeating: 0, count: 4096)
        guard path.withUnsafeMutableBytes({ proc_pidpath(pid, $0.baseAddress, UInt32($0.count)) }) > 0,
              let string = String(bytes: path.prefix { $0 != 0 }.map { UInt8(bitPattern: $0) }, encoding: .utf8)
        else { return nil }
        return Self(pid: pid, parent: parent, started: info.pbi_start_tvsec * 1_000_000 + info.pbi_start_tvusec,
                    path: string)
    }

    private static let executable = "/Google Chrome.app/Contents/MacOS/Google Chrome"
    var isBrowser: Bool { path.hasSuffix(Self.executable) }

    func isHelper(of browser: Self) -> Bool {
        guard browser.isBrowser, parent == browser.pid, started >= browser.started, pid != browser.pid else {
            return false
        }
        let root = browser.path.dropLast("MacOS/Google Chrome".count)
        let prefix = root + "Frameworks/Google Chrome Framework.framework/Versions/"
        guard path.hasPrefix(prefix) else { return false }
        let parts = path.dropFirst(prefix.count).split(separator: "/", omittingEmptySubsequences: false)
        guard parts.count == 6, !parts[0].isEmpty, parts[0].first != ".",
              parts[0].allSatisfy({ $0 == "." || $0.isNumber }), parts[1] == "Helpers",
              parts[3] == "Contents", parts[4] == "MacOS", parts[2] == parts[5] + ".app" else { return false }
        return parts[5] == "Google Chrome Helper" || parts[5] == "Google Chrome Helper (Aperitif)"
    }

    func signedByGoogle(helper: Bool) -> Bool {
        let identifier = helper ? "com.google.Chrome.helper" : "com.google.Chrome"
        let rule = "anchor apple generic and identifier \"\(identifier)\" and certificate leaf[subject.OU] = \"EQHXZ8M8AV\""
        var requirement: SecRequirement?
        var code: SecCode?
        let attributes = [kSecGuestAttributePid as String: NSNumber(value: pid)] as CFDictionary
        return SecRequirementCreateWithString(rule as CFString, [], &requirement) == errSecSuccess
            && requirement.map { requirement in
                SecCodeCopyGuestWithAttributes(nil, attributes, [], &code) == errSecSuccess &&
                code.map { SecCodeCheckValidity($0, [], requirement) == errSecSuccess } == true
            } == true && Self.read(pid) == self
    }
}

struct ChromeAudioRoute: Equatable, Sendable {
    let helper: ChromeProcessIdentity
    let object: AudioObjectID
}

/// The same foreground grant must never migrate to a new helper, even after a stream retry.
actor ChromeProcessAudio {
    nonisolated let target: VideoAudioCaptureTarget
    private let browser: ChromeProcessIdentity
    private var bound: ChromeAudioRoute?
    private var lastIdle: ContinuousClock.Instant?

    var recentlyIdle: Bool {
        guard let lastIdle else { return false }
        return lastIdle.duration(to: .now) < .seconds(1)
    }

    init(target: VideoAudioCaptureTarget) throws {
        guard target.bundleId == "com.google.Chrome", target.displayID != nil, target.windowID != nil,
              let pid = target.processID, let browser = ChromeProcessIdentity.read(pid),
              browser.isBrowser, browser.signedByGoogle(helper: false) else { throw Failure.browser }
        self.target = target
        self.browser = browser
    }

    enum Failure: String, Error {
        case browser, children, ambiguous, identity, signature, process, input, tap, format, aggregate, io, start
    }

    @available(macOS 14.2, *)
    private static func audioObject(_ pid: pid_t) throws -> AudioObjectID {
        var pid = pid
        var object = AudioObjectID(kAudioObjectUnknown)
        var size = UInt32(MemoryLayout<AudioObjectID>.size)
        var address = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyTranslatePIDToProcessObject,
                                                mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
        guard AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &address,
                UInt32(MemoryLayout<pid_t>.size), &pid, &size, &object) == noErr else { throw Failure.process }
        return object
    }

    private static func property<T>(_ object: AudioObjectID, _ selector: AudioObjectPropertySelector, _ initial: T) throws -> T {
        var value = initial
        var address = AudioObjectPropertyAddress(mSelector: selector, mScope: kAudioObjectPropertyScopeGlobal,
                                                mElement: kAudioObjectPropertyElementMain)
        let status = withUnsafeMutableBytes(of: &value) { bytes in
            var size = UInt32(bytes.count)
            return AudioObjectGetPropertyData(object, &address, 0, nil, &size, bytes.baseAddress!)
        }
        guard status == noErr else { throw Failure.process }
        return value
    }

    @available(macOS 14.2, *)
    private func route() throws -> ChromeAudioRoute? {
        guard ChromeProcessIdentity.read(browser.pid) == browser else { throw Failure.browser }
        // Never enumerate other applications' audio objects. Resolve only direct children.
        var children = [pid_t](repeating: 0, count: 256)
        let count = children.withUnsafeMutableBytes { proc_listchildpids(browser.pid, $0.baseAddress, Int32($0.count)) }
        guard count >= 0, children.last == 0 else { throw Failure.children }
        var active: [(pid_t, AudioObjectID)] = []
        for pid in children where pid > 0 {
            let object = try Self.audioObject(pid)
            if object == kAudioObjectUnknown { continue }
            let output = try Self.property(object, kAudioProcessPropertyIsRunningOutput, UInt32(0))
            if output != 0 { active.append((pid, object)) }
        }
        guard !active.isEmpty else {
            if let bound, ChromeProcessIdentity.read(bound.helper.pid) != bound.helper { throw Failure.identity }
            return nil
        }
        guard active.count == 1, let (pid, object) = active.first else { throw Failure.ambiguous }
        guard try Self.property(object, kAudioProcessPropertyPID, pid_t(-1)) == pid,
              let helper = ChromeProcessIdentity.read(pid), helper.isHelper(of: browser) else { throw Failure.identity }
        let bundle = try Self.property(object, kAudioProcessPropertyBundleID, Optional<Unmanaged<CFString>>.none)
        guard let bundle, bundle.takeRetainedValue() as String == "com.google.Chrome.helper" else { throw Failure.identity }
        guard try Self.property(object, kAudioProcessPropertyIsRunningInput, UInt32(1)) == 0 else { throw Failure.input }
        let selected = ChromeAudioRoute(helper: helper, object: object)
        if let bound {
            guard bound == selected else { throw Failure.identity }
        } else {
            guard helper.signedByGoogle(helper: true) else { throw Failure.signature }
            bound = selected
        }
        return selected
    }

    @available(macOS 14.2, *)
    func run(
        clock: any ClockProtocol,
        isFrontmost: @escaping @Sendable () async -> Bool,
        onSamples: @escaping VideoAudioChunkHandler,
        onStopped: @escaping @Sendable () -> Void
    ) async {
        let tap = ChromeOutputTap()
        L3Diagnostics.shared.capture("chrome_wait")
        defer {
            lastIdle = nil
            tap.close()
            if !Task.isCancelled { onStopped() }
        }
        do {
            while !Task.isCancelled {
                guard await isFrontmost(), !Task.isCancelled else { return }
                if let active = try route() {
                    if !tap.running {
                        guard await isFrontmost(), !Task.isCancelled, try route() == active else { return }
                        try tap.start(active.object)
                        // A system permission dialog can outlive the selected window.
                        guard await isFrontmost(), !Task.isCancelled, try route() == active else { return }
                    }
                    if let (block, rate) = tap.drain(), !Task.isCancelled {
                        onSamples(block, rate, clock.now.addingTimeInterval(-Double(block.count) / Double(rate)))
                    }
                } else {
                    // A pause can last minutes. Tear down the live tap once and keep
                    // only the pinned identity for the next confirmed output.
                    if tap.running {
                        tap.close()
                        L3Diagnostics.shared.capture("chrome_wait")
                    }
                    lastIdle = .now
                }
                try await Task.sleep(for: .milliseconds(40))
            }
        } catch let error as Failure {
            Self.report(error)
        } catch { /* cancellation */ }
    }

    private static func report(_ reason: Failure) {
        L3Diagnostics.shared.capture("chrome_unavailable")
    }
}

@available(macOS 14.2, *)
final class ChromeOutputTap {
    private typealias Failure = ChromeProcessAudio.Failure
    private var tap = AudioObjectID(kAudioObjectUnknown)
    private var aggregate = AudioObjectID(kAudioObjectUnknown)
    private var io: AudioDeviceIOProcID?
    private var input: ChromeAudioBuffer?
    var running: Bool { io != nil }

    static func description(for object: AudioObjectID) throws -> CATapDescription {
        guard object != kAudioObjectUnknown, object != kAudioObjectSystemObject else { throw Failure.process }
        let desc = CATapDescription(monoMixdownOfProcesses: [object])
        desc.uuid = UUID()
        desc.isPrivate = true
        desc.isExclusive = false
        desc.muteBehavior = .unmuted
        if #available(macOS 26, *) {
            desc.isProcessRestoreEnabled = false
            guard desc.bundleIDs.isEmpty else { throw Failure.tap }
        }
        guard desc.processes == [object], !desc.isExclusive else { throw Failure.tap }
        return desc
    }

    static func composition(_ uid: UUID) -> [String: Any] {
        [
            kAudioAggregateDeviceNameKey: "Megumin Chrome Audio",
            kAudioAggregateDeviceUIDKey: UUID().uuidString,
            kAudioAggregateDeviceIsPrivateKey: true,
            kAudioAggregateDeviceTapListKey: [[kAudioSubTapUIDKey: uid.uuidString]],
            kAudioAggregateDeviceTapAutoStartKey: false
        ]
    }

    func start(_ object: AudioObjectID) throws {
        let desc = try Self.description(for: object)
        guard AudioHardwareCreateProcessTap(desc, &tap) == noErr, tap != kAudioObjectUnknown else { throw Failure.tap }
        var format = AudioStreamBasicDescription()
        var size = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
        var address = AudioObjectPropertyAddress(mSelector: kAudioTapPropertyFormat, mScope: kAudioObjectPropertyScopeGlobal,
                                                mElement: kAudioObjectPropertyElementMain)
        guard AudioObjectGetPropertyData(tap, &address, 0, nil, &size, &format) == noErr,
              format.mFormatID == kAudioFormatLinearPCM, format.mFormatFlags & kAudioFormatFlagIsFloat != 0,
              format.mBitsPerChannel == 32, format.mChannelsPerFrame == 1,
              format.mSampleRate.isFinite, (8000...192000).contains(format.mSampleRate) else { throw Failure.format }
        let spec = Self.composition(desc.uuid) as CFDictionary
        guard AudioHardwareCreateAggregateDevice(spec, &aggregate) == noErr,
              aggregate != kAudioObjectUnknown else { throw Failure.aggregate }
        let buffer = ChromeAudioBuffer(sampleRate: Int(format.mSampleRate))
        input = buffer
        let status = AudioDeviceCreateIOProcIDWithBlock(&io, aggregate, nil) { _, data, _, _, _ in
            guard data.pointee.mNumberBuffers == 1 else { return }
            buffer.append(data.pointee.mBuffers)
        }
        guard status == noErr, let io else { throw Failure.io }
        guard !Task.isCancelled, AudioDeviceStart(aggregate, io) == noErr else { throw Failure.start }
    }

    func drain() -> ([Float], Int)? { input?.drain() }

    func close() {
        if let io {
            AudioDeviceStop(aggregate, io)
            AudioDeviceDestroyIOProcID(aggregate, io)
            self.io = nil
        }
        if aggregate != kAudioObjectUnknown { AudioHardwareDestroyAggregateDevice(aggregate); aggregate = 0 }
        if tap != kAudioObjectUnknown { AudioHardwareDestroyProcessTap(tap); tap = 0 }
        input?.clear()
        input = nil
    }
    deinit { close() }
}

/// The audio callback only copies into a fixed, private buffer and never blocks.
final class ChromeAudioBuffer: @unchecked Sendable {
    private let lock = NSLock()
    private let rate: Int
    private var data: [Float]
    private var count = 0
    init(sampleRate: Int) {
        rate = sampleRate
        data = Array(repeating: 0, count: sampleRate / 5)
    }

    func append(_ buffer: AudioBuffer) {
        guard buffer.mNumberChannels == 1, let source = buffer.mData,
              buffer.mDataByteSize % 4 == 0, lock.try() else { return }
        defer { lock.unlock() }
        let frames = Int(buffer.mDataByteSize / 4)
        guard frames <= data.count - count else { eraseBufferedSamples(); return }
        data.withUnsafeMutableBufferPointer { dest in
            dest.baseAddress!.advanced(by: count).update(from: source.assumingMemoryBound(to: Float.self), count: frames)
        }
        count += frames
    }

    func drain() -> ([Float], Int)? {
        lock.withLock {
            guard count > 0 else { return nil }
            defer { eraseBufferedSamples() }
            return (Array(data.prefix(count)), rate)
        }
    }

    func clear() { lock.withLock { eraseBufferedSamples() } }

    private func eraseBufferedSamples() {
        data.withUnsafeMutableBufferPointer { $0.baseAddress?.update(repeating: 0, count: count) }
        count = 0
    }
}
