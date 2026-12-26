import Foundation

/// Session-only, bounded and content-free. Never retain the HTTP/bridge dictionaries.
final class L3Diagnostics: @unchecked Sendable {
    static let shared = L3Diagnostics()
    private let lock = NSLock()
    private let now: @Sendable () -> TimeInterval
    private var counters: [String: Int] = [:]
    private var input = "no_frames", recognition = "", wait = "", result = "", audio = ""
    private var lastPCM: Double?, lastTranscript: Double?, firstPlaybackMS: Int?
    private var firstSegmentMS: Int?, totalMS: Int?
    private var started = 0.0
    private var observation: UUID?
    private var attached = 0, received = 0
    private var captionVersion: UInt64?
    private var sequence = 0

    init(now: @escaping @Sendable () -> TimeInterval = { ProcessInfo.processInfo.systemUptime }) {
        self.now = now
    }

    private static let inputs = [
        "disabled":"未启用", "ineligible":"窗口不符，仅看画面", "starting":"正在连接",
        "no_frames":"未收到样本", "pcm":"正在采集", "silent":"未检测到人声",
        "echo":"播音防回声", "stopped":"采集已停", "browser":"需授权当前浏览器应用",
        "chrome_wait":"正在等待 Chrome 输出声音",
        "chrome_unavailable":"未确认 Chrome 音源，仅看画面",
        "chrome_permission":"Chrome 系统音频未获授权，仅看画面"
    ]
    private static let recognitionStates = [
        "asr_silent":"未检测到人声", "asr_ready":"本地服务就绪", "vad_degraded":"人声检测降级",
        "segment":"已切段", "speech":"检测到人声", "loading":"加载中", "asr_error":"转写服务异常",
        "filtered":"没有有效对白", "transcribed":"已转写", "dropped":"已丢弃"
    ]
    private static let waits = [
        "joining":"等待同段后续对白",
        "budget":"等待额度", "in_flight":"观察进行中", "next_look":"等待下次观察",
        "busy":"用户交互或播音中", "expired":"对白已过期", "static":"画面静止",
        "ready":"待观察", "cancelled":"已取消", "window_changed":"已切换窗口"
    ]
    private static let results = [
        "published":"已发布", "observed":"模型选择静默", "cancelled":"已取消",
        "window_changed":"已结束旧窗口观察",
        "timeout":"首句前超时", "tail_timeout":"首句后超时", "tail_error":"首句后异常",
        "failed":"请求失败", "network_error":"连接失败", "busy":"本轮忙碌", "pending":"等待模型",
        "before_request":"发送前失败", "before_first":"首句前失败",
        "skipped":"跳过观察"
    ]
    private static let playbackStates = [
        "bubble":"仅气泡", "no_target":"无播音目标", "waiting":"尚未起播", "playing":"播放中",
        "ended":"已播毕", "failed":"播放失败", "cancelled":"已停止"
    ]

    func capture(_ reason: String, count: Int = 1) {
        lock.withLock {
            guard Self.inputs[reason] != nil || Self.recognitionStates[reason] != nil else { return }
            counters[reason, default: 0] &+= max(0, count)
            if Self.inputs[reason] != nil {
                // The generic stream teardown must not hide a more specific source failure.
                if reason == "no_frames", input.hasPrefix("chrome_") { return }
                input = reason
                if reason == "pcm" { lastPCM = now() }
                if reason.hasPrefix("chrome_") || ["disabled","stopped","ineligible","starting","browser"].contains(reason) {
                    lastPCM = nil
                    recognition = ""
                    lastTranscript = nil
                }
            } else {
                recognition = reason
                if reason == "transcribed" { lastTranscript = now(); wait = "ready" }
            }
        }
    }

    func scheduling(_ reason: String) {
        lock.withLock {
            guard Self.waits[reason] != nil else { return }
            wait = reason
            // Keep the ID only for the matching player's final audio callbacks.
            if reason == "window_changed" { result = reason }
            if reason == "cancelled" {
                observation = nil
                result = "cancelled"
                audio = "cancelled"
            }
        }
    }

