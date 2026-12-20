import Foundation

public enum ApplyError: LocalizedError, Equatable {
    case outsideFolder(String), missingField(String), notObject(String), notArray(String),
         alreadyHandled(String), noBackupFolder, backupIncomplete(String), noPython, modelInUse(String),
         modelKept(String), newerChange(String)
    public var errorDescription: String? {
        switch self {
        case .outsideFolder(let p): return "\(p) is outside the allowed folder, so it was left alone."
        case .missingField(let f): return "The change is missing \(f)."
        case .notObject(let p): return "\(p) isn't a JSON object."
        case .notArray(let p): return "\(p) isn't a JSON list."
        case .alreadyHandled(let id): return "\(id) was already handled."
        case .noBackupFolder: return "Models are backed up before removal. Choose a model backup folder in Settings first."
        case .backupIncomplete(let p): return "The backup copy of \(p) didn't match the original, so the model was kept."
        case .modelInUse(let p): return "The bench is testing \(p) right now, so it was kept. Stop the bench or wait for it to move on."
        case .modelKept(let m): return "The model was kept: \(m)"
        case .newerChange(let p): return "A later change also edited \(p). Undo that one first."
        case .noPython: return "Python 3 wasn't found. Install it from python.org, then start the bench again."
        }
    }
}

/// Applies a change the person made in the app. Every action first checks its path, then backs up what it changes,
/// then writes one activity line. If any check fails before writing, nothing in the change is applied.
public struct Applier {
    public let folder: BenchFolder
    public var now: () -> Date
    /// Where models are copied before they go to the Trash (the owner's rule: back up every model first).
    public var modelBackup: URL?

    public init(folder: BenchFolder, modelBackup: URL? = nil, now: @escaping () -> Date = Date.init) {
        self.folder = folder; self.modelBackup = modelBackup; self.now = now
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

    /// Everything is checked first; only then are files written.
    public func apply(_ p: Change) throws {
        if folder.applied()[p.id] != nil { throw ApplyError.alreadyHandled(p.id) }
        var plan: [(ChangeAction, URL, Data?)] = []
        for a in p.actions {
            switch a.kind {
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
                if let k = BenchProcess.currentModelKey(folder) {
                    let files = ((try? FileManager.default.subpathsOfDirectory(atPath: u.path)) ?? []).map { $0.lowercased() }
                    if InstalledModel(path: a.path, bytes: 0, files: files).matches(key: k) { throw ApplyError.modelInUse(a.path) }
                }
                guard let b = modelBackup, FileManager.default.fileExists(atPath: b.path) else { throw ApplyError.noBackupFolder }
                plan.append((a, u, nil))
            }
        }
        var kept: [String] = []
        for (a, u, d) in plan {
            switch a.kind {
            case .trashModel:
                var result = "backed up, then moved to Trash"
                var copy: String?
                if FileManager.default.fileExists(atPath: u.path) {
                    do {
                        copy = try backupModel(u, rel: a.path).path
                        try FileManager.default.trashItem(at: u, resultingItemURL: nil)
                    } catch { result = "kept: \(error.localizedDescription)"; kept.append(error.localizedDescription) }
                } else { result = "already gone" }
                log(ActivityEntry(ts: stamp, change: p.id, title: p.title, action: a.kind.rawValue,
                                  path: "~/.lmstudio/models/" + a.path, result: result, backup: copy))
            default:
                let b = try backup(u, id: p.id)
                try writeAtomic(d!, to: u)
                log(ActivityEntry(ts: stamp, change: p.id, title: p.title, action: a.kind.rawValue, path: a.path,
                                  result: "written", backup: b))
            }
        }
        // A model that couldn't be backed up stays, and the change stays open so it can be tried again.
        if !kept.isEmpty { throw ApplyError.modelKept(kept.joined(separator: "; ")) }
        try mark(p.id, "applied")
    }

    private func mark(_ id: String, _ status: String) throws {
        var a = folder.applied()
        a[id] = ["status": status, "ts": stamp]
        try writeAtomic(try JSONEncoder().encode(a), to: folder.appliedFile)
    }
}

extension Applier {
    /// Put back every file the change wrote, from its backups; a file the change created is moved to the Trash.
    /// Models moved to the Trash stay there (the activity log says so) and can be put back from the Trash in Finder.
    /// Whether undo(id) would be allowed now (no later change to the same files).
    public func canUndo(_ id: String) -> Bool {
        let state = folder.applied()
        guard state[id]?["status"] == "applied" else { return false }
        let json = [ActionKind.jsonSet.rawValue, ActionKind.jsonAppend.rawValue]
        let mine = folder.activity().filter { $0.change == id && json.contains($0.action) }
        guard !mine.isEmpty else { return false }
        return Set(mine.map(\.path)).allSatisfy { path in
            folder.activity().last { $0.path == path && json.contains($0.action) && state[$0.change ?? ""]?["status"] == "applied" }?.change == id
        }
    }

    public func undo(_ id: String) throws -> [String] {
        let entries = folder.activity().filter {
            $0.change == id && ($0.action == ActionKind.jsonSet.rawValue || $0.action == ActionKind.jsonAppend.rawValue)
        }
        let state = folder.applied()
        for path in Set(entries.map(\.path)) {
            // the newest change to this file that is still in effect must be this one, or Undo would wipe the later one
            let newest = folder.activity().last {
                $0.path == path && ($0.action == ActionKind.jsonSet.rawValue || $0.action == ActionKind.jsonAppend.rawValue)
                    && state[$0.change ?? ""]?["status"] == "applied"
            }
            if let n = newest, n.change != id { throw ApplyError.newerChange(path) }
        }
        var restored: [String] = []
        let f = ISO8601DateFormatter()
        for e in entries.reversed() where !restored.contains(e.path) {
            let dst = try Self.inside(folder.root, e.path)
            var result = "restored from backup"
            if let b = e.backup {
                let d = try Data(contentsOf: try Self.inside(folder.root, b))
                try d.write(to: dst, options: .atomic)
            } else {
                try? FileManager.default.trashItem(at: dst, resultingItemURL: nil)
                result = "removed (the change had created it)"
            }
            restored.append(e.path)
            log(ActivityEntry(ts: f.string(from: now()), change: id, title: e.title, action: "undo", path: e.path, result: result))
        }
        var a = folder.applied()
        a[id] = ["status": "undone", "ts": f.string(from: now())]
        try JSONEncoder().encode(a).write(to: folder.appliedFile, options: .atomic)
        return restored
    }
}
