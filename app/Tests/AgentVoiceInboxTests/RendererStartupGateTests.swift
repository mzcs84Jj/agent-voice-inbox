import Testing
@testable import AgentVoiceInbox

@MainActor
@Test func stopBeforeRendererLaunchPreventsTheLaterLaunch() {
    let gate = RendererStartupGate()
    let request = gate.begin()

    gate.cancel(request)

    #expect(!gate.canLaunch(request))
}
