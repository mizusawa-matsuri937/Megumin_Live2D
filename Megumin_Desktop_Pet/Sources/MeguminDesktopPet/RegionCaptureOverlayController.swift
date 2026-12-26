import AppKit
import CoreGraphics
import Foundation
import ScreenCaptureKit

public struct RegionCaptureImage: Equatable, Codable, Sendable {
    public let mimeType: String
    public let dataB64: String
    public let width: Int
    public let height: Int

    public init(mimeType: String = "image/jpeg", dataB64: String, width: Int, height: Int) {
        self.mimeType = mimeType
        self.dataB64 = dataB64
        self.width = width
        self.height = height
    }
}

public enum RegionCaptureResult: Equatable, Sendable {
    case captured(RegionCaptureImage)
    case cancelled
    case permissionDenied
    case failed(String)
}

/// Pure, deterministic coordinate conversion and pure-memory JPEG encoding for
/// multi-screen Retina region capture (zero disk I/O, zero pasteboard writes).
public enum RegionCaptureGeometry: Sendable {
    public static let minimumSelectionSidePt: CGFloat = 4.0
    public static let defaultMaxLongEdge: Int = 1440
    public static let defaultCompressionFactor: Double = 0.84
    public static let defaultMaxDecodedBytes: Int = 6_291_456

    public struct CaptureRectResult: Equatable, Sendable {
        public let sourceRectPoints: CGRect
        public let pixelWidth: Int
        public let pixelHeight: Int
        public let outputWidth: Int
        public let outputHeight: Int

        public init(
            sourceRectPoints: CGRect,
            pixelWidth: Int,
            pixelHeight: Int,
            outputWidth: Int,
            outputHeight: Int
        ) {
            self.sourceRectPoints = sourceRectPoints
            self.pixelWidth = pixelWidth
            self.pixelHeight = pixelHeight
            self.outputWidth = outputWidth
            self.outputHeight = outputHeight
        }
    }

    /// Converts AppKit screen-global bottom-left `selectionInScreenPoints` into
    /// `SCStreamConfiguration.sourceRect` expressed in target `NSScreen`-local top-left
    /// point coordinates, clamped to the screen bounds. Returns `nil` when either side
    /// is smaller than `4pt`.
    public static func computeSourceRect(
        selectionInScreenPoints: CGRect,
        screenFrame: CGRect,
        backingScaleFactor: CGFloat,
        maxLongEdge: Int = defaultMaxLongEdge
    ) -> CaptureRectResult? {
        guard screenFrame.width > 0,
              screenFrame.height > 0,
              backingScaleFactor > 0,
              backingScaleFactor.isFinite,
              maxLongEdge > 0 else {
            return nil
        }

        let rect = selectionInScreenPoints.standardized
        let rawMinX = rect.minX - screenFrame.minX
        let rawMinY = screenFrame.maxY - rect.maxY
        let rawMaxX = rect.maxX - screenFrame.minX
        let rawMaxY = screenFrame.maxY - rect.minY

        let clampedMinX = min(max(rawMinX, 0), screenFrame.width)
        let clampedMinY = min(max(rawMinY, 0), screenFrame.height)
        let clampedMaxX = min(max(rawMaxX, 0), screenFrame.width)
        let clampedMaxY = min(max(rawMaxY, 0), screenFrame.height)

        let width = clampedMaxX - clampedMinX
        let height = clampedMaxY - clampedMinY
        guard width >= minimumSelectionSidePt, height >= minimumSelectionSidePt else {
            return nil
        }

        let sourceRect = CGRect(x: clampedMinX, y: clampedMinY, width: width, height: height)
        let pixelWidth = max(1, Int((width * backingScaleFactor).rounded()))
        let pixelHeight = max(1, Int((height * backingScaleFactor).rounded()))
        let (outputWidth, outputHeight) = scaledDimensions(
            width: pixelWidth,
            height: pixelHeight,
            maxLongEdge: maxLongEdge
        )

        return CaptureRectResult(
            sourceRectPoints: sourceRect,
            pixelWidth: pixelWidth,
            pixelHeight: pixelHeight,
            outputWidth: outputWidth,
            outputHeight: outputHeight
        )
    }

