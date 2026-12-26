import AppKit
import Foundation
import ServiceManagement
import WebKit

public enum LaunchAtLoginStatus: Equatable, Sendable {
    case enabled
    case notRegistered
    case requiresApproval
    case notFound
    case unavailable(String)

    public static let moveToApplicationsHint = "建议将应用移至 /Applications 后再开启开机自启"
    public static let requiresApprovalHint = "请在「系统设置 → 通用 → 登录项」中允许惠惠桌宠"

    public var isEnabled: Bool {
        self == .enabled
    }

    public var hintText: String? {
        switch self {
        case .requiresApproval:
            return Self.requiresApprovalHint
        case .unavailable(let reason):
            return reason.isEmpty ? nil : reason
        case .enabled, .notRegistered, .notFound:
            return nil
        }
    }
}

public protocol LaunchAtLoginServiceProtocol: Sendable {
    var isInstalledInApplications: Bool { get }
    func currentStatus() -> LaunchAtLoginStatus
    func setEnabled(_ enabled: Bool) throws -> LaunchAtLoginStatus
}

public extension LaunchAtLoginServiceProtocol {
    var isInstalledInApplications: Bool { true }

    func statusHint(for status: LaunchAtLoginStatus) -> String? {
        if case .unavailable(let reason) = status, !reason.isEmpty {
            return reason
        }
        if case .requiresApproval = status {
            return isInstalledInApplications
                ? LaunchAtLoginStatus.requiresApprovalHint
                : "\(LaunchAtLoginStatus.moveToApplicationsHint)（需在系统设置登录项中批准）"
        }
        if !isInstalledInApplications {
            return LaunchAtLoginStatus.moveToApplicationsHint
        }
        return nil
    }
}

public struct SystemLaunchAtLoginService: LaunchAtLoginServiceProtocol {
    public let bundlePath: String

    public init(bundlePath: String = Bundle.main.bundlePath) {
        self.bundlePath = bundlePath
    }

    public var isInstalledInApplications: Bool {
        bundlePath.hasPrefix("/Applications/")
    }

    public func currentStatus() -> LaunchAtLoginStatus {
        switch SMAppService.mainApp.status {
        case .enabled:
            return .enabled
        case .notRegistered:
            return .notRegistered
        case .requiresApproval:
            return .requiresApproval
        case .notFound:
            return .notFound
        @unknown default:
            return .unavailable("未知登录项状态")
        }
    }

    public func setEnabled(_ enabled: Bool) throws -> LaunchAtLoginStatus {
        if enabled {
            try SMAppService.mainApp.register()
        } else {
            try SMAppService.mainApp.unregister()
        }
        return currentStatus()
    }
}

/// 380ms watch-indicator flash state machine driving the status bar dot pulse.
@MainActor
public final class WatchIndicatorFlashState {
    public private(set) var isFlashing: Bool = false
    public private(set) var flashCount: Int = 0
    public let durationMs: Int
    public var screenMode: ScreenWatchMode
    public var onChange: (() -> Void)?

    private var flashTask: Task<Void, Never>?

    public var flashAlpha: CGFloat {
        if isFlashing {
            return 1.0
        }
        switch screenMode {
        case .L0:
            return 0.35
        case .L1, .L2, .L3, .L4:
            return 0.90
        }
    }

    public init(
        durationMs: Int = PetConstants.watchFlashDurationMs,
        screenMode: ScreenWatchMode = .L2,
        onChange: (() -> Void)? = nil
    ) {
        self.durationMs = durationMs
        self.screenMode = screenMode
        self.onChange = onChange
    }

    public func triggerFlash() {
        flashTask?.cancel()
        isFlashing = true
        flashCount += 1
        onChange?()

        let delayNs = UInt64(max(0, durationMs)) * 1_000_000
        flashTask = Task { @MainActor [weak self] in
            if delayNs > 0 {
                try? await Task.sleep(nanoseconds: delayNs)
            }
            guard let self, !Task.isCancelled else { return }
            self.isFlashing = false
            self.flashTask = nil
            self.onChange?()
        }
    }

    public func cancel() {
        flashTask?.cancel()
        flashTask = nil
        if isFlashing {
            isFlashing = false
            onChange?()
        }
    }
}

