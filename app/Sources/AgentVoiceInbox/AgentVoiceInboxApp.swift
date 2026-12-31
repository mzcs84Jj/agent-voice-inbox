import Combine
import AppKit
import AVFoundation
import Darwin
import Foundation
import SwiftUI

struct InboxBrief: Codable, Identifiable {
    let id: Int
    let provider: String
    let project_path: String
    let kind: String
    let body: String
    let created_at: Int
    let heard_at: Int?
    let discarded_at: Int?
    let delivery_mode: String

    var isUnread: Bool { heard_at == nil }
    var projectName: String { URL(fileURLWithPath: project_path).lastPathComponent }
    var createdAtText: String {
        Date(timeIntervalSince1970: TimeInterval(created_at)).formatted(date: .numeric, time: .shortened)
    }
}

struct InboxProject: Codable, Identifiable {
    let path: String
    let delivery_mode: String

    var id: String { path }
    var name: String { URL(fileURLWithPath: path).lastPathComponent }
}

struct PlaybackStatus {
    let paused: Bool
}

enum ProviderMuteState {
    static func allowsPlayback(
        provider: String,
        home: URL = FileManager.default.homeDirectoryForCurrentUser
    ) -> Bool {
        !isMuted(provider: provider, home: home)
    }

    static func isMuted(
        provider: String,
        home: URL = FileManager.default.homeDirectoryForCurrentUser
    ) -> Bool {
        guard let fallbackPath = defaultMutePath(provider: provider, home: home) else { return false }
        let configuredPaths = configuredMutePaths(provider: provider, home: home)
        return FileManager.default.fileExists(atPath: fallbackPath.path)
            || configuredPaths.contains { FileManager.default.fileExists(atPath: $0) }
    }

    private static func defaultMutePath(provider: String, home: URL) -> URL? {
        let relativePath: String
        switch provider.lowercased() {
        case "claude": relativePath = ".claude/voice-brief/muted"
        case "codex": relativePath = ".codex/voice-brief/muted"
        default: return nil
        }
        return home.appendingPathComponent(relativePath)
    }

    private static func configuredMutePaths(provider: String, home: URL) -> [String] {
        let stateURL = home.appendingPathComponent(".agent-voice-inbox/provider-mute-paths/\(provider.lowercased())")
        guard let contents = try? String(contentsOf: stateURL, encoding: .utf8)
            .trimmingCharacters(in: .whitespacesAndNewlines), !contents.isEmpty else { return [] }
        if let paths = try? JSONDecoder().decode([String].self, from: Data(contents.utf8)) {
            return paths
        }
        return [contents]
    }
}

@MainActor
final class RendererStartupGate {
    private var activeRequest: UUID?

    func begin() -> UUID {
        let request = UUID()
        activeRequest = request
        return request
    }

    func canLaunch(_ request: UUID) -> Bool {
        activeRequest == request
    }

    func cancel(_ request: UUID?) {
        guard activeRequest == request else { return }
        activeRequest = nil
    }
}

@MainActor
final class NativeSpeech: NSObject, @preconcurrency AVAudioPlayerDelegate {
    private var player: AVAudioPlayer?
    private var briefID: Int?
    private var completion: ((Int, Bool) -> Void)?
    private var paused = false
    private var preparing = false
    private var audioURL: URL?
    private var renderer: Process?
    private var requestID: UUID?
    private let startupGate = RendererStartupGate()

    var isSpeaking: Bool { preparing || player?.isPlaying == true || paused }
    var isPaused: Bool { paused }

    override init() {
        super.init()
    }