    public static func shouldExcludeApplication(
        bundleIdentifier: String,
        processID: pid_t,
        selfBundleId: String = PetConstants.bundleIdentifier,
        selfPID: pid_t = ProcessInfo.processInfo.processIdentifier
    ) -> Bool {
        bundleIdentifier == selfBundleId || processID == selfPID
    }

    /// Downscales (never upscales) and encodes `image` as JPEG purely in memory,
    /// stepping down compression quality when the encoded size exceeds `maxDecodedBytes`.
    public static func encodeJPEGInMemory(
        _ image: CGImage,
        maxLongEdge: Int = defaultMaxLongEdge,
        compressionFactor: Double = defaultCompressionFactor,
        maxDecodedBytes: Int = defaultMaxDecodedBytes
    ) -> (data: Data, width: Int, height: Int)? {
        guard image.width > 0,
              image.height > 0,
              maxLongEdge > 0,
              maxDecodedBytes > 0 else {
            return nil
        }

        let (targetWidth, targetHeight) = scaledDimensions(
            width: image.width,
            height: image.height,
            maxLongEdge: maxLongEdge
        )

        let preparedImage: CGImage
        if targetWidth != image.width || targetHeight != image.height {
            let colorSpace: CGColorSpace
            if let existing = image.colorSpace, existing.model == .rgb {
                colorSpace = existing
            } else {
                colorSpace = CGColorSpaceCreateDeviceRGB()
            }
            let bitmapInfo = CGImageAlphaInfo.noneSkipLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue
            guard let context = CGContext(
                data: nil,
                width: targetWidth,
                height: targetHeight,
                bitsPerComponent: 8,
                bytesPerRow: 0,
                space: colorSpace,
                bitmapInfo: bitmapInfo
            ) else {
                return nil
            }
            context.interpolationQuality = .high
            context.draw(image, in: CGRect(x: 0, y: 0, width: targetWidth, height: targetHeight))
            guard let scaled = context.makeImage() else {
                return nil
            }
            preparedImage = scaled
        } else {
            preparedImage = image
        }

        let bitmapRep = NSBitmapImageRep(cgImage: preparedImage)
        let startQuality = min(max(compressionFactor, 0.1), 1.0)
        var qualities: [Double] = [startQuality]
        for step in [0.84, 0.72, 0.60, 0.45] where step < startQuality - 0.001 {
            qualities.append(step)
        }

        for quality in qualities {
            if let data = bitmapRep.representation(
                using: .jpeg,
                properties: [.compressionFactor: NSNumber(value: quality)]
            ), data.count <= maxDecodedBytes {
                return (data: data, width: targetWidth, height: targetHeight)
            }
        }
        return nil
    }

    private static func scaledDimensions(width: Int, height: Int, maxLongEdge: Int) -> (Int, Int) {
        let longEdge = max(width, height)
        guard longEdge > maxLongEdge else {
            return (width, height)
        }
        let scale = Double(maxLongEdge) / Double(longEdge)
        let outW = min(maxLongEdge, max(1, Int((Double(width) * scale).rounded())))
        let outH = min(maxLongEdge, max(1, Int((Double(height) * scale).rounded())))
        return (outW, outH)
    }
}

/// Full-screen crosshair overlay for pure-memory region capture via `SCScreenshotManager`.
@MainActor
public final class RegionCaptureOverlayController: NSObject {
    public typealias CaptureExecutor = @MainActor (
        _ rect: RegionCaptureGeometry.CaptureRectResult,
        _ displayID: CGDirectDisplayID,
        _ maxLongEdge: Int
    ) async -> RegionCaptureResult

    public var maxLongEdge: Int
    public var overlayDismissDelayNanoseconds: UInt64 = 30_000_000
    public var captureExecutor: CaptureExecutor?
    public var onCaptureSampleTriggered: (() -> Void)?

    public private(set) var isActive: Bool = false
    private let permissionProvider: any ScreenCaptureProviderProtocol

    private var overlayPanel: RegionCaptureOverlayPanel?
    private var activeScreen: NSScreen?
    private var activeCompletion: (@MainActor (RegionCaptureResult) -> Void)?
    private var captureTask: Task<Void, Never>?
    private var captureGeneration: UInt64 = 0
    private var crosshairPushed: Bool = false