/// Manages the persistent `NSStatusItem` (with 380ms watch-flash dot), the exact 8-item
/// right-click `NSMenu`, and the reusable standalone Studio `NSWindow`.
@MainActor
public final class StatusBarController: NSObject, NSWindowDelegate, NSMenuDelegate {
    public enum MenuItemID: Sendable {
        public static let contextCostume = "context.costume"
        public static let contextFocusMute = "context.focusMute"
        public static let contextScreenMode = "context.screenMode"
        public static let contextModel = "context.model"
        public static let contextAlwaysOnTop = "context.alwaysOnTop"
        public static let contextResize = "context.resize"
        public static let contextOpenStudio = "context.openStudio"
        public static let contextQuit = "context.quit"

        public static let statusOpenScreenCaptureSettings = "status.openScreenCaptureSettings"
        public static let statusHealth = "status.health"
        public static let statusOpenBrowser = "status.openBrowser"
        public static let statusOpenWindow = "status.openWindow"
        public static let statusRegionCapture = "status.regionCapture"
        public static let statusResetPositionAndSize = "status.resetPositionAndSize"
        public static let statusScreenMode = "status.screenMode"
        public static let statusLaunchAtLogin = "status.launchAtLogin"
        public static let statusLaunchAtLoginHint = "status.launchAtLoginHint"
        public static let statusQuit = "status.quit"
    }

    public nonisolated static let permissionAlertMenuTitle = "⚠️ 录屏权限未生效（点击检查系统授权）"

    public let config: PetRuntimeConfig
    public let launchAtLoginService: any LaunchAtLoginServiceProtocol
    public let flashState: WatchIndicatorFlashState

    public private(set) var syncState: SharedSyncState
    public private(set) var l3Budget: L3ObservationBudget
    public private(set) var l3VideoAudioCaptionEnabled: Bool
    public private(set) var healthStatus: BackendHealthStatus
    public private(set) var isAlwaysOnTop: Bool
    public private(set) var isResizeModeActive: Bool
    public private(set) var isCaptureDegraded: Bool
    public private(set) var statusItem: NSStatusItem?
    public private(set) var lastLaunchAtLoginError: String?

    public var onAction: ((PetMenuAction) -> Void)?
    public var standaloneWindowFactory: (@MainActor (URL) -> NSWindow)?

    private var standaloneStudioWindow: NSWindow?
    private var standaloneStudioWebView: WKWebView?

    public init(
        config: PetRuntimeConfig,
        launchAtLoginService: any LaunchAtLoginServiceProtocol = SystemLaunchAtLoginService(),
        initialSyncState: SharedSyncState = SharedSyncState(),
        initialHealthStatus: BackendHealthStatus = BackendHealthStatus(),
        isAlwaysOnTop: Bool = true,
        isResizeModeActive: Bool = false,
        isCaptureDegraded: Bool = false,
        flashDurationMs: Int = PetConstants.watchFlashDurationMs
    ) {
        self.config = config
        self.launchAtLoginService = launchAtLoginService
        self.syncState = initialSyncState
        let defaults = config.makeUserDefaults()
        let storedBudget = defaults.integer(forKey: L3ObservationBudget.defaultsKey)
        self.l3Budget = L3ObservationBudget(rawValue: storedBudget) ?? .standard
        self.l3VideoAudioCaptionEnabled = defaults.bool(forKey: PetConstants.l3VideoAudioCaptionDefaultsKey)
        self.healthStatus = initialHealthStatus
        self.isAlwaysOnTop = isAlwaysOnTop
        self.isResizeModeActive = isResizeModeActive
        self.isCaptureDegraded = isCaptureDegraded
        let initialMode = Self.parseScreenMode(initialSyncState.screenMode) ?? .L2
        self.flashState = WatchIndicatorFlashState(durationMs: flashDurationMs, screenMode: initialMode)
        super.init()
        self.flashState.onChange = { [weak self] in
            self?.refreshStatusItemButton()
        }
    }

    public var currentScreenMode: ScreenWatchMode {
        Self.parseScreenMode(syncState.screenMode) ?? .L2
    }

    private nonisolated static func parseScreenMode(_ raw: String?) -> ScreenWatchMode? {
        guard let raw else { return nil }
        return ScreenWatchMode(rawValue: raw.trimmingCharacters(in: .whitespacesAndNewlines).uppercased())
    }

    public var currentModelProfile: ModelProfile {
        syncState.modelProfile.flatMap(ModelProfile.init(rawValue:)) ?? .deepseek
    }

    public var currentOutfit: String {
        syncState.costumeState?.outfit ?? CostumeItem.defaultOutfit
    }

    public var currentCostumeSlots: CostumeSlots {
        syncState.costumeState?.slots ?? CostumeSlots()
    }

    public var isFocusMuted: Bool {
        syncState.petFocusMode == PetFocusMode.silentBubble.rawValue || syncState.globalMuted == true
    }