    func speak(_ brief: InboxBrief, completion: @escaping (Int, Bool) -> Void) {
        guard !isSpeaking else { return }
        let request = startupGate.begin()
        requestID = request
        briefID = brief.id
        self.completion = completion
        preparing = true
        let output = FileManager.default.temporaryDirectory.appendingPathComponent("agent-voice-\(UUID().uuidString).aiff")
        audioURL = output
        let text = brief.body
        let rate = ProcessInfo.processInfo.environment["VOICE_BRIEF_RATE"] ?? "190"
        Task.detached {
            let process = Process()
            process.executableURL = URL(fileURLWithPath: "/usr/bin/say")
            // With no explicit voice, `say` uses the user's system speech voice,
            // including the natural Siri voice selected in macOS settings.
            // A UTF-8 file preserves accents without writing to a pipe that
            // Stop can close while the renderer is starting.
            let input = output.appendingPathExtension("txt")
            defer { try? FileManager.default.removeItem(at: input) }
            do {
                try Data(text.utf8).write(to: input, options: .atomic)
            } catch {
                await MainActor.run { self.startPlayer(at: output, succeeded: false, request: request) }
                return
            }
            process.arguments = ["-r", rate, "-o", output.path, "-f", input.path]
            let launched = await MainActor.run { () -> Bool in
                // This check and Process.run() are serialized with stop().
                // A Stop that wins first clears the gate, so this process is
                // never launched. If launch wins, renderer is assigned only
                // after the process is running and is safe to terminate.
                guard self.requestID == request,
                      self.preparing,
                      self.startupGate.canLaunch(request) else { return false }
                do {
                    try process.run()
                    self.renderer = process
                    return true
                } catch {
                    self.startPlayer(at: output, succeeded: false, request: request)
                    return false
                }
            }
            guard launched else { return }
            process.waitUntilExit()
            let succeeded = process.terminationStatus == 0
            await MainActor.run { self.startPlayer(at: output, succeeded: succeeded, request: request) }
        }
    }

    func pause() -> Bool {
        guard player?.isPlaying == true else { return false }
        player?.pause()
        paused = true
        return true
    }
    func resume() -> Bool {
        guard paused else { return false }
        player?.play()
        paused = false
        return true
    }
    func stop() -> Bool {
        guard isSpeaking else { return false }
        startupGate.cancel(requestID)
        renderer?.terminate()
        renderer = nil
        paused = false
        player?.stop()
        preparing = false
        finish(false)
        return true
    }

    private func startPlayer(at url: URL, succeeded: Bool, request: UUID) {
        guard requestID == request else {
            try? FileManager.default.removeItem(at: url)
            return
        }
        renderer = nil
        preparing = false
        guard succeeded else { finish(false); return }
        do {
            let audioPlayer = try AVAudioPlayer(contentsOf: url)
            audioPlayer.delegate = self
            player = audioPlayer
            audioPlayer.play()
        } catch { finish(false) }
    }

    func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) { finish(flag) }

    private func finish(_ completed: Bool) {
        guard let id = briefID else { return }
        let finishedRequest = requestID
        paused = false
        preparing = false
        player = nil
        if let url = audioURL { try? FileManager.default.removeItem(at: url) }
        audioURL = nil
        briefID = nil
        requestID = nil
        startupGate.cancel(finishedRequest)
        let callback = completion
        completion = nil
        callback?(id, completed)
    }
}

private enum InboxTab: Hashable {
    case inbox
    case history
}

@MainActor
final class InboxStore: ObservableObject {
    @Published private(set) var briefs: [InboxBrief] = []
    @Published private(set) var projects: [InboxProject] = []
    @Published private(set) var playback: PlaybackStatus?
    @Published private(set) var errorMessage: String?

    private let runtimeScript: String
    private let changeTokenPath: String
    private var inboxWatcher: DispatchSourceFileSystemObject?
    private var pendingRefresh: DispatchWorkItem?
    private let nativeSpeech = NativeSpeech()
    private var suppressedAutomaticBriefIDs = Set<Int>()

    init() {
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        runtimeScript = ProcessInfo.processInfo.environment["AGENT_VOICE_INBOX_HOME"]
            .map { "\($0)/agent-voice-inbox.py" }
            ?? "\(home)/.agent-voice-inbox/agent-voice-inbox.py"
        changeTokenPath = "\(home)/.agent-voice-inbox/inbox.changed"
        watchInboxChanges()
    }

    deinit {
        inboxWatcher?.cancel()
    }

