import AppKit
import CoreGraphics
import Foundation

public enum ResizeHandle: String, CaseIterable, Sendable {
    case north
    case northEast
    case east
    case southEast
    case south
    case southWest
    case west
    case northWest

    @MainActor
    public var cursor: NSCursor {
        switch self {
        case .north, .south:
            return .resizeUpDown
        case .east, .west:
            return .resizeLeftRight
        case .northEast, .southEast, .southWest, .northWest:
            return .crosshair
        }
    }
}

public struct HitEvaluation: Equatable, Sendable {
    public enum Kind: Equatable, Sendable {
        case outside
        case lockedDragOrResize
        case resizeHandle(ResizeHandle)
        case uiOverlay(id: String)
        case characterBody
        case transparent
    }

    public let kind: Kind
    public let normalizedPoint: CGPoint?
    public let shouldIgnoreMouse: Bool

    public init(kind: Kind, normalizedPoint: CGPoint?, shouldIgnoreMouse: Bool) {
        self.kind = kind
        self.normalizedPoint = normalizedPoint
        self.shouldIgnoreMouse = shouldIgnoreMouse
    }
}

/// Pure pointer gesture state machine distinguishing character-body clicks (`<= dragThresholdPt`),
/// panel drags (`> dragThresholdPt`), and right-clicks while keeping pass-through locked until release.
public struct BodyPointerGestureStateMachine: Equatable, Sendable {
    public enum Phase: Equatable, Sendable {
        case idle
        case pendingLeftClick(downScreenPoint: CGPoint, initialPanelOrigin: CGPoint)
        case dragging(downScreenPoint: CGPoint, initialPanelOrigin: CGPoint)
    }

    public enum Action: Equatable, Sendable {
        case none
        case consumedLock
        case beginDrag(newOrigin: CGPoint)
        case updateDrag(newOrigin: CGPoint)
        case endDrag
        case emitClick
        case emitRightClick
    }

    public let dragThresholdPt: CGFloat
    public private(set) var phase: Phase = .idle

    public init(dragThresholdPt: CGFloat = PetConstants.dragThresholdPt) {
        self.dragThresholdPt = dragThresholdPt
    }

    public var isActive: Bool {
        phase != .idle
    }

    public var isDragging: Bool {
        if case .dragging = phase {
            return true
        }
        return false
    }

    @discardableResult
    public mutating func handleLeftMouseDown(at screenPoint: CGPoint, panelOrigin: CGPoint) -> Action {
        phase = .pendingLeftClick(downScreenPoint: screenPoint, initialPanelOrigin: panelOrigin)
        return .consumedLock
    }

    @discardableResult
    public mutating func handleLeftMouseDragged(to screenPoint: CGPoint) -> Action {
        switch phase {
        case .idle:
            return .none
        case .pendingLeftClick(let down, let origin):
            let dx = screenPoint.x - down.x
            let dy = screenPoint.y - down.y
            if hypot(dx, dy) > dragThresholdPt {
                phase = .dragging(downScreenPoint: down, initialPanelOrigin: origin)
                return .beginDrag(newOrigin: CGPoint(x: origin.x + dx, y: origin.y + dy))
            }
            return .consumedLock
        case .dragging(let down, let origin):
            let dx = screenPoint.x - down.x
            let dy = screenPoint.y - down.y
            return .updateDrag(newOrigin: CGPoint(x: origin.x + dx, y: origin.y + dy))
        }
    }

    @discardableResult
    public mutating func handleLeftMouseUp(at screenPoint: CGPoint) -> Action {
        switch phase {
        case .idle:
            return .none
        case .pendingLeftClick(let down, _):
            phase = .idle
            let distance = hypot(screenPoint.x - down.x, screenPoint.y - down.y)
            return distance <= dragThresholdPt ? .emitClick : .endDrag
        case .dragging:
            phase = .idle
            return .endDrag
        }
    }

    @discardableResult
    public mutating func handleRightMouseDown() -> Action {
        phase = .idle
        return .emitRightClick
    }

    public mutating func cancel() {
        phase = .idle
    }
}

/// Tracks the latest `96×144` 1-bit dilated hit mask + normalized UI overlay rects and performs
/// O(1) synchronous `ignoresMouseEvents` toggling with AppKit-to-Web Y-axis flipping.
/// Strictly registers pointer-only `NSEvent` monitors (never keyboard events) to avoid Accessibility TCC prompts.
@MainActor
public final class AlphaHitMaskTracker {
    public static let globalEventMask: NSEvent.EventTypeMask = [
        .mouseMoved,
        .leftMouseDragged,
        .rightMouseDragged,
        .leftMouseDown,
        .rightMouseDown,
    ]

