import Foundation

/// Starts and stops the bench. The bench code ships inside the app (Contents/Resources/bench); config and results
/// stay in the bench folder, passed as LOCALLLMBENCH_HOME. The command is shown in the app.
public final class BenchProcess {
    public let folder: BenchFolder
    public let codeDir: URL
    private var process: Process?

    public init(folder: BenchFolder, codeDir: URL? = nil) {
        self.folder = folder
        self.codeDir = codeDir ?? Self.bundledCode ?? folder.root
    }

    /// The bench code inside this app, if it was built with it.
    public static var bundledCode: URL? {
        guard let r = Bundle.main.resourceURL?.appendingPathComponent("bench"),
              FileManager.default.fileExists(atPath: r.appendingPathComponent("bench.py").path) else { return nil }
        return r
    }

    /// Python 3 from python.org (newest first), then Homebrew. Apple's /usr/bin/python3 is left out: without the
    /// Command Line Tools it is only a stub that opens an install prompt.
    public static var pythonCandidates: [String] {
        let fw = "/Library/Frameworks/Python.framework/Versions"
        let versions = ((try? FileManager.default.contentsOfDirectory(atPath: fw)) ?? [])
            .filter { $0.first?.isNumber == true }
            .sorted { $0.compare($1, options: .numeric) == .orderedDescending }
        return versions.map { "\(fw)/\($0)/bin/python3" } + ["/opt/homebrew/bin/python3", "/usr/local/bin/python3"]
    }

    public var python: String? { Self.pythonCandidates.first { FileManager.default.isExecutableFile(atPath: $0) } }

    public var arguments: [String] { ["-ims", python ?? "python3", codeDir.appendingPathComponent("bench.py").path, "--now"] }

    /// The exact command line, for display.
    public var commandLine: String {
        "LOCALLLMBENCH_HOME=\(folder.root.path) caffeinate " + arguments.joined(separator: " ")
    }

    /// A bench started outside the app (Terminal, an older launcher) still counts: health.json names its pid.
    public var runningPID: Int32? {
        if let p = process, p.isRunning { return p.processIdentifier }
        guard let pid = folder.health()?.pid, pid > 0, kill(Int32(pid), 0) == 0 else { return nil }
        return Int32(pid)
    }

    public var isRunning: Bool { runningPID != nil }

    /// The model key the bench is working on, from health.json ("publisher/key: test #n"), while it is alive.
    public static func currentModelKey(_ folder: BenchFolder) -> String? {
        guard let h = folder.health(), let pid = h.pid, pid > 0, kill(Int32(pid), 0) == 0,
              let d = h.detail, let k = d.split(separator: ":").first.map(String.init), !k.isEmpty else { return nil }
        return k.trimmingCharacters(in: .whitespaces)
    }

    public func start() throws {
        guard !isRunning else { return }
        guard python != nil else { throw ApplyError.noPython }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/caffeinate")
        p.arguments = arguments
        p.currentDirectoryURL = folder.root
        var env = ProcessInfo.processInfo.environment
        env["LOCALLLMBENCH_HOME"] = folder.root.path
        env["PYTHONDONTWRITEBYTECODE"] = "1"  // the app bundle stays as signed
        p.environment = env
        try FileManager.default.createDirectory(at: folder.data, withIntermediateDirectories: true)
        let logURL = folder.data.appendingPathComponent("console.log")
        if !FileManager.default.fileExists(atPath: logURL.path) { FileManager.default.createFile(atPath: logURL.path, contents: nil) }
        let h = try FileHandle(forWritingTo: logURL)
        _ = try? h.seekToEnd()
        p.standardOutput = h; p.standardError = h
        try p.run()
        process = p
    }

    /// Asks the bench to stop (SIGTERM). It may leave the current test unfinished; that test runs again next time.
    public func stop() {
        if let pid = runningPID { kill(pid, SIGTERM) }
        process = nil
    }
}
