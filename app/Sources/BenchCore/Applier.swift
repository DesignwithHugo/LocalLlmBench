import Foundation
#if canImport(CryptoKit)
import CryptoKit
#endif

public enum ApplyError: LocalizedError, Equatable {
    case outsideFolder(String), hashMismatch(String), missingField(String), notObject(String), notArray(String),
         download(String), alreadyHandled(String), noBackupFolder, backupIncomplete(String)
    public var errorDescription: String? {
        switch self {
        case .outsideFolder(let p): return "\(p) is outside the allowed folder, so it was left alone."
        case .hashMismatch(let p): return "The download for \(p) didn't match its checksum, so nothing was changed."
        case .missingField(let f): return "The proposal is missing \(f)."
        case .notObject(let p): return "\(p) isn't a JSON object."
        case .notArray(let p): return "\(p) isn't a JSON list."
        case .download(let m): return "Download failed: \(m)"
        case .alreadyHandled(let id): return "\(id) was already handled."
        case .noBackupFolder: return "Models are backed up before removal. Choose a model backup folder in Settings first."
        case .backupIncomplete(let p): return "The backup copy of \(p) didn't match the original, so the model was kept."
        }
    }
}

/// Applies an approved proposal. Every action first checks its path, then backs up what it changes, then writes one
/// activity line. If any check fails before writing, nothing in the proposal is changed.
public struct Applier {
    public let folder: BenchFolder
    public var fetch: (URL) throws -> Data
    public var now: () -> Date
    /// Where models are copied before they go to the Trash (Hugo's rule: back up every model first).
    public var modelBackup: URL?

    public init(folder: BenchFolder, modelBackup: URL? = nil, fetch: @escaping (URL) throws -> Data = Applier.download,
                now: @escaping () -> Date = Date.init) {
        self.folder = folder; self.modelBackup = modelBackup; self.fetch = fetch; self.now = now
    }

