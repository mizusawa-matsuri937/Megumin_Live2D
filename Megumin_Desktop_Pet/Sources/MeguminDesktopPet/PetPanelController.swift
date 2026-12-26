import AppKit
import CoreGraphics
import Foundation
import WebKit

public struct PetScreenMetrics: Equatable, Sendable {
    public let frame: CGRect
    public let visibleFrame: CGRect
    public let safeAreaTop: CGFloat

    public init(frame: CGRect, visibleFrame: CGRect, safeAreaTop: CGFloat = 0.0) {
        self.frame = frame
        self.visibleFrame = visibleFrame
        self.safeAreaTop = safeAreaTop
    }

    @MainActor
    public init(screen: NSScreen) {
        self.frame = screen.frame
        self.visibleFrame = screen.visibleFrame
        self.safeAreaTop = screen.safeAreaInsets.top
    }

    public var topMenuOrNotchInset: CGFloat {
        max(0.0, max(safeAreaTop, frame.maxY - visibleFrame.maxY))
    }

    public var bottomDockInset: CGFloat {
        max(0.0, visibleFrame.minY - frame.minY)
    }

    public var physicalToMenuHeight: CGFloat {
        max(1.0, visibleFrame.maxY - frame.minY)
    }
}

/// Computes the unified horizontal panel envelope (`stageRect ∪ screen-safe UI envelope`)
/// and clamps `uiCenterX` (`--pet-char-center-x`) into the screen-visible sub-interval
/// `[visibleLeftInPanel + halfCardWithMargin, visibleRightInPanel - halfCardWithMargin]` (`P1-A`).
public struct ScreenSafeEnvelopeMath: Sendable {
    public static func computeHorizontalEnvelope(
        stageMinX: CGFloat,
        charW: CGFloat,
        charBoundsMinX: CGFloat,
        charBoundsMaxX: CGFloat,
        screenMinX: CGFloat,
        screenMaxX: CGFloat,
        minUIWidth: CGFloat = 364.0
    ) -> (panelMinX: CGFloat, panelW: CGFloat, stageLeft: CGFloat, uiCenterX: CGFloat) {
        let screenW = max(1.0, screenMaxX - screenMinX)
        let uiSpan = min(minUIWidth, screenW)
        let visibleCharCenterScreenX = stageMinX + charW * ((charBoundsMinX + charBoundsMaxX) * 0.5)
        let uiMinScreenX = min(
            max(visibleCharCenterScreenX - uiSpan * 0.5, screenMinX),
            screenMaxX - uiSpan
        )
        let uiMaxScreenX = uiMinScreenX + uiSpan

        let panelMinX = min(stageMinX, uiMinScreenX)
        let panelMaxX = max(stageMinX + charW, uiMaxScreenX)
        let panelW = panelMaxX - panelMinX
        let stageLeft = stageMinX - panelMinX

        let visibleLeftInPanel = max(0.0, screenMinX - panelMinX)
        let visibleRightInPanel = min(panelW, screenMaxX - panelMinX)
        let halfCardWithMargin = min(178.0, (visibleRightInPanel - visibleLeftInPanel) * 0.5)
        let rawCharCenterInPanel = stageLeft + charW * 0.5
        let uiCenterX = min(
            max(rawCharCenterInPanel, visibleLeftInPanel + halfCardWithMargin),
            visibleRightInPanel - halfCardWithMargin
        )
        return (panelMinX, panelW, stageLeft, uiCenterX)
    }
}

/// Pure deterministic geometry helpers for foot-anchored scaling, 8-handle resizing,
/// single-window sub-stage Plan A layout, physical 0pt bottom docking, and multi-monitor clamping.
public enum PetPanelGeometry: Sendable {
    public static let aspectRatio: CGFloat = 2.0 / 3.0
    public static let aboveHatBubbleMinHeadroomPt: CGFloat = 220.0
    public static let requiredAboveHatHeadroomPt: CGFloat = 228.0
    public static let sideBubbleExtraWidthPt: CGFloat = 336.0
    public static let sideBubbleMinPanelWidthPt: CGFloat = 520.0
    public static let sideBubbleMinClearancePt: CGFloat = 324.0
    public static let defaultSafeBottomMarginPt: CGFloat = 10.0

    public static func clampedCharacterSize(
        _ size: CGSize,
        minSize: CGSize = PetConstants.minCharacterSize,
        maxSize: CGSize = PetConstants.maxCharacterSize,
        maxScreenHeight: CGFloat? = nil
    ) -> CGSize {
        let baseH = (size.height.isFinite && size.height > 0) ? size.height : PetConstants.defaultCharacterSize.height
        let (minH, rawMaxH) = heightBounds(minSize: minSize, maxSize: maxSize)
        let cappedMaxH: CGFloat
        if let screenH = maxScreenHeight, screenH.isFinite, screenH > 0 {
            cappedMaxH = max(minH, min(rawMaxH, screenH))
        } else {
            cappedMaxH = rawMaxH
        }
        let h = min(max(baseH, minH), cappedMaxH)
        return CGSize(width: h * aspectRatio, height: h)
    }

    public static func scaledCharacterSize(
        current: CGSize,
        factor: CGFloat,
        minSize: CGSize = PetConstants.minCharacterSize,
        maxSize: CGSize = PetConstants.maxCharacterSize,
        maxScreenHeight: CGFloat? = nil
    ) -> CGSize {
        let safeFactor = (factor.isFinite && factor > 0) ? factor : 1.0
        let baseH = (current.height.isFinite && current.height > 0) ? current.height : PetConstants.defaultCharacterSize.height
        return clampedCharacterSize(
            CGSize(width: baseH * safeFactor * aspectRatio, height: baseH * safeFactor),
            minSize: minSize,
            maxSize: maxSize,
            maxScreenHeight: maxScreenHeight
        )
    }

    /// Computes a `2:3` aspect-locked character size from an 8-handle drag delta while keeping
    /// the foot center anchor invariant across all 8 handles.
    public static func footAnchoredHandleScaledSize(
        initialSize: CGSize,
        handle: ResizeHandle,
        delta: CGSize,
        minSize: CGSize = PetConstants.minCharacterSize,
        maxSize: CGSize = PetConstants.maxCharacterSize,
        maxScreenHeight: CGFloat? = nil
    ) -> CGSize {
        let baseH = (initialSize.height.isFinite && initialSize.height > 0) ? initialSize.height : PetConstants.defaultCharacterSize.height
        let baseW = (initialSize.width.isFinite && initialSize.width > 0) ? initialSize.width : baseH * aspectRatio

        let rawHeight: CGFloat
        switch handle {
        case .north:
            rawHeight = baseH + delta.height
        case .south:
            rawHeight = baseH - delta.height
        case .east:
            rawHeight = (baseW + delta.width) / aspectRatio
        case .west:
            rawHeight = (baseW - delta.width) / aspectRatio
        case .northEast:
            rawHeight = dominantHeight(baseH: baseH, fromX: (baseW + delta.width) / aspectRatio, fromY: baseH + delta.height)
        case .northWest:
            rawHeight = dominantHeight(baseH: baseH, fromX: (baseW - delta.width) / aspectRatio, fromY: baseH + delta.height)
        case .southEast:
            rawHeight = dominantHeight(baseH: baseH, fromX: (baseW + delta.width) / aspectRatio, fromY: baseH - delta.height)
        case .southWest:
            rawHeight = dominantHeight(baseH: baseH, fromX: (baseW - delta.width) / aspectRatio, fromY: baseH - delta.height)
        }
        let targetH = rawHeight.isFinite ? rawHeight : baseH
        return clampedCharacterSize(
            CGSize(width: targetH * aspectRatio, height: targetH),
            minSize: minSize,
            maxSize: maxSize,
            maxScreenHeight: maxScreenHeight
        )
    }

    public static func selectTargetScreen(
        for characterRect: CGRect,
        screens: [PetScreenMetrics],
        fallback: PetScreenMetrics? = nil
    ) -> PetScreenMetrics? {
        let valid = screens.filter { $0.frame.width > 0 && $0.frame.height > 0 }
        let validFallback = (fallback != nil && fallback!.frame.width > 0 && fallback!.frame.height > 0) ? fallback : nil
        guard !valid.isEmpty else { return validFallback }

        var bestScreen: PetScreenMetrics?
        var bestArea: CGFloat = 0
        for sc in valid {
            let inter = characterRect.intersection(sc.frame)
            if !inter.isNull && !inter.isEmpty {
                let area = inter.width * inter.height
                if area > bestArea {
                    bestArea = area
                    bestScreen = sc
                }
            }
        }
        if let bestScreen {
            return bestScreen
        }

        // If completely off-screen, pick nearest screen center or fallback.
        if let validFallback {
            return validFallback
        }
        let center = CGPoint(x: characterRect.midX, y: characterRect.midY)
        return valid.min { lhs, rhs in
            let dl = hypot(center.x - lhs.frame.midX, center.y - lhs.frame.midY)
            let dr = hypot(center.x - rhs.frame.midX, center.y - rhs.frame.midY)
            return dl < dr
        }
    }

