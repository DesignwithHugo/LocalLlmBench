import Foundation

/// data/health.json, written by bench.py every few minutes.
public struct Health: Codable, Equatable {
    public var ts: String?
    public var pid: Int?
    public var status: String?
    public var state: String?
    public var detail: String?
    public var since: String?
    public var last_result: String?
    public var free_gb: Double?

    public init(ts: String? = nil, pid: Int? = nil, status: String? = nil, state: String? = nil, detail: String? = nil,
                since: String? = nil, last_result: String? = nil, free_gb: Double? = nil) {
        self.ts = ts; self.pid = pid; self.status = status; self.state = state; self.detail = detail
        self.since = since; self.last_result = last_result; self.free_gb = free_gb
    }
}

/// One change made from the app, by the person, with a button. It is applied at once, backed up first, logged under
/// Activity, and (except for models, which go to the Trash) can be undone. Nothing outside this Mac can create one.
public struct Change: Equatable, Identifiable {
    public var id: String
    public var title: String
    public var actions: [ChangeAction]

    public init(id: String, title: String, actions: [ChangeAction]) {
        self.id = id; self.title = title; self.actions = actions
    }

    /// A fresh id from the time and a short name, e.g. "20261220-101500-remove-model".
    public static func newID(_ name: String, now: Date = Date()) -> String {
        let f = DateFormatter(); f.dateFormat = "yyyyMMdd-HHmmss"; f.locale = Locale(identifier: "en_US_POSIX")
        let slug = name.lowercased().map { $0.isLetter || $0.isNumber ? $0 : "-" }
        return f.string(from: now) + "-" + String(String(slug).split(separator: "-").joined(separator: "-").prefix(40))
    }
}

public enum ActionKind: String, Codable {
    /// Set one key in a JSON object file (config.json, data/*.json) to `value`.
    case jsonSet = "json_set"
    /// Append `value` to a JSON array file (data/download_queue.json, data/invalidate.json, ...).
    case jsonAppend = "json_append"
    /// Back up a model folder under ~/.lmstudio/models, then move it to the Trash.
    case trashModel = "trash_model"
}

public struct ChangeAction: Codable, Equatable {
    public var kind: ActionKind
    public var path: String
    public var key: String?
    public var value: JSONValue?
    public var bytes: Int64?

    public init(kind: ActionKind, path: String, key: String? = nil, value: JSONValue? = nil, bytes: Int64? = nil) {
        self.kind = kind; self.path = path; self.key = key; self.value = value; self.bytes = bytes
    }

    /// Plain-language line shown before the person confirms.
    public var summary: String {
        switch kind {
        case .jsonSet: return "Set \(key ?? "?") in \(path) to \(value?.compact ?? "null")"
        case .jsonAppend: return "Add an entry to \(path): \(value?.compact ?? "null")"
        case .trashModel:
            let gb = bytes.map { String(format: " (%.1f GB)", Double($0) / 1e9) } ?? ""
            return "Back up model \(path)\(gb) to the backup folder, then move it to the Trash"
        }
    }
}

/// What the app did, one line per file it touched. Kept in data/app_activity.jsonl.
public struct ActivityEntry: Codable, Equatable, Identifiable {
    public var id: String { ts + path + action }
    public var ts: String
    public var change: String?
    public var title: String?
    public var action: String
    public var path: String
    public var result: String
    public var backup: String?

    enum CodingKeys: String, CodingKey { case ts, change = "proposal", title, action, path, result, backup }

    public init(ts: String, change: String?, title: String? = nil, action: String, path: String, result: String, backup: String? = nil) {
        self.ts = ts; self.change = change; self.title = title; self.action = action; self.path = path
        self.result = result; self.backup = backup
    }
}

/// A model folder in LM Studio's models folder (publisher/repo).
public struct InstalledModel: Equatable, Identifiable {
    public var id: String { path }
    public var path: String
    public var bytes: Int64
    public var modified: Date?
    /// File names inside the folder (lowercased), so protect keywords can match a quant or file name too.
    public var files: [String]
    public init(path: String, bytes: Int64, modified: Date? = nil, files: [String] = []) {
        self.path = path; self.bytes = bytes; self.modified = modified; self.files = files
    }
    public var gb: Double { Double(bytes) / 1e9 }

    static func squash(_ s: String) -> String { String(s.lowercased().filter { $0.isLetter || $0.isNumber }) }

    /// Protected the way the bench sees it (lsclient.is_protected): a keyword anywhere in the path or a file name.
    public func isProtected(by keywords: [String]) -> Bool {
        let t = ([path] + files).joined(separator: " ").lowercased()
        return keywords.contains { !$0.isEmpty && t.contains($0.lowercased()) }
    }

