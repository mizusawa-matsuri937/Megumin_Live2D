import AppKit
import CoreGraphics
import Foundation
import ImageIO
import ScreenCaptureKit
import Vision

// MARK: - Single-Pass Hardware JPEG Transcoder

public enum FastJPEGTranscoder: Sendable {
    public static func encodeSinglePass(cgImage: CGImage, quality: Double) -> Data? {
        guard let mutableData = CFDataCreateMutable(nil, 0),
              let dest = CGImageDestinationCreateWithData(
                  mutableData,
                  "public.jpeg" as CFString,
                  1,
                  nil
              )
        else {
            return nil
        }
        let clampedQuality = min(1.0, max(0.15, quality))
        let props: [CFString: Any] = [
            kCGImageDestinationLossyCompressionQuality: clampedQuality,
        ]
        CGImageDestinationAddImage(dest, cgImage, props as CFDictionary)
        guard CGImageDestinationFinalize(dest) else {
            return nil
        }
        return mutableData as Data
    }
}

// MARK: - App Category Classification

public enum AppCategoryClassifier: Sendable {
    private static let ideBundlePrefixes: [String] = [
        "com.apple.dt.xcode",
        "com.microsoft.vscode",
        "com.jetbrains.",
        "com.sublimetext.",
        "com.panic.nova",
        "com.google.android.studio",
        "dev.zed.zed",
        "com.todesktop.230313mzl4w4u92", // Cursor
        "com.exafunction.windsurf",
        "com.neovide.neovide",
        "org.vim.macvim",
        "com.github.atom",
        "com.trae.",
        "com.antigravity.",
        "com.unity3d.unityeditor",
    ]

    private static let terminalBundleIds: Set<String> = [
        "com.apple.terminal",
        "com.googlecode.iterm2",
        "dev.warp.warp-stable",
        "dev.warp.warp-preview",
        "net.kovidgoyal.kitty",
        "org.alacritty",
        "io.alacritty",
        "com.github.wez.wezterm",
        "com.mitchellh.ghostty",
        "co.zeit.hyper",
        "org.tabby",
    ]

    private static let browserBundlePrefixes: [String] = [
        "com.apple.safari",
        "com.google.chrome",
        "company.thebrowser.browser", // Arc
        "company.thebrowser.dia",
        "org.mozilla.firefox",
        "com.microsoft.edgemac",
        "com.brave.browser",
        "com.operasoftware.opera",
        "com.vivaldi.vivaldi",
        "com.kagi.kagimacos", // Orion
        "app.zen-browser.zen",
        "org.chromium.chromium",
    ]

    private static let drawingBundlePrefixes: [String] = [
        "com.adobe.photoshop",
        "com.adobe.illustrator",
        "com.adobe.aftereffects",
        "com.adobe.indesign",
        "jp.co.celsys.clipstudiopaint",
        "org.blenderfoundation.blender",
        "com.figma.desktop",
        "com.bohemiancoding.sketch3",
        "com.pixelmatorteam.",
        "com.seriflabs.affinity",
        "org.krita",
        "org.aseprite.aseprite",
        "com.live2d.",
        "com.esotericsoftware.spine",
        "com.medibang.",
        "com.pixologic.zbrush",
        "com.autodesk.maya",
        "net.maxon.cinema4d",
        "si.procreate.",
        "com.canva.canvadesktop",
    ]

    private static let imageViewerBundlePrefixes: [String] = [
        "com.apple.preview",
        "com.apple.photos",
        "com.apple.image_capture",
        "com.adobe.lightroom",
        "tw.ogdesign.eagle",
        "com.pureref.",
        "com.xee.",
        "com.interversehq.qview",
        "com.imagemetrik.pixea",
        "com.lynapp.lyn",
        "com.anuman.apolloone",
    ]

    private static let videoBundlePrefixes: [String] = [
        "com.colliderli.iina",
        "org.videolan.vlc",
        "com.apple.quicktimeplayerx",
        "io.mpv",
        "com.firecore.infuse",
        "com.apple.tv",
        "com.cocoable.movist",
        "com.bilibili.bilibilipc",
        "tv.plex.desktop",
        "com.eltima.elmedia6",
        "com.netflix.",
        "com.tencent.tenvideo",
        "com.iqiyi.player",
        "com.youku.mac",
    ]

    private static let gameBundlePrefixes: [String] = [
        "com.valvesoftware.steam",
        "com.epicgames.",
        "net.battle.",
        "com.blizzard.",
        "com.riotgames.",
        "com.mojang.",
        "com.mihoyo.",
        "com.hoyoverse.",
        "com.kurogame.",
        "org.openemu.openemu",
        "org.dolphin-emu.dolphin",
        "com.libretro.retroarch",
        "org.ryujinx.ryujinx",
        "net.pcsx2.pcsx2",
        "net.rpcs3.rpcs3",
        "com.apple.chess",
        "com.ea.",
        "com.ubisoft.",
        "com.capcom.",
        "com.fromsoftware.",
        "com.square-enix.",
        "com.teamcherry.",
        "com.supergiantgames.",
        "unity.",
    ]

    private static let chatBundlePrefixes: [String] = [
        "com.tencent.xinwechat",
        "com.tencent.qq",
        "com.tencent.weworkmac",
        "ru.keepcoder.telegram",
        "com.hnc.discord",
        "com.tinyspeck.slackmacgap",
        "com.electron.lark",
        "com.bytedance.lark",
        "com.alibaba.dingtalkmac",
        "com.apple.mobilesms",
        "com.apple.facetime",
        "net.whatsapp.whatsapp",
        "org.whispersystems.signal-desktop",
        "jp.naver.line.mac",
        "com.microsoft.teams",
        "us.zoom.xos",
        "im.riot.app", // Element
    ]

    private static let officeBundlePrefixes: [String] = [
        "com.microsoft.word",
        "com.microsoft.excel",
        "com.microsoft.powerpoint",
        "com.microsoft.onenote",
        "com.microsoft.outlook",
        "com.apple.iwork.",
        "com.apple.notes",
        "com.apple.mail",
        "com.apple.textedit",
        "com.apple.freeform",
        "com.kingsoft.wpsoffice",
        "notion.id",
        "md.obsidian",
        "abnerworks.typora",
        "net.shinyfrog.bear",
        "com.lukilabs.lukiapp", // Craft
        "com.electron.logseq",
        "org.libreoffice.",
        "com.readdle.pdfexpert-mac",
        "com.adobe.reader",
        "com.adobe.acrobat",
        "com.yuque.",
    ]

    private static let socialBundlePrefixes: [String] = [
        "com.twitter.",
        "maccatalyst.com.atebits.tweetie2",
        "com.tapbots.ivory",
        "com.tapbots.tweetbot",
        "com.reddit.",
        "com.sina.weibo",
        "com.xingin.discover", // Xiaohongshu
        "xyz.blueskyweb.",
        "org.joinmastodon.",
        "com.burbn.instagram",
        "com.burbn.barcelona", // Threads
    ]

    private static let shoppingBundlePrefixes: [String] = [
        "com.taobao.",
        "com.jingdong.",
        "com.360buy.",
        "com.amazon.amazon",
        "com.apple.appstore",
        "com.xunmeng.pinduoduo",
        "com.ebay.",
        "com.einnovation.temu",
    ]

    public static func classify(
        bundleId: String,
        appName: String = "",
        windowTitle: String = ""
    ) -> ScreenAppCategory {
        let bid = bundleId.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let name = appName.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        let title = windowTitle.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()

        if !bid.isEmpty {
            if matchesAnyPrefix(bid, ideBundlePrefixes) { return .ide }
            if terminalBundleIds.contains(bid) || bid.hasPrefix("com.googlecode.iterm") { return .terminal }
            if matchesAnyPrefix(bid, drawingBundlePrefixes) { return .drawing }
            if matchesAnyPrefix(bid, imageViewerBundlePrefixes) { return .imageViewer }
            if matchesAnyPrefix(bid, videoBundlePrefixes) { return .video }
            if matchesAnyPrefix(bid, gameBundlePrefixes) { return .game }
            if matchesAnyPrefix(bid, chatBundlePrefixes) { return .chat }
            if matchesAnyPrefix(bid, officeBundlePrefixes) { return .office }
            if matchesAnyPrefix(bid, socialBundlePrefixes) { return .social }
            if matchesAnyPrefix(bid, shoppingBundlePrefixes) { return .shopping }
            if matchesAnyPrefix(bid, browserBundlePrefixes) {
                return classifyBrowserTitle(title)
            }
        }

        if !name.isEmpty {
            if containsAny(name, ["xcode", "visual studio code", "vs code", "cursor", "windsurf", "intellij", "pycharm", "webstorm", "clion", "goland", "rustrover", "android studio", "sublime text", "neovide", "macvim", "antigravity"]) || name == "zed" {
                return .ide
            }
            if containsAny(name, ["terminal", "iterm", "warp", "kitty", "alacritty", "wezterm", "ghostty", "hyper", "tabby", "终端"]) {
                return .terminal
            }
            if containsAny(name, ["photoshop", "illustrator", "clip studio", "procreate", "blender", "figma", "sketch", "pixelmator", "affinity", "krita", "aseprite", "live2d", "cubism", "medibang", "zbrush"]) {
                return .drawing
            }
            if containsAny(name, ["preview", "预览", "photos", "照片", "pixea", "pureref", "qview", "lightroom", "eagle", "image viewer"]) {
                return .imageViewer
            }
            if containsAny(name, ["iina", "vlc", "quicktime", "mpv", "infuse", "movist", "elmedia", "bilibili", "哔哩哔哩", "plex", "netflix"]) || name == "tv" {
                return .video
            }
            if containsAny(name, ["steam", "minecraft", "genshin", "原神", "star rail", "崩坏", "wuthering", "鸣潮", "elden ring", "hollow knight", "balatro", "stardew", "hades", "cyberpunk", "valorant", "league of legends", "dota", "overwatch", "retroarch", "openemu", "dolphin", "ryujinx", "pcsx2", "rpcs3", "battle.net", "epic games"]) {
                return .game
            }
            if containsAny(name, ["wechat", "微信", "telegram", "discord", "slack", "lark", "feishu", "飞书", "dingtalk", "钉钉", "messages", "信息", "whatsapp", "signal", "teams", "zoom", "facetime", "企业微信"]) || name == "qq" || name == "line" {
                return .chat
            }
            if containsAny(name, ["word", "excel", "powerpoint", "onenote", "outlook", "pages", "numbers", "keynote", "notes", "备忘录", "mail", "邮件", "textedit", "文本编辑", "wps", "notion", "obsidian", "typora", "bear", "libreoffice", "pdf expert", "acrobat", "logseq", "yuque", "语雀"]) {
                return .office
            }
            if containsAny(name, ["twitter", "weibo", "微博", "reddit", "xiaohongshu", "小红书", "mastodon", "bluesky", "instagram", "threads", "ivory", "tweetbot"]) {
                return .social
            }
            if containsAny(name, ["taobao", "淘宝", "tmall", "天猫", "amazon", "京东", "pinduoduo", "拼多多", "app store", "ebay", "temu"]) {
                return .shopping
            }
            if containsAny(name, ["safari", "chrome", "chromium", "firefox", "edge", "brave", "opera", "vivaldi", "orion"]) || name == "arc" || name == "zen" || name == "dia" {
                return classifyBrowserTitle(title)
            }
        }

        return .other
    }