    /// Continuously clamps a character stage rect across all `160..840pt` widths based on
    /// visible `characterBounds`, allowing transparent stage margins to extend past display edges
    /// so shoulders dock flush at `screen.frame.minX` / `maxX` with zero discontinuity at `charW = 364pt`.
    public static func clampStageRect(
        _ stageRect: CGRect,
        characterBounds rawBounds: NormalizedCharacterBounds = .defaultFullBody,
        to screen: PetScreenMetrics
    ) -> CGRect {
        let bounds = rawBounds.sanitized
        let bMinX = CGFloat(bounds.minX)
        let bMaxX = CGFloat(bounds.maxX)
        let bMinY = CGFloat(bounds.minY)
        let bMaxY = CGFloat(bounds.maxY)

        let charW = stageRect.width
        let charH = stageRect.height
        let charVisW = max(32.0, charW * (bMaxX - bMinX))
        let charVisH = max(48.0, charH * (bMaxY - bMinY))
        let footBottomPad = charH * (1.0 - bMaxY)

        let desiredCharMinX = stageRect.minX + charW * bMinX
        let minAllowedCharMinX = screen.frame.minX
        let maxAllowedCharMinX = screen.frame.maxX - charVisW
        let clampedCharMinX: CGFloat
        if maxAllowedCharMinX >= minAllowedCharMinX {
            clampedCharMinX = min(max(desiredCharMinX, minAllowedCharMinX), maxAllowedCharMinX)
        } else {
            // Ultra-narrow screen fallback: keep >= 55% visible character width on screen.
            let minFallbackX = screen.frame.minX - 0.45 * charVisW
            let maxFallbackX = screen.frame.maxX - 0.55 * charVisW
            if maxFallbackX >= minFallbackX {
                clampedCharMinX = min(max(desiredCharMinX, minFallbackX), maxFallbackX)
            } else {
                clampedCharMinX = screen.frame.midX - charVisW * 0.5
            }
        }
        let clampedStageMinX = clampedCharMinX - charW * bMinX

        // Vertical clamp: true feet down to physical `screen.frame.minY` (0pt docking),
        // hat tip capped at `screen.visibleFrame.maxY` (below menu bar / notch).
        let desiredCharMinY = stageRect.minY + footBottomPad
        let minAllowedCharMinY = screen.frame.minY
        let maxAllowedCharMinY = screen.visibleFrame.maxY - charVisH
        let clampedCharMinY: CGFloat
        if maxAllowedCharMinY >= minAllowedCharMinY {
            clampedCharMinY = min(max(desiredCharMinY, minAllowedCharMinY), maxAllowedCharMinY)
        } else {
            clampedCharMinY = max(screen.frame.minY - 0.40 * charVisH, maxAllowedCharMinY)
        }
        let clampedStageMinY = clampedCharMinY - footBottomPad

        return CGRect(x: clampedStageMinX, y: clampedStageMinY, width: charW, height: charH)
    }

    /// Single-window sub-stage Plan A layout engine:
    /// - Decouples character size `[160x240, 840x1260]` from outer transparent envelope (`>= 364x460`).
    /// - Allows true shoes `characterScreenRect.minY` to dock flush at physical `screen.frame.minY` (`0.0pt`),
    ///   compensating canvas bottom padding (`1 - characterBounds.maxY`), while keeping `>= 60%` visible height/width
    ///   inside screen and hat tip `<= screen.visibleFrame.maxY`.
    /// - Uses `clampStageRect` + `ScreenSafeEnvelopeMath` uniformly for all `160..840pt` widths so shoulders touch
    ///   screen borders continuously while fixed-width UI cards stay 100% inside `[screen.minX + 8, screen.maxX - 8]`.
    /// - Validates both screen headroom AND `maxScreenH`-capped panel headroom (`>= 228pt`) before choosing `.aboveHat`.
    public static func computeViewportLayout(
        characterSize rawCharSize: CGSize,
        footAnchor: CGPoint,
        characterBounds rawBounds: NormalizedCharacterBounds = .defaultFullBody,
        screens: [PetScreenMetrics],
        fallbackScreen: PetScreenMetrics? = nil,
        minCharacterSize: CGSize = PetConstants.minCharacterSize,
        maxCharacterSize: CGSize = PetConstants.maxCharacterSize,
        minOverlayEnvelope: CGSize = PetConstants.minOverlayEnvelopeSize,
        fixedStage: Bool = false,
        editing: Bool = false
    ) -> PetViewportLayout {
        let bounds = rawBounds.sanitized
        let bMinX = CGFloat(bounds.minX)
        let bMaxX = CGFloat(bounds.maxX)
        let bMinY = CGFloat(bounds.minY)
        let bMaxY = CGFloat(bounds.maxY)

        // Probe screen choice using preliminary character screen rect.
        let prelimSize = clampedCharacterSize(rawCharSize, minSize: minCharacterSize, maxSize: maxCharacterSize)
        let prelimFootPad = prelimSize.height * (1.0 - bMaxY)
        let prelimStageMinX = footAnchor.x - prelimSize.width * 0.5
        let prelimStageMinY = footAnchor.y - prelimFootPad
        let prelimCharRect = CGRect(
            x: prelimStageMinX + prelimSize.width * bMinX,
            y: prelimStageMinY + prelimFootPad,
            width: max(1.0, prelimSize.width * (bMaxX - bMinX)),
            height: max(1.0, prelimSize.height * (bMaxY - bMinY))
        )

        let screen = selectTargetScreen(for: prelimCharRect, screens: screens, fallback: fallbackScreen)
            ?? PetScreenMetrics(
                frame: CGRect(x: 0, y: 0, width: 1440, height: 900),
                visibleFrame: CGRect(x: 0, y: 0, width: 1440, height: 875),
                safeAreaTop: 0
            )

        let maxScreenH = screen.physicalToMenuHeight
        let charSize = clampedCharacterSize(
            rawCharSize,
            minSize: minCharacterSize,
            maxSize: maxCharacterSize,
            maxScreenHeight: maxScreenH
        )
        let charW = charSize.width
        let charH = charSize.height
        let footBottomPad = charH * (1.0 - bMaxY)

        let rawStageRect = CGRect(
            x: footAnchor.x - charW * 0.5,
            y: footAnchor.y - footBottomPad,
            width: charW,
            height: charH
        )
        let clampedStage = clampStageRect(rawStageRect, characterBounds: bounds, to: screen)
        let clampedStageMinX = clampedStage.minX
        let clampedStageMinY = clampedStage.minY

        let hatTopOffset = charH * (1.0 - bMinY)
        let hatScreenMaxY = clampedStageMinY + hatTopOffset
        let screenHeadroomAboveHat = screen.visibleFrame.maxY - hatScreenMaxY

        // Pre-evaluate `.aboveHat` capped panel height & actual panel headroom (`P2-B`).
        let topHeadroomPt = max(aboveHatBubbleMinHeadroomPt, minOverlayEnvelope.height - charH)
        let desiredAboveTopY = hatScreenMaxY + requiredAboveHatHeadroomPt
        let rawAbovePanelH = max(max(charH + topHeadroomPt, minOverlayEnvelope.height), desiredAboveTopY - clampedStageMinY)
        let cappedAbovePanelH = min(max(maxScreenH, charH), rawAbovePanelH)
        let aboveStageBottom: CGFloat
        if clampedStageMinY + cappedAbovePanelH <= screen.visibleFrame.maxY {
            aboveStageBottom = 0.0
        } else {
            let abovePanelMaxY = max(screen.visibleFrame.maxY, clampedStageMinY + charH)
            let abovePanelMinY = abovePanelMaxY - cappedAbovePanelH
            aboveStageBottom = min(max(0.0, clampedStageMinY - abovePanelMinY), max(0.0, cappedAbovePanelH - charH))
        }
        let actualPanelHeadroom = cappedAbovePanelH - (aboveStageBottom + hatTopOffset)

        let preferLeftOnFlip = footAnchor.x >= screen.frame.midX

        // Decide bubble placement (`above` vs `side_left`/`side_right` when near menu bar OR panel-capped headroom < 228pt).
        let bubblePlacement: BubblePlacementMode
        if screenHeadroomAboveHat >= requiredAboveHatHeadroomPt && actualPanelHeadroom >= requiredAboveHatHeadroomPt {
            bubblePlacement = .aboveHat
        } else {
            let spaceLeft = clampedStageMinX - screen.frame.minX
            let spaceRight = screen.frame.maxX - (clampedStageMinX + charW)
            if preferLeftOnFlip {
                bubblePlacement = (spaceLeft >= sideBubbleMinClearancePt || spaceLeft >= spaceRight) ? .sideLeft : .sideRight
            } else {
                bubblePlacement = (spaceRight >= sideBubbleMinClearancePt || spaceRight >= spaceLeft) ? .sideRight : .sideLeft
            }
        }

        // Compute outer transparent panel envelope height.
        let panelH = cappedAbovePanelH

        // Unified horizontal envelope (`stageRect ∪ screen-safe UI envelope`, plus side clearance when flipped).
        let baseEnv = ScreenSafeEnvelopeMath.computeHorizontalEnvelope(
            stageMinX: clampedStageMinX,
            charW: charW,
            charBoundsMinX: bMinX,
            charBoundsMaxX: bMaxX,
            screenMinX: screen.frame.minX,
            screenMaxX: screen.frame.maxX,
            minUIWidth: minOverlayEnvelope.width
        )

        let panelMinX: CGFloat
        let panelW: CGFloat
        let stageOffsetX: CGFloat
        let uiCenterX: CGFloat
        // A native window move and a WebKit paint are not atomic. Keep the canvas
        // at the SAME local origin for all bubble placements, including when
        // transparent padding extends beyond a screen. Only the cards move in CSS.
        if fixedStage {
            stageOffsetX = sideBubbleExtraWidthPt
            panelMinX = clampedStageMinX - stageOffsetX
            panelW = charW + 2 * stageOffsetX
            uiCenterX = baseEnv.panelMinX + baseEnv.uiCenterX - panelMinX
        } else {
            switch bubblePlacement {
            case .aboveHat:
                panelMinX = baseEnv.panelMinX
                panelW = baseEnv.panelW
                stageOffsetX = baseEnv.stageLeft
                uiCenterX = baseEnv.uiCenterX
            case .sideLeft:
                let sideNeeded = max(sideBubbleExtraWidthPt, sideBubbleMinPanelWidthPt - charW)
                let sideMinScreenX = max(screen.frame.minX, clampedStageMinX - sideNeeded)
                let mergedMinX = min(baseEnv.panelMinX, sideMinScreenX)
                let mergedMaxX = max(baseEnv.panelMinX + baseEnv.panelW, clampedStageMinX + charW)
                panelMinX = mergedMinX
                panelW = mergedMaxX - mergedMinX
                stageOffsetX = clampedStageMinX - panelMinX
                let visibleLeftInPanel = max(0.0, screen.frame.minX - panelMinX)
                let visibleRightInPanel = min(panelW, screen.frame.maxX - panelMinX)
                let halfCardWithMargin = min(178.0, (visibleRightInPanel - visibleLeftInPanel) * 0.5)
                uiCenterX = min(
                    max(stageOffsetX + charW * 0.5, visibleLeftInPanel + halfCardWithMargin),
                    visibleRightInPanel - halfCardWithMargin
                )
            case .sideRight:
                let sideNeeded = max(sideBubbleExtraWidthPt, sideBubbleMinPanelWidthPt - charW)
                let sideMaxScreenX = min(screen.frame.maxX, clampedStageMinX + charW + sideNeeded)
                let mergedMinX = min(baseEnv.panelMinX, clampedStageMinX)
                let mergedMaxX = max(baseEnv.panelMinX + baseEnv.panelW, sideMaxScreenX)
                panelMinX = mergedMinX
                panelW = mergedMaxX - mergedMinX
                stageOffsetX = clampedStageMinX - panelMinX
                let visibleLeftInPanel = max(0.0, screen.frame.minX - panelMinX)
                let visibleRightInPanel = min(panelW, screen.frame.maxX - panelMinX)
                let halfCardWithMargin = min(178.0, (visibleRightInPanel - visibleLeftInPanel) * 0.5)
                uiCenterX = min(
                    max(stageOffsetX + charW * 0.5, visibleLeftInPanel + halfCardWithMargin),
                    visibleRightInPanel - halfCardWithMargin
                )
            }
        }

        // Vertical panel alignment: keep `stageBottom = 0` unless panel top would exceed `screen.visibleFrame.maxY`.
        let panelMinY: CGFloat
        let stageBottom: CGFloat
        if fixedStage || clampedStageMinY + panelH <= screen.visibleFrame.maxY {
            panelMinY = clampedStageMinY
            stageBottom = 0.0
        } else {
            let panelMaxY = max(screen.visibleFrame.maxY, clampedStageMinY + charH)
            panelMinY = panelMaxY - panelH
            stageBottom = min(max(0.0, clampedStageMinY - panelMinY), max(0.0, panelH - charH))
        }

        let panelFrame = CGRect(x: panelMinX, y: panelMinY, width: panelW, height: panelH)
        let stageFrameInPanel = CGRect(x: stageOffsetX, y: stageBottom, width: charW, height: charH)
        let normalizedStageRect = NormalizedStageRect(
            x: Double(stageFrameInPanel.minX / max(1.0, panelW)),
            y: Double((panelH - stageFrameInPanel.maxY) / max(1.0, panelH)),
            w: Double(stageFrameInPanel.width / max(1.0, panelW)),
            h: Double(stageFrameInPanel.height / max(1.0, panelH))
        )
        // Leave the area below the caret available to the system candidate panel,
        // including when the shoes are docked behind the Dock.
        let inputFloor = editing ? screen.visibleFrame.minY + 88 : screen.frame.minY
        let safeBottomInsetPt = max(0.0, inputFloor - panelFrame.minY) + defaultSafeBottomMarginPt

        return PetViewportLayout(
            panelFrame: panelFrame,
            characterSize: charSize,
            stageFrameInPanel: stageFrameInPanel,
            normalizedStageRect: normalizedStageRect,
            characterBounds: bounds,
            safeBottomInsetPt: safeBottomInsetPt,
            bubblePlacement: bubblePlacement,
            preferLeftOnFlip: preferLeftOnFlip,
            uiCenterX: uiCenterX
        )
    }