    /// True when a bench model key ("publisher/qwen4-35b-a3b", "x@s-mtp") names this folder or a file in it,
    /// ignoring case, punctuation and format words (GGUF, MLX, 4bit).
    public func matches(key: String) -> Bool {
        let base = key.split(separator: "@").first.map(String.init) ?? key
        let k = Self.squash(base.split(separator: "/").last.map(String.init) ?? base)
        guard k.count >= 4 else { return false }
        return ([path.split(separator: "/").last.map(String.init) ?? path] + files).contains { Self.squash($0).contains(k) }
    }
}

/// One entry of data/download_queue.json (waiting) or data/download_queue_done.json (handled by the bench).
public struct QueuedDownload: Codable, Equatable, Identifiable {
    public var id: String { model + (quantization ?? "") + (added ?? "") + (ts ?? "") }
    public var model: String
    public var quantization: String?
    public var why: String?
    public var added: String?
    public var size_gb: Double?
    /// The bench treats a model + quantization + round as one download; a new round downloads it again.
    public var round: Int?
    /// Set by the bench once it sent the entry to LM Studio.
    public var ok: Bool?
    public var ts: String?
    public init(model: String, quantization: String? = nil, why: String? = nil, added: String? = nil, ok: Bool? = nil, ts: String? = nil) {
        self.model = model; self.quantization = quantization; self.why = why; self.added = added; self.ok = ok; self.ts = ts
    }
}

/// Minimal JSON value so a change can carry any setting.
public enum JSONValue: Codable, Equatable {
    case string(String), number(Double), bool(Bool), object([String: JSONValue]), array([JSONValue]), null

    public init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        if c.decodeNil() { self = .null }
        else if let b = try? c.decode(Bool.self) { self = .bool(b) }
        else if let n = try? c.decode(Double.self) { self = .number(n) }
        else if let s = try? c.decode(String.self) { self = .string(s) }
        else if let a = try? c.decode([JSONValue].self) { self = .array(a) }
        else { self = .object(try c.decode([String: JSONValue].self)) }
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        switch self {
        case .string(let s): try c.encode(s)
        case .number(let n): try c.encode(n)
        case .bool(let b): try c.encode(b)
        case .object(let o): try c.encode(o)
        case .array(let a): try c.encode(a)
        case .null: try c.encodeNil()
        }
    }

    public var any: Any {
        switch self {
        case .string(let s): return s
        case .number(let n): return n == n.rounded() && abs(n) < 1e15 ? Int(n) as Any : n
        case .bool(let b): return b
        case .object(let o): return o.mapValues { $0.any }
        case .array(let a): return a.map { $0.any }
        case .null: return NSNull()
        }
    }

    /// Parse what the person typed: JSON if it is JSON, otherwise plain text.
    public static func parse(_ text: String) -> JSONValue {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if let d = t.data(using: .utf8), let v = try? JSONDecoder().decode(JSONValue.self, from: d) { return v }
        return .string(t)
    }

    /// Full JSON text, for editing.
    public var text: String {
        guard let d = try? JSONEncoder().encode(self), let s = String(data: d, encoding: .utf8) else { return "" }
        return s
    }

    public var compact: String {
        guard JSONSerialization.isValidJSONObject([any]),
              let d = try? JSONSerialization.data(withJSONObject: [any], options: [.sortedKeys, .fragmentsAllowed]),
              var s = String(data: d, encoding: .utf8) else { return "?" }
        s.removeFirst(); s.removeLast()
        return s.count > 160 ? String(s.prefix(157)) + "..." : s
    }
}

/// Where a download may come from: a Hugging Face link (https://huggingface.co/<publisher>/<repo>...) or an LM Studio
/// id ("publisher/repo" or one word). The bench checks the same rule (bench.py model_source_ok) before it asks LM Studio.
public enum ModelSource {
    static let hf = "https://huggingface.co/"

    static func idPart(_ s: Substring) -> Bool {
        guard let f = s.first, f.isASCII, f.isLetter || f.isNumber, s.count <= 96 else { return false }
        return s.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber || "._-".contains($0)) }
    }

    public static func isAllowed(_ model: String, quantization: String? = nil) -> Bool {
        let m = model.trimmingCharacters(in: .whitespacesAndNewlines)
        if let q = quantization, !q.isEmpty {
            guard let f = q.first, f.isASCII, f.isLetter || f.isNumber, q.count <= 40,
                  q.allSatisfy({ $0.isASCII && ($0.isLetter || $0.isNumber || "._-".contains($0)) }) else { return false }
        }
        if m.isEmpty || m.contains(where: { $0.isWhitespace }) || m.contains("..") { return false }
        if m.hasPrefix(hf) {
            var rest = Substring(m.dropFirst(hf.count))
            if let i = rest.firstIndex(where: { $0 == "?" || $0 == "#" }) { rest = rest[..<i] }
            let parts = rest.split(separator: "/", omittingEmptySubsequences: true)
            return parts.count >= 2 && idPart(parts[0]) && idPart(parts[1])
        }
        let parts = m.split(separator: "/", omittingEmptySubsequences: false)
        return (1...2).contains(parts.count) && parts.allSatisfy(idPart)
    }
}