    public static let localEventMask: NSEvent.EventTypeMask = [
        .mouseMoved,
        .leftMouseDragged,
        .rightMouseDragged,
        .leftMouseDown,
        .rightMouseDown,
        .leftMouseUp,
    ]

    public private(set) var snapshot: AlphaMaskSnapshot?
    /// Panel-local AppKit bottom-left stage rect used to anchor the 8-handle resize ring
    /// tightly around the character sub-stage rather than the outer transparent envelope.
    public var stageFrameInPanel: CGRect?
    /// Synchronous real-time normalized stage rect updated immediately on every layout/resize/drag
    /// so hit-mask projection never waits on async WebView `alphaMaskUpdate` packets (`P1-B`).
    public var liveStageRectOverride: NormalizedStageRect?
    public var isDraggingPanel: Bool = false
    public var isResizingPanel: Bool = false
    public var isResizeModeActive: Bool = false
    public var resizeEdgeThicknessPt: CGFloat
    public var uiRectPaddingPt: CGFloat
    public private(set) var lastEvaluation: HitEvaluation?
    public private(set) var fastPathSkipCount: Int = 0
    public private(set) var isMonitoring: Bool = false

    public var onGlobalEvent: ((NSEvent) -> Void)?
    public var onLocalEvent: ((NSEvent) -> NSEvent?)?

    private nonisolated(unsafe) var globalMonitor: Any?
    private nonisolated(unsafe) var localMonitor: Any?

    public init(resizeEdgeThicknessPt: CGFloat = 10.0, uiRectPaddingPt: CGFloat = 4.0) {
        self.resizeEdgeThicknessPt = resizeEdgeThicknessPt
        self.uiRectPaddingPt = uiRectPaddingPt
    }

    deinit {
        let g = globalMonitor
        let l = localMonitor
        if g != nil || l != nil {
            if Thread.isMainThread {
                if let g { NSEvent.removeMonitor(g) }
                if let l { NSEvent.removeMonitor(l) }
            }
        }
    }

    public func updateSnapshot(_ newSnapshot: AlphaMaskSnapshot?) {
        snapshot = newSnapshot
    }

    public func clearSnapshot() {
        snapshot = nil
    }

    @discardableResult
    public func updateSnapshot(fromPayload dict: [String: Any]) -> Bool {
        guard let decoded = Self.decodeMaskPayload(dict) else { return false }
        snapshot = decoded
        return true
    }

    /// Decodes `alphaMaskUpdate` posted by `index.html` (`96×144`, `1728` bytes, LSB-first, unsigned `uint32` hash).
    public static func decodeMaskPayload(_ dict: [String: Any]) -> AlphaMaskSnapshot? {
        let cols = (dict["cols"] as? NSNumber)?.intValue ?? PetConstants.alphaMaskCols
        let rows = (dict["rows"] as? NSNumber)?.intValue ?? PetConstants.alphaMaskRows
        guard cols > 0, rows > 0, cols <= 1024, rows <= 1024 else { return nil }

        let requiredBytes = (cols * rows + 7) / 8
        guard let maskB64 = (dict["maskB64"] as? String) ?? (dict["bitsB64"] as? String),
              let data = Data(base64Encoded: maskB64, options: [.ignoreUnknownCharacters]),
              data.count >= requiredBytes else {
            return nil
        }
        let bytes = Array(data.prefix(requiredBytes))

        let hash: UInt32
        if let num = dict["hash"] as? NSNumber {
            hash = num.uint32Value
        } else if let str = dict["hash"] as? String, let parsed = UInt32(str) {
            hash = parsed
        } else {
            hash = 0
        }

        let nonZeroCount: Int
        if let num = dict["nonZeroCount"] as? NSNumber {
            nonZeroCount = max(0, num.intValue)
        } else {
            nonZeroCount = bytes.reduce(0) { $0 + $1.nonzeroBitCount }
        }

        let totalPixels = Double(cols * rows)
        let hitRatio: Double
        if let num = dict["hitRatio"] as? NSNumber {
            hitRatio = num.doubleValue
        } else {
            hitRatio = totalPixels > 0 ? Double(nonZeroCount) / totalPixels : 0.0
        }

        let fallbackUsed = (dict["fallbackUsed"] as? NSNumber)?.boolValue ?? false

        var uiRects: [NormalizedUIRect] = []
        if let rawRects = dict["uiRects"] as? [[String: Any]] {
            uiRects.reserveCapacity(rawRects.count)
            for item in rawRects {
                guard let x = (item["x"] as? NSNumber)?.doubleValue,
                      let y = (item["y"] as? NSNumber)?.doubleValue,
                      let w = (item["w"] as? NSNumber)?.doubleValue,
                      let h = (item["h"] as? NSNumber)?.doubleValue,
                      w > 0, h > 0 else {
                    continue
                }
                let id = (item["id"] as? String) ?? ""
                uiRects.append(NormalizedUIRect(id: id, x: x, y: y, w: w, h: h))
            }
        }

        var stageRect = NormalizedStageRect.fullViewport
        if let sr = dict["stageRect"] as? [String: Any],
           let sx = (sr["x"] as? NSNumber)?.doubleValue,
           let sy = (sr["y"] as? NSNumber)?.doubleValue,
           let sw = (sr["w"] as? NSNumber)?.doubleValue,
           let sh = (sr["h"] as? NSNumber)?.doubleValue {
            let candidate = NormalizedStageRect(x: sx, y: sy, w: sw, h: sh)
            if candidate.isValid {
                stageRect = candidate
            }
        }

        var characterBounds = NormalizedCharacterBounds.defaultFullBody
        if let cb = dict["characterBounds"] as? [String: Any],
           let minX = (cb["minX"] as? NSNumber)?.doubleValue,
           let minY = (cb["minY"] as? NSNumber)?.doubleValue,
           let maxX = (cb["maxX"] as? NSNumber)?.doubleValue,
           let maxY = (cb["maxY"] as? NSNumber)?.doubleValue {
            let candidate = NormalizedCharacterBounds(minX: minX, minY: minY, maxX: maxX, maxY: maxY)
            if candidate.isValid {
                characterBounds = candidate.sanitized
            }
        }

        return AlphaMaskSnapshot(
            cols: cols,
            rows: rows,
            bytes: bytes,
            hash: hash,
            nonZeroCount: nonZeroCount,
            hitRatio: hitRatio,
            uiRects: uiRects,
            fallbackUsed: fallbackUsed,
            stageRect: stageRect,
            characterBounds: characterBounds
        )
    }