    public static func footAnchoredScaledFrame(
        current: CGRect,
        factor: CGFloat,
        minSize: CGSize = PetConstants.minPanelSize,
        maxSize: CGSize = PetConstants.maxPanelSize,
        visibleFrame: CGRect? = nil
    ) -> CGRect {
        let safeFactor = (factor.isFinite && factor > 0) ? factor : 1.0
        let baseHeight = current.height > 0 ? current.height : PetConstants.defaultPanelSize.height
        let (minH, maxH) = heightBounds(minSize: minSize, maxSize: maxSize)
        let newHeight = min(max(baseHeight * safeFactor, minH), maxH)
        let newWidth = newHeight * aspectRatio

        // Preserve bottom-center foot anchor (midX, minY) in AppKit screen coordinates.
        let footAnchorX = current.midX
        let footAnchorY = current.minY
        let candidate = CGRect(
            x: footAnchorX - newWidth * 0.5,
            y: footAnchorY,
            width: newWidth,
            height: newHeight
        )
        if let vf = visibleFrame, vf.width > 0, vf.height > 0 {
            return clampSingleFrame(candidate, to: vf)
        }
        return candidate
    }

    public static func optionScrollScaleFactor(deltaY: CGFloat, hasPrecise: Bool) -> CGFloat {
        guard deltaY.isFinite else { return 1.0 }
        let normalizedDelta = hasPrecise ? deltaY : deltaY * 12.0
        let raw = exp(normalizedDelta * 0.0045)
        return min(max(raw, 0.75), 1.35)
    }

    /// Computes a `2:3` aspect-locked resized frame when dragging one of the 8 resize handles.
    /// Opposite edges/corners remain anchored; `north`/`south` keep horizontal center anchored,
    /// and `east`/`west`/`north*` keep the bottom foot edge anchored.
    public static func handleResizedFrame(
        initial: CGRect,
        handle: ResizeHandle,
        delta: CGSize,
        minSize: CGSize = PetConstants.minPanelSize,
        maxSize: CGSize = PetConstants.maxPanelSize,
        visibleFrame: CGRect? = nil
    ) -> CGRect {
        let baseH = initial.height > 0 ? initial.height : PetConstants.defaultPanelSize.height
        let baseW = initial.width > 0 ? initial.width : baseH * aspectRatio

        let rawHeight: CGFloat
        switch handle {
        case .north:
            rawHeight = baseH + delta.height
        case .south:
            rawHeight = baseH - delta.height
        case .east:
            rawHeight = (baseW + delta.width) / aspectRatio
        case .west:
            rawHeight = (baseW - delta.width) / aspectRatio
        case .northEast:
            rawHeight = dominantHeight(baseH: baseH, fromX: (baseW + delta.width) / aspectRatio, fromY: baseH + delta.height)
        case .northWest:
            rawHeight = dominantHeight(baseH: baseH, fromX: (baseW - delta.width) / aspectRatio, fromY: baseH + delta.height)
        case .southEast:
            rawHeight = dominantHeight(baseH: baseH, fromX: (baseW + delta.width) / aspectRatio, fromY: baseH - delta.height)
        case .southWest:
            rawHeight = dominantHeight(baseH: baseH, fromX: (baseW - delta.width) / aspectRatio, fromY: baseH - delta.height)
        }

        let (minH, maxH) = heightBounds(minSize: minSize, maxSize: maxSize)
        let newH = min(max(rawHeight.isFinite ? rawHeight : baseH, minH), maxH)
        let newW = newH * aspectRatio

        let origin: CGPoint
        switch handle {
        case .north:
            origin = CGPoint(x: initial.midX - newW * 0.5, y: initial.minY)
        case .south:
            origin = CGPoint(x: initial.midX - newW * 0.5, y: initial.maxY - newH)
        case .east, .northEast:
            origin = CGPoint(x: initial.minX, y: initial.minY)
        case .west, .northWest:
            origin = CGPoint(x: initial.maxX - newW, y: initial.minY)
        case .southEast:
            origin = CGPoint(x: initial.minX, y: initial.maxY - newH)
        case .southWest:
            origin = CGPoint(x: initial.maxX - newW, y: initial.maxY - newH)
        }

        let candidate = CGRect(origin: origin, size: CGSize(width: newW, height: newH))
        if let vf = visibleFrame, vf.width > 0, vf.height > 0 {
            return clampSingleFrame(candidate, to: vf)
        }
        return candidate
    }

