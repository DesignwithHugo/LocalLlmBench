import SwiftUI
import BenchCore

struct RootView: View {
    @EnvironmentObject var m: AppModel

    var body: some View {
        HStack(spacing: 0) {
            Sidebar().frame(width: 200)
            Divider()
            VStack(spacing: 0) {
                if let msg = m.message {
                    HStack {
                        Text(msg).font(.callout)
                        Spacer()
                        Button("Dismiss") { m.message = nil }.buttonStyle(.borderless)
                    }
                    .padding(.horizontal, 20).padding(.vertical, 10)
                    .background(Color.accentColor.opacity(0.12))
                }
                Group {
                    switch m.page {
                    case .overview: OverviewPage()
                    case .changes: ChangesPage()
                    case .activity: ActivityPage()
                    case .log: LogPage()
                    case .settings: SettingsPage()
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            }
        }
        .frame(minWidth: 860, minHeight: 560)
    }
}

struct Sidebar: View {
    @EnvironmentObject var m: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text("LocalLlmBench").font(.headline).padding(.horizontal, 14).padding(.top, 18).padding(.bottom, 12)
            ForEach(Page.allCases) { p in
                Button { m.page = p } label: {
                    HStack {
                        Image(systemName: p.icon).frame(width: 20)
                        Text(p.rawValue)
                        Spacer()
                        if p == .changes && !m.pending.isEmpty {
                            Text("\(m.pending.count)").font(.caption.bold()).padding(.horizontal, 7).padding(.vertical, 2)
                                .background(Capsule().fill(Color.accentColor)).foregroundStyle(.white)
                        }
                    }
                    .padding(.horizontal, 10).padding(.vertical, 7)
                    .background(RoundedRectangle(cornerRadius: 6).fill(m.page == p ? Color.primary.opacity(0.08) : .clear))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .padding(.horizontal, 6)
            }
            Spacer()
            StatusDot().padding(14)
        }
        .background(Color.primary.opacity(0.03))
    }
}

struct StatusDot: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        HStack(spacing: 8) {
            Circle().fill(m.running ? Color.green : Color.secondary).frame(width: 8, height: 8)
            Text(m.running ? "Bench running" : "Bench stopped").font(.caption).foregroundStyle(.secondary)
        }
    }
}

private struct SnapshotKey: EnvironmentKey { static let defaultValue = false }
extension EnvironmentValues {
    var snapshot: Bool { get { self[SnapshotKey.self] } set { self[SnapshotKey.self] = newValue } }
}

/// A scroll view in the app; a plain stack when rendering screenshots (ImageRenderer can't draw scroll views).
struct PageScroll<Content: View>: View {
    @Environment(\.snapshot) private var snapshot
    @ViewBuilder var content: Content
    var body: some View {
        if snapshot { VStack(alignment: .leading, spacing: 0) { content }.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading) }
        else { ScrollView { content } }
    }
}

struct PageHeader: View {
    let title: String
    let subtitle: String
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title).font(.title2.bold())
            Text(subtitle).font(.callout).foregroundStyle(.secondary)
        }
        .padding(.bottom, 8)
    }
}

struct Card<Content: View>: View {
    @ViewBuilder var content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 10) { content }
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color.primary.opacity(0.04)))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.primary.opacity(0.08)))
    }
}

struct Stat: View {
    let label: String
    let value: String
    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            Text(value).font(.title3.weight(.semibold)).lineLimit(1)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

func shortTime(_ iso: String?) -> String {
    guard let s = iso, s.count >= 16 else { return "-" }
    let t = s.dropFirst(11).prefix(5)
    return String(t)
}

struct OverviewPage: View {
    @EnvironmentObject var m: AppModel