    public var currentFullscreenPolicy: FullscreenVoicePolicy {
        syncState.fullscreenVoicePolicy ?? FullscreenVoicePolicy()
    }

    // MARK: - Formatting & Icon Rendering

    public nonisolated static func ownershipLabel(_ ownership: ServiceOwnership) -> String {
        switch ownership {
        case .externalPreExisting:
            return "在线"
        case .spawnedByPet(let pid):
            return "托管中 (PID \(pid))"
        case .offline:
            return "离线"
        case .unknown:
            return "检测中"
        }
    }

    public nonisolated static func formatHealthBadge(
        status: BackendHealthStatus,
        studioPort: Int,
        ttsPort: Int
    ) -> String {
        "Studio :\(studioPort) \(ownershipLabel(status.studio)) · TTS :\(ttsPort) \(ownershipLabel(status.tts))"
    }

    public nonisolated static func dotColor(for mode: ScreenWatchMode) -> NSColor {
        switch mode {
        case .L0:
            return .systemGray
        case .L1:
            return NSColor(srgbRed: 0.06, green: 0.73, blue: 0.51, alpha: 1.0)
        case .L2:
            return NSColor(srgbRed: 0.96, green: 0.62, blue: 0.04, alpha: 1.0)
        case .L3:
            return NSColor(srgbRed: 0.86, green: 0.15, blue: 0.15, alpha: 1.0)
        case .L4:
            return NSColor(srgbRed: 0.68, green: 0.20, blue: 0.96, alpha: 1.0)
        }
    }

    public func makeStatusIcon(
        mode: ScreenWatchMode,
        isFlashing: Bool,
        alpha: CGFloat
    ) -> NSImage {
        let size = NSSize(width: 22, height: 18)
        let image = NSImage(size: size, flipped: false) { _ in
            NSColor.labelColor.setFill()
            NSColor.labelColor.setStroke()

            // Minimal witch-hat silhouette on the left 16x18 region.
            let brim = NSBezierPath(ovalIn: NSRect(x: 1.0, y: 3.0, width: 14.0, height: 3.4))
            brim.fill()

            let cone = NSBezierPath()
            cone.move(to: NSPoint(x: 3.6, y: 5.4))
            cone.line(to: NSPoint(x: 7.4, y: 15.2))
            cone.curve(
                to: NSPoint(x: 11.4, y: 12.6),
                controlPoint1: NSPoint(x: 9.0, y: 15.6),
                controlPoint2: NSPoint(x: 10.6, y: 14.4)
            )
            cone.line(to: NSPoint(x: 12.4, y: 5.4))
            cone.close()
            cone.fill()

            // Tiny 4-point crimson-demon star accent near upper right of the hat.
            let star = NSBezierPath()
            let cx: CGFloat = 14.2
            let cy: CGFloat = 13.4
            let rOuter: CGFloat = 2.0
            let rInner: CGFloat = 0.65
            star.move(to: NSPoint(x: cx, y: cy + rOuter))
            star.line(to: NSPoint(x: cx + rInner, y: cy + rInner))
            star.line(to: NSPoint(x: cx + rOuter, y: cy))
            star.line(to: NSPoint(x: cx + rInner, y: cy - rInner))
            star.line(to: NSPoint(x: cx, y: cy - rOuter))
            star.line(to: NSPoint(x: cx - rInner, y: cy - rInner))
            star.line(to: NSPoint(x: cx - rOuter, y: cy))
            star.line(to: NSPoint(x: cx - rInner, y: cy + rInner))
            star.close()
            star.fill()

            // Mode-tinted status dot pulsing when `isFlashing`.
            let baseColor = Self.dotColor(for: mode)
            let clampedAlpha = min(max(alpha, 0.0), 1.0)
            let dotCenter = NSPoint(x: 17.6, y: 4.8)
            if isFlashing {
                let haloRadius: CGFloat = 3.9
                let haloRect = NSRect(
                    x: dotCenter.x - haloRadius,
                    y: dotCenter.y - haloRadius,
                    width: haloRadius * 2,
                    height: haloRadius * 2
                )
                baseColor.withAlphaComponent(0.38).setFill()
                NSBezierPath(ovalIn: haloRect).fill()
            }

            let dotRadius: CGFloat = isFlashing ? 2.8 : 2.3
            let dotRect = NSRect(
                x: dotCenter.x - dotRadius,
                y: dotCenter.y - dotRadius,
                width: dotRadius * 2,
                height: dotRadius * 2
            )
            baseColor.withAlphaComponent(clampedAlpha).setFill()
            NSBezierPath(ovalIn: dotRect).fill()
            return true
        }
        image.isTemplate = false
        return image
    }