    public static func clampFrame(
        _ frame: CGRect,
        toVisibleFrames visibleFrames: [CGRect],
        fallback: CGRect? = nil
    ) -> CGRect {
        let valid = visibleFrames.filter { $0.width > 0 && $0.height > 0 }
        let validFallback = (fallback != nil && fallback!.width > 0 && fallback!.height > 0) ? fallback : nil

        guard !valid.isEmpty else {
            if let fb = validFallback {
                return clampSingleFrame(frame, to: fb)
            }
            return frame
        }

        var bestFrame: CGRect?
        var bestArea: CGFloat = 0
        for vf in valid {
            let inter = frame.intersection(vf)
            if !inter.isNull && !inter.isEmpty {
                let area = inter.width * inter.height
                if area > bestArea {
                    bestArea = area
                    bestFrame = vf
                }
            }
        }

        let target = bestFrame ?? validFallback ?? valid[0]
        return clampSingleFrame(frame, to: target)
    }

    private static func heightBounds(minSize: CGSize, maxSize: CGSize) -> (CGFloat, CGFloat) {
        let minH = max(minSize.height, minSize.width / aspectRatio)
        let maxH = max(minH, min(maxSize.height, maxSize.width / aspectRatio))
        return (minH, maxH)
    }

    private static func dominantHeight(baseH: CGFloat, fromX: CGFloat, fromY: CGFloat) -> CGFloat {
        abs(fromX - baseH) >= abs(fromY - baseH) ? fromX : fromY
    }

    private static func clampSingleFrame(_ frame: CGRect, to target: CGRect) -> CGRect {
        var width = frame.width
        var height = frame.height
        if width > target.width || height > target.height {
            let maxHByTarget = min(target.height, target.width / aspectRatio)
            height = max(1.0, maxHByTarget)
            width = height * aspectRatio
        }

        let maxX = max(target.minX, target.maxX - width)
        let maxY = max(target.minY, target.maxY - height)
        let clampedX = min(max(frame.minX, target.minX), maxX)
        let clampedY = min(max(frame.minY, target.minY), maxY)
        return CGRect(x: clampedX, y: clampedY, width: width, height: height)
    }
}

@MainActor
public final class PetPanel: NSPanel {
    public var allowsKeyStatus: Bool = false
    public var onCancelOperation: (() -> Void)?

    override public var canBecomeKey: Bool { allowsKeyStatus }
    override public var canBecomeMain: Bool { false }

    public init(initialRect: NSRect) {
        super.init(
            contentRect: initialRect,
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        self.isOpaque = false
        self.backgroundColor = .clear
        self.hasShadow = false
        self.alphaValue = 1.0
        self.hidesOnDeactivate = false
        self.isMovableByWindowBackground = false
        self.applyAlwaysOnTop(true)
    }

    // The transparent margins can legitimately extend beyond the desktop.
    // PetPanelGeometry clamps the visible character, input and speech cards.
    override public func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect {
        frameRect
    }

    public func applyAlwaysOnTop(_ enabled: Bool) {
        if enabled {
            self.level = allowsKeyStatus ? .normal : .statusBar
            self.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        } else {
            self.level = .normal
            self.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
        }
    }

    override public func cancelOperation(_ sender: Any?) {
        onCancelOperation?()
    }
}

@MainActor
public final class PetWebView: WKWebView {
    public var onOptionScroll: ((CGFloat, Bool) -> Void)?
    public var onMagnify: ((CGFloat) -> Void)?
    /// Invoked on `Cmd+V` while the panel is accepting text input.
    /// Return `true` when clipboard image(s) were handled natively so WebKit does not
    /// insert filename text or swallow the image paste.
    public var onPasteCommand: (() -> Bool)?

    override public var isOpaque: Bool { false }

    override public func acceptsFirstMouse(for event: NSEvent?) -> Bool {
        true
    }

    public nonisolated static func isPasteKeyEquivalent(_ event: NSEvent) -> Bool {
        guard event.type == .keyDown else { return false }
        let mods = event.modifierFlags
            .intersection(.deviceIndependentFlagsMask)
            .subtracting([.capsLock, .numericPad, .function])
        guard mods == .command else { return false }
        return event.charactersIgnoringModifiers?.lowercased() == "v"
    }

    override public func performKeyEquivalent(with event: NSEvent) -> Bool {
        if Self.isPasteKeyEquivalent(event) {
            if onPasteCommand?() == true {
                return true
            }
            if super.performKeyEquivalent(with: event) {
                return true
            }
            if NSApp?.sendAction(#selector(NSText.paste(_:)), to: nil, from: self) == true {
                return true
            }
            return false
        }
        return super.performKeyEquivalent(with: event)
    }

    override public func scrollWheel(with event: NSEvent) {
        if event.modifierFlags.contains(.option) {
            onOptionScroll?(event.scrollingDeltaY, event.hasPreciseScrollingDeltas)
            return
        }
        super.scrollWheel(with: event)
    }

    override public func magnify(with event: NSEvent) {
        onMagnify?(event.magnification)
    }
}

/// Native Retina crimson-gold (`#DC2626` / `#F59E0B`) border and 8 square handle knobs shown
/// only during temporary resize mode. Returns `nil` from `hitTest` so pointer routing stays
/// owned by `AlphaHitMaskTracker` / the local pointer monitor.
@MainActor
public final class ResizeHandlesOverlayView: NSView {
    public static let knobSize: CGFloat = 9.0
    public static let borderInset: CGFloat = 5.0

    override public init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        self.wantsLayer = true
        self.layer?.backgroundColor = CGColor.clear
        self.layer?.isOpaque = false
        self.isHidden = true
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override public var isOpaque: Bool { false }

    override public func hitTest(_ point: NSPoint) -> NSView? {
        nil
    }

    public static func handleCenters(in bounds: CGRect, inset: CGFloat = borderInset) -> [(ResizeHandle, CGPoint)] {
        let r = bounds.insetBy(dx: inset, dy: inset)
        return [
            (.north, CGPoint(x: r.midX, y: r.maxY)),
            (.northEast, CGPoint(x: r.maxX, y: r.maxY)),
            (.east, CGPoint(x: r.maxX, y: r.midY)),
            (.southEast, CGPoint(x: r.maxX, y: r.minY)),
            (.south, CGPoint(x: r.midX, y: r.minY)),
            (.southWest, CGPoint(x: r.minX, y: r.minY)),
            (.west, CGPoint(x: r.minX, y: r.midY)),
            (.northWest, CGPoint(x: r.minX, y: r.maxY)),
        ]
    }

    override public func draw(_ dirtyRect: NSRect) {
        guard !isHidden, bounds.width > 12, bounds.height > 12 else { return }

        let crimson = NSColor(srgbRed: 0xDC / 255.0, green: 0x26 / 255.0, blue: 0x26 / 255.0, alpha: 0.92)
        let gold = NSColor(srgbRed: 0xF5 / 255.0, green: 0x9E / 255.0, blue: 0x0B / 255.0, alpha: 0.98)

        let borderRect = bounds.insetBy(dx: Self.borderInset, dy: Self.borderInset)
        let borderPath = NSBezierPath(roundedRect: borderRect, xRadius: 4, yRadius: 4)
        borderPath.lineWidth = 2.0
        borderPath.setLineDash([6.0, 4.0], count: 2, phase: 0.0)
        crimson.setStroke()
        borderPath.stroke()

        let innerPath = NSBezierPath(roundedRect: borderRect.insetBy(dx: 1.5, dy: 1.5), xRadius: 3, yRadius: 3)
        innerPath.lineWidth = 0.75
        gold.withAlphaComponent(0.65).setStroke()
        innerPath.stroke()

        let half = Self.knobSize * 0.5
        for (_, center) in Self.handleCenters(in: bounds) {
            let knobRect = CGRect(x: center.x - half, y: center.y - half, width: Self.knobSize, height: Self.knobSize)
            let knobPath = NSBezierPath(rect: knobRect)
            gold.setFill()
            knobPath.fill()
            knobPath.lineWidth = 1.5
            crimson.setStroke()
            knobPath.stroke()
        }
    }
}

@MainActor
public final class PetPanelController: NSObject, NSWindowDelegate {
    private static let hostedCandidateLevel = NSWindow.Level(rawValue: 20)
    private static let imeOwnerTokens: [String] = [
        "InputMethod",
        "SCIM",
        "TCIM",
        "Kotoeri",
        "TextInput",
        "JapaneseIM",
        "ChineseIM",
    ]

    public let config: PetRuntimeConfig
    public let panel: PetPanel
    public let webView: PetWebView
    public let tracker: AlphaHitMaskTracker
    public let resizeOverlayView: ResizeHandlesOverlayView

