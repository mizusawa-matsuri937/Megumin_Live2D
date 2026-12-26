import CoreGraphics
import Foundation

public enum PetConstants: Sendable {
    public static let bundleIdentifier = "com.megumin.desktop-pet"
    public static let defaultStudioPort = 8790
    public static let defaultTTSPort = 18761
    public static let defaultVideoASRPort = 18763
    public static let l3VideoAudioCaptionDefaultsKey = "megumin.pet.l3VideoAudioCaptionEnabled"
    public static let petWebClientId = "pet-main"
    public static let petNativeSSEClientId = "pet-main-native"
    public static let petNativeSSEClientKind = "studio"
    public static let alphaMaskCols = 96
    public static let alphaMaskRows = 144
    public static let alphaMaskByteLength = 1728
    public static let minPanelSize = CGSize(width: 220, height: 330)
    public static let maxPanelSize = CGSize(width: 840, height: 1260)
    public static let defaultPanelSize = CGSize(width: 420, height: 630)
    public static let minCharacterSize = CGSize(width: 160, height: 240)
    public static let defaultCharacterSize = CGSize(width: 420, height: 630)
    public static let maxCharacterSize = CGSize(width: 840, height: 1260)
    public static let minOverlayEnvelopeSize = CGSize(width: 364, height: 460)
    public static let dragThresholdPt: CGFloat = 4.0
    public static let watchFlashDurationMs: Int = 380
    public static let screenCaptureSettingsURLString = "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"
    public static let screenPermissionAlertMessage = "⚠️ 录屏权限未生效。请在系统设置中允许「惠惠桌宠」。如果已经允许，请完全退出桌宠后重新打开。"
    public static let strippedTTSEnvKeys: [String] = [
        "DEEPSEEK_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "LLM_API_KEY",
        "OPENAI_API_KEY",
        "LLM_ENV_FILE",
    ]
}

public struct PetRuntimeConfig: Sendable, Equatable {
    public let studioPort: Int
    public let ttsPort: Int
    public let videoASRPort: Int
    public let repoRoot: URL
    public let webClientId: String
    public let sseClientId: String
    public let sseClientKind: String
    public let allowMultipleInstances: Bool
    public let userDefaultsSuiteName: String?

    public init(
        studioPort: Int = PetConstants.defaultStudioPort,
        ttsPort: Int = PetConstants.defaultTTSPort,
        repoRoot: URL,
        webClientId: String = PetConstants.petWebClientId,
        sseClientId: String = PetConstants.petNativeSSEClientId,
        sseClientKind: String = PetConstants.petNativeSSEClientKind,
        allowMultipleInstances: Bool = false,
        userDefaultsSuiteName: String? = nil,
        videoASRPort: Int = PetConstants.defaultVideoASRPort
    ) {
        self.studioPort = studioPort
        self.ttsPort = ttsPort
        self.videoASRPort = videoASRPort
        self.repoRoot = repoRoot
        self.webClientId = webClientId
        self.sseClientId = sseClientId
        self.sseClientKind = sseClientKind
        self.allowMultipleInstances = allowMultipleInstances
        if let trimmed = Self.nonEmptyTrimmed(userDefaultsSuiteName) {
            self.userDefaultsSuiteName = trimmed
        } else if studioPort != PetConstants.defaultStudioPort {
            self.userDefaultsSuiteName = "com.megumin.desktop-pet.port.\(studioPort)"
        } else {
            self.userDefaultsSuiteName = nil
        }
    }

    public func makeUserDefaults() -> UserDefaults {
        if let suite = userDefaultsSuiteName, let isolated = UserDefaults(suiteName: suite) {
            return isolated
        }
        return .standard
    }

    public static func fromEnvironment(
        _ env: [String: String] = ProcessInfo.processInfo.environment,
        bundleURL: URL = Bundle.main.bundleURL
    ) -> PetRuntimeConfig {
        let studioPort = parsePort(env["MEGUMIN_STUDIO_PORT"], fallback: PetConstants.defaultStudioPort)
        let ttsPort = parsePort(env["MEGUMIN_TTS_PORT"], fallback: PetConstants.defaultTTSPort)
        let videoASRPort = parsePort(
            env["MEGUMIN_VIDEO_ASR_PORT"],
            fallback: parsePort(env["VIDEO_ASR_PORT"], fallback: PetConstants.defaultVideoASRPort)
        )
        let repoRoot = resolveRepoRoot(env: env, bundleURL: bundleURL)
        let allowMultiple = parseBool(env["MEGUMIN_ALLOW_MULTIPLE_INSTANCES"])

        let webClientId = nonEmptyTrimmed(env["MEGUMIN_PET_CLIENT_ID"]) ?? PetConstants.petWebClientId
        let sseClientId = nonEmptyTrimmed(env["MEGUMIN_PET_SSE_CLIENT_ID"]) ?? PetConstants.petNativeSSEClientId
        let sseClientKind = nonEmptyTrimmed(env["MEGUMIN_PET_SSE_CLIENT_KIND"]) ?? PetConstants.petNativeSSEClientKind
        let defaultsSuite = nonEmptyTrimmed(env["MEGUMIN_USER_DEFAULTS_SUITE"])

        return PetRuntimeConfig(
            studioPort: studioPort,
            ttsPort: ttsPort,
            repoRoot: repoRoot,
            webClientId: webClientId,
            sseClientId: sseClientId,
            sseClientKind: sseClientKind,
            allowMultipleInstances: allowMultiple,
            userDefaultsSuiteName: defaultsSuite,
            videoASRPort: videoASRPort
        )
    }

    public var studioBaseURL: URL {
        makeLoopbackURL(port: studioPort, path: "")
    }

    public var petPageURL: URL {
        makeLoopbackURL(
            port: studioPort,
            path: "/",
            queryItems: [
                URLQueryItem(name: "mode", value: "pet"),
                URLQueryItem(name: "client_id", value: webClientId),
            ]
        )
    }

    public var studioPageURL: URL {
        makeLoopbackURL(port: studioPort, path: "/")
    }

    public var ttsBaseURL: URL {
        makeLoopbackURL(port: ttsPort, path: "")
    }

    public var videoASRBaseURL: URL {
        makeLoopbackURL(port: videoASRPort, path: "")
    }

    public var sseStreamURL: URL {
        makeLoopbackURL(
            port: studioPort,
            path: "/api/events/stream",
            queryItems: [
                URLQueryItem(name: "client_id", value: sseClientId),
                URLQueryItem(name: "client_kind", value: sseClientKind),
            ]
        )
    }

    public func studioURL(path: String, queryItems: [URLQueryItem]? = nil) -> URL {
        let normalizedPath = path.hasPrefix("/") ? path : "/\(path)"
        return makeLoopbackURL(port: studioPort, path: normalizedPath, queryItems: queryItems)
    }

    public func ttsURL(path: String) -> URL {
        let normalizedPath = path.hasPrefix("/") ? path : "/\(path)"
        return makeLoopbackURL(port: ttsPort, path: normalizedPath)
    }

    private func makeLoopbackURL(port: Int, path: String, queryItems: [URLQueryItem]? = nil) -> URL {
        var components = URLComponents()
        components.scheme = "http"
        components.host = "127.0.0.1"
        components.port = port
        components.path = path
        if let queryItems, !queryItems.isEmpty {
            components.queryItems = queryItems
        }
        return components.url ?? URL(fileURLWithPath: "/")
    }