    func refresh() {
        Task.detached { [runtimeScript] in
            do {
                let data = try Self.run(runtimeScript, ["inbox", "list", "--json"])
                let decoded = try JSONDecoder().decode([InboxBrief].self, from: data)
                let projectsData = try Self.run(runtimeScript, ["inbox", "projects", "--json"])
                let decodedProjects = try JSONDecoder().decode([InboxProject].self, from: projectsData)
                await MainActor.run {
                    self.briefs = decoded
                    self.projects = decodedProjects
                    self.playback = self.nativeSpeech.isSpeaking ? PlaybackStatus(paused: self.nativeSpeech.isPaused) : nil
                    self.errorMessage = nil
                    self.startNextAutomaticBrief()
                }
            } catch {
                await MainActor.run { self.errorMessage = error.localizedDescription }
            }
        }
    }

    func play(_ brief: InboxBrief) {
        guard playbackIsAllowed(for: brief, reportMute: true) else { return }
        suppressedAutomaticBriefIDs.remove(brief.id)
        startSpeech(brief)
    }

    func discard(_ brief: InboxBrief) {
        runAction(["inbox", "discard", "--id", String(brief.id)])
    }

    func controlPlayback(_ action: String) {
        switch action {
        case "pause":
            if nativeSpeech.pause() { playback = PlaybackStatus(paused: true) }
        case "resume":
            if nativeSpeech.resume() { playback = PlaybackStatus(paused: false) }
        default:
            _ = nativeSpeech.stop()
            playback = nil
        }
    }

    func setMode(project: String, mode: String) {
        projects = projects.map { item in
            item.path == project ? InboxProject(path: item.path, delivery_mode: mode) : item
        }
        runAction(["inbox", "set-mode", "--project", project, "--mode", mode])
    }

    func sendAllToInbox() {
        projects = projects.map { InboxProject(path: $0.path, delivery_mode: "inbox") }
        runAction(["inbox", "set-all-mode", "--mode", "inbox"])
    }

