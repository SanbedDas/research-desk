// Research Desk.app: a native window around the local Research Desk server (127.0.0.1:<port>).
// Built by install.sh with: swiftc -O -swift-version 5 ResearchDesk.swift -o "Research Desk"
// The server address comes from the RDURL key in the app's Info.plist.
import AppKit
import WebKit

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate,
                         WKScriptMessageHandlerWithReply {
    var window: NSWindow!
    var web: WKWebView!
    let home = URL(string: Bundle.main.object(forInfoDictionaryKey: "RDURL") as? String ?? "http://127.0.0.1:8780")!
    var retries = 0
    var pendingPDFs: [URL] = []  // PDFs Finder handed over before the window existed

    func applicationDidFinishLaunching(_ note: Notification) {
        applyTheme(UserDefaults.standard.string(forKey: "theme") ?? "system")  // light, dark or follow the system
        buildMenu()

        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()  // keeps localStorage (remembered toggles, views) between launches
        config.preferences.isElementFullscreenEnabled = true
        // window.webkit.messageHandlers.rd: native helpers for the pages (a folder chooser for saving files)
        config.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "rd")
        web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsBackForwardNavigationGestures = true
        web.setValue(false, forKey: "drawsBackground")  // black window shows through while pages load

        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1440, height: 900),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Research Desk"
        window.titlebarAppearsTransparent = true
        window.titleVisibility = .hidden
        // shows through while a page loads: black in dark mode, near-white in light mode
        window.backgroundColor = NSColor(name: nil) { a in
            a.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua ? NSColor(red: 0.090, green: 0.102, blue: 0.094, alpha: 1)
                : NSColor(red: 0.969, green: 0.965, blue: 0.949, alpha: 1)
        }
        window.minSize = NSSize(width: 720, height: 500)
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("ResearchDeskMain")  // reopen where it was left
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        load(home)
        pendingPDFs.forEach { openPDF($0) }
        pendingPDFs = []
    }

    // ------------------------------------------------------------ PDFs from Finder (Open With, or dropped on the Dock icon)
    func application(_ sender: NSApplication, open urls: [URL]) {
        let pdfs = urls.filter { $0.pathExtension.lowercased() == "pdf" }
        if web == nil { pendingPDFs += pdfs; return }
        pdfs.forEach { openPDF($0) }
    }

    /// The desk reads the file itself (it runs as you), files it in the library as its paper, and the reader opens it.
    func openPDF(_ file: URL, attempt: Int = 0) {
        var req = URLRequest(url: home.appendingPathComponent("api/reader/open"))
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("1", forHTTPHeaderField: "X-Desk")
        req.httpBody = try? JSONSerialization.data(withJSONObject: ["path": file.path])
        req.timeoutInterval = 120
        URLSession.shared.dataTask(with: req) { data, _, err in
            DispatchQueue.main.async {
                let reply = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
                if let id = reply?["id"] as? String,
                   var c = URLComponents(url: self.home.appendingPathComponent("reader"), resolvingAgainstBaseURL: false) {
                    c.queryItems = [URLQueryItem(name: "paper", value: id)]
                    if let u = c.url { self.web.load(URLRequest(url: u)) }
                    self.window.makeKeyAndOrderFront(nil)
                    NSApp.activate(ignoringOtherApps: true)
                } else if err != nil && attempt < 5 {  // the desk is still starting
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { self.openPDF(file, attempt: attempt + 1) }
                } else {
                    let a = NSAlert()
                    a.messageText = "Research Desk could not open \(file.lastPathComponent)"
                    a.informativeText = (reply?["error"] as? String) ?? err?.localizedDescription ?? "The desk did not answer."
                    a.runModal()
                }
            }
        }.resume()
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag { window.makeKeyAndOrderFront(nil) }
        return true
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    /// The window you are in: menus, shortcuts and dialogs act on it, so a second desk window works like the first.
    var cur: WKWebView { (NSApp.keyWindow?.contentView as? WKWebView) ?? web }
    func host(_ v: WKWebView?) -> NSWindow { v?.window ?? NSApp.keyWindow ?? window }
    func load(_ url: URL) { cur.load(URLRequest(url: url)) }

    // ------------------------------------------------------------ menus and shortcuts
    func buildMenu() {
        let main = NSMenu()
        func menu(_ title: String, _ items: [NSMenuItem]) {
            let holder = NSMenuItem(title: title, action: nil, keyEquivalent: "")
            let m = NSMenu(title: title)
            items.forEach { m.addItem($0) }
            holder.submenu = m
            main.addItem(holder)
        }
        func item(_ title: String, _ action: Selector?, _ key: String, _ mods: NSEvent.ModifierFlags = .command) -> NSMenuItem {
            let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
            i.keyEquivalentModifierMask = mods
            return i
        }
        menu("Research Desk", [
            item("About Research Desk", #selector(showAbout), ""),
            .separator(),
            item("Hide Research Desk", #selector(NSApplication.hide(_:)), "h"),
            item("Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            .separator(),
            item("Quit Research Desk", #selector(NSApplication.terminate(_:)), "q"),
        ])
        menu("Edit", [
            item("Undo", Selector(("undo:")), "z"), item("Redo", Selector(("redo:")), "z", [.command, .shift]),
            .separator(),
            item("Cut", #selector(NSText.cut(_:)), "x"), item("Copy", #selector(NSText.copy(_:)), "c"),
            item("Paste", #selector(NSText.paste(_:)), "v"), item("Select All", #selector(NSText.selectAll(_:)), "a"),
        ])
        menu("View", [
            item("Reload", #selector(reload), "r"),
            .separator(),
            item("Actual Size", #selector(zoomReset), "0"), item("Zoom In", #selector(zoomIn), "="),
            item("Zoom Out", #selector(zoomOut), "-"),
            .separator(),
            item("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
        ])
        menu("Go", [
            item("Desk", #selector(goDesk), "1"), item("Library", #selector(goLibrary), "2"), item("Talks", #selector(goTalks), "7"),
            item("Chat", #selector(goChat), "3"), item("Equations", #selector(goEquations), "4"),
            item("Write", #selector(goWrite), "5"), item("Journals", #selector(goJournals), "6"), item("Guide", #selector(goGuide), "?"),
            .separator(),
            item("Back", #selector(goBack), "["), item("Forward", #selector(goForward), "]"),
        ])
        let windowMenu = [item("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"),
                          item("Zoom", #selector(NSWindow.performZoom(_:)), ""),
                          item("Close", #selector(NSWindow.performClose(_:)), "w")]
        menu("Window", windowMenu)
        NSApp.windowsMenu = main.items.last?.submenu
        NSApp.mainMenu = main
    }

    @objc func reload() {
        if cur.url == nil || !isLocal(cur.url) { load(home) } else { cur.reload() }
    }
    @objc func zoomIn() { cur.pageZoom = min(cur.pageZoom + 0.1, 2.0) }
    @objc func zoomOut() { cur.pageZoom = max(cur.pageZoom - 0.1, 0.6) }
    @objc func zoomReset() { cur.pageZoom = 1.0 }
    @objc func goDesk() { load(home) }
    @objc func goLibrary() { load(home.appendingPathComponent("library")) }
    @objc func goTalks() { load(home.appendingPathComponent("talks")) }
    @objc func goChat() { load(home.appendingPathComponent("feynman")) }
    // About: the version the running desk reports (the app is rebuilt only by the installer), and what it is
    @objc func showAbout() {
        let p = NSMutableParagraphStyle()
        p.alignment = .center
        let text = "A research workspace on your own computer: new papers ranked for you, your library and PDFs, " +
            "research projects, a knowledge graph, notes, equations, LaTeX and Typst, and chats with Feynman.\n\n" +
            "Your data stays in ~/.research-desk. MIT licence. Guide → About Research Desk has more."
        var opts: [NSApplication.AboutPanelOptionKey: Any] = [.credits: NSAttributedString(string: text, attributes: [
            .font: NSFont.systemFont(ofSize: 11), .foregroundColor: NSColor.secondaryLabelColor, .paragraphStyle: p])]
        if let d = try? Data(contentsOf: home.appendingPathComponent("api/version")),
           let j = try? JSONSerialization.jsonObject(with: d) as? [String: Any],
           let v = (j["v"] as? String)?.split(separator: "-").first, !v.isEmpty {
            opts[.applicationVersion] = String(v)
            opts[.version] = ""
        }
        NSApp.activate(ignoringOtherApps: true)
        NSApp.orderFrontStandardAboutPanel(options: opts)
    }
    @objc func goGuide() { load(home.appendingPathComponent("help")) }
    @objc func goEquations() { load(home.appendingPathComponent("equations")) }
    @objc func goJournals() { load(home.appendingPathComponent("journals")) }
    @objc func goWrite() { load(home.appendingPathComponent("write")) }
    @objc func goBack() { cur.goBack() }
    @objc func goForward() { cur.goForward() }

    // ------------------------------------------------------------ navigation: the desk stays here, the web opens in the browser
    func isLocal(_ url: URL?) -> Bool { url?.host == home.host && url?.port == home.port }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        // ⌘-click (or middle-click) on a desk link: that page in a new window, as in a browser
        if isLocal(url), action.navigationType == .linkActivated,
           action.modifierFlags.contains(.command) || action.buttonNumber == 4 {
            deskWindow(webView.configuration, from: webView).load(URLRequest(url: url))
            return decisionHandler(.cancel)
        }
        if isLocal(url) || url.scheme == "about" || url.scheme == "data" || url.scheme == "blob" {
            return decisionHandler(action.shouldPerformDownload ? .download : .allow)
        }
        if action.targetFrame?.isMainFrame ?? true, ["http", "https", "mailto"].contains(url.scheme ?? "") {
            NSWorkspace.shared.open(url)
            return decisionHandler(.cancel)
        }
        decisionHandler(.allow)  // subresources such as the maths and graph libraries, and the Talks player
    }

    // target="_blank" links (papers, sources) open in the default browser; desk pages ("Open in new window", ⌘-click)
    // open in a desk window of their own; Write's PDF window gets a plain window
    var extraWindows: [NSWindow] = []

    /// A second desk window, made like the first: same session (logins, settings, open pages talk to each other).
    func deskWindow(_ configuration: WKWebViewConfiguration, from: WKWebView?) -> WKWebView {
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 860),
                         styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        w.title = "Research Desk"
        w.titlebarAppearsTransparent = true
        w.titleVisibility = .hidden
        w.backgroundColor = window.backgroundColor
        w.minSize = window.minSize
        w.isReleasedWhenClosed = false
        let v = WKWebView(frame: .zero, configuration: configuration)
        v.navigationDelegate = self
        v.uiDelegate = self
        v.allowsBackForwardNavigationGestures = true
        v.setValue(false, forKey: "drawsBackground")
        w.contentView = v
        if let p = from?.window ?? NSApp.keyWindow {
            w.setFrame(p.frame, display: false)
            w.setFrameTopLeftPoint(NSPoint(x: p.frame.minX + 28, y: p.frame.maxY - 28))
        } else { w.center() }
        w.makeKeyAndOrderFront(nil)
        extraWindows = extraWindows.filter { $0.isVisible } + [w]
        return v
    }
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url {
            if isLocal(url) && (url.query ?? "").contains("pdfwin=1") {
                let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 900, height: 1000),
                                 styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
                let v = WKWebView(frame: w.contentView!.bounds, configuration: configuration)  // same session: the pages talk to each other
                v.autoresizingMask = [.width, .height]
                v.uiDelegate = self
                w.contentView = v
                w.title = "PDF · Research Desk"
                w.isReleasedWhenClosed = false
                w.center()
                w.makeKeyAndOrderFront(nil)
                extraWindows = extraWindows.filter { $0.isVisible } + [w]
                return v
            }
            if isLocal(url) { return deskWindow(configuration, from: webView) }  // WebKit loads the page into it
            NSWorkspace.shared.open(url)
        }
        return nil
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let http = response.response as? HTTPURLResponse
        let attachment = (http?.value(forHTTPHeaderField: "Content-Disposition") ?? "").lowercased().hasPrefix("attachment")
        decisionHandler(attachment || !response.canShowMIMEType ? .download : .allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }

    // ------------------------------------------------------------ downloads: ask where to save each one
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedFilename
        panel.canCreateDirectories = true
        panel.directoryURL = lastSaveDir()
        panel.message = "Choose where to save \(suggestedFilename)"
        panel.beginSheetModal(for: host(download.webView)) { r in
            guard r == .OK, let url = panel.url else { return completionHandler(nil) }  // cancelled: no download
            try? FileManager.default.removeItem(at: url)  // the panel already asked before replacing
            UserDefaults.standard.set(url.deletingLastPathComponent().path, forKey: "lastSaveDir")
            completionHandler(url)
        }
    }

    /// What macOS does on a title-bar double-click, as set in System Settings → Desktop & Dock.
    func titlebarDoubleClick(_ w: NSWindow) {
        let d = UserDefaults.standard
        let act = d.string(forKey: "AppleActionOnDoubleClick")
            ?? (d.bool(forKey: "AppleMiniaturizeOnDoubleClick") ? "Minimize" : "Maximize")
        switch act {
        case "Minimize": w.miniaturize(nil)
        case "None": break
        default: w.zoom(nil)  // "Zoom" / "Fill": fill the screen, double-click again to go back
        }
    }

    func applyTheme(_ choice: String) {
        NSApp.appearance = choice == "light" ? NSAppearance(named: .aqua) : choice == "dark" ? NSAppearance(named: .darkAqua) : nil
    }

    func lastSaveDir() -> URL {
        if let p = UserDefaults.standard.string(forKey: "lastSaveDir"), FileManager.default.fileExists(atPath: p) {
            return URL(fileURLWithPath: p)
        }
        return FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0]
    }

    // pages ask for a folder with: await window.webkit.messageHandlers.rd.postMessage({cmd: "chooseFolder", start, title})
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        guard isLocal(message.frameInfo.request.url), let body = message.body as? [String: Any] else {
            return replyHandler(nil, "unsupported")
        }
        if body["cmd"] as? String == "theme", let choice = body["choice"] as? String {
            UserDefaults.standard.set(choice, forKey: "theme")
            applyTheme(choice)
            return replyHandler(nil, nil)
        }
        if body["cmd"] as? String == "titlebarDoubleClick" {  // the page's header bar acts as the title bar
            titlebarDoubleClick(host(message.webView))
            return replyHandler(nil, nil)
        }
        guard body["cmd"] as? String == "chooseFolder" else { return replyHandler(nil, "unsupported") }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.prompt = "Choose"
        panel.message = (body["title"] as? String) ?? "Choose a folder"
        if let start = body["start"] as? String, !start.isEmpty, FileManager.default.fileExists(atPath: (start as NSString).expandingTildeInPath) {
            panel.directoryURL = URL(fileURLWithPath: (start as NSString).expandingTildeInPath)
        } else {
            panel.directoryURL = lastSaveDir()
        }
        panel.beginSheetModal(for: host(message.webView)) { r in
            if r == .OK, let url = panel.url {
                UserDefaults.standard.set(url.path, forKey: "lastSaveDir")
                replyHandler(url.path, nil)
            } else {
                replyHandler("", nil)
            }
        }
    }

    func downloadDidFinish(_ download: WKDownload) {
        if let url = download.progress.fileURL { NSWorkspace.shared.activateFileViewerSelecting([url]) }
    }

    // ------------------------------------------------------------ server not running yet: start it and retry
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        let e = error as NSError
        // a link that became a download ends its load as "interrupted" (WebKit 102) or cancelled (-999): not a server problem
        if (e.domain == "WebKitErrorDomain" && e.code == 102) || e.code == NSURLErrorCancelled { return }
        let failed = e.userInfo[NSURLErrorFailingURLErrorKey] as? URL ?? home
        guard isLocal(failed) else { return }
        if retries == 0 {
            let p = Process()
            p.executableURL = URL(fileURLWithPath: "/bin/launchctl")
            p.arguments = ["kickstart", "gui/\(getuid())/com.researchdesk.server"]
            try? p.run()
        }
        retries += 1
        if retries <= 15 {
            webView.loadHTMLString(waitingPage("Starting Research Desk…"), baseURL: nil)
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { webView.load(URLRequest(url: failed)) }
        } else {
            webView.loadHTMLString(waitingPage("The Research Desk server is not responding. Run ./install.sh again, then reopen the app."), baseURL: nil)
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if isLocal(webView.url) { retries = 0 }
    }

    func waitingPage(_ text: String) -> String {
        "<html><head><style>body{background:#000;color:#8e95a3}@media (prefers-color-scheme: light){body{background:#f3f4f7;color:#596070}}</style></head>"
            + "<body style='font:15px -apple-system;display:grid;place-items:center;height:100vh;margin:0'>\(text)</body></html>"
    }

    // ------------------------------------------------------------ JavaScript dialogs and file pickers as native panels
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let a = NSAlert(); a.messageText = message; a.addButton(withTitle: "OK")
        a.beginSheetModal(for: host(webView)) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let a = NSAlert(); a.messageText = message; a.addButton(withTitle: "OK"); a.addButton(withTitle: "Cancel")
        a.beginSheetModal(for: host(webView)) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        let a = NSAlert(); a.messageText = prompt
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 300, height: 24)); field.stringValue = defaultText ?? ""
        a.accessoryView = field; a.addButton(withTitle: "OK"); a.addButton(withTitle: "Cancel")
        a.beginSheetModal(for: host(webView)) { completionHandler($0 == .alertFirstButtonReturn ? field.stringValue : nil) }
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.beginSheetModal(for: host(webView)) { completionHandler($0 == .OK ? panel.urls : nil) }
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