    private static func parsePort(_ raw: String?, fallback: Int) -> Int {
        guard let trimmed = nonEmptyTrimmed(raw),
              let value = Int(trimmed),
              (1...65535).contains(value) else {
            return fallback
        }
        return value
    }

    private static func parseBool(_ raw: String?) -> Bool {
        guard let trimmed = nonEmptyTrimmed(raw)?.lowercased() else { return false }
        return trimmed == "1" || trimmed == "true" || trimmed == "yes"
    }

    private static func nonEmptyTrimmed(_ raw: String?) -> String? {
        guard let raw else { return nil }
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : trimmed
    }

    private static func resolveRepoRoot(env: [String: String], bundleURL: URL) -> URL {
        if let explicit = nonEmptyTrimmed(env["MEGUMIN_REPO_ROOT"]) {
            let expanded = (explicit as NSString).expandingTildeInPath
            return URL(fileURLWithPath: expanded, isDirectory: true).standardizedFileURL
        }

        let fm = FileManager.default
        var seeds: [URL] = [bundleURL.standardizedFileURL]
        if let execURL = Bundle.main.executableURL?.standardizedFileURL {
            seeds.append(execURL.deletingLastPathComponent())
        }
        seeds.append(URL(fileURLWithPath: fm.currentDirectoryPath, isDirectory: true).standardizedFileURL)

        for seed in seeds {
            var cursor = seed.hasDirectoryPath ? seed : seed.deletingLastPathComponent()
            for _ in 0..<16 {
                let marker = cursor.appendingPathComponent("Megumin_Live2D_Studio/start.sh").path
                if fm.fileExists(atPath: marker) {
                    return cursor.standardizedFileURL
                }
                let parent = cursor.deletingLastPathComponent().standardizedFileURL
                if parent.path == cursor.path {
                    break
                }
                cursor = parent
            }
        }

        return URL(fileURLWithPath: fm.currentDirectoryPath, isDirectory: true).standardizedFileURL
    }
}

/// Sustained budget for L3 automatic image batches. The model may stay silent.
public enum L3ObservationBudget: Int, CaseIterable, Sendable {
    case economy = 2
    case standard = 3
    case responsive = 6

    static let defaultsKey = "megumin.pet.l3ObservationBudget"
}

public enum ScreenWatchMode: String, Codable, CaseIterable, Sendable {
    case L0
    case L1
    case L2
    case L3
    case L4

    public var displayName: String {
        switch self {
        case .L0: return "L0 · 闭眼（暂停看屏）"
        case .L1: return "L1 · 轻伴（仅文字感知）"
        case .L2: return "L2 · 日常混合（默认）"
        case .L3: return "L3 · 陪玩 / 评画（自适应）"
        case .L4: return "L4 · 超级模式（极速连拍）"
        }
    }

    public var shortDescription: String {
        switch self {
        case .L0: return "暂停看屏，仅手动贴图/框选截图"
        case .L1: return "仅本地文字感知，禁止自动传图"
        case .L2: return "条件自动升格看图，日常默认档"
        case .L3: return "随画面变化调整采样，惠惠自主决定何时开口"
        case .L4: return "完结驱动极速连拍看图，零冷却，Token 消耗极快"
        }
    }

    public var pollIntervalSeconds: TimeInterval? {
        switch self {
        case .L0: return nil
        case .L1: return 45
        case .L2: return 20
        case .L3: return 0.5 // Fastest local sample when the screen is changing.
        case .L4: return 1.5
        }
    }

    public var defaultCooldownSeconds: TimeInterval {
        switch self {
        case .L0: return .infinity
        case .L1: return 1020
        case .L2: return 600
        case .L3, .L4: return 0.0
        }
    }

    public var cooldownRangeSeconds: ClosedRange<TimeInterval>? {
        switch self {
        case .L0: return nil
        case .L1: return 900...1200
        case .L2: return 480...900
        case .L3, .L4: return 0...0
        }
    }

    public var allowsAutoVisualUpload: Bool {
        self == .L2 || self == .L3 || self == .L4
    }

    public var allowsOnDemandCapture: Bool {
        self != .L0
    }
}

public enum PetFocusMode: String, Codable, Sendable {
    case normal
    case silentBubble = "silent_bubble"
}

public enum VoicePolicy: String, Codable, Sendable {
    case auto
    case silentBubble = "silent_bubble"
    case allowVoice = "allow_voice"
}

public struct FullscreenVoicePolicy: Codable, Equatable, Sendable {
    public var video: String
    public var gameL2: String
    public var gameL3: String

    enum CodingKeys: String, CodingKey {
        case video
        case gameL2 = "game_l2"
        case gameL3 = "game_l3"
    }

    public init(
        video: String = VoicePolicy.silentBubble.rawValue,
        gameL2: String = VoicePolicy.silentBubble.rawValue,
        gameL3: String = VoicePolicy.allowVoice.rawValue
    ) {
        self.video = video
        self.gameL2 = gameL2
        self.gameL3 = gameL3
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.video = try c.decodeIfPresent(String.self, forKey: .video) ?? VoicePolicy.silentBubble.rawValue
        self.gameL2 = try c.decodeIfPresent(String.self, forKey: .gameL2) ?? VoicePolicy.silentBubble.rawValue
        self.gameL3 = try c.decodeIfPresent(String.self, forKey: .gameL3) ?? VoicePolicy.allowVoice.rawValue
    }
}

public enum ModelProfile: String, Codable, CaseIterable, Sendable {
    case deepseek
    case geminiFlash = "gemini_flash"
    case geminiHelium = "gemini_helium"
    case openAILuna = "openai_luna"
    case openAITerra = "openai_terra"
    case openAIChat = "openai_chat"

    public var displayName: String {
        switch self {
        case .deepseek: return "DeepSeek V4.1 Flash"
        case .geminiFlash: return "Gemini 3.8 Flash"
        case .geminiHelium: return "Gemini Helium"
        case .openAILuna: return "GPT-6 Luna"
        case .openAITerra: return "GPT-6.1 Terra"
        case .openAIChat: return "Chat Latest"
        }
    }

    public var shortLabel: String {
        switch self {
        case .deepseek: return "V4.1 Flash"
        case .geminiFlash: return "3.8 Flash"
        case .geminiHelium: return "Helium"
        case .openAILuna: return "Luna"
        case .openAITerra: return "Terra"
        case .openAIChat: return displayName
        }
    }
}

public struct CostumeSlots: Codable, Equatable, Sendable {
    public var headgear: String
    public var cape: String
    public var eyepatch: String

    public init(headgear: String = "none", cape: String = "off", eyepatch: String = "off") {
        self.headgear = headgear
        self.cape = cape
        self.eyepatch = eyepatch
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.headgear = try c.decodeIfPresent(String.self, forKey: .headgear) ?? "none"
        self.cape = try c.decodeIfPresent(String.self, forKey: .cape) ?? "off"
        self.eyepatch = try c.decodeIfPresent(String.self, forKey: .eyepatch) ?? "off"
    }

    /// Applies a single slot transition, enforcing `wizard_hat` <-> `beast_ears` mutual exclusion.
    public func applying(slot: String, target: String) -> CostumeSlots {
        var next = self
        switch slot {
        case "headgear":
            if target == "none" || target == "wizard_hat" || target == "beast_ears" {
                next.headgear = target
            }
        case "cape":
            if target == "off" || target == "on" {
                next.cape = target
            }
        case "eyepatch":
            if target == "off" || target == "on" {
                next.eyepatch = target
            }
        default:
            break
        }
        return next
    }
}

