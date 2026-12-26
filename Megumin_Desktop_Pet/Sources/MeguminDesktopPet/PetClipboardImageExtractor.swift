import AppKit
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

public struct ClipboardPastedImage: Equatable, Codable, Sendable {
    public let mimeType: String
    public let dataB64: String
    public let width: Int
    public let height: Int

    public init(mimeType: String, dataB64: String, width: Int, height: Int) {
        self.mimeType = mimeType
        self.dataB64 = dataB64
        self.width = width
        self.height = height
    }

    public func toEventDictionary() -> [String: Any] {
        [
            "mimeType": mimeType,
            "dataB64": dataB64,
            "width": width,
            "height": height,
        ]
    }
}

public enum ClipboardImagePasteResult: Equatable, Sendable {
    case images([ClipboardPastedImage])
    case noImage
    case failed(String)
}

/// Pure-memory clipboard image extractor for macOS `NSPasteboard`.
/// Supports screenshots (`public.png` / `public.tiff`), browser "Copy Image",
/// Photos.app copies (`public.heic` / `public.jpeg` / `public.file-url`),
/// and Finder-copied image files without touching disk or disrupting text/table paste.
public enum PetClipboardImageExtractor: Sendable {
    public static let maxImagesPerPaste: Int = 6
    public static let maxDecodedBytes: Int = 6 * 1024 * 1024 // 6 MB backend staging cap
    public static let maxLongEdge: Int = 2048
    public static let jpegCompressionFactor: Double = 0.88
    public static let directPNGMaxBytes: Int = 3 * 1024 * 1024

    private static let directImagePasteboardTypes: [NSPasteboard.PasteboardType] = [
        .png,
        NSPasteboard.PasteboardType("public.jpeg"),
        NSPasteboard.PasteboardType("public.jfif"),
        NSPasteboard.PasteboardType("org.webmproject.webp"),
        NSPasteboard.PasteboardType("public.heic"),
        NSPasteboard.PasteboardType("public.heif"),
        NSPasteboard.PasteboardType("public.avif"),
        NSPasteboard.PasteboardType("com.compuserve.gif"),
        .tiff,
        NSPasteboard.PasteboardType("com.microsoft.bmp"),
    ]

    private static let explicitBitmapTypes: Set<NSPasteboard.PasteboardType> = [
        .png,
        NSPasteboard.PasteboardType("public.jpeg"),
        NSPasteboard.PasteboardType("public.jfif"),
        NSPasteboard.PasteboardType("org.webmproject.webp"),
        NSPasteboard.PasteboardType("public.heic"),
        NSPasteboard.PasteboardType("public.heif"),
        NSPasteboard.PasteboardType("public.avif"),
        NSPasteboard.PasteboardType("com.compuserve.gif"),
        NSPasteboard.PasteboardType("com.microsoft.bmp"),
    ]

    private static let richDocumentTypes: Set<NSPasteboard.PasteboardType> = [
        .rtf,
        .rtfd,
        NSPasteboard.PasteboardType("com.apple.flat-rtfd"),
        NSPasteboard.PasteboardType("com.microsoft.excel.biff12"),
        NSPasteboard.PasteboardType("com.microsoft.ObjectLink"),
        NSPasteboard.PasteboardType("com.apple.iWork.TSPNativeData"),
    ]

    private static let knownImageExtensions: Set<String> = [
        "png", "jpg", "jpeg", "webp", "heic", "heif",
        "tif", "tiff", "gif", "bmp", "avif", "jp2", "jxl",
    ]