    // MARK: - Persistent Status Item

    public func setupStatusItem() {
        if statusItem == nil {
            statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        }
        refreshStatusItemButton()
        refreshStatusMenu()
    }

    public func teardownStatusItem() {
        flashState.cancel()
        if let item = statusItem {
            NSStatusBar.system.removeStatusItem(item)
            statusItem = nil
        }
    }

    public func refreshStatusItemButton() {
        guard let button = statusItem?.button else { return }
        button.image = makeStatusIcon(
            mode: currentScreenMode,
            isFlashing: flashState.isFlashing,
            alpha: flashState.flashAlpha
        )
        button.imagePosition = .imageOnly
        if isCaptureDegraded && currentScreenMode != .L0 {
            button.toolTip = "惠惠桌宠 · \(currentScreenMode.displayName) · 录屏权限未生效"
        } else {
            button.toolTip = "惠惠桌宠 · \(currentScreenMode.displayName)"
        }
        button.setAccessibilityLabel("惠惠桌宠")
    }

    public func refreshStatusMenu() {
        guard let item = statusItem else { return }
        item.menu = buildStatusMenu()
    }

    // MARK: - Right-Click 8-Item Context Menu

    /// Builds the exact 8-item primary right-click menu (excluding visual separators).
    public func buildContextMenu() -> NSMenu {
        let menu = NSMenu(title: "惠惠桌宠")
        menu.autoenablesItems = false

        // 1. 换装 (11 outfits + standard 3-slot accessories)
        let costumeItem = makeParentItem(title: "换装", id: MenuItemID.contextCostume)
        costumeItem.submenu = buildCostumeSubmenu()
        menu.addItem(costumeItem)

        // 2. 静音 / 纯气泡专注模式
        let focusItem = makeActionItem(
            title: "静音 / 纯气泡专注模式",
            id: MenuItemID.contextFocusMute,
            action: .toggleFocusMute,
            checked: isFocusMuted
        )
        menu.addItem(focusItem)

        // 3. 看屏模式 (L0..L4 + fullscreen voice policy toggles)
        let screenModeItem = makeParentItem(title: "看屏模式", id: MenuItemID.contextScreenMode)
        screenModeItem.submenu = buildScreenModeSubmenu(idPrefix: MenuItemID.contextScreenMode, includeFullscreenPolicy: true)
        menu.addItem(screenModeItem)

        // 4. 对话模型
        let modelItem = makeParentItem(title: "对话模型", id: MenuItemID.contextModel)
        modelItem.submenu = buildModelSubmenu()
        menu.addItem(modelItem)

        menu.addItem(.separator())

        // 5. 始终置顶
        let topItem = makeActionItem(
            title: "始终置顶",
            id: MenuItemID.contextAlwaysOnTop,
            action: .toggleAlwaysOnTop,
            checked: isAlwaysOnTop
        )
        menu.addItem(topItem)

        // 6. 调整大小
        let resizeItem = makeActionItem(
            title: "调整大小",
            id: MenuItemID.contextResize,
            action: .toggleResizeMode,
            checked: isResizeModeActive
        )
        let resizeSubmenu = NSMenu(title: "调整大小")
        resizeSubmenu.autoenablesItems = false
        resizeSubmenu.addItem(makeActionItem(
            title: isResizeModeActive ? "关闭 8 手柄边框" : "开启 8 手柄边框",
            id: "\(MenuItemID.contextResize).toggle",
            action: .toggleResizeMode,
            checked: isResizeModeActive
        ))
        resizeSubmenu.addItem(makeActionItem(
            title: "重置默认大小",
            id: "\(MenuItemID.contextResize).reset",
            action: .resetDefaultSize
        ))
        resizeItem.submenu = resizeSubmenu
        menu.addItem(resizeItem)

        menu.addItem(.separator())

        // 7. 打开完整工作台 (submenu for browser / standalone window; keeps 8 top-level items)
        let openStudioItem = makeActionItem(
            title: "打开完整工作台",
            id: MenuItemID.contextOpenStudio,
            action: .openFullStudio(inWindow: false)
        )
        let studioSubmenu = NSMenu(title: "打开完整工作台")
        studioSubmenu.autoenablesItems = false
        studioSubmenu.addItem(makeActionItem(
            title: "在默认浏览器打开",
            id: "\(MenuItemID.contextOpenStudio).browser",
            action: .openFullStudio(inWindow: false)
        ))
        studioSubmenu.addItem(makeActionItem(
            title: "在独立窗口打开",
            id: "\(MenuItemID.contextOpenStudio).window",
            action: .openFullStudio(inWindow: true)
        ))
        openStudioItem.submenu = studioSubmenu
        menu.addItem(openStudioItem)

        // 8. 退出惠惠桌宠
        menu.addItem(makeActionItem(
            title: "退出惠惠桌宠",
            id: MenuItemID.contextQuit,
            action: .quit
        ))

        return menu
    }

