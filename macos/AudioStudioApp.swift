import Cocoa
import UserNotifications
import WebKit

/// Mac window for the local Audio Studio server.
/// The server stays on this machine. Quitting the app stops a server this app started or adopted.

/// A color that follows the system appearance, matching the desk's light and dark tokens.
private func themed(light: NSColor, dark: NSColor) -> NSColor {
    NSColor(name: nil) { appearance in
        appearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua ? dark : light
    }
}

private let wall = themed(
    light: NSColor(srgbRed: 0.890, green: 0.912, blue: 0.935, alpha: 1),
    dark: NSColor(srgbRed: 0.094, green: 0.106, blue: 0.122, alpha: 1))
private let ink = themed(
    light: NSColor(srgbRed: 0.133, green: 0.163, blue: 0.199, alpha: 1),
    dark: NSColor(srgbRed: 0.905, green: 0.918, blue: 0.933, alpha: 1))
private let signal = NSColor(srgbRed: 0.798, green: 0.278, blue: 0.237, alpha: 1)
private let failure = themed(
    light: NSColor(srgbRed: 0.55, green: 0.22, blue: 0.18, alpha: 1),
    dark: NSColor(srgbRed: 0.95, green: 0.55, blue: 0.5, alpha: 1))

/// The strip under the transparent title bar. The web view would take these
/// clicks, so this view sits on top of it and moves the window instead. The page
/// keeps that strip free of controls (only the "Audio Studio" label sits there).
final class DragStrip: NSView {
    override var mouseDownCanMoveWindow: Bool { true }

    override func mouseDown(with event: NSEvent) {
        guard let window else { return }
        if event.clickCount == 2 {
            // Follow System Settings > Desktop & Dock > "Double-click a window's title bar to".
            switch UserDefaults.standard.string(forKey: "AppleActionOnDoubleClick") {
            case "Minimize": window.performMiniaturize(nil)
            case "None": break
            default: window.performZoom(nil)
            }
            return
        }
        window.performDrag(with: event)
    }
}

