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

@MainActor
@Test func stoppingSpeechDuringPreparationKeepsAppRunning() async {
    let speech = NativeSpeech()
    let brief = InboxBrief(id: 1, provider: "codex", project_path: "/tmp", kind: "brief", body: "O código precisa de aprovação.", created_at: 0, heard_at: nil, discarded_at: nil, delivery_mode: "speak")
    var completed: Bool?
    speech.speak(brief) { _, success in completed = success }
    #expect(speech.stop())
    #expect(completed == false)
    await Task.yield()
    #expect(!speech.isSpeaking)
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

@Test func unmutedProviderAllowsPlayback() throws {
    let home = try temporaryHome()
    defer { try? FileManager.default.removeItem(at: home) }

    #expect(ProviderMuteState.allowsPlayback(provider: "claude", home: home))
    #expect(ProviderMuteState.allowsPlayback(provider: "codex", home: home))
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

@Test func anyConfiguredCodexMutePathIsUsedAcrossLaunchEnvironments() throws {
    let home = try temporaryHome()
    defer { try? FileManager.default.removeItem(at: home) }
    let customMutePath = home.appendingPathComponent("custom-codex-state/muted")
    try FileManager.default.createDirectory(
        at: customMutePath.deletingLastPathComponent(),
        withIntermediateDirectories: true
    )
    FileManager.default.createFile(atPath: customMutePath.path, contents: Data())
    let statePath = home.appendingPathComponent(".agent-voice-inbox/provider-mute-paths/codex")
    try FileManager.default.createDirectory(at: statePath.deletingLastPathComponent(), withIntermediateDirectories: true)
    try JSONEncoder().encode([customMutePath.path, home.appendingPathComponent("default-codex-state/muted").path])
        .write(to: statePath)

    #expect(!ProviderMuteState.allowsPlayback(provider: "codex", home: home))

    try FileManager.default.removeItem(at: customMutePath)
    #expect(ProviderMuteState.allowsPlayback(provider: "codex", home: home))
}

private func temporaryHome() throws -> URL {
    let home = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try FileManager.default.createDirectory(at: home, withIntermediateDirectories: true)
    return home
}