    private static func classifyBrowserTitle(_ title: String) -> ScreenAppCategory {
        guard !title.isEmpty else { return .browser }

        if containsAny(title, [
            "bilibili", "哔哩哔哩", "youtube", "netflix", "twitch", "niconico",
            "iqiyi", "爱奇艺", "youku", "优酷", "腾讯视频", "disney+", "crunchyroll",
            "vimeo", "prime video", "douyu", "斗鱼", "huya", "虎牙", "acfun",
            "tiktok", "抖音", "bangumi",
        ]) {
            return .video
        }

        if containsAny(title, [
            "taobao", "淘宝", "tmall", "天猫", "amazon", "jd.com", "京东",
            "pinduoduo", "拼多多", "ebay", "aliexpress", "闲鱼", "walmart",
            "best buy", "rakuten", "购物车", "shopping cart", "temu",
        ]) {
            return .shopping
        }

        if containsAny(title, [
            "twitter", "reddit", "weibo", "微博", "xiaohongshu", "小红书",
            "zhihu", "知乎", "instagram", "facebook", "threads", "bluesky",
            "mastodon", "douban", "豆瓣", "tieba", "贴吧", "v2ex", "linkedin",
            " on x:", " on x ",
        ]) || title == "x" || title.hasSuffix(" / x") || title.hasSuffix(" - x")
            || title.hasPrefix("x —") || title.hasPrefix("x -")
            || title.contains(" / x -") || title.contains(" / x —")
        {
            return .social
        }

        if containsAny(title, [
            "figma", "excalidraw", "canva", "photopea", "pixiv", "miro",
            "spline", "dribbble", "artstation", "huaban", "花瓣",
        ]) {
            return .drawing
        }

        if containsAny(title, [
            "google docs", "google sheets", "google slides", "notion",
            "飞书文档", "腾讯文档", "语雀", "overleaf", "confluence",
        ]) {
            return .office
        }

        return .browser
    }

    private static func matchesAnyPrefix(_ value: String, _ prefixes: [String]) -> Bool {
        prefixes.contains { value.hasPrefix($0) }
    }

    private static func containsAny(_ value: String, _ needles: [String]) -> Bool {
        needles.contains { value.contains($0) }
    }
}

// MARK: - Self-Window Exclusion Helper

public enum ScreenCaptureFilterHelper: Sendable {
    public struct ShareableAppDescriptor: Equatable, Sendable {
        public let bundleIdentifier: String
        public let processID: Int32

        public init(bundleIdentifier: String, processID: Int32) {
            self.bundleIdentifier = bundleIdentifier
            self.processID = processID
        }
    }

    public static func excludedApplications(
        from apps: [ShareableAppDescriptor],
        selfBundleId: String = PetConstants.bundleIdentifier,
        selfPID: Int32 = ProcessInfo.processInfo.processIdentifier
    ) -> [ShareableAppDescriptor] {
        apps.filter { app in
            let matchesBundle = !selfBundleId.isEmpty && app.bundleIdentifier == selfBundleId
            let matchesPID = app.processID == selfPID
            return matchesBundle || matchesPID
        }
    }
}

// MARK: - In-Memory 64x36 Frame Diff Analyzer

public enum FrameDiffAnalyzer: Sendable {
    public static let gridWidth = 64
    public static let gridHeight = 36
    public static let gridByteCount = gridWidth * gridHeight
    public static let staticFrameSkipThreshold: Double = 0.015

    public static func lumaGrid(from image: CGImage) -> [UInt8] {
        var grid = [UInt8](repeating: 0, count: gridByteCount)
        let colorSpace = CGColorSpaceCreateDeviceGray()
        let bitmapInfo = CGImageAlphaInfo.none.rawValue

        grid.withUnsafeMutableBytes { rawBuffer in
            guard let baseAddress = rawBuffer.baseAddress,
                  let context = CGContext(
                      data: baseAddress,
                      width: gridWidth,
                      height: gridHeight,
                      bitsPerComponent: 8,
                      bytesPerRow: gridWidth,
                      space: colorSpace,
                      bitmapInfo: bitmapInfo
                  )
            else {
                return
            }
            context.interpolationQuality = .low
            context.setFillColor(gray: 0, alpha: 1)
            context.fill(CGRect(x: 0, y: 0, width: gridWidth, height: gridHeight))
            context.draw(image, in: CGRect(x: 0, y: 0, width: gridWidth, height: gridHeight))
        }
        return grid
    }

    public static func diffScore(previous: [UInt8]?, current: [UInt8]) -> Double {
        guard let previous,
              previous.count == gridByteCount,
              current.count == gridByteCount
        else {
            return 1.0
        }
        var totalDiff = 0
        for index in 0..<gridByteCount {
            totalDiff += abs(Int(current[index]) - Int(previous[index]))
        }
        let normalized = Double(totalDiff) / (Double(gridByteCount) * 255.0)
        return min(1.0, max(0.0, normalized))
    }
}

// MARK: - Injectable Providers & Models

public protocol FrontmostContextProviderProtocol: Sendable {
    func currentFrontmostApp() async -> FrontmostAppInfo
    func hidIdleSeconds() async -> TimeInterval
}

public struct SystemFrontmostContextProvider: FrontmostContextProviderProtocol {
    public struct ScreenQuartzMetrics: Equatable, Sendable {
        public let quartzFrame: CGRect
        public let topMenuOrNotchInset: CGFloat
        public let bottomDockInset: CGFloat
        public let safeAreaTop: CGFloat

        public init(
            quartzFrame: CGRect,
            topMenuOrNotchInset: CGFloat = 0.0,
            bottomDockInset: CGFloat = 0.0,
            safeAreaTop: CGFloat = 0.0
        ) {
            self.quartzFrame = quartzFrame
            self.topMenuOrNotchInset = topMenuOrNotchInset
            self.bottomDockInset = bottomDockInset
            self.safeAreaTop = safeAreaTop
        }

        public init(appKitFrame frame: CGRect, visibleFrame: CGRect, safeAreaTop: CGFloat, primaryHeight: CGFloat) {
            self.quartzFrame = CGRect(
                x: frame.origin.x,
                y: primaryHeight - frame.maxY,
                width: frame.width,
                height: frame.height
            )
            self.topMenuOrNotchInset = max(0.0, max(safeAreaTop, frame.maxY - visibleFrame.maxY))
            self.bottomDockInset = max(0.0, visibleFrame.minY - frame.minY)
            self.safeAreaTop = max(0.0, safeAreaTop)
        }
    }

    public init() {}

    public func currentFrontmostApp() async -> FrontmostAppInfo {
        let appSnapshot = await MainActor.run { () -> (pid: pid_t, bundleId: String, appName: String, screens: [ScreenQuartzMetrics]) in
            let front = NSWorkspace.shared.frontmostApplication
            let pid = front?.processIdentifier ?? -1
            let bundleId = front?.bundleIdentifier ?? ""
            let appName = front?.localizedName ?? ""

            let screens = NSScreen.screens
            let primaryHeight = (screens.first(where: { $0.frame.origin == .zero }) ?? screens.first)?.frame.height ?? 0
            let quartzMetrics = screens.map { screen -> ScreenQuartzMetrics in
                ScreenQuartzMetrics(
                    appKitFrame: screen.frame,
                    visibleFrame: screen.visibleFrame,
                    safeAreaTop: screen.safeAreaInsets.top,
                    primaryHeight: primaryHeight
                )
            }
            return (pid, bundleId, appName, quartzMetrics)
        }

        let (windowTitle, isFullscreen) = Self.inspectFrontmostWindow(
            pid: appSnapshot.pid,
            screens: appSnapshot.screens
        )
        let category = AppCategoryClassifier.classify(
            bundleId: appSnapshot.bundleId,
            appName: appSnapshot.appName,
            windowTitle: windowTitle
        )
        return FrontmostAppInfo(
            bundleId: appSnapshot.bundleId,
            appName: appSnapshot.appName,
            windowTitle: windowTitle,
            category: category.rawValue,
            isFullscreen: isFullscreen
        )
    }

    public func hidIdleSeconds() async -> TimeInterval {
        let elapsed = CGEventSource.secondsSinceLastEventType(
            .combinedSessionState,
            eventType: .null
        )
        guard elapsed.isFinite && elapsed >= 0 else { return 0 }
        return elapsed
    }

    public static func isWindowFullscreen(
        windowBounds: CGRect,
        screens: [ScreenQuartzMetrics],
        tolerance: CGFloat = 2.0
    ) -> Bool {
        guard !windowBounds.isEmpty, !screens.isEmpty else { return false }
        for screen in screens {
            if PetPanelController.isWindowRectFullscreen(
                windowBounds: windowBounds,
                screenQuartzFrame: screen.quartzFrame,
                topMenuOrNotchInset: screen.topMenuOrNotchInset,
                bottomDockInset: screen.bottomDockInset,
                safeAreaTop: screen.safeAreaTop,
                tolerance: tolerance
            ) {
                return true
            }
        }
        return false
    }

    public static func isWindowFullscreen(
        windowBounds: CGRect,
        screenQuartzFrames: [CGRect],
        tolerance: CGFloat = 2.0
    ) -> Bool {
        guard !windowBounds.isEmpty, !screenQuartzFrames.isEmpty else { return false }
        for screenFrame in screenQuartzFrames {
            guard screenFrame.width > tolerance, screenFrame.height > tolerance else { continue }
            let intersection = windowBounds.intersection(screenFrame)
            if !intersection.isNull,
               intersection.width >= screenFrame.width - tolerance,
               intersection.height >= screenFrame.height - tolerance
            {
                return true
            }
        }
        return false
    }

