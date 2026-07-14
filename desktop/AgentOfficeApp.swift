import AppKit
import WebKit

final class OfficeViewController: NSViewController, WKNavigationDelegate {
    private let officeURL = URL(string: "http://127.0.0.1:8765/?native=1&build=20260713-12")!
    private var webView: WKWebView!
    private var attempts = 0

    override func loadView() {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .default()
        webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = self
        webView.setValue(false, forKey: "drawsBackground")
        view = webView
    }

    override func viewDidAppear() {
        super.viewDidAppear()
        loadOffice()
    }

    private func loadOffice() {
        webView.load(URLRequest(url: officeURL, cachePolicy: .reloadIgnoringLocalCacheData))
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        retryIfNeeded()
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        retryIfNeeded()
    }

    private func retryIfNeeded() {
        guard attempts < 30 else { return }
        attempts += 1
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { [weak self] in
            self?.loadOffice()
        }
    }
}

@main
final class AgentOfficeApp: NSObject, NSApplicationDelegate {
    private var window: NSWindow!
    private var serverProcess: Process?
    private var logHandle: FileHandle?

    static func main() {
        let app = NSApplication.shared
        let delegate = AgentOfficeApp()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        installMenu()
        startServerIfNeeded()

        let controller = OfficeViewController()
        window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1420, height: 860),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "Agent Office"
        window.titlebarAppearsTransparent = false
        window.titleVisibility = .visible
        window.isMovableByWindowBackground = false
        window.backgroundColor = NSColor(calibratedRed: 0.04, green: 0.06, blue: 0.10, alpha: 1)
        window.contentMinSize = NSSize(width: 980, height: 680)
        window.collectionBehavior.insert(.fullScreenPrimary)
        window.tabbingMode = .disallowed
        window.setFrameAutosaveName("AgentOfficeMainWindow")
        window.contentViewController = controller
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    func applicationWillTerminate(_ notification: Notification) {
        if let process = serverProcess, process.isRunning {
            process.terminate()
        }
        try? logHandle?.close()
    }

    private func installMenu() {
        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Agent Office 정보", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Agent Office 종료", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu

        let windowItem = NSMenuItem()
        mainMenu.addItem(windowItem)
        let windowMenu = NSMenu(title: "윈도우")
        windowMenu.addItem(withTitle: "최소화", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        windowMenu.addItem(withTitle: "확대/복원", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        windowMenu.addItem(NSMenuItem.separator())
        let fullScreen = windowMenu.addItem(withTitle: "전체 화면 시작/종료", action: #selector(NSWindow.toggleFullScreen(_:)), keyEquivalent: "f")
        fullScreen.keyEquivalentModifierMask = [.command, .control]
        windowItem.submenu = windowMenu
        NSApp.windowsMenu = windowMenu
        NSApp.mainMenu = mainMenu
    }

    private func startServerIfNeeded() {
        let probe = Process()
        probe.executableURL = URL(fileURLWithPath: "/usr/bin/curl")
        probe.arguments = ["-fsS", "--max-time", "0.5", "http://127.0.0.1:8765/api/health"]
        probe.standardOutput = FileHandle.nullDevice
        probe.standardError = FileHandle.nullDevice
        try? probe.run()
        probe.waitUntilExit()
        guard probe.terminationStatus != 0 else { return }

        let executable = Bundle.main.executableURL!
        let projectRoot = executable
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
            .deletingLastPathComponent()
        let runScript = projectRoot.appendingPathComponent("scripts/run.sh")
        guard FileManager.default.fileExists(atPath: runScript.path) else { return }

        let logURL = FileManager.default.temporaryDirectory.appendingPathComponent("agent-office-app.log")
        FileManager.default.createFile(atPath: logURL.path, contents: nil)
        logHandle = try? FileHandle(forWritingTo: logURL)
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/zsh")
        process.arguments = [runScript.path]
        process.currentDirectoryURL = projectRoot
        process.standardOutput = logHandle
        process.standardError = logHandle
        try? process.run()
        serverProcess = process
    }
}