    func addProject() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        panel.message = "Select a project to enable Agent Voice Inbox."
        guard panel.runModal() == .OK, let url = panel.url else { return }
        let alert = NSAlert()
        alert.messageText = "Enable Agent Voice Inbox"
        alert.informativeText = "Choose which coding agents should receive a voice brief in this project."
        alert.addButton(withTitle: "Claude + Codex")
        alert.addButton(withTitle: "Claude")
        alert.addButton(withTitle: "Codex")
        alert.addButton(withTitle: "Cancel")
        let language = NSPopUpButton(frame: NSRect(x: 0, y: 0, width: 220, height: 26), pullsDown: false)
        language.addItems(withTitles: ["Portuguese (Brazil)", "English"])
        alert.accessoryView = language
        let response = alert.runModal()
        let agent: String
        switch response {
        case .alertFirstButtonReturn: agent = "all"
        case .alertSecondButtonReturn: agent = "claude"
        case .alertThirdButtonReturn: agent = "codex"
        default: return
        }
        let locale = language.indexOfSelectedItem == 1 ? "en" : "pt-BR"
        runAction(["enable", "--agent", agent, "--language", locale, "--path", url.path])
    }

    func mode(for project: String) -> String {
        projects.first(where: { $0.path == project })?.delivery_mode ?? "inbox"
    }

    private func runAction(_ arguments: [String]) {
        Task.detached { [runtimeScript] in
            do {
                _ = try Self.run(runtimeScript, arguments)
                await MainActor.run { self.refresh() }
            } catch {
                await MainActor.run { self.errorMessage = error.localizedDescription }
            }
        }
    }

    private func startSpeech(_ brief: InboxBrief) {
        guard !nativeSpeech.isSpeaking else { return }
        nativeSpeech.speak(brief) { [weak self] id, completed in
            guard let self else { return }
            if completed {
                self.runAction(["inbox", "mark-heard", "--id", String(id)])
                return
            }
            self.suppressedAutomaticBriefIDs.insert(id)
            self.playback = nil
            self.refresh()
        }
        playback = PlaybackStatus(paused: false)
    }

    private func startNextAutomaticBrief() {
        guard !nativeSpeech.isSpeaking else { return }
        if let brief = briefs.filter({
            $0.isUnread
                && $0.delivery_mode == "speak"
                && !suppressedAutomaticBriefIDs.contains($0.id)
                && playbackIsAllowed(for: $0, reportMute: false)
        }).last {
            startSpeech(brief)
        }
    }

    private func playbackIsAllowed(for brief: InboxBrief, reportMute: Bool) -> Bool {
        guard !ProviderMuteState.allowsPlayback(provider: brief.provider) else { return true }
        if reportMute {
            errorMessage = "\(brief.provider.capitalized) playback is muted. Unmute it before playing this brief."
        }
        return false
    }

    private func watchInboxChanges() {
        watchChangeToken(changeTokenPath, assign: { self.inboxWatcher = $0 })
    }

    private func watchChangeToken(
        _ path: String,
        assign: @escaping (DispatchSourceFileSystemObject?) -> Void
    ) {
        let tokenURL = URL(fileURLWithPath: path)
        try? FileManager.default.createDirectory(at: tokenURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        if !FileManager.default.fileExists(atPath: path) {
            FileManager.default.createFile(atPath: path, contents: Data())
        }

        let fileDescriptor = open(path, O_EVTONLY)
        guard fileDescriptor >= 0 else { return }
        let watcher = DispatchSource.makeFileSystemObjectSource(
            fileDescriptor: fileDescriptor,
            eventMask: [.write, .attrib, .rename, .delete, .revoke],
            queue: .main
        )
        watcher.setEventHandler { [weak self, weak watcher] in
            guard let self, let watcher else { return }
            let events = watcher.data
            if events.contains(.rename) || events.contains(.delete) || events.contains(.revoke) {
                watcher.cancel()
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {
                    self.watchChangeToken(path, assign: assign)
                }
            }
            self.scheduleRefresh()
        }
        watcher.setCancelHandler { close(fileDescriptor) }
        assign(watcher)
        watcher.resume()
    }

    private func scheduleRefresh() {
        pendingRefresh?.cancel()
        let workItem = DispatchWorkItem { [weak self] in self?.refresh() }
        pendingRefresh = workItem
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15, execute: workItem)
    }

    nonisolated private static func run(_ script: String, _ arguments: [String]) throws -> Data {
        let process = Process()
        let output = Pipe()
        let standardError = Pipe()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        process.arguments = ["python3", script] + arguments
        process.standardOutput = output
        process.standardError = standardError
        try process.run()

        let group = DispatchGroup()
        let stdout = ProcessOutput()
        let stderr = ProcessOutput()
        group.enter()
        DispatchQueue.global(qos: .userInitiated).async {
            stdout.set(output.fileHandleForReading.readDataToEndOfFile())
            group.leave()
        }
        group.enter()
        DispatchQueue.global(qos: .userInitiated).async {
            stderr.set(standardError.fileHandleForReading.readDataToEndOfFile())
            group.leave()
        }
        process.waitUntilExit()
        group.wait()
        guard process.terminationStatus == 0 else {
            let detail = String(data: stderr.value, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines)
            throw NSError(
                domain: "AgentVoiceInbox",
                code: Int(process.terminationStatus),
                userInfo: [NSLocalizedDescriptionKey: detail?.isEmpty == false ? detail! : "The local inbox command failed."]
            )
        }
        return stdout.value
    }
}

private final class ProcessOutput: @unchecked Sendable {
    private let lock = NSLock()
    private var data = Data()

    func set(_ data: Data) {
        lock.lock()
        self.data = data
        lock.unlock()
    }

    var value: Data {
        lock.lock()
        defer { lock.unlock() }
        return data
    }
}

struct InboxView: View {
    @EnvironmentObject private var store: InboxStore
    let openPersistentWindow: (() -> Void)?
    let openProjectManager: (() -> Void)?
    let isStandalone: Bool
    @State private var selectedTab: InboxTab = .inbox

    private var inboxBriefs: [InboxBrief] {
        store.briefs.filter(\.isUnread)
    }

    private var historyBriefs: [InboxBrief] {
        store.briefs.filter { !$0.isUnread }
    }

    init(
        openPersistentWindow: (() -> Void)? = nil,
        openProjectManager: (() -> Void)? = nil,
        isStandalone: Bool = false
    ) {
        self.openPersistentWindow = openPersistentWindow
        self.openProjectManager = openProjectManager
        self.isStandalone = isStandalone
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("Agent Voice Inbox").font(.headline)
                Spacer()
                if let openPersistentWindow {
                    Button("Open window") { openPersistentWindow() }
                }
                if let openProjectManager {
                    Button("Projects") { openProjectManager() }
                }
                Button("Refresh") { store.refresh() }
            }

