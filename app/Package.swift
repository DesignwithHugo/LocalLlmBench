// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "LocalLlmBench",
    platforms: [.macOS(.v14)],
    products: [.executable(name: "LocalLlmBench", targets: ["BenchApp"])],
    dependencies: [
        // Signed in-app updates: the app checks the GitHub release feed and installs only updates signed with our key.
        .package(url: "https://github.com/sparkle-project/Sparkle", from: "2.6.0"),
    ],
    targets: [
        .target(name: "BenchCore"),
        .executableTarget(name: "BenchApp", dependencies: ["BenchCore", .product(name: "Sparkle", package: "Sparkle")]),
        .testTarget(name: "BenchCoreTests", dependencies: ["BenchCore"]),
    ]
)