public struct CostumeState: Codable, Equatable, Sendable {
    public var outfit: String
    public var slots: CostumeSlots?
    public var vfxPreset: String?

    enum CodingKeys: String, CodingKey {
        case outfit
        case slots
        case vfxPreset = "vfx_preset"
    }

    public init(
        outfit: String = CostumeItem.defaultOutfit,
        slots: CostumeSlots? = nil,
        vfxPreset: String? = nil
    ) {
        self.outfit = outfit
        self.slots = slots
        self.vfxPreset = vfxPreset
    }
}

public struct CostumeItem: Sendable, Equatable {
    public let id: String
    public let name: String
    public let supportsSlots: Bool

    public init(id: String, name: String, supportsSlots: Bool = false) {
        self.id = id
        self.name = name
        self.supportsSlots = supportsSlots
    }

    public static let defaultOutfit = "school_outfit"

    public static let vfxPresets: [String] = [
        "crimson_magic_circle",
        "starry_smoke",
        "flame_burst",
        "petal_swirl",
        "none",
    ]

    public static let allEleven: [CostumeItem] = [
        CostumeItem(id: "standard", name: "红魔冒险者常服", supportsSlots: true),
        CostumeItem(id: "school_outfit", name: "红魔之里校服"),
        CostumeItem(id: "winter_outfit", name: "冬日白斗篷雪地靴装"),
        CostumeItem(id: "swimsuit", name: "夏日荷叶边泳装"),
        CostumeItem(id: "bath", name: "温泉浴巾装"),
        CostumeItem(id: "pajamas", name: "居家宽松睡衣"),
        CostumeItem(id: "cafe_worker", name: "咖啡厅侍者制服"),
        CostumeItem(id: "evening_dress", name: "星夜舞台晚礼服"),
        CostumeItem(id: "legendary_adventurer", name: "传说大魔法师盛装"),
        CostumeItem(id: "maid", name: "红魔哥特女仆装"),
        CostumeItem(id: "new_year_kimono", name: "新年振袖行灯袴和服"),
    ]
}

public typealias CostumeCatalog = CostumeItem

public struct AudioLeaseState: Codable, Equatable, Sendable {
    public var ownerClientId: String?
    public var ownerKind: String?
    public var leaseEpoch: Int?
    public var leaseExpiresAt: Double?

    enum CodingKeys: String, CodingKey {
        case ownerClientId = "owner_client_id"
        case ownerKind = "owner_kind"
        case leaseEpoch = "lease_epoch"
        case leaseExpiresAt = "lease_expires_at"
    }

    public init(
        ownerClientId: String? = nil,
        ownerKind: String? = nil,
        leaseEpoch: Int? = nil,
        leaseExpiresAt: Double? = nil
    ) {
        self.ownerClientId = ownerClientId
        self.ownerKind = ownerKind
        self.leaseEpoch = leaseEpoch
        self.leaseExpiresAt = leaseExpiresAt
    }
}

public enum EventKitAuthState: String, Codable, Sendable {
    case fullAccess = "full_access"
    case denied
    case notDetermined = "not_determined"
    case restricted
    case writeOnly = "write_only"
}

public struct EventKitStatus: Codable, Equatable, Sendable {
    public var connected: Bool?
    public var calendarAuth: String?
    public var remindersAuth: String?

    enum CodingKeys: String, CodingKey {
        case connected
        case calendarAuth = "calendar_auth"
        case remindersAuth = "reminders_auth"
    }

    public init(connected: Bool? = nil, calendarAuth: String? = nil, remindersAuth: String? = nil) {
        self.connected = connected
        self.calendarAuth = calendarAuth
        self.remindersAuth = remindersAuth
    }
}

public struct PendingL2Confirm: Codable, Equatable, Sendable {
    public var confirmId: String?
    public var toolName: String?
    public var titleZh: String?
    public var summaryZh: String?
    public var status: String?
    public var expiresAt: Double?

    enum CodingKeys: String, CodingKey {
        case confirmId = "confirm_id"
        case toolName = "tool_name"
        case titleZh = "title_zh"
        case summaryZh = "summary_zh"
        case status
        case expiresAt = "expires_at"
    }

    public init(
        confirmId: String? = nil,
        toolName: String? = nil,
        titleZh: String? = nil,
        summaryZh: String? = nil,
        status: String? = nil,
        expiresAt: Double? = nil
    ) {
        self.confirmId = confirmId
        self.toolName = toolName
        self.titleZh = titleZh
        self.summaryZh = summaryZh
        self.status = status
        self.expiresAt = expiresAt
    }
}

public struct SharedSyncState: Codable, Equatable, Sendable {
    public var costumeState: CostumeState?
    public var modelProfile: String?
    public var voiceLangMode: String?
    public var screenMode: String?
    public var globalMuted: Bool?
    public var petFocusMode: String?
    public var fullscreenVoicePolicy: FullscreenVoicePolicy?
    public var audioLease: AudioLeaseState?
    public var pendingL2Confirm: PendingL2Confirm?
    public var activeTimersCount: Int?
    public var eventkitStatus: EventKitStatus?
    public var ltmEpoch: Int?
    public var serverTs: Double?
    public var resyncRequired: Bool?

    enum CodingKeys: String, CodingKey {
        case costumeState = "costume_state"
        case modelProfile = "model_profile"
        case voiceLangMode = "voice_lang_mode"
        case screenMode = "screen_mode"
        case globalMuted = "global_muted"
        case petFocusMode = "pet_focus_mode"
        case fullscreenVoicePolicy = "fullscreen_voice_policy"
        case audioLease = "audio_lease"
        case pendingL2Confirm = "pending_l2_confirm"
        case activeTimersCount = "active_timers_count"
        case eventkitStatus = "eventkit_status"
        case ltmEpoch = "ltm_epoch"
        case serverTs = "server_ts"
        case resyncRequired = "resync_required"
    }

    public init(
        costumeState: CostumeState? = nil,
        modelProfile: String? = nil,
        voiceLangMode: String? = nil,
        screenMode: String? = nil,
        globalMuted: Bool? = nil,
        petFocusMode: String? = nil,
        fullscreenVoicePolicy: FullscreenVoicePolicy? = nil,
        audioLease: AudioLeaseState? = nil,
        pendingL2Confirm: PendingL2Confirm? = nil,
        activeTimersCount: Int? = nil,
        eventkitStatus: EventKitStatus? = nil,
        ltmEpoch: Int? = nil,
        serverTs: Double? = nil,
        resyncRequired: Bool? = nil
    ) {
        self.costumeState = costumeState
        self.modelProfile = modelProfile
        self.voiceLangMode = voiceLangMode
        self.screenMode = screenMode
        self.globalMuted = globalMuted
        self.petFocusMode = petFocusMode
        self.fullscreenVoicePolicy = fullscreenVoicePolicy
        self.audioLease = audioLease
        self.pendingL2Confirm = pendingL2Confirm
        self.activeTimersCount = activeTimersCount
        self.eventkitStatus = eventkitStatus
        self.ltmEpoch = ltmEpoch
        self.serverTs = serverTs
        self.resyncRequired = resyncRequired
    }
}

