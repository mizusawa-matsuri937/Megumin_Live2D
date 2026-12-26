import Foundation
import CoreGraphics
import ImageIO
import XCTest
@testable import MeguminDesktopPet

final class PortraitCropTests: XCTestCase {
    private func fixture() throws -> Data {
        let ctx = try XCTUnwrap(CGContext(data: nil, width: 500, height: 400,
            bitsPerComponent: 8, bytesPerRow: 500, space: CGColorSpaceCreateDeviceGray(),
            bitmapInfo: CGImageAlphaInfo.none.rawValue))
        // Draw in Quartz's bottom-left system. The crop protocol uses the upper left.
        ctx.setFillColor(gray: 0.25, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: 500, height: 400))
        ctx.setFillColor(gray: 1, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 300, width: 200, height: 100))
        ctx.fill(CGRect(x: 300, y: 0, width: 200, height: 100))
        let data = NSMutableData()
        let dest = try XCTUnwrap(CGImageDestinationCreateWithData(data, "public.jpeg" as CFString, 1, nil))
        let metadata = [kCGImagePropertyTIFFDictionary: [kCGImagePropertyTIFFArtist: "TEST_PRIVATE_META"]]
        CGImageDestinationAddImage(dest, try XCTUnwrap(ctx.makeImage()), metadata as CFDictionary)
        XCTAssertTrue(CGImageDestinationFinalize(dest))
        return data as Data
    }

    private func process(_ image: Data, _ boxes: [Any]) throws -> [String] {
        PortraitCrop.process(try JSONSerialization.data(withJSONObject: [
            "image": image.base64EncodedString(), "boxes": boxes
        ]))
    }

    func testTopLeftOrderAndMaskWithoutSourceMetadata() throws {
        let original = try fixture()
        let marker = Data("TEST_PRIVATE_META".utf8)
        XCTAssertNotNil(original.range(of: marker))
        let result = try process(original, [[0, 0, 500, 400], [0, 0, 1000, 1000], [500, 600, 1000, 1000]])
        XCTAssertEqual(result.count, 3)
        XCTAssertEqual(result[1], "")
        for index in [0, 2] {
            let data = try XCTUnwrap(Data(base64Encoded: result[index]))
            XCTAssertNil(data.range(of: marker))
            let source = try XCTUnwrap(CGImageSourceCreateWithData(data as CFData, nil))
            let image = try XCTUnwrap(CGImageSourceCreateImageAtIndex(source, 0, nil))
            XCTAssertEqual(image.width, 144)
            XCTAssertEqual(image.height, 144)
            let grid = FrameDiffAnalyzer.lumaGrid(from: image)
            let w = FrameDiffAnalyzer.gridWidth
            let top = grid[w * 9 + w/2], bottom = grid[w * 27 + w/2]
            XCTAssertGreaterThan(index == 0 ? top : bottom, 220)
            XCTAssertLessThan(index == 0 ? bottom : top, 100)
            for i in [0, w-1, grid.count-w, grid.count-1] { XCTAssertLessThan(grid[i], 20) }
        }
    }

    func testInvalidRegionsNeverFallBackToFullImage() throws {
        let image = try fixture()
        for boxes: [Any] in [
            [[-1, 0, 250, 200], [500, 0, 1001, 200], [0, 0, 501, 400]],
            [[250, 120, 150, 200], [0, 0, 1, 1], [0, 0, 1000, 100]],
            ["unexpected", [0, false, 200, 100], [1, 2, 3]]
        ] {
            XCTAssertEqual(try process(image, boxes), ["", "", ""])
        }
        XCTAssertEqual(try process(image, Array(repeating: [0, 0, 300, 300], count: 4)), [])
        XCTAssertEqual(try process(Data("not an image".utf8), [[0, 0, 250, 250]]), [""])
        XCTAssertEqual(PortraitCrop.process(Data("not JSON".utf8)), [])
    }

    func testRejectEmptyContentAndNonL3Size() throws {
        for width in [400, 2048] {
            let image = makeSolidImage(width: width, height: 400, gray: 128)
            let jpeg = try XCTUnwrap(FastJPEGTranscoder.encodeSinglePass(cgImage: image, quality: 0.74))
            XCTAssertEqual(try process(jpeg, [[200, 200, 500, 500]]), [""])
        }
    }
}