private enum PortState {
    case free
    case studio
    case busy
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, WKDownloadDelegate {
    private var window: NSWindow!
    private var statusLabel: NSTextField?
    private var webView: WKWebView?
    private var server: Process?
    private var serverPID: Int32 = 0
    private var ownsServer = false
    private var studioPort = 0
    private var logHandle: FileHandle?
    /// The log is appended to on every launch; start over once it grows past this.
    private let logLimit: UInt64 = 5 * 1024 * 1024
    private let logURL = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Logs/Audio Studio.log")

    func applicationDidFinishLaunching(_ notification: Notification) {
        installMenu()
        buildWindow()
        NSApp.activate(ignoringOtherApps: true)
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            self?.boot()
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    func applicationWillTerminate(_ notification: Notification) {
        stopServer()
    }

    func applicationDidBecomeActive(_ notification: Notification) {
        NSApp.dockTile.badgeLabel = nil
    }

    private func installMenu() {
        let main = NSMenu()

        let appItem = NSMenuItem()
        main.addItem(appItem)
        let appMenu = NSMenu()
        appItem.submenu = appMenu
        appMenu.addItem(withTitle: "About Audio Studio", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Hide Audio Studio", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(withTitle: "Hide Others", action: #selector(NSApplication.hideOtherApplications(_:)), keyEquivalent: "h")
            .keyEquivalentModifierMask = [.command, .option]
        appMenu.addItem(withTitle: "Quit Audio Studio", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")

        let editItem = NSMenuItem()
        main.addItem(editItem)
        let edit = NSMenu(title: "Edit")
        editItem.submenu = edit
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")

        NSApp.mainMenu = main
    }

    private func buildWindow() {
        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1180, height: 820),
            styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
            backing: .buffered,
            defer: false)
        window.title = "Audio Studio"
        // The page draws under a transparent title bar, so the window reads as one surface.
        window.titleVisibility = .hidden
        window.minSize = NSSize(width: 320, height: 640)
        window.titlebarAppearsTransparent = true
        window.backgroundColor = wall
        window.titlebarSeparatorStyle = .none
        window.isReleasedWhenClosed = false
        _ = window.setFrameAutosaveName("AudioStudioMain")
        placeOnScreen(window)

        let container = NSView(frame: window.contentView?.bounds ?? .zero)
        container.wantsLayer = true
        window.effectiveAppearance.performAsCurrentDrawingAppearance {
            container.layer?.backgroundColor = wall.cgColor
        }

        let mark = NSView()
        mark.wantsLayer = true
        mark.layer?.backgroundColor = signal.cgColor
        mark.layer?.cornerRadius = 8
        mark.translatesAutoresizingMaskIntoConstraints = false

        let label = NSTextField(wrappingLabelWithString: "Opening the studio…")
        label.font = NSFont.systemFont(ofSize: 17, weight: .medium)
        label.textColor = ink
        label.alignment = .center
        label.maximumNumberOfLines = 8
        label.preferredMaxLayoutWidth = 460
        label.translatesAutoresizingMaskIntoConstraints = false
        container.addSubview(mark)
        container.addSubview(label)
        NSLayoutConstraint.activate([
            mark.centerXAnchor.constraint(equalTo: container.centerXAnchor),
            mark.centerYAnchor.constraint(equalTo: container.centerYAnchor, constant: -22),
            mark.widthAnchor.constraint(equalToConstant: 16),
            mark.heightAnchor.constraint(equalToConstant: 16),
            label.centerXAnchor.constraint(equalTo: container.centerXAnchor),
            label.topAnchor.constraint(equalTo: mark.bottomAnchor, constant: 16),
            label.widthAnchor.constraint(lessThanOrEqualToConstant: 480),
        ])
        window.contentView = container
        window.makeKeyAndOrderFront(nil)
        self.window = window
        self.statusLabel = label
    }

    /// Keep the window on a display. A restored frame can sit off every screen.
    private func placeOnScreen(_ window: NSWindow) {
        let onScreen = NSScreen.screens.contains { $0.visibleFrame.intersects(window.frame) }
        guard !onScreen, let visible = NSScreen.main?.visibleFrame else { return }
        let width = min(window.frame.width, visible.width - 40)
        let height = min(window.frame.height, visible.height - 40)
        window.setFrame(NSRect(
            x: visible.midX - width / 2,
            y: visible.midY - height / 2,
            width: width,
            height: height), display: true)
    }

    private func boot() {
        guard let repo = locateRepo() else {
            fail("Audio Studio could not find its studio folder.\n\nExpected the app beside the project, or the folder recorded when the app was built.")
            return
        }
        let binary = repo.appendingPathComponent(".venv/bin/audio-studio-mcp")
        guard FileManager.default.isExecutableFile(atPath: binary.path) else {
            fail("The studio program is missing.\n\n\(binary.path)")
            return
        }

        var chosen: Int?
        for port in 8787...8796 {
            switch probe(port) {
            case .studio:
                // Someone else started this studio (Terminal, another app). Use it,
                // but leave it running when this app quits.
                chosen = port
            case .free:
                if startServer(binary: binary, repo: repo, port: port) {
                    chosen = port
                }
            case .busy:
                continue
            }
            if chosen != nil { break }
        }

        guard let port = chosen else {
            fail("Audio Studio could not start on this Mac.\n\nSee \(logURL.path)")
            return
        }

        if !waitUntilReady(port) {
            let tail = logTail()
            fail("The studio did not open.\n\n\(tail)")
            return
        }

        DispatchQueue.main.async { [weak self] in
            self?.showStudio(port: port)
        }
    }

    private func locateRepo() -> URL? {
        let beside = Bundle.main.bundleURL.deletingLastPathComponent()
        if studioExists(beside) { return beside }
        if let recorded = Bundle.main.object(forInfoDictionaryKey: "AudioStudioRepo") as? String {
            let url = URL(fileURLWithPath: recorded)
            if studioExists(url) { return url }
        }
        return nil
    }

    private func studioExists(_ root: URL) -> Bool {
        FileManager.default.isExecutableFile(atPath: root.appendingPathComponent(".venv/bin/audio-studio-mcp").path)
    }

    private func probe(_ port: Int) -> PortState {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 0.8
        config.waitsForConnectivity = false
        let session = URLSession(configuration: config)
        let gate = DispatchSemaphore(value: 0)
        var state = PortState.free
        guard let url = URL(string: "http://127.0.0.1:\(port)/") else { return .busy }
        session.dataTask(with: url) { data, response, error in
            defer { gate.signal() }
            if let error = error as NSError? {
                let refused = error.code == NSURLErrorCannotConnectToHost || error.code == NSURLErrorNetworkConnectionLost
                state = refused ? .free : .busy
                return
            }
            if let data, let text = String(data: data, encoding: .utf8), text.contains("<title>Audio Studio</title>") {
                state = .studio
            } else if response != nil {
                state = .busy
            }
        }.resume()
        _ = gate.wait(timeout: .now() + 1.2)
        session.invalidateAndCancel()
        return state
    }

    private func startServer(binary: URL, repo: URL, port: Int) -> Bool {
        let proc = Process()
        proc.executableURL = binary
        proc.arguments = ["--ui", String(port), "--no-browser"]
        proc.currentDirectoryURL = repo
        var env = ProcessInfo.processInfo.environment
        env["PYTHONUNBUFFERED"] = "1"
        let path = env["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin"
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + path
        proc.environment = env
        do {
            let handle = try openLog()
            proc.standardOutput = handle
            proc.standardError = handle
            try proc.run()
        } catch {
            return false
        }
        server = proc
        serverPID = proc.processIdentifier
        ownsServer = true
        return true
    }

    private func waitUntilReady(_ port: Int) -> Bool {
        let deadline = Date().addingTimeInterval(25)
        while Date() < deadline {
            if probe(port) == .studio { return true }
            if let server, !server.isRunning { return false }
            Thread.sleep(forTimeInterval: 0.2)
        }
        return probe(port) == .studio
    }

    private func showStudio(port: Int) {
        studioPort = port
        let config = WKWebViewConfiguration()
        config.mediaTypesRequiringUserActionForPlayback = []
        let content = WKUserContentController()
        content.add(self, name: "pickSave")
        content.add(self, name: "notify")
        content.add(self, name: "theme")
        // Tell the page it is inside the app and how tall the title bar is, before
        // the first paint, so its header leaves room for the traffic lights.
        let titlebar = Int((window.frame.height - window.contentLayoutRect.height).rounded())
        let setup = """
        document.documentElement.classList.add('is-mac-app');
        document.documentElement.style.setProperty('--titlebar', '\(max(titlebar, 28))px');
        """
        content.addUserScript(WKUserScript(source: setup, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        config.userContentController = content
        let webView = WKWebView(frame: window.contentView?.bounds ?? .zero, configuration: config)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.allowsMagnification = false
        webView.allowsBackForwardNavigationGestures = false
        webView.underPageBackgroundColor = wall
        webView.autoresizingMask = [.width, .height]
        let root = NSView(frame: window.contentView?.bounds ?? .zero)
        root.autoresizingMask = [.width, .height]
        webView.frame = root.bounds
        root.addSubview(webView)
        let stripHeight = CGFloat(max(titlebar, 28))
        let strip = DragStrip(frame: NSRect(x: 0, y: root.bounds.height - stripHeight,
                                            width: root.bounds.width, height: stripHeight))
        strip.autoresizingMask = [.width, .minYMargin]
        root.addSubview(strip)
        window.contentView = root
        self.webView = webView
        placeOnScreen(window)
        window.makeKeyAndOrderFront(nil)
        if let url = URL(string: "http://127.0.0.1:\(port)/") {
            webView.load(URLRequest(url: url))
        }
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "theme" {
            let choice = message.body as? String
            DispatchQueue.main.async { [weak self] in
                switch choice {
                case "light": self?.window.appearance = NSAppearance(named: .aqua)
                case "dark": self?.window.appearance = NSAppearance(named: .darkAqua)
                default: self?.window.appearance = nil
                }
            }
            return
        }
        if message.name == "notify", let body = message.body as? [String: Any] {
            notify(title: body["title"] as? String ?? "Audio Studio", body: body["body"] as? String ?? "")
            return
        }
        guard message.name == "pickSave",
              let body = message.body as? [String: Any],
              let id = body["id"] as? String else { return }
        let suggested = ((body["name"] as? String) ?? "export.wav")
            .replacingOccurrences(of: "/", with: "-")
            .replacingOccurrences(of: ":", with: "-")
        DispatchQueue.main.async { [weak self] in
            guard let self else { return }
            let panel = NSSavePanel()
            panel.canCreateDirectories = true
            panel.title = "Download"
            panel.prompt = "Download"
            panel.message = "Choose a folder for this file."
            panel.nameFieldStringValue = suggested
            panel.beginSheetModal(for: self.window) { response in
                let path = response == .OK ? panel.url?.path : nil
                self.resolveSavePick(id: id, path: path)
            }
        }
    }

    /// A finished job while the app is in the background: badge, bounce once, and a notification.
    private func notify(title: String, body: String) {
        DispatchQueue.main.async {
            guard !NSApp.isActive else { return }
            NSApp.dockTile.badgeLabel = "1"
            NSApp.requestUserAttention(.informationalRequest)
            let center = UNUserNotificationCenter.current()
            center.requestAuthorization(options: [.alert, .sound]) { granted, _ in
                guard granted else { return }
                let content = UNMutableNotificationContent()
                content.title = title
                content.body = body
                content.sound = .default
                center.add(UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: nil))
            }
        }
    }

    private func resolveSavePick(id: String, path: String?) {
        let payload: [String: String] = ["id": id, "path": path ?? ""]
        guard let data = try? JSONSerialization.data(withJSONObject: payload),
              let json = String(data: data, encoding: .utf8) else { return }
        webView?.evaluateJavaScript("window.__resolveSavePick && window.__resolveSavePick(\(json))")
    }

    private func isStudio(_ url: URL?) -> Bool {
        guard let url, let host = url.host else { return false }
        return url.scheme == "http" && ["127.0.0.1", "localhost"].contains(host) && url.port == studioPort
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if navigationAction.shouldPerformDownload {
            decisionHandler(.download)
            return
        }
        guard navigationAction.targetFrame?.isMainFrame != false else {
            decisionHandler(.allow)
            return
        }
        if isStudio(navigationAction.request.url) {
            decisionHandler(.allow)
            return
        }
        // Links that leave the studio open in the default browser instead of
        // replacing the desk.
        if let url = navigationAction.request.url, ["http", "https"].contains(url.scheme ?? "") {
            NSWorkspace.shared.open(url)
        }
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationResponse: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        // A raw audio file in the main frame would replace the desk: save it instead.
        let mime = navigationResponse.response.mimeType ?? ""
        if navigationResponse.isForMainFrame && (mime.hasPrefix("audio/") || !navigationResponse.canShowMIMEType) {
            decisionHandler(.download)
        } else {
            decisionHandler(.allow)
        }
    }

    /// The page's file inputs (Import audio, Import prompts) open a native panel.
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        panel.beginSheetModal(for: window) { response in
            completionHandler(response == .OK ? panel.urls : nil)
        }
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.canCreateDirectories = true
        panel.title = "Save"
        panel.prompt = "Save"
        panel.nameFieldStringValue = suggestedFilename
        panel.beginSheetModal(for: window) { result in
            guard result == .OK, let url = panel.url else {
                completionHandler(nil)
                return
            }
            // The panel already asked before replacing a file; WebKit will not
            // write over one, so clear the way.
            try? FileManager.default.removeItem(at: url)
            completionHandler(url)
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        let alert = NSAlert()
        alert.messageText = "The file was not saved."
        alert.informativeText = error.localizedDescription
        alert.beginSheetModal(for: window)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        fail("The studio window could not load.\n\n\(error.localizedDescription)")
    }

    private func fail(_ message: String) {
        DispatchQueue.main.async { [weak self] in
            self?.statusLabel?.stringValue = message
            self?.statusLabel?.textColor = failure
            NSApp.requestUserAttention(.criticalRequest)
        }
    }

    private func stopServer() {
        guard ownsServer, serverPID > 0 else { return }
        let pid = serverPID
        ownsServer = false
        serverPID = 0
        if let server, server.isRunning {
            server.terminate()
        } else {
            kill(pid, SIGTERM)
        }
        let deadline = Date().addingTimeInterval(2)
        while Date() < deadline {
            if kill(pid, 0) != 0 { return }
            Thread.sleep(forTimeInterval: 0.05)
        }
        kill(pid, SIGKILL)
    }

    private func openLog() throws -> FileHandle {
        if let logHandle { return logHandle }
        let folder = logURL.deletingLastPathComponent()
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let size = (try? FileManager.default.attributesOfItem(atPath: logURL.path)[.size] as? UInt64) ?? 0
        if size > logLimit {
            try? FileManager.default.removeItem(at: logURL)
        }
        if !FileManager.default.fileExists(atPath: logURL.path) {
            FileManager.default.createFile(atPath: logURL.path, contents: nil)
        }
        let handle = try FileHandle(forWritingTo: logURL)
        try handle.seekToEnd()
        if let stamp = "\n--- \(ISO8601DateFormatter().string(from: Date())) ---\n".data(using: .utf8) {
            try handle.write(contentsOf: stamp)
        }
        logHandle = handle
        return handle
    }

    private func logTail() -> String {
        guard let data = try? Data(contentsOf: logURL) else { return logURL.path }
        let text = String(data: data.suffix(1200), encoding: .utf8) ?? ""
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

let appDelegate = AppDelegate()
let application = NSApplication.shared
application.setActivationPolicy(.regular)
application.delegate = appDelegate
application.run()