    public func popUpContextMenu(with event: NSEvent, for view: NSView) {
        let menu = buildContextMenu()
        NSMenu.popUpContextMenu(menu, with: event, for: view)
    }

    // MARK: - Top Status Bar Menu

    public func buildStatusMenu() -> NSMenu {
        let menu = NSMenu(title: "惠惠桌宠")
        menu.autoenablesItems = false

        if isCaptureDegraded && currentScreenMode != .L0 {
            menu.addItem(makeActionItem(
                title: Self.permissionAlertMenuTitle,
                id: MenuItemID.statusOpenScreenCaptureSettings,
                action: .openScreenCaptureSettings
            ))
            menu.addItem(.separator())
        }

        let healthItem = NSMenuItem(
            title: Self.formatHealthBadge(
                status: healthStatus,
                studioPort: config.studioPort,
                ttsPort: config.ttsPort
            ),
            action: nil,
            keyEquivalent: ""
        )
        healthItem.identifier = NSUserInterfaceItemIdentifier(MenuItemID.statusHealth)
        healthItem.isEnabled = false
        menu.addItem(healthItem)

        menu.addItem(.separator())

        menu.addItem(makeActionItem(
            title: "打开完整工作台（浏览器）",
            id: MenuItemID.statusOpenBrowser,
            action: .openFullStudio(inWindow: false)
        ))
        menu.addItem(makeActionItem(
            title: "打开完整工作台（独立窗口）",
            id: MenuItemID.statusOpenWindow,
            action: .openFullStudio(inWindow: true)
        ))
        menu.addItem(makeActionItem(
            title: "框选区域截图提问",
            id: MenuItemID.statusRegionCapture,
            action: .requestRegionCapture
        ))
        menu.addItem(makeActionItem(
            title: "重置位置与默认大小",
            id: MenuItemID.statusResetPositionAndSize,
            action: .resetPositionAndSize
        ))

        menu.addItem(.separator())

        let screenModeItem = makeParentItem(title: "看屏模式", id: MenuItemID.statusScreenMode)
        screenModeItem.submenu = buildScreenModeSubmenu(
            idPrefix: MenuItemID.statusScreenMode,
            includeFullscreenPolicy: true
        )
        menu.addItem(screenModeItem)

        menu.addItem(.separator())

        let loginStatus = launchAtLoginService.currentStatus()
        menu.addItem(makeActionItem(
            title: "开机自动启动",
            id: MenuItemID.statusLaunchAtLogin,
            action: .toggleLaunchAtLogin,
            checked: loginStatus.isEnabled
        ))
        if let hint = lastLaunchAtLoginError ?? launchAtLoginService.statusHint(for: loginStatus) {
            let hintItem = NSMenuItem(title: hint, action: nil, keyEquivalent: "")
            hintItem.identifier = NSUserInterfaceItemIdentifier(MenuItemID.statusLaunchAtLoginHint)
            hintItem.isEnabled = false
            hintItem.attributedTitle = NSAttributedString(
                string: hint,
                attributes: [
                    .font: NSFont.systemFont(ofSize: 11),
                    .foregroundColor: NSColor.secondaryLabelColor,
                ]
            )
            menu.addItem(hintItem)
        }

        menu.addItem(.separator())

        menu.addItem(makeActionItem(
            title: "退出惠惠桌宠",
            id: MenuItemID.statusQuit,
            action: .quit
        ))

        return menu
    }

    // MARK: - Submenus