    @MainActor
    public static func extractImages(
        from pasteboard: NSPasteboard = .general,
        maxImages: Int = maxImagesPerPaste
    ) -> ClipboardImagePasteResult {
        let cap = max(1, min(maxImagesPerPaste, maxImages))

        // 1. Highest priority: local file URLs (Finder Cmd+C / Photos / WeChat file copies).
        let fileURLs = readLocalFileURLs(from: pasteboard)
        if !fileURLs.isEmpty {
            let imageURLs = fileURLs.filter { isImageFileURL($0) }
            guard !imageURLs.isEmpty else {
                // Non-image files (e.g., .txt/.pdf/folders) often carry a Finder icon TIFF on the pasteboard;
                // never mistake a file icon for a pasted photo.
                return .noImage
            }

            var extracted: [ClipboardPastedImage] = []
            var lastError: String?
            for url in imageURLs.prefix(cap) {
                switch encodeImageFileURL(url) {
                case .success(let img):
                    extracted.append(img)
                case .failure(let err):
                    lastError = err.localizedDescription
                }
            }
            if !extracted.isEmpty {
                return .images(extracted)
            }
            return .failed(lastError ?? "无法读取剪贴板中的图片文件，请尝试 PNG / JPEG / WebP / HEIC 格式。")
        }

        // 2. Direct image payloads (screenshots, browser "Copy Image", Preview/Photos/IM copies).
        let availableTypes = Set(pasteboard.types ?? [])
        let hasAnyDirectImage = directImagePasteboardTypes.contains { availableTypes.contains($0) }
        guard hasAnyDirectImage else {
            return .noImage
        }

        if shouldTreatAsRichTextCopy(pasteboard: pasteboard, availableTypes: availableTypes) {
            return .noImage
        }

        var extracted: [ClipboardPastedImage] = []
        var lastError: String?

        if let items = pasteboard.pasteboardItems, !items.isEmpty {
            for item in items {
                guard extracted.count < cap else { break }
                guard let rawData = firstImageData(in: item) else { continue }
                switch encodeImageData(rawData) {
                case .success(let img):
                    extracted.append(img)
                case .failure(let err):
                    lastError = err.localizedDescription
                }
            }
        }

        if extracted.isEmpty {
            for pType in directImagePasteboardTypes {
                if let rawData = pasteboard.data(forType: pType), !rawData.isEmpty {
                    switch encodeImageData(rawData) {
                    case .success(let img):
                        extracted.append(img)
                    case .failure(let err):
                        lastError = err.localizedDescription
                    }
                    break
                }
            }
        }

        if !extracted.isEmpty {
            return .images(extracted)
        }
        return .failed(lastError ?? "剪贴板图片解码失败，请重新复制后再粘贴。")
    }

    /// Detects whether a plain-text string looks like a standalone image filename or URL.
    public nonisolated static func isLikelyImageReferenceText(_ text: String) -> Bool {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty, !trimmed.contains("\n"), !trimmed.contains("\r") else {
            return false
        }
        let lower = trimmed.lowercased()
        if lower.hasPrefix("http://") || lower.hasPrefix("https://") || lower.hasPrefix("file://") {
            return true
        }
        let ext = (trimmed as NSString).pathExtension.lowercased()
        return !ext.isEmpty && knownImageExtensions.contains(ext)
    }

    public nonisolated static func isImageFileURL(_ url: URL) -> Bool {
        guard url.isFileURL else { return false }
        let values = try? url.resourceValues(forKeys: [.isDirectoryKey, .isRegularFileKey, .contentTypeKey])
        if values?.isDirectory == true {
            return false
        }
        guard FileManager.default.isReadableFile(atPath: url.path) else {
            return false
        }
        if let contentType = values?.contentType {
            if contentType == .icns {
                return false
            }
            if contentType.conforms(to: .image) {
                return true
            }
        }
        let ext = url.pathExtension.lowercased()
        if knownImageExtensions.contains(ext) {
            return true
        }
        if let utType = UTType(filenameExtension: ext), utType != .icns, utType.conforms(to: .image) {
            return true
        }
        return false
    }