public struct BackendHealthStatus: Equatable, Sendable {
    public enum ServiceOwnership: Equatable, Sendable {
        case unknown
        case offline
        case externalPreExisting
        case spawnedByPet(pid: Int32)

        public var isOnline: Bool {
            switch self {
            case .externalPreExisting, .spawnedByPet:
                return true
            case .unknown, .offline:
                return false
            }
        }
    }

    public var studio: ServiceOwnership
    public var tts: ServiceOwnership
    public var qwenLoaded: Bool
    public var qwenModel: String?

    public init(
        studio: ServiceOwnership = .unknown,
        tts: ServiceOwnership = .unknown,
        qwenLoaded: Bool = false,
        qwenModel: String? = nil
    ) {
        self.studio = studio
        self.tts = tts
        self.qwenLoaded = qwenLoaded
        self.qwenModel = qwenModel
    }
}

public typealias ServiceOwnership = BackendHealthStatus.ServiceOwnership

public enum ScreenAppCategory: String, Codable, CaseIterable, Sendable {
    case ide
    case terminal
    case browser
    case office
    case drawing
    case imageViewer = "image_viewer"
    case game
    case video
    case chat
    case social
    case shopping
    case other

    public var isVisualDominant: Bool {
        switch self {
        case .drawing, .imageViewer, .game, .video:
            return true
        default:
            return false
        }
    }

    public var isWorkCategory: Bool {
        switch self {
        case .ide, .terminal, .office:
            return true
        default:
            return false
        }
    }

    public var isLeisureCategory: Bool {
        switch self {
        case .game, .video, .shopping, .social:
            return true
        default:
            return false
        }
    }
}

public enum ProactiveEventType: String, Codable, CaseIterable, Sendable {
    case sceneSwitch = "scene_switch"
    case longFocusOrStuck = "long_focus_or_stuck"
    case lateNight = "late_night"
    case welcomeBack = "welcome_back"
    case visualChange = "visual_change"
}

public enum SSEEventType: String, Codable, CaseIterable, Sendable {
    case snapshot
    case costumeChanged = "costume_changed"
    case settingsChanged = "settings_changed"
    case audioLeaseChanged = "audio_lease_changed"
    case turnStarted = "turn_started"
    case turnTransition = "turn_transition"
    case turnToolStatus = "turn_tool_status"
    case turnSegment = "turn_segment"
    case turnDone = "turn_done"
    case turnInterrupted = "turn_interrupted"
    case l2ConfirmRequired = "l2_confirm_required"
    case l2ConfirmResolved = "l2_confirm_resolved"
    case timerUpdated = "timer_updated"
    case timerFired = "timer_fired"
    case proactiveUtterance = "proactive_utterance"
    case screenCaptureRequested = "screen_capture_requested"
    case eventkitActionRequested = "eventkit_action_requested"
    case memoryUpdated = "memory_updated"
}

public struct SSEEnvelope: Sendable, Equatable {
    public let seq: Int?
    public let eventType: String
    public let ts: Double?
    public let originClientId: String?
    public let payloadData: Data
    public let rawData: Data

    public init(
        seq: Int?,
        eventType: String,
        ts: Double?,
        originClientId: String?,
        payloadData: Data,
        rawData: Data
    ) {
        self.seq = seq
        self.eventType = eventType
        self.ts = ts
        self.originClientId = originClientId
        self.payloadData = payloadData
        self.rawData = rawData
    }

    public var typedEvent: SSEEventType? {
        SSEEventType(rawValue: eventType)
    }

    public func decodePayload<T: Decodable>(_ type: T.Type) -> T? {
        try? JSONDecoder().decode(T.self, from: payloadData)
    }

    /// Parses an SSE `data:` frame emitted by `realtime_hub.py`, which writes both flattened
    /// payload keys and a nested `payload` object alongside `seq`, `type`, `ts`, `origin_client_id`.
    public static func parse(eventName: String? = nil, eventId: String? = nil, data: Data) -> SSEEnvelope? {
        guard let obj = try? JSONSerialization.jsonObject(with: data, options: []) as? [String: Any] else {
            return nil
        }
        let seqFromBody = (obj["seq"] as? NSNumber)?.intValue
        let seq = seqFromBody ?? eventId.flatMap { Int($0.trimmingCharacters(in: .whitespaces)) }
        let typeFromBody = obj["type"] as? String
        guard let eventType = (typeFromBody?.isEmpty == false ? typeFromBody : eventName),
              !eventType.isEmpty else {
            return nil
        }
        let ts = (obj["ts"] as? NSNumber)?.doubleValue
        let originClientId = obj["origin_client_id"] as? String

        let payloadData: Data
        if let nested = obj["payload"] {
            if var nestedDict = nested as? [String: Any] {
                if nestedDict["resync_required"] == nil, let topResync = obj["resync_required"] as? Bool {
                    nestedDict["resync_required"] = topResync
                }
                payloadData = (try? JSONSerialization.data(withJSONObject: nestedDict, options: [])) ?? data
            } else if JSONSerialization.isValidJSONObject(nested) {
                payloadData = (try? JSONSerialization.data(withJSONObject: nested, options: [])) ?? data
            } else {
                payloadData = data
            }
        } else {
            payloadData = data
        }

        return SSEEnvelope(
            seq: seq,
            eventType: eventType,
            ts: ts,
            originClientId: originClientId,
            payloadData: payloadData,
            rawData: data
        )
    }
}

public struct ScreenCaptureRequestedPayload: Codable, Equatable, Sendable {
    public let requestId: String
    public let reason: String?
    public let screenMode: String?
    public let question: String?
    public let timeoutMs: Int?
    public let maxLongEdge: Int?

    enum CodingKeys: String, CodingKey {
        case requestId = "request_id"
        case reason
        case screenMode = "screen_mode"
        case question
        case timeoutMs = "timeout_ms"
        case maxLongEdge = "max_long_edge"
    }

    public init(
        requestId: String,
        reason: String? = nil,
        screenMode: String? = nil,
        question: String? = nil,
        timeoutMs: Int? = nil,
        maxLongEdge: Int? = nil
    ) {
        self.requestId = requestId
        self.reason = reason
        self.screenMode = screenMode
        self.question = question
        self.timeoutMs = timeoutMs
        self.maxLongEdge = maxLongEdge
    }
}

public struct EventKitActionRequestedPayload: Codable, Equatable, Sendable {
    public let bridgeReqId: String
    public let target: String
    public let op: String
    public let title: String?
    public let startIso: String?
    public let endIso: String?
    public let dueIso: String?
    public let notes: String?
    public let eventkitUid: String?

    enum CodingKeys: String, CodingKey {
        case bridgeReqId = "bridge_req_id"
        case target
        case op
        case title
        case startIso = "start_iso"
        case endIso = "end_iso"
        case dueIso = "due_iso"
        case notes
        case eventkitUid = "eventkit_uid"
    }

    public init(
        bridgeReqId: String,
        target: String,
        op: String,
        title: String? = nil,
        startIso: String? = nil,
        endIso: String? = nil,
        dueIso: String? = nil,
        notes: String? = nil,
        eventkitUid: String? = nil
    ) {
        self.bridgeReqId = bridgeReqId
        self.target = target
        self.op = op
        self.title = title
        self.startIso = startIso
        self.endIso = endIso
        self.dueIso = dueIso
        self.notes = notes
        self.eventkitUid = eventkitUid
    }
}