    var stateText: String {
        guard m.running else { return "Stopped" }
        switch m.health?.state ?? "" {
        case "working": return "Testing"
        case "waiting": return "Waiting"
        case "paused": return "Paused"
        case "idle": return "Idle"
        default: return "Running"
        }
    }

    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 16) {
                PageHeader(title: "Overview", subtitle: "What the bench is doing on this Mac right now.")
                Card {
                    HStack(alignment: .top) {
                        Stat(label: "State", value: stateText)
                        Stat(label: "Since", value: shortTime(m.health?.since))
                        Stat(label: "Last result", value: shortTime(m.health?.last_result))
                        Stat(label: "Free disk", value: m.freeGB.map { String(format: "%.0f GB", $0) } ?? "-")
                    }
                    if let d = m.health?.detail, !d.isEmpty, m.running {
                        Text(d).font(.callout).foregroundStyle(.secondary)
                    }
                }
                Card {
                    Text("Bench").font(.headline)
                    HStack(spacing: 10) {
                        Button(m.running ? "Stop bench" : "Start bench") { m.running ? m.stop() : m.start() }
                            .controlSize(.large).keyboardShortcut(.defaultAction)
                        Text(m.running ? "Stopping leaves the current test for next time." : "Runs in this app's folder only.")
                            .font(.callout).foregroundStyle(.secondary)
                    }
                    LabeledLine(label: "Command", value: m.commandLine)
                    LabeledLine(label: "Folder", value: m.folderPath)
                }
                Card {
                    HStack {
                        Text("Changes waiting for you").font(.headline)
                        Spacer()
                        Button("Review") { m.page = .changes }.disabled(m.pending.isEmpty)
                    }
                    if m.pending.isEmpty {
                        Text("Nothing to approve. Claude can't change files here without your approval.")
                            .font(.callout).foregroundStyle(.secondary)
                    } else {
                        ForEach(m.pending.prefix(3)) { p in Text(p.title).font(.callout) }
                    }
                }
            }
            .padding(24)
        }
    }
}

struct LabeledLine: View {
    let label: String
    let value: String
    var body: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(label).font(.caption).foregroundStyle(.secondary).frame(width: 70, alignment: .leading)
            Text(value).font(.system(.caption, design: .monospaced)).textSelection(.enabled).lineLimit(2)
        }
    }
}

struct ChangesPage: View {
    @EnvironmentObject var m: AppModel
    @State private var confirm: Proposal?

    var current: Proposal? { m.proposals.first { $0.id == m.selected } ?? m.pending.first ?? m.proposals.first }

    var body: some View {
        HStack(spacing: 0) {
            PageScroll {
                VStack(alignment: .leading, spacing: 6) {
                    PageHeader(title: "Changes", subtitle: "Every change to your files waits here for you.")
                    if m.proposals.isEmpty {
                        Text("No proposals yet.").foregroundStyle(.secondary)
                    }
                    ForEach(m.proposals) { p in
                        Button { m.selected = p.id } label: {
                            VStack(alignment: .leading, spacing: 3) {
                                Text(p.title).font(.callout.weight(.medium)).multilineTextAlignment(.leading)
                                Text(statusLine(p)).font(.caption).foregroundStyle(.secondary)
                            }
                            .padding(10)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .background(RoundedRectangle(cornerRadius: 8).fill(current?.id == p.id ? Color.primary.opacity(0.08) : .clear))
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                    if let t = m.proposalsChecked {
                        Text("Checked \(t.formatted(date: .omitted, time: .shortened))").font(.caption2).foregroundStyle(.tertiary).padding(.top, 8)
                    }
                    Button("Check now") { Task { await m.refreshProposals() } }.buttonStyle(.borderless).font(.caption)
                }
                .padding(20)
            }
            .frame(width: 300)
            Divider()
            PageScroll {
                if let p = current { detail(p).padding(24) }
            }
            .frame(maxWidth: .infinity)
        }
        .confirmationDialog(confirm.map { "Approve \"\($0.title)\"?" } ?? "", isPresented: Binding(get: { confirm != nil }, set: { if !$0 { confirm = nil } })) {
            Button("Approve and apply") { if let p = confirm { m.approve(p) }; confirm = nil }
            Button("Cancel", role: .cancel) { confirm = nil }
        } message: {
            Text("The app backs up each file before changing it, and you can undo it here.")
        }
    }

    func statusLine(_ p: Proposal) -> String {
        if let s = m.applied[p.id]?["status"] { return s.capitalized + " " + shortTime(m.applied[p.id]?["ts"]) }
        return "Waiting for you" + (p.created.map { ", proposed \($0)" } ?? "")
    }

    @ViewBuilder func detail(_ p: Proposal) -> some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(p.title).font(.title3.bold())
            Text(p.why).font(.body)
            Card {
                Text("Exactly what changes").font(.headline)
                ForEach(Array(p.actions.enumerated()), id: \.offset) { _, a in
                    VStack(alignment: .leading, spacing: 3) {
                        Text(a.summary).font(.callout)
                        if let u = a.url { Text(u).font(.system(.caption, design: .monospaced)).foregroundStyle(.secondary).textSelection(.enabled) }
                        if let n = a.note { Text(n).font(.caption).foregroundStyle(.secondary) }
                    }
                }
            }
            if let s = m.applied[p.id]?["status"] {
                HStack {
                    Text("\(s.capitalized) at \(shortTime(m.applied[p.id]?["ts"]))").foregroundStyle(.secondary)
                    Spacer()
                    if s == "approved" && p.actions.contains(where: { $0.kind != .trashModel }) {
                        Button("Undo") { m.undo(p) }
                    }
                }
            } else {
                HStack(spacing: 10) {
                    Button("Approve") { confirm = p }.controlSize(.large).keyboardShortcut(.defaultAction)
                    Button("Decline") { m.decline(p) }.controlSize(.large)
                }
            }
        }
    }
}

