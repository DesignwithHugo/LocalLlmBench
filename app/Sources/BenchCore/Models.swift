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

/// One change Claude (or anyone) proposes. It lives in the repo under proposals/<id>.json, and the app applies
/// it only after the person presses Approve. Every action names exactly which file it touches.
public struct Proposal: Codable, Equatable, Identifiable {
    public var id: String
    public var title: String
    public var why: String
    public var created: String?
    public var actions: [ProposalAction]

    public init(id: String, title: String, why: String, created: String? = nil, actions: [ProposalAction]) {
        self.id = id; self.title = title; self.why = why; self.created = created; self.actions = actions
    }
}

public enum ActionKind: String, Codable {
    /// Replace a bench file with a version downloaded from `url`, checked against `sha256`.
    case replaceFile = "replace_file"
    /// Set one key in a JSON object file (config.json, data/*.json) to `value`.
    case jsonSet = "json_set"
    /// Append `value` to a JSON array file (data/invalidate.json, data/fetch_queue.json, ...).
    case jsonAppend = "json_append"
    /// Move a model file or folder under ~/.lmstudio/models to the Trash.
    case trashModel = "trash_model"
}

public struct ProposalAction: Codable, Equatable {
    public var kind: ActionKind
    public var path: String
    public var url: String?
    public var sha256: String?
    public var key: String?
    public var value: JSONValue?
    public var bytes: Int64?
    public var note: String?

    public init(kind: ActionKind, path: String, url: String? = nil, sha256: String? = nil, key: String? = nil,
                value: JSONValue? = nil, bytes: Int64? = nil, note: String? = nil) {
        self.kind = kind; self.path = path; self.url = url; self.sha256 = sha256; self.key = key
        self.value = value; self.bytes = bytes; self.note = note
    }

    /// Plain-language line shown in the app before approval.
    public var summary: String {
        switch kind {
        case .replaceFile: return "Replace \(path) with the checked version" + (sha256.map { " (\($0.prefix(8)))" } ?? "")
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
    public var proposal: String?
    public var action: String
    public var path: String
    public var result: String
    public var backup: String?

    public init(ts: String, proposal: String?, action: String, path: String, result: String, backup: String? = nil) {
        self.ts = ts; self.proposal = proposal; self.action = action; self.path = path; self.result = result; self.backup = backup
    }
}

/// Minimal JSON value so proposals can carry any setting.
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

    public var compact: String {
        guard JSONSerialization.isValidJSONObject([any]),
              let d = try? JSONSerialization.data(withJSONObject: [any], options: [.sortedKeys, .fragmentsAllowed]),
              var s = String(data: d, encoding: .utf8) else { return "?" }
        s.removeFirst(); s.removeLast()
        return s.count > 160 ? String(s.prefix(157)) + "..." : s
    }
}