    public private(set) var isAlwaysOnTop: Bool
    public private(set) var isResizeModeActive: Bool = false
    public private(set) var hasCustomResizeCursor: Bool = false
    public private(set) var characterSize: CGSize
    public private(set) var characterFootAnchor: CGPoint
    public private(set) var characterBounds: NormalizedCharacterBounds = .defaultFullBody
    public private(set) var currentLayout: PetViewportLayout
    public var suppressOutsideClick: Bool = false
    public private(set) var resignKeyCount: Int = 0
    public private(set) var savedFrontApp: NSRunningApplication?
    public private(set) var frontmostCaptureCount: Int = 0
    public private(set) var reloadCount: Int = 0

    public var resizeAutoDismissSeconds: TimeInterval = 10.0

    // Injectable runtime hooks (defaulting to live macOS APIs) for deterministic unit testing.
    public var frontmostAppProvider: @MainActor () -> NSRunningApplication? = {
        NSWorkspace.shared.frontmostApplication
    }
    public var appActivator: @MainActor (NSRunningApplication) -> Void = { app in
        app.activate()
    }
    public var selfActivator: @MainActor () -> Void = {
        NSApp?.activate()
    }
    public var imeWindowHitChecker: @MainActor (CGPoint) -> Bool = { point in
        PetPanelController.isPointInIMECandidateWindow(point)
    }
    public var fullscreenAppChecker: @MainActor (NSRunningApplication?) -> Bool = { app in
        PetPanelController.isFrontmostAppFullscreen(app)
    }
    public var screensProvider: @MainActor () -> [PetScreenMetrics] = {
        NSScreen.screens.map(PetScreenMetrics.init(screen:))
    }
    public var mainScreenProvider: @MainActor () -> PetScreenMetrics? = {
        (NSScreen.main ?? NSScreen.screens.first).map(PetScreenMetrics.init(screen:))
    }

    public var onBodyClicked: (() -> Void)?
    public var onCharacterMoved: ((CGSize) -> Void)?
    public var onBodyRightClicked: ((NSEvent, NSView) -> Void)?
    public var onRequestCloseMiniInput: (() -> Void)?
    public var onResizeModeChanged: ((Bool) -> Void)?
    public var onAlwaysOnTopChanged: ((Bool) -> Void)?
    public var onViewportLayoutChanged: ((PetViewportLayout) -> Void)?
    public var onPasteClipboardImage: (() -> Bool)?

    private let userDefaults: UserDefaults
    private let keyPrefix: String
    private var gestureMachine = BodyPointerGestureStateMachine()
    private var dragInitialFootAnchor: CGPoint = .zero
    private var dragDownScreenPoint: CGPoint = .zero
    private var activeResizeHandle: ResizeHandle?
    private var resizeDownPoint: CGPoint = .zero
    private var resizeInitialCharacterSize: CGSize = PetConstants.defaultCharacterSize
    private var resizeInitialFootAnchor: CGPoint = .zero
    private var resizeAutoDismissTask: Task<Void, Never>?
    private var screenParamsObserver: NSObjectProtocol?
    private var isShutDown: Bool = false

    public init(
        config: PetRuntimeConfig,
        scriptHandler: WKScriptMessageHandler,
        navigationDelegate: WKNavigationDelegate?,
        uiDelegate: WKUIDelegate?,
        userDefaults: UserDefaults? = nil,
        userDefaultsKeyPrefix: String = "megumin.pet."
    ) {
        let resolvedDefaults = userDefaults ?? config.makeUserDefaults()
        self.config = config
        self.userDefaults = resolvedDefaults
        self.keyPrefix = userDefaultsKeyPrefix

        let currentScreens = NSScreen.screens.map(PetScreenMetrics.init(screen:))
        let fallbackScreen = (NSScreen.main ?? NSScreen.screens.first).map(PetScreenMetrics.init(screen:))
        let initialState = Self.loadInitialCharacterState(
            defaults: resolvedDefaults,
            prefix: userDefaultsKeyPrefix,
            screens: currentScreens,
            fallbackScreen: fallbackScreen
        )
        let initialLayout = PetPanelGeometry.computeViewportLayout(
            characterSize: initialState.characterSize,
            footAnchor: initialState.footAnchor,
            characterBounds: .defaultFullBody,
            screens: currentScreens,
            fallbackScreen: fallbackScreen,
            fixedStage: true
        )
        self.characterSize = initialLayout.characterSize
        self.characterFootAnchor = initialLayout.characterFootAnchor
        self.currentLayout = initialLayout

        let savedAlwaysOnTop: Bool
        if resolvedDefaults.object(forKey: "\(userDefaultsKeyPrefix)alwaysOnTop") != nil {
            savedAlwaysOnTop = resolvedDefaults.bool(forKey: "\(userDefaultsKeyPrefix)alwaysOnTop")
        } else {
            savedAlwaysOnTop = true
        }
        self.isAlwaysOnTop = savedAlwaysOnTop

        let panel = PetPanel(initialRect: initialLayout.panelFrame)
        panel.applyAlwaysOnTop(savedAlwaysOnTop)
        self.panel = panel

        let webConfig = Self.makeWebViewConfiguration(scriptHandler: scriptHandler)
        let contentBounds = NSRect(origin: .zero, size: initialLayout.panelFrame.size)
        let webView = PetWebView(frame: contentBounds, configuration: webConfig)
        webView.autoresizingMask = [.width, .height]
        webView.navigationDelegate = navigationDelegate
        webView.uiDelegate = uiDelegate
        Self.configureTransparentWebView(webView)
        self.webView = webView

        let overlay = ResizeHandlesOverlayView(frame: initialLayout.stageFrameInPanel)
        self.resizeOverlayView = overlay

        let container = NSView(frame: contentBounds)
        container.autoresizingMask = [.width, .height]
        container.wantsLayer = true
        container.layer?.backgroundColor = CGColor.clear
        container.layer?.isOpaque = false
        container.addSubview(webView)
        container.addSubview(overlay)
        panel.contentView = container

        let tracker = AlphaHitMaskTracker()
        tracker.stageFrameInPanel = initialLayout.stageFrameInPanel
        tracker.liveStageRectOverride = initialLayout.normalizedStageRect
        self.tracker = tracker

        super.init()

        panel.delegate = self
        panel.onCancelOperation = { [weak self] in
            self?.handleCancelOperation()
        }

        webView.onOptionScroll = { [weak self] deltaY, hasPrecise in
            guard let self else { return }
            let factor = PetPanelGeometry.optionScrollScaleFactor(deltaY: deltaY, hasPrecise: hasPrecise)
            self.applyFootAnchoredScale(factor)
        }
        webView.onMagnify = { [weak self] magnification in
            guard let self else { return }
            let factor = max(0.5, 1.0 + magnification)
            self.applyFootAnchoredScale(factor)
        }
        webView.onPasteCommand = { [weak self] in
            guard let self, self.panel.allowsKeyStatus else { return false }
            return self.onPasteClipboardImage?() ?? false
        }

        tracker.onGlobalEvent = { [weak self] event in
            self?.handleGlobalPointerEvent(event)
        }
        tracker.onLocalEvent = { [weak self] event in
            guard let self else { return event }
            return self.handleLocalPointerEvent(event)
        }

        screenParamsObserver = NotificationCenter.default.addObserver(
            forName: NSApplication.didChangeScreenParametersNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            MainActor.assumeIsolated {
                self?.clampFrameToVisibleScreens()
            }
        }
    }

    public static func makeWebViewConfiguration(scriptHandler: WKScriptMessageHandler) -> WKWebViewConfiguration {
        let cfg = WKWebViewConfiguration()
        cfg.mediaTypesRequiringUserActionForPlayback = []
        cfg.userContentController.add(scriptHandler, name: "meguminPet")
        return cfg
    }

    public static func configureTransparentWebView(_ webView: WKWebView) {
        let privateSel = Selector(("_setDrawsBackground:"))
        let legacySel = Selector(("setDrawsBackground:"))
        if webView.responds(to: privateSel) || webView.responds(to: legacySel) {
            webView.setValue(false, forKey: "drawsBackground")
        }
        webView.underPageBackgroundColor = .clear
        webView.allowsMagnification = false
    }

    public func showAndLoad() {
        guard !isShutDown else { return }
        applyViewportLayout(persist: false, notifyWeb: true)
        panel.ignoresMouseEvents = true
        panel.orderFrontRegardless()
        tracker.startMonitoring()
        webView.load(URLRequest(url: config.petPageURL))
    }

    public func reload() {
        guard !isShutDown else { return }
        reloadCount += 1
        Self.configureTransparentWebView(webView)
        webView.load(URLRequest(url: config.petPageURL))
    }

    public func runTransparencyProbe() async throws -> TransparencyProbeReport {
        let activeScreen = mainScreenProvider()
        return try await PetTransparencyProbe.captureReport(
            webView: webView,
            panel: panel,
            layout: currentLayout,
            screenFrame: activeScreen?.frame,
            screenVisibleFrame: activeScreen?.visibleFrame
        )
    }