struct ActivityPage: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 8) {
                PageHeader(title: "Activity", subtitle: "Every file this app changed, newest first.")
                if m.activity.isEmpty { Text("Nothing yet.").foregroundStyle(.secondary) }
                ForEach(m.activity) { e in
                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        Text(e.ts.replacingOccurrences(of: "T", with: " ").prefix(16)).font(.system(.caption, design: .monospaced)).foregroundStyle(.secondary)
                        VStack(alignment: .leading, spacing: 2) {
                            Text("\(e.path): \(e.result)").font(.callout)
                            Text([e.proposal, e.backup.map { "backup \($0)" }].compactMap { $0 }.joined(separator: ", "))
                                .font(.caption).foregroundStyle(.secondary)
                        }
                    }
                    Divider()
                }
            }
            .padding(24)
        }
    }
}

struct LogPage: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            PageHeader(title: "Bench log", subtitle: "The bench's own log (data/run.log), updated every 5 seconds.").padding([.horizontal, .top], 24)
            ScrollViewReader { r in
                PageScroll {
                    VStack(alignment: .leading, spacing: 1) {
                        ForEach(Array(m.log.enumerated()), id: \.offset) { i, l in
                            Text(l).font(.system(.caption, design: .monospaced)).textSelection(.enabled).id(i)
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 24).padding(.bottom, 24)
                }
                .onAppear { r.scrollTo(m.log.count - 1, anchor: .bottom) }
                .onChange(of: m.log.count) { _, n in r.scrollTo(n - 1, anchor: .bottom) }
            }
        }
    }
}

struct SettingsPage: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 16) {
                PageHeader(title: "Settings", subtitle: "Where the bench lives and what this app may touch.")
                Card {
                    Text("Bench folder").font(.headline)
                    LabeledLine(label: "Path", value: m.folderPath)
                    Text(m.folder.isValid ? "bench.py found." : "No bench.py in this folder.").font(.callout)
                        .foregroundStyle(m.folder.isValid ? Color.secondary : Color.red)
                    Button("Choose folder...") {
                        let p = NSOpenPanel(); p.canChooseDirectories = true; p.canChooseFiles = false
                        if p.runModal() == .OK, let u = p.url { m.setFolder(u) }
                    }
                }
                Card {
                    Text("Model backups").font(.headline)
                    LabeledLine(label: "Path", value: m.effectiveBackup?.path ?? "Not found yet (waiting for Google Drive to sync it)")
                    Text("Every model is copied here and the copy is checked before the model goes to the Trash. Use the shared model library in your info@ Google Drive: My Drive/04 Assets/AI models backup.")
                        .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    Button("Choose backup folder...") {
                        let p = NSOpenPanel(); p.canChooseDirectories = true; p.canChooseFiles = false; p.canCreateDirectories = true
                        if p.runModal() == .OK, let u = p.url { m.backupPath = u.path }
                    }
                }
                Card {
                    Text("What this app can change").font(.headline)
                    Text("Only files inside the bench folder, and model files under ~/.lmstudio/models, which are backed up and then go to the Trash. Each change needs your approval here, is backed up first and is listed under Activity. The app never runs shell commands; it starts bench.py with the command shown on Overview.")
                        .font(.callout).fixedSize(horizontal: false, vertical: true)
                }
            }
            .padding(24)
        }
    }
}