    private static func inspectFrontmostWindow(
        pid: pid_t,
        screens: [ScreenQuartzMetrics]
    ) -> (title: String, isFullscreen: Bool) {
        guard pid > 0,
              let rawList = CGWindowListCopyWindowInfo(
                  [.optionOnScreenOnly, .excludeDesktopElements],
                  kCGNullWindowID
              ) as? [[String: Any]]
        else {
            return ("", false)
        }

        var resolvedTitle = ""
        var resolvedFullscreen = false

        for info in rawList {
            let ownerPID = (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value ?? -1
            guard ownerPID == pid else { continue }

            let layer = (info[kCGWindowLayer as String] as? NSNumber)?.intValue ?? -1
            guard layer == 0 else { continue }

            let alpha = (info[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1.0
            guard alpha > 0.01 else { continue }

            var bounds = CGRect.zero
            if let boundsDict = info[kCGWindowBounds as String] as? NSDictionary {
                _ = CGRectMakeWithDictionaryRepresentation(boundsDict, &bounds)
            }
            guard bounds.width >= 32, bounds.height >= 32 else { continue }

            if resolvedTitle.isEmpty,
               let name = info[kCGWindowName as String] as? String
            {
                let trimmed = name.trimmingCharacters(in: .whitespacesAndNewlines)
                if !trimmed.isEmpty {
                    resolvedTitle = trimmed
                }
            }

            if !resolvedFullscreen,
               isWindowFullscreen(windowBounds: bounds, screens: screens)
            {
                resolvedFullscreen = true
            }

            if !resolvedTitle.isEmpty && resolvedFullscreen {
                break
            }
        }

        return (resolvedTitle, resolvedFullscreen)
    }
}

public enum ScreenCaptureError: Error, Sendable, Equatable {
    case permissionDenied
    case noDisplayAvailable
    case captureFailed(String)

    public static func isPermissionError(_ error: any Error) -> Bool {
        if let captureError = error as? ScreenCaptureError {
            return captureError == .permissionDenied
        }
        let nsError = error as NSError
        if nsError.domain == "com.apple.ScreenCaptureKit.SCStreamErrorDomain" && nsError.code == -3801 {
            return true
        }
        if nsError.domain == SCStreamErrorDomain && nsError.code == SCStreamError.userDeclined.rawValue {
            return true
        }
        return false
    }
}

public protocol ScreenCaptureProviderProtocol: Sendable {
    func hasPermission() -> Bool
    func probeLiveCapturePermission() async -> Bool
    func requestPermissionOnce() -> Bool
    func captureSingleFrame(maxLongEdge: Int) async throws -> CGImage
    func invalidateFilterCache()
}

public extension ScreenCaptureProviderProtocol {
    func probeLiveCapturePermission() async -> Bool {
        hasPermission()
    }

    func invalidateFilterCache() {}
}

public final class ShareableFilterTarget: @unchecked Sendable {
    public let displayID: CGDirectDisplayID
    public let displayWidth: Int
    public let displayHeight: Int
    public let contentFilter: SCContentFilter?

    public init(
        displayID: CGDirectDisplayID,
        displayWidth: Int,
        displayHeight: Int,
        contentFilter: SCContentFilter?
    ) {
        self.displayID = displayID
        self.displayWidth = displayWidth
        self.displayHeight = displayHeight
        self.contentFilter = contentFilter
    }
}

public final class SystemScreenCaptureProvider: ScreenCaptureProviderProtocol, @unchecked Sendable {
    public static let filterCacheTTLSeconds: TimeInterval = 10.0

    private let lock = NSLock()
    private var hasRequested = false
    private let filterCacheTTL: TimeInterval
    private let clock: any ClockProtocol
    private let permissionChecker: (@Sendable () -> Bool)?
    private let targetLoader: (@Sendable () async throws -> ShareableFilterTarget)?
    private let frameCapturer: (@Sendable (ShareableFilterTarget, Int) async throws -> CGImage)?
    private var workspaceObserver: (any NSObjectProtocol)?

    private var cachedTarget: ShareableFilterTarget?
    private var cachedTargetAt: Date?
    private var cacheGeneration: UInt64 = 0
    private var _filterCacheHitCount: Int = 0
    private var _filterCacheMissCount: Int = 0
    private var _filterCacheInvalidationCount: Int = 0

    public var filterCacheHitCount: Int {
        lock.withLock { _filterCacheHitCount }
    }

    public var filterCacheMissCount: Int {
        lock.withLock { _filterCacheMissCount }
    }

    public var filterCacheInvalidationCount: Int {
        lock.withLock { _filterCacheInvalidationCount }
    }

    public var hasCachedFilter: Bool {
        lock.withLock { cachedTarget != nil }
    }

    public init(
        filterCacheTTL: TimeInterval = SystemScreenCaptureProvider.filterCacheTTLSeconds,
        clock: any ClockProtocol = SystemClock(),
        permissionChecker: (@Sendable () -> Bool)? = nil,
        targetLoader: (@Sendable () async throws -> ShareableFilterTarget)? = nil,
        frameCapturer: (@Sendable (ShareableFilterTarget, Int) async throws -> CGImage)? = nil,
        observeWorkspaceActivation: Bool = true
    ) {
        self.filterCacheTTL = max(0.0, filterCacheTTL)
        self.clock = clock
        self.permissionChecker = permissionChecker
        self.targetLoader = targetLoader
        self.frameCapturer = frameCapturer

        if observeWorkspaceActivation {
            let center = NSWorkspace.shared.notificationCenter
            let token = center.addObserver(
                forName: NSWorkspace.didActivateApplicationNotification,
                object: nil,
                queue: nil
            ) { [weak self] _ in
                self?.invalidateFilterCache()
            }
            lock.withLock {
                workspaceObserver = token
            }
        }
    }

    deinit {
        let token = lock.withLock { () -> (any NSObjectProtocol)? in
            let current = workspaceObserver
            workspaceObserver = nil
            return current
        }
        if let token {
            NSWorkspace.shared.notificationCenter.removeObserver(token)
        }
    }

    public func hasPermission() -> Bool {
        if let permissionChecker {
            return permissionChecker()
        }
        return CGPreflightScreenCaptureAccess()
    }

    public func probeLiveCapturePermission() async -> Bool {
        guard hasPermission() else {
            invalidateFilterCache()
            return false
        }
        do {
            _ = try await resolveTarget()
            return true
        } catch {
            invalidateFilterCache()
            if ScreenCaptureError.isPermissionError(error) {
                return false
            }
            return hasPermission()
        }
    }

    public func requestPermissionOnce() -> Bool {
        let shouldPrompt = lock.withLock { () -> Bool in
            if hasRequested { return false }
            hasRequested = true
            return true
        }
        guard shouldPrompt else {
            return hasPermission()
        }
        return CGRequestScreenCaptureAccess()
    }

    public func invalidateFilterCache() {
        lock.withLock {
            cacheGeneration &+= 1
            cachedTarget = nil
            cachedTargetAt = nil
            _filterCacheInvalidationCount += 1
        }
    }

    private func resolveTarget() async throws -> ShareableFilterTarget {
        let now = clock.now
        let cachedLookup: (target: ShareableFilterTarget?, generation: UInt64) = lock.withLock {
            if let existing = cachedTarget,
               let cachedAt = cachedTargetAt,
               filterCacheTTL > 0,
               now.timeIntervalSince(cachedAt) >= 0,
               now.timeIntervalSince(cachedAt) < filterCacheTTL
            {
                _filterCacheHitCount += 1
                return (existing, cacheGeneration)
            }
            _filterCacheMissCount += 1
            return (nil, cacheGeneration)
        }
        if let existing = cachedLookup.target {
            return existing
        }

        let loaded: ShareableFilterTarget
        if let targetLoader {
            loaded = try await targetLoader()
        } else {
            loaded = try await Self.loadSystemTarget()
        }

        let storeTime = clock.now
        lock.withLock {
            if cacheGeneration == cachedLookup.generation {
                cachedTarget = loaded
                cachedTargetAt = storeTime
            }
        }
        return loaded
    }

    private static func loadSystemTarget() async throws -> ShareableFilterTarget {
        let content: SCShareableContent
        do {
            content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        } catch {
            if ScreenCaptureError.isPermissionError(error) {
                throw ScreenCaptureError.permissionDenied
            }
            throw ScreenCaptureError.captureFailed(error.localizedDescription)
        }

        let mainDisplayID = CGMainDisplayID()
        guard let display = content.displays.first(where: { $0.displayID == mainDisplayID }) ?? content.displays.first else {
            throw ScreenCaptureError.noDisplayAvailable
        }

        let descriptors = content.applications.map {
            ScreenCaptureFilterHelper.ShareableAppDescriptor(
                bundleIdentifier: $0.bundleIdentifier,
                processID: $0.processID
            )
        }
        let excludedDescriptors = ScreenCaptureFilterHelper.excludedApplications(from: descriptors)
        let excludedPIDs = Set(excludedDescriptors.map(\.processID))
        let excludedBundleIds = Set(excludedDescriptors.map(\.bundleIdentifier).filter { !$0.isEmpty })
        let excludedApps = content.applications.filter { app in
            excludedPIDs.contains(app.processID) || excludedBundleIds.contains(app.bundleIdentifier)
        }

        let filter = SCContentFilter(
            display: display,
            excludingApplications: excludedApps,
            exceptingWindows: []
        )

        return ShareableFilterTarget(
            displayID: display.displayID,
            displayWidth: max(1, display.width),
            displayHeight: max(1, display.height),
            contentFilter: filter
        )
    }

    public func captureSingleFrame(maxLongEdge: Int) async throws -> CGImage {
        guard hasPermission() else {
            throw ScreenCaptureError.permissionDenied
        }

        let target = try await resolveTarget()
        if let frameCapturer {
            do {
                return try await frameCapturer(target, maxLongEdge)
            } catch {
                invalidateFilterCache()
                throw error
            }
        }

        guard let filter = target.contentFilter else {
            invalidateFilterCache()
            throw ScreenCaptureError.noDisplayAvailable
        }

        let config = SCStreamConfiguration()
        let srcW = max(1, target.displayWidth)
        let srcH = max(1, target.displayHeight)
        let clampedEdge = max(64, maxLongEdge)
        let longEdge = max(srcW, srcH)
        let scale = longEdge > clampedEdge ? (Double(clampedEdge) / Double(longEdge)) : 1.0
        config.width = max(2, Int((Double(srcW) * scale).rounded()) & ~1)
        config.height = max(2, Int((Double(srcH) * scale).rounded()) & ~1)
        config.showsCursor = false
        config.capturesAudio = false

        do {
            return try await SCScreenshotManager.captureImage(
                contentFilter: filter,
                configuration: config
            )
        } catch {
            invalidateFilterCache()
            if ScreenCaptureError.isPermissionError(error) {
                throw ScreenCaptureError.permissionDenied
            }
            throw ScreenCaptureError.captureFailed(error.localizedDescription)
        }
    }
}

public struct OCRResult: Equatable, Sendable {
    public let text: String
    public let charCount: Int
    public let charDensity: Double

    public init(text: String, charCount: Int, charDensity: Double) {
        self.text = text
        self.charCount = charCount
        self.charDensity = charDensity
    }

    public static let empty = OCRResult(text: "", charCount: 0, charDensity: 0.0)
}

public enum OCRRecognitionSpeed: String, Equatable, Sendable {
    case accurate
    case fast
}

public protocol OCRProviderProtocol: Sendable {
    func recognizeText(in image: CGImage) async throws -> OCRResult
    func recognizeText(in image: CGImage, speed: OCRRecognitionSpeed) async throws -> OCRResult
}

public extension OCRProviderProtocol {
    func recognizeText(in image: CGImage, speed: OCRRecognitionSpeed) async throws -> OCRResult {
        _ = speed
        return try await recognizeText(in: image)
    }
}

public struct VisionOCRProvider: OCRProviderProtocol {
    public static let recognitionLanguages: [String] = ["zh-Hans", "zh-Hant", "ja-JP", "en-US"]
    public static let minimumConfidence: Float = 0.45
    public static let maxCharacters = 2000

    public init() {}

    public func recognizeText(in image: CGImage) async throws -> OCRResult {
        try await recognizeText(in: image, speed: .accurate)
    }

    public func recognizeText(in image: CGImage, speed: OCRRecognitionSpeed) async throws -> OCRResult {
        try await Task.detached(priority: .utility) {
            try autoreleasepool {
                let request = VNRecognizeTextRequest()
                request.recognitionLevel = (speed == .fast) ? .fast : .accurate
                request.recognitionLanguages = Self.recognitionLanguages
                request.usesLanguageCorrection = (speed == .accurate)

                let handler = VNImageRequestHandler(cgImage: image, options: [:])
                try handler.perform([request])

                let observations = request.results ?? []
                var lines: [String] = []
                lines.reserveCapacity(observations.count)
                for observation in observations {
                    guard let candidate = observation.topCandidates(1).first,
                          candidate.confidence >= Self.minimumConfidence
                    else {
                        continue
                    }
                    let trimmed = candidate.string.trimmingCharacters(in: .whitespacesAndNewlines)
                    if !trimmed.isEmpty {
                        lines.append(trimmed)
                    }
                }

                let joined = lines.joined(separator: "\n")
                let truncated = String(joined.prefix(Self.maxCharacters))
                let charCount = truncated.count
                let areaUnits = max(1.0, Double(image.width * image.height) / 100_000.0)
                let charDensity = Double(charCount) / areaUnits
                return OCRResult(text: truncated, charCount: charCount, charDensity: charDensity)
            }
        }.value
    }
}

public protocol ClockProtocol: Sendable {
    var now: Date { get }
    func hourMinute(of date: Date) -> (hour: Int, minute: Int)
}

public struct SystemClock: ClockProtocol {
    public init() {}

    public var now: Date { Date() }

    public func hourMinute(of date: Date) -> (hour: Int, minute: Int) {
        let comps = Calendar.current.dateComponents([.hour, .minute], from: date)
        return (comps.hour ?? 0, comps.minute ?? 0)
    }
}

// MARK: - Sample Tick Outcome

public enum SampleTickOutcome: Equatable, Sendable {
    case disabledL0
    case excludedApp(bundleId: String)
    case sampled(event: ProactiveEventType?, frameDiffScore: Double, ocrCacheHit: Bool, degraded: Bool)
    case cooldownActive(event: ProactiveEventType, remainingSeconds: TimeInterval)
    case droppedBusy(event: ProactiveEventType)
    case triggered(event: ProactiveEventType, attachmentId: String?, accepted: Bool, voiceOverride: String)
}

// MARK: - Internal Wire Payloads & Observer Container

private struct StageAttachmentPayload: Encodable, Sendable {
    let clientId: String
    let source: String
    let mimeType: String
    let dataB64: String
    let width: Int
    let height: Int

    enum CodingKeys: String, CodingKey {
        case clientId = "client_id"
        case source
        case mimeType = "mime_type"
        case dataB64 = "data_b64"
        case width
        case height
    }
}

private struct StageAttachmentResponse: Decodable, Sendable {
    let ok: Bool?
    let attachmentId: String?

    enum CodingKeys: String, CodingKey {
        case ok
        case attachmentId = "attachment_id"
    }
}

private struct ScreenFrameUploadPayload: Encodable, Sendable {
    let clientId: String
    let requestId: String
    let ok: Bool?
    let errorCode: String?
    let mimeType: String?
    let dataB64: String?
    let width: Int?
    let height: Int?

    enum CodingKeys: String, CodingKey {
        case clientId = "client_id"
        case requestId = "request_id"
        case ok
        case errorCode = "error_code"
        case mimeType = "mime_type"
        case dataB64 = "data_b64"
        case width
        case height
    }
}

private struct AcceptedResponse: Decodable, Sendable {
    let ok: Bool?
    let accepted: Bool?
}

private struct ProactiveTriggerResponse: Decodable, Sendable {
    let ok: Bool?
    let accepted: Bool?
    let emitted: Bool?
    let shouldSpeak: Bool?
    let skipReason: String?
    let error: String?
    let errorCode: String?

    enum CodingKeys: String, CodingKey {
        case ok
        case accepted
        case emitted
        case shouldSpeak = "should_speak"
        case skipReason = "skip_reason"
        case error
        case errorCode = "error_code"
    }
}

private final class NotificationObserverBag: @unchecked Sendable {
    private let lock = NSLock()
    private var entries: [(center: NotificationCenter, token: any NSObjectProtocol)] = []

    func add(center: NotificationCenter, token: any NSObjectProtocol) {
        lock.withLock {
            entries.append((center, token))
        }
    }

    func invalidate() {
        let snapshot = lock.withLock { () -> [(center: NotificationCenter, token: any NSObjectProtocol)] in
            let current = entries
            entries.removeAll()
            return current
        }
        for entry in snapshot {
            entry.center.removeObserver(entry.token)
        }
    }

    deinit {
        invalidate()
    }
}

// MARK: - ScreenPerceptionEngine Actor

public actor ScreenPerceptionEngine {
    public struct AutoCaptureEncodingProfile: Equatable, Sendable {
        public let maxLongEdge: Int
        public let compressionFactor: Double
        public let maxBytes: Int

        public init(maxLongEdge: Int, compressionFactor: Double, maxBytes: Int) {
            self.maxLongEdge = maxLongEdge
            self.compressionFactor = compressionFactor
            self.maxBytes = maxBytes
        }
    }

    public static let defaultMaxLongEdge = 1440
    public static let defaultJPEGCompression: Double = 0.84
    public static let onDemandJPEGCompression: Double = 0.82
    public static let defaultMaxJPEGBytes = 6_291_456
    public static let l4AutoMaxLongEdge = 768
    public static let l4AutoJPEGCompression: Double = 0.72
    public static let l4AutoMaxJPEGBytes = 225_280 // 220KB
    public static let l2L3AutoMaxLongEdge = 896
    public static let l2L3AutoJPEGCompression: Double = 0.74
    public static let l2L3AutoMaxJPEGBytes = 262_144 // 256KB
    public static let staticVisionReuseDiffThreshold: Double = 0.018
    public static let staticVisionReuseWindowSeconds: TimeInterval = 45.0
    public static let welcomeBackIdleThresholdSeconds: TimeInterval = 1200
    public static let welcomeBackActiveThresholdSeconds: TimeInterval = 30
    public static let lateNightStartMinuteOfDay = 30       // 00:30
    public static let lateNightEndMinuteOfDay = 5 * 60     // 05:00
    public static let lateNightActiveIdleThresholdSeconds: TimeInterval = 120
    public static let lateNightCooldownSeconds: TimeInterval = 2700 // 45 min
    public static let sceneSwitchDwellSeconds: TimeInterval = 600   // 10 min
    public static let longFocusSeconds: TimeInterval = 3600         // 60 min
    public static let stuckErrorDwellSeconds: TimeInterval = 180    // 3 min
    public static let visualChangeL2Threshold: Double = 0.18
    public static let visualChangeL3Threshold: Double = 0.14
    public static let lowOCRCharCountThreshold = 35
    public static let rejectedTriggerGuardSeconds: TimeInterval = 15
    public static let superModeSilentChainDelaySeconds: TimeInterval = 0.35
    public static let superModePostSpeechChainDelaySeconds: TimeInterval = 0.15
    public static let superModeSpeechStartGraceSeconds: TimeInterval = 1.5
    public static let superModeMaxSpeechDurationSeconds: TimeInterval = PetBusyState.maxSpeakingDurationSeconds
    public static let superModeErrorBackoffSeconds: TimeInterval = 3.0
    public static let proactiveTriggerTimeoutSeconds: TimeInterval = 30.0
    public static let activationDebounceNanoseconds: UInt64 = 250_000_000
    public static let errorKeywords: [String] = [
        "traceback",
        "error:",
        "exception",
        "failed",
        "panic:",
        "segmentation fault",
    ]

    private struct WindowKey: Equatable, Sendable {
        let bundleId: String
        let windowTitle: String
    }

    private enum DwellGroup: Equatable, Sendable {
        case work
        case leisure
        case neutral
    }

    private struct DetectedProactive: Equatable, Sendable {
        enum StuckOrigin: Equatable, Sendable {
            case none
            case longFocus
            case errorStuck
        }

        let event: ProactiveEventType
        let context: String
        let stuckOrigin: StuckOrigin
    }

    public let config: PetRuntimeConfig
    private let httpClient: any PetHTTPClientProtocol
    private let contextProvider: any FrontmostContextProviderProtocol
    private let captureProvider: any ScreenCaptureProviderProtocol
    private let ocrProvider: any OCRProviderProtocol
    private let clock: any ClockProtocol

    public private(set) var screenMode: ScreenWatchMode
    public private(set) var fullscreenVoicePolicy: FullscreenVoicePolicy
    public private(set) var busyState: PetBusyState = PetBusyState()
    public private(set) var excludedBundleIds: Set<String>
    public private(set) var captureDegraded: Bool = false
    public private(set) var hasRequestedPermission: Bool = false
    public private(set) var isStarted: Bool = false
    public private(set) var cooldownOverrides: [ScreenWatchMode: TimeInterval] = [:]

    public private(set) var sampleTickCount: Int = 0
    public private(set) var captureCount: Int = 0
    public private(set) var ocrExecutionCount: Int = 0
    public private(set) var ocrCacheHitCount: Int = 0
    public private(set) var staticVisionReuseCount: Int = 0
    public private(set) var lastProactiveTriggerAt: Date?
    public private(set) var lastLateNightTriggerAt: Date?
    public private(set) var lastRejectedTriggerAt: Date?
    public private(set) var lastFrameDiffScore: Double = 0.0
    public private(set) var lastFrontmostApp: FrontmostAppInfo?
    public private(set) var isSuperModeAwaitingSpeechEnd: Bool = false
    public private(set) var superModeBackoffUntil: Date?
    public private(set) var superModeLastChainReason: String?

    public var isPollingTimerActive: Bool {
        guard let pollingTask else { return false }
        return !pollingTask.isCancelled && screenMode != .L0
    }

    public var hasPendingSuperModeChain: Bool {
        (superModeChainTask != nil && superModeChainTask?.isCancelled == false)
            || (superModeSpeechGraceTask != nil && superModeSpeechGraceTask?.isCancelled == false)
            || (superModeSpeechWatchdogTask != nil && superModeSpeechWatchdogTask?.isCancelled == false)
    }

    public var cachedOCRText: String? {
        cachedOCRResult?.text
    }

    public var hasCachedLumaGrid: Bool {
        lastLumaGrid != nil
    }

    private var onWatchSampleTriggered: (@Sendable () -> Void)?
    private var onHabitObservation: (@Sendable (FrontmostAppInfo, String, TimeInterval, Date) async -> Void)?
    private var onCaptureDegradedChanged: (@Sendable (Bool) -> Void)?

    private var pollingTask: Task<Void, Never>?
    private var activationDebounceTask: Task<Void, Never>?
    private var superModeChainTask: Task<Void, Never>?
    private var superModeSpeechGraceTask: Task<Void, Never>?
    private var superModeSpeechWatchdogTask: Task<Void, Never>?
    private var superModeChainGeneration: UInt64 = 0
    private var superModeAwaitingSpeechGeneration: UInt64 = 0
    private var superModeAwaitingSpeechStartedAt: Date?
    private var superModeObservedSpeechStart: Bool = false
    private var superModeSilentChainDelay: TimeInterval = ScreenPerceptionEngine.superModeSilentChainDelaySeconds
    private var superModePostSpeechChainDelay: TimeInterval = ScreenPerceptionEngine.superModePostSpeechChainDelaySeconds
    private var superModeSpeechStartGrace: TimeInterval = ScreenPerceptionEngine.superModeSpeechStartGraceSeconds
    private var superModeMaxSpeechDuration: TimeInterval = ScreenPerceptionEngine.superModeMaxSpeechDurationSeconds
    private var superModeErrorBackoff: TimeInterval = ScreenPerceptionEngine.superModeErrorBackoffSeconds
    private var observerBag: NotificationObserverBag?
    private var isTickInFlight: Bool = false

    private var lastSampledAt: Date?
    private var lastWindowKey: WindowKey?
    private var lastLumaGrid: [UInt8]?
    private var cachedOCRResult: OCRResult?
    private var lastVisualTriggerWindowKey: WindowKey?
    private var lastVisualTriggerAt: Date?
    private var previousIdleSeconds: TimeInterval = 0
    private var pendingWelcomeBack: Bool = false
    private var currentDwellGroup: DwellGroup = .neutral
    private var currentDwellGroupEnteredAt: Date?
    private var continuousWorkStartedAt: Date?
    private var sameErrorWindowKey: WindowKey?
    private var sameErrorWindowSince: Date?

    public init(
        config: PetRuntimeConfig,
        httpClient: any PetHTTPClientProtocol = URLSessionPetHTTPClient(),
        contextProvider: any FrontmostContextProviderProtocol = SystemFrontmostContextProvider(),
        captureProvider: any ScreenCaptureProviderProtocol = SystemScreenCaptureProvider(),
        ocrProvider: any OCRProviderProtocol = VisionOCRProvider(),
        clock: any ClockProtocol = SystemClock(),
        initialMode: ScreenWatchMode = .L2,
        fullscreenVoicePolicy: FullscreenVoicePolicy = FullscreenVoicePolicy(),
        excludedBundleIds: Set<String> = [],
        onWatchSampleTriggered: (@Sendable () -> Void)? = nil,
        onHabitObservation: (@Sendable (FrontmostAppInfo, String, TimeInterval, Date) async -> Void)? = nil,
        onCaptureDegradedChanged: (@Sendable (Bool) -> Void)? = nil
    ) {
        self.config = config
        self.httpClient = httpClient
        self.contextProvider = contextProvider
        self.captureProvider = captureProvider
        self.ocrProvider = ocrProvider
        self.clock = clock
        self.screenMode = initialMode
        self.fullscreenVoicePolicy = fullscreenVoicePolicy
        self.excludedBundleIds = excludedBundleIds
        self.onWatchSampleTriggered = onWatchSampleTriggered
        self.onHabitObservation = onHabitObservation
        self.onCaptureDegradedChanged = onCaptureDegradedChanged
    }

    public func setCallbacks(
        onWatchSampleTriggered: (@Sendable () -> Void)? = nil,
        onHabitObservation: (@Sendable (FrontmostAppInfo, String, TimeInterval, Date) async -> Void)? = nil,
        onCaptureDegradedChanged: (@Sendable (Bool) -> Void)? = nil
    ) {
        if let onWatchSampleTriggered {
            self.onWatchSampleTriggered = onWatchSampleTriggered
        }
        if let onHabitObservation {
            self.onHabitObservation = onHabitObservation
        }
        if let onCaptureDegradedChanged {
            self.onCaptureDegradedChanged = onCaptureDegradedChanged
        }
    }

    // MARK: - Static Pure Helpers

    public static func autoCaptureProfile(for mode: ScreenWatchMode) -> AutoCaptureEncodingProfile {
        switch mode {
        case .L4:
            return AutoCaptureEncodingProfile(
                maxLongEdge: l4AutoMaxLongEdge,
                compressionFactor: l4AutoJPEGCompression,
                maxBytes: l4AutoMaxJPEGBytes
            )
        case .L0, .L1, .L2, .L3:
            return AutoCaptureEncodingProfile(
                maxLongEdge: l2L3AutoMaxLongEdge,
                compressionFactor: l2L3AutoJPEGCompression,
                maxBytes: l2L3AutoMaxJPEGBytes
            )
        }
    }

    public static func ocrSpeedPolicy(
        mode: ScreenWatchMode,
        category: ScreenAppCategory
    ) -> OCRRecognitionSpeed? {
        if mode == .L4 {
            switch category {
            case .ide, .terminal:
                return .fast
            default:
                return nil
            }
        }
        return .accurate
    }

    public static func encodeFrameJPEG(
        _ image: CGImage,
        maxLongEdge: Int = defaultMaxLongEdge,
        compressionFactor: Double = defaultJPEGCompression,
        maxBytes: Int = defaultMaxJPEGBytes
    ) -> (data: Data, width: Int, height: Int)? {
        guard image.width > 0, image.height > 0, maxLongEdge > 0, maxBytes > 0 else {
            return nil
        }

        let initialSize = scaledDimensions(width: image.width, height: image.height, maxLongEdge: maxLongEdge)
        let candidateSizes: [(Int, Int)] = [
            initialSize,
            (max(1, Int((Double(initialSize.0) * 0.75).rounded())), max(1, Int((Double(initialSize.1) * 0.75).rounded()))),
            (max(1, Int((Double(initialSize.0) * 0.50).rounded())), max(1, Int((Double(initialSize.1) * 0.50).rounded()))),
        ]
        let startQuality = min(1.0, max(0.15, compressionFactor))

        for (targetW, targetH) in candidateSizes {
            // Fast path: when source image already fits `targetW x targetH`, skip redundant CGContext redraw.
            let candidateImage: CGImage
            if targetW == image.width && targetH == image.height {
                candidateImage = image
            } else {
                guard let rendered = renderOpaqueRGB(image, width: targetW, height: targetH) else {
                    continue
                }
                candidateImage = rendered
            }

            var quality = startQuality
            while quality >= 0.20 {
                let encoded: Data? = autoreleasepool {
                    if let fast = FastJPEGTranscoder.encodeSinglePass(cgImage: candidateImage, quality: quality),
                       !fast.isEmpty
                    {
                        return fast
                    }
                    let rep = NSBitmapImageRep(cgImage: candidateImage)
                    return rep.representation(
                        using: .jpeg,
                        properties: [.compressionFactor: NSNumber(value: quality)]
                    )
                }
                if let encoded, !encoded.isEmpty, encoded.count <= maxBytes {
                    return (encoded, targetW, targetH)
                }
                quality -= 0.14
            }
        }
        return nil
    }

    public static func shouldAttachVisualFrame(
        mode: ScreenWatchMode,
        category: ScreenAppCategory,
        ocrCharCount: Int,
        frameDiffScore: Double,
        eventType: ProactiveEventType
    ) -> Bool {
        _ = eventType
        switch mode {
        case .L0, .L1:
            return false
        case .L2:
            return category.isVisualDominant
                || (ocrCharCount < lowOCRCharCountThreshold && frameDiffScore >= visualChangeL2Threshold)
        case .L3:
            return category.isVisualDominant
                || frameDiffScore >= visualChangeL3Threshold
                || ocrCharCount < lowOCRCharCountThreshold
        case .L4:
            return true
        }
    }

    public static func resolveVoiceOverride(
        isFullscreen: Bool,
        category: ScreenAppCategory,
        mode: ScreenWatchMode,
        policy: FullscreenVoicePolicy
    ) -> String {
        if mode == .L4 {
            return VoicePolicy.allowVoice.rawValue
        }
        guard isFullscreen else {
            return VoicePolicy.auto.rawValue
        }
        switch category {
        case .video:
            return policy.video
        case .game:
            return mode == .L3 ? policy.gameL3 : policy.gameL2
        default:
            return VoicePolicy.silentBubble.rawValue
        }
    }

    public static func containsErrorKeyword(_ text: String) -> Bool {
        guard !text.isEmpty else { return false }
        let lowered = text.lowercased()
        return errorKeywords.contains { lowered.contains($0) }
    }

    private static func scaledDimensions(width: Int, height: Int, maxLongEdge: Int) -> (Int, Int) {
        let longEdge = max(width, height)
        guard longEdge > maxLongEdge else { return (width, height) }
        let scale = Double(maxLongEdge) / Double(longEdge)
        return (
            max(1, Int((Double(width) * scale).rounded())),
            max(1, Int((Double(height) * scale).rounded()))
        )
    }

    private static func renderOpaqueRGB(_ image: CGImage, width: Int, height: Int) -> CGImage? {
        let colorSpace = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()
        let bitmapInfo = CGImageAlphaInfo.noneSkipLast.rawValue
        guard let context = CGContext(
            data: nil,
            width: width,
            height: height,
            bitsPerComponent: 8,
            bytesPerRow: 0,
            space: colorSpace,
            bitmapInfo: bitmapInfo
        ) else {
            return nil
        }
        let rect = CGRect(x: 0, y: 0, width: width, height: height)
        context.setFillColor(red: 1, green: 1, blue: 1, alpha: 1)
        context.fill(rect)
        context.interpolationQuality = .high
        context.draw(image, in: rect)
        return context.makeImage()
    }

    // MARK: - Configuration & Lifecycle

    public func effectiveCooldownSeconds(for mode: ScreenWatchMode? = nil) -> TimeInterval {
        let target = mode ?? screenMode
        guard let range = target.cooldownRangeSeconds else {
            return .infinity
        }
        if let override = cooldownOverrides[target] {
            return min(range.upperBound, max(range.lowerBound, override))
        }
        return target.defaultCooldownSeconds
    }

    public func setCooldownOverride(_ seconds: TimeInterval?, for mode: ScreenWatchMode) {
        guard let range = mode.cooldownRangeSeconds else { return }
        if let seconds {
            cooldownOverrides[mode] = min(range.upperBound, max(range.lowerBound, seconds))
        } else {
            cooldownOverrides.removeValue(forKey: mode)
        }
    }

    private func clearTransientFrameCache() {
        cachedOCRResult = nil
        lastLumaGrid = nil
        lastVisualTriggerWindowKey = nil
        lastVisualTriggerAt = nil
    }

    internal func setSuperModeTimingForTesting(
        silentChainDelay: TimeInterval? = nil,
        postSpeechChainDelay: TimeInterval? = nil,
        speechStartGrace: TimeInterval? = nil,
        errorBackoff: TimeInterval? = nil,
        maxSpeechDuration: TimeInterval? = nil
    ) {
        if let silentChainDelay { superModeSilentChainDelay = max(0.0, silentChainDelay) }
        if let postSpeechChainDelay { superModePostSpeechChainDelay = max(0.0, postSpeechChainDelay) }
        if let speechStartGrace { superModeSpeechStartGrace = max(0.0, speechStartGrace) }
        if let errorBackoff { superModeErrorBackoff = max(0.0, errorBackoff) }
        if let maxSpeechDuration { superModeMaxSpeechDuration = max(0.0, maxSpeechDuration) }
    }

    public func setScreenMode(_ mode: ScreenWatchMode) {
        let previous = screenMode
        screenMode = mode
        if mode != .L4 {
            cancelSuperModeChaining()
        }
        if mode == .L0 {
            cancelPollingTask()
            activationDebounceTask?.cancel()
            activationDebounceTask = nil
            pendingWelcomeBack = false
            clearTransientFrameCache()
            return
        }
        if isStarted && (previous != mode || !isPollingTimerActive) {
            restartPollingTask(for: mode)
            if mode == .L4 {
                cancelSuperModeChaining()
                scheduleSuperModeChain(delaySeconds: 0.0, reason: "l4_enter")
            }
        }
    }

    public func updateBusyState(_ state: PetBusyState) {
        let now = clock.now
        let wasSpeaking = busyState.isSpeakingEffectively(now: now, maxSpeakingSeconds: superModeMaxSpeechDuration)
        let wasBusyInL4 = isBusyForMode(.L4, now: now)
        var normalized = state
        if normalized.isSpeaking {
            if normalized.speakingStartedAt == nil {
                normalized.speakingStartedAt = wasSpeaking ? busyState.speakingStartedAt : now
            }
        } else {
            normalized.speakingStartedAt = nil
        }
        busyState = normalized

        guard screenMode == .L4 else { return }

        if isSuperModeAwaitingSpeechEnd {
            if normalized.isSpeakingEffectively(now: now, maxSpeakingSeconds: superModeMaxSpeechDuration) {
                superModeObservedSpeechStart = true
                superModeSpeechGraceTask?.cancel()
                superModeSpeechGraceTask = nil
                if isStarted && superModeSpeechWatchdogTask == nil {
                    armSuperModeSpeechWatchdog()
                }
            } else if (wasSpeaking || superModeObservedSpeechStart) && !normalized.isSpeaking {
                isSuperModeAwaitingSpeechEnd = false
                superModeObservedSpeechStart = false
                superModeSpeechGraceTask?.cancel()
                superModeSpeechGraceTask = nil
                cancelSuperModeSpeechWatchdog()
                if isStarted && !isBusyForMode(.L4, now: now) {
                    scheduleSuperModeChain(delaySeconds: superModePostSpeechChainDelay, reason: "post_speech_chain")
                }
            }
        } else if normalized.isSpeakingEffectively(now: now, maxSpeakingSeconds: superModeMaxSpeechDuration) {
            if isStarted && superModeSpeechWatchdogTask == nil {
                armSuperModeSpeechWatchdog()
            }
        } else if wasBusyInL4 && !isBusyForMode(.L4, now: now) {
            cancelSuperModeSpeechWatchdog()
            if isStarted && !isTickInFlight && superModeChainTask == nil {
                let remainingBackoff = superModeBackoffUntil.map { max(0.0, $0.timeIntervalSince(now)) } ?? 0.0
                scheduleSuperModeChain(
                    delaySeconds: max(superModePostSpeechChainDelay, remainingBackoff),
                    reason: "busy_cleared"
                )
            }
        }
    }

    public func resetLocalActivityBusyState() {
        var next = busyState
        next.isSpeaking = false
        next.speakingStartedAt = nil
        next.isUserTyping = false
        updateBusyState(next)
    }

    public func nudgeSuperModeNow() {
        guard screenMode == .L4 else { return }
        lastRejectedTriggerAt = nil
        superModeBackoffUntil = nil
        expireStaleSpeechWaitIfNeeded(now: clock.now)
        if isSuperModeAwaitingSpeechEnd && !isBusyForMode(.L4, now: clock.now) {
            isSuperModeAwaitingSpeechEnd = false
            superModeObservedSpeechStart = false
            superModeSpeechGraceTask?.cancel()
            superModeSpeechGraceTask = nil
            cancelSuperModeSpeechWatchdog()
        }
        if isStarted {
            scheduleSuperModeChain(delaySeconds: 0.0, reason: "l4_nudge")
        } else {
            superModeLastChainReason = "l4_nudge"
        }
    }

    public func updateFullscreenVoicePolicy(_ policy: FullscreenVoicePolicy) {
        fullscreenVoicePolicy = policy
    }

    public func setExcludedBundleIds(_ bundleIds: Set<String>) {
        excludedBundleIds = bundleIds
    }

    @discardableResult
    public func requestScreenCapturePermissionIfNeeded() -> Bool {
        if captureProvider.hasPermission() {
            setCaptureDegraded(false)
            return true
        }
        guard !hasRequestedPermission else {
            setCaptureDegraded(true)
            return false
        }
        hasRequestedPermission = true
        let granted = captureProvider.requestPermissionOnce()
        setCaptureDegraded(!granted)
        return granted
    }

    @discardableResult
    public func verifyAndRequestCapturePermission() async -> Bool {
        captureProvider.invalidateFilterCache()
        if await captureProvider.probeLiveCapturePermission() {
            setCaptureDegraded(false)
            return true
        }
        if !hasRequestedPermission && !captureProvider.hasPermission() {
            hasRequestedPermission = true
            let prompted = captureProvider.requestPermissionOnce()
            if prompted, await captureProvider.probeLiveCapturePermission() {
                setCaptureDegraded(false)
                return true
            }
        }
        setCaptureDegraded(true)
        return false
    }

    public func start() {
        if !isStarted {
            isStarted = true
            installNotificationObservers()
        }
        if screenMode == .L0 {
            cancelPollingTask()
            cancelSuperModeChaining()
        } else {
            restartPollingTask(for: screenMode)
            if screenMode == .L4 {
                cancelSuperModeChaining()
                scheduleSuperModeChain(delaySeconds: 0.0, reason: "l4_start")
            }
        }
    }

    public func stop() {
        isStarted = false
        cancelPollingTask()
        cancelSuperModeChaining()
        activationDebounceTask?.cancel()
        activationDebounceTask = nil
        observerBag?.invalidate()
        observerBag = nil
        clearTransientFrameCache()
    }

    public func notifyScreenWake() {
        pendingWelcomeBack = true
    }

    public func notifyScreenUnlock() {
        pendingWelcomeBack = true
    }

    public func notifyScreenSleepOrLock() {
        pendingWelcomeBack = false
        continuousWorkStartedAt = nil
        sameErrorWindowKey = nil
        sameErrorWindowSince = nil
        currentDwellGroup = .neutral
        currentDwellGroupEnteredAt = nil
        clearTransientFrameCache()
    }

    // MARK: - Sampling & Proactive Pipeline

    public func runSampleTick() async -> SampleTickOutcome {
        guard screenMode != .L0 else {
            return .disabledL0
        }

        isTickInFlight = true
        defer { isTickInFlight = false }

        let now = clock.now
        expireStaleSpeechWaitIfNeeded(now: now)
        let sampledRawApp = await contextProvider.currentFrontmostApp()
        let idleSeconds = await contextProvider.hidIdleSeconds()

        guard screenMode != .L0 else {
            return .disabledL0
        }

        let rawApp: FrontmostAppInfo
        if sampledRawApp.bundleId == PetConstants.bundleIdentifier {
            if let fallbackApp = lastFrontmostApp, fallbackApp.bundleId != PetConstants.bundleIdentifier {
                rawApp = fallbackApp
            } else {
                previousIdleSeconds = idleSeconds
                lastSampledAt = now
                return .excludedApp(bundleId: sampledRawApp.bundleId)
            }
        } else {
            rawApp = sampledRawApp
        }

        if excludedBundleIds.contains(rawApp.bundleId) {
            previousIdleSeconds = idleSeconds
            lastSampledAt = now
            return .excludedApp(bundleId: rawApp.bundleId)
        }

        let category = Self.resolveCategory(for: rawApp)
        let redactedTitle = SecretRedactor.redact(rawApp.windowTitle)
        let windowKey = WindowKey(bundleId: rawApp.bundleId, windowTitle: redactedTitle)
        let windowChanged = (lastWindowKey != windowKey)
        let elapsedSeconds = lastSampledAt.map { max(0.0, now.timeIntervalSince($0)) } ?? 0.0

        var capturedImage: CGImage?
        var frameDiffScore: Double = 0.0
        var ocrResult: OCRResult = .empty
        var ocrCacheHit = false

        let captureProfile = Self.autoCaptureProfile(for: screenMode)
        var permissionDeniedThisTick = false
        if !captureProvider.hasPermission() {
            permissionDeniedThisTick = true
            setCaptureDegraded(true)
            frameDiffScore = windowChanged ? 0.25 : 0.0
        } else {
            do {
                let frame = try await captureProvider.captureSingleFrame(maxLongEdge: captureProfile.maxLongEdge)
                capturedImage = frame
                captureCount += 1
                setCaptureDegraded(false)
                onWatchSampleTriggered?()
            } catch {
                if ScreenCaptureError.isPermissionError(error) {
                    permissionDeniedThisTick = true
                    setCaptureDegraded(true)
                }
                frameDiffScore = windowChanged ? 0.25 : 0.0
            }

            guard screenMode != .L0 else {
                return .disabledL0
            }

            if let frame = capturedImage {
                let currentGrid = FrameDiffAnalyzer.lumaGrid(from: frame)
                frameDiffScore = FrameDiffAnalyzer.diffScore(previous: lastLumaGrid, current: currentGrid)
                lastLumaGrid = currentGrid

                if let ocrSpeed = Self.ocrSpeedPolicy(mode: screenMode, category: category) {
                    if frameDiffScore < FrameDiffAnalyzer.staticFrameSkipThreshold,
                       !windowChanged,
                       let cached = cachedOCRResult
                    {
                        ocrResult = cached
                        ocrCacheHit = true
                        ocrCacheHitCount += 1
                    } else {
                        do {
                            let recognized = try await ocrProvider.recognizeText(in: frame, speed: ocrSpeed)
                            let sanitized = OCRResult(
                                text: SecretRedactor.redact(recognized.text),
                                charCount: recognized.charCount,
                                charDensity: recognized.charDensity
                            )
                            ocrResult = sanitized
                            cachedOCRResult = sanitized
                            ocrExecutionCount += 1
                        } catch {
                            ocrResult = .empty
                        }
                    }
                } else {
                    ocrResult = .empty
                }
            }
        }

        guard screenMode != .L0 else {
            return .disabledL0
        }

        let redactedAppName = SecretRedactor.redact(rawApp.appName)
        let redactedOCR = SecretRedactor.redact(ocrResult.text)
        let redactedApp = FrontmostAppInfo(
            bundleId: rawApp.bundleId,
            appName: redactedAppName,
            windowTitle: redactedTitle,
            category: category.rawValue,
            isFullscreen: rawApp.isFullscreen
        )

        sampleTickCount += 1
        lastFrameDiffScore = frameDiffScore
        lastFrontmostApp = redactedApp
        lastWindowKey = windowKey

        let perceptionPayload = ScreenPerceptionPayload(
            clientId: config.webClientId,
            capturedAt: now.timeIntervalSince1970,
            screenMode: screenMode.rawValue,
            frontmostApp: redactedApp,
            frameDiffScore: frameDiffScore,
            ocrText: redactedOCR,
            ocrCharCount: ocrResult.charCount,
            ocrCharDensity: ocrResult.charDensity,
            captureDegraded: captureDegraded,
            permissionDenied: permissionDeniedThisTick || captureDegraded
        )

        // In non-L4 modes, always post `/api/perception/screen`. In L4, defer posting so
        // an immediate self-contained `/api/proactive/trigger` merges and skips the redundant HTTP hop.
        var postedPerceptionSnapshot = false
        if screenMode != .L4 {
            _ = try? await httpClient.postJSON(
                url: config.studioURL(path: "/api/perception/screen"),
                body: perceptionPayload
            )
            postedPerceptionSnapshot = true
        }

        guard screenMode != .L0 else {
            return .disabledL0
        }

        let isReturningFromAway = pendingWelcomeBack
            || (previousIdleSeconds >= Self.welcomeBackIdleThresholdSeconds && idleSeconds < Self.welcomeBackActiveThresholdSeconds)
        let habitDuration = isReturningFromAway ? 0.0 : elapsedSeconds
        if let onHabitObservation {
            await onHabitObservation(redactedApp, redactedOCR, habitDuration, now)
        }

        let detected = detectProactiveEvent(
            now: now,
            app: redactedApp,
            category: category,
            idleSeconds: idleSeconds,
            frameDiffScore: frameDiffScore,
            hasCapturedFrame: capturedImage != nil,
            ocrText: redactedOCR,
            ocrCharCount: ocrResult.charCount,
            windowKey: windowKey
        )

        previousIdleSeconds = idleSeconds
        lastSampledAt = now

        guard let detected else {
            if !postedPerceptionSnapshot {
                _ = try? await httpClient.postJSON(
                    url: config.studioURL(path: "/api/perception/screen"),
                    body: perceptionPayload
                )
            }
            return .sampled(
                event: nil,
                frameDiffScore: frameDiffScore,
                ocrCacheHit: ocrCacheHit,
                degraded: captureDegraded
            )
        }

        let modeAtTrigger = screenMode
        guard modeAtTrigger != .L0 else {
            return .disabledL0
        }

        let cooldown = effectiveCooldownSeconds(for: modeAtTrigger)
        if cooldown > 0, let lastTrigger = lastProactiveTriggerAt {
            let sinceLast = now.timeIntervalSince(lastTrigger)
            if sinceLast < cooldown {
                if !postedPerceptionSnapshot {
                    _ = try? await httpClient.postJSON(
                        url: config.studioURL(path: "/api/perception/screen"),
                        body: perceptionPayload
                    )
                }
                return .cooldownActive(event: detected.event, remainingSeconds: cooldown - sinceLast)
            }
        }
        let rejectionGuard = (modeAtTrigger == .L4) ? superModeErrorBackoff : Self.rejectedTriggerGuardSeconds
        if let lastRejected = lastRejectedTriggerAt {
            let sinceRejected = now.timeIntervalSince(lastRejected)
            if sinceRejected < rejectionGuard {
                if !postedPerceptionSnapshot {
                    _ = try? await httpClient.postJSON(
                        url: config.studioURL(path: "/api/perception/screen"),
                        body: perceptionPayload
                    )
                }
                return .cooldownActive(
                    event: detected.event,
                    remainingSeconds: rejectionGuard - sinceRejected
                )
            }
        }

        // Local pre-upload Drop-on-Busy gate: zero upload, zero trigger, zero queue.
        if isBusyForMode(modeAtTrigger, now: now) {
            if !postedPerceptionSnapshot {
                _ = try? await httpClient.postJSON(
                    url: config.studioURL(path: "/api/perception/screen"),
                    body: perceptionPayload
                )
            }
            return .droppedBusy(event: detected.event)
        }

        let canReuseLastVision: Bool
        if (modeAtTrigger == .L4 || modeAtTrigger == .L3),
           !windowChanged,
           frameDiffScore < Self.staticVisionReuseDiffThreshold,
           let prevKey = lastVisualTriggerWindowKey,
           prevKey == windowKey,
           let prevAt = lastVisualTriggerAt,
           now.timeIntervalSince(prevAt) >= 0.0,
           now.timeIntervalSince(prevAt) <= Self.staticVisionReuseWindowSeconds
        {
            canReuseLastVision = true
        } else {
            canReuseLastVision = false
        }

        var attachmentId: String?
        let shouldAttach = Self.shouldAttachVisualFrame(
            mode: modeAtTrigger,
            category: category,
            ocrCharCount: ocrResult.charCount,
            frameDiffScore: frameDiffScore,
            eventType: detected.event
        )
        if shouldAttach && !canReuseLastVision, let frame = capturedImage {
            let encodeProfile = Self.autoCaptureProfile(for: modeAtTrigger)
            if let encoded = Self.encodeFrameJPEG(
                frame,
                maxLongEdge: encodeProfile.maxLongEdge,
                compressionFactor: encodeProfile.compressionFactor,
                maxBytes: encodeProfile.maxBytes
            ) {
                guard !isBusyForMode(modeAtTrigger, now: clock.now) else {
                    return .droppedBusy(event: detected.event)
                }
                guard screenMode != .L0 else {
                    return .disabledL0
                }
                attachmentId = await stageVisualFrame(encoded)
            }
        }

        guard screenMode != .L0 else {
            return .disabledL0
        }
        guard !isBusyForMode(modeAtTrigger, now: clock.now) else {
            return .droppedBusy(event: detected.event)
        }

        let voiceOverride = Self.resolveVoiceOverride(
            isFullscreen: redactedApp.isFullscreen,
            category: category,
            mode: modeAtTrigger,
            policy: fullscreenVoicePolicy
        )
        let triggerPayload = ProactiveTriggerPayload(
            clientId: config.webClientId,
            eventType: detected.event.rawValue,
            screenMode: modeAtTrigger.rawValue,
            eventContext: SecretRedactor.redact(String(detected.context.prefix(400))),
            attachmentId: attachmentId,
            isFullscreen: redactedApp.isFullscreen,
            voiceOverride: voiceOverride,
            frontmostCategory: category.rawValue,
            appName: redactedAppName,
            bundleId: rawApp.bundleId,
            windowTitle: redactedTitle,
            reuseLastVision: canReuseLastVision,
            frameDiffScore: frameDiffScore
        )

        var accepted = false
        var emitted = false
        var shouldSpeak = false
        var hasVisionNetError = false
        if let (status, data) = try? await httpClient.postJSON(
            url: config.studioURL(path: "/api/proactive/trigger"),
            body: triggerPayload,
            timeout: Self.proactiveTriggerTimeoutSeconds
        ), status == 200 {
            let rawText = String(decoding: data, as: UTF8.self)
            if let decoded = try? JSONDecoder().decode(ProactiveTriggerResponse.self, from: data) {
                let rawAccepted = decoded.accepted ?? false
                let rawEmitted = decoded.emitted ?? rawAccepted
                hasVisionNetError = (decoded.errorCode == "VISION_NET_ERROR")
                    || (decoded.skipReason == "VISION_NET_ERROR")
                    || (decoded.error?.contains("VISION_NET_ERROR") == true)
                    || rawText.contains("VISION_NET_ERROR")
                accepted = rawAccepted && rawEmitted && !hasVisionNetError
                emitted = accepted
                shouldSpeak = decoded.shouldSpeak ?? false
            } else if rawText.contains("VISION_NET_ERROR") {
                hasVisionNetError = true
            }
        }

        if accepted && emitted && !hasVisionNetError {
            lastProactiveTriggerAt = now
            lastRejectedTriggerAt = nil
            superModeBackoffUntil = nil
            if canReuseLastVision {
                staticVisionReuseCount += 1
            } else if attachmentId != nil {
                lastVisualTriggerWindowKey = windowKey
                lastVisualTriggerAt = now
            }
            if detected.event == .lateNight {
                lastLateNightTriggerAt = now
            }
            if detected.event == .longFocusOrStuck {
                switch detected.stuckOrigin {
                case .longFocus:
                    continuousWorkStartedAt = now
                case .errorStuck:
                    sameErrorWindowSince = now
                case .none:
                    break
                }
            }
            if modeAtTrigger == .L4 && screenMode == .L4 {
                handleSuperModeTriggerSuccess(shouldSpeak: shouldSpeak)
            }
        } else {
            lastRejectedTriggerAt = now
            if modeAtTrigger == .L4 && screenMode == .L4 {
                handleSuperModeTriggerFailure(at: now)
            }
        }

        return .triggered(
            event: detected.event,
            attachmentId: attachmentId,
            accepted: accepted,
            voiceOverride: voiceOverride
        )
    }

    // MARK: - On-Demand SSE Screen Capture Request

    public func handleScreenCaptureRequest(_ req: ScreenCaptureRequestedPayload) async -> Bool {
        guard screenMode != .L0 else {
            return false
        }
        let trimmedReqId = req.requestId.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmedReqId.isEmpty else {
            return false
        }
        guard captureProvider.hasPermission() else {
            setCaptureDegraded(true)
            await postScreenFrameFailure(requestId: trimmedReqId, errorCode: "SCREEN_PERMISSION_DENIED")
            return false
        }

        let maxEdge = max(64, min(4096, req.maxLongEdge ?? Self.defaultMaxLongEdge))
        let image: CGImage
        do {
            image = try await captureProvider.captureSingleFrame(maxLongEdge: maxEdge)
            captureCount += 1
            setCaptureDegraded(false)
            onWatchSampleTriggered?()
        } catch {
            if ScreenCaptureError.isPermissionError(error) {
                setCaptureDegraded(true)
                await postScreenFrameFailure(requestId: trimmedReqId, errorCode: "SCREEN_PERMISSION_DENIED")
            } else {
                await postScreenFrameFailure(requestId: trimmedReqId, errorCode: "SCREEN_CAPTURE_FAILED")
            }
            return false
        }

        guard screenMode != .L0 else {
            return false
        }
        guard let encoded = Self.encodeFrameJPEG(
            image,
            maxLongEdge: maxEdge,
            compressionFactor: Self.onDemandJPEGCompression,
            maxBytes: Self.defaultMaxJPEGBytes
        ) else {
            await postScreenFrameFailure(requestId: trimmedReqId, errorCode: "SCREEN_CAPTURE_FAILED")
            return false
        }

        let payload = ScreenFrameUploadPayload(
            clientId: config.webClientId,
            requestId: trimmedReqId,
            ok: true,
            errorCode: nil,
            mimeType: "image/jpeg",
            dataB64: encoded.data.base64EncodedString(),
            width: encoded.width,
            height: encoded.height
        )
        guard let (status, data) = try? await httpClient.postJSON(
            url: config.studioURL(path: "/api/perception/screen_frame"),
            body: payload
        ), status == 200 else {
            return false
        }
        if let decoded = try? JSONDecoder().decode(AcceptedResponse.self, from: data),
           let accepted = decoded.accepted
        {
            return accepted
        }
        return true
    }

    private func postScreenFrameFailure(requestId: String, errorCode: String) async {
        let payload = ScreenFrameUploadPayload(
            clientId: config.webClientId,
            requestId: requestId,
            ok: false,
            errorCode: errorCode,
            mimeType: nil,
            dataB64: nil,
            width: nil,
            height: nil
        )
        _ = try? await httpClient.postJSON(
            url: config.studioURL(path: "/api/perception/screen_frame"),
            body: payload,
            timeout: 3.0
        )
    }

    // MARK: - Private Proactive Event Detectors

    private func detectProactiveEvent(
        now: Date,
        app: FrontmostAppInfo,
        category: ScreenAppCategory,
        idleSeconds: TimeInterval,
        frameDiffScore: Double,
        hasCapturedFrame: Bool,
        ocrText: String,
        ocrCharCount: Int,
        windowKey: WindowKey
    ) -> DetectedProactive? {
        // 1. welcome_back
        let wasPendingWake = pendingWelcomeBack
        pendingWelcomeBack = false
        let returnedFromLongIdle = previousIdleSeconds >= Self.welcomeBackIdleThresholdSeconds
            && idleSeconds < Self.welcomeBackActiveThresholdSeconds
        if wasPendingWake || returnedFromLongIdle {
            resetDwellState(for: category, at: now, isActive: true)
            let reason = wasPendingWake
                ? "用户从休眠或锁屏返回，当前应用：\(app.appName)"
                : "用户离开超过 \(Int(previousIdleSeconds / 60)) 分钟后回到电脑前，当前应用：\(app.appName)"
            return DetectedProactive(event: .welcomeBack, context: reason, stuckOrigin: .none)
        }

        // Update dwell, focus, and error-stuck trackers
        let newGroup = dwellGroup(for: category)
        var sceneSwitchContext: String?
        if newGroup == .work || newGroup == .leisure {
            if currentDwellGroup != newGroup {
                if let enteredAt = currentDwellGroupEnteredAt,
                   (currentDwellGroup == .work && newGroup == .leisure) || (currentDwellGroup == .leisure && newGroup == .work)
                {
                    let dwell = now.timeIntervalSince(enteredAt)
                    if dwell >= Self.sceneSwitchDwellSeconds {
                        let minutes = Int(dwell / 60)
                        sceneSwitchContext = currentDwellGroup == .work
                            ? "持续工作约 \(minutes) 分钟后切换到了娱乐应用 \(app.appName)"
                            : "持续休闲约 \(minutes) 分钟后切换回了工作应用 \(app.appName)"
                    }
                }
                currentDwellGroup = newGroup
                currentDwellGroupEnteredAt = now
            } else if currentDwellGroupEnteredAt == nil {
                currentDwellGroupEnteredAt = now
            }
        } else {
            currentDwellGroup = .neutral
            currentDwellGroupEnteredAt = nil
        }

        var longFocusTriggered = false
        var focusMinutes = 0
        if category.isWorkCategory && idleSeconds < 120 {
            if let started = continuousWorkStartedAt {
                let elapsed = now.timeIntervalSince(started)
                if elapsed >= Self.longFocusSeconds {
                    longFocusTriggered = true
                    focusMinutes = Int(elapsed / 60)
                }
            } else {
                continuousWorkStartedAt = now
            }
        } else {
            continuousWorkStartedAt = nil
        }

        var stuckTriggered = false
        if (category == .ide || category == .terminal) && Self.containsErrorKeyword(ocrText) {
            if sameErrorWindowKey == windowKey, let since = sameErrorWindowSince {
                if now.timeIntervalSince(since) >= Self.stuckErrorDwellSeconds {
                    stuckTriggered = true
                }
            } else {
                sameErrorWindowKey = windowKey
                sameErrorWindowSince = now
            }
        } else {
            sameErrorWindowKey = nil
            sameErrorWindowSince = nil
        }

        // 2. late_night
        let (hour, minute) = clock.hourMinute(of: now)
        let minuteOfDay = hour * 60 + minute
        let inLateNightWindow = minuteOfDay >= Self.lateNightStartMinuteOfDay
            && minuteOfDay <= Self.lateNightEndMinuteOfDay
        let lateNightCooldownOk = lastLateNightTriggerAt.map {
            now.timeIntervalSince($0) >= Self.lateNightCooldownSeconds
        } ?? true
        if inLateNightWindow && idleSeconds < Self.lateNightActiveIdleThresholdSeconds && lateNightCooldownOk {
            let timeStr = String(format: "%02d:%02d", hour, minute)
            return DetectedProactive(
                event: .lateNight,
                context: "当前已到深夜 \(timeStr)，用户仍在活跃使用 \(app.appName)",
                stuckOrigin: .none
            )
        }

        // 3. scene_switch
        if let sceneSwitchContext {
            return DetectedProactive(event: .sceneSwitch, context: sceneSwitchContext, stuckOrigin: .none)
        }

        // 4. long_focus_or_stuck
        if stuckTriggered {
            return DetectedProactive(
                event: .longFocusOrStuck,
                context: "已在 \(app.appName) 同一窗口停留超过 3 分钟且屏幕持续出现报错信息",
                stuckOrigin: .errorStuck
            )
        }
        if longFocusTriggered {
            return DetectedProactive(
                event: .longFocusOrStuck,
                context: "已连续专注工作约 \(focusMinutes) 分钟，当前应用：\(app.appName)",
                stuckOrigin: .longFocus
            )
        }

        // 5. visual_change (requires an actual captured frame; never fire in degraded metadata-only mode)
        guard hasCapturedFrame else {
            return nil
        }
        switch screenMode {
        case .L2:
            if frameDiffScore >= Self.visualChangeL2Threshold
                && (category.isVisualDominant || ocrCharCount < Self.lowOCRCharCountThreshold)
            {
                let pct = Int((frameDiffScore * 100).rounded())
                return DetectedProactive(
                    event: .visualChange,
                    context: "\(app.appName) 画面出现明显视觉变化（帧差约 \(pct)%）",
                    stuckOrigin: .none
                )
            }
        case .L3:
            if frameDiffScore >= Self.visualChangeL3Threshold {
                let pct = Int((frameDiffScore * 100).rounded())
                return DetectedProactive(
                    event: .visualChange,
                    context: "\(app.appName) 高频画面变化（帧差约 \(pct)%）",
                    stuckOrigin: .none
                )
            }
        case .L4:
            let pct = Int((frameDiffScore * 100).rounded())
            return DetectedProactive(
                event: .visualChange,
                context: "\(app.appName) 超级模式连拍观察（帧差约 \(pct)%）",
                stuckOrigin: .none
            )
        case .L0, .L1:
            break
        }

        return nil
    }

    private func resetDwellState(for category: ScreenAppCategory, at now: Date, isActive: Bool) {
        let group = dwellGroup(for: category)
        currentDwellGroup = group
        currentDwellGroupEnteredAt = (group == .neutral || !isActive) ? nil : now
        continuousWorkStartedAt = (category.isWorkCategory && isActive) ? now : nil
        sameErrorWindowKey = nil
        sameErrorWindowSince = nil
    }

    private func dwellGroup(for category: ScreenAppCategory) -> DwellGroup {
        if category.isWorkCategory { return .work }
        if category.isLeisureCategory { return .leisure }
        return .neutral
    }

    private static func resolveCategory(for app: FrontmostAppInfo) -> ScreenAppCategory {
        let trimmed = app.category.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if !trimmed.isEmpty, let parsed = ScreenAppCategory(rawValue: trimmed) {
            return parsed
        }
        return AppCategoryClassifier.classify(
            bundleId: app.bundleId,
            appName: app.appName,
            windowTitle: app.windowTitle
        )
    }

    // MARK: - Private HTTP & Timer Helpers

    private func stageVisualFrame(_ encoded: (data: Data, width: Int, height: Int)) async -> String? {
        let payload = StageAttachmentPayload(
            clientId: config.webClientId,
            source: "screen_auto",
            mimeType: "image/jpeg",
            dataB64: encoded.data.base64EncodedString(),
            width: encoded.width,
            height: encoded.height
        )
        guard let (status, data) = try? await httpClient.postJSON(
            url: config.studioURL(path: "/api/attachments/stage"),
            body: payload
        ), status == 200 else {
            return nil
        }
        guard let decoded = try? JSONDecoder().decode(StageAttachmentResponse.self, from: data),
              let attId = decoded.attachmentId,
              !attId.isEmpty
        else {
            return nil
        }
        return attId
    }

    private func setCaptureDegraded(_ degraded: Bool) {
        guard captureDegraded != degraded else { return }
        captureDegraded = degraded
        onCaptureDegradedChanged?(degraded)
    }

    private func cancelPollingTask() {
        pollingTask?.cancel()
        pollingTask = nil
    }

    private func restartPollingTask(for mode: ScreenWatchMode) {
        cancelPollingTask()
        guard let interval = mode.pollIntervalSeconds, interval > 0 else { return }
        let sleepNanos = UInt64(interval * 1_000_000_000)
        pollingTask = Task { [weak self] in
            while !Task.isCancelled {
                do {
                    try await Task.sleep(nanoseconds: sleepNanos)
                } catch {
                    break
                }
                guard !Task.isCancelled, let self else { break }
                await self.runScheduledTickIfIdle()
            }
        }
    }

    private func isBusyForMode(_ mode: ScreenWatchMode, now: Date) -> Bool {
        let quiet: TimeInterval = (mode == .L4) ? 0.0 : 12.0
        return busyState.isBusy(now: now, quietSeconds: quiet, maxSpeakingSeconds: superModeMaxSpeechDuration)
    }

    private func cancelSuperModeSpeechWatchdog() {
        superModeAwaitingSpeechGeneration &+= 1
        superModeSpeechWatchdogTask?.cancel()
        superModeSpeechWatchdogTask = nil
        superModeAwaitingSpeechStartedAt = nil
    }

    private func armSuperModeSpeechWatchdog() {
        cancelSuperModeSpeechWatchdog()
        guard superModeMaxSpeechDuration > 0 else { return }
        superModeAwaitingSpeechStartedAt = clock.now
        guard isStarted, screenMode == .L4 else { return }
        let generation = superModeAwaitingSpeechGeneration
        let watchdogNanos = UInt64(max(0.0, superModeMaxSpeechDuration) * 1_000_000_000)
        superModeSpeechWatchdogTask = Task { [weak self] in
            if watchdogNanos > 0 {
                do {
                    try await Task.sleep(nanoseconds: watchdogNanos)
                } catch {
                    return
                }
            }
            guard !Task.isCancelled, let self else { return }
            await self.handleSuperModeSpeechWatchdogExpired(generation: generation)
        }
    }

    private func expireStaleSpeechWaitIfNeeded(now: Date) {
        guard superModeMaxSpeechDuration > 0 else { return }
        let speakingExpired = busyState.isSpeaking
            && !busyState.isSpeakingEffectively(now: now, maxSpeakingSeconds: superModeMaxSpeechDuration)
        let awaitingExpired = isSuperModeAwaitingSpeechEnd
            && superModeAwaitingSpeechStartedAt.map { now.timeIntervalSince($0) >= superModeMaxSpeechDuration } == true
        guard speakingExpired || awaitingExpired else { return }
        if speakingExpired {
            busyState.isSpeaking = false
            busyState.speakingStartedAt = nil
        }
        if awaitingExpired {
            isSuperModeAwaitingSpeechEnd = false
            superModeObservedSpeechStart = false
            superModeSpeechGraceTask?.cancel()
            superModeSpeechGraceTask = nil
        }
        cancelSuperModeSpeechWatchdog()
    }

    private func cancelSuperModeChaining() {
        superModeChainGeneration &+= 1
        superModeChainTask?.cancel()
        superModeChainTask = nil
        superModeSpeechGraceTask?.cancel()
        superModeSpeechGraceTask = nil
        cancelSuperModeSpeechWatchdog()
        isSuperModeAwaitingSpeechEnd = false
        superModeObservedSpeechStart = false
        superModeBackoffUntil = nil
    }

    private func handleSuperModeTriggerSuccess(shouldSpeak: Bool) {
        superModeChainTask?.cancel()
        superModeChainTask = nil
        superModeSpeechGraceTask?.cancel()
        superModeSpeechGraceTask = nil

        if shouldSpeak {
            isSuperModeAwaitingSpeechEnd = true
            superModeObservedSpeechStart = busyState.isSpeakingEffectively(
                now: clock.now,
                maxSpeakingSeconds: superModeMaxSpeechDuration
            )
            superModeLastChainReason = "await_speech_end"
            armSuperModeSpeechWatchdog()
            if isStarted && !superModeObservedSpeechStart {
                superModeChainGeneration &+= 1
                let generation = superModeChainGeneration
                let graceNanos = UInt64(max(0.0, superModeSpeechStartGrace) * 1_000_000_000)
                superModeSpeechGraceTask = Task { [weak self] in
                    if graceNanos > 0 {
                        do {
                            try await Task.sleep(nanoseconds: graceNanos)
                        } catch {
                            return
                        }
                    }
                    guard !Task.isCancelled, let self else { return }
                    await self.handleSuperModeSpeechGraceExpired(generation: generation)
                }
            }
        } else {
            cancelSuperModeSpeechWatchdog()
            isSuperModeAwaitingSpeechEnd = false
            superModeObservedSpeechStart = false
            superModeLastChainReason = "silent_chain"
            if isStarted {
                scheduleSuperModeChain(delaySeconds: superModeSilentChainDelay, reason: "silent_chain")
            }
        }
    }

    private func handleSuperModeTriggerFailure(at now: Date) {
        superModeChainTask?.cancel()
        superModeChainTask = nil
        superModeSpeechGraceTask?.cancel()
        superModeSpeechGraceTask = nil
        cancelSuperModeSpeechWatchdog()
        isSuperModeAwaitingSpeechEnd = false
        superModeObservedSpeechStart = false
        superModeBackoffUntil = now.addingTimeInterval(superModeErrorBackoff)
        superModeLastChainReason = "error_backoff"
        if isStarted {
            scheduleSuperModeChain(delaySeconds: superModeErrorBackoff, reason: "error_backoff")
        }
    }

    private func handleSuperModeSpeechGraceExpired(generation: UInt64) {
        guard generation == superModeChainGeneration,
              isStarted,
              screenMode == .L4,
              isSuperModeAwaitingSpeechEnd,
              !superModeObservedSpeechStart,
              !busyState.isSpeakingEffectively(now: clock.now, maxSpeakingSeconds: superModeMaxSpeechDuration)
        else {
            return
        }
        superModeSpeechGraceTask = nil
        cancelSuperModeSpeechWatchdog()
        isSuperModeAwaitingSpeechEnd = false
        scheduleSuperModeChain(delaySeconds: 0.0, reason: "speech_start_grace_fallback")
    }

    private func handleSuperModeSpeechWatchdogExpired(generation: UInt64) {
        guard generation == superModeAwaitingSpeechGeneration,
              isStarted,
              screenMode == .L4,
              isSuperModeAwaitingSpeechEnd || busyState.isSpeaking
        else {
            return
        }
        superModeSpeechWatchdogTask = nil
        superModeAwaitingSpeechStartedAt = nil
        superModeSpeechGraceTask?.cancel()
        superModeSpeechGraceTask = nil
        isSuperModeAwaitingSpeechEnd = false
        superModeObservedSpeechStart = false
        if busyState.isSpeaking {
            busyState.isSpeaking = false
            busyState.speakingStartedAt = nil
        }
        if !isTickInFlight && !isBusyForMode(.L4, now: clock.now) {
            scheduleSuperModeChain(delaySeconds: 0.0, reason: "speech_watchdog_timeout")
        }
    }

    private func scheduleSuperModeChain(delaySeconds: TimeInterval, reason: String) {
        guard isStarted, screenMode == .L4 else { return }
        superModeChainTask?.cancel()
        superModeChainGeneration &+= 1
        let generation = superModeChainGeneration
        superModeLastChainReason = reason
        let sleepNanos = UInt64(max(0.0, delaySeconds) * 1_000_000_000)
        superModeChainTask = Task { [weak self] in
            if sleepNanos > 0 {
                do {
                    try await Task.sleep(nanoseconds: sleepNanos)
                } catch {
                    return
                }
            }
            guard !Task.isCancelled, let self else { return }
            await self.runSuperModeChainedTick(generation: generation)
        }
    }

    private func runSuperModeChainedTick(generation: UInt64) async {
        guard generation == superModeChainGeneration else { return }
        superModeChainTask = nil
        expireStaleSpeechWaitIfNeeded(now: clock.now)
        guard isStarted,
              screenMode == .L4,
              !isTickInFlight,
              !isSuperModeAwaitingSpeechEnd,
              !isBusyForMode(.L4, now: clock.now)
        else {
            return
        }
        _ = await runSampleTick()
    }

    private func runScheduledTickIfIdle() async {
        guard isStarted, screenMode != .L0, !isTickInFlight else { return }
        expireStaleSpeechWaitIfNeeded(now: clock.now)
        if screenMode == .L4 {
            if isSuperModeAwaitingSpeechEnd
                || isBusyForMode(.L4, now: clock.now)
                || superModeChainTask != nil
            {
                return
            }
            if let backoffUntil = superModeBackoffUntil, clock.now < backoffUntil {
                return
            }
        }
        _ = await runSampleTick()
    }

    private func handleApplicationActivated() {
        captureProvider.invalidateFilterCache()
        scheduleActivationSample()
    }

    private func scheduleActivationSample() {
        guard isStarted, screenMode != .L0 else { return }
        activationDebounceTask?.cancel()
        let delay = Self.activationDebounceNanoseconds
        activationDebounceTask = Task { [weak self] in
            do {
                try await Task.sleep(nanoseconds: delay)
            } catch {
                return
            }
            guard !Task.isCancelled, let self else { return }
            await self.runScheduledTickIfIdle()
        }
    }

    private func installNotificationObservers() {
        observerBag?.invalidate()
        let bag = NotificationObserverBag()
        let workspaceCenter = NSWorkspace.shared.notificationCenter
        let distributedCenter = DistributedNotificationCenter.default()

        bag.add(
            center: workspaceCenter,
            token: workspaceCenter.addObserver(
                forName: NSWorkspace.didActivateApplicationNotification,
                object: nil,
                queue: nil
            ) { [weak self] _ in
                Task { [weak self] in
                    await self?.handleApplicationActivated()
                }
            }
        )
        bag.add(
            center: workspaceCenter,
            token: workspaceCenter.addObserver(
                forName: NSWorkspace.screensDidSleepNotification,
                object: nil,
                queue: nil
            ) { [weak self] _ in
                Task { [weak self] in
                    await self?.notifyScreenSleepOrLock()
                }
            }
        )
        bag.add(
            center: workspaceCenter,
            token: workspaceCenter.addObserver(
                forName: NSWorkspace.screensDidWakeNotification,
                object: nil,
                queue: nil
            ) { [weak self] _ in
                Task { [weak self] in
                    await self?.notifyScreenWake()
                }
            }
        )
        bag.add(
            center: distributedCenter,
            token: distributedCenter.addObserver(
                forName: Notification.Name("com.apple.screenIsLocked"),
                object: nil,
                queue: nil
            ) { [weak self] _ in
                Task { [weak self] in
                    await self?.notifyScreenSleepOrLock()
                }
            }
        )
        bag.add(
            center: distributedCenter,
            token: distributedCenter.addObserver(
                forName: Notification.Name("com.apple.screenIsUnlocked"),
                object: nil,
                queue: nil
            ) { [weak self] _ in
                Task { [weak self] in
                    await self?.notifyScreenUnlock()
                }
            }
        )

        observerBag = bag
    }
}