            if let playback = store.playback {
                HStack(spacing: 8) {
                    Label(playback.paused ? "Audio paused" : "Audio playing", systemImage: playback.paused ? "pause.circle.fill" : "speaker.wave.2.circle.fill")
                        .foregroundStyle(playback.paused ? .orange : .blue)
                    Spacer()
                    Button(playback.paused ? "Resume" : "Pause") {
                        store.controlPlayback(playback.paused ? "resume" : "pause")
                    }
                    Button("Stop", role: .destructive) { store.controlPlayback("stop") }
                }
                .font(.caption)
                .padding(8)
                .background(.quaternary, in: RoundedRectangle(cornerRadius: 8))
            }

            if let error = store.errorMessage {
                Text(error).foregroundStyle(.red).font(.caption)
            }

            TabView(selection: $selectedTab) {
                BriefList(
                    briefs: inboxBriefs,
                    emptyTitle: "Inbox is clear",
                    emptyDescription: "New briefs from enabled projects appear here.",
                    store: store
                )
                .tabItem { Label("Inbox (\(inboxBriefs.count))", systemImage: "tray") }
                .tag(InboxTab.inbox)

                BriefList(
                    briefs: historyBriefs,
                    emptyTitle: "No recent history",
                    emptyDescription: "Briefs move here after you play them.",
                    store: store
                )
                .tabItem { Label("History", systemImage: "clock") }
                .tag(InboxTab.history)
            }
            .frame(minHeight: 260)

        }
        .padding()
        .frame(
            minWidth: 460,
            idealWidth: isStandalone ? 620 : 460,
            maxWidth: isStandalone ? nil : 460,
            minHeight: 520,
            idealHeight: isStandalone ? 680 : 520,
            maxHeight: isStandalone ? nil : 520
        )
        .task { store.refresh() }
    }
}

private struct ProjectsView: View {
    @EnvironmentObject private var store: InboxStore

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("Projects").font(.headline)
                Spacer()
                Button("Enable project…") { store.addProject() }
                Button("Refresh") { store.refresh() }
            }

            if store.projects.isEmpty {
                ContentUnavailableView(
                    "No configured projects",
                    systemImage: "folder",
                    description: Text("Enable a project to create its Claude and/or Codex instruction block.")
                )
            } else {
                List(store.projects) { project in
                    HStack {
                        Text(project.name).lineLimit(1)
                        Spacer()
                        Picker("Delivery", selection: Binding(
                            get: { store.mode(for: project.path) },
                            set: { store.setMode(project: project.path, mode: $0) }
                        )) {
                            Text("Speak").tag("speak")
                            Text("Inbox").tag("inbox")
                        }
                        .labelsHidden()
                        .pickerStyle(.segmented)
                        .frame(width: 150)
                    }
                }
            }

            Divider()
            HStack {
                Text("Send all projects to Inbox to stop immediate playback.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Spacer()
                Button("Send All to Inbox") { store.sendAllToInbox() }
            }
        }
        .padding()
        .frame(minWidth: 460, minHeight: 360)
        .task { store.refresh() }
    }
}

private struct BriefList: View {
    let briefs: [InboxBrief]
    let emptyTitle: String
    let emptyDescription: String
    @ObservedObject var store: InboxStore

    var body: some View {
        if briefs.isEmpty {
            ContentUnavailableView(emptyTitle, systemImage: "tray", description: Text(emptyDescription))
        } else {
            List(briefs) { brief in
                BriefRow(brief: brief, store: store)
            }
        }
    }
}

private struct BriefRow: View {
    let brief: InboxBrief
    @ObservedObject var store: InboxStore
    @State private var isExpanded = false

