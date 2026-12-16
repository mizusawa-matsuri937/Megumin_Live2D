import Foundation

// MARK: - Habit Digest Wire Payload

private struct HabitHintFlushPayload: Encodable, Sendable {
    let clientId: String
    let items: [HabitHintItem]

    enum CodingKeys: String, CodingKey {
        case clientId = "client_id"
        case items
    }
}

private struct HabitHintFlushResponse: Decodable, Sendable {
    let ok: Bool?
}

// MARK: - HabitDigestAggregator Actor

/// Aggregates only sanitized macro habit bucket counters across sessions.
/// Never stores screenshots, raw OCR text, URLs, file paths, or raw window titles.
public actor HabitDigestAggregator {
    public struct BucketStats: Equatable, Sendable {
        public var distinctSessionStarts: [Date]
        public var totalActiveSeconds: TimeInterval
        public var lastReportedAt: Date?
        public var label: String
        public var description: String

        public var distinctSessions: Int {
            distinctSessionStarts.count
        }

        public init(
            distinctSessionStarts: [Date] = [],
            totalActiveSeconds: TimeInterval = 0,
            lastReportedAt: Date? = nil,
            label: String,
            description: String
        ) {
            self.distinctSessionStarts = distinctSessionStarts
            self.totalActiveSeconds = totalActiveSeconds
            self.lastReportedAt = lastReportedAt
            self.label = label
            self.description = description
        }
    }

    public static let sessionGapSeconds: TimeInterval = 14_400     // 4h
    public static let minDistinctSessions = 3
    public static let minTotalActiveSeconds: TimeInterval = 2_700  // 45 min
    public static let reportCooldownSeconds: TimeInterval = 21_600 // 6h
    public static let maxStoredSessionStarts = 64
    public static let maxDisplayLabelChars = 32
    public static let maxValueTextChars = 80
    public static let minConfidence = 0.50
    public static let maxConfidence = 0.95
    public static let maxItemsPerFlush = 20
    public static let lateNightStartMinuteOfDay = 30               // 00:30
    public static let lateNightEndMinuteOfDay = 5 * 60             // 05:00

    public static let allowedLanguages: [String] = [
        "swift",
        "python",
        "typescript",
        "javascript",
        "rust",
        "go",
        "cpp",
        "java",
        "kotlin",
    ]

    private static let languageDisplayNames: [String: String] = [
        "swift": "Swift",
        "python": "Python",
        "typescript": "TypeScript",
        "javascript": "JavaScript",
        "rust": "Rust",
        "go": "Go",
        "cpp": "C++",
        "java": "Java",
        "kotlin": "Kotlin",
    ]

    private static let creativeToolAllowlist: [(needle: String, slug: String, displayName: String)] = [
        ("clipstudiopaint", "clip_studio", "Clip Studio Paint"),
        ("clip studio", "clip_studio", "Clip Studio Paint"),
        ("photoshop", "photoshop", "Photoshop"),
        ("illustrator", "illustrator", "Illustrator"),
        ("aftereffects", "after_effects", "After Effects"),
        ("procreate", "procreate", "Procreate"),
        ("blender", "blender", "Blender"),
        ("figma", "figma", "Figma"),
        ("sketch", "sketch", "Sketch"),
        ("pixelmator", "pixelmator", "Pixelmator"),
        ("affinity", "affinity", "Affinity"),
        ("krita", "krita", "Krita"),
        ("aseprite", "aseprite", "Aseprite"),
        ("live2d", "live2d", "Live2D Cubism"),
        ("cubism", "live2d", "Live2D Cubism"),
        ("spine", "spine", "Spine"),
        ("zbrush", "zbrush", "ZBrush"),
        ("canva", "canva", "Canva"),
        ("excalidraw", "excalidraw", "Excalidraw"),
        ("medibang", "medibang", "MediBang"),
        ("photopea", "photopea", "Photopea"),
    ]

    private static let languageWordRegex: NSRegularExpression = {
        let pattern = #"\b("# + allowedLanguages.joined(separator: "|") + #")\b"#
        do {
            return try NSRegularExpression(pattern: pattern, options: [.caseInsensitive])
        } catch {
            preconditionFailure("Invalid HabitDigestAggregator language regex: \(error)")
        }
    }()

    public let config: PetRuntimeConfig
    private let httpClient: any PetHTTPClientProtocol
    private var buckets: [String: BucketStats] = [:]

    public init(
        config: PetRuntimeConfig,
        httpClient: any PetHTTPClientProtocol = URLSessionPetHTTPClient()
    ) {
        self.config = config
        self.httpClient = httpClient
    }

    public var bucketCount: Int {
        buckets.count
    }

    public func stats(for topicSlug: String) -> BucketStats? {
        buckets[topicSlug]
    }

    public func allBuckets() -> [String: BucketStats] {
        buckets
    }

    // MARK: - Static Sanitization & Validation Helpers

    /// Validates strict ASCII topic slug matching `^[a-z0-9_]{2,40}$` (no trailing newline).
    public static func isValidTopicSlug(_ slug: String) -> Bool {
        let scalars = slug.unicodeScalars
        guard scalars.count >= 2 && scalars.count <= 40 else { return false }
        return scalars.allSatisfy { scalar in
            let v = scalar.value
            return (v >= 97 && v <= 122) // a-z
                || (v >= 48 && v <= 57)  // 0-9
                || v == 95               // _
        }
    }

    /// Produces a safe ASCII slug (`^[a-z0-9_]{2,40}$`) or `nil` if input looks sensitive/empty.
    public static func sanitizeTopicSlug(_ raw: String, prefix: String = "") -> String? {
        guard !raw.isEmpty else { return nil }
        if containsUnsafeLiteral(raw) {
            return nil
        }
        let core = asciiUnderscoreCore(from: raw)
        guard !core.isEmpty else { return nil }
        let combined = prefix.isEmpty ? core : "\(prefix)\(core)"
        let truncated = String(combined.prefix(40)).trimmingCharacters(in: CharacterSet(charactersIn: "_"))
        guard truncated.count > prefix.count, isValidTopicSlug(truncated) else {
            return nil
        }
        return truncated
    }

    /// Detects whole-word programming language tokens from the strict allowlist.
    public static func detectAllowedLanguages(in text: String) -> [String] {
        guard !text.isEmpty else { return [] }
        let safeText = SecretRedactor.redact(text)
        let range = NSRange(safeText.startIndex..., in: safeText)
        let matches = languageWordRegex.matches(in: safeText, options: [], range: range)
        guard !matches.isEmpty else { return [] }

        var matched = Set<String>()
        for match in matches {
            guard let swiftRange = Range(match.range, in: safeText) else { continue }
            matched.insert(safeText[swiftRange].lowercased())
        }
        return allowedLanguages.filter { matched.contains($0) }
    }

    /// Strips line breaks, applies `SecretRedactor`, collapses spaces, and caps length.
    public static func sanitizeSingleLineText(_ raw: String, maxChars: Int) -> String {
        guard maxChars > 0, !raw.isEmpty else { return "" }
        let redacted = SecretRedactor.redact(raw)
        var flattened = ""
        flattened.reserveCapacity(redacted.utf8.count)
        var lastWasSpace = true
        for scalar in redacted.unicodeScalars {
            let isWhitespaceOrBreak = CharacterSet.whitespacesAndNewlines.contains(scalar)
                || scalar.value == 0x0085
                || scalar.value == 0x2028
                || scalar.value == 0x2029
            if isWhitespaceOrBreak {
                if !lastWasSpace {
                    flattened.append(" ")
                    lastWasSpace = true
                }
            } else {
                flattened.unicodeScalars.append(scalar)
                lastWasSpace = false
            }
        }
        let trimmed = flattened.trimmingCharacters(in: .whitespaces)
        return String(trimmed.prefix(maxChars)).trimmingCharacters(in: .whitespaces)
    }

    private static func containsUnsafeLiteral(_ raw: String) -> Bool {
        let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty { return true }
        if trimmed.contains("://") || trimmed.contains("/") || trimmed.contains("\\") || trimmed.contains("@") {
            return true
        }
        if trimmed.contains("\n") || trimmed.contains("\r") {
            return true
        }
        if trimmed.contains("REDACTED_SECRET") || SecretRedactor.containsSecret(trimmed) {
            return true
        }
        return false
    }

    private static func asciiUnderscoreCore(from raw: String) -> String {
        var result = ""
        result.reserveCapacity(min(raw.utf8.count, 40))
        var lastWasUnderscore = true
        for scalar in raw.unicodeScalars {
            let v = scalar.value
            if v >= 65 && v <= 90 { // A-Z -> a-z
                if let lower = UnicodeScalar(v + 32) {
                    result.unicodeScalars.append(lower)
                    lastWasUnderscore = false
                }
            } else if (v >= 97 && v <= 122) || (v >= 48 && v <= 57) {
                result.unicodeScalars.append(scalar)
                lastWasUnderscore = false
            } else if v == 32 || v == 45 || v == 95 || v == 46 { // space, -, _, .
                if !lastWasUnderscore {
                    result.append("_")
                    lastWasUnderscore = true
                }
            }
        }
        return result.trimmingCharacters(in: CharacterSet(charactersIn: "_"))
    }

    private static func safeReadableName(fromSlugCore core: String) -> String {
        core
            .split(separator: "_")
            .map { part in
                let s = String(part)
                guard let first = s.first else { return "" }
                return first.uppercased() + s.dropFirst()
            }
            .joined(separator: " ")
    }

    private static func detectCreativeTool(app: FrontmostAppInfo) -> (slug: String, displayName: String)? {
        let bid = app.bundleId.lowercased()
        let name = app.appName.lowercased()
        for entry in creativeToolAllowlist {
            if bid.contains(entry.needle) || name.contains(entry.needle) {
                return ("creative_\(entry.slug)", entry.displayName)
            }
        }
        // Check window title for browser-hosted allowlisted creative tools (e.g. Figma)
        let title = app.windowTitle.lowercased()
        for entry in creativeToolAllowlist {
            if title.contains(entry.needle) {
                return ("creative_\(entry.slug)", entry.displayName)
            }
        }
        if let slug = sanitizeTopicSlug(app.appName, prefix: "creative_") {
            let core = String(slug.dropFirst("creative_".count))
            if core.count >= 2 {
                return (slug, safeReadableName(fromSlugCore: core))
            }
        }
        return nil
    }

    private static func detectGameBucket(app: FrontmostAppInfo) -> (slug: String, displayName: String)? {
        if let slug = sanitizeTopicSlug(app.appName, prefix: "game_") {
            let core = String(slug.dropFirst("game_".count))
            if core.count >= 2 {
                return (slug, safeReadableName(fromSlugCore: core))
            }
        }
        // Fallback to last bundle identifier component for non-ASCII game names
        if !containsUnsafeLiteral(app.bundleId),
           let lastComponent = app.bundleId.split(separator: ".").last.map(String.init),
           let slug = sanitizeTopicSlug(lastComponent, prefix: "game_")
        {
            let core = String(slug.dropFirst("game_".count))
            if core.count >= 2 {
                return (slug, safeReadableName(fromSlugCore: core))
            }
        }
        return nil
    }

    // MARK: - Observation Recording

    public func recordObservation(
        app: FrontmostAppInfo,
        ocrSampleForAllowlist: String,
        durationSeconds: TimeInterval,
        at now: Date,
        localHourMinute: (Int, Int)
    ) {
        let clampedDuration = max(0.0, durationSeconds)
        let category: ScreenAppCategory
        let trimmedCat = app.category.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        if !trimmedCat.isEmpty, let parsed = ScreenAppCategory(rawValue: trimmedCat) {
            category = parsed
        } else {
            category = AppCategoryClassifier.classify(
                bundleId: app.bundleId,
                appName: app.appName,
                windowTitle: app.windowTitle
            )
        }

        switch category {
        case .ide, .terminal:
            let detectedLanguages = Self.detectAllowedLanguages(
                in: "\(app.windowTitle)\n\(ocrSampleForAllowlist)"
            )
            if !detectedLanguages.isEmpty {
                for lang in detectedLanguages {
                    let display = Self.languageDisplayNames[lang] ?? lang
                    incrementBucket(
                        slug: "tech_stack_\(lang)",
                        label: "常用开发语言",
                        description: "近期持续使用 \(display) 进行开发与调试",
                        durationSeconds: clampedDuration,
                        at: now
                    )
                }
            } else {
                let bid = app.bundleId.lowercased()
                let name = app.appName.lowercased()
                if bid.hasPrefix("com.apple.dt.xcode") || name.contains("xcode") {
                    incrementBucket(
                        slug: "dev_xcode",
                        label: "常用开发工具",
                        description: "近期频繁使用 Xcode 进行 macOS 或 Apple 平台开发",
                        durationSeconds: clampedDuration,
                        at: now
                    )
                } else if bid.hasPrefix("com.microsoft.vscode") || name.contains("visual studio code") || name.contains("vs code") {
                    incrementBucket(
                        slug: "dev_vscode",
                        label: "常用开发工具",
                        description: "近期频繁使用 VS Code 进行日常代码开发",
                        durationSeconds: clampedDuration,
                        at: now
                    )
                }
            }

        case .drawing:
            if let tool = Self.detectCreativeTool(app: app) {
                incrementBucket(
                    slug: tool.slug,
                    label: "常用创作工具",
                    description: "近期持续使用 \(tool.displayName) 进行绘画与视觉创作",
                    durationSeconds: clampedDuration,
                    at: now
                )
            }

        case .game:
            if let game = Self.detectGameBucket(app: app) {
                incrementBucket(
                    slug: game.slug,
                    label: "常玩游戏",
                    description: "近期多次游玩 \(game.displayName)",
                    durationSeconds: clampedDuration,
                    at: now
                )
            }

        default:
            break
        }

        let minuteOfDay = localHourMinute.0 * 60 + localHourMinute.1
        if minuteOfDay >= Self.lateNightStartMinuteOfDay && minuteOfDay <= Self.lateNightEndMinuteOfDay {
            incrementBucket(
                slug: "schedule_late_night",
                label: "作息习惯",
                description: "近期在深夜 00:30 至 05:00 时段常有电脑活跃记录",
                durationSeconds: clampedDuration,
                at: now
            )
        }
    }

    private func incrementBucket(
        slug: String,
        label: String,
        description: String,
        durationSeconds: TimeInterval,
        at now: Date
    ) {
        guard Self.isValidTopicSlug(slug) else { return }
        let safeLabel = Self.sanitizeSingleLineText(label, maxChars: Self.maxDisplayLabelChars)
        let safeDescription = Self.sanitizeSingleLineText(description, maxChars: Self.maxValueTextChars)
        guard !safeLabel.isEmpty, !safeDescription.isEmpty else { return }

        var entry = buckets[slug] ?? BucketStats(label: safeLabel, description: safeDescription)
        entry.label = safeLabel
        entry.description = safeDescription

        if let lastSession = entry.distinctSessionStarts.last {
            if now.timeIntervalSince(lastSession) >= Self.sessionGapSeconds {
                entry.distinctSessionStarts.append(now)
            }
        } else {
            entry.distinctSessionStarts.append(now)
        }
        if entry.distinctSessionStarts.count > Self.maxStoredSessionStarts {
            entry.distinctSessionStarts.removeFirst(
                entry.distinctSessionStarts.count - Self.maxStoredSessionStarts
            )
        }

        entry.totalActiveSeconds += durationSeconds
        buckets[slug] = entry
    }

    // MARK: - Pending Hints & Flush

    public func pendingHabitHints(now: Date) -> [HabitHintItem] {
        var result: [HabitHintItem] = []
        for slug in buckets.keys.sorted() {
            guard let stats = buckets[slug] else { continue }
            let isStable = stats.distinctSessions >= Self.minDistinctSessions
                || stats.totalActiveSeconds >= Self.minTotalActiveSeconds
            guard isStable else { continue }

            if let lastReported = stats.lastReportedAt,
               now.timeIntervalSince(lastReported) < Self.reportCooldownSeconds
            {
                continue
            }

            guard Self.isValidTopicSlug(slug) else { continue }
            let label = Self.sanitizeSingleLineText(stats.label, maxChars: Self.maxDisplayLabelChars)
            let value = Self.sanitizeSingleLineText(stats.description, maxChars: Self.maxValueTextChars)
            guard !label.isEmpty, !value.isEmpty else { continue }
            guard !SecretRedactor.containsSecret(slug),
                  !SecretRedactor.containsSecret(label),
                  !SecretRedactor.containsSecret(value)
            else {
                continue
            }

            let sessionBoost = min(0.20, Double(stats.distinctSessions) * 0.05)
            let durationBoost = min(0.15, (stats.totalActiveSeconds / 3600.0) * 0.08)
            let rawConfidence = 0.62 + sessionBoost + durationBoost
            let clamped = min(Self.maxConfidence, max(Self.minConfidence, rawConfidence))
            let rounded = (clamped * 100.0).rounded() / 100.0

            result.append(
                HabitHintItem(
                    topicSlug: slug,
                    displayLabel: label,
                    valueText: value,
                    confidence: rounded
                )
            )
        }
        return result
    }

    public func flushIfReady(now: Date) async -> [HabitHintItem] {
        let ready = pendingHabitHints(now: now)
        guard !ready.isEmpty else { return [] }

        let endpoint = config.studioURL(path: "/api/memory/habit_hint")
        var flushed: [HabitHintItem] = []
        var offset = 0

        while offset < ready.count {
            let end = min(offset + Self.maxItemsPerFlush, ready.count)
            let chunk = Array(ready[offset..<end])
            offset = end

            let payload = HabitHintFlushPayload(clientId: config.webClientId, items: chunk)
            guard let (status, data) = try? await httpClient.postJSON(url: endpoint, body: payload),
                  status == 200
            else {
                continue
            }
            if let decoded = try? JSONDecoder().decode(HabitHintFlushResponse.self, from: data),
               decoded.ok == false
            {
                continue
            }

            for item in chunk {
                buckets[item.topicSlug]?.lastReportedAt = now
            }
            flushed.append(contentsOf: chunk)
        }

        return flushed
    }
}
