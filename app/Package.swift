// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "LocalLlmBench",
    platforms: [.macOS(.v14)],
    products: [.executable(name: "LocalLlmBench", targets: ["BenchApp"])],
    targets: [
        .target(name: "BenchCore"),
        .executableTarget(name: "BenchApp", dependencies: ["BenchCore"]),
        .testTarget(name: "BenchCoreTests", dependencies: ["BenchCore"]),
    ]
)