    private var canExpand: Bool {
        brief.body.count > 180
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(brief.projectName).font(.subheadline).bold()
                Text(brief.provider.capitalized).foregroundStyle(.secondary)
                Text(brief.createdAtText).foregroundStyle(.secondary).font(.caption)
                Spacer()
                if brief.isUnread { Text("New").foregroundStyle(.blue) }
            }
            Text(brief.body).lineLimit(isExpanded ? nil : 3)
            HStack {
                Button("Play") { store.play(brief) }
                Button("Discard", role: .destructive) { store.discard(brief) }
                if canExpand {
                    Button(isExpanded ? "Show less" : "Show more") { isExpanded.toggle() }
                }
                Spacer()
                Text(brief.kind.capitalized).foregroundStyle(.secondary).font(.caption)
            }
        }
        .padding(.vertical, 4)
    }
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    private let store = InboxStore()
    private let popover = NSPopover()
    private let popoverSize = NSSize(width: 460, height: 520)
    private var statusItem: NSStatusItem?
    private var inboxWindow: NSWindow?
    private var projectsWindow: NSWindow?
    private var subscriptions = Set<AnyCancellable>()

    func applicationDidFinishLaunching(_ notification: Notification) {
        popover.behavior = .transient
        popover.contentSize = popoverSize
        popover.contentViewController = NSHostingController(
            rootView: InboxView(
                openPersistentWindow: { [weak self] in self?.showInboxWindow() },
                openProjectManager: { [weak self] in self?.showProjectsWindow() }
            )
            .environmentObject(store)
        )

        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.target = self
        item.button?.action = #selector(handleStatusItemClick(_:))
        item.button?.sendAction(on: [.leftMouseUp, .rightMouseUp])
        item.button?.imagePosition = .imageOnly
        item.button?.toolTip = "Agent Voice Inbox"
        statusItem = item

        store.$briefs
            .receive(on: RunLoop.main)
            .sink { [weak self] briefs in self?.updateStatusIcon(unreadCount: briefs.filter(\.isUnread).count) }
            .store(in: &subscriptions)
        updateStatusIcon(unreadCount: 0)
        store.refresh()
    }

    @objc private func handleStatusItemClick(_ sender: NSStatusBarButton) {
        if NSApp.currentEvent?.type == .rightMouseUp {
            showContextMenu(from: sender)
            return
        }
        guard let button = statusItem?.button else { return }
        if popover.isShown {
            popover.performClose(nil)
        } else {
            popover.contentSize = popoverSize
            popover.contentViewController?.preferredContentSize = popoverSize
            popover.show(relativeTo: button.bounds, of: button, preferredEdge: .minY)
        }
    }

    private func showContextMenu(from button: NSStatusBarButton) {
        let menu = NSMenu()
        menu.addItem(withTitle: "Open Inbox Window", action: #selector(openInboxWindowFromMenu), keyEquivalent: "")
        menu.addItem(withTitle: "Manage Projects…", action: #selector(openProjectsWindowFromMenu), keyEquivalent: "")
        menu.addItem(.separator())
        menu.addItem(withTitle: "Send All Projects to Inbox", action: #selector(sendAllProjectsToInbox), keyEquivalent: "")
        menu.addItem(.separator())
        menu.addItem(withTitle: "Quit Agent Voice Inbox", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        for item in menu.items where item.action != #selector(NSApplication.terminate(_:)) {
            item.target = self
        }
        menu.popUp(positioning: nil, at: NSPoint(x: 0, y: button.bounds.height), in: button)
    }

    @objc private func openInboxWindowFromMenu() {
        showInboxWindow()
    }

    @objc private func openProjectsWindowFromMenu() {
        showProjectsWindow()
    }

    @objc private func sendAllProjectsToInbox() {
        store.sendAllToInbox()
    }

    private func showInboxWindow() {
        if let inboxWindow {
            inboxWindow.makeKeyAndOrderFront(nil)
        } else {
            let controller = NSHostingController(
                rootView: InboxView(
                    openProjectManager: { [weak self] in self?.showProjectsWindow() },
                    isStandalone: true
                )
                .environmentObject(store)
            )
            let window = NSWindow(contentViewController: controller)
            window.title = "Agent Voice Inbox"
            window.styleMask = [.titled, .closable, .miniaturizable, .resizable]
            window.setContentSize(NSSize(width: 620, height: 680))
            window.minSize = NSSize(width: 460, height: 520)
            window.contentMinSize = NSSize(width: 460, height: 520)
            window.contentMaxSize = NSSize(width: 760, height: 800)
            window.maxSize = maximumWindowSize(for: window)
            window.setFrameAutosaveName("AgentVoiceInboxWindowV3")
            window.isReleasedWhenClosed = false
            window.center()
            constrainWindowToVisibleFrame(window)
            inboxWindow = window
            window.makeKeyAndOrderFront(nil)
        }
        popover.performClose(nil)
        NSApp.activate(ignoringOtherApps: true)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            guard let self, let window = self.inboxWindow else { return }
            window.maxSize = self.maximumWindowSize(for: window)
            self.constrainWindowToVisibleFrame(window)
        }
    }

    private func showProjectsWindow() {
        if let projectsWindow {
            projectsWindow.makeKeyAndOrderFront(nil)
        } else {
            let controller = NSHostingController(rootView: ProjectsView().environmentObject(store))
            let window = NSWindow(contentViewController: controller)
            window.title = "Agent Voice Inbox Projects"
            window.styleMask = [.titled, .closable, .miniaturizable, .resizable]
            window.setContentSize(NSSize(width: 520, height: 440))
            window.minSize = NSSize(width: 460, height: 360)
            window.contentMinSize = NSSize(width: 460, height: 360)
            window.contentMaxSize = NSSize(width: 760, height: 720)
            window.maxSize = maximumWindowSize(for: window)
            window.setFrameAutosaveName("AgentVoiceInboxProjectsWindowV3")
            window.isReleasedWhenClosed = false
            window.center()
            constrainWindowToVisibleFrame(window)
            projectsWindow = window
            window.makeKeyAndOrderFront(nil)
        }
        popover.performClose(nil)
        NSApp.activate(ignoringOtherApps: true)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { [weak self] in
            guard let self, let window = self.projectsWindow else { return }
            window.maxSize = self.maximumWindowSize(for: window)
            self.constrainWindowToVisibleFrame(window)
        }
    }

    private func constrainWindowToVisibleFrame(_ window: NSWindow) {
        guard let screen = window.screen ?? NSScreen.main else { return }
        let visible = screen.visibleFrame.insetBy(dx: 16, dy: 16)
        var frame = window.frame
        frame.size.width = min(max(frame.width, window.minSize.width), visible.width)
        frame.size.height = min(max(frame.height, window.minSize.height), visible.height)
        frame.origin.x = min(max(frame.origin.x, visible.minX), visible.maxX - frame.width)
        frame.origin.y = min(max(frame.origin.y, visible.minY), visible.maxY - frame.height)
        window.setFrame(frame, display: true)
    }

    private func maximumWindowSize(for window: NSWindow) -> NSSize {
        guard let screen = window.screen ?? NSScreen.main else {
            return NSSize(width: 1_200, height: 900)
        }
        let visible = screen.visibleFrame.insetBy(dx: 16, dy: 16)
        return visible.size
    }

    private func updateStatusIcon(unreadCount: Int) {
        statusItem?.button?.image = statusImage(unreadCount: unreadCount)
        statusItem?.button?.setAccessibilityLabel(
            unreadCount > 0 ? "Agent Voice Inbox, \(unreadCount) unread briefs" : "Agent Voice Inbox"
        )
    }

    private func statusImage(unreadCount: Int) -> NSImage {
        let image = NSImage(size: NSSize(width: 23, height: 20))
        image.lockFocus()

        if let iconURL = Bundle.main.url(forResource: "AppIcon", withExtension: "icns"),
           let appIcon = NSImage(contentsOf: iconURL) {
            appIcon.draw(in: NSRect(x: 0, y: 1, width: 19, height: 19))
        }

        if unreadCount > 0 {
            let badgeFrame = NSRect(x: 14, y: 0, width: 8, height: 8)
            NSColor.systemRed.setFill()
            NSBezierPath(ovalIn: badgeFrame).fill()
            let border = NSBezierPath(ovalIn: badgeFrame)
            border.lineWidth = 1
            NSColor.white.setStroke()
            border.stroke()
        }

        image.unlockFocus()
        image.isTemplate = false
        return image
    }
}

@main
struct AgentVoiceInboxApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate

    var body: some Scene {
        Settings { EmptyView() }
    }
}