    func begin(observationID: String, version: UInt64?, count: Int) {
        guard let id = UUID(uuidString: observationID) else { return }
        lock.withLock {
            sequence &+= 1
            observation = id
            captionVersion = version
            attached = min(6, max(0, count))
            received = 0
            started = now()
            wait = ""
            result = "pending"
            audio = ""
            firstPlaybackMS = nil
            firstSegmentMS = nil
            totalMS = nil
        }
    }

    func finish(observationID: String, response: [String: Any]) {
        lock.withLock {
            guard let id = UUID(uuidString: observationID), id == observation, result != "window_changed" else { return }
            let code = response["outcome"] as? String ?? ""
            result = Self.results[code] != nil ? code : "skipped"
            if result == "failed", let stage = response["failure_stage"] as? String,
               stage == "before_request" || stage == "before_first" { result = stage }
            received = min(attached, max(0, response["caption_count"] as? Int ?? 0))
            totalMS = elapsed()
            if let ms = response["first_segment_ms"] as? NSNumber, (0...60000).contains(ms.intValue) {
                firstSegmentMS = ms.intValue
            }
            if audio.isEmpty, ["published","tail_timeout","tail_error"].contains(result) {
                if response["should_speak"] as? Bool == true {
                    audio = (response["audio_target_client_id"] as? String ?? "").isEmpty ? "no_target" : "waiting"
                } else {
                    audio = "bubble"
                }
            }
        }
    }

    func isCurrent(_ observationID: String) -> Bool {
        guard let id = UUID(uuidString: observationID) else { return false }
        return lock.withLock {
            id == observation && result != "cancelled" && audio != "cancelled" && elapsed() < 30_000
        }
    }

    func playback(observationID: String, state: String) {
        lock.withLock {
            guard let id = UUID(uuidString: observationID), id == observation,
                  Self.playbackStates[state] != nil, audio != "cancelled" else { return }
            if state == "playing", firstPlaybackMS == nil { firstPlaybackMS = elapsed() }
            audio = state
        }
    }

    private func elapsed() -> Int { Int(max(0, now() - started) * 1000) }

    func lines(enabled: Bool) -> [String] {
        lock.withLock {
            var rows: [String] = []
            if enabled {
                let age = lastPCM.map { " · \(Int(max(0, now() - $0))) 秒前有样本" } ?? ""
                rows.append("音频　" + (Self.inputs[input] ?? "等待采集") + age)
                let success = lastTranscript.map { " · \(Int(max(0, now() - $0))) 秒前成功" } ?? ""
                rows.append("识别　" + (Self.recognitionStates[recognition] ?? "等待人声") + success)
                rows.append("本次运行　回调 \(counters["pcm", default: 0]) · 切段 \(counters["segment", default: 0]) · 人声 \(counters["speech", default: 0])")
                rows.append("本地识别　转写 \(counters["transcribed", default: 0]) · 过滤 \(counters["filtered", default: 0]) · 丢弃 \(counters["dropped", default: 0])")
            } else {
                rows.append("音频　未启用")
            }
            if let status = Self.waits[wait] { rows.append("调度　" + status) }
            if let outcome = Self.results[result] {
                let version = captionVersion.map { "对白 #\($0) · " } ?? ""
                let delivery = result == "pending" ? "等待回执" : "入模 \(received) 句"
                rows.append("观察 #\(sequence)　\(version)附带 \(attached) 句 · \(delivery)")
                rows.append("结果　" + outcome + (Self.playbackStates[audio].map { " · " + $0 } ?? ""))
                func ms(_ t: Int?) -> String { t.map { "\($0) ms" } ?? "—" }
                rows.append("首段 \(ms(firstSegmentMS)) · 起播 \(ms(firstPlaybackMS)) · 全程 \(ms(totalMS))")
            }
            return rows
        }
    }
}
