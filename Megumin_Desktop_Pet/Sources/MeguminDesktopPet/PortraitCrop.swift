import CoreGraphics
import Foundation
import ImageIO

/// In-memory transform of the latest L3 JPEG. No paths, network, or screen access.
enum PortraitCrop {
    private static let maxInput = ScreenPerceptionEngine.l2L3AutoMaxJPEGBytes * 2
    private static let maxEdge = 144

    private struct Request: Decodable {
        let image: Data
        let boxes: [Box]
    }

    private struct Box: Decodable {
        let coordinates: [Double]
        init(from decoder: Decoder) throws {
            // Preserve positional correspondence when only one region is invalid.
            coordinates = (try? decoder.singleValueContainer().decode([Double].self)) ?? []
        }
    }

    static func run() {
        let input = FileHandle.standardInput.readData(ofLength: maxInput + 1)
        let output = (try? JSONEncoder().encode(process(input))) ?? Data("[]".utf8)
        FileHandle.standardOutput.write(output)
    }

    static func process(_ input: Data) -> [String] {
        guard input.count <= maxInput, let request = try? JSONDecoder().decode(Request.self, from: input),
              (1...3).contains(request.boxes.count) else { return [] }
        let bytes = request.image
        let edge = ScreenPerceptionEngine.l2L3AutoMaxLongEdge
        guard bytes.count <= ScreenPerceptionEngine.l2L3AutoMaxJPEGBytes,
              bytes.starts(with: [0xff, 0xd8, 0xff]), bytes.suffix(2) == Data([0xff, 0xd9]),
              let source = CGImageSourceCreateWithData(bytes as CFData, nil),
              CGImageSourceGetType(source) as String? == "public.jpeg",
              CGImageSourceGetCount(source) == 1,
              let info = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = info[kCGImagePropertyPixelWidth] as? Int, (1...edge).contains(width),
              let height = info[kCGImagePropertyPixelHeight] as? Int, (1...edge).contains(height),
              (info[kCGImagePropertyOrientation] as? Int ?? 1) == 1,
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil),
              image.width == width, image.height == height,
              CGImageSourceGetStatusAtIndex(source, 0) == .statusComplete else {
            return Array(repeating: "", count: request.boxes.count)
        }
        return request.boxes.map { crop(image, $0.coordinates)?.base64EncodedString() ?? "" }
    }

    private static func crop(_ image: CGImage, _ box: [Double]) -> Data? {
        guard box.count == 4, box.allSatisfy({ (0...1000).contains($0) }) else { return nil }
        // CGImage cropping uses the upper-left origin, unlike CGContext drawing.
        // Round inwards so scaling never includes a pixel beyond the supplied box.
        let x = CGFloat(image.width) / 1000, y = CGFloat(image.height) / 1000
        let top = ceil(box[0] * y), left = ceil(box[1] * x)
        let w = floor(box[3] * x) - left, h = floor(box[2] * y) - top
        guard min(w, h) >= 16, max(w, h) <= 3 * min(w, h),
              (box[2] - box[0]) * (box[3] - box[1]) <= 200_000,
              let region = image.cropping(to: CGRect(x: left, y: top, width: w, height: h))
        else { return nil }

        let grid = FrameDiffAnalyzer.lumaGrid(from: region)
        guard Int(grid.max() ?? 0) - Int(grid.min() ?? 0) > 3 else { return nil }
        let scale = min(1, CGFloat(maxEdge) / max(w, h))
        let width = Int((w * scale).rounded()), height = Int((h * scale).rounded())
        guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
            bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        let bounds = CGRect(x: 0, y: 0, width: width, height: height)
        context.setFillColor(gray: 0, alpha: 1)
        context.fill(bounds)
        context.addEllipse(in: bounds)
        context.clip()
        context.interpolationQuality = .high
        context.draw(region, in: bounds)
        // A fresh bitmap does not inherit source EXIF, thumbnails or comments.
        guard let portrait = context.makeImage() else { return nil }
        return FastJPEGTranscoder.encodeSinglePass(cgImage: portrait, quality: 0.84)
    }
}
