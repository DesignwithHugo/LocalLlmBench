import Foundation
import SwiftUI
import BenchCore

enum Page: String, CaseIterable, Identifiable {
    case overview = "Overview", changes = "Changes", activity = "Activity", log = "Bench log", settings = "Settings"
    var id: String { rawValue }
    var icon: String {
        switch self {
        case .overview: return "gauge.with.dots.needle.33percent"
        case .changes: return "checkmark.seal"
        case .activity: return "list.bullet.rectangle"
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
    @Published var proposals: [Proposal] = []
    @Published var applied: [String: [String: String]] = [:]
    @Published var activity: [ActivityEntry] = []
    @Published var running = false
    @Published var freeGB: Double?
    @Published var message: String?
    @Published var proposalsChecked: Date?
    @Published var selected: String?
    let demo: Bool

    private var timer: Timer?
    private var proc: BenchProcess

    var folder: BenchFolder { BenchFolder(root: URL(fileURLWithPath: folderPath)) }
    /// The chosen backup folder if it exists, else the shared Drive library once it has synced to this Mac.
    var effectiveBackup: URL? {
        let fm = FileManager.default
        if !backupPath.isEmpty, fm.fileExists(atPath: backupPath) { return URL(fileURLWithPath: backupPath) }
        return BenchFolder.driveCandidates().first { fm.fileExists(atPath: $0.path) }
    }
    var pending: [Proposal] { proposals.filter { applied[$0.id] == nil } }
    var commandLine: String { proc.commandLine }

    init(demo: Bool = false) {
        self.demo = demo
        proc = BenchProcess(folder: BenchFolder(root: BenchFolder.defaultRoot))
        proc = BenchProcess(folder: folder)
        if demo { loadDemo(); return }
        refresh()
        Task { await refreshProposals() }
        timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.refresh() }
        }
        Timer.scheduledTimer(withTimeInterval: 600, repeats: true) { [weak self] _ in
            Task { @MainActor in await self?.refreshProposals() }
        }
    }

    func setFolder(_ url: URL) {
        folderPath = url.path
        proc = BenchProcess(folder: folder)
        refresh()
    }

    func refresh() {
        guard !demo else { return }
        let f = folder
        health = f.health()
        log = f.logTail(lines: 300)
        applied = f.applied()
        activity = f.activity().reversed()
        running = proc.isRunning
        freeGB = f.freeGB()
    }

    func refreshProposals() async {
        guard !demo else { return }
        let src = ProposalSource()
        let result = await Task.detached { try? src.load() }.value
        if let r = result { proposals = r.sorted { ($0.created ?? $0.id) > ($1.created ?? $1.id) } }
        proposalsChecked = Date()
    }

    func start() {
        do { try proc.start(); message = "Bench started." } catch { message = error.localizedDescription }
        refresh()
    }

    func stop() { proc.stop(); message = "Asked the bench to stop. The test it was on runs again next time."; refresh() }

    func approve(_ p: Proposal) {
        let ap = Applier(folder: folder, modelBackup: effectiveBackup)
        Task {
            let err: String? = await Task.detached { () -> String? in
                do { try ap.apply(p); return nil } catch { return error.localizedDescription }
            }.value
            message = err ?? "Approved \"\(p.title)\". Changes are listed under Activity."
            refresh()
        }
    }

    func decline(_ p: Proposal) {
        do { try Applier(folder: folder).decline(p); message = "Declined. Nothing changed." } catch { message = error.localizedDescription }
        refresh()
    }

    func undo(_ p: Proposal) {
        do {
            let r = try Applier(folder: folder).undo(p.id)
            message = r.isEmpty ? "Nothing to restore." : "Restored " + r.joined(separator: ", ") + "."
        } catch { message = error.localizedDescription }
        refresh()
    }

    // Sample data for screenshots and previews; nothing on disk is read or written.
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
        proposals = [
            Proposal(id: "2026-12-20-retry-fix", title: "Install the retry fix",
                     why: "Tests that never reached the model are retried instead of being saved as zero scores.",
                     created: "2026-12-20", actions: [
                        ProposalAction(kind: .replaceFile, path: "bench.py",
                                       url: "https://raw.githubusercontent.com/DesignwithHugo/LocalLlmBench/5cc257a/bench.py",
                                       sha256: "c0cf864e5e831c50b33a454cd231c5f087196de40cc77eb6265c75d52245fd3f"),
                     ]),
            Proposal(id: "2026-12-19-free-space", title: "Free 36 GB: remove a fully tested model",
                     why: "Every test is done and it isn't a pick in any memory size.", created: "2026-12-19", actions: [
                        ProposalAction(kind: .trashModel, path: "lmstudio-community/Example-30B-GGUF", bytes: 36_000_000_000),
                     ]),
            Proposal(id: "2026-12-18-mtp-depth", title: "Test MTP draft depths 1 to 3 for Qwen4",
                     why: "Find the fastest setting.", created: "2026-12-18", actions: [
                        ProposalAction(kind: .jsonSet, path: "config.json", key: "priority",
                                       value: .array([.string("@s-mtp-d"), .string("qwen4")])),
                     ]),
        ]
        applied = ["2026-12-18-mtp-depth": ["status": "approved", "ts": "2026-12-18T10:02:00Z"]]
        activity = [
            ActivityEntry(ts: "2026-12-18T10:02:00Z", proposal: "2026-12-18-mtp-depth", action: "json_set", path: "config.json",
                          result: "written", backup: "data/app_backups/2026-12-18-mtp-depth/config.json"),
        ]
        selected = "2026-12-20-retry-fix"
        proposalsChecked = Date()
    }
}