    public func evaluate(screenPoint: CGPoint, panelFrame: CGRect) -> HitEvaluation {
        let validFrame = panelFrame.width > 0 && panelFrame.height > 0

        if isDraggingPanel || isResizingPanel {
            let norm: CGPoint?
            if validFrame {
                let nx = Double((screenPoint.x - panelFrame.minX) / panelFrame.width)
                let ny = 1.0 - Double((screenPoint.y - panelFrame.minY) / panelFrame.height)
                norm = CGPoint(x: nx, y: ny)
            } else {
                norm = nil
            }
            return HitEvaluation(kind: .lockedDragOrResize, normalizedPoint: norm, shouldIgnoreMouse: false)
        }

        guard validFrame, panelFrame.contains(screenPoint) else {
            return HitEvaluation(kind: .outside, normalizedPoint: nil, shouldIgnoreMouse: true)
        }

        // AppKit bottom-left origin -> Web top-left origin in [0, 1]^2.
        let nx = Double((screenPoint.x - panelFrame.minX) / panelFrame.width)
        let ny = 1.0 - Double((screenPoint.y - panelFrame.minY) / panelFrame.height)
        let normPoint = CGPoint(x: nx, y: ny)

        if isResizeModeActive {
            let ringFrame = resolvedResizeRingFrame(panelFrame: panelFrame)
            if ringFrame.contains(screenPoint), let handle = resizeHandle(at: screenPoint, in: ringFrame) {
                return HitEvaluation(kind: .resizeHandle(handle), normalizedPoint: normPoint, shouldIgnoreMouse: false)
            }
        }

        guard let snap = snapshot else {
            return HitEvaluation(kind: .transparent, normalizedPoint: normPoint, shouldIgnoreMouse: true)
        }

        let padX = Double(uiRectPaddingPt / panelFrame.width)
        let padY = Double(uiRectPaddingPt / panelFrame.height)
        for rect in snap.uiRects {
            if nx >= rect.x - padX && nx <= rect.x + rect.w + padX &&
                ny >= rect.y - padY && ny <= rect.y + rect.h + padY {
                return HitEvaluation(kind: .uiOverlay(id: rect.id), normalizedPoint: normPoint, shouldIgnoreMouse: false)
            }
        }

        let requiredBytes = (snap.cols * snap.rows + 7) / 8
        guard snap.cols > 0, snap.rows > 0, snap.bytes.count >= requiredBytes else {
            return HitEvaluation(kind: .transparent, normalizedPoint: normPoint, shouldIgnoreMouse: true)
        }

        let sr: NormalizedStageRect
        if let override = liveStageRectOverride, override.isValid {
            sr = override
        } else {
            sr = snap.stageRect
        }
        guard sr.isValid,
              nx >= sr.x, nx <= sr.x + sr.w,
              ny >= sr.y, ny <= sr.y + sr.h else {
            return HitEvaluation(kind: .transparent, normalizedPoint: normPoint, shouldIgnoreMouse: true)
        }

        let sx = (nx - sr.x) / sr.w
        let sy = (ny - sr.y) / sr.h
        let gx = min(snap.cols - 1, max(0, Int(sx * Double(snap.cols))))
        let gy = min(snap.rows - 1, max(0, Int(sy * Double(snap.rows))))
        let idx = gy * snap.cols + gx
        let bit = (snap.bytes[idx >> 3] >> (idx & 7)) & 1
        if bit == 1 {
            return HitEvaluation(kind: .characterBody, normalizedPoint: normPoint, shouldIgnoreMouse: false)
        }
        return HitEvaluation(kind: .transparent, normalizedPoint: normPoint, shouldIgnoreMouse: true)
    }

