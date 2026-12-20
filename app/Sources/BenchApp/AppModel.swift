import Foundation
import SwiftUI
import BenchCore

enum Page: String, CaseIterable, Identifiable {
    case overview = "Overview", models = "Models", queue = "Queue", activity = "Activity", log = "Bench log", settings = "Settings"
    var id: String { rawValue }
    var icon: String {
        switch self {
        case .overview: return "gauge.with.dots.needle.33percent"
        case .models: return "shippingbox"
        case .queue: return "list.number"
        case .activity: return "clock.arrow.circlepath"
        case .log: return "text.alignleft"
        case .settings: return "gearshape"
        }
    }
}

@MainActor
final class AppModel: ObservableObject {
    @AppStorage("benchFolder") var folderPath: String = BenchFolder.defaultRoot.path
    @AppStorage("modelBackupFolder") var backupPath: String = BenchFolder.driveCandidates().first?.path ?? ""
    @Published var page: Page = .overview
    @Published var health: Health?
    @Published var log: [String] = []
    @Published var activity: [ActivityEntry] = []
    @Published var applied: [String: [String: String]] = [:]
    @Published var models: [InstalledModel] = []
    @Published var waiting: [QueuedDownload] = []
    @Published var recent: [QueuedDownload] = []
    @Published var priority: [String] = []
    @Published var protected: [String] = []
    @Published var settings: [(key: String, value: JSONValue)] = []
    @Published var running = false
    @Published var freeGB: Double?
    @Published var message: String?
    @Published var busy = false
    let demo: Bool

    private var timer: Timer?
    private var proc: BenchProcess
    private var modelsChecked = Date.distantPast

