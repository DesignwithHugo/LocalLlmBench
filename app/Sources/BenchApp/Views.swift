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
                    .background(Brand.action.opacity(0.12))
                }
                Group {
                    switch m.page {
                    case .overview: OverviewPage()
                    case .models: ModelsPage()
                    case .queue: QueuePage()
                    case .activity: ActivityPage()
                    case .log: LogPage()
                    case .settings: SettingsPage()
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            }
        }
        .frame(minWidth: 860, minHeight: 560)
        .tint(Brand.action)
    }
}

/// Playset brand: action lavender for every pressable (lighter in dark mode so it keeps contrast).
enum Brand {
    static let action = Color(nsColor: NSColor(name: nil) { a in
        a.bestMatch(from: [.darkAqua, .vibrantDark]) != nil
            ? NSColor(srgbRed: 0x89/255, green: 0x89/255, blue: 0xB1/255, alpha: 1)
            : NSColor(srgbRed: 0x4E/255, green: 0x4E/255, blue: 0x76/255, alpha: 1)
    })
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
                        Text(m.running ? "Stopping leaves the current test for next time." : "Runs the bench code inside this app.")
                            .font(.callout).foregroundStyle(.secondary)
                    }
                    LabeledLine(label: "Command", value: m.commandLine)
                    LabeledLine(label: "Data", value: m.folderPath)
                }
                Card {
                    HStack(alignment: .top) {
                        Stat(label: "Models on this Mac", value: "\(m.models.count)")
                        Stat(label: "Downloads waiting", value: "\(m.waiting.count)")
                        Stat(label: "Tested first", value: m.priority.first ?? "-")
                        Stat(label: "App", value: m.appVersion)
                    }
                    Text("Everything here is done by you, in this app. Nothing outside this Mac can change your files, and each change is backed up and listed under Activity.")
                        .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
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

struct ActivityPage: View {
    @EnvironmentObject var m: AppModel
    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 8) {
                PageHeader(title: "Activity", subtitle: "Every change made from this app, newest first, with its backup.")
                if m.activity.isEmpty { Text("Nothing yet.").foregroundStyle(.secondary) }
                ForEach(m.activity) { e in
                    HStack(alignment: .firstTextBaseline, spacing: 12) {
                        Text(e.ts.replacingOccurrences(of: "T", with: " ").prefix(16)).font(.system(.caption, design: .monospaced)).foregroundStyle(.secondary)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(e.title ?? e.path).font(.callout.weight(.medium))
                            Text("\(e.path): \(e.result)" + (e.backup.map { ", backup \($0)" } ?? ""))
                                .font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                        }
                        Spacer()
                        if let id = e.change, e.action == "json_set" || e.action == "json_append", m.canUndo(id) {
                            Button("Undo") { m.undo(id) }.controlSize(.small)
                        }
                    }
                    Divider()
                }
            }
            .padding(24)
        }
    }

}

struct ModelsPage: View {
    @EnvironmentObject var m: AppModel
    @State private var confirm: InstalledModel?