    public func setAlwaysOnTop(_ enabled: Bool) {
        let changed = isAlwaysOnTop != enabled
        isAlwaysOnTop = enabled
        panel.applyAlwaysOnTop(enabled)
        persistState()
        if changed {
            onAlwaysOnTopChanged?(enabled)
        }
    }

    public func setResizeMode(_ active: Bool) {
        let changed = isResizeModeActive != active
        isResizeModeActive = active
        tracker.isResizeModeActive = active
        resizeOverlayView.frame = currentLayout.stageFrameInPanel
        resizeOverlayView.isHidden = !active
        resizeOverlayView.needsDisplay = true

        if active {
            restartResizeAutoDismissTimer()
        } else {
            cancelResizeAutoDismissTimer()
            activeResizeHandle = nil
            tracker.isResizingPanel = false
            resetResizeCursorIfNeeded()
        }

        tracker.updateIgnoresMouseEvents(
            screenPoint: NSEvent.mouseLocation,
            panelFrame: panel.frame,
            panel: panel
        )

        if changed {
            onResizeModeChanged?(active)
        }
    }

    public func resetToDefaultSize() {
        characterSize = PetConstants.defaultCharacterSize
        applyViewportLayout(persist: true, notifyWeb: true)
    }

    public func resetPositionAndSize() {
        let fallback = mainScreenProvider()
            ?? screensProvider().first
            ?? PetScreenMetrics(
                frame: CGRect(x: 0, y: 0, width: 1440, height: 900),
                visibleFrame: CGRect(x: 0, y: 0, width: 1440, height: 875),
                safeAreaTop: 0
            )
        let def = PetConstants.defaultCharacterSize
        characterSize = def
        characterFootAnchor = Self.defaultFootAnchor(for: def, on: fallback)
        applyViewportLayout(persist: true, notifyWeb: true)
        panel.orderFrontRegardless()
    }

    public func applyFootAnchoredScale(_ factor: CGFloat) {
        let maxScreenH = targetScreen(for: currentLayout.characterScreenRect)?.physicalToMenuHeight
        characterSize = PetPanelGeometry.scaledCharacterSize(
            current: characterSize,
            factor: factor,
            minSize: PetConstants.minCharacterSize,
            maxSize: PetConstants.maxCharacterSize,
            maxScreenHeight: maxScreenH
        )
        applyViewportLayout(persist: true, notifyWeb: true)
        if isResizeModeActive {
            restartResizeAutoDismissTimer()
        }
    }

    public func applyHandleResize(handle: ResizeHandle, delta: CGSize, initialSize: CGSize, initialFootAnchor: CGPoint, persist: Bool = false) {
        let maxScreenH = targetScreen(for: currentLayout.characterScreenRect)?.physicalToMenuHeight
        characterSize = PetPanelGeometry.footAnchoredHandleScaledSize(
            initialSize: initialSize,
            handle: handle,
            delta: delta,
            minSize: PetConstants.minCharacterSize,
            maxSize: PetConstants.maxCharacterSize,
            maxScreenHeight: maxScreenH
        )
        characterFootAnchor = initialFootAnchor
        applyViewportLayout(persist: persist, notifyWeb: true)
    }

    public func updatePointerHoverCursor(at screenPoint: CGPoint) {
        _ = tracker.updateIgnoresMouseEvents(screenPoint: screenPoint, panelFrame: panel.frame, panel: panel)
        if isResizeModeActive, case .resizeHandle(let handle) = tracker.lastEvaluation?.kind {
            handle.cursor.set()
            hasCustomResizeCursor = true
        } else {
            resetResizeCursorIfNeeded()
        }
    }

    @discardableResult
    public func handleAlphaMaskUpdate(_ payload: [String: Any]) -> Bool {
        let ok = tracker.updateSnapshot(fromPayload: payload)
        if ok {
            // Track the changing silhouette for hit testing, but never let a
            // moving sleeve or hat re-anchor an in-flight gesture.
            if !tracker.isDraggingPanel, !tracker.isResizingPanel,
               let snap = tracker.snapshot,
               !snap.fallbackUsed,
               snap.nonZeroCount >= 24,
               snap.characterBounds.isValid {
                let nextBounds = snap.characterBounds.sanitized
                let delta = max(
                    abs(nextBounds.minX - characterBounds.minX),
                    max(
                        abs(nextBounds.minY - characterBounds.minY),
                        max(abs(nextBounds.maxX - characterBounds.maxX), abs(nextBounds.maxY - characterBounds.maxY))
                    )
                )
                if delta > 0.03 {
                    // The incoming mask describes the current canvas. Preserve its
                    // screen origin when the visible foot padding changes.
                    let stage = currentLayout.characterStageScreenFrame
                    characterFootAnchor.y = stage.minY + stage.height * (1 - CGFloat(nextBounds.maxY))
                    characterBounds = nextBounds
                    applyViewportLayout(persist: false, notifyWeb: true)
                }
            }
            tracker.updateIgnoresMouseEvents(
                screenPoint: NSEvent.mouseLocation,
                panelFrame: panel.frame,
                panel: panel
            )
        }
        return ok
    }

    /// Transitions the CJK IME-safe `.accessory` key-window state without switching activation policy
    /// or forcing a fullscreen Space jump.
    public func setInputFocused(_ focused: Bool) {
        // WKWebView posts both "show" and "focus"; don't re-key the window in
        // the middle of marked text or overwrite the user's previous front app.
        guard focused != panel.allowsKeyStatus else { return }
        if focused {
            let candidate = frontmostAppProvider()
            frontmostCaptureCount += 1
            if let candidate, candidate.bundleIdentifier != PetConstants.bundleIdentifier {
                savedFrontApp = candidate
            }
            // A status-bar level panel covers the floating Pinyin candidate window.
            // Lower only while editing; keep Spaces and the saved pin preference.
            panel.allowsKeyStatus = true
            panel.applyAlwaysOnTop(isAlwaysOnTop)
            applyViewportLayout(persist: false, notifyWeb: true, forceNotify: false)
            panel.ignoresMouseEvents = false
            panel.makeKeyAndOrderFront(nil)
            panel.makeFirstResponder(webView)
            if !fullscreenAppChecker(savedFrontApp) {
                selfActivator()
            }
        } else {
            let previous = savedFrontApp
            savedFrontApp = nil
            panel.allowsKeyStatus = false
            panel.resignKey()
            panel.applyAlwaysOnTop(isAlwaysOnTop)
            applyViewportLayout(persist: false, notifyWeb: true, forceNotify: false)
            if let previous, !previous.isTerminated, previous.bundleIdentifier != PetConstants.bundleIdentifier {
                appActivator(previous)
            }
            tracker.updateIgnoresMouseEvents(
                screenPoint: NSEvent.mouseLocation,
                panelFrame: panel.frame,
                panel: panel
            )
        }
    }

    public func restoreInputFocusIfNeeded() {
        guard panel.allowsKeyStatus else { return }
        panel.makeKeyAndOrderFront(nil)
        panel.makeFirstResponder(webView)
        if !fullscreenAppChecker(savedFrontApp) {
            selfActivator()
        }
    }

    public static func shouldIgnoreExternalWindowClick(
        suppressOutsideClick: Bool,
        windowLevel: NSWindow.Level?
    ) -> Bool {
        // A local candidate window can disappear before a second Quartz hit test.
        suppressOutsideClick || windowLevel == .screenSaver || windowLevel == hostedCandidateLevel
    }

    public func handleOutsideClick(at screenPoint: CGPoint) {
        guard !suppressOutsideClick else { return }
        if isResizeModeActive && !tracker.isResizingPanel {
            setResizeMode(false)
        }
        guard panel.allowsKeyStatus else { return }
        if imeWindowHitChecker(screenPoint) {
            return
        }
        setInputFocused(false)
        onRequestCloseMiniInput?()
    }

    public func clampFrameToVisibleScreens() {
        clampFrameToVisibleScreens(persist: true)
    }

    public func shutdown() {
        guard !isShutDown else { return }
        isShutDown = true
        persistState()
        cancelResizeAutoDismissTimer()
        resetResizeCursorIfNeeded()
        tracker.stopMonitoring()
        gestureMachine.cancel()
        activeResizeHandle = nil
        tracker.isDraggingPanel = false
        tracker.isResizingPanel = false
        suppressOutsideClick = false
        savedFrontApp = nil
        if let observer = screenParamsObserver {
            NotificationCenter.default.removeObserver(observer)
            screenParamsObserver = nil
        }
        webView.configuration.userContentController.removeScriptMessageHandler(forName: "meguminPet")
        panel.delegate = nil
        panel.orderOut(nil)
    }

    // MARK: - NSWindowDelegate

    /// Strictly preserves mini-input focus state so floating macOS CJK IME candidate windows
    /// never truncate active composition.
    public func windowDidResignKey(_ notification: Notification) {
        resignKeyCount += 1
    }

    // MARK: - IME & Fullscreen Inspection