    var folder: BenchFolder { BenchFolder(root: URL(fileURLWithPath: folderPath)) }
    /// The chosen backup folder if it exists, else the shared Drive library once it has synced to this Mac.
    var effectiveBackup: URL? {
        if demo { return URL(fileURLWithPath: "/Users/you/Library/CloudStorage/GoogleDrive-info/My Drive/04 Assets/AI models backup") }
        let fm = FileManager.default
        if !backupPath.isEmpty, fm.fileExists(atPath: backupPath) { return URL(fileURLWithPath: backupPath) }
        return BenchFolder.driveCandidates().first { fm.fileExists(atPath: $0.path) }
    }
    var commandLine: String { proc.commandLine }
    var codeInApp: Bool { BenchProcess.bundledCode != nil }
    var appVersion: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "dev" }
    var codeCommit: String { Bundle.main.object(forInfoDictionaryKey: "LLBCodeCommit") as? String ?? "-" }

    init(demo: Bool = false) {
        self.demo = demo
        proc = BenchProcess(folder: BenchFolder(root: BenchFolder.defaultRoot))
        proc = BenchProcess(folder: folder)
        if demo { loadDemo(); return }
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.refresh() }
        }
    }

    func setFolder(_ url: URL) {
        folderPath = url.path
        proc = BenchProcess(folder: folder)
        refresh(models: true)
    }

    func refresh(models force: Bool = false) {
        guard !demo else { return }
        let f = folder
        health = f.health()
        log = f.logTail(lines: 300)
        activity = f.activity().reversed()
        applied = f.applied()
        waiting = f.waitingDownloads()
        recent = f.recentDownloads()
        priority = f.priority()
        protected = f.protectedModels()
        settings = f.settings()
        running = proc.isRunning
        freeGB = f.freeGB()
        // Sizing every model folder reads the disk, so it runs once a minute (or right after a change).
        if force || Date().timeIntervalSince(modelsChecked) > 60 {
            modelsChecked = Date()
            Task.detached { let m = f.installedModels(); await MainActor.run { self.models = m } }
        }
    }

    func start() {
        do { try proc.start(); message = "Bench started." } catch { message = error.localizedDescription }
        refresh()
    }

    func stop() { proc.stop(); message = "Asked the bench to stop. The test it was on runs again next time."; refresh() }

    /// Apply a change the person just confirmed; slow steps (model backups) run off the main thread.
    func apply(_ c: Change, done: String) {
        guard !demo else { return }
        let ap = Applier(folder: folder, modelBackup: effectiveBackup)
        busy = true
        message = c.actions.contains { $0.kind == .trashModel } ? "Backing up the model before removing it..." : nil
        Task {
            let err: String? = await Task.detached { () -> String? in
                do { try ap.apply(c); return nil } catch { return error.localizedDescription }
            }.value
            busy = false
            message = err ?? done
            refresh(models: true)
        }
    }

    func undo(_ id: String) {
        do {
            let r = try Applier(folder: folder).undo(id)
            message = r.isEmpty ? "Nothing to restore." : "Restored " + r.joined(separator: ", ") + "."
        } catch { message = error.localizedDescription }
        refresh()
    }

    func isProtected(_ m: InstalledModel) -> Bool { m.isProtected(by: protected) }

    /// True while the bench is working on this model (health.json names it and the bench process is alive).
    func inUse(_ m: InstalledModel) -> Bool {
        if demo { return health?.detail.map { m.matches(key: String($0.split(separator: ":")[0])) } ?? false }
        return BenchProcess.currentModelKey(folder).map { m.matches(key: $0) } ?? false
    }

    func canUndo(_ id: String) -> Bool { demo ? id.contains("test-order") : Applier(folder: folder).canUndo(id) }

    func remove(_ m: InstalledModel) {
        apply(Change(id: Change.newID("remove " + m.path), title: "Remove \(m.path)",
                     actions: [ChangeAction(kind: .trashModel, path: m.path, bytes: m.bytes)]),
              done: "Backed up \(m.path) and moved it to the Trash. Empty the Trash to free the space.")
    }

    func queueDownload(model: String, quantization: String) {
        let mdl = model.trimmingCharacters(in: .whitespacesAndNewlines)
        let q = quantization.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !mdl.isEmpty else { return }
        guard ModelSource.isAllowed(mdl, quantization: q) else {
            message = "Only a Hugging Face link (https://huggingface.co/...) or an LM Studio id like publisher/model can be downloaded."
            return
        }
        var v: [String: JSONValue] = ["model": .string(mdl), "why": .string("Added in the app"),
                                      "added": .string(ISO8601DateFormatter().string(from: Date()))]
        if !q.isEmpty { v["quantization"] = .string(q) }
        let round = folder.nextRound(model: mdl, quantization: q)
        if round > 1 { v["round"] = .number(Double(round)) }
        apply(Change(id: Change.newID("download " + mdl), title: "Download \(mdl)" + (q.isEmpty ? "" : " \(q)"),
                     actions: [ChangeAction(kind: .jsonAppend, path: "data/download_queue.json", value: .object(v))]),
              done: "Queued. The bench asks LM Studio to download it within 5 minutes, when there is disk room.")
    }

    func saveSetting(_ key: String, _ value: JSONValue) {
        apply(Change(id: Change.newID("setting " + key), title: "Change setting \(key)",
                     actions: [ChangeAction(kind: .jsonSet, path: "config.json", key: key, value: value)]),
              done: "Saved \(key). The bench uses it from the next model it starts. Undo is under Activity.")
    }

    func savePriority(_ list: [String]) {
        apply(Change(id: Change.newID("test order"), title: "Change the test order",
                     actions: [ChangeAction(kind: .jsonSet, path: "config.json", key: "priority",
                                            value: .array(list.map { .string($0) }))]),
              done: "Saved. The bench uses the new order from the next model it starts.")
    }

    // Sample data for screenshots; nothing on disk is read or written.
    private func loadDemo() {
        health = Health(ts: "2026-12-19T21:10:00", pid: 4242, status: "ok", state: "working",
                        detail: "unsloth/muse-glimmer-1.5-30b: d8k #2", since: "2026-12-19T20:49:00",
                        last_result: "2026-12-19T21:08:41", free_gb: 399)
        running = true
        freeGB = 399
        log = [
            "21:02:11  == unsloth/muse-glimmer-1.5-30b  (gguf, 18.6 GB, max ctx 131072) 41 tests left",
            "21:02:40    load_std #0", "21:03:05    calib #0", "21:03:31    short #1", "21:05:52    short #2",
            "21:08:12    d8k #1", "21:08:41    d8k #2",
        ]
        models = [
            InstalledModel(path: "unsloth/Qwen4-35B-A3B-GGUF", bytes: 60_400_000_000),
            InstalledModel(path: "unsloth/Muse-Glimmer-1.5-30B-GGUF", bytes: 18_600_000_000),
            InstalledModel(path: "lmstudio-community/gemma-4-12B-it-GGUF", bytes: 7_300_000_000),
            InstalledModel(path: "ornith-ai/Ornith-1.5-9B-GGUF", bytes: 5_600_000_000),
        ]
        protected = ["ornith-1.5-9b"]
        waiting = [QueuedDownload(model: "unsloth/Qwen4-35B-A3B-GGUF", quantization: "Q8_0", why: "Added in the app")]
        recent = [QueuedDownload(model: "unsloth/Qwen4-35B-A3B-GGUF", quantization: "Q4_K_M", ok: true, ts: "2026-12-20T09:12:00")]
        priority = ["qwen4", "muse-glimmer", "gemma-4-12b"]
        settings = [("ctx_standard", .number(65536)), ("download_min_free_gb", .number(30)), ("max_parallel_downloads", .number(5)),
                    ("night_end_hour", .number(8)), ("priority", .array(priority.map { .string($0) })), ("repeat_trials", .number(3))]
        activity = [
            ActivityEntry(ts: "2026-12-20T10:02:00Z", change: "20261220-100200-test-order", title: "Change the test order",
                          action: "json_set", path: "config.json", result: "written",
                          backup: "data/app_backups/20261220-100200-test-order/config.json"),
            ActivityEntry(ts: "2026-12-20T09:40:00Z", change: "20261220-094000-remove", title: "Remove example/Old-Model-GGUF",
                          action: "trash_model", path: "~/.lmstudio/models/example/Old-Model-GGUF",
                          result: "backed up, then moved to Trash", backup: "AI models backup/Old-Model-GGUF"),
        ]
    }
}
