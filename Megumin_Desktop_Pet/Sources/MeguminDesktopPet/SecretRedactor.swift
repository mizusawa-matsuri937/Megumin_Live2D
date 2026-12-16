import Foundation

public enum SecretRedactor: Sendable {
    public static let placeholder = "[REDACTED_SECRET]"

    private struct Rule: Sendable {
        let regex: NSRegularExpression
        let template: String
    }

    private static func compile(_ pattern: String, options: NSRegularExpression.Options = []) -> NSRegularExpression {
        do {
            return try NSRegularExpression(pattern: pattern, options: options)
        } catch {
            preconditionFailure("Invalid SecretRedactor regex: \(pattern) (\(error))")
        }
    }

    private static let rules: [Rule] = [
        // PEM private key blocks
        Rule(
            regex: compile(#"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"#),
            template: placeholder
        ),
        // Named provider API key assignments (preserve key prefix)
        Rule(
            regex: compile(#"\b((?:(?:DEEPSEEK|GEMINI|GOOGLE|OPENAI|LLM|ANTHROPIC)_API_KEY|AWS_SECRET_ACCESS(?:_KEY)?)\s*[:=]\s*)(?:['"](?!\[REDACTED_SECRET\])[A-Za-z0-9._\-+/=]{8,}['"]|(?!\[REDACTED_SECRET\])[A-Za-z0-9._\-+/=]{8,})"#),
            template: "$1\(placeholder)"
        ),
        // Generic secret/password/token key-value assignments (case-insensitive, preserve key prefix)
        Rule(
            regex: compile(#"\b((?:password|passwd|secret|api_key|access_token|auth_token|private_key)\s*[:=]\s*)(?:['"](?!\[REDACTED_SECRET\])[^\s'"]{6,}['"]|(?!\[REDACTED_SECRET\])[^\s'",;}{]{6,})"#, options: [.caseInsensitive]),
            template: "$1\(placeholder)"
        ),
        // Bearer authorization header value
        Rule(
            regex: compile(#"\bBearer\s+(?!\[REDACTED_SECRET\])[A-Za-z0-9._\-~+/=]{12,}"#, options: [.caseInsensitive]),
            template: placeholder
        ),
        // Prefixed provider tokens
        Rule(
            regex: compile(#"(?<![A-Za-z0-9_])sk-[A-Za-z0-9._-]{12,}"#),
            template: placeholder
        ),
        Rule(
            regex: compile(#"(?<![A-Za-z0-9_])AIza[0-9A-Za-z\-_]{20,}"#),
            template: placeholder
        ),
        Rule(
            regex: compile(#"(?<![A-Za-z0-9_])ghp_[A-Za-z0-9]{20,}"#),
            template: placeholder
        ),
        Rule(
            regex: compile(#"(?<![A-Za-z0-9_])github_pat_[A-Za-z0-9_]{20,}"#),
            template: placeholder
        ),
        Rule(
            regex: compile(#"(?<![A-Za-z0-9_])xox[baprs]-[A-Za-z0-9-]{10,}"#),
            template: placeholder
        ),
    ]

    private static let tokenScanRegex = compile(#"[^\s'"<>()\[\]{},;]+"#)
    private static let uuidRegex = compile(#"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"#)
    private static let identifierRegex = compile(#"^[A-Za-z_][A-Za-z0-9_.-]*$"#)

    public static func redact(_ input: String) -> String {
        guard !input.isEmpty else { return input }
        var output = input
        for rule in rules {
            let range = NSRange(output.startIndex..., in: output)
            output = rule.regex.stringByReplacingMatches(in: output, options: [], range: range, withTemplate: rule.template)
        }
        return redactHighEntropyTokens(output)
    }

    public static func containsSecret(_ input: String) -> Bool {
        guard !input.isEmpty else { return false }
        return redact(input) != input
    }

    private static func redactHighEntropyTokens(_ text: String) -> String {
        let fullRange = NSRange(text.startIndex..., in: text)
        let matches = tokenScanRegex.matches(in: text, options: [], range: fullRange)
        guard !matches.isEmpty else { return text }

        var result = ""
        result.reserveCapacity(text.utf8.count)
        var cursor = text.startIndex

        for match in matches {
            guard let range = Range(match.range, in: text) else { continue }
            result.append(contentsOf: text[cursor..<range.lowerBound])
            let rawToken = String(text[range])
            result.append(contentsOf: inspectToken(rawToken))
            cursor = range.upperBound
        }
        result.append(contentsOf: text[cursor..<text.endIndex])
        return result
    }

    private static func inspectToken(_ token: String) -> String {
        if token.contains("REDACTED_SECRET") || token.contains("://") {
            return token
        }
        if token.hasPrefix("/") || token.hasPrefix("./") || token.hasPrefix("../") || token.hasPrefix("~/") {
            return token
        }

        // Handle `custom_key=<high-entropy-value>`
        if let eqIdx = token.firstIndex(of: "=") {
            let lhs = String(token[..<eqIdx])
            let rhsStart = token.index(after: eqIdx)
            let rhs = String(token[rhsStart...])
            if !lhs.isEmpty && !rhs.isEmpty && matchesFull(identifierRegex, lhs) && isHighEntropySecret(rhs) {
                return "\(lhs)=\(placeholder)"
            }
        }

        if isHighEntropySecret(token) {
            return placeholder
        }
        return token
    }

    private static func isHighEntropySecret(_ candidate: String) -> Bool {
        let trimmed = candidate.trimmingCharacters(in: CharacterSet(charactersIn: ".:!?"))
        let count = trimmed.count
        guard count >= 24 else { return false }
        if matchesFull(uuidRegex, trimmed) {
            return false
        }

        var allHex = true
        var allBase64Like = true
        var upper = 0
        var lower = 0
        var digit = 0
        var underscore = 0
        var slash = 0
        var plus = 0
        var otherSymbol = 0

        for scalar in trimmed.unicodeScalars {
            let v = scalar.value
            if v >= 48 && v <= 57 { // 0-9
                digit += 1
            } else if v >= 65 && v <= 90 { // A-Z
                upper += 1
                if v > 70 { allHex = false }
            } else if v >= 97 && v <= 122 { // a-z
                lower += 1
                if v > 102 { allHex = false }
            } else if v == 43 { // +
                plus += 1
                allHex = false
            } else if v == 47 { // /
                slash += 1
                allHex = false
            } else if v == 95 { // _
                underscore += 1
                allHex = false
            } else if v == 45 || v == 61 { // - or =
                otherSymbol += 1
                allHex = false
            } else {
                allHex = false
                allBase64Like = false
                break
            }
        }

        guard allBase64Like else { return false }

        if allHex {
            guard count >= 32, digit > 0, (upper + lower) > 0 else { return false }
            return shannonEntropy(trimmed) >= 3.4
        }

        // Avoid redacting relative file paths like `Sources/MeguminDesktopPet/ScreenPerceptionEngine`.
        let hasPadding = trimmed.hasSuffix("=")
        if slash > 0 && plus == 0 && !hasPadding {
            return false
        }

        if underscore > 0 {
            guard upper >= 2 && lower >= 2 && digit >= 3 else { return false }
            return shannonEntropy(trimmed) >= 3.8
        }

        let symbolClasses = (plus + slash + otherSymbol) > 0 ? 1 : 0
        let alphaClasses = (upper > 0 ? 1 : 0) + (lower > 0 ? 1 : 0) + (digit > 0 ? 1 : 0)
        if plus > 0 || hasPadding {
            guard (alphaClasses + symbolClasses) >= 3 else { return false }
            return shannonEntropy(trimmed) >= 3.8
        }

        guard upper >= 1 && lower >= 1 && digit >= 2 else { return false }
        return shannonEntropy(trimmed) >= 3.8
    }

    private static func matchesFull(_ regex: NSRegularExpression, _ value: String) -> Bool {
        let range = NSRange(value.startIndex..., in: value)
        return regex.firstMatch(in: value, options: [], range: range) != nil
    }

    private static func shannonEntropy(_ value: String) -> Double {
        let bytes = Array(value.utf8)
        guard !bytes.isEmpty else { return 0 }
        var counts: [UInt8: Int] = [:]
        counts.reserveCapacity(64)
        for b in bytes {
            counts[b, default: 0] += 1
        }
        let total = Double(bytes.count)
        var entropy = 0.0
        for c in counts.values {
            let p = Double(c) / total
            entropy -= p * log2(p)
        }
        return entropy
    }
}
