import XCTest
@testable import BenchCore

final class ApplierTests: XCTestCase {
    var root: URL!

    override func setUpWithError() throws {
        root = FileManager.default.temporaryDirectory.appendingPathComponent("benchtest-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: root.appendingPathComponent("data"), withIntermediateDirectories: true)
        try Data(#"{"priority": ["a"], "keep": 1, "protect_models": ["judge"]}"#.utf8).write(to: root.appendingPathComponent("config.json"))
    }

    override func tearDownWithError() throws { try? FileManager.default.removeItem(at: root) }

    var applier: Applier { Applier(folder: BenchFolder(root: root), now: { Date(timeIntervalSince1970: 1_800_000_000) }) }

    func testJsonSetKeepsOtherKeysAndUndoRestores() throws {
        let c = Change(id: "c1", title: "Test order", actions: [
            ChangeAction(kind: .jsonSet, path: "config.json", key: "priority", value: .array([.string("b")])),
        ])
        try applier.apply(c)
        let cfg = try JSONSerialization.jsonObject(with: Data(contentsOf: root.appendingPathComponent("config.json"))) as! [String: Any]
        XCTAssertEqual(cfg["priority"] as? [String], ["b"])
        XCTAssertEqual(cfg["keep"] as? Int, 1)
        XCTAssertEqual(BenchFolder(root: root).priority(), ["b"])
        let act = BenchFolder(root: root).activity()
        XCTAssertEqual(act.count, 1)
        XCTAssertEqual(act[0].title, "Test order")
        XCTAssertNotNil(act[0].backup)
        XCTAssertEqual(BenchFolder(root: root).applied()["c1"]?["status"], "applied")
        XCTAssertEqual(try applier.undo("c1"), ["config.json"])
        XCTAssertEqual(BenchFolder(root: root).priority(), ["a"])
        XCTAssertEqual(BenchFolder(root: root).applied()["c1"]?["status"], "undone")
    }

    func testAppendCreatesQueueAndUndoRemovesIt() throws {
        let c = Change(id: "c2", title: "Download", actions: [
            ChangeAction(kind: .jsonAppend, path: "data/download_queue.json",
                         value: .object(["model": .string("org/Model-GGUF"), "quantization": .string("Q4_K_M")])),
        ])
        try applier.apply(c)
        let f = BenchFolder(root: root)
        XCTAssertEqual(f.waitingDownloads().map(\.model), ["org/Model-GGUF"])
        // once the bench sent it, it is no longer waiting
        try Data(#"[{"model":"org/Model-GGUF","quantization":"Q4_K_M","ok":true,"ts":"2026-12-20T10:00:00"}, 7]"#.utf8)
            .write(to: root.appendingPathComponent("data/download_queue_done.json"))
        XCTAssertTrue(f.waitingDownloads().isEmpty)
        XCTAssertEqual(f.recentDownloads().first?.ok, true)
        XCTAssertEqual(try applier.undo("c2"), ["data/download_queue.json"])
        XCTAssertFalse(FileManager.default.fileExists(atPath: root.appendingPathComponent("data/download_queue.json").path))
    }

    func testWrongShapeChangesNothing() throws {
        try Data(#"{"not": "a list"}"#.utf8).write(to: root.appendingPathComponent("data/invalidate.json"))
        let c = Change(id: "c3", title: "t", actions: [
            ChangeAction(kind: .jsonSet, path: "config.json", key: "priority", value: .array([.string("b")])),
            ChangeAction(kind: .jsonAppend, path: "data/invalidate.json", value: .object(["model": .string("m")])),
        ])
        XCTAssertThrowsError(try applier.apply(c)) { XCTAssertEqual($0 as? ApplyError, .notArray("data/invalidate.json")) }
        XCTAssertEqual(BenchFolder(root: root).priority(), ["a"])
        XCTAssertNil(BenchFolder(root: root).applied()["c3"])
    }

    func testPathsCannotEscape() {
        for bad in ["../x", "/etc/hosts", "data/../../x", ""] {
            XCTAssertThrowsError(try Applier.inside(root, bad), bad)
        }
        XCTAssertNoThrow(try Applier.inside(root, "data/invalidate.json"))
    }

    func testSameChangeTwiceRefused() throws {
        let c = Change(id: "c4", title: "t", actions: [])
        try applier.apply(c)
        XCTAssertThrowsError(try applier.apply(c)) { XCTAssertEqual($0 as? ApplyError, .alreadyHandled("c4")) }
    }

    func testModelIsBackedUpBeforeTrash() throws {
        let models = root.appendingPathComponent("models"), backup = root.appendingPathComponent("drive")
        let dir = models.appendingPathComponent("org/Model-GGUF")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try Data(repeating: 7, count: 4096).write(to: dir.appendingPathComponent("m.gguf"))
        let folder = BenchFolder(root: root, models: models)
        let found = folder.installedModels()
        XCTAssertEqual(found.map(\.path), ["org/Model-GGUF"])
        XCTAssertEqual(found.first?.bytes, 4096)
        XCTAssertEqual(found.first?.files, ["m.gguf"])
        let c = Change(id: "c5", title: "Remove", actions: [ChangeAction(kind: .trashModel, path: "org/Model-GGUF", bytes: 4096)])
        XCTAssertEqual(c.actions[0].summary, "Back up model org/Model-GGUF (0.0 GB) to the backup folder, then move it to the Trash")
        // no backup folder: refused, model kept
        XCTAssertThrowsError(try Applier(folder: folder).apply(c)) { XCTAssertEqual($0 as? ApplyError, .noBackupFolder) }
        XCTAssertTrue(FileManager.default.fileExists(atPath: dir.path))
        try FileManager.default.createDirectory(at: backup, withIntermediateDirectories: true)
        try Applier(folder: folder, modelBackup: backup).apply(c)
        XCTAssertEqual(Applier.size(backup.appendingPathComponent("Model-GGUF")), 4096)
        XCTAssertEqual(Applier.backupName("pub/Repo-GGUF/q4.gguf"), "Repo-GGUF/q4.gguf")
        XCTAssertFalse(FileManager.default.fileExists(atPath: dir.path))
        XCTAssertEqual(folder.activity().last?.result, "backed up, then moved to Trash")
        XCTAssertTrue(folder.installedModels().isEmpty)
    }

    func testOldActivityLinesStillRead() throws {
        let line = #"{"ts":"2026-12-20T01:00:00Z","proposal":"old","action":"json_set","path":"config.json","result":"written"}"#
        try Data((line + "\n").utf8).write(to: root.appendingPathComponent("data/app_activity.jsonl"))
        XCTAssertEqual(BenchFolder(root: root).activity().first?.change, "old")
    }

    func testFolderFacts() throws {
        let f = BenchFolder(root: root)
        XCTAssertTrue(f.isValid)
        XCTAssertEqual(f.protectedModels(), ["judge"])
        XCTAssertTrue(Change.newID("Remove org/Model", now: Date(timeIntervalSince1970: 0)).hasSuffix("-remove-org-model"))
        let p = BenchProcess(folder: f, codeDir: URL(fileURLWithPath: "/Applications/LocalLlmBench.app/Contents/Resources/bench"))
        XCTAssertTrue(p.commandLine.hasPrefix("LOCALLLMBENCH_HOME=\(root.path) caffeinate -ims "))
        XCTAssertTrue(p.commandLine.hasSuffix("/Contents/Resources/bench/bench.py --now"))
    }

    func testUndoOnlyNewestChangePerFile() throws {
        let add = { (id: String, m: String) in
            Change(id: id, title: "Download \(m)", actions: [
                ChangeAction(kind: .jsonAppend, path: "data/download_queue.json", value: .object(["model": .string(m)])),
            ])
        }
        try applier.apply(add("a", "A"))
        try applier.apply(add("b", "B"))
        XCTAssertFalse(applier.canUndo("a"))
        XCTAssertThrowsError(try applier.undo("a")) { XCTAssertEqual($0 as? ApplyError, .newerChange("data/download_queue.json")) }
        XCTAssertEqual(BenchFolder(root: root).waitingDownloads().map(\.model), ["A", "B"])
        XCTAssertTrue(applier.canUndo("b"))
        _ = try applier.undo("b")
        XCTAssertEqual(BenchFolder(root: root).waitingDownloads().map(\.model), ["A"])
        XCTAssertTrue(applier.canUndo("a"))
    }

    func testRemovedModelCanBeDownloadedAgain() throws {
        try Data(#"[{"model":"org/M","quantization":"Q8_0","ok":true}]"#.utf8)
            .write(to: root.appendingPathComponent("data/download_queue_done.json"))
        let f = BenchFolder(root: root)
        XCTAssertEqual(f.nextRound(model: "org/M", quantization: "Q8_0"), 2)
        XCTAssertEqual(f.nextRound(model: "org/M", quantization: "Q4_K_M"), 1)
        try Data(#"[{"model":"org/M","quantization":"Q8_0"},{"model":"org/M","quantization":"Q8_0","round":2}]"#.utf8)
            .write(to: root.appendingPathComponent("data/download_queue.json"))
        XCTAssertEqual(f.waitingDownloads().map { $0.round ?? 1 }, [2])
    }

    func testProtectAndInUseMatching() {
        let m = InstalledModel(path: "ornith-ai/Ornith-1.5-9B-GGUF", bytes: 1, files: ["ornith-1.5-9b-q8_0.gguf"])
        XCTAssertTrue(m.isProtected(by: ["ornith-1.5-9b-q8_0"]))
        XCTAssertFalse(m.isProtected(by: ["qwen4"]))
        let mlx = InstalledModel(path: "mlx-community/Qwen4-35B-A3B-MLX-4bit", bytes: 1)
        XCTAssertTrue(mlx.matches(key: "mlx-community/qwen4-35b-a3b"))
        XCTAssertTrue(mlx.matches(key: "qwen4-35b-a3b@s-mtp"))
        XCTAssertFalse(mlx.matches(key: "unsloth/muse-glimmer-1.5-30b"))
    }

    func testSettingsAreEditable() throws {
        let f = BenchFolder(root: root)
        XCTAssertEqual(f.settings().map(\.key), ["keep", "priority", "protect_models"])
        XCTAssertEqual(JSONValue.parse("30"), .number(30))
        XCTAssertEqual(JSONValue.parse("true"), .bool(true))
        XCTAssertEqual(JSONValue.parse("qwen4"), .string("qwen4"))
        XCTAssertEqual(JSONValue.parse(#"["a","b"]"#), .array([.string("a"), .string("b")]))
        XCTAssertEqual(JSONValue.parse(JSONValue.array([.string("a")]).text), .array([.string("a")]))
        try applier.apply(Change(id: "s1", title: "Change setting keep", actions: [
            ChangeAction(kind: .jsonSet, path: "config.json", key: "keep", value: JSONValue.parse("2")),
        ]))
        XCTAssertEqual(f.settings().first { $0.key == "keep" }?.value, .number(2))
    }

    func testLogTail() throws {
        let lines = (1...50).map { "line \($0)" }.joined(separator: "\n")
        try Data(lines.utf8).write(to: root.appendingPathComponent("data/run.log"))
        XCTAssertEqual(BenchFolder(root: root).logTail(lines: 3), ["line 48", "line 49", "line 50"])
    }
}
