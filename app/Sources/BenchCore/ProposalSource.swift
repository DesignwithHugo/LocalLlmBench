import Foundation

/// Proposals are public files in the repo: proposals/index.json lists ids, proposals/<id>.json holds each one.
/// The app only reads them; nothing runs until the person approves one in the app.
public struct ProposalSource {
    public var base: URL
    public var fetch: (URL) throws -> Data

    public init(base: URL = URL(string: "https://raw.githubusercontent.com/DesignwithHugo/LocalLlmBench/main/proposals/")!,
                fetch: @escaping (URL) throws -> Data = Applier.download) {
        self.base = base; self.fetch = fetch
    }

    public func load() throws -> [Proposal] {
        let ids = try JSONDecoder().decode([String].self, from: fetch(base.appendingPathComponent("index.json")))
        return ids.compactMap { id in
            guard id.range(of: "^[A-Za-z0-9._-]+$", options: .regularExpression) != nil,
                  let d = try? fetch(base.appendingPathComponent(id + ".json")),
                  let p = try? JSONDecoder().decode(Proposal.self, from: d), p.id == id else { return nil }
            return p
        }
    }
}
