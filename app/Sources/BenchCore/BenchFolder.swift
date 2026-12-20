import Foundation

/// The bench folder on this Mac (default ~/LocalLlmBench): config.json and data/. The bench code itself ships inside
/// the app, so updating the app is the only way the code changes.
public struct BenchFolder {
    public let root: URL
    private let models: URL?
    public init(root: URL, models: URL? = nil) { self.root = root; self.models = models }

    public static var defaultRoot: URL {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("LocalLlmBench")
    }

    public var data: URL { root.appendingPathComponent("data") }
    public var config: URL { root.appendingPathComponent("config.json") }
    public var modelsRoot: URL {
        models ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".lmstudio/models")
    }
    public var activityLog: URL { data.appendingPathComponent("app_activity.jsonl") }
    public var appliedFile: URL { data.appendingPathComponent("app_applied.json") }
    public var backups: URL { data.appendingPathComponent("app_backups") }

    /// A bench folder has its results or at least a config.
    public var isValid: Bool {
        let fm = FileManager.default
        return fm.fileExists(atPath: config.path) || fm.fileExists(atPath: data.appendingPathComponent("results.jsonl").path)
    }

    public func health() -> Health? {
        guard let d = try? Data(contentsOf: data.appendingPathComponent("health.json")) else { return nil }
        return try? JSONDecoder().decode(Health.self, from: d)
    }

    /// Last `lines` lines of data/run.log, read from the end so a large log stays cheap.
    public func logTail(lines: Int = 200) -> [String] {
        Self.tail(url: data.appendingPathComponent("run.log"), lines: lines)
    }

    public static func tail(url: URL, lines: Int, chunk: Int = 256 * 1024) -> [String] {
        guard let h = try? FileHandle(forReadingFrom: url) else { return [] }
        defer { try? h.close() }
        let size = (try? h.seekToEnd()) ?? 0
        let start = size > UInt64(chunk) ? size - UInt64(chunk) : 0
        try? h.seek(toOffset: start)
        let d = (try? h.readToEnd()) ?? Data()
        var all = String(decoding: d, as: UTF8.self).split(separator: "\n", omittingEmptySubsequences: true).map(String.init)
        if start > 0, !all.isEmpty { all.removeFirst() }  // first line is probably cut
        return Array(all.suffix(lines))
    }

    public func activity() -> [ActivityEntry] {
        Self.tail(url: activityLog, lines: 500).compactMap { try? JSONDecoder().decode(ActivityEntry.self, from: Data($0.utf8)) }
    }

    /// Change id -> status ("applied", "undone") with the time.
    public func applied() -> [String: [String: String]] {
        guard let d = try? Data(contentsOf: appliedFile),
              let o = try? JSONDecoder().decode([String: [String: String]].self, from: d) else { return [:] }
        return o
    }

    func readJSON(_ u: URL) -> Any? {
        guard let d = try? Data(contentsOf: u) else { return nil }
        return try? JSONSerialization.jsonObject(with: d)
    }

    /// config.json "priority": model keywords tested first, in order.
    public func priority() -> [String] {
        ((readJSON(config) as? [String: Any])?["priority"] as? [Any])?.compactMap { $0 as? String } ?? []
    }

    /// Every setting in config.json, sorted by name.
    public func settings() -> [(key: String, value: JSONValue)] {
        guard let d = try? Data(contentsOf: config), let o = try? JSONDecoder().decode([String: JSONValue].self, from: d) else { return [] }
        return o.keys.sorted().map { ($0, o[$0]!) }
    }

    /// config.json "protect_models": models the bench and this app never remove.
    public func protectedModels() -> [String] {
        ((readJSON(config) as? [String: Any])?["protect_models"] as? [Any])?.compactMap { $0 as? String } ?? []
    }

    func downloads(_ name: String) -> [QueuedDownload] {
        guard let d = try? Data(contentsOf: data.appendingPathComponent(name)) else { return [] }
        return (try? JSONDecoder().decode([Lenient<QueuedDownload>].self, from: d))?.compactMap { $0.value } ?? []
    }

    /// Downloads waiting in data/download_queue.json that the bench hasn't sent to LM Studio yet.
    public func waitingDownloads() -> [QueuedDownload] {
        let done = downloads("download_queue_done.json")
        return downloads("download_queue.json").filter { q in
            let tries = done.filter { $0.model == q.model && $0.quantization == q.quantization && ($0.round ?? 1) == (q.round ?? 1) }
            return !(tries.contains { $0.ok == true } || tries.count >= 3)
        }
    }

    /// The round for a new download of this model: one past any earlier round, so a removed model can come back.
    public func nextRound(model: String, quantization: String?) -> Int {
        let q = quantization?.isEmpty == true ? nil : quantization
        let all = downloads("download_queue.json") + downloads("download_queue_done.json")
        let rounds = all.filter { $0.model == model && $0.quantization == q }.map { $0.round ?? 1 }
        return (rounds.max() ?? 0) + 1
    }

    /// The latest downloads the bench sent to LM Studio, newest first.
    public func recentDownloads(_ n: Int = 12) -> [QueuedDownload] {
        Array(downloads("download_queue_done.json").reversed().prefix(n))
    }

    /// Model folders (publisher/repo) in LM Studio's models folder, largest first.
    public func installedModels() -> [InstalledModel] {
        let fm = FileManager.default
        var out: [InstalledModel] = []
        let pubs = ((try? fm.contentsOfDirectory(atPath: modelsRoot.path)) ?? []).filter { !$0.hasPrefix(".") }
        for p in pubs {
            let pu = modelsRoot.appendingPathComponent(p)
            for r in ((try? fm.contentsOfDirectory(atPath: pu.path)) ?? []).filter({ !$0.hasPrefix(".") }) {
                let u = pu.appendingPathComponent(r)
                var isDir: ObjCBool = false
                guard fm.fileExists(atPath: u.path, isDirectory: &isDir), isDir.boolValue else { continue }
                let size = Applier.size(u)
                guard size > 0 else { continue }
                let mod = (try? u.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
                let files = ((try? fm.subpathsOfDirectory(atPath: u.path)) ?? []).map { $0.lowercased() }
                out.append(InstalledModel(path: "\(p)/\(r)", bytes: size, modified: mod, files: files))
            }
        }
        return out.sorted { $0.bytes > $1.bytes }
    }

    /// Google Drive for desktop folders on this Mac, the info@ account first.
    public static func driveCandidates() -> [URL] {
        let cs = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/CloudStorage")
        let names = (try? FileManager.default.contentsOfDirectory(atPath: cs.path)) ?? []
        return names.filter { $0.hasPrefix("GoogleDrive-") }
            .sorted { ($0.contains("GoogleDrive-info@") ? 0 : 1, $0) < ($1.contains("GoogleDrive-info@") ? 0 : 1, $1) }
            .map { cs.appendingPathComponent($0).appendingPathComponent("My Drive/04 Assets/AI models backup") }
    }

    public func freeGB() -> Double? {
        guard let v = try? root.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]),
              let b = v.volumeAvailableCapacityForImportantUsage else { return nil }
        return Double(b) / 1e9
    }
}

/// Decodes a list entry, or nil when one entry has an unexpected shape, so one odd line doesn't hide the rest.
struct Lenient<T: Decodable>: Decodable {
    let value: T?
    init(from decoder: Decoder) throws { value = try? T(from: decoder) }
}