    public init(
        maxLongEdge: Int = RegionCaptureGeometry.defaultMaxLongEdge,
        captureExecutor: CaptureExecutor? = nil,
        permissionProvider: any ScreenCaptureProviderProtocol = SystemScreenCaptureProvider()
    ) {
        self.permissionProvider = permissionProvider
        self.maxLongEdge = maxLongEdge
        self.captureExecutor = captureExecutor
        super.init()
    }

    public nonisolated static func encodeJPEGInMemory(
        _ image: CGImage,
        maxLongEdge: Int = RegionCaptureGeometry.defaultMaxLongEdge,
        compressionFactor: Double = RegionCaptureGeometry.defaultCompressionFactor,
        maxDecodedBytes: Int = RegionCaptureGeometry.defaultMaxDecodedBytes
    ) -> (data: Data, width: Int, height: Int)? {
        RegionCaptureGeometry.encodeJPEGInMemory(
            image,
            maxLongEdge: maxLongEdge,
            compressionFactor: compressionFactor,
            maxDecodedBytes: maxDecodedBytes
        )
    }

    public static func displayID(for screen: NSScreen) -> CGDirectDisplayID? {
        (screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber)?.uint32Value
    }

    public static func screenContaining(point: CGPoint) -> NSScreen? {
        NSScreen.screens.first { NSMouseInRect(point, $0.frame, false) }
    }

    public func beginCapture(
        on screen: NSScreen? = nil,
        completion: @escaping @MainActor (RegionCaptureResult) -> Void
    ) {
        if isActive || captureTask != nil {
            cancel()
        }

        guard let targetScreen = screen
            ?? Self.screenContaining(point: NSEvent.mouseLocation)
            ?? NSScreen.main
            ?? NSScreen.screens.first else {
            completion(.failed("no_available_screen"))
            return
        }

        let screenFrame = targetScreen.frame
        let scale = targetScreen.backingScaleFactor
        let targetDisplayID = Self.displayID(for: targetScreen) ?? CGMainDisplayID()

        let panel = RegionCaptureOverlayPanel(contentRect: screenFrame)
        let overlayView = RegionCaptureOverlayView(
            frame: NSRect(origin: .zero, size: screenFrame.size),
            screenFrame: screenFrame
        )
        overlayView.onCancel = { [weak self] in
            self?.cancel()
        }
        overlayView.onSelectionFinished = { [weak self] selectionRect in
            self?.completeSelection(
                inScreenPoints: selectionRect,
                screenFrame: screenFrame,
                backingScaleFactor: scale,
                displayID: targetDisplayID
            )
        }
        panel.contentView = overlayView

        captureGeneration &+= 1
        overlayPanel = panel
        activeScreen = targetScreen
        activeCompletion = completion
        isActive = true

        panel.makeKeyAndOrderFront(nil)
        panel.makeFirstResponder(overlayView)
        NSCursor.crosshair.push()
        crosshairPushed = true
    }

    public func cancel() {
        captureGeneration &+= 1
        captureTask?.cancel()
        captureTask = nil
        dismissOverlayPanelOnly()
        let shouldNotify = isActive || activeCompletion != nil
        isActive = false
        let completion = activeCompletion
        activeCompletion = nil
        if shouldNotify {
            completion?(.cancelled)
        }
    }