public struct ProactiveUtterancePayload: Codable, Equatable, Sendable {
    public let phase: String?
    public let utteranceId: String?
    public let source: String?
    public let eventType: String?
    public let timerId: String?
    public let shouldSpeak: Bool?
    public let audioTargetClientId: String?
    public let leaseEpoch: Int?
    public let expiresAt: Double?
    public let observationID: String?

    enum CodingKeys: String, CodingKey {
        case phase
        case utteranceId = "utterance_id"
        case source
        case eventType = "event_type"
        case timerId = "timer_id"
        case shouldSpeak = "should_speak"
        case audioTargetClientId = "audio_target_client_id"
        case leaseEpoch = "lease_epoch"
        case expiresAt = "expires_at"
        case observationID = "observation_id"
    }

    public init(
        phase: String? = nil,
        utteranceId: String? = nil,
        source: String? = nil,
        eventType: String? = nil,
        timerId: String? = nil,
        shouldSpeak: Bool? = nil,
        audioTargetClientId: String? = nil,
        leaseEpoch: Int? = nil,
        expiresAt: Double? = nil,
        observationID: String? = nil
    ) {
        self.phase = phase
        self.utteranceId = utteranceId
        self.source = source
        self.eventType = eventType
        self.timerId = timerId
        self.shouldSpeak = shouldSpeak
        self.audioTargetClientId = audioTargetClientId
        self.leaseEpoch = leaseEpoch
        self.expiresAt = expiresAt
        self.observationID = observationID
    }
}

public struct TimerFiredPayload: Codable, Equatable, Sendable {
    public let timerId: String?
    public let kind: String?
    public let title: String?
    public let pomodoroPhase: String?
    public let firedAt: Double?
    public let deferredVoice: Bool?

    enum CodingKeys: String, CodingKey {
        case timerId = "timer_id"
        case kind
        case title
        case pomodoroPhase = "pomodoro_phase"
        case firedAt = "fired_at"
        case deferredVoice = "deferred_voice"
    }

    public init(
        timerId: String? = nil,
        kind: String? = nil,
        title: String? = nil,
        pomodoroPhase: String? = nil,
        firedAt: Double? = nil,
        deferredVoice: Bool? = nil
    ) {
        self.timerId = timerId
        self.kind = kind
        self.title = title
        self.pomodoroPhase = pomodoroPhase
        self.firedAt = firedAt
        self.deferredVoice = deferredVoice
    }
}

public struct AudioLeaseChangedPayload: Codable, Equatable, Sendable {
    public let audioLease: AudioLeaseState?
    public let reason: String?
    public let previousOwnerClientId: String?

    enum CodingKeys: String, CodingKey {
        case audioLease = "audio_lease"
        case reason
        case previousOwnerClientId = "previous_owner_client_id"
    }

    public init(
        audioLease: AudioLeaseState? = nil,
        reason: String? = nil,
        previousOwnerClientId: String? = nil
    ) {
        self.audioLease = audioLease
        self.reason = reason
        self.previousOwnerClientId = previousOwnerClientId
    }
}

public struct NormalizedUIRect: Codable, Equatable, Sendable {
    public let id: String
    public let x: Double
    public let y: Double
    public let w: Double
    public let h: Double

    public init(id: String, x: Double, y: Double, w: Double, h: Double) {
        self.id = id
        self.x = x
        self.y = y
        self.w = w
        self.h = h
    }

    public var cgRect: CGRect {
        CGRect(x: x, y: y, width: w, height: h)
    }
}

public struct NormalizedStageRect: Codable, Equatable, Sendable {
    public let x: Double
    public let y: Double
    public let w: Double
    public let h: Double

    public static let fullViewport = NormalizedStageRect(x: 0.0, y: 0.0, w: 1.0, h: 1.0)

    public init(x: Double, y: Double, w: Double, h: Double) {
        self.x = x
        self.y = y
        self.w = w
        self.h = h
    }

    public var isValid: Bool {
        x.isFinite && y.isFinite && w.isFinite && h.isFinite && w > 0.0 && h > 0.0
    }
}

public struct NormalizedCharacterBounds: Codable, Equatable, Sendable {
    public let minX: Double
    public let minY: Double
    public let maxX: Double
    public let maxY: Double

    /// Default full-body standing bounds inside the 2:3 stage (`maxY = 0.95` reflects the 5% bottom margin).
    public static let defaultFullBody = NormalizedCharacterBounds(
        minX: 0.22,
        minY: 0.06,
        maxX: 0.78,
        maxY: 0.95
    )

    public init(minX: Double, minY: Double, maxX: Double, maxY: Double) {
        self.minX = minX
        self.minY = minY
        self.maxX = maxX
        self.maxY = maxY
    }

    public var isValid: Bool {
        minX.isFinite && minY.isFinite && maxX.isFinite && maxY.isFinite && maxX > minX && maxY > minY
    }

    public var sanitized: NormalizedCharacterBounds {
        guard isValid else { return .defaultFullBody }
        let clampedMinX = min(max(minX, 0.0), 0.95)
        let clampedMinY = min(max(minY, 0.0), 0.95)
        let clampedMaxX = min(max(maxX, clampedMinX + 0.05), 1.0)
        let clampedMaxY = min(max(maxY, clampedMinY + 0.05), 1.0)
        return NormalizedCharacterBounds(
            minX: clampedMinX,
            minY: clampedMinY,
            maxX: clampedMaxX,
            maxY: clampedMaxY
        )
    }
}

public enum BubblePlacementMode: String, Codable, Equatable, Sendable {
    case aboveHat = "above"
    case sideLeft = "side_left"
    case sideRight = "side_right"
}

public struct PetViewportLayout: Equatable, Sendable {
    public let panelFrame: CGRect
    public let characterSize: CGSize
    /// Stage frame in AppKit panel-local bottom-left coordinates (`pt`).
    public let stageFrameInPanel: CGRect
    /// Normalized top-left `[0, 1]^2` stage rect matching Web viewport coordinates.
    public let normalizedStageRect: NormalizedStageRect
    public let characterBounds: NormalizedCharacterBounds
    public let safeBottomInsetPt: CGFloat
    public let bubblePlacement: BubblePlacementMode
    public let preferLeftOnFlip: Bool
    /// Screen-clamped horizontal alignment center (`--pet-char-center-x`) in panel-local coordinates (`pt`).
    public let uiCenterX: CGFloat

    public init(
        panelFrame: CGRect,
        characterSize: CGSize,
        stageFrameInPanel: CGRect,
        normalizedStageRect: NormalizedStageRect,
        characterBounds: NormalizedCharacterBounds = .defaultFullBody,
        safeBottomInsetPt: CGFloat,
        bubblePlacement: BubblePlacementMode,
        preferLeftOnFlip: Bool = true,
        uiCenterX: CGFloat? = nil
    ) {
        self.panelFrame = panelFrame
        self.characterSize = characterSize
        self.stageFrameInPanel = stageFrameInPanel
        self.normalizedStageRect = normalizedStageRect
        self.characterBounds = characterBounds
        self.safeBottomInsetPt = safeBottomInsetPt
        self.bubblePlacement = bubblePlacement
        self.preferLeftOnFlip = preferLeftOnFlip
        self.uiCenterX = uiCenterX ?? stageFrameInPanel.midX
    }

    public var stageLeft: CGFloat {
        stageFrameInPanel.minX
    }

    public var stageBottom: CGFloat {
        stageFrameInPanel.minY
    }