    var total: Double { m.models.reduce(0) { $0 + $1.gb } }

    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 16) {
                PageHeader(title: "Models", subtitle: String(format: "%d models in LM Studio, %.0f GB. Removing one backs it up to your Drive first.", m.models.count, total))
                Card {
                    HStack {
                        Text("Backup folder").font(.headline)
                        Spacer()
                        Button("Change...") { m.page = .settings }.buttonStyle(.borderless)
                    }
                    Text(m.effectiveBackup?.path ?? "Not found yet. Removing models stays off until Google Drive has synced the backup folder.")
                        .font(.caption).foregroundStyle(m.effectiveBackup == nil ? Color.red : Color.secondary).textSelection(.enabled)
                }
                Card {
                    if m.models.isEmpty { Text("No models found in ~/.lmstudio/models.").foregroundStyle(.secondary) }
                    ForEach(m.models) { x in
                        HStack(spacing: 12) {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(x.path.split(separator: "/").last.map(String.init) ?? x.path).font(.callout.weight(.medium))
                                Text(x.path.split(separator: "/").first.map(String.init) ?? "").font(.caption).foregroundStyle(.secondary)
                            }
                            Spacer()
                            Text(String(format: "%.1f GB", x.gb)).font(.callout.monospacedDigit()).foregroundStyle(.secondary)
                            if m.isProtected(x) {
                                Text("Protected").font(.caption).foregroundStyle(.secondary).frame(width: 90)
                            } else if m.inUse(x) {
                                Text("Testing now").font(.caption).foregroundStyle(.secondary).frame(width: 90)
                            } else {
                                Button("Remove...") { confirm = x }.controlSize(.small).frame(width: 90)
                                    .disabled(m.effectiveBackup == nil || m.busy)
                            }
                        }
                        if x.id != m.models.last?.id { Divider() }
                    }
                }
            }
            .padding(24)
        }
        .confirmationDialog(confirm.map { "Remove \($0.path)?" } ?? "", isPresented: Binding(get: { confirm != nil }, set: { if !$0 { confirm = nil } })) {
            Button("Back up, then move to Trash") { if let x = confirm { m.remove(x) }; confirm = nil }
            Button("Cancel", role: .cancel) { confirm = nil }
        } message: {
            Text(confirm.map { String(format: "%.1f GB is copied to %@ and checked, then the model goes to the Trash.", $0.gb, m.effectiveBackup?.lastPathComponent ?? "the backup folder") } ?? "")
        }
    }
}

struct QueuePage: View {
    @EnvironmentObject var m: AppModel
    @State private var model = ""
    @State private var quant = ""
    @State private var order: [String]? = nil
    @State private var newKey = ""