    /// Finalizes a dragged selection: dismisses the overlay, computes local top-left
    /// Retina coordinates, runs `captureExecutor` (or `SCScreenshotManager`), and delivers
    /// the pure-memory result. Keeps `isActive == true` and retains `activeCompletion`
    /// until the async delay and capture finish so mid-capture `cancel()` fires `.cancelled`
    /// exactly once.
    public func completeSelection(
        inScreenPoints selectionRect: CGRect,
        screenFrame: CGRect,
        backingScaleFactor: CGFloat,
        displayID: CGDirectDisplayID,
        completion: (@MainActor (RegionCaptureResult) -> Void)? = nil
    ) {
        if let completion {
            if isActive || captureTask != nil || activeCompletion != nil {
                cancel()
            }
            activeCompletion = completion
        } else {
            captureTask?.cancel()
            captureTask = nil
        }

        captureGeneration &+= 1
        let generation = captureGeneration
        dismissOverlayPanelOnly()
        isActive = true

        guard let computed = RegionCaptureGeometry.computeSourceRect(
            selectionInScreenPoints: selectionRect,
            screenFrame: screenFrame,
            backingScaleFactor: backingScaleFactor,
            maxLongEdge: maxLongEdge
        ) else {
            finishCapture(with: .cancelled, generation: generation)
            return
        }

        captureTask = Task { @MainActor [weak self] in
            guard let self, self.captureGeneration == generation else { return }
            if self.overlayDismissDelayNanoseconds > 0 {
                try? await Task.sleep(nanoseconds: self.overlayDismissDelayNanoseconds)
            }
            guard !Task.isCancelled, self.captureGeneration == generation else { return }

            let result: RegionCaptureResult
            if let executor = self.captureExecutor {
                self.onCaptureSampleTriggered?()
                result = await executor(computed, displayID, self.maxLongEdge)
            } else {
                result = await self.performSystemCapture(rect: computed, displayID: displayID)
            }

            guard !Task.isCancelled, self.captureGeneration == generation else { return }
            self.finishCapture(with: result, generation: generation)
        }
    }

    private func finishCapture(with result: RegionCaptureResult, generation: UInt64) {
        guard captureGeneration == generation else { return }
        captureTask = nil
        dismissOverlayPanelOnly()
        isActive = false
        let completion = activeCompletion
        activeCompletion = nil
        completion?(result)
    }

    private func dismissOverlayPanelOnly() {
        if crosshairPushed {
            NSCursor.pop()
            crosshairPushed = false
        }
        if let panel = overlayPanel {
            panel.orderOut(nil)
            panel.close()
        }
        overlayPanel = nil
        activeScreen = nil
    }

    private func performSystemCapture(
        rect: RegionCaptureGeometry.CaptureRectResult,
        displayID: CGDirectDisplayID
    ) async -> RegionCaptureResult {
        guard permissionProvider.hasPermission() || permissionProvider.requestPermissionOnce() else {
            return .permissionDenied
        }

        do {
            let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
            guard let display = content.displays.first(where: { $0.displayID == displayID })
                ?? content.displays.first else {
                return .failed("display_not_found")
            }

            let selfPID = ProcessInfo.processInfo.processIdentifier
            let excludedApps = content.applications.filter { app in
                RegionCaptureGeometry.shouldExcludeApplication(
                    bundleIdentifier: app.bundleIdentifier,
                    processID: app.processID,
                    selfPID: selfPID
                )
            }

            let filter = SCContentFilter(
                display: display,
                excludingApplications: excludedApps,
                exceptingWindows: []
            )
            let config = SCStreamConfiguration()
            config.sourceRect = rect.sourceRectPoints
            config.width = rect.outputWidth
            config.height = rect.outputHeight
            config.showsCursor = false
            config.scalesToFit = true

            onCaptureSampleTriggered?()
            let cgImage = try await SCScreenshotManager.captureImage(
                contentFilter: filter,
                configuration: config
            )
            guard let encoded = RegionCaptureGeometry.encodeJPEGInMemory(
                cgImage,
                maxLongEdge: maxLongEdge
            ) else {
                return .failed("jpeg_encode_failed")
            }
            let dataB64 = encoded.data.base64EncodedString()
            return .captured(RegionCaptureImage(
                mimeType: "image/jpeg",
                dataB64: dataB64,
                width: encoded.width,
                height: encoded.height
            ))
        } catch {
            if ScreenCaptureError.isPermissionError(error) {
                permissionProvider.invalidateFilterCache()
                return .permissionDenied
            }
            return .failed(error.localizedDescription)
        }
    }
}

@MainActor
private final class RegionCaptureOverlayPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }

    init(contentRect: NSRect) {
        super.init(
            contentRect: contentRect,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        self.level = .screenSaver
        self.isOpaque = false
        self.backgroundColor = .clear
        self.hasShadow = false
        self.ignoresMouseEvents = false
        self.acceptsMouseMovedEvents = true
        self.hidesOnDeactivate = false
        self.isReleasedWhenClosed = false
        self.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
    }
}

@MainActor
private final class RegionCaptureOverlayView: NSView {
    private let screenFrame: CGRect
    private var dragStart: CGPoint?
    private var dragCurrent: CGPoint?