    private func buildCostumeSubmenu() -> NSMenu {
        let submenu = NSMenu(title: "换装")
        submenu.autoenablesItems = false
        let activeOutfit = currentOutfit

        for outfit in CostumeCatalog.allEleven {
            submenu.addItem(makeActionItem(
                title: outfit.name,
                id: "\(MenuItemID.contextCostume).outfit.\(outfit.id)",
                action: .setCostume(outfit: outfit.id),
                checked: activeOutfit == outfit.id
            ))
        }

        submenu.addItem(.separator())
        let header = NSMenuItem.sectionHeader(title: "常服配饰")
        header.identifier = NSUserInterfaceItemIdentifier("\(MenuItemID.contextCostume).slotsHeader")
        submenu.addItem(header)

        let slots = currentCostumeSlots
        let slotsEnabled = activeOutfit == "standard"
        let headgearOptions: [(target: String, title: String)] = [
            ("none", "无头饰"),
            ("wizard_hat", "魔导帽"),
            ("beast_ears", "兽耳"),
        ]
        for option in headgearOptions {
            let item = makeActionItem(
                title: option.title,
                id: "\(MenuItemID.contextCostume).slot.headgear.\(option.target)",
                action: .setCostumeSlot(slot: "headgear", target: option.target),
                checked: slots.headgear == option.target
            )
            item.isEnabled = slotsEnabled
            if !slotsEnabled {
                item.toolTip = "仅红魔冒险者常服可切换配饰"
            }
            submenu.addItem(item)
        }

        let capeOn = slots.cape == "on"
        let capeItem = makeActionItem(
            title: "披风",
            id: "\(MenuItemID.contextCostume).slot.cape",
            action: .setCostumeSlot(slot: "cape", target: capeOn ? "off" : "on"),
            checked: capeOn
        )
        capeItem.isEnabled = slotsEnabled
        submenu.addItem(capeItem)

        let eyepatchOn = slots.eyepatch == "on"
        let eyepatchItem = makeActionItem(
            title: "眼罩",
            id: "\(MenuItemID.contextCostume).slot.eyepatch",
            action: .setCostumeSlot(slot: "eyepatch", target: eyepatchOn ? "off" : "on"),
            checked: eyepatchOn
        )
        eyepatchItem.isEnabled = slotsEnabled
        submenu.addItem(eyepatchItem)

        return submenu
    }

