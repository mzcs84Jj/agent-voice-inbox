import Testing
import Foundation
@testable import AgentVoiceInbox

@MainActor
@Test func stopBeforeRendererLaunchPreventsTheLaterLaunch() {
    let gate = RendererStartupGate()
    let request = gate.begin()

    gate.cancel(request)

    #expect(!gate.canLaunch(request))
}

@Test func claudeMuteFlagBlocksClaudePlayback() throws {
    let home = try temporaryHome()
    defer { try? FileManager.default.removeItem(at: home) }
    try FileManager.default.createDirectory(
        at: home.appendingPathComponent(".claude/voice-brief"),
        withIntermediateDirectories: true
    )
    FileManager.default.createFile(
        atPath: home.appendingPathComponent(".claude/voice-brief/muted").path,
        contents: Data()
    )

    #expect(!ProviderMuteState.allowsPlayback(provider: "claude", home: home))
    #expect(!ProviderMuteState.isMuted(provider: "codex", home: home))
}

@Test func codexMuteFlagBlocksCodexPlayback() throws {
    let home = try temporaryHome()
    defer { try? FileManager.default.removeItem(at: home) }
    try FileManager.default.createDirectory(
        at: home.appendingPathComponent(".codex/voice-brief"),
        withIntermediateDirectories: true
    )
    FileManager.default.createFile(
        atPath: home.appendingPathComponent(".codex/voice-brief/muted").path,
        contents: Data()
    )

    #expect(!ProviderMuteState.allowsPlayback(provider: "codex", home: home))
    #expect(!ProviderMuteState.isMuted(provider: "claude", home: home))
}

private func temporaryHome() throws -> URL {
    let home = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try FileManager.default.createDirectory(at: home, withIntermediateDirectories: true)
    return home
}