    public var charCenterX: CGFloat {
        uiCenterX
    }

    public var hatTopFromBottom: CGFloat {
        let bounds = characterBounds.sanitized
        return stageFrameInPanel.minY + stageFrameInPanel.height * CGFloat(1.0 - bounds.minY)
    }

    public var hatTopPx: CGFloat {
        max(0.0, panelFrame.height - hatTopFromBottom)
    }

    /// Character sub-stage rect in AppKit global screen coordinates (`pt`).
    public var characterStageScreenFrame: CGRect {
        CGRect(
            x: panelFrame.minX + stageFrameInPanel.minX,
            y: panelFrame.minY + stageFrameInPanel.minY,
            width: stageFrameInPanel.width,
            height: stageFrameInPanel.height
        )
    }

    /// Character visible bounding rect in AppKit global screen coordinates (`pt`),
    /// compensating for canvas bottom foot margin (`1 - maxY`) and side margins.
    public var characterScreenRect: CGRect {
        let bounds = characterBounds.sanitized
        let localMinX = stageFrameInPanel.minX + stageFrameInPanel.width * CGFloat(bounds.minX)
        let localMaxX = stageFrameInPanel.minX + stageFrameInPanel.width * CGFloat(bounds.maxX)
        let localMinY = stageFrameInPanel.minY + stageFrameInPanel.height * CGFloat(1.0 - bounds.maxY)
        let localMaxY = stageFrameInPanel.minY + stageFrameInPanel.height * CGFloat(1.0 - bounds.minY)
        return CGRect(
            x: panelFrame.minX + localMinX,
            y: panelFrame.minY + localMinY,
            width: max(1.0, localMaxX - localMinX),
            height: max(1.0, localMaxY - localMinY)
        )
    }

    /// True foot center anchor `(stageScreenMidX, characterScreenRect.minY)` in AppKit screen coordinates.
    public var characterFootAnchor: CGPoint {
        CGPoint(x: characterStageScreenFrame.midX, y: characterScreenRect.minY)
    }

    public func toEventDetail() -> [String: Any] {
        [
            "type": "viewportLayoutChanged",
            "panelWidth": Double(panelFrame.width),
            "panelHeight": Double(panelFrame.height),
            "charWidth": Double(characterSize.width),
            "charHeight": Double(characterSize.height),
            "stageLeft": Double(stageLeft),
            "stageBottom": Double(stageBottom),
            "safeBottom": Double(safeBottomInsetPt),
            "charCenterX": Double(charCenterX),
            "hatTopFromBottom": Double(hatTopFromBottom),
            "hatTopPx": Double(hatTopPx),
            "bubblePlacement": bubblePlacement.rawValue,
            "preferLeftOnFlip": preferLeftOnFlip,
        ]
    }
}

public struct AlphaMaskSnapshot: Equatable, Sendable {
    public let cols: Int
    public let rows: Int
    public let bytes: [UInt8]
    public let hash: UInt32
    public let nonZeroCount: Int
    public let hitRatio: Double
    public let uiRects: [NormalizedUIRect]
    public let fallbackUsed: Bool
    public let stageRect: NormalizedStageRect
    public let characterBounds: NormalizedCharacterBounds

    public init(
        cols: Int,
        rows: Int,
        bytes: [UInt8],
        hash: UInt32,
        nonZeroCount: Int,
        hitRatio: Double,
        uiRects: [NormalizedUIRect],
        fallbackUsed: Bool,
        stageRect: NormalizedStageRect = .fullViewport,
        characterBounds: NormalizedCharacterBounds = .defaultFullBody
    ) {
        self.cols = cols
        self.rows = rows
        self.bytes = bytes
        self.hash = hash
        self.nonZeroCount = nonZeroCount
        self.hitRatio = hitRatio
        self.uiRects = uiRects
        self.fallbackUsed = fallbackUsed
        self.stageRect = stageRect
        self.characterBounds = characterBounds
    }
}

public enum PetMenuAction: Sendable, Equatable {
    case setCostume(outfit: String)
    case setCostumeSlot(slot: String, target: String)
    case toggleFocusMute
    case setScreenMode(ScreenWatchMode)
    case setL3Budget(L3ObservationBudget)
    case setL3VideoAudioCaption(Bool)
    case authorizeBrowserAudio
    case setFullscreenPolicy(video: String?, gameL2: String?, gameL3: String?)
    case openScreenCaptureSettings
    case setModelProfile(ModelProfile)
    case toggleAlwaysOnTop
    case toggleResizeMode
    case resetDefaultSize
    case resetPositionAndSize
    case requestRegionCapture
    case openFullStudio(inWindow: Bool)
    case toggleLaunchAtLogin
    case quit
}

public struct PetBusyState: Equatable, Sendable {
    public static let maxSpeakingDurationSeconds: TimeInterval = 45.0

    public var isStreamingTurn: Bool
    public var isSpeaking: Bool
    public var hasPendingL2Confirm: Bool
    public var isUserTyping: Bool
    public var lastInteractionEndedAt: Date?
    public var speakingStartedAt: Date?

    public init(
        isStreamingTurn: Bool = false,
        isSpeaking: Bool = false,
        hasPendingL2Confirm: Bool = false,
        isUserTyping: Bool = false,
        lastInteractionEndedAt: Date? = nil,
        speakingStartedAt: Date? = nil
    ) {
        self.isStreamingTurn = isStreamingTurn
        self.isSpeaking = isSpeaking
        self.hasPendingL2Confirm = hasPendingL2Confirm
        self.isUserTyping = isUserTyping
        self.lastInteractionEndedAt = lastInteractionEndedAt
        self.speakingStartedAt = speakingStartedAt
    }

    public func isSpeakingEffectively(
        now: Date = Date(),
        maxSpeakingSeconds: TimeInterval = PetBusyState.maxSpeakingDurationSeconds
    ) -> Bool {
        guard isSpeaking else { return false }
        if maxSpeakingSeconds > 0, let started = speakingStartedAt {
            return now.timeIntervalSince(started) < maxSpeakingSeconds
        }
        return true
    }

    public func isBusy(
        now: Date = Date(),
        quietSeconds: TimeInterval = 12.0,
        maxSpeakingSeconds: TimeInterval = PetBusyState.maxSpeakingDurationSeconds
    ) -> Bool {
        if isStreamingTurn
            || isSpeakingEffectively(now: now, maxSpeakingSeconds: maxSpeakingSeconds)
            || hasPendingL2Confirm
            || isUserTyping
        {
            return true
        }
        if quietSeconds > 0, let ended = lastInteractionEndedAt {
            return now.timeIntervalSince(ended) < quietSeconds
        }
        return false
    }
}

public struct EventKitRecord: Codable, Equatable, Sendable {
    public let eventkitUid: String
    public let title: String
    public let startIso: String?
    public let endIso: String?
    public let dueIso: String?
    public let notes: String?
    public let completed: Bool

    enum CodingKeys: String, CodingKey {
        case eventkitUid = "eventkit_uid"
        case title
        case startIso = "start_iso"
        case endIso = "end_iso"
        case dueIso = "due_iso"
        case notes
        case completed
    }

    public init(
        eventkitUid: String,
        title: String,
        startIso: String? = nil,
        endIso: String? = nil,
        dueIso: String? = nil,
        notes: String? = nil,
        completed: Bool = false
    ) {
        self.eventkitUid = eventkitUid
        self.title = title
        self.startIso = startIso
        self.endIso = endIso
        self.dueIso = dueIso
        self.notes = notes
        self.completed = completed
    }
}