    private func buildScreenModeSubmenu(idPrefix: String, includeFullscreenPolicy: Bool = true) -> NSMenu {
        let submenu = NSMenu(title: "看屏模式")
        submenu.autoenablesItems = false
        let activeMode = currentScreenMode

        if isCaptureDegraded && activeMode != .L0 {
            submenu.addItem(makeActionItem(
                title: Self.permissionAlertMenuTitle,
                id: "\(idPrefix).openScreenCaptureSettings",
                action: .openScreenCaptureSettings
            ))
            submenu.addItem(.separator())
        }

        let modeHeader = NSMenuItem.sectionHeader(title: "看屏档位（五选一）")
        modeHeader.identifier = NSUserInterfaceItemIdentifier("\(idPrefix).modeHeader")
        submenu.addItem(modeHeader)

        for mode in ScreenWatchMode.allCases {
            let item = makeActionItem(
                title: mode.displayName,
                id: "\(idPrefix).\(mode.rawValue)",
                action: .setScreenMode(mode),
                checked: activeMode == mode
            )
            if mode == .L3 { item.toolTip = mode.shortDescription }
            submenu.addItem(item)
        }

        if activeMode == .L3 {
            let budgetItem = makeParentItem(title: "自动看图预算（平均每分钟 \(l3Budget.rawValue) 组）", id: "\(idPrefix).budget")
            let options = NSMenu(title: "自动看图预算")
            options.autoenablesItems = false
            for budget in L3ObservationBudget.allCases {
                let option = makeActionItem(
                    title: "平均每分钟 \(budget.rawValue) 组" + (budget == .standard ? "（默认）" : ""),
                    id: "\(idPrefix).budget.\(budget.rawValue)",
                    action: .setL3Budget(budget),
                    checked: budget == l3Budget
                )
                option.toolTip = "L3 按长期平均控制自动看图组数，允许短时连续观察。模型保持安静时，看图也会消耗 Token。"
                options.addItem(option)
            }
            budgetItem.submenu = options
            submenu.addItem(.separator())
            submenu.addItem(budgetItem)

            let videoAudioCaptionItem = makeActionItem(
                title: "视频音频字幕助攻（仅视频窗口）",
                id: "\(idPrefix).videoAudioCaption",
                action: .setL3VideoAudioCaption(!l3VideoAudioCaptionEnabled),
                checked: l3VideoAudioCaptionEnabled
            )
            videoAudioCaptionItem.toolTip = "按应用采集系统音频，无法隔离同一应用的标签页。仅本机转写，有效对白随画面交给当前模型。"
            submenu.addItem(videoAudioCaptionItem)
            if l3VideoAudioCaptionEnabled {
                let authorize = makeActionItem(
                    title: "允许当前浏览器应用音频（切窗失效）",
                    id: "\(idPrefix).browserAudio", action: .authorizeBrowserAudio, checked: false
                )
                authorize.toolTip = "仅在可信视频页使用。可能包含同一浏览器其他标签页的声音。Chrome 首次使用可能另需允许系统音频录制，不使用麦克风。"
                submenu.addItem(authorize)
            }
            let diagnostics = makeParentItem(title: "最近一次观察与播放", id: "\(idPrefix).diagnostics")
            let detail = NSMenu(title: "L3")
            detail.delegate = self
            menuNeedsUpdate(detail)
            diagnostics.submenu = detail
            submenu.addItem(diagnostics)
        }

        if includeFullscreenPolicy {
            let policy = currentFullscreenPolicy
            submenu.addItem(.separator())

            let fsHeader = NSMenuItem.sectionHeader(title: "全屏免打扰出声设置")
            fsHeader.identifier = NSUserInterfaceItemIdentifier("\(idPrefix).fsHeader")
            submenu.addItem(fsHeader)

            let videoItem: NSMenuItem
            switch activeMode {
            case .L0:
                videoItem = NSMenuItem(title: "全屏看视频时允许出声", action: nil, keyEquivalent: "")
                videoItem.identifier = NSUserInterfaceItemIdentifier("\(idPrefix).fs.video")
                videoItem.state = .off
                videoItem.isEnabled = false
            case .L1, .L2, .L3, .L4:
                let videoAllowed = policy.video == VoicePolicy.allowVoice.rawValue
                videoItem = makeActionItem(
                    title: "全屏看视频时允许出声",
                    id: "\(idPrefix).fs.video",
                    action: .setFullscreenPolicy(
                        video: videoAllowed ? VoicePolicy.silentBubble.rawValue : VoicePolicy.allowVoice.rawValue,
                        gameL2: nil,
                        gameL3: nil
                    ),
                    checked: videoAllowed
                )
            }
            submenu.addItem(videoItem)

            let gameItem: NSMenuItem
            switch activeMode {
            case .L0, .L1:
                gameItem = NSMenuItem(title: "全屏玩游戏时允许出声", action: nil, keyEquivalent: "")
                gameItem.identifier = NSUserInterfaceItemIdentifier("\(idPrefix).fs.game")
                gameItem.state = .off
                gameItem.isEnabled = false
            case .L2:
                let gameL2Allowed = policy.gameL2 == VoicePolicy.allowVoice.rawValue
                gameItem = makeActionItem(
                    title: "全屏玩游戏时允许出声",
                    id: "\(idPrefix).fs.game",
                    action: .setFullscreenPolicy(
                        video: nil,
                        gameL2: gameL2Allowed ? VoicePolicy.silentBubble.rawValue : VoicePolicy.allowVoice.rawValue,
                        gameL3: nil
                    ),
                    checked: gameL2Allowed
                )
            case .L3, .L4:
                let gameL3Allowed = policy.gameL3 == VoicePolicy.allowVoice.rawValue
                gameItem = makeActionItem(
                    title: "全屏玩游戏时允许出声",
                    id: "\(idPrefix).fs.game",
                    action: .setFullscreenPolicy(
                        video: nil,
                        gameL2: nil,
                        gameL3: gameL3Allowed ? VoicePolicy.silentBubble.rawValue : VoicePolicy.allowVoice.rawValue
                    ),
                    checked: gameL3Allowed
                )
            }
            submenu.addItem(gameItem)
        }

        return submenu
    }

    private func buildModelSubmenu() -> NSMenu {
        let submenu = NSMenu(title: "对话模型")
        submenu.autoenablesItems = false
        let activeProfile = currentModelProfile

        for profile in ModelProfile.allCases {
            submenu.addItem(makeActionItem(
                title: profile.displayName,
                id: "\(MenuItemID.contextModel).\(profile.rawValue)",
                action: .setModelProfile(profile),
                checked: activeProfile == profile
            ))
        }

        return submenu
    }

    // MARK: - State Setters & Actions

    func updateL3Budget(_ budget: L3ObservationBudget) {
        l3Budget = budget
        config.makeUserDefaults().set(budget.rawValue, forKey: L3ObservationBudget.defaultsKey)
        refreshStatusMenu()
    }