    @discardableResult
    public func updateIgnoresMouseEvents(screenPoint: CGPoint, panelFrame: CGRect, panel: NSPanel) -> Bool {
        // Fast-path shortcut when the cursor is outside the panel and pass-through is already enabled.
        if !isDraggingPanel && !isResizingPanel && !panelFrame.contains(screenPoint) && panel.ignoresMouseEvents {
            fastPathSkipCount &+= 1
            return true
        }

        let evaluation = evaluate(screenPoint: screenPoint, panelFrame: panelFrame)
        lastEvaluation = evaluation
        if panel.ignoresMouseEvents != evaluation.shouldIgnoreMouse {
            panel.ignoresMouseEvents = evaluation.shouldIgnoreMouse
        }
        return evaluation.shouldIgnoreMouse
    }

    public func startMonitoring() {
        stopMonitoring()

        globalMonitor = NSEvent.addGlobalMonitorForEvents(matching: Self.globalEventMask) { [weak self] event in
            if Thread.isMainThread {
                MainActor.assumeIsolated {
                    self?.onGlobalEvent?(event)
                }
            } else {
                Task { @MainActor [weak self] in
                    self?.onGlobalEvent?(event)
                }
            }
        }

        struct LocalEventResult: @unchecked Sendable {
            let event: NSEvent?
        }

        localMonitor = NSEvent.addLocalMonitorForEvents(matching: Self.localEventMask) { [weak self] event in
            guard Thread.isMainThread else {
                return event
            }
            return MainActor.assumeIsolated {
                guard let self, let handler = self.onLocalEvent else {
                    return LocalEventResult(event: event)
                }
                return LocalEventResult(event: handler(event))
            }.event
        }

        isMonitoring = true
    }

    public func stopMonitoring() {
        if let g = globalMonitor {
            NSEvent.removeMonitor(g)
            globalMonitor = nil
        }
        if let l = localMonitor {
            NSEvent.removeMonitor(l)
            localMonitor = nil
        }
        isMonitoring = false
    }

    private func resolvedResizeRingFrame(panelFrame: CGRect) -> CGRect {
        if let stageLocal = stageFrameInPanel, stageLocal.width > 0, stageLocal.height > 0 {
            return CGRect(
                x: panelFrame.minX + stageLocal.minX,
                y: panelFrame.minY + stageLocal.minY,
                width: stageLocal.width,
                height: stageLocal.height
            )
        }
        if let sr = liveStageRectOverride ?? snapshot?.stageRect, sr.isValid, sr != .fullViewport {
            return CGRect(
                x: panelFrame.minX + CGFloat(sr.x) * panelFrame.width,
                y: panelFrame.minY + CGFloat(1.0 - sr.y - sr.h) * panelFrame.height,
                width: CGFloat(sr.w) * panelFrame.width,
                height: CGFloat(sr.h) * panelFrame.height
            )
        }
        return panelFrame
    }

    private func resizeHandle(at point: CGPoint, in frame: CGRect) -> ResizeHandle? {
        let t = max(1.0, resizeEdgeThicknessPt)
        let nearLeft = (point.x - frame.minX) <= t
        let nearRight = (frame.maxX - point.x) <= t
        let nearBottom = (point.y - frame.minY) <= t
        let nearTop = (frame.maxY - point.y) <= t

        if nearTop && nearLeft { return .northWest }
        if nearTop && nearRight { return .northEast }
        if nearBottom && nearLeft { return .southWest }
        if nearBottom && nearRight { return .southEast }
        if nearTop { return .north }
        if nearBottom { return .south }
        if nearLeft { return .west }
        if nearRight { return .east }
        return nil
    }
}