public struct EventKitCallbackPayload: Codable, Equatable, Sendable {
    public let bridgeReqId: String
    public let ok: Bool
    public let eventkitUid: String
    public let item: EventKitRecord?
    public let error: String

    enum CodingKeys: String, CodingKey {
        case bridgeReqId = "bridge_req_id"
        case ok
        case eventkitUid = "eventkit_uid"
        case item
        case error
    }

    public init(
        bridgeReqId: String,
        ok: Bool,
        eventkitUid: String = "",
        item: EventKitRecord? = nil,
        error: String = ""
    ) {
        self.bridgeReqId = bridgeReqId
        self.ok = ok
        self.eventkitUid = eventkitUid
        self.item = item
        self.error = error
    }
}

public struct HabitHintItem: Codable, Equatable, Sendable {
    public let topicSlug: String
    public let displayLabel: String
    public let valueText: String
    public let confidence: Double

    enum CodingKeys: String, CodingKey {
        case topicSlug = "topic_slug"
        case displayLabel = "display_label"
        case valueText = "value_text"
        case confidence
    }

    public init(topicSlug: String, displayLabel: String, valueText: String, confidence: Double) {
        self.topicSlug = topicSlug
        self.displayLabel = displayLabel
        self.valueText = valueText
        self.confidence = confidence
    }
}

public struct FrontmostAppInfo: Codable, Equatable, Sendable {
    public let bundleId: String
    public let appName: String
    public let windowTitle: String
    public let category: String
    public let isFullscreen: Bool
    public private(set) var localProcessID: Int32? = nil
    public private(set) var localWindowID: UInt32? = nil
    public private(set) var localDisplayID: UInt32? = nil

    enum CodingKeys: String, CodingKey {
        case bundleId = "bundle_id"
        case appName = "app_name"
        case windowTitle = "window_title"
        case category
        case isFullscreen = "is_fullscreen"
    }

    public init(
        bundleId: String,
        appName: String,
        windowTitle: String,
        category: String,
        isFullscreen: Bool,
        localProcessID: Int32? = nil,
        localWindowID: UInt32? = nil,
        localDisplayID: UInt32? = nil
    ) {
        self.bundleId = bundleId
        self.appName = appName
        self.windowTitle = windowTitle
        self.category = category
        self.isFullscreen = isFullscreen
        self.localProcessID = localProcessID
        self.localWindowID = localWindowID
        self.localDisplayID = localDisplayID
    }
}

public struct ScreenCaptureDiagnosticSnapshot: Codable, Equatable, Sendable {
    public let captureDegraded: Bool
    public let permissionDenied: Bool

    enum CodingKeys: String, CodingKey {
        case captureDegraded = "capture_degraded"
        case permissionDenied = "permission_denied"
    }

    public init(captureDegraded: Bool, permissionDenied: Bool) {
        self.captureDegraded = captureDegraded
        self.permissionDenied = permissionDenied
    }
}

public struct ScreenPerceptionPayload: Codable, Equatable, Sendable {
    public let clientId: String
    public let capturedAt: Double
    public let screenMode: String
    public let frontmostApp: FrontmostAppInfo
    public let frameDiffScore: Double
    public let ocrText: String
    public let ocrCharCount: Int
    public let ocrCharDensity: Double
    public let captureDegraded: Bool
    public let permissionDenied: Bool

    enum CodingKeys: String, CodingKey {
        case clientId = "client_id"
        case capturedAt = "captured_at"
        case screenMode = "screen_mode"
        case frontmostApp = "frontmost_app"
        case frameDiffScore = "frame_diff_score"
        case ocrText = "ocr_text"
        case ocrCharCount = "ocr_char_count"
        case ocrCharDensity = "ocr_char_density"
        case captureDegraded = "capture_degraded"
        case permissionDenied = "permission_denied"
    }

    public init(
        clientId: String,
        capturedAt: Double,
        screenMode: String,
        frontmostApp: FrontmostAppInfo,
        frameDiffScore: Double,
        ocrText: String,
        ocrCharCount: Int,
        ocrCharDensity: Double,
        captureDegraded: Bool = false,
        permissionDenied: Bool = false
    ) {
        self.clientId = clientId
        self.capturedAt = capturedAt
        self.screenMode = screenMode
        self.frontmostApp = frontmostApp
        self.frameDiffScore = frameDiffScore
        self.ocrText = ocrText
        self.ocrCharCount = ocrCharCount
        self.ocrCharDensity = ocrCharDensity
        self.captureDegraded = captureDegraded
        self.permissionDenied = permissionDenied
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.clientId = try c.decode(String.self, forKey: .clientId)
        self.capturedAt = try c.decode(Double.self, forKey: .capturedAt)
        self.screenMode = try c.decode(String.self, forKey: .screenMode)
        self.frontmostApp = try c.decode(FrontmostAppInfo.self, forKey: .frontmostApp)
        self.frameDiffScore = try c.decode(Double.self, forKey: .frameDiffScore)
        self.ocrText = try c.decode(String.self, forKey: .ocrText)
        self.ocrCharCount = try c.decode(Int.self, forKey: .ocrCharCount)
        self.ocrCharDensity = try c.decode(Double.self, forKey: .ocrCharDensity)
        self.captureDegraded = try c.decodeIfPresent(Bool.self, forKey: .captureDegraded) ?? false
        self.permissionDenied = try c.decodeIfPresent(Bool.self, forKey: .permissionDenied) ?? false
    }
}

public struct InlinePriorScreenFrame: Codable, Equatable, Sendable {
    public let secondsAgo: Double
    public let dataB64: String

    enum CodingKeys: String, CodingKey {
        case secondsAgo = "seconds_ago"
        case dataB64 = "data_b64"
    }

    public init(secondsAgo: Double, dataB64: String) {
        self.secondsAgo = secondsAgo
        self.dataB64 = dataB64
    }
}

public struct InlineScreenFramePayload: Codable, Equatable, Sendable {
    public let clientId: String
    public let source: String
    public let mimeType: String
    public let dataB64: String
    public let width: Int
    public let height: Int
    public let precedingFrames: [InlinePriorScreenFrame]?

    enum CodingKeys: String, CodingKey {
        case clientId = "client_id"
        case source
        case mimeType = "mime_type"
        case dataB64 = "data_b64"
        case width
        case height
        case precedingFrames = "preceding_frames"
    }

    public init(
        clientId: String,
        source: String = "screen_auto",
        mimeType: String = "image/jpeg",
        dataB64: String,
        width: Int,
        height: Int,
        precedingFrames: [InlinePriorScreenFrame]? = nil
    ) {
        self.clientId = clientId
        self.source = source
        self.mimeType = mimeType
        self.dataB64 = dataB64
        self.width = width
        self.height = height
        self.precedingFrames = precedingFrames
    }
}

public struct AudioCaptionEntry: Codable, Sendable, Equatable {
    public let secondsAgo: Double
    public let text: String

    enum CodingKeys: String, CodingKey {
        case secondsAgo = "seconds_ago"
        case text
    }

    public init(secondsAgo: Double, text: String) {
        self.secondsAgo = secondsAgo
        self.text = text
    }
}