    var onSelectionFinished: ((CGRect) -> Void)?
    var onCancel: (() -> Void)?

    init(frame: NSRect, screenFrame: CGRect) {
        self.screenFrame = screenFrame
        super.init(frame: frame)
        self.wantsLayer = true
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) is not supported")
    }

    override var acceptsFirstResponder: Bool { true }

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    override func resetCursorRects() {
        addCursorRect(bounds, cursor: .crosshair)
    }

    override func keyDown(with event: NSEvent) {
        if event.keyCode == 53 {
            onCancel?()
            return
        }
        super.keyDown(with: event)
    }

    override func cancelOperation(_ sender: Any?) {
        onCancel?()
    }

    override func rightMouseDown(with event: NSEvent) {
        onCancel?()
    }

    override func mouseDown(with event: NSEvent) {
        let point = convert(event.locationInWindow, from: nil)
        dragStart = point
        dragCurrent = point
        needsDisplay = true
    }

    override func mouseDragged(with event: NSEvent) {
        guard dragStart != nil else { return }
        dragCurrent = convert(event.locationInWindow, from: nil)
        needsDisplay = true
    }

    override func mouseUp(with event: NSEvent) {
        guard let start = dragStart else { return }
        let end = convert(event.locationInWindow, from: nil)
        dragStart = nil
        dragCurrent = nil
        needsDisplay = true

        let localRect = CGRect(
            x: min(start.x, end.x),
            y: min(start.y, end.y),
            width: abs(end.x - start.x),
            height: abs(end.y - start.y)
        )
        let screenRect = CGRect(
            x: screenFrame.minX + localRect.minX,
            y: screenFrame.minY + localRect.minY,
            width: localRect.width,
            height: localRect.height
        )
        onSelectionFinished?(screenRect)
    }

    override func draw(_ dirtyRect: NSRect) {
        let maskPath = NSBezierPath(rect: bounds)
        maskPath.windingRule = .evenOdd

        let selection = currentLocalSelection
        if let selection, selection.width >= 1, selection.height >= 1 {
            maskPath.appendRect(selection)
        }

        NSColor.black.withAlphaComponent(0.32).setFill()
        maskPath.fill()

        guard let selection, selection.width >= 1, selection.height >= 1 else {
            return
        }

        let borderPath = NSBezierPath(rect: selection.insetBy(dx: 0.5, dy: 0.5))
        borderPath.lineWidth = 2.0
        NSColor(srgbRed: 0.86, green: 0.15, blue: 0.15, alpha: 0.96).setStroke()
        borderPath.stroke()

        let badgeText = "\(Int(selection.width.rounded())) × \(Int(selection.height.rounded())) pt"
        let attrs: [NSAttributedString.Key: Any] = [
            .font: NSFont.monospacedDigitSystemFont(ofSize: 11, weight: .semibold),
            .foregroundColor: NSColor.white,
        ]
        let textSize = (badgeText as NSString).size(withAttributes: attrs)
        let badgeSize = NSSize(width: textSize.width + 12, height: textSize.height + 6)
        let preferredY = selection.maxY + 6
        let badgeY = preferredY + badgeSize.height <= bounds.maxY - 4
            ? preferredY
            : max(4, selection.minY - badgeSize.height - 6)
        let badgeX = min(max(4, selection.minX), max(4, bounds.maxX - badgeSize.width - 4))
        let badgeRect = NSRect(origin: NSPoint(x: badgeX, y: badgeY), size: badgeSize)

        let badgePath = NSBezierPath(roundedRect: badgeRect, xRadius: 4, yRadius: 4)
        NSColor(srgbRed: 0.11, green: 0.06, blue: 0.07, alpha: 0.88).setFill()
        badgePath.fill()

        let textOrigin = NSPoint(x: badgeRect.minX + 6, y: badgeRect.minY + 3)
        (badgeText as NSString).draw(at: textOrigin, withAttributes: attrs)
    }

    private var currentLocalSelection: CGRect? {
        guard let start = dragStart, let end = dragCurrent else { return nil }
        return CGRect(
            x: min(start.x, end.x),
            y: min(start.y, end.y),
            width: abs(end.x - start.x),
            height: abs(end.y - start.y)
        )
    }
}