    public func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        menu.autoenablesItems = false
        for line in L3Diagnostics.shared.lines(enabled: l3VideoAudioCaptionEnabled) {
            let row = NSMenuItem(title: line, action: nil, keyEquivalent: "")
            row.isEnabled = false
            menu.addItem(row)
        }
    }

    public func updateL3VideoAudioCaptionEnabled(_ enabled: Bool) {
        l3VideoAudioCaptionEnabled = enabled
        config.makeUserDefaults().set(enabled, forKey: PetConstants.l3VideoAudioCaptionDefaultsKey)
        refreshStatusMenu()
    }

    public func updateSyncState(_ state: SharedSyncState) {
        syncState = state
        flashState.screenMode = currentScreenMode
        refreshStatusItemButton()
        refreshStatusMenu()
    }

    public func updateHealthStatus(_ status: BackendHealthStatus) {
        healthStatus = status
        refreshStatusMenu()
    }

    public func updateAlwaysOnTop(_ enabled: Bool) {
        isAlwaysOnTop = enabled
    }

    public func updateResizeMode(_ active: Bool) {
        isResizeModeActive = active
    }

    public func updateCaptureDegraded(_ degraded: Bool) {
        guard isCaptureDegraded != degraded else { return }
        isCaptureDegraded = degraded
        refreshStatusItemButton()
        refreshStatusMenu()
    }

    public func flashWatchIndicator() {
        flashState.triggerFlash()
    }

    @discardableResult
    public func toggleLaunchAtLogin() -> LaunchAtLoginStatus {
        let current = launchAtLoginService.currentStatus()
        let desired = !current.isEnabled
        do {
            let updated = try launchAtLoginService.setEnabled(desired)
            lastLaunchAtLoginError = nil
            refreshStatusMenu()
            return updated
        } catch {
            lastLaunchAtLoginError = "开机自启设置失败：\(error.localizedDescription)"
            refreshStatusMenu()
            return launchAtLoginService.currentStatus()
        }
    }

    @discardableResult
    public func openStudioInStandaloneWindow(url: URL) -> NSWindow {
        if let existing = standaloneStudioWindow {
            if let webView = standaloneStudioWebView, webView.url != url {
                webView.load(URLRequest(url: url))
            }
            existing.makeKeyAndOrderFront(nil)
            return existing
        }

        if let factory = standaloneWindowFactory {
            let window = factory(url)
            window.delegate = self
            standaloneStudioWindow = window
            return window
        }

        let visibleFrame = (NSScreen.main ?? NSScreen.screens.first)?.visibleFrame
            ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        let width = min(CGFloat(1440), visibleFrame.width)
        let height = min(CGFloat(900), visibleFrame.height)
        let origin = NSPoint(
            x: visibleFrame.minX + (visibleFrame.width - width) * 0.5,
            y: visibleFrame.minY + (visibleFrame.height - height) * 0.5
        )
        let frame = NSRect(origin: origin, size: NSSize(width: width, height: height))

        let window = NSWindow(
            contentRect: frame,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "Megumin Live2D Studio"
        window.minSize = NSSize(width: min(960, width), height: min(600, height))
        window.isReleasedWhenClosed = false
        window.delegate = self

        let webConfig = WKWebViewConfiguration()
        webConfig.mediaTypesRequiringUserActionForPlayback = []
        let webView = WKWebView(frame: NSRect(origin: .zero, size: frame.size), configuration: webConfig)
        webView.autoresizingMask = [.width, .height]
        webView.load(URLRequest(url: url))
        window.contentView = webView

        standaloneStudioWindow = window
        standaloneStudioWebView = webView
        window.makeKeyAndOrderFront(nil)
        return window
    }

    public func windowWillClose(_ notification: Notification) {
        guard let closing = notification.object as? NSWindow,
              closing === standaloneStudioWindow else {
            return
        }
        standaloneStudioWebView?.stopLoading()
        standaloneStudioWebView?.loadHTMLString("", baseURL: nil)
        closing.contentView = nil
        standaloneStudioWebView = nil
        standaloneStudioWindow = nil
    }

    // MARK: - Helpers

    private func makeParentItem(title: String, id: String) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        item.identifier = NSUserInterfaceItemIdentifier(id)
        item.isEnabled = true
        return item
    }

    private func makeActionItem(
        title: String,
        id: String,
        action: PetMenuAction,
        checked: Bool = false
    ) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: #selector(handleMenuItem(_:)), keyEquivalent: "")
        item.identifier = NSUserInterfaceItemIdentifier(id)
        item.target = self
        item.representedObject = MenuActionBox(action)
        item.state = checked ? .on : .off
        item.isEnabled = true
        return item
    }

    @objc private func handleMenuItem(_ sender: NSMenuItem) {
        guard let box = sender.representedObject as? MenuActionBox else { return }
        if case .toggleLaunchAtLogin = box.action {
            _ = toggleLaunchAtLogin()
        }
        onAction?(box.action)
    }
}

private final class MenuActionBox: NSObject {
    let action: PetMenuAction

    init(_ action: PetMenuAction) {
        self.action = action
        super.init()
    }
}
