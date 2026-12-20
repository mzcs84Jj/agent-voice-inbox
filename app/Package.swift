// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "AgentVoiceInbox",
    platforms: [.macOS(.v14)],
    products: [.executable(name: "AgentVoiceInbox", targets: ["AgentVoiceInbox"])],
    targets: [
        .executableTarget(name: "AgentVoiceInbox"),
        .testTarget(name: "AgentVoiceInboxTests", dependencies: ["AgentVoiceInbox"]),
    ]
)