    // Apple Pinyin can host the candidate bar in our own process at layer
    // 20. Its owner name then contains no IME identifier. Require the exact
    // PID and layer so ordinary app windows still dismiss the input.
    public static func isIMECandidateWindow(ownerName: String, layer: Int, ownerPID: pid_t? = nil) -> Bool {
        guard layer > 0 else { return false }
        if layer == hostedCandidateLevel.rawValue && ownerPID == ProcessInfo.processInfo.processIdentifier { return true }
        return imeOwnerTokens.contains { ownerName.localizedCaseInsensitiveContains($0) }
    }

    public static func isPointInIMECandidateWindow(_ screenPoint: CGPoint) -> Bool {
        guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] else {
            return false
        }
        let primaryHeight = CGDisplayBounds(CGMainDisplayID()).height
        let cgPoint = CGPoint(x: screenPoint.x, y: primaryHeight - screenPoint.y)

        for info in list {
            let layer = (info[kCGWindowLayer as String] as? NSNumber)?.intValue ?? 0
            let owner = info[kCGWindowOwnerName as String] as? String ?? ""
            let ownerPID = (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value
            guard isIMECandidateWindow(ownerName: owner, layer: layer, ownerPID: ownerPID),
                  let boundsDict = info[kCGWindowBounds as String] as? [String: Any],
                  let rect = CGRect(dictionaryRepresentation: boundsDict as CFDictionary) else {
                continue
            }
            if rect.contains(cgPoint) {
                return true
            }
        }
        return false
    }

    /// Notch-aware fullscreen check matching Quartz top-left coordinates.
    public nonisolated static func isWindowRectFullscreen(
        windowBounds: CGRect,
        screenQuartzFrame: CGRect,
        topMenuOrNotchInset: CGFloat,
        bottomDockInset: CGFloat,
        safeAreaTop: CGFloat = 0.0,
        tolerance: CGFloat = 2.0
    ) -> Bool {
        guard !windowBounds.isEmpty, screenQuartzFrame.width > tolerance, screenQuartzFrame.height > tolerance else {
            return false
        }
        guard abs(windowBounds.minX - screenQuartzFrame.minX) <= tolerance,
              windowBounds.width >= screenQuartzFrame.width - tolerance,
              abs(windowBounds.maxY - screenQuartzFrame.maxY) <= tolerance else {
            return false
        }
        if bottomDockInset > 4.0 {
            return windowBounds.minY >= screenQuartzFrame.minY - tolerance
                && windowBounds.minY <= screenQuartzFrame.minY + topMenuOrNotchInset + 4.0
        }
        if windowBounds.minY <= screenQuartzFrame.minY + tolerance {
            return true
        }
        if safeAreaTop > 0.0,
           abs(windowBounds.minY - (screenQuartzFrame.minY + safeAreaTop)) <= tolerance,
           windowBounds.height >= screenQuartzFrame.height - safeAreaTop - tolerance {
            return true
        }
        return false
    }

    public static func isFrontmostAppFullscreen(_ app: NSRunningApplication?) -> Bool {
        guard let app, app.bundleIdentifier != PetConstants.bundleIdentifier else { return false }
        let screens = NSScreen.screens
        guard !screens.isEmpty else { return false }
        guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] else {
            return false
        }

        let primaryHeight = CGDisplayBounds(CGMainDisplayID()).height
        let screenEntries = screens.map { screen -> (quartzFrame: CGRect, topInset: CGFloat, bottomDockInset: CGFloat, safeAreaTop: CGFloat) in
            let metrics = PetScreenMetrics(screen: screen)
            let f = metrics.frame
            let q = CGRect(x: f.minX, y: primaryHeight - (f.minY + f.height), width: f.width, height: f.height)
            return (q, metrics.topMenuOrNotchInset, metrics.bottomDockInset, metrics.safeAreaTop)
        }

        let targetPID = app.processIdentifier
        for info in list {
            let pid = (info[kCGWindowOwnerPID as String] as? NSNumber)?.int32Value ?? -1
            let layer = (info[kCGWindowLayer as String] as? NSNumber)?.intValue ?? 0
            guard pid == targetPID, layer == 0,
                  let boundsDict = info[kCGWindowBounds as String] as? [String: Any],
                  let rect = CGRect(dictionaryRepresentation: boundsDict as CFDictionary) else {
                continue
            }
            for sc in screenEntries {
                if isWindowRectFullscreen(
                    windowBounds: rect,
                    screenQuartzFrame: sc.quartzFrame,
                    topMenuOrNotchInset: sc.topInset,
                    bottomDockInset: sc.bottomDockInset,
                    safeAreaTop: sc.safeAreaTop
                ) {
                    return true
                }
            }
        }
        return false
    }

    // MARK: - Pointer Routing

    private func handleGlobalPointerEvent(_ event: NSEvent) {
        let mouse = NSEvent.mouseLocation
        tracker.updateIgnoresMouseEvents(screenPoint: mouse, panelFrame: panel.frame, panel: panel)
        if !isResizeModeActive || {
            if case .resizeHandle = tracker.lastEvaluation?.kind { return false }
            return true
        }() {
            resetResizeCursorIfNeeded()
        }

        if event.type == .leftMouseDown || event.type == .rightMouseDown {
            if tracker.evaluate(screenPoint: mouse, panelFrame: panel.frame).shouldIgnoreMouse {
                handleOutsideClick(at: mouse)
            }
        }
    }

    private func handleLocalPointerEvent(_ event: NSEvent) -> NSEvent? {
        let mouse = NSEvent.mouseLocation

        if let eventWindow = event.window, eventWindow !== panel {
            if !Self.shouldIgnoreExternalWindowClick(
                suppressOutsideClick: suppressOutsideClick,
                windowLevel: eventWindow.level
            ),
               (event.type == .leftMouseDown || event.type == .rightMouseDown),
               tracker.evaluate(screenPoint: mouse, panelFrame: panel.frame).shouldIgnoreMouse {
                handleOutsideClick(at: mouse)
            }
            tracker.updateIgnoresMouseEvents(screenPoint: mouse, panelFrame: panel.frame, panel: panel)
            return event
        }

        if let handle = activeResizeHandle {
            switch event.type {
            case .leftMouseDragged:
                let delta = CGSize(width: mouse.x - resizeDownPoint.x, height: mouse.y - resizeDownPoint.y)
                applyHandleResize(
                    handle: handle,
                    delta: delta,
                    initialSize: resizeInitialCharacterSize,
                    initialFootAnchor: resizeInitialFootAnchor,
                    persist: false
                )
                return nil
            case .leftMouseUp:
                activeResizeHandle = nil
                tracker.isResizingPanel = false
                applyViewportLayout(persist: true, notifyWeb: true)
                restartResizeAutoDismissTimer()
                updatePointerHoverCursor(at: mouse)
                return nil
            default:
                return nil
            }
        }

        if gestureMachine.isActive {
            switch event.type {
            case .leftMouseDragged:
                switch gestureMachine.handleLeftMouseDragged(to: mouse) {
                case .beginDrag, .updateDrag:
                    updateCharacterMove(to: mouse)
                    return nil
                case .consumedLock:
                    return nil
                default:
                    return event
                }
            case .leftMouseUp:
                let action = gestureMachine.handleLeftMouseUp(at: mouse)
                tracker.isDraggingPanel = false
                switch action {
                case .emitClick:
                    tracker.updateIgnoresMouseEvents(screenPoint: mouse, panelFrame: panel.frame, panel: panel)
                    onBodyClicked?()
                    return nil
                case .endDrag:
                    endCharacterMove(at: mouse)
                    return nil
                default:
                    tracker.updateIgnoresMouseEvents(screenPoint: mouse, panelFrame: panel.frame, panel: panel)
                    return event
                }
            default:
                break
            }
        }

        switch event.type {
        case .mouseMoved:
            updatePointerHoverCursor(at: mouse)
            return event

        case .leftMouseDown:
            if !panel.frame.contains(mouse) {
                handleOutsideClick(at: mouse)
                return event
            }
            let eval = tracker.evaluate(screenPoint: mouse, panelFrame: panel.frame)
            switch eval.kind {
            case .resizeHandle(let handle):
                activeResizeHandle = handle
                resizeDownPoint = mouse
                resizeInitialCharacterSize = characterSize
                resizeInitialFootAnchor = characterFootAnchor
                tracker.isResizingPanel = true
                cancelResizeAutoDismissTimer()
                return nil
            case .uiOverlay:
                return event
            case .characterBody:
                beginCharacterMove(at: mouse)
                gestureMachine.handleLeftMouseDown(at: mouse, panelOrigin: panel.frame.origin)
                return nil
            case .transparent, .outside, .lockedDragOrResize:
                return event
            }

        case .rightMouseDown:
            if !panel.frame.contains(mouse) {
                handleOutsideClick(at: mouse)
                return event
            }
            let eval = tracker.evaluate(screenPoint: mouse, panelFrame: panel.frame)
            switch eval.kind {
            case .uiOverlay(let id) where id == "petMiniInputBar":
                return event
            case .characterBody, .resizeHandle, .uiOverlay:
                gestureMachine.handleRightMouseDown()
                onBodyRightClicked?(event, webView)
                return nil
            case .transparent, .outside, .lockedDragOrResize:
                return event
            }

        default:
            return event
        }
    }

    private func resetResizeCursorIfNeeded() {
        if hasCustomResizeCursor {
            NSCursor.arrow.set()
            hasCustomResizeCursor = false
        }
    }