public struct ProactiveTriggerPayload: Codable, Equatable, Sendable {
    public let clientId: String
    public let capturedAt: Double?
    public let eventType: String
    public let screenMode: String
    public let eventContext: String
    public let attachmentId: String?
    public let isFullscreen: Bool
    public let voiceOverride: String
    public let frontmostCategory: String
    public let appName: String?
    public let bundleId: String?
    public let windowTitle: String?
    public let reuseLastVision: Bool?
    public let frameDiffScore: Double?
    public let modelProfile: String?
    public let inlineFrame: InlineScreenFramePayload?
    public let ocrText: String?
    public let ocrCharCount: Int?
    public let ocrCharDensity: Double?
    public let audioCaptions: [AudioCaptionEntry]?
    public let observationID: String?
    public let audioScope: String?
    public let captionVersion: UInt64?
    public let permissionDenied: Bool?
    public let captureDegraded: Bool?

    enum CodingKeys: String, CodingKey {
        case clientId = "client_id"
        case capturedAt = "captured_at"
        case eventType = "event_type"
        case screenMode = "screen_mode"
        case eventContext = "event_context"
        case attachmentId = "attachment_id"
        case isFullscreen = "is_fullscreen"
        case voiceOverride = "voice_override"
        case frontmostCategory = "frontmost_category"
        case appName = "app_name"
        case bundleId = "bundle_id"
        case windowTitle = "window_title"
        case reuseLastVision = "reuse_last_vision"
        case frameDiffScore = "frame_diff_score"
        case modelProfile = "model_profile"
        case inlineFrame = "inline_frame"
        case ocrText = "ocr_text"
        case ocrCharCount = "ocr_char_count"
        case ocrCharDensity = "ocr_char_density"
        case audioCaptions = "audio_captions"
        case observationID = "observation_id"
        case audioScope = "audio_scope"
        case captionVersion = "caption_version"
        case permissionDenied = "permission_denied"
        case captureDegraded = "capture_degraded"
    }

    public init(
        clientId: String,
        capturedAt: Double? = nil,
        eventType: String,
        screenMode: String,
        eventContext: String,
        attachmentId: String? = nil,
        isFullscreen: Bool,
        voiceOverride: String,
        frontmostCategory: String,
        appName: String? = nil,
        bundleId: String? = nil,
        windowTitle: String? = nil,
        reuseLastVision: Bool? = nil,
        frameDiffScore: Double? = nil,
        modelProfile: String? = nil,
        inlineFrame: InlineScreenFramePayload? = nil,
        ocrText: String? = nil,
        ocrCharCount: Int? = nil,
        ocrCharDensity: Double? = nil,
        audioCaptions: [AudioCaptionEntry]? = nil,
        observationID: String? = nil,
        audioScope: String? = nil,
        captionVersion: UInt64? = nil,
        permissionDenied: Bool? = nil,
        captureDegraded: Bool? = nil
    ) {
        self.clientId = clientId
        self.capturedAt = capturedAt
        self.eventType = eventType
        self.screenMode = screenMode
        self.eventContext = eventContext
        self.attachmentId = attachmentId
        self.isFullscreen = isFullscreen
        self.voiceOverride = voiceOverride
        self.frontmostCategory = frontmostCategory
        self.appName = appName
        self.bundleId = bundleId
        self.windowTitle = windowTitle
        self.reuseLastVision = reuseLastVision
        self.frameDiffScore = frameDiffScore
        self.modelProfile = modelProfile
        self.inlineFrame = inlineFrame
        self.ocrText = ocrText
        self.ocrCharCount = ocrCharCount
        self.ocrCharDensity = ocrCharDensity
        self.audioCaptions = audioCaptions
        self.observationID = observationID
        self.audioScope = audioScope
        self.captionVersion = captionVersion
        self.permissionDenied = permissionDenied
        self.captureDegraded = captureDegraded
    }
}

public enum PetHTTPError: Error, Sendable, Equatable {
    case invalidResponse
    case invalidJSONBody
}

public enum PetLoopbackHTTP: Sendable {
    public static func makeSession(timeout: TimeInterval = 10.0) -> URLSession {
        let cfg = URLSessionConfiguration.ephemeral
        cfg.connectionProxyDictionary = [:]
        cfg.waitsForConnectivity = false
        cfg.httpShouldUsePipelining = false
        cfg.requestCachePolicy = .reloadIgnoringLocalCacheData
        cfg.timeoutIntervalForRequest = timeout
        return URLSession(configuration: cfg)
    }

    public static func get(
        session: URLSession,
        url: URL,
        timeout: TimeInterval = 10.0
    ) async throws -> (Int, Data) {
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        request.httpMethod = "GET"
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw PetHTTPError.invalidResponse
        }
        return (http.statusCode, data)
    }

    public static func postJSONData(
        session: URLSession,
        url: URL,
        bodyData: Data,
        timeout: TimeInterval = 10.0
    ) async throws -> (Int, Data) {
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        request.httpMethod = "POST"
        request.setValue("application/json; charset=utf-8", forHTTPHeaderField: "Content-Type")
        request.httpBody = bodyData
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw PetHTTPError.invalidResponse
        }
        return (http.statusCode, data)
    }

    public static func postJSON<T: Encodable>(
        session: URLSession,
        url: URL,
        body: T,
        timeout: TimeInterval = 10.0
    ) async throws -> (Int, Data) {
        let data = try JSONEncoder().encode(body)
        return try await postJSONData(session: session, url: url, bodyData: data, timeout: timeout)
    }

    public static func postJSONDict(
        session: URLSession,
        url: URL,
        body: sending [String: Any],
        timeout: TimeInterval = 10.0
    ) async throws -> (Int, Data) {
        guard JSONSerialization.isValidJSONObject(body) else {
            throw PetHTTPError.invalidJSONBody
        }
        let data = try JSONSerialization.data(withJSONObject: body, options: [])
        return try await postJSONData(session: session, url: url, bodyData: data, timeout: timeout)
    }
}

public protocol PetHTTPClientProtocol: Sendable {
    func get(url: URL, timeout: TimeInterval) async throws -> (Int, Data)
    func postJSON(url: URL, bodyData: Data, timeout: TimeInterval) async throws -> (Int, Data)
}

public extension PetHTTPClientProtocol {
    func get(url: URL) async throws -> (Int, Data) {
        try await get(url: url, timeout: 10.0)
    }

    func postJSON(url: URL, bodyData: Data) async throws -> (Int, Data) {
        try await postJSON(url: url, bodyData: bodyData, timeout: 10.0)
    }

    func postJSON<T: Encodable>(url: URL, body: T, timeout: TimeInterval = 10.0) async throws -> (Int, Data) {
        let data = try JSONEncoder().encode(body)
        return try await postJSON(url: url, bodyData: data, timeout: timeout)
    }
}

public struct URLSessionPetHTTPClient: PetHTTPClientProtocol {
    public let session: URLSession

    public init(session: URLSession = PetLoopbackHTTP.makeSession(timeout: 60.0)) {
        self.session = session
    }

    public func get(url: URL, timeout: TimeInterval) async throws -> (Int, Data) {
        try await PetLoopbackHTTP.get(session: session, url: url, timeout: timeout)
    }

    public func postJSON(url: URL, bodyData: Data, timeout: TimeInterval) async throws -> (Int, Data) {
        try await PetLoopbackHTTP.postJSONData(session: session, url: url, bodyData: bodyData, timeout: timeout)
    }
}