    /// Encodes a local image file URL purely in memory into a backend-accepted format (`PNG`/`JPEG`/`WebP`, <= 6 MB).
    public nonisolated static func encodeImageFileURL(
        _ url: URL,
        maxLongEdge: Int = maxLongEdge,
        maxDecodedBytes: Int = maxDecodedBytes
    ) -> Result<ClipboardPastedImage, NSError> {
        guard isImageFileURL(url) else {
            return .failure(makeError("不支持的文件类型"))
        }

        // Fast path: directly forward small standard PNG/JPEG/WebP files without re-encoding,
        // provided they do not carry a non-upright EXIF orientation.
        if let fileSize = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize),
           fileSize > 0,
           fileSize <= maxDecodedBytes,
           let rawData = try? Data(contentsOf: url, options: .mappedIfSafe),
           let direct = tryDirectPassthrough(rawData, maxDecodedBytes: maxDecodedBytes)
        {
            return .success(direct)
        }

        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else {
            return .failure(makeError("无法解析图片文件"))
        }
        return encodeFromImageSource(source, maxLongEdge: maxLongEdge, maxDecodedBytes: maxDecodedBytes)
    }

    /// Encodes raw image bytes purely in memory into a backend-accepted format (`PNG`/`JPEG`/`WebP`, <= 6 MB).
    public nonisolated static func encodeImageData(
        _ rawData: Data,
        maxLongEdge: Int = maxLongEdge,
        maxDecodedBytes: Int = maxDecodedBytes
    ) -> Result<ClipboardPastedImage, NSError> {
        guard !rawData.isEmpty else {
            return .failure(makeError("剪贴板图片数据为空"))
        }
        if let direct = tryDirectPassthrough(rawData, maxDecodedBytes: maxDecodedBytes) {
            return .success(direct)
        }
        guard let source = CGImageSourceCreateWithData(rawData as CFData, nil) else {
            return .failure(makeError("剪贴板图片格式无法解码"))
        }
        return encodeFromImageSource(source, maxLongEdge: maxLongEdge, maxDecodedBytes: maxDecodedBytes)
    }

    /// Detects backend-supported magic bytes (`image/png`, `image/jpeg`, `image/webp`).
    public nonisolated static func detectSupportedMagicMime(_ data: Data) -> String? {
        guard data.count >= 12 else { return nil }
        let bytes = [UInt8](data.prefix(12))
        if bytes[0] == 0x89 && bytes[1] == 0x50 && bytes[2] == 0x4E && bytes[3] == 0x47
            && bytes[4] == 0x0D && bytes[5] == 0x0A && bytes[6] == 0x1A && bytes[7] == 0x0A
        {
            return "image/png"
        }
        if bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF {
            return "image/jpeg"
        }
        if bytes[0] == 0x52 && bytes[1] == 0x49 && bytes[2] == 0x46 && bytes[3] == 0x46
            && bytes[8] == 0x57 && bytes[9] == 0x45 && bytes[10] == 0x42 && bytes[11] == 0x50
        {
            return "image/webp"
        }
        return nil
    }

    // MARK: - Private Helpers

    public nonisolated static func resolveLocalFileURL(_ url: URL) -> URL? {
        guard url.isFileURL else { return nil }
        // Finder frequently places file-reference URLs (`file:///.file/id=...`) on NSPasteboard;
        // convert to a concrete file-path URL before inspecting path extension or reading bytes.
        let concrete = (url as NSURL).filePathURL ?? url
        return concrete.standardizedFileURL
    }

    @MainActor
    private static func readLocalFileURLs(from pasteboard: NSPasteboard) -> [URL] {
        var urls: [URL] = []
        var seenPaths = Set<String>()

        if let items = pasteboard.pasteboardItems {
            for item in items {
                if let urlString = item.string(forType: .fileURL),
                   let parsed = URL(string: urlString),
                   let resolved = resolveLocalFileURL(parsed)
                {
                    if seenPaths.insert(resolved.path).inserted {
                        urls.append(resolved)
                    }
                }
            }
        }

        if urls.isEmpty,
           let objects = pasteboard.readObjects(
               forClasses: [NSURL.self],
               options: [.urlReadingFileURLsOnly: true]
           ) as? [URL]
        {
            for url in objects {
                if let resolved = resolveLocalFileURL(url),
                   seenPaths.insert(resolved.path).inserted
                {
                    urls.append(resolved)
                }
            }
        }

        return urls
    }

    @MainActor
    private static func shouldTreatAsRichTextCopy(
        pasteboard: NSPasteboard,
        availableTypes: Set<NSPasteboard.PasteboardType>
    ) -> Bool {
        let plainText = pasteboard.string(forType: .string)?
            .trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        guard !plainText.isEmpty, !isLikelyImageReferenceText(plainText) else {
            return false
        }

        // Excel / Numbers / Word / RTF editors often bundle a preview TIFF alongside copied text/cells.
        if !availableTypes.isDisjoint(with: richDocumentTypes) {
            return true
        }

        let hasExplicitBitmap = !availableTypes.isDisjoint(with: explicitBitmapTypes)
        if !hasExplicitBitmap && availableTypes.contains(.tiff) {
            if availableTypes.contains(.html) {
                return true
            }
            // Plain multi-character non-URL text paired solely with a TIFF preview is usually rich text.
            if plainText.count > 0 {
                return true
            }
        }

        return false
    }

    @MainActor
    private static func firstImageData(in item: NSPasteboardItem) -> Data? {
        for pType in directImagePasteboardTypes {
            if let data = item.data(forType: pType), !data.isEmpty {
                return data
            }
        }
        return nil
    }

    private nonisolated static func tryDirectPassthrough(
        _ data: Data,
        maxDecodedBytes: Int
    ) -> ClipboardPastedImage? {
        guard data.count <= maxDecodedBytes,
              let mime = detectSupportedMagicMime(data),
              let source = CGImageSourceCreateWithData(data as CFData, nil),
              let props = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = (props[kCGImagePropertyPixelWidth] as? NSNumber)?.intValue,
              let height = (props[kCGImagePropertyPixelHeight] as? NSNumber)?.intValue,
              width > 0, height > 0
        else {
            return nil
        }

        let orientation = (props[kCGImagePropertyOrientation] as? NSNumber)?.intValue ?? 1
        // Re-encode when EXIF orientation needs rotation so portrait phone photos stay upright.
        guard orientation == 1 else {
            return nil
        }

        return ClipboardPastedImage(
            mimeType: mime,
            dataB64: data.base64EncodedString(),
            width: width,
            height: height
        )
    }

    private nonisolated static func encodeFromImageSource(
        _ source: CGImageSource,
        maxLongEdge: Int,
        maxDecodedBytes: Int
    ) -> Result<ClipboardPastedImage, NSError> {
        let clampedEdge = max(64, maxLongEdge)
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceShouldCacheImmediately: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: clampedEdge,
        ]

        let cgImage: CGImage
        if let thumb = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) {
            cgImage = thumb
        } else if let full = CGImageSourceCreateImageAtIndex(source, 0, nil) {
            cgImage = full
        } else {
            return .failure(makeError("无法解码剪贴板图片"))
        }

        return encodeCGImage(cgImage, maxLongEdge: clampedEdge, maxDecodedBytes: maxDecodedBytes)
    }

    private nonisolated static func encodeCGImage(
        _ cgImage: CGImage,
        maxLongEdge: Int,
        maxDecodedBytes: Int
    ) -> Result<ClipboardPastedImage, NSError> {
        // Preserve alpha as PNG when image has transparency and fits comfortably in budget.
        let alphaInfo = cgImage.alphaInfo
        let hasAlpha = alphaInfo == .first || alphaInfo == .last
            || alphaInfo == .premultipliedFirst || alphaInfo == .premultipliedLast
        if hasAlpha {
            let bitmapRep = NSBitmapImageRep(cgImage: cgImage)
            let pngCap = min(maxDecodedBytes, directPNGMaxBytes)
            if let pngData = bitmapRep.representation(using: .png, properties: [:]),
               !pngData.isEmpty,
               pngData.count <= pngCap
            {
                return .success(ClipboardPastedImage(
                    mimeType: "image/png",
                    dataB64: pngData.base64EncodedString(),
                    width: cgImage.width,
                    height: cgImage.height
                ))
            }
        }

        if let jpeg = RegionCaptureGeometry.encodeJPEGInMemory(
            cgImage,
            maxLongEdge: maxLongEdge,
            compressionFactor: jpegCompressionFactor,
            maxDecodedBytes: maxDecodedBytes
        ) {
            return .success(ClipboardPastedImage(
                mimeType: "image/jpeg",
                dataB64: jpeg.data.base64EncodedString(),
                width: jpeg.width,
                height: jpeg.height
            ))
        }

        // Secondary fallback with smaller long edge if a dense image exceeded maxDecodedBytes.
        let fallbackEdge = min(maxLongEdge, 1440)
        if let jpeg = RegionCaptureGeometry.encodeJPEGInMemory(
            cgImage,
            maxLongEdge: fallbackEdge,
            compressionFactor: 0.72,
            maxDecodedBytes: maxDecodedBytes
        ) {
            return .success(ClipboardPastedImage(
                mimeType: "image/jpeg",
                dataB64: jpeg.data.base64EncodedString(),
                width: jpeg.width,
                height: jpeg.height
            ))
        }

        return .failure(makeError("单张图片压缩后仍超过 6MB，无法暂存"))
    }

    private nonisolated static func makeError(_ message: String) -> NSError {
        NSError(
            domain: "MeguminDesktopPet.ClipboardImageExtractor",
            code: 1,
            userInfo: [NSLocalizedDescriptionKey: message]
        )
    }
}