    private func handleCancelOperation() {
        if isResizeModeActive {
            setResizeMode(false)
        }
    }

    // MARK: - Resize Auto-Dismiss

    private func restartResizeAutoDismissTimer() {
        cancelResizeAutoDismissTimer()
        let delay = max(0.05, resizeAutoDismissSeconds)
        resizeAutoDismissTask = Task { @MainActor [weak self] in
            do {
                try await Task.sleep(for: .seconds(delay))
            } catch {
                return
            }
            guard let self, self.isResizeModeActive, !self.tracker.isResizingPanel else { return }
            self.setResizeMode(false)
        }
    }

    private func cancelResizeAutoDismissTimer() {
        resizeAutoDismissTask?.cancel()
        resizeAutoDismissTask = nil
    }

    // MARK: - Drag Move & Persistence

    public func beginCharacterMove(at screenPoint: CGPoint) {
        tracker.isDraggingPanel = true
        dragDownScreenPoint = screenPoint
        dragInitialFootAnchor = characterFootAnchor
    }

    public func updateCharacterMove(to screenPoint: CGPoint) {
        moveCharacter(to: screenPoint, finishing: false)
    }

    public func endCharacterMove(at screenPoint: CGPoint) {
        moveCharacter(to: screenPoint, finishing: true)
        tracker.isDraggingPanel = false
        tracker.updateIgnoresMouseEvents(screenPoint: screenPoint, panelFrame: panel.frame, panel: panel)
    }

    private func moveCharacter(to screenPoint: CGPoint, finishing: Bool) {
        let old = currentLayout.characterStageScreenFrame.origin
        characterFootAnchor = CGPoint(
            x: dragInitialFootAnchor.x + (screenPoint.x - dragDownScreenPoint.x),
            y: dragInitialFootAnchor.y + (screenPoint.y - dragDownScreenPoint.y)
        )
        applyViewportLayout(persist: finishing, notifyWeb: true, forceNotify: false)
        let new = currentLayout.characterStageScreenFrame.origin
        // AppKit and Live2D both use positive Y upwards. Exclude motion blocked
        // at monitor edges, and do not replay the last delta on mouse-up.
        if new != old {
            onCharacterMoved?(CGSize(width: new.x - old.x, height: new.y - old.y))
        }
    }

    public func clampFrameToVisibleScreens(persist: Bool) {
        applyViewportLayout(persist: persist, notifyWeb: true, forceNotify: true)
    }

    private static func shouldNotifyViewportLayoutChange(
        from old: PetViewportLayout,
        to new: PetViewportLayout
    ) -> Bool {
        if old.bubblePlacement != new.bubblePlacement || old.preferLeftOnFlip != new.preferLeftOnFlip {
            return true
        }
        return abs(old.panelFrame.width - new.panelFrame.width) >= 0.5
            || abs(old.panelFrame.height - new.panelFrame.height) >= 0.5
            || abs(old.characterSize.width - new.characterSize.width) >= 0.5
            || abs(old.characterSize.height - new.characterSize.height) >= 0.5
            || abs(old.stageLeft - new.stageLeft) >= 0.5
            || abs(old.stageBottom - new.stageBottom) >= 0.5
            || abs(old.charCenterX - new.charCenterX) >= 0.5
            || abs(old.safeBottomInsetPt - new.safeBottomInsetPt) >= 0.5
            || abs(old.hatTopFromBottom - new.hatTopFromBottom) >= 0.5
    }

    private func applyViewportLayout(persist: Bool, notifyWeb: Bool, forceNotify: Bool = true) {
        let previousLayout = currentLayout
        let screens = screensProvider()
        let fallback = mainScreenProvider() ?? screens.first
        let layout = PetPanelGeometry.computeViewportLayout(
            characterSize: characterSize,
            footAnchor: characterFootAnchor,
            characterBounds: characterBounds,
            screens: screens,
            fallbackScreen: fallback,
            fixedStage: true,
            editing: panel.allowsKeyStatus
        )
        currentLayout = layout
        characterSize = layout.characterSize
        characterFootAnchor = layout.characterFootAnchor

        if panel.frame.size != layout.panelFrame.size {
            panel.setFrame(layout.panelFrame, display: true)
        } else if panel.frame.origin != layout.panelFrame.origin {
            panel.setFrameOrigin(layout.panelFrame.origin)
        }
        if resizeOverlayView.frame != layout.stageFrameInPanel {
            resizeOverlayView.frame = layout.stageFrameInPanel
            resizeOverlayView.needsDisplay = true
        }
        tracker.stageFrameInPanel = layout.stageFrameInPanel
        tracker.liveStageRectOverride = layout.normalizedStageRect

        if persist {
            persistState()
        }
        if notifyWeb && (forceNotify || Self.shouldNotifyViewportLayoutChange(from: previousLayout, to: layout)) {
            onViewportLayoutChanged?(layout)
        }
    }

    private func targetScreen(for rect: CGRect) -> PetScreenMetrics? {
        PetPanelGeometry.selectTargetScreen(
            for: rect,
            screens: screensProvider(),
            fallback: mainScreenProvider()
        )
    }

    private func persistState() {
        let f = panel.frame
        userDefaults.set(Double(characterSize.width), forKey: "\(keyPrefix)character.w")
        userDefaults.set(Double(characterSize.height), forKey: "\(keyPrefix)character.h")
        userDefaults.set(Double(characterFootAnchor.x), forKey: "\(keyPrefix)foot.x")
        userDefaults.set(Double(characterFootAnchor.y), forKey: "\(keyPrefix)foot.y")
        userDefaults.set(Double(f.minX), forKey: "\(keyPrefix)frame.x")
        userDefaults.set(Double(f.minY), forKey: "\(keyPrefix)frame.y")
        userDefaults.set(Double(f.width), forKey: "\(keyPrefix)frame.w")
        userDefaults.set(Double(f.height), forKey: "\(keyPrefix)frame.h")
        userDefaults.set(isAlwaysOnTop, forKey: "\(keyPrefix)alwaysOnTop")
    }

    private static func defaultFootAnchor(for charSize: CGSize, on screen: PetScreenMetrics) -> CGPoint {
        let vf = screen.visibleFrame
        let footX = vf.maxX - 460.0 + charSize.width * 0.5
        let footY = vf.minY + 24.0
        return CGPoint(x: footX, y: footY)
    }

    private static func loadInitialCharacterState(
        defaults: UserDefaults,
        prefix: String,
        screens: [PetScreenMetrics],
        fallbackScreen: PetScreenMetrics?
    ) -> (characterSize: CGSize, footAnchor: CGPoint) {
        let kcw = "\(prefix)character.w"
        let kch = "\(prefix)character.h"
        let kfx = "\(prefix)foot.x"
        let kfy = "\(prefix)foot.y"

        if defaults.object(forKey: kcw) != nil,
           defaults.object(forKey: kch) != nil,
           defaults.object(forKey: kfx) != nil,
           defaults.object(forKey: kfy) != nil {
            let w = CGFloat(defaults.double(forKey: kcw))
            let h = CGFloat(defaults.double(forKey: kch))
            let fx = CGFloat(defaults.double(forKey: kfx))
            let fy = CGFloat(defaults.double(forKey: kfy))
            if w.isFinite && h.isFinite && fx.isFinite && fy.isFinite
                && w >= PetConstants.minCharacterSize.width && h >= PetConstants.minCharacterSize.height {
                let size = PetPanelGeometry.clampedCharacterSize(CGSize(width: w, height: h))
                return (size, CGPoint(x: fx, y: fy))
            }
        }

        // Smooth migration from legacy `frame.{x,y,w,h}`.
        let kx = "\(prefix)frame.x"
        let ky = "\(prefix)frame.y"
        let kw = "\(prefix)frame.w"
        let kh = "\(prefix)frame.h"
        if defaults.object(forKey: kx) != nil,
           defaults.object(forKey: ky) != nil,
           defaults.object(forKey: kw) != nil,
           defaults.object(forKey: kh) != nil {
            let x = CGFloat(defaults.double(forKey: kx))
            let y = CGFloat(defaults.double(forKey: ky))
            let w = CGFloat(defaults.double(forKey: kw))
            let h = CGFloat(defaults.double(forKey: kh))
            if x.isFinite && y.isFinite && w >= PetConstants.minCharacterSize.width && h >= PetConstants.minCharacterSize.height {
                let size = PetPanelGeometry.clampedCharacterSize(CGSize(width: w, height: h))
                let footPad = size.height * CGFloat(1.0 - NormalizedCharacterBounds.defaultFullBody.maxY)
                return (size, CGPoint(x: x + w * 0.5, y: y + footPad))
            }
        }

        let fallback = fallbackScreen ?? screens.first ?? PetScreenMetrics(
            frame: CGRect(x: 0, y: 0, width: 1440, height: 900),
            visibleFrame: CGRect(x: 0, y: 0, width: 1440, height: 875),
            safeAreaTop: 0
        )
        let def = PetConstants.defaultCharacterSize
        return (def, defaultFootAnchor(for: def, on: fallback))
    }
}
