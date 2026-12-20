import XCTest
@testable import BenchCore

final class ApplierTests: XCTestCase {
    var root: URL!
    var models: URL!

    override func setUpWithError() throws {
        root = FileManager.default.temporaryDirectory.appendingPathComponent("benchtest-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: root.appendingPathComponent("data"), withIntermediateDirectories: true)
        try Data("print('old')\n".utf8).write(to: root.appendingPathComponent("bench.py"))
        try Data(#"{"priority": ["a"], "keep": 1}"#.utf8).write(to: root.appendingPathComponent("config.json"))
    }

    override func tearDownWithError() throws { try? FileManager.default.removeItem(at: root) }

    func applier(serving body: Data = Data("print('new')\n".utf8)) -> Applier {
        Applier(folder: BenchFolder(root: root), fetch: { _ in body }, now: { Date(timeIntervalSince1970: 1_800_000_000) })
    }

    func testReplaceFileChecksHashBacksUpAndLogs() throws {
        let new = Data("print('new')\n".utf8)
        let p = Proposal(id: "p1", title: "t", why: "w", actions: [
            ProposalAction(kind: .replaceFile, path: "bench.py", url: "https://example.com/bench.py", sha256: Applier.sha256(new)),
        ])
        try applier().apply(p)
        XCTAssertEqual(try Data(contentsOf: root.appendingPathComponent("bench.py")), new)
        let act = BenchFolder(root: root).activity()
        XCTAssertEqual(act.count, 1)
        XCTAssertEqual(act[0].path, "bench.py")
        XCTAssertNotNil(act[0].backup)
        XCTAssertEqual(BenchFolder(root: root).applied()["p1"]?["status"], "approved")
        // undo restores the old file
        XCTAssertEqual(try applier().undo("p1"), ["bench.py"])
        XCTAssertEqual(String(decoding: try Data(contentsOf: root.appendingPathComponent("bench.py")), as: UTF8.self), "print('old')\n")
    }

    func testHashMismatchChangesNothing() throws {
        let p = Proposal(id: "p2", title: "t", why: "w", actions: [
            ProposalAction(kind: .jsonSet, path: "config.json", key: "priority", value: .array([.string("b")])),
            ProposalAction(kind: .replaceFile, path: "bench.py", url: "https://example.com/x", sha256: String(repeating: "0", count: 64)),
        ])
        XCTAssertThrowsError(try applier().apply(p)) { XCTAssertEqual($0 as? ApplyError, .hashMismatch("bench.py")) }
        XCTAssertTrue(String(decoding: try Data(contentsOf: root.appendingPathComponent("config.json")), as: UTF8.self).contains("\"a\""))
        XCTAssertNil(BenchFolder(root: root).applied()["p2"])
    }

    func testPathsCannotEscape() {
        for bad in ["../x", "/etc/hosts", "data/../../x", ""] {
            XCTAssertThrowsError(try Applier.inside(root, bad), bad)
        }
        XCTAssertNoThrow(try Applier.inside(root, "data/invalidate.json"))
    }

    func testHttpUrlRefused() {
        let p = Proposal(id: "p3", title: "t", why: "w", actions: [
            ProposalAction(kind: .replaceFile, path: "bench.py", url: "http://example.com/x", sha256: "ab"),
        ])
        XCTAssertThrowsError(try applier().apply(p))
    }

    func testJsonSetKeepsOtherKeysAndAppend() throws {
        let p = Proposal(id: "p4", title: "t", why: "w", actions: [
            ProposalAction(kind: .jsonSet, path: "config.json", key: "priority", value: .array([.string("b")])),
            ProposalAction(kind: .jsonAppend, path: "data/invalidate.json", value: .object(["model": .string("m"), "before": .string("2026")])),
        ])
        try applier().apply(p)
        let cfg = try JSONSerialization.jsonObject(with: Data(contentsOf: root.appendingPathComponent("config.json"))) as! [String: Any]
        XCTAssertEqual(cfg["priority"] as? [String], ["b"])
        XCTAssertEqual(cfg["keep"] as? Int, 1)
        let inv = try JSONSerialization.jsonObject(with: Data(contentsOf: root.appendingPathComponent("data/invalidate.json"))) as! [[String: Any]]
        XCTAssertEqual(inv.first?["model"] as? String, "m")
    }

    func testAlreadyHandledAndDecline() throws {
        let p = Proposal(id: "p5", title: "t", why: "w", actions: [])
        try applier().decline(p)
        XCTAssertEqual(BenchFolder(root: root).applied()["p5"]?["status"], "declined")
        XCTAssertThrowsError(try applier().apply(p))
    }

    func testProposalDecodesFromRepoFormat() throws {
        let json = #"{"id":"x","title":"T","why":"W","actions":[{"kind":"trash_model","path":"org/Model-GGUF","bytes":36000000000}]}"#
        let p = try JSONDecoder().decode(Proposal.self, from: Data(json.utf8))
        XCTAssertEqual(p.actions[0].kind, .trashModel)
        XCTAssertEqual(p.actions[0].summary, "Move model org/Model-GGUF (36.0 GB) to the Trash")
    }

    func testLogTail() throws {
        let lines = (1...50).map { "line \($0)" }.joined(separator: "\n")
        try Data(lines.utf8).write(to: root.appendingPathComponent("data/run.log"))
        XCTAssertEqual(BenchFolder(root: root).logTail(lines: 3), ["line 48", "line 49", "line 50"])
    }
}