    /// Total bytes of a file, or of every file in a folder.
    public static func size(_ u: URL) -> Int64 {
        let fm = FileManager.default
        var isDir: ObjCBool = false
        guard fm.fileExists(atPath: u.path, isDirectory: &isDir) else { return -1 }
        if !isDir.boolValue { return (try? fm.attributesOfItem(atPath: u.path)[.size] as? Int64) ?? 0 }
        var total: Int64 = 0
        let e = fm.enumerator(at: u, includingPropertiesForKeys: [.fileSizeKey, .isRegularFileKey])
        while let f = e?.nextObject() as? URL {
            if let v = try? f.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey]), v.isRegularFile == true {
                total += Int64(v.fileSize ?? 0)
            }
        }
        return total
    }

    /// Where a model goes in the shared library: one folder per model, named after its repo folder, without the
    /// publisher ("lmstudio-community/Qwen4-GGUF/x.gguf" -> "Qwen4-GGUF/x.gguf"), the same layout the other Macs use.
    public static func backupName(_ rel: String) -> String {
        let parts = rel.split(separator: "/").map(String.init)
        return parts.count > 1 ? parts.dropFirst().joined(separator: "/") : rel
    }

    /// Copy a model into the backup folder under the same relative path, and check the copy is whole.
    func backupModel(_ u: URL, rel: String) throws -> URL {
        guard let b = modelBackup else { throw ApplyError.noBackupFolder }
        let dest = b.appendingPathComponent(Self.backupName(rel))
        let fm = FileManager.default
        try fm.createDirectory(at: dest.deletingLastPathComponent(), withIntermediateDirectories: true)
        if fm.fileExists(atPath: dest.path), Self.size(dest) == Self.size(u) { return dest }
        if fm.fileExists(atPath: dest.path) { try fm.removeItem(at: dest) }
        try fm.copyItem(at: u, to: dest)
        guard Self.size(dest) == Self.size(u) else { throw ApplyError.backupIncomplete(rel) }
        return dest
    }

    public static func download(_ url: URL) throws -> Data {
        var out: Result<Data, Error> = .failure(ApplyError.download("no answer"))
        let sem = DispatchSemaphore(value: 0)
        URLSession.shared.dataTask(with: url) { d, r, e in
            if let e = e { out = .failure(ApplyError.download(e.localizedDescription)) }
            else if let h = r as? HTTPURLResponse, h.statusCode != 200 { out = .failure(ApplyError.download("HTTP \(h.statusCode)")) }
            else { out = .success(d ?? Data()) }
            sem.signal()
        }.resume()
        sem.wait()
        return try out.get()
    }

    public static func sha256(_ d: Data) -> String {
        #if canImport(CryptoKit)
        return SHA256.hash(data: d).map { String(format: "%02x", $0) }.joined()
        #else
        return ""
        #endif
    }

    /// Resolve a path inside `base`, refusing anything that escapes it (.., symlinks, absolute paths).
    public static func inside(_ base: URL, _ rel: String) throws -> URL {
        if rel.isEmpty || rel.hasPrefix("/") || rel.split(separator: "/").contains("..") { throw ApplyError.outsideFolder(rel) }
        let b = base.standardizedFileURL.resolvingSymlinksInPath().path
        let u = base.appendingPathComponent(rel).standardizedFileURL.resolvingSymlinksInPath()
        guard u.path.hasPrefix(b + "/") else { throw ApplyError.outsideFolder(rel) }
        return u
    }

    private var stamp: String {
        let f = ISO8601DateFormatter(); f.formatOptions = [.withInternetDateTime]
        return f.string(from: now())
    }

    private func log(_ e: ActivityEntry) {
        let fm = FileManager.default
        try? fm.createDirectory(at: folder.data, withIntermediateDirectories: true)
        guard let d = try? JSONEncoder().encode(e) else { return }
        if let h = try? FileHandle(forWritingTo: folder.activityLog) {
            _ = try? h.seekToEnd(); try? h.write(contentsOf: d + Data("\n".utf8)); try? h.close()
        } else {
            try? (d + Data("\n".utf8)).write(to: folder.activityLog)
        }
    }

    private func backup(_ url: URL, id: String) throws -> String? {
        let fm = FileManager.default
        guard fm.fileExists(atPath: url.path) else { return nil }
        let dir = folder.backups.appendingPathComponent(id)
        try fm.createDirectory(at: dir, withIntermediateDirectories: true)
        let rel = url.path.replacingOccurrences(of: folder.root.standardizedFileURL.resolvingSymlinksInPath().path + "/", with: "")
        let dest = dir.appendingPathComponent(rel.replacingOccurrences(of: "/", with: "__"))
        if fm.fileExists(atPath: dest.path) { try fm.removeItem(at: dest) }
        try fm.copyItem(at: url, to: dest)
        return dest.path.replacingOccurrences(of: folder.root.standardizedFileURL.resolvingSymlinksInPath().path + "/", with: "")
    }

    private func writeAtomic(_ d: Data, to url: URL) throws {
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try d.write(to: url, options: .atomic)
    }

    private func readJSON(_ url: URL) -> Any? {
        guard let d = try? Data(contentsOf: url) else { return nil }
        return try? JSONSerialization.jsonObject(with: d, options: [.fragmentsAllowed])
    }

    private func jsonData(_ o: Any) throws -> Data {
        try JSONSerialization.data(withJSONObject: o, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
    }

    /// Everything is fetched and checked first; only then are files written.
    public func apply(_ p: Proposal) throws {
        if folder.applied()[p.id] != nil { throw ApplyError.alreadyHandled(p.id) }
        var plan: [(ProposalAction, URL, Data?)] = []
        for a in p.actions {
            switch a.kind {
            case .replaceFile:
                let u = try Self.inside(folder.root, a.path)
                guard let s = a.url, let url = URL(string: s), url.scheme == "https" else { throw ApplyError.missingField("an https url") }
                guard let want = a.sha256 else { throw ApplyError.missingField("sha256") }
                let d = try fetch(url)
                guard Self.sha256(d) == want.lowercased() else { throw ApplyError.hashMismatch(a.path) }
                plan.append((a, u, d))
            case .jsonSet:
                let u = try Self.inside(folder.root, a.path)
                guard let k = a.key, !k.isEmpty, a.value != nil else { throw ApplyError.missingField("key and value") }
                var o = (readJSON(u) as? [String: Any]) ?? [:]
                if FileManager.default.fileExists(atPath: u.path), readJSON(u) as? [String: Any] == nil { throw ApplyError.notObject(a.path) }
                o[k] = a.value!.any
                plan.append((a, u, try jsonData(o)))
            case .jsonAppend:
                let u = try Self.inside(folder.root, a.path)
                guard let v = a.value else { throw ApplyError.missingField("value") }
                if FileManager.default.fileExists(atPath: u.path), readJSON(u) as? [Any] == nil { throw ApplyError.notArray(a.path) }
                var arr = (readJSON(u) as? [Any]) ?? []
                arr.append(v.any)
                plan.append((a, u, try jsonData(arr)))
            case .trashModel:
                let u = try Self.inside(folder.modelsRoot, a.path)
                guard let b = modelBackup, FileManager.default.fileExists(atPath: b.path) else { throw ApplyError.noBackupFolder }
                plan.append((a, u, nil))
            }
        }
        for (a, u, d) in plan {
            switch a.kind {
            case .trashModel:
                var result = "backed up, then moved to Trash"
                var copy: String?
                if FileManager.default.fileExists(atPath: u.path) {
                    do {
                        copy = try backupModel(u, rel: a.path).path
                        try FileManager.default.trashItem(at: u, resultingItemURL: nil)
                    } catch { result = "kept: \(error.localizedDescription)" }
                } else { result = "already gone" }
                log(ActivityEntry(ts: stamp, proposal: p.id, action: a.kind.rawValue, path: "~/.lmstudio/models/" + a.path,
                                  result: result, backup: copy))
            default:
                let b = try backup(u, id: p.id)
                try writeAtomic(d!, to: u)
                log(ActivityEntry(ts: stamp, proposal: p.id, action: a.kind.rawValue, path: a.path, result: "written", backup: b))
            }
        }
        try mark(p.id, "approved")
    }

    public func decline(_ p: Proposal) throws {
        try mark(p.id, "declined")
        log(ActivityEntry(ts: stamp, proposal: p.id, action: "decline", path: "-", result: "nothing changed"))
    }

    private func mark(_ id: String, _ status: String) throws {
        var a = folder.applied()
        a[id] = ["status": status, "ts": stamp]
        try writeAtomic(try JSONEncoder().encode(a), to: folder.appliedFile)
    }
}

