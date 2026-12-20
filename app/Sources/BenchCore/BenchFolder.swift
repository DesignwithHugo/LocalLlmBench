import Foundation

/// The LocalLlmBench folder on this Mac: the bench code, config.json and data/.
public struct BenchFolder {
    public let root: URL
    private let models: URL?
    public init(root: URL, models: URL? = nil) { self.root = root; self.models = models }

    public static var defaultRoot: URL {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("LocalLlmBench")
    }

    public var data: URL { root.appendingPathComponent("data") }
    public var modelsRoot: URL {
        models ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent(".lmstudio/models")
    }
    public var activityLog: URL { data.appendingPathComponent("app_activity.jsonl") }
    public var appliedFile: URL { data.appendingPathComponent("app_applied.json") }
    public var backups: URL { data.appendingPathComponent("app_backups") }

    public var isValid: Bool { FileManager.default.fileExists(atPath: root.appendingPathComponent("bench.py").path) }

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

    /// Proposal id -> "approved" / "declined", with the time.
    public func applied() -> [String: [String: String]] {
        guard let d = try? Data(contentsOf: appliedFile),
              let o = try? JSONDecoder().decode([String: [String: String]].self, from: d) else { return [:] }
        return o
    }

    /// Google Drive for desktop folders on this Mac, the info@ account first.
    public static func driveCandidates() -> [URL] {
        let cs = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/CloudStorage")
        let names = (try? FileManager.default.contentsOfDirectory(atPath: cs.path)) ?? []
        return names.filter { $0.hasPrefix("GoogleDrive-") }
            .sorted { ($0.contains("GoogleDrive-info@") ? 0 : 1, $0) < ($1.contains("GoogleDrive-info@") ? 0 : 1, $1) }
            .map { cs.appendingPathComponent($0).appendingPathComponent("My Drive/LocalLlmBench model backups") }
    }

    public func freeGB() -> Double? {
        guard let v = try? root.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]),
              let b = v.volumeAvailableCapacityForImportantUsage else { return nil }
        return Double(b) / 1e9
    }
}
