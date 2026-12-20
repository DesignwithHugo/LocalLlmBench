import SwiftUI
import AppKit
import BenchCore

@main
struct BenchApp: App {
    @StateObject private var model: AppModel

    init() {
        let args = CommandLine.arguments
        if let i = args.firstIndex(of: "--snapshot"), i + 1 < args.count {
            Snapshot.run(to: URL(fileURLWithPath: args[i + 1]))
            exit(0)
        }
        _model = StateObject(wrappedValue: AppModel())
    }

    var body: some Scene {
        Window("LocalLlmBench", id: "main") {
            RootView().environmentObject(model)
        }
        .windowResizability(.contentMinSize)
        MenuBarExtra {
            MenuContent().environmentObject(model)
        } label: {
            Image(systemName: model.running ? "gauge.with.dots.needle.67percent" : "gauge.with.dots.needle.0percent")
            if !model.pending.isEmpty { Text("\(model.pending.count)") }
        }
    }
}

struct MenuContent: View {
    @EnvironmentObject var m: AppModel
    @Environment(\.openWindow) private var openWindow
    var body: some View {
        Text(m.running ? "Bench running" : "Bench stopped")
        if let d = m.health?.detail, m.running { Text(d) }
        Divider()
        Button(m.pending.isEmpty ? "No changes waiting" : "Review \(m.pending.count) change(s)") {
            m.page = .changes; openWindow(id: "main"); NSApp.activate(ignoringOtherApps: true)
        }
        Button("Open LocalLlmBench") { openWindow(id: "main"); NSApp.activate(ignoringOtherApps: true) }
        Button(m.running ? "Stop bench" : "Start bench") { m.running ? m.stop() : m.start() }
        Divider()
        Button("Quit") { NSApp.terminate(nil) }
    }
}

/// `LocalLlmBench --snapshot DIR` renders each page with sample data to PNGs, for CI review. Reads and writes no bench files.
@MainActor
enum Snapshot {
    static func run(to dir: URL) {
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        for scheme in [ColorScheme.light, .dark] {
            for page in Page.allCases {
                let m = AppModel(demo: true)
                m.page = page
                let v = RootView().environmentObject(m).frame(width: 1000, height: 640)
                    .background(scheme == .dark ? Color(white: 0.12) : Color.white)
                    .environment(\.colorScheme, scheme).environment(\.snapshot, true)
                let r = ImageRenderer(content: v)
                r.scale = 2
                guard let img = r.nsImage, let tiff = img.tiffRepresentation,
                      let rep = NSBitmapImageRep(data: tiff), let png = rep.representation(using: .png, properties: [:]) else { continue }
                let name = page.rawValue.lowercased().replacingOccurrences(of: " ", with: "-") + (scheme == .dark ? "-dark" : "") + ".png"
                try? png.write(to: dir.appendingPathComponent(name))
            }
        }
    }
}
