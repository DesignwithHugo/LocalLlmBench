import Foundation

/// Starts and stops bench.py. The app is the only thing that runs it, and the command it uses is shown in the app.
public final class BenchProcess {
    public let folder: BenchFolder
    private var process: Process?

    public init(folder: BenchFolder) { self.folder = folder }

    public static let pythonCandidates = [
        "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3", "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
    ]

    public var python: String? { Self.pythonCandidates.first { FileManager.default.isExecutableFile(atPath: $0) } }

    /// The exact command line, for display.
    public var commandLine: String { "caffeinate -ims \(python ?? "python3") bench.py --now" }

    /// A bench started outside the app (Terminal, an older launcher) still counts: health.json names its pid.
    public var runningPID: Int32? {
        if let p = process, p.isRunning { return p.processIdentifier }
        guard let pid = folder.health()?.pid, pid > 0, kill(Int32(pid), 0) == 0 else { return nil }
        return Int32(pid)
    }

    public var isRunning: Bool { runningPID != nil }

    public func start() throws {
        guard !isRunning else { return }
        guard let py = python else { throw ApplyError.missingField("python3 (install it from python.org)") }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/caffeinate")
        p.arguments = ["-ims", py, "bench.py", "--now"]
        p.currentDirectoryURL = folder.root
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