    var list: [String] { order ?? m.priority }

    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 16) {
                PageHeader(title: "Queue", subtitle: "What the bench downloads and tests next.")
                Card {
                    Text("Download a model").font(.headline)
                    HStack {
                        TextField("Hugging Face link or LM Studio id", text: $model).textFieldStyle(.roundedBorder)
                        TextField("Quantization (optional)", text: $quant).textFieldStyle(.roundedBorder).frame(width: 190)
                        Button("Add") { m.queueDownload(model: model, quantization: quant); model = ""; quant = "" }
                            .disabled(model.trimmingCharacters(in: .whitespaces).isEmpty || m.busy)
                    }
                    Text("LM Studio downloads it when there is disk room; the bench then tests it. Use trusted publishers (GGUF or MLX, no remote code).")
                        .font(.caption).foregroundStyle(.secondary)
                    if !m.waiting.isEmpty {
                        Text("Waiting").font(.subheadline.weight(.semibold)).padding(.top, 4)
                        ForEach(m.waiting) { q in Text("\(q.model) \(q.quantization ?? "")").font(.callout) }
                    }
                    if !m.recent.isEmpty {
                        Text("Sent to LM Studio").font(.subheadline.weight(.semibold)).padding(.top, 4)
                        ForEach(m.recent) { q in
                            HStack {
                                Text("\(q.model) \(q.quantization ?? "")").font(.callout)
                                Spacer()
                                Text((q.ok == true ? "started " : "failed ") + shortTime(q.ts)).font(.caption).foregroundStyle(.secondary)
                            }
                        }
                    }
                }
                Card {
                    HStack {
                        Text("Test order").font(.headline)
                        Spacer()
                        if order != nil {
                            Button("Cancel") { order = nil }.buttonStyle(.borderless)
                            Button("Save") { if let o = order { m.savePriority(o) }; order = nil }.disabled(m.busy)
                        }
                    }
                    Text("Models whose name contains these words are tested first, top to bottom.").font(.caption).foregroundStyle(.secondary)
                    ForEach(Array(list.enumerated()), id: \.offset) { i, k in
                        HStack {
                            Text("\(i + 1).").font(.callout.monospacedDigit()).foregroundStyle(.secondary).frame(width: 26, alignment: .trailing)
                            Text(k).font(.callout)
                            Spacer()
                            Button { move(i, -1) } label: { Image(systemName: "chevron.up") }.buttonStyle(.borderless).disabled(i == 0)
                            Button { move(i, 1) } label: { Image(systemName: "chevron.down") }.buttonStyle(.borderless).disabled(i == list.count - 1)
                            Button { var o = list; o.remove(at: i); order = o } label: { Image(systemName: "xmark") }.buttonStyle(.borderless)
                        }
                    }
                    HStack {
                        TextField("Add a name or word", text: $newKey).textFieldStyle(.roundedBorder).frame(maxWidth: 280)
                        Button("Add") { order = list + [newKey.trimmingCharacters(in: .whitespaces)]; newKey = "" }
                            .disabled(newKey.trimmingCharacters(in: .whitespaces).isEmpty)
                    }
                }
            }
            .padding(24)
        }
    }

    func move(_ i: Int, _ d: Int) {
        var o = list
        o.swapAt(i, i + d)
        order = o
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
    @EnvironmentObject var updates: Updates
    var body: some View {
        PageScroll {
            VStack(alignment: .leading, spacing: 16) {
                PageHeader(title: "Settings", subtitle: "Where the bench keeps its data, model backups and updates.")
                Card {
                    Text("Bench data").font(.headline)
                    LabeledLine(label: "Path", value: m.folderPath)
                    Text(m.folder.isValid ? "Config and results found." : "No config.json or results here yet; the bench creates them.").font(.callout)
                        .foregroundStyle(.secondary)
                    Button("Choose folder...") {
                        let p = NSOpenPanel(); p.canChooseDirectories = true; p.canChooseFiles = false
                        if p.runModal() == .OK, let u = p.url { m.setFolder(u) }
                    }
                }
                Card {
                    Text("Model backups").font(.headline)
                    LabeledLine(label: "Path", value: m.effectiveBackup?.path ?? "Not found yet (waiting for Google Drive to sync it)")
                    Text("Every model is copied here and the copy is checked before the model goes to the Trash. Choose a folder with room for your models, for example a model library in Google Drive. Without one, removing a model is refused.")
                        .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    Button("Choose backup folder...") {
                        let p = NSOpenPanel(); p.canChooseDirectories = true; p.canChooseFiles = false; p.canCreateDirectories = true
                        if p.runModal() == .OK, let u = p.url { m.backupPath = u.path }
                    }
                }
                Card {
                    Text("Bench settings").font(.headline)
                    Text("Every setting in config.json. Type a number, true or false, text, or JSON for lists. Each save is backed up and can be undone under Activity.")
                        .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    if m.settings.isEmpty { Text("No config.json yet; the bench uses its defaults.").font(.callout).foregroundStyle(.secondary) }
                    ForEach(m.settings, id: \.key) { s in SettingRow(key: s.key, value: s.value) }
                }
                Card {
                    Text("Updates").font(.headline)
                    LabeledLine(label: "Version", value: "\(m.appVersion), bench code \(m.codeCommit)")
                    Text(updates.available
                         ? "Fixes arrive as app updates. The app checks once a day and installs only updates signed with the project's key; you choose when."
                         : "Updates aren't set up in this build.")
                        .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    HStack {
                        Toggle("Check automatically", isOn: Binding(get: { updates.automatic }, set: { updates.automatic = $0 }))
                            .disabled(!updates.available)
                        Spacer()
                        Button("Check for updates") { updates.check() }.disabled(!updates.available)
                    }
                }
                Card {
                    Text("What this app can change").font(.headline)
                    Text("Only files in the bench data folder, and model folders under ~/.lmstudio/models, which are backed up first and then go to the Trash. Each change is made by you here, backed up first and listed under Activity. The app runs no shell commands; it starts the bench with the command shown on Overview.")
                        .font(.callout).fixedSize(horizontal: false, vertical: true)
                }
            }
            .padding(24)
        }
    }
}

struct SettingRow: View {
    @EnvironmentObject var m: AppModel
    let key: String
    let value: JSONValue
    @State private var text: String? = nil

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text(key).font(.system(.caption, design: .monospaced)).frame(width: 210, alignment: .leading).lineLimit(1)
            TextField("", text: Binding(get: { text ?? value.text }, set: { text = $0 }))
                .textFieldStyle(.roundedBorder).font(.system(.caption, design: .monospaced))
            if let t = text, JSONValue.parse(t) != value {
                Button("Save") { m.saveSetting(key, JSONValue.parse(t)); text = nil }.controlSize(.small).disabled(m.busy)
                Button("Cancel") { text = nil }.controlSize(.small).buttonStyle(.borderless)
            }
        }
    }
}