extension Applier {
    /// Put back every file the proposal replaced, from its backups. Models moved to the Trash stay there; the
    /// activity log says so, and they can be put back from the Trash in Finder.
    public func undo(_ id: String) throws -> [String] {
        let entries = folder.activity().filter { $0.proposal == id && $0.backup != nil && $0.action != ActionKind.trashModel.rawValue }
        var restored: [String] = []
        for e in entries.reversed() where !restored.contains(e.path) {
            let src = try Self.inside(folder.root, e.backup!)
            let dst = try Self.inside(folder.root, e.path)
            let d = try Data(contentsOf: src)
            try d.write(to: dst, options: .atomic)
            restored.append(e.path)
            let f = ISO8601DateFormatter()
            let line = ActivityEntry(ts: f.string(from: now()), proposal: id, action: "undo", path: e.path, result: "restored from backup")
            if let data = try? JSONEncoder().encode(line), let h = try? FileHandle(forWritingTo: folder.activityLog) {
                _ = try? h.seekToEnd(); try? h.write(contentsOf: data + Data("\n".utf8)); try? h.close()
            }
        }
        var a = folder.applied()
        a[id] = ["status": "undone", "ts": ISO8601DateFormatter().string(from: now())]
        try JSONEncoder().encode(a).write(to: folder.appliedFile, options: .atomic)
        return restored
    }
}
