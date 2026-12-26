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

    // Title or display-name matches alone must never authorize audio.
    static func knownPlayer(_ bundle: String) -> Bool {
        videoBundlePrefixes.contains(bundle.lowercased())
    }

    static func knownBrowser(_ bundle: String) -> Bool {
        browserBundlePrefixes.contains(bundle.lowercased())
    }

    private static func classifyBrowserTitle(_ title: String) -> ScreenAppCategory {
        guard !title.isEmpty,
              !["bilibili", "哔哩哔哩", "youtube", "b站", "西瓜视频", "优酷", "腾讯视频"].contains(title),
              !containsAny(title, ["搜索", "搜尋", "首页", "首頁", "search results", " - search", " - home"])
        else { return .browser }
        if title.range(of: #"第\s*[0-9一二三四五六七八九十百]+\s*[集话話]"#, options: .regularExpression) != nil {
            return .video
        }

        if containsAny(title, [
            "bilibili", "哔哩哔哩", "youtube", "netflix", "twitch", "niconico",
            "iqiyi", "爱奇艺", "youku", "优酷", "腾讯视频", "disney+", "crunchyroll",
            "vimeo", "prime video", "douyu", "斗鱼", "huya", "虎牙", "acfun",
            "tiktok", "抖音", "bangumi", "西瓜视频", "b站",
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
        selfPID: Int32 = ProcessInfo.processInfo.processIdentifier,
        excludedBundleIds: Set<String> = []
    ) -> [ShareableAppDescriptor] {
        apps.filter { app in
            let matchesBundle = !selfBundleId.isEmpty && app.bundleIdentifier == selfBundleId
            let matchesPID = app.processID == selfPID
            return matchesBundle || matchesPID || excludedBundleIds.contains(app.bundleIdentifier)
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
        public let displayID: CGDirectDisplayID?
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
            self.displayID = nil
            self.quartzFrame = quartzFrame
            self.topMenuOrNotchInset = topMenuOrNotchInset
            self.bottomDockInset = bottomDockInset
            self.safeAreaTop = safeAreaTop
        }

        public init(appKitFrame frame: CGRect, visibleFrame: CGRect, safeAreaTop: CGFloat, primaryHeight: CGFloat,
                    displayID: CGDirectDisplayID? = nil) {
            self.displayID = displayID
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
                    primaryHeight: primaryHeight,
                    displayID: (screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber)?.uint32Value
                )
            }
            return (pid, bundleId, appName, quartzMetrics)
        }

        let (windowTitle, isFullscreen, windowID, displayID) = Self.inspectFrontmostWindow(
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
            isFullscreen: isFullscreen,
            localProcessID: appSnapshot.pid,
            localWindowID: windowID,
            localDisplayID: displayID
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
    ) -> (title: String, isFullscreen: Bool, windowID: UInt32?, displayID: UInt32?) {
        guard pid > 0,
              let rawList = CGWindowListCopyWindowInfo(
                  [.optionOnScreenOnly, .excludeDesktopElements],
                  kCGNullWindowID
              ) as? [[String: Any]]
        else {
            return ("", false, nil, nil)
        }

        return frontmostWindow(in: rawList, pid: pid, screens: screens)
    }

    static func frontmostWindow(
        in rawList: [[String: Any]],
        pid: pid_t,
        screens: [ScreenQuartzMetrics]
    ) -> (title: String, isFullscreen: Bool, windowID: UInt32?, displayID: UInt32?) {
        guard pid > 0, !screens.isEmpty, screens.allSatisfy({
            let frame = $0.quartzFrame
            return !frame.isNull && !frame.isInfinite && !frame.isEmpty && frame.minX.isFinite && frame.minY.isFinite
                && frame.maxX.isFinite && frame.maxY.isFinite
        }) else { return ("", false, nil, nil) }

        for info in rawList {
            let ownerPID = (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value ?? -1
            guard ownerPID == pid else { continue }

            let layer = (info[kCGWindowLayer as String] as? NSNumber)?.intValue ?? -1
            guard layer == 0 else { continue }

            let alpha = (info[kCGWindowAlpha as String] as? NSNumber)?.doubleValue ?? 1.0
            guard alpha > 0.01 else { continue }

            var bounds = CGRect.zero
            guard let boundsDict = info[kCGWindowBounds as String] as? NSDictionary,
                  CGRectMakeWithDictionaryRepresentation(boundsDict, &bounds),
                  !bounds.isNull, !bounds.isInfinite, bounds.minX.isFinite, bounds.minY.isFinite,
                  bounds.maxX.isFinite, bounds.maxY.isFinite
            else { return ("", false, nil, nil) }
            guard bounds.width >= 32, bounds.height >= 32 else { continue }

            // Chrome can leave a layer-zero transition window wholly outside
            // the displays. Edge contact is not visible. Even a one-pixel
            // intersection binds us to that window, regardless of its title.
            var best: ScreenQuartzMetrics?
            var bestArea: CGFloat = 0
            for screen in screens {
                let overlap = screen.quartzFrame.intersection(bounds)
                guard !overlap.isNull, !overlap.isEmpty else { continue }
                let area = overlap.width * overlap.height
                if area > bestArea {
                    best = screen
                    bestArea = area
                }
            }
            guard let screen = best else { continue }
            let title = (info[kCGWindowName as String] as? String ?? "")
                .trimmingCharacters(in: .whitespacesAndNewlines)
            let windowID = (info[kCGWindowNumber as String] as? NSNumber)?.uint32Value
            return (title, isWindowFullscreen(windowBounds: bounds, screens: [screen]), windowID, screen.displayID)
        }

        return ("", false, nil, nil)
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
    func captureSingleFrame(maxLongEdge: Int, displayID: UInt32?) async throws -> CGImage
    func invalidateFilterCache()
    func setExcludedBundleIds(_ ids: Set<String>)
}

public extension ScreenCaptureProviderProtocol {
    func probeLiveCapturePermission() async -> Bool {
        hasPermission()
    }

    func captureSingleFrame(maxLongEdge: Int, displayID: UInt32?) async throws -> CGImage {
        try await captureSingleFrame(maxLongEdge: maxLongEdge)
    }
    func invalidateFilterCache() {}
    func setExcludedBundleIds(_ ids: Set<String>) {}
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
    private let permissionRequester: @Sendable () -> Bool
    private let targetLoader: (@Sendable () async throws -> ShareableFilterTarget)?
    private let frameCapturer: (@Sendable (ShareableFilterTarget, Int) async throws -> CGImage)?
    private var workspaceObserver: (any NSObjectProtocol)?

    private var excludedBundles: Set<String> = []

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
        permissionRequester: @escaping @Sendable () -> Bool = { CGRequestScreenCaptureAccess() },
        targetLoader: (@Sendable () async throws -> ShareableFilterTarget)? = nil,
        frameCapturer: (@Sendable (ShareableFilterTarget, Int) async throws -> CGImage)? = nil,
        observeWorkspaceActivation: Bool = true
    ) {
        self.filterCacheTTL = max(0.0, filterCacheTTL)
        self.clock = clock
        self.permissionChecker = permissionChecker
        self.permissionRequester = permissionRequester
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
        if hasPermission() { return true }
        let shouldPrompt = lock.withLock { () -> Bool in
            if hasRequested { return false }
            hasRequested = true
            return true
        }
        guard shouldPrompt else {
            return hasPermission()
        }
        return permissionRequester() || hasPermission()
    }

    public func setExcludedBundleIds(_ ids: Set<String>) {
        lock.withLock {
            guard excludedBundles != ids else { return }
            excludedBundles = ids
            invalidateFilterCacheLocked()
        }
    }

    public func invalidateFilterCache() {
        lock.withLock { invalidateFilterCacheLocked() }
    }

    private func invalidateFilterCacheLocked() {
        cacheGeneration &+= 1
        cachedTarget = nil
        cachedTargetAt = nil
        _filterCacheInvalidationCount += 1
    }

    private func resolveTarget(displayID: UInt32? = nil) async throws -> ShareableFilterTarget {
        let now = clock.now
        let cachedLookup: (target: ShareableFilterTarget?, generation: UInt64) = lock.withLock {
            if let existing = cachedTarget,
               existing.displayID == (displayID ?? CGMainDisplayID()) || (displayID == nil && targetLoader != nil),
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
            loaded = try await Self.loadSystemTarget(exclusions: lock.withLock { excludedBundles }, displayID: displayID)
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

    private static func loadSystemTarget(exclusions: Set<String>, displayID: UInt32?) async throws -> ShareableFilterTarget {
        let content: SCShareableContent
        do {
            content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
        } catch {
            if ScreenCaptureError.isPermissionError(error) {
                throw ScreenCaptureError.permissionDenied
            }
            throw ScreenCaptureError.captureFailed(error.localizedDescription)
        }

        let targetID = displayID ?? CGMainDisplayID()
        guard let display = content.displays.first(where: { $0.displayID == targetID }) else {
            throw ScreenCaptureError.noDisplayAvailable
        }

        let descriptors = content.applications.map {
            ScreenCaptureFilterHelper.ShareableAppDescriptor(
                bundleIdentifier: $0.bundleIdentifier,
                processID: $0.processID
            )
        }
        let excludedDescriptors = ScreenCaptureFilterHelper.excludedApplications(from: descriptors, excludedBundleIds: exclusions)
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
        try await captureSingleFrame(maxLongEdge: maxLongEdge, displayID: nil)
    }

    public func captureSingleFrame(maxLongEdge: Int, displayID: UInt32?) async throws -> CGImage {
        guard hasPermission() else {
            throw ScreenCaptureError.permissionDenied
        }

        let target = try await resolveTarget(displayID: displayID)
        guard displayID == nil || target.displayID == displayID else { throw ScreenCaptureError.noDisplayAvailable }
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
    func recognizeText(in image: CGImage, speed: OCRRecognitionSpeed, regionOfInterest: CGRect?) async throws -> OCRResult
}

public extension OCRProviderProtocol {
    func recognizeText(in image: CGImage, speed: OCRRecognitionSpeed) async throws -> OCRResult {
        _ = speed
        return try await recognizeText(in: image)
    }

    func recognizeText(
        in image: CGImage,
        speed: OCRRecognitionSpeed,
        regionOfInterest: CGRect?
    ) async throws -> OCRResult {
        _ = regionOfInterest
        return try await recognizeText(in: image, speed: speed)
    }
}

public struct VisionOCRProvider: OCRProviderProtocol {
    public static let recognitionLanguages: [String] = ["zh-Hans", "zh-Hant", "ja-JP", "en-US"]
    public static let minimumConfidence: Float = 0.45
    public static let maxCharacters = 2000

    public init() {}

    public func recognizeText(in image: CGImage) async throws -> OCRResult {
        try await recognizeText(in: image, speed: .accurate, regionOfInterest: nil)
    }

    public func recognizeText(in image: CGImage, speed: OCRRecognitionSpeed) async throws -> OCRResult {
        try await recognizeText(in: image, speed: speed, regionOfInterest: nil)
    }

    public func recognizeText(
        in image: CGImage,
        speed: OCRRecognitionSpeed,
        regionOfInterest: CGRect?
    ) async throws -> OCRResult {
        try await Task.detached(priority: .utility) {
            try autoreleasepool {
                let request = VNRecognizeTextRequest()
                request.recognitionLevel = (speed == .fast) ? .fast : .accurate
                request.recognitionLanguages = Self.recognitionLanguages
                request.usesLanguageCorrection = (speed == .accurate)
                if let roi = regionOfInterest {
                    request.regionOfInterest = roi
                }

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
                let roiAreaScale: Double
                if let roi = regionOfInterest, roi.width > 0, roi.height > 0 {
                    roiAreaScale = Double(roi.width * roi.height)
                } else {
                    roiAreaScale = 1.0
                }
                let areaUnits = max(1.0, Double(image.width * image.height) * roiAreaScale / 100_000.0)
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
    var precedingFrames: [InlinePriorScreenFrame]? = nil
    let clientId: String
    let source: String
    let mimeType: String
    let dataB64: String
    let width: Int
    let height: Int

    enum CodingKeys: String, CodingKey {
        case clientId = "client_id"
        case source
        case precedingFrames = "preceding_frames"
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
    let nextLookSeconds: Double?
    let error: String?
    let errorCode: String?

    enum CodingKeys: String, CodingKey {
        case ok
        case accepted
        case emitted
        case shouldSpeak = "should_speak"
        case skipReason = "skip_reason"
        case nextLookSeconds = "next_look_s"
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
    public static let videoSubtitleOCRRegion = CGRect(x: 0.04, y: 0.0, width: 0.92, height: 0.28)
    public static let l3VideoSubtitleOCRCooldownSeconds: TimeInterval = 2.5
    private static let subtitleLifetime: TimeInterval = 6
    private static let l3IdleInterval: TimeInterval = 4
    private static let l3TextRefresh: TimeInterval = 20
    private static let l3FrameLifetime: TimeInterval = 30 // Studio screen_auto upload limit
    private static let l3PriorRetainLimit: Int = 2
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
        let processID: Int32?
        let windowID: UInt32?
        let displayID: UInt32?

        init(_ app: FrontmostAppInfo) {
            bundleId = app.bundleId
            windowTitle = SecretRedactor.redact(app.windowTitle)
            processID = app.localProcessID
            windowID = app.localWindowID
            displayID = app.localDisplayID
        }
    }

    private struct WindowIdentity: Equatable {
        let window: WindowKey
        let titleHash: Int
        init(_ app: FrontmostAppInfo) {
            window = WindowKey(app)
            titleHash = app.windowTitle.hashValue
        }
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
    private let audioCaptionEngine: any VideoAudioCaptionEngineProtocol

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

    private typealias EncodedFrame = (data: Data, width: Int, height: Int)
    private struct L3Sample {
        let time: Date
        let image: EncodedFrame
        let grid: [UInt8]
        var isPrior: Bool = false
    }

    public private(set) var l3Budget: L3ObservationBudget = .standard
    public private(set) var l3VideoAudioCaptionEnabled: Bool = false
    public private(set) var l3SampleInterval = ScreenWatchMode.L3.pollIntervalSeconds!
    private(set) var l3ModelProfile: String?
    private var l3Samples: [L3Sample] = []
    private var l3HasPendingChange: Bool = false
    private var l3Baseline: [UInt8]?
    private var l3WindowTitleHash: Int?
    private var l3NextLook: Date?
    private var l3Trigger: Task<SampleTickOutcome, Never>?
    private var videoOCRTask: Task<Void, Never>?
    private var videoOCRTaskGeneration: UInt64 = 0
    private var l3PendingSubtitleChange: Bool = false
    private var l3Scope: String?
    // Already revoked. The opaque ID can only be used to stop an audible tail.
    private var finishingL3Scope: String?
    private var scopeWatch: Task<Void, Never>?
    private var browserGrant: WindowIdentity?
    private var captionWake: Task<Void, Never>?
    private var captionWaiting = false
    private var captionJoin: (deadline: Date, version: UInt64)?
    private var visualJoinDeadline: Date?
    private var needsCaptionWake: Bool { captionWaiting || visualJoinDeadline != nil }
    private static let segmentWaitLimit = VideoAudioCaptionEngine.maxSegmentSeconds + 0.2
    private static let combinedWaitLimit: TimeInterval = 6
    private var l3RejectionGuard = ScreenPerceptionEngine.rejectedTriggerGuardSeconds
    private var subtitleGrid: [UInt8]?
    private var l3Credits = 2.0
    private var l3CreditAt: Date?

    internal var l3HistoryCount: Int { l3Samples.count }
    internal var l3AvailableCredits: Double { l3Credits }
    internal var hasPendingL3VideoOCRTask: Bool { videoOCRTask != nil }
    private var captureGeneration: UInt64 = 0
    private var screenLocked = false
    private var displaySleeping = false
    private var suspended: Bool { screenLocked || displaySleeping }
    private var lastSampledAt: Date?
    private var lastWindowKey: WindowKey?
    private var lastLumaGrid: [UInt8]?
    private var cachedOCRResult: OCRResult?
    private var lastOCRAt: Date?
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
        onCaptureDegradedChanged: (@Sendable (Bool) -> Void)? = nil,
        videoAudioCaptionEngine: (any VideoAudioCaptionEngineProtocol)? = nil
    ) {
        self.config = config
        self.httpClient = httpClient
        self.contextProvider = contextProvider
        self.captureProvider = captureProvider
        self.ocrProvider = ocrProvider
        self.clock = clock
        self.audioCaptionEngine = videoAudioCaptionEngine ?? VideoAudioCaptionEngine(
            asrClient: LocalVideoASRClient(baseURL: config.videoASRBaseURL, studioBaseURL: config.studioBaseURL),
            clock: clock
        )
        self.screenMode = initialMode
        self.fullscreenVoicePolicy = fullscreenVoicePolicy
        self.excludedBundleIds = excludedBundleIds
        captureProvider.setExcludedBundleIds(excludedBundleIds)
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
        guard isFullscreen else {
            return VoicePolicy.auto.rawValue
        }
        switch category {
        case .video:
            return policy.video
        case .game:
            return (mode == .L3 || mode == .L4) ? policy.gameL3 : policy.gameL2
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

    public func setL3Budget(_ budget: L3ObservationBudget) {
        guard budget != l3Budget else { return }
        refillL3Credits(at: clock.now)
        l3Budget = budget
    }

    public func setL3ModelProfile(_ profile: String) async {
        guard l3ModelProfile != profile else { return }
        l3ModelProfile = profile
        if screenMode == .L3 {
            browserGrant = nil
            await clearTransientFrameCache()
        }
    }

    public func setL3VideoAudioCaptionEnabled(_ enabled: Bool) async {
        guard enabled != l3VideoAudioCaptionEnabled else { return }
        l3VideoAudioCaptionEnabled = enabled
        if !enabled {
            browserGrant = nil
            if screenMode == .L3 { clearTransientFrameCacheLocally() }
            await audioCaptionEngine.setCaptionWakeHandler(nil)
            await audioCaptionEngine.invalidateAndClear()
        } else {
            await audioCaptionEngine.setCaptionWakeHandler { [weak self] in
                await self?.wakeForCaption()
            }
        }
    }

    // Browser audio is process-wide. A title is only a visual hint. Require
    // a fresh, explicit selection, scoped to this exact foreground window.
    public func authorizeCurrentBrowserAudio() async -> Bool {
        let generation = captureGeneration
        let app = await contextProvider.currentFrontmostApp()
        guard generation == captureGeneration, !suspended, screenMode == .L3,
              l3VideoAudioCaptionEnabled, captureProvider.hasPermission(),
              AppCategoryClassifier.knownBrowser(app.bundleId),
              !excludedBundleIds.contains(app.bundleId), (app.localProcessID ?? 0) > 0,
              app.localWindowID != nil, app.localDisplayID != nil,
              !app.windowTitle.isEmpty,
              Self.resolveCategory(for: app) == .video
        else { return false }
        browserGrant = WindowIdentity(app)
        scheduleActivationSample()
        return true
    }

    private func wakeForCaption() {
        guard isStarted, screenMode == .L3, l3VideoAudioCaptionEnabled, !suspended else { return }
        captionWaiting = true
        scheduleCaptionWake()
    }

    // A single coalesced local wake-up. It never bypasses the normal tick,
    // so a waiting caption cannot create an extra credit or parallel request.
    private func scheduleCaptionWake() {
        captionWake?.cancel()
        captionWake = nil
        guard needsCaptionWake, isStarted, screenMode == .L3, !suspended, l3Trigger == nil else { return }
        let now = clock.now
        refillL3Credits(at: now)
        // Spend the last credit only after closely spaced ASR completions merge.
        // With both credits full, one audio packet suffices for the first wake.
        let debounce = !isTickInFlight && l3Credits >= 2 ? 0.02 : 0.08
        let delay = max(debounce, (1 - l3Credits) * 60 / Double(l3Budget.rawValue),
                        l3NextLook?.timeIntervalSince(now) ?? 0,
                        lastRejectedTriggerAt?.addingTimeInterval(l3RejectionGuard).timeIntervalSince(now) ?? 0)
        let generation = captureGeneration
        captionWake = Task { [weak self] in
            do { try await Task.sleep(for: .seconds(delay)) } catch { return }
            await self?.runCaptionWake(generation: generation)
        }
    }

    private func runCaptionWake(generation: UInt64) async {
        guard !Task.isCancelled, captureGeneration == generation, needsCaptionWake else { return }
        captionWake = nil
        // Recheck the local buffer without capturing frames or sending HTTP
        // heartbeats on every wake. A short tail may vanish without an ASR callback.
        if captionJoin != nil || visualJoinDeadline != nil,
           let app = lastFrontmostApp, let hash = l3WindowTitleHash {
            let snap = await audioCaptionEngine.peekSnapshot(
                forGeneration: generation, bundleId: app.bundleId, appName: app.appName,
                titleHash: hash, now: clock.now
            )
            guard !Task.isCancelled, generation == captureGeneration, needsCaptionWake,
                  l3Trigger == nil, captionWake == nil else { return }
            refillL3Credits(at: clock.now)
            let waitingForASR = !snap.hasNewCaption && snap.hasSustainedSpeech && l3Credits < 2
                && (visualJoinDeadline.map { clock.now < $0 } ?? false)
            if waitingForASR || shouldJoinCaption(snap, at: clock.now) {
                scheduleCaptionWake()
                return
            }
        }
        if isTickInFlight {
            scheduleCaptionWake()
        } else {
            await runScheduledTickIfIdle()
        }
    }

    // Spending the last credit mid-utterance can leave its suffix behind a
    // 10–30 s refill. Hold at most one additional local segment, anchored to
    // the first unacknowledged cut. Repeated ASR completions cannot extend it.
    private func shouldJoinCaption(_ snapshot: VideoAudioCaptionSnapshot, at now: Date) -> Bool {
        guard snapshot.hasNewCaption, let newest = snapshot.entries.last else {
            captionJoin = nil
            return false
        }
        guard l3Credits >= 1, l3Credits < 2, l3Trigger == nil else { return false }
        // A forced split can produce another tiny overlapping fragment before
        // a genuine pause. Only protect that re-cut during an existing join.
        let briefRecut = captionJoin != nil && snapshot.entries.dropLast().last.map {
            $0.secondsAgo - newest.secondsAgo <= VideoAudioCaptionEngine.minFlushedTotalSeconds
        } == true
        let awaitingOnset = (snapshot.endsMidSpeech || briefRecut)
            && newest.secondsAgo < VideoAudioCaptionEngine.silenceFlushSeconds
        guard snapshot.hasPendingSpeech || awaitingOnset else { return false }
        if captionJoin == nil {
            // With 2/3 groups per minute a suffix may expire before the
            // next refill. Let one more cut through. At 6/min include the
            // time already spent deferring motion in the total wait.
            let suffixLimit = now.addingTimeInterval(Self.segmentWaitLimit - newest.secondsAgo)
            let visualLimit = l3Budget == .responsive
                ? visualJoinDeadline?.addingTimeInterval(Self.combinedWaitLimit - Self.segmentWaitLimit) : nil
            captionJoin = (min(suffixLimit, visualLimit ?? suffixLimit), snapshot.version)
        }
        guard let join = captionJoin else { return false }
        if snapshot.endsMidSpeech && snapshot.version != join.version { return false }
        // A short grace is only for an observed pause or an already submitted
        // ASR. Continuous speech cannot keep extending this limit.
        let grace = l3Budget == .responsive && snapshot.hasClosingSpeech ? 0.45 : 0
        return now < join.deadline.addingTimeInterval(grace)
    }

    // A pair of observations can be close together. Switching windows, modes
    // or providers must not mint additional upload credit.
    private func refillL3Credits(at now: Date) {
        let elapsed = max(0, now.timeIntervalSince(l3CreditAt ?? now))
        l3Credits = min(2, l3Credits + elapsed * Double(l3Budget.rawValue) / 60)
        l3CreditAt = now
    }

    private func cancelVideoSubtitleOCR() {
        videoOCRTaskGeneration &+= 1
        videoOCRTask?.cancel()
        videoOCRTask = nil
        l3PendingSubtitleChange = false
    }

    private func resetL3Samples(switchingTo bundleID: String? = nil) {
        l3Trigger?.cancel()
        scopeWatch?.cancel()
        scopeWatch = nil
        // Revoke every observation immediately. Only an ordinary foreground
        // switch permits the player to finish audio it already started.
        let windowChanged = bundleID.map {
            !$0.isEmpty && $0 != PetConstants.bundleIdentifier && $0 != "com.apple.loginwindow"
                && !excludedBundleIds.contains($0)
        } == true && screenMode == .L3 && !suspended && captureProvider.hasPermission()
        if !windowChanged, let tail = finishingL3Scope {
            finishingL3Scope = nil
            L3Diagnostics.shared.scheduling("cancelled")
            postInvalidation(scope: tail)
        }
        if let scope = l3Scope {
            l3Scope = nil
            if windowChanged { finishingL3Scope = scope }
            L3Diagnostics.shared.scheduling(windowChanged ? "window_changed" : "cancelled")
            postInvalidation(scope: scope, windowChanged: windowChanged)
        }
        captionWake?.cancel()
        captionWake = nil
        captionWaiting = false
        captionJoin = nil
        visualJoinDeadline = nil
        subtitleGrid = nil
        cancelVideoSubtitleOCR()
        l3Samples.removeAll()
        l3HasPendingChange = false
        l3Baseline = nil
        l3WindowTitleHash = nil
        l3NextLook = nil
        l3SampleInterval = ScreenWatchMode.L3.pollIntervalSeconds!
        captureGeneration &+= 1
    }

    private func retainL3PriorHistory(
        from source: [L3Sample]? = nil,
        maxFrames: Int = ScreenPerceptionEngine.l3PriorRetainLimit,
        at now: Date
    ) {
        let limit = max(0, maxFrames)
        let valid = (source ?? l3Samples).filter {
            now >= $0.time && now.timeIntervalSince($0.time) <= Self.l3FrameLifetime
        }
        var kept = Array(valid.suffix(limit))
        for idx in kept.indices {
            kept[idx].isPrior = true
        }
        l3Samples = kept
        l3HasPendingChange = false
    }

    // A page can change without appreciably changing the mean luminance.
    // Count newly visible text using the existing OCR density boundary. Neither
    // moving unchanged lines nor a changing clock should consume a visual turn.
    private static func hasNewText(_ current: String, since previous: String) -> Bool {
        guard !previous.isEmpty, current != previous else { return false }
        // Adjacent characters also work for scripts without word spaces.
        // One OCR typo affects at most two pairs instead of a whole long line.
        func pairs(_ text: String) -> [[Character]] {
            let chars = text.filter { !$0.isWhitespace }
            return zip(chars, chars.dropFirst()).map { [$0, $1] }
        }
        let known = Set(pairs(previous))
        var added = 0
        for pair in pairs(current) where !known.contains(pair) {
            added += 1
            if added >= lowOCRCharCountThreshold { return true }
        }
        return false
    }

    private static func hasNewSubtitleText(_ current: String, since previous: String) -> Bool {
        let curChars = current.filter { !$0.isWhitespace }
        guard curChars.count >= 4 else { return false }
        if Self.hasNewText(current, since: previous) { return true }
        let prevChars = previous.filter { !$0.isWhitespace }
        if prevChars.isEmpty { return true }
        if curChars == prevChars { return false }
        let prevPairs = Set(zip(prevChars, prevChars.dropFirst()).map { [$0, $1] })
        let curPairs = zip(curChars, curChars.dropFirst()).map { [$0, $1] }
        guard !curPairs.isEmpty else { return false }
        let added = curPairs.reduce(0) { $0 + (prevPairs.contains($1) ? 0 : 1) }
        return added >= 4 && Double(added) / Double(curPairs.count) >= 0.5
    }

    private func maybeStartAsyncVideoSubtitleOCR(
        frame: CGImage,
        now: Date,
        isStill: Bool,
        generation: UInt64,
        windowKey: WindowKey,
        titleHash: Int
    ) {
        guard videoOCRTask == nil else { return }
        let age = now.timeIntervalSince(lastOCRAt ?? .distantPast)
        guard age < 0 || age >= Self.l3VideoSubtitleOCRCooldownSeconds else { return }
        // Small high-contrast title changes are invisible in the full-frame
        // average. Compare the subtitle strip against the last OCR input.
        let height = CGFloat(frame.height) * Self.videoSubtitleOCRRegion.height
        let rect = CGRect(x: 0, y: CGFloat(frame.height) - height, width: CGFloat(frame.width), height: height)
        let grid = frame.cropping(to: rect.integral).map { FrameDiffAnalyzer.lumaGrid(from: $0) }
        if isStill, cachedOCRResult != nil, age >= 0, age < Self.subtitleLifetime,
           let grid, let subtitleGrid,
           !zip(grid, subtitleGrid).contains(where: { abs(Int($0) - Int($1)) >= 18 }) {
            return
        }
        subtitleGrid = grid
        videoOCRTaskGeneration &+= 1
        let taskGen = videoOCRTaskGeneration
        let provider = ocrProvider
        let roi = Self.videoSubtitleOCRRegion
        let startedAt = now
        videoOCRTask = Task.detached(priority: .utility) { [weak self] in
            let recognized = try? await provider.recognizeText(
                in: frame,
                speed: .fast,
                regionOfInterest: roi
            )
            await self?.completeVideoSubtitleOCR(
                taskGeneration: taskGen,
                recognized: recognized,
                startGeneration: generation,
                startWindowKey: windowKey,
                startTitleHash: titleHash,
                startedAt: startedAt
            )
        }
    }

    private func completeVideoSubtitleOCR(
        taskGeneration: UInt64,
        recognized: OCRResult?,
        startGeneration: UInt64,
        startWindowKey: WindowKey,
        startTitleHash: Int,
        startedAt: Date
    ) {
        if videoOCRTaskGeneration == taskGeneration {
            videoOCRTask = nil
        }
        guard !Task.isCancelled,
              let recognized,
              captureGeneration == startGeneration,
              screenMode == .L3,
              !suspended,
              lastWindowKey == startWindowKey,
              l3WindowTitleHash == startTitleHash
        else {
            return
        }
        let age = clock.now.timeIntervalSince(startedAt)
        guard (0..<Self.subtitleLifetime).contains(age) else { return }
        let sanitized = OCRResult(
            text: SecretRedactor.redact(recognized.text),
            charCount: recognized.charCount,
            charDensity: recognized.charDensity
        )
        if let old = cachedOCRResult,
           Self.hasNewSubtitleText(sanitized.text, since: old.text)
        {
            l3PendingSubtitleChange = true
        }
        cachedOCRResult = sanitized
        lastOCRAt = startedAt
        ocrExecutionCount += 1
    }

    // Compare against the last retained image as well as adjacent frames:
    // gradual changes accumulate, while a stationary image costs no JPEG work.
    // RMS preserves small high-contrast changes that global mean luma can hide.
    private func collectL3Sample(_ image: CGImage, at now: Date, textChanged: Bool) {
        guard let grid = lastLumaGrid else { return }
        let floor = ScreenWatchMode.L3.pollIntervalSeconds!
        l3Samples.removeAll { now < $0.time || now.timeIntervalSince($0.time) > Self.l3FrameLifetime }
        if !l3Samples.contains(where: { !$0.isPrior }) {
            l3HasPendingChange = false
        }
        if let previous = l3Baseline, !textChanged {
            let squareSum = zip(grid, previous).reduce(0) { total, pair in
                let delta = Int(pair.0) - Int(pair.1)
                return total + delta * delta
            }
            let motion = sqrt(Double(squareSum) / Double(grid.count)) / 255
            if l3SampleInterval > floor && motion >= Self.visualChangeL3Threshold {
                // Fresh activity after a pause can supersede an earlier request to wait.
                l3NextLook = nil
            }
            if motion < Self.staticVisionReuseDiffThreshold {
                l3SampleInterval = min(Self.l3IdleInterval, l3SampleInterval * 2)
                // No catch-up speech for a burst that settled while credit was
                // exhausted or another request was running; keep recent prior
                // frames in the rolling history gallery for instant future context.
                if l3SampleInterval == Self.l3IdleInterval {
                    retainL3PriorHistory(maxFrames: Self.l3PriorRetainLimit, at: now)
                }
                return
            }
        } else if textChanged && l3SampleInterval > floor {
            l3NextLook = nil
        }
        l3SampleInterval = floor
        if let last = l3Samples.last, last.time >= now { return }
        let profile = Self.autoCaptureProfile(for: .L3)
        guard let encoded = Self.encodeFrameJPEG(
            image, maxLongEdge: profile.maxLongEdge,
            compressionFactor: profile.compressionFactor, maxBytes: profile.maxBytes
        ) else { return }
        l3Baseline = grid
        l3Samples.append(L3Sample(time: now, image: encoded, grid: grid, isPrior: false))
        l3HasPendingChange = true
        // Prefer the newest image of the closest pair. Equal changes evict
        // the oldest, so motion never pins the first frame for a whole minute.
        if l3Samples.count > 5 {
            let differences = zip(l3Samples, l3Samples.dropFirst()).map {
                FrameDiffAnalyzer.diffScore(previous: $0.grid, current: $1.grid)
            }
            if let redundant = differences.indices.min(by: { differences[$0] < differences[$1] }) {
                l3Samples.remove(at: redundant)
            }
        }
    }

    // A smooth fade can be represented by its endpoints. Keep interior
    // frames whose pixels carry new information, including brief reversals.
    private func compactL3Sequence(_ sequence: [L3Sample]) -> [L3Sample] {
        guard sequence.count >= 3 else { return sequence }
        var result = [sequence[0]]
        for index in 1..<(sequence.count - 1) {
            let before = result[result.count - 1]
            let current = sequence[index]
            let after = sequence[index + 1]
            let span = after.time.timeIntervalSince(before.time)
            guard span > 0 else { continue }
            let t = current.time.timeIntervalSince(before.time) / span
            let sum = current.grid.indices.reduce(0.0) { total, i in
                let estimate = Double(before.grid[i]) * (1 - t) + Double(after.grid[i]) * t
                let error = estimate - Double(current.grid[i])
                return total + error * error
            }
            if sqrt(sum / Double(current.grid.count)) / 255 >= Self.staticVisionReuseDiffThreshold {
                result.append(current)
            }
        }
        result.append(sequence[sequence.count - 1])
        return result
    }

    private func buildValidatedPrecedingFrames(
        from sequence: [L3Sample],
        capturedAt: Date
    ) -> [InlinePriorScreenFrame]? {
        guard sequence.count > 1 else { return nil }
        var prior: [InlinePriorScreenFrame] = []
        prior.reserveCapacity(min(4, sequence.count - 1))
        var lastAge: Double = .infinity
        for sample in sequence.dropLast() {
            let age = capturedAt.timeIntervalSince(sample.time)
            guard age.isFinite, age > 0.0, age <= Self.l3FrameLifetime, age < lastAge else {
                continue
            }
            prior.append(
                InlinePriorScreenFrame(
                    secondsAgo: age,
                    dataB64: sample.image.data.base64EncodedString()
                )
            )
            lastAge = age
        }
        if prior.count > 4 {
            prior = Array(prior.suffix(4))
        }
        return prior.isEmpty ? nil : prior
    }

    private func clearTransientFrameCacheLocally(switchingTo bundleID: String? = nil) {
        resetL3Samples(switchingTo: bundleID)
        cachedOCRResult = nil
        lastOCRAt = nil
        lastLumaGrid = nil
        lastVisualTriggerWindowKey = nil
        lastVisualTriggerAt = nil
    }

    private func clearTransientFrameCache(switchingTo bundleID: String? = nil) async {
        clearTransientFrameCacheLocally(switchingTo: bundleID)
        await audioCaptionEngine.invalidateAndClear()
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

    public func setScreenMode(_ mode: ScreenWatchMode) async {
        let previous = screenMode
        if previous != mode {
            browserGrant = nil
            clearTransientFrameCacheLocally()
        }
        screenMode = mode
        if mode != .L4 {
            cancelSuperModeChaining()
        }
        if mode == .L0 {
            cancelPollingTask()
            activationDebounceTask?.cancel()
            activationDebounceTask = nil
            pendingWelcomeBack = false
            clearTransientFrameCacheLocally()
            lastWindowKey = nil
            lastFrontmostApp = nil
            await audioCaptionEngine.stop()
            return
        }
        if isStarted && (previous != mode || !isPollingTimerActive) {
            restartPollingTask(for: mode)
            if mode == .L4 {
                cancelSuperModeChaining()
                scheduleSuperModeChain(delaySeconds: 0.0, reason: "l4_enter")
            }
        }
        if mode != .L3 {
            await audioCaptionEngine.stop()
        } else if previous != mode {
            await audioCaptionEngine.invalidateAndClear()
        }
    }

    public func updateBusyState(_ state: PetBusyState) async {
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
        let effectiveSpeaking = normalized.isSpeakingEffectively(
            now: now,
            maxSpeakingSeconds: superModeMaxSpeechDuration
        )
        if wasSpeaking && !effectiveSpeaking { finishingL3Scope = nil }
        if screenMode == .L3 && isBusyForMode(.L3, now: now) {
            visualJoinDeadline = nil
            if normalized.isUserTyping || normalized.isStreamingTurn || normalized.hasPendingL2Confirm {
                captionWaiting = false
                captionJoin = nil
                captionWake?.cancel()
                await audioCaptionEngine.invalidateAndClear()
            }
            retainL3PriorHistory(maxFrames: Self.l3PriorRetainLimit, at: now)
        }

        if screenMode == .L4 {
            if isSuperModeAwaitingSpeechEnd {
                if effectiveSpeaking {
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
            } else if effectiveSpeaking {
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

        await audioCaptionEngine.updateSpeakingState(isSpeaking: effectiveSpeaking, at: now)
    }

    public func resetLocalActivityBusyState() async {
        var next = busyState
        next.isSpeaking = false
        next.speakingStartedAt = nil
        next.isUserTyping = false
        await updateBusyState(next)
    }

    public func nudgeSuperModeNow() async {
        guard screenMode == .L4 else { return }
        lastRejectedTriggerAt = nil
        superModeBackoffUntil = nil
        await expireStaleSpeechWaitIfNeeded(now: clock.now)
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

    public func setExcludedBundleIds(_ bundleIds: Set<String>) async {
        guard excludedBundleIds != bundleIds else { return }
        excludedBundleIds = bundleIds
        captureProvider.setExcludedBundleIds(bundleIds)
        await invalidateObservation()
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
            _ = captureProvider.requestPermissionOnce()
            // The system can finish approval asynchronously or require a fresh process.
            // Always use current access, never the prompt response, as the source of truth.
            if await captureProvider.probeLiveCapturePermission() {
                setCaptureDegraded(false)
                return true
            }
        }
        setCaptureDegraded(true)
        if screenMode == .L3 { await invalidateObservation() }
        return false
    }

    public func start() {
        if isStarted && screenMode == .L3 && isPollingTimerActive { return }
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

    public func stop() async {
        isStarted = false
        browserGrant = nil
        cancelPollingTask()
        cancelSuperModeChaining()
        activationDebounceTask?.cancel()
        activationDebounceTask = nil
        observerBag?.invalidate()
        observerBag = nil
        clearTransientFrameCacheLocally()
        await audioCaptionEngine.stop()
    }

    public func notifyScreenWake() {
        displaySleeping = false
        pendingWelcomeBack = true
    }

    public func notifyScreenUnlock() {
        screenLocked = false
        pendingWelcomeBack = true
    }

    public func notifyScreenSleepOrLock(locked: Bool = true) async {
        if locked { screenLocked = true } else { displaySleeping = true }
        pendingWelcomeBack = false
        continuousWorkStartedAt = nil
        sameErrorWindowKey = nil
        sameErrorWindowSince = nil
        currentDwellGroup = .neutral
        currentDwellGroupEnteredAt = nil
        await invalidateObservation()
    }

    // Never attach a window title or a frame to an invalidation. The timestamp lets
    // Studio reject an older trigger even if the two HTTP requests cross in flight.
    private func postInvalidation(scope: String?, windowChanged: Bool = false) {
        struct Invalidation: Encodable {
            let client_id: String
            let captured_at: Double
            let screen_mode: String
            let invalidated = true
            let invalidate_scope: String?
            let window_changed: Bool?
        }
        let payload = Invalidation(client_id: config.webClientId, captured_at: clock.now.timeIntervalSince1970,
                                   screen_mode: screenMode.rawValue, invalidate_scope: scope,
                                   window_changed: windowChanged ? true : nil)
        Task { [httpClient, config] in
            _ = try? await httpClient.postJSON(url: config.studioURL(path: "/api/perception/screen"),
                                               body: payload, timeout: 3)
        }
    }

    private func invalidateObservation(switchingTo bundleID: String? = nil) async {
        browserGrant = nil
        let hadScope = l3Scope != nil || (bundleID == nil && finishingL3Scope != nil)
        clearTransientFrameCacheLocally(switchingTo: bundleID)
        if screenMode != .L0, suspended || lastWindowKey != nil || isTickInFlight {
            lastWindowKey = nil
            lastFrontmostApp = nil
            if !hadScope { postInvalidation(scope: nil) }
        }
        await audioCaptionEngine.invalidateAndClear()
    }

    // Continue checking the foreground even after stream_done. An idle
    // visual poll can be four seconds away while a queued segment is due.
    private func watchScope(of app: FrontmostAppInfo, generation: UInt64) {
        guard isStarted, scopeWatch == nil else { return }
        let identity = WindowIdentity(app)
        scopeWatch = Task { [weak self] in
            while !Task.isCancelled {
                do { try await Task.sleep(nanoseconds: Self.activationDebounceNanoseconds) } catch { return }
                guard let self, await self.validateScope(identity, generation: generation) else { return }
            }
        }
    }

    private func validateScope(_ identity: WindowIdentity, generation: UInt64) async -> Bool {
        guard generation == captureGeneration, !suspended, isStarted else { return false }
        let app = await contextProvider.currentFrontmostApp()
        guard generation == captureGeneration, !Task.isCancelled else { return false }
        guard identity == WindowIdentity(app), captureProvider.hasPermission() else {
            await invalidateObservation(switchingTo: identity != WindowIdentity(app) ? app.bundleId : nil)
            scheduleActivationSample()
            return false
        }
        return true
    }

    private func stillCurrent(_ app: FrontmostAppInfo, generation: UInt64, requirePermission: Bool) async -> Bool {
        guard !suspended, screenMode != .L0, captureGeneration == generation else { return false }
        let current = await contextProvider.currentFrontmostApp()
        guard captureGeneration == generation, !Task.isCancelled else { return false }
        let changed = WindowKey(current) != WindowKey(app) || current.windowTitle != app.windowTitle
        guard !changed,
              current.isFullscreen == app.isFullscreen,
              !excludedBundleIds.contains(current.bundleId),
              !requirePermission || captureProvider.hasPermission() else {
            await invalidateObservation(switchingTo: changed ? current.bundleId : nil)
            return false
        }
        return true
    }

    // MARK: - Sampling & Proactive Pipeline

    public func runSampleTick() async -> SampleTickOutcome {
        await runSampleTick(primeL3: false)
    }

    private func runSampleTick(primeL3: Bool, backgroundL3: Bool = false) async -> SampleTickOutcome {
        guard !Task.isCancelled, screenMode != .L0, !suspended, !isTickInFlight else { return .disabledL0 }
        if primeL3 {
            guard isStarted, screenMode == .L3, !isBusyForMode(.L3, now: clock.now),
                  captureProvider.hasPermission() else { return .disabledL0 }
        }
        var generation = captureGeneration
        func sampleStillValid() -> Bool {
            !Task.isCancelled && screenMode != .L0 && captureGeneration == generation
        }

        isTickInFlight = true
        defer { isTickInFlight = false }

        let now = clock.now
        await expireStaleSpeechWaitIfNeeded(now: now)
        guard sampleStillValid() else {
            return .disabledL0
        }
        let sampledRawApp = await contextProvider.currentFrontmostApp()
        let idleSeconds = await contextProvider.hidIdleSeconds()

        guard sampleStillValid() else {
            return .disabledL0
        }

        let rawApp: FrontmostAppInfo
        if sampledRawApp.bundleId == PetConstants.bundleIdentifier {
            if screenMode == .L3 {
                await invalidateObservation()
                return .excludedApp(bundleId: sampledRawApp.bundleId)
            }
            if let fallbackApp = lastFrontmostApp, fallbackApp.bundleId != PetConstants.bundleIdentifier {
                rawApp = fallbackApp
            } else {
                await audioCaptionEngine.invalidateAndClear()
                previousIdleSeconds = idleSeconds
                lastSampledAt = now
                return .excludedApp(bundleId: sampledRawApp.bundleId)
            }
        } else {
            rawApp = sampledRawApp
        }

        if excludedBundleIds.contains(rawApp.bundleId) {
            if lastWindowKey != nil {
                await invalidateObservation()
            } else {
                await audioCaptionEngine.invalidateAndClear()
            }
            previousIdleSeconds = idleSeconds
            lastSampledAt = now
            return .excludedApp(bundleId: rawApp.bundleId)
        }

        let category = Self.resolveCategory(for: rawApp)
        let redactedTitle = SecretRedactor.redact(rawApp.windowTitle)
        let windowKey = WindowKey(rawApp)
        if browserGrant != nil && browserGrant != WindowIdentity(sampledRawApp) { browserGrant = nil }
        // Two window titles may redact to the same string. Compare local
        // process-salted hashes too, without retaining the unredacted title.
        let windowChanged = lastWindowKey != windowKey ||
            (screenMode == .L3 && l3WindowTitleHash != rawApp.windowTitle.hashValue)
        if screenMode == .L3, windowChanged {
            if l3Trigger != nil {
                await invalidateObservation(switchingTo: rawApp.bundleId)
            } else {
                await clearTransientFrameCache(switchingTo: rawApp.bundleId)
            }
            guard !Task.isCancelled, screenMode != .L0, !suspended else {
                return .disabledL0
            }
            generation = captureGeneration
        }
        let elapsedSeconds = lastSampledAt.map { max(0.0, now.timeIntervalSince($0)) } ?? 0.0

        var capturedImage: CGImage?
        var capturedAt = now
        var frameDiffScore: Double = 0.0
        var ocrResult: OCRResult = .empty
        var ocrCacheHit = false
        var textChanged = false

        let captureProfile = Self.autoCaptureProfile(for: screenMode)
        var permissionDeniedThisTick = false
        if !captureProvider.hasPermission() {
            permissionDeniedThisTick = true
            setCaptureDegraded(true)
            frameDiffScore = windowChanged ? 0.25 : 0.0
        } else {
            do {
                let frame = try await captureProvider.captureSingleFrame(maxLongEdge: captureProfile.maxLongEdge,
                    displayID: screenMode == .L3 ? rawApp.localDisplayID : nil)
                guard sampleStillValid() else { return .disabledL0 }
                capturedImage = frame
                capturedAt = clock.now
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

            guard sampleStillValid() else {
                return .disabledL0
            }

            if let frame = capturedImage {
                let currentGrid = FrameDiffAnalyzer.lumaGrid(from: frame)
                frameDiffScore = FrameDiffAnalyzer.diffScore(previous: lastLumaGrid, current: currentGrid)
                lastLumaGrid = currentGrid

                if screenMode == .L3 && category == .video {
                    // Zero-blocking main path for L3 video: read same-window cached subtitle OCR immediately.
                    if !windowChanged, let lastOCRAt, (0..<Self.subtitleLifetime).contains(now.timeIntervalSince(lastOCRAt)),
                       let cached = cachedOCRResult {
                        ocrResult = cached
                        ocrCacheHit = true
                        ocrCacheHitCount += 1
                    } else {
                        ocrResult = .empty
                    }
                    if l3PendingSubtitleChange {
                        textChanged = true
                        l3PendingSubtitleChange = false
                    }
                } else if let ocrSpeed = Self.ocrSpeedPolicy(mode: screenMode, category: category) {
                    // Fast local changes do not need a new Vision OCR pass on every frame.
                    let age = now.timeIntervalSince(lastOCRAt ?? .distantPast)
                    let isStill = frameDiffScore < FrameDiffAnalyzer.staticFrameSkipThreshold
                    let reuseOCR = screenMode == .L3 ? age < (isStill ? Self.l3TextRefresh : 5) : isStill
                    if reuseOCR, !windowChanged,
                       let cached = cachedOCRResult
                    {
                        ocrResult = cached
                        ocrCacheHit = true
                        ocrCacheHitCount += 1
                    } else {
                        do {
                            let recognized = try await ocrProvider.recognizeText(in: frame, speed: ocrSpeed)
                            guard sampleStillValid() else { return .disabledL0 }
                            let sanitized = OCRResult(
                                text: SecretRedactor.redact(recognized.text),
                                charCount: recognized.charCount,
                                charDensity: recognized.charDensity
                            )
                            if screenMode == .L3, !windowChanged, let old = cachedOCRResult {
                                textChanged = Self.hasNewText(sanitized.text, since: old.text)
                            }
                            ocrResult = sanitized
                            cachedOCRResult = sanitized
                            lastOCRAt = now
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

        guard sampleStillValid() else {
            return .disabledL0
        }

        guard await stillCurrent(sampledRawApp, generation: generation, requirePermission: capturedImage != nil) else {
            return .disabledL0
        }
        if permissionDeniedThisTick {
            browserGrant = nil
            await clearTransientFrameCache()
            guard !Task.isCancelled, screenMode != .L0, !suspended else {
                return .disabledL0
            }
            generation = captureGeneration
        }
        // The old observation no longer describes this screen, even if staging
        // or the model request fails and the next frame is perfectly still.
        if permissionDeniedThisTick || windowChanged || textChanged || frameDiffScore >= Self.staticVisionReuseDiffThreshold {
            lastVisualTriggerWindowKey = nil
            lastVisualTriggerAt = nil
        }
        let redactedAppName = SecretRedactor.redact(rawApp.appName)
        let redactedOCR = SecretRedactor.redact(ocrResult.text)
        let redactedApp = FrontmostAppInfo(
            bundleId: rawApp.bundleId,
            appName: redactedAppName,
            windowTitle: redactedTitle,
            category: category.rawValue,
            isFullscreen: rawApp.isFullscreen,
            localProcessID: rawApp.localProcessID,
            localWindowID: rawApp.localWindowID,
            localDisplayID: rawApp.localDisplayID
        )
        let titleHash = rawApp.windowTitle.hashValue

        sampleTickCount += 1
        lastFrameDiffScore = frameDiffScore
        lastFrontmostApp = redactedApp
        lastWindowKey = windowKey
        if screenMode == .L3 {
            l3WindowTitleHash = titleHash
            if category == .video, let frame = capturedImage {
                let isStill = frameDiffScore < FrameDiffAnalyzer.staticFrameSkipThreshold
                maybeStartAsyncVideoSubtitleOCR(
                    frame: frame,
                    now: now,
                    isStill: isStill,
                    generation: generation,
                    windowKey: windowKey,
                    titleHash: titleHash
                )
            }
        }

        let audioScopeEnabled = screenMode == .L3
            && !suspended
            && !screenLocked
            && !displaySleeping
            && !permissionDeniedThisTick && capturedImage != nil
            && !busyState.isUserTyping && !busyState.isStreamingTurn && !busyState.hasPendingL2Confirm
            && config.videoASRPort != config.studioPort && config.videoASRPort != config.ttsPort
            && (AppCategoryClassifier.knownPlayer(rawApp.bundleId) || browserGrant == WindowIdentity(rawApp))
            && l3VideoAudioCaptionEnabled
            && category == .video
            && !excludedBundleIds.contains(rawApp.bundleId)
        if audioScopeEnabled { watchScope(of: sampledRawApp, generation: generation) }
        await audioCaptionEngine.updateScope(
            enabled: audioScopeEnabled,
            screenMode: screenMode,
            category: category,
            app: redactedApp,
            excludedBundleIds: excludedBundleIds,
            generation: generation,
            windowTitleHash: titleHash,
            now: now
        )
        guard sampleStillValid() else {
            return .disabledL0
        }

        if screenMode == .L3, l3VideoAudioCaptionEnabled, !audioScopeEnabled {
            let needsSelection = category == .video && AppCategoryClassifier.knownBrowser(rawApp.bundleId)
                && browserGrant == nil
            L3Diagnostics.shared.capture(needsSelection ? "browser" : "ineligible")
        }

        // Only seed the local sequence. Leave reminders, uploads and cooldowns
        // to the regular ticks, including any pending welcome-back event.
        if primeL3 {
            if let frame = capturedImage {
                collectL3Sample(frame, at: capturedAt, textChanged: textChanged)
            }
            return .sampled(event: nil, frameDiffScore: frameDiffScore, ocrCacheHit: ocrCacheHit, degraded: captureDegraded)
        }

        let perceptionPayload = ScreenPerceptionPayload(
            clientId: config.webClientId,
            capturedAt: now.timeIntervalSince1970,
            screenMode: screenMode.rawValue,
            frontmostApp: redactedApp,
            frameDiffScore: frameDiffScore,
            ocrText: redactedOCR,
            ocrCharCount: ocrResult.charCount,
            ocrCharDensity: ocrResult.charDensity,
            captureDegraded: capturedImage == nil,
            permissionDenied: permissionDeniedThisTick
        )

        // In L1/L2, always post `/api/perception/screen`. In L3 and L4, defer posting so
        // an immediate self-contained `/api/proactive/trigger` merges and skips redundant HTTP hops.
        var postedPerceptionSnapshot = false
        if screenMode != .L4 && screenMode != .L3 {
            _ = try? await httpClient.postJSON(
                url: config.studioURL(path: "/api/perception/screen"),
                body: perceptionPayload
            )
            postedPerceptionSnapshot = true
        }

        func flushDeferredPerceptionIfNeeded() async {
            guard !postedPerceptionSnapshot, sampleStillValid() else { return }
            postedPerceptionSnapshot = true
            _ = try? await httpClient.postJSON(
                url: config.studioURL(path: "/api/perception/screen"),
                body: perceptionPayload
            )
        }

        guard sampleStillValid() else {
            return .disabledL0
        }

        let isReturningFromAway = pendingWelcomeBack
            || (previousIdleSeconds >= Self.welcomeBackIdleThresholdSeconds && idleSeconds < Self.welcomeBackActiveThresholdSeconds)
        let habitDuration = isReturningFromAway ? 0.0 : elapsedSeconds
        if let onHabitObservation {
            await onHabitObservation(redactedApp, redactedOCR, habitDuration, now)
        }

        guard sampleStillValid() else { return .disabledL0 }
        var currentAudioCaptions: [AudioCaptionEntry]?
        var captionVersion: UInt64?
        var captionExpired = false
        var joiningCaption = false
        var awaitingSpeech = false
        if screenMode == .L3 { refillL3Credits(at: now) }
        if audioScopeEnabled {
            let audioSnap = await audioCaptionEngine.peekSnapshot(
                forGeneration: generation, bundleId: redactedApp.bundleId, appName: redactedApp.appName,
                titleHash: titleHash, now: clock.now
            )
            guard sampleStillValid() else { return .disabledL0 }
            captionExpired = captionWaiting && audioSnap.entries.isEmpty
            captionWaiting = audioSnap.hasNewCaption && !audioSnap.entries.isEmpty && audioSnap.version > 0
            joiningCaption = shouldJoinCaption(audioSnap, at: clock.now)
            awaitingSpeech = !captionWaiting && audioSnap.hasSustainedSpeech && l3Credits < 2
            if captionWaiting { visualJoinDeadline = nil }
            if !audioSnap.entries.isEmpty && audioSnap.version > 0 {
                currentAudioCaptions = audioSnap.entries
                captionVersion = audioSnap.version
            }
        } else {
            captionWaiting = false
            captionJoin = nil
            visualJoinDeadline = nil
        }
        if screenMode == .L3 {
            let busy = isBusyForMode(.L3, now: now)
            let deferred = l3NextLook.map { now < $0 } ?? false
            if busy {
                visualJoinDeadline = nil
                retainL3PriorHistory(maxFrames: Self.l3PriorRetainLimit, at: now)
                l3Baseline = lastLumaGrid
            } else if let frame = capturedImage {
                // Avoid encoding static frames while waiting. A new caption
                // must not clear next_look_s (fresh visual motion still can).
                let releaseVisual = visualJoinDeadline.map { !awaitingSpeech || now >= $0 } ?? false
                let ready = (releaseVisual || (captionWaiting && !joiningCaption))
                    && !deferred && l3Trigger == nil && l3Credits >= 1
                if ready {
                    textChanged = true
                    lastVisualTriggerWindowKey = nil
                    lastVisualTriggerAt = nil
                }
                collectL3Sample(frame, at: capturedAt, textChanged: textChanged)
            }
            if captionWaiting && !busy && (joiningCaption || deferred || l3Credits < 1 || l3Trigger != nil) {
                scheduleCaptionWake()
            }
            if captionExpired { L3Diagnostics.shared.scheduling("expired") }
            else if busy { L3Diagnostics.shared.scheduling("busy") }
            else if l3Trigger != nil { L3Diagnostics.shared.scheduling("in_flight") }
            else if l3Credits < 1 { L3Diagnostics.shared.scheduling("budget") }
            else if deferred { L3Diagnostics.shared.scheduling("next_look") }
            else if joiningCaption { L3Diagnostics.shared.scheduling("joining") }
            else if !l3HasPendingChange && !captionWaiting { L3Diagnostics.shared.scheduling("static") }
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
            windowKey: windowKey,
            textChanged: textChanged
        )

        previousIdleSeconds = idleSeconds
        lastSampledAt = now

        guard let detected else {
            await flushDeferredPerceptionIfNeeded()
            return .sampled(
                event: nil,
                frameDiffScore: frameDiffScore,
                ocrCacheHit: ocrCacheHit,
                degraded: captureDegraded
            )
        }

        let modeAtTrigger = screenMode
        guard sampleStillValid() else {
            return .disabledL0
        }

        let cooldown = effectiveCooldownSeconds(for: modeAtTrigger)
        if cooldown > 0, let lastTrigger = lastProactiveTriggerAt {
            let sinceLast = now.timeIntervalSince(lastTrigger)
            if sinceLast < cooldown {
                await flushDeferredPerceptionIfNeeded()
                return .cooldownActive(event: detected.event, remainingSeconds: cooldown - sinceLast)
            }
        }
        let rejectionGuard = modeAtTrigger == .L4 ? superModeErrorBackoff
            : (modeAtTrigger == .L3 ? l3RejectionGuard : Self.rejectedTriggerGuardSeconds)
        if let lastRejected = lastRejectedTriggerAt {
            let sinceRejected = now.timeIntervalSince(lastRejected)
            if sinceRejected < rejectionGuard {
                if captionWaiting { scheduleCaptionWake() }
                await flushDeferredPerceptionIfNeeded()
                return .cooldownActive(
                    event: detected.event,
                    remainingSeconds: rejectionGuard - sinceRejected
                )
            }
        }

        // Local pre-upload Drop-on-Busy gate: zero upload, zero trigger, zero queue.
        if isBusyForMode(modeAtTrigger, now: now) {
            await flushDeferredPerceptionIfNeeded()
            return .droppedBusy(event: detected.event)
        }

        if modeAtTrigger == .L3 && (joiningCaption || l3Trigger != nil || l3Credits < 1 || (l3NextLook.map { now < $0 } ?? false)) {
            await flushDeferredPerceptionIfNeeded()
            return .sampled(event: nil, frameDiffScore: frameDiffScore, ocrCacheHit: ocrCacheHit, degraded: captureDegraded)
        }
        // If motion would spend the remaining credit before the first local
        // transcription, keep collecting frames for that same observation.
        // Don't hold a cold window, brief noise or an unconfirmed source.
        // The last prior frame can rotate out of the five-frame gallery
        // during a fast scene. That must not end an existing reservation.
        if awaitingSpeech && detected.event == .visualChange
            && (visualJoinDeadline != nil || l3Samples.contains(where: \.isPrior)) {
            let deadline = visualJoinDeadline ?? now.addingTimeInterval(Self.segmentWaitLimit)
            if now < deadline {
                visualJoinDeadline = deadline
                L3Diagnostics.shared.scheduling("joining")
                scheduleCaptionWake()
                await flushDeferredPerceptionIfNeeded()
                return .sampled(event: nil, frameDiffScore: frameDiffScore, ocrCacheHit: ocrCacheHit, degraded: captureDegraded)
            }
        }
        var sequence = modeAtTrigger == .L3 && capturedImage != nil ? l3Samples : []
        // A fresh static sample supersedes the last nearly identical JPEG, so
        // the timestamp always refers to actual pixels captured on this tick.
        if let last = sequence.last, last.time < capturedAt, let frame = capturedImage,
           let grid = lastLumaGrid {
            guard let encoded = Self.encodeFrameJPEG(frame, maxLongEdge: captureProfile.maxLongEdge,
                compressionFactor: captureProfile.compressionFactor, maxBytes: captureProfile.maxBytes) else {
                await flushDeferredPerceptionIfNeeded()
                return .sampled(event: nil, frameDiffScore: frameDiffScore, ocrCacheHit: ocrCacheHit, degraded: captureDegraded)
            }
            sequence[sequence.count - 1] = L3Sample(time: capturedAt, image: encoded, grid: grid, isPrior: last.isPrior)
        }
        sequence = compactL3Sequence(sequence)
        let canReuseLastVision: Bool
        if (modeAtTrigger == .L4 || modeAtTrigger == .L3),
           sequence.isEmpty,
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

        guard await stillCurrent(sampledRawApp, generation: generation, requirePermission: capturedImage != nil) else {
            return .disabledL0
        }
        var attachmentId: String?
        var inlineFrame: InlineScreenFramePayload?
        var l3PostSendHistory = sequence
        let shouldAttach = Self.shouldAttachVisualFrame(
            mode: modeAtTrigger,
            category: category,
            ocrCharCount: ocrResult.charCount,
            frameDiffScore: frameDiffScore,
            eventType: detected.event
        )
        if modeAtTrigger == .L3 {
            // Merged single-HTTP path for L3: embed latest 896px frame + validated preceding_frames directly in trigger.
            if !sequence.isEmpty && (shouldAttach || detected.event == .visualChange),
               let current = sequence.last {
                let prior = buildValidatedPrecedingFrames(from: sequence, capturedAt: capturedAt)
                inlineFrame = InlineScreenFramePayload(
                    clientId: config.webClientId,
                    source: "screen_auto",
                    mimeType: "image/jpeg",
                    dataB64: current.image.data.base64EncodedString(),
                    width: current.image.width,
                    height: current.image.height,
                    precedingFrames: prior
                )
            } else if shouldAttach && !canReuseLastVision, let frame = capturedImage {
                let encodeProfile = Self.autoCaptureProfile(for: .L3)
                if let encoded = sequence.last?.image ?? Self.encodeFrameJPEG(
                    frame,
                    maxLongEdge: encodeProfile.maxLongEdge,
                    compressionFactor: encodeProfile.compressionFactor,
                    maxBytes: encodeProfile.maxBytes
                ) {
                    inlineFrame = InlineScreenFramePayload(
                        clientId: config.webClientId,
                        source: "screen_auto",
                        mimeType: "image/jpeg",
                        dataB64: encoded.data.base64EncodedString(),
                        width: encoded.width,
                        height: encoded.height,
                        precedingFrames: nil
                    )
                    if l3PostSendHistory.isEmpty, let grid = lastLumaGrid {
                        l3PostSendHistory = [L3Sample(time: capturedAt, image: encoded, grid: grid, isPrior: true)]
                    }
                }
            }
        } else if !sequence.isEmpty && (shouldAttach || detected.event == .visualChange),
                  let current = sequence.last {
            let prior = buildValidatedPrecedingFrames(from: sequence, capturedAt: capturedAt)
            attachmentId = await stageVisualFrame(current.image, precedingFrames: prior)
            guard attachmentId != nil else {
                await flushDeferredPerceptionIfNeeded()
                return .sampled(event: nil, frameDiffScore: frameDiffScore, ocrCacheHit: ocrCacheHit, degraded: captureDegraded)
            }
        } else if shouldAttach && !canReuseLastVision, let frame = capturedImage {
            let encodeProfile = Self.autoCaptureProfile(for: modeAtTrigger)
            if let encoded = sequence.last?.image ?? Self.encodeFrameJPEG(
                frame,
                maxLongEdge: encodeProfile.maxLongEdge,
                compressionFactor: encodeProfile.compressionFactor,
                maxBytes: encodeProfile.maxBytes
            ) {
                guard !isBusyForMode(modeAtTrigger, now: clock.now) else {
                    await flushDeferredPerceptionIfNeeded()
                    return .droppedBusy(event: detected.event)
                }
                guard sampleStillValid() else {
                    return .disabledL0
                }
                attachmentId = await stageVisualFrame(encoded)
            }
        }

        guard sampleStillValid() else {
            discardStagedFrame(attachmentId)
            return .disabledL0
        }

        let voiceOverride = Self.resolveVoiceOverride(
            isFullscreen: redactedApp.isFullscreen,
            category: category,
            mode: modeAtTrigger,
            policy: fullscreenVoicePolicy
        )
        if (attachmentId != nil || inlineFrame != nil),
           !(await stillCurrent(sampledRawApp, generation: generation, requirePermission: true))
        {
            discardStagedFrame(attachmentId)
            return .disabledL0
        }
        guard !isBusyForMode(modeAtTrigger, now: clock.now) else {
            discardStagedFrame(attachmentId)
            await flushDeferredPerceptionIfNeeded()
            return .droppedBusy(event: detected.event)
        }
        if modeAtTrigger == .L3 {
            if l3Scope == nil { l3Scope = UUID().uuidString }
            if capturedImage != nil { watchScope(of: sampledRawApp, generation: generation) }
        }
        let triggerPayload = ProactiveTriggerPayload(
            clientId: config.webClientId,
            capturedAt: capturedAt.timeIntervalSince1970,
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
            frameDiffScore: frameDiffScore,
            modelProfile: modeAtTrigger == .L3 ? l3ModelProfile : nil,
            inlineFrame: modeAtTrigger == .L3 ? inlineFrame : nil,
            ocrText: modeAtTrigger == .L3 ? redactedOCR : nil,
            ocrCharCount: modeAtTrigger == .L3 ? ocrResult.charCount : nil,
            ocrCharDensity: modeAtTrigger == .L3 ? ocrResult.charDensity : nil,
            audioCaptions: inlineFrame != nil ? currentAudioCaptions : nil,
            observationID: modeAtTrigger == .L3 ? UUID().uuidString : nil,
            audioScope: modeAtTrigger == .L3 ? l3Scope : nil,
            captionVersion: inlineFrame != nil ? captionVersion : nil,
            permissionDenied: permissionDeniedThisTick,
            captureDegraded: capturedImage == nil
        )
        let checkPermission = capturedImage != nil
        if modeAtTrigger == .L3 {
            visualJoinDeadline = nil
            l3Credits -= 1
            retainL3PriorHistory(from: l3PostSendHistory, maxFrames: Self.l3PriorRetainLimit, at: capturedAt)
            l3NextLook = nil
            let task = Task { [generation] in
                defer {
                    l3Trigger = nil
                    if captionWaiting { scheduleCaptionWake() }
                }
                return await sendTrigger(triggerPayload, detected: detected, app: sampledRawApp,
                    generation: generation, checkPermission: checkPermission, windowKey: windowKey, now: now)
            }
            l3Trigger = task
            if backgroundL3 {
                // Keep the poller sampling while this single request is in flight.
                return .sampled(event: detected.event, frameDiffScore: frameDiffScore,
                                ocrCacheHit: ocrCacheHit, degraded: captureDegraded)
            }
            return await task.value
        }
        return await sendTrigger(triggerPayload, detected: detected, app: sampledRawApp,
            generation: generation, checkPermission: checkPermission, windowKey: windowKey, now: now)
    }

    private func sendTrigger(
        _ triggerPayload: ProactiveTriggerPayload, detected: DetectedProactive, app sampledRawApp: FrontmostAppInfo,
        generation: UInt64, checkPermission: Bool, windowKey: WindowKey, now: Date
    ) async -> SampleTickOutcome {
        let modeAtTrigger = screenMode
        let attachmentId = triggerPayload.attachmentId
        let voiceOverride = triggerPayload.voiceOverride
        let canReuseLastVision = triggerPayload.reuseLastVision == true
        guard !Task.isCancelled, captureGeneration == generation, !isBusyForMode(modeAtTrigger, now: clock.now)
        else {
            discardStagedFrame(attachmentId)
            return .disabledL0
        }
        // The HTTP response arrives after Studio publishes the utterance. While it
        // is pending, notice same-app window changes and permission loss too.
        let validityCheck = Task {
            if scopeWatch != nil { return }
            while !Task.isCancelled {
                do { try await Task.sleep(nanoseconds: Self.activationDebounceNanoseconds) } catch { return }
                guard await stillCurrent(sampledRawApp, generation: generation, requirePermission: checkPermission)
                else { return }
            }
        }
        defer { validityCheck.cancel() }
        var accepted = false
        var emitted = false
        var shouldSpeak = false
        var hasVisionNetError = false
        var observed = false
        var nextLook: Double?
        var outcome = "network_error"
        var response: [String: Any] = ["outcome": outcome]
        if let observation = triggerPayload.observationID {
            if let version = triggerPayload.captionVersion {
                guard await stillCurrent(sampledRawApp, generation: generation, requirePermission: true),
                      !isBusyForMode(.L3, now: clock.now)
                else { return .disabledL0 }
                // A second ASR completion can race the final preflight. An
                // older acknowledgement must not consume its wake-up.
                captionWaiting = false
                captionJoin = nil
                captionWake?.cancel()
                await audioCaptionEngine.acknowledgeCaption(version: version)
                let latest = await audioCaptionEngine.peekSnapshot(
                    forGeneration: generation, bundleId: sampledRawApp.bundleId,
                    appName: SecretRedactor.redact(sampledRawApp.appName),
                    titleHash: sampledRawApp.windowTitle.hashValue, now: clock.now
                )
                guard !Task.isCancelled, captureGeneration == generation, !isBusyForMode(.L3, now: clock.now),
                      captureProvider.hasPermission() else { return .disabledL0 }
                if latest.hasNewCaption && latest.version > version { captionWaiting = true }
            }
            L3Diagnostics.shared.begin(observationID: observation, version: triggerPayload.captionVersion,
                                       count: triggerPayload.audioCaptions?.count ?? 0)
        }
        if let (status, data) = try? await httpClient.postJSON(
            url: config.studioURL(path: "/api/proactive/trigger"),
            body: triggerPayload,
            timeout: modeAtTrigger == .L3 ? 13 : Self.proactiveTriggerTimeoutSeconds
        ), status == 200 {
            response = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? response
            outcome = response["outcome"] as? String ?? "rejected"
            let rawText = String(decoding: data, as: UTF8.self)
            if let decoded = try? JSONDecoder().decode(ProactiveTriggerResponse.self, from: data) {
                let rawAccepted = decoded.accepted ?? false
                let rawEmitted = decoded.emitted ?? rawAccepted
                hasVisionNetError = (decoded.errorCode == "VISION_NET_ERROR")
                    || (decoded.skipReason == "VISION_NET_ERROR")
                    || (decoded.error?.contains("VISION_NET_ERROR") == true)
                    || rawText.contains("VISION_NET_ERROR")
                if modeAtTrigger == .L3, rawEmitted, ["tail_timeout", "tail_error", "published"].contains(outcome) {
                    hasVisionNetError = false
                }
                accepted = rawAccepted && rawEmitted && !hasVisionNetError
                emitted = accepted
                shouldSpeak = decoded.shouldSpeak ?? false
                observed = modeAtTrigger == .L3 && decoded.skipReason == "observed" && decoded.ok != false
                nextLook = decoded.nextLookSeconds
            } else if rawText.contains("VISION_NET_ERROR") {
                hasVisionNetError = true
            }
        }

        if let observation = triggerPayload.observationID {
            let cancelled = Task.isCancelled || captureGeneration != generation
            L3Diagnostics.shared.finish(observationID: observation, response: cancelled ? ["outcome": "cancelled"] : response)
        }
        guard !Task.isCancelled, captureGeneration == generation else { return .disabledL0 }
        if modeAtTrigger == .L3 {
            // Degraded requests revoke the server scope. A legacy visual-only
            // response without either ID has no cancellable route.
            let legacyVisual = response["ok"] as? Bool == true && response["observation_id"] == nil
                && response["utterance_id"] == nil && triggerPayload.audioCaptions == nil
            if legacyVisual || triggerPayload.captureDegraded == true || outcome == "cancelled" {
                l3Scope = nil
            }
        }
        if (observed || (accepted && emitted)) && !hasVisionNetError {
            if modeAtTrigger == .L3, let delay = nextLook, delay.isFinite, delay > 0 {
                l3NextLook = now.addingTimeInterval(min(delay, Self.l3FrameLifetime))
            }
            lastProactiveTriggerAt = now
            lastRejectedTriggerAt = nil
            superModeBackoffUntil = nil
            if canReuseLastVision {
                staticVisionReuseCount += 1
            } else if (attachmentId != nil || triggerPayload.inlineFrame != nil)
                && (modeAtTrigger != .L3 || !l3HasPendingChange)
            {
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
            if modeAtTrigger == .L3 {
                // A transient failure releases the slot for a fresh observation.
                // Never resend the previous payload or create extra credit.
                let transient = hasVisionNetError || ["failed", "network_error", "timeout", "busy"].contains(outcome)
                l3RejectionGuard = transient ? 1 : Self.rejectedTriggerGuardSeconds
                lastRejectedTriggerAt = outcome == "cancelled" ? nil : clock.now
                if transient, l3Credits >= 1 { l3Baseline = nil }
            } else {
                lastRejectedTriggerAt = now
            }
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
        let generation = captureGeneration
        guard !suspended, req.screenMode == nil || req.screenMode == screenMode.rawValue,
              screenMode != .L1 || req.reason == "user_query" else {
            await postScreenFrameFailure(requestId: trimmedReqId, errorCode: "SCREEN_PERMISSION_DENIED")
            return false
        }
        let initialApp = await contextProvider.currentFrontmostApp()
        guard captureGeneration == generation,
              !excludedBundleIds.contains(initialApp.bundleId) else {
            await postScreenFrameFailure(requestId: trimmedReqId, errorCode: "SCREEN_PERMISSION_DENIED")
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

        guard await stillCurrent(initialApp, generation: generation, requirePermission: true) else {
            await postScreenFrameFailure(requestId: trimmedReqId, errorCode: "SCREEN_PERMISSION_DENIED")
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
        guard screenMode != .L0 else { return }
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
        windowKey: WindowKey,
        textChanged: Bool = false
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
            guard l3HasPendingChange, !l3Samples.isEmpty, l3Trigger == nil, l3Credits >= 1 else { return nil }
            // Ensure at least one pending new frame still survives inside the 30s lifetime.
            let newFrameCount = l3Samples.reduce(0) { $0 + ($1.isPrior ? 0 : 1) }
            guard newFrameCount > 0 else {
                l3HasPendingChange = false
                return nil
            }
            // The model can defer another look; an unchanged scene stays local.
            if let target = l3NextLook, now < target { return nil }
            let hasPriorHistory = l3Samples.contains(where: \.isPrior)
            let settled = l3SampleInterval > ScreenWatchMode.L3.pollIntervalSeconds!
            // Distinguish sharp action/subtitle turns (zero-wait with rolling prior history)
            // from gentle visual drift (gather >= 2 fresh frames so the arc unfolds before spending credit).
            let significantChange = frameDiffScore >= Self.visualChangeL3Threshold || textChanged
            let fastZeroWait = hasPriorHistory && significantChange && l3Samples.count >= 2
            let gradualProcessReady = hasPriorHistory && newFrameCount >= 2 && l3Samples.count >= 3
            let coldWindowArcReady = !hasPriorHistory && l3Samples.count >= 3
            if fastZeroWait || gradualProcessReady || coldWindowArcReady || settled || l3NextLook != nil {
                return DetectedProactive(
                    event: .visualChange,
                    context: "\(app.appName) 的近期画面",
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

    private func discardStagedFrame(_ id: String?) {
        guard let id else { return }
        let clientID = config.webClientId
        struct Discard: Encodable {
            let client_id: String
            let attachment_id: String
            let discard_only = true
        }
        Task { [httpClient, config] in
            _ = try? await httpClient.postJSON(url: config.studioURL(path: "/api/proactive/trigger"),
                body: Discard(client_id: clientID, attachment_id: id), timeout: 3)
        }
    }

    private func stageVisualFrame(_ encoded: EncodedFrame, precedingFrames: [InlinePriorScreenFrame]? = nil) async -> String? {
        let payload = StageAttachmentPayload(
            precedingFrames: precedingFrames,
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
        pollingTask = Task { [weak self] in
            var deadline = ContinuousClock.now + .seconds(interval)
            if mode == .L3 {
                _ = await self?.runSampleTick(primeL3: true)
            }
            while !Task.isCancelled {
                do {
                    try await Task.sleep(until: deadline, clock: .continuous)
                } catch {
                    break
                }
                guard !Task.isCancelled, let self else { break }
                let started = ContinuousClock.now
                await self.runScheduledTickIfIdle()
                if mode == .L3 {
                    let delay = await self.l3SampleInterval
                    deadline = started + .seconds(delay)
                } else {
                    deadline = .now + .seconds(interval)
                }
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

    private func expireStaleSpeechWaitIfNeeded(now: Date) async {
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
        if speakingExpired {
            await audioCaptionEngine.updateSpeakingState(
                isSpeaking: busyState.isSpeakingEffectively(now: now, maxSpeakingSeconds: superModeMaxSpeechDuration),
                at: now
            )
        }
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

    private func handleSuperModeSpeechWatchdogExpired(generation: UInt64) async {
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
        var clearedSpeaking = false
        if busyState.isSpeaking {
            busyState.isSpeaking = false
            busyState.speakingStartedAt = nil
            clearedSpeaking = true
        }
        if !isTickInFlight && !isBusyForMode(.L4, now: clock.now) {
            scheduleSuperModeChain(delaySeconds: 0.0, reason: "speech_watchdog_timeout")
        }
        if clearedSpeaking {
            let now = clock.now
            await audioCaptionEngine.updateSpeakingState(
                isSpeaking: busyState.isSpeakingEffectively(now: now, maxSpeakingSeconds: superModeMaxSpeechDuration),
                at: now
            )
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
        await expireStaleSpeechWaitIfNeeded(now: clock.now)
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
        await expireStaleSpeechWaitIfNeeded(now: clock.now)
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
        _ = await runSampleTick(primeL3: false, backgroundL3: true)
    }

    private func handleApplicationActivated(bundleID: String?) async {
        guard bundleID != PetConstants.bundleIdentifier || screenMode == .L3 else { return }
        captureProvider.invalidateFilterCache()
        await invalidateObservation(switchingTo: bundleID)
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
            ) { [weak self] note in
                let app = note.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
                let bundleID = app?.bundleIdentifier
                Task { [weak self] in
                    await self?.handleApplicationActivated(bundleID: bundleID)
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
                    await self?.notifyScreenSleepOrLock(locked: false)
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
