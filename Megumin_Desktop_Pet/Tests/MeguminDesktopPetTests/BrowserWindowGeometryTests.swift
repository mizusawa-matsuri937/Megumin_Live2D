import CoreGraphics
import XCTest
@testable import MeguminDesktopPet

final class BrowserWindowGeometryTests: XCTestCase {
    typealias Provider = SystemFrontmostContextProvider
    private typealias Screen = Provider.ScreenQuartzMetrics
    private let screen = CGRect(x: 0, y: 0, width: 1440, height: 900)

    private func display(_ x: CGFloat = 0, id: UInt32? = 2, y: CGFloat = 0) -> Screen {
        let bounds = CGRect(x: x, y: y, width: 1440, height: 900)
        return Screen(appKitFrame: bounds, visibleFrame: bounds, safeAreaTop: 0, primaryHeight: 900, displayID: id)
    }

    private func window(_ id: UInt32, _ rect: CGRect, _ title: String, pid: Int32 = 71) -> [String: Any] {
        [kCGWindowOwnerPID as String: NSNumber(value: pid),
         kCGWindowLayer as String: NSNumber(value: 0),
         kCGWindowBounds as String: rect.dictionaryRepresentation,
         kCGWindowNumber as String: NSNumber(value: id),
         kCGWindowName as String: title]
    }

    func testOffscreenChromeTransitionWindowDoesNotHideFullscreenPlayer() {
        let player = window(81, screen, "L3Fixture 第1集")
        for x: CGFloat in [-1800, -1440, 1440, 1600] {
            let helper = window(80, screen.offsetBy(dx: x, dy: 0), "")
            let result = Provider.frontmostWindow(in: [helper, player], pid: 71, screens: [display()])
            XCTAssertEqual(result.windowID, 81)
            XCTAssertEqual(result.displayID, 2)
            XCTAssertEqual(result.title, "L3Fixture 第1集")
            XCTAssertTrue(result.isFullscreen)
        }
    }

    func testVisibleUntitledWindowDoesNotBorrowVideoBehindIt() {
        for x: CGFloat in [-1439, 0, 1439] {
            let front = window(80, screen.offsetBy(dx: x, dy: 0), "  ")
            let rear = window(81, screen, "L3Fixture 第1集")
            let result = Provider.frontmostWindow(in: [front, rear], pid: 71, screens: [display()])
            XCTAssertEqual(result.windowID, 80)
            XCTAssertEqual(result.displayID, 2)
            XCTAssertTrue(result.title.isEmpty)
        }
    }

    func testPositiveAreaOfGreatestIntersectionControlsDisplayAndFullscreen() {
        let offset = screen.offsetBy(dx: -1440, dy: -900)
        let screens = [display(), display(-1440, id: 4, y: 900)]
        let helper = window(77, screen.offsetBy(dx: 0, dy: -900), "L3Fixture 第2集")
        let player = window(78, offset, "L3Fixture 第1集")
        for order in [screens, Array(screens.reversed())] {
            let result = Provider.frontmostWindow(in: [helper, player], pid: 71, screens: order)
            XCTAssertEqual(result.displayID, 4)
            XCTAssertEqual(result.windowID, 78)
            XCTAssertTrue(result.isFullscreen)
        }
        let spanning = window(79, screen.offsetBy(dx: -999, dy: 0), "L3Fixture 第3集")
        let result = Provider.frontmostWindow(in: [spanning], pid: 71, screens: [display(), display(-1440, id: 4)])
        XCTAssertEqual(result.displayID, 4)
        XCTAssertFalse(result.isFullscreen)
    }

    func testUnprovableGeometryOrMissingIdentityNeverBorrowsRearWindow() {
        let player = window(81, screen, "L3Fixture 第1集")
        var ambiguous = window(80, screen, "")
        ambiguous.removeValue(forKey: kCGWindowBounds as String)
        let missing = Provider.frontmostWindow(in: [ambiguous, player], pid: 71, screens: [display()])
        XCTAssertNil(missing.displayID)
        XCTAssertTrue(missing.title.isEmpty)
        let unbound = Provider.frontmostWindow(in: [window(80, screen, ""), player], pid: 71,
                                               screens: [display(id: nil), display(1440, id: 5)])
        XCTAssertNil(unbound.displayID)
        XCTAssertEqual(unbound.windowID, 80)
        XCTAssertTrue(unbound.title.isEmpty)
        let foreign = window(82, screen, "L3Fixture 第2集", pid: 72)
        let offscreen = window(83, screen.offsetBy(dx: 1441, dy: 0), "L3Fixture 第3集")
        for displays in [[display()], []] {
            let result = Provider.frontmostWindow(in: [foreign, offscreen], pid: 71, screens: displays)
            XCTAssertNil(result.displayID)
            XCTAssertNil(result.windowID)
            XCTAssertTrue(result.title.isEmpty)
        }
    }
}
