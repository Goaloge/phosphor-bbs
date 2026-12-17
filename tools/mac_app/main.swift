// Phosphor BBS – Steuerung als eigene Mac-App: ein Fenster mit Webansicht (WKWebView) um die Steuer-Oberfläche.
// Die App startet `python3 -m phosphor gui --no-browser` als Unterprozess, liest die Adresse (mit Token) aus dessen Ausgabe und
// zeigt sie im Fenster. Beim Beenden der App stoppt nur die Oberfläche; eine laufende BBS ist ein eigener Prozess und bleibt an.
//
// Prüf-Modus (ohne Bedienung): Phosphor --dir <Instanz> --snapshot <bild.png> [--js "<Ausdruck>"] [--wait 1.5] [--size 1180x780]
import Cocoa
import WebKit

let argv = CommandLine.arguments
func option(_ name: String) -> String? {
    if let i = argv.firstIndex(of: name), i + 1 < argv.count { return argv[i + 1] }
    return nil
}

func resource(_ name: String) -> String? {
    guard let url = Bundle.main.url(forResource: name, withExtension: "txt"),
          let text = try? String(contentsOf: url, encoding: .utf8) else { return nil }
    let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
    return t.isEmpty ? nil : t
}

// MARK: - Unterprozess mit der Steuer-Oberfläche

final class GuiProcess {
    private let process = Process()
    private let pipe = Pipe()
    private(set) var output = ""
    private var delivered = false
    var onURL: ((URL) -> Void)?
    var onExit: ((Int32, String) -> Void)?

    func start(python: String, home: String, instance: String) throws {
        process.executableURL = URL(fileURLWithPath: python)
        process.arguments = ["-m", "phosphor", "gui", "--dir", instance, "--no-browser"]
        process.currentDirectoryURL = URL(fileURLWithPath: home)
        var env = ProcessInfo.processInfo.environment
        env["PYTHONPATH"] = home
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        process.environment = env
        process.standardOutput = pipe
        process.standardError = pipe
        pipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty { return }
            let text = String(decoding: data, as: UTF8.self)
            DispatchQueue.main.async { self?.append(text) }
        }
        process.terminationHandler = { [weak self] p in
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.pipe.fileHandleForReading.readabilityHandler = nil
                self.onExit?(p.terminationStatus, self.output)
            }
        }
        try process.run()
    }

    private func append(_ text: String) {
        output += text
        if output.count > 20000 { output = String(output.suffix(20000)) }
        if delivered { return }
        guard let r = output.range(of: #"http://127\.0\.0\.1:\d+/\?t=[A-Za-z0-9_\-]+"#, options: .regularExpression),
              let url = URL(string: String(output[r])) else { return }
        delivered = true
        onURL?(url)
    }

    func stop() {
        pipe.fileHandleForReading.readabilityHandler = nil
        process.terminationHandler = nil
        if process.isRunning { process.terminate() }
    }
}

// MARK: - App

final class Controller: NSObject, NSApplicationDelegate, NSWindowDelegate, WKUIDelegate, WKNavigationDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var gui: GuiProcess?
    var extra: [NSWindow] = []
    var guiURL: URL?
    let snapshotPath = option("--snapshot")
    var quitting = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        buildMenu()
        buildWindow()
        NSApp.activate(ignoringOtherApps: true)
        guard let instance = chooseInstance() else { NSApp.terminate(nil); return }
        startGui(instance: instance)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ notification: Notification) {
        quitting = true
        gui?.stop()
    }

    // Fenster
    func buildWindow() {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = WKWebsiteDataStore.default()
        web = WKWebView(frame: .zero, configuration: cfg)
        web.uiDelegate = self
        web.navigationDelegate = self
        web.setValue(false, forKey: "drawsBackground")
        var size = NSSize(width: 1220, height: 800)
        if let s = option("--size")?.split(separator: "x"), s.count == 2, let w = Double(s[0]), let h = Double(s[1]) {
            size = NSSize(width: w, height: h)
        }
        window = NSWindow(contentRect: NSRect(origin: .zero, size: size),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "Phosphor BBS – Steuerung"
        window.minSize = NSSize(width: 520, height: 420)
        window.contentView = web
        window.delegate = self
        if snapshotPath == nil { window.setFrameAutosaveName("PhosphorMain") }
        window.center()
        window.makeKeyAndOrderFront(nil)
        showMessage("Die Steuer-Oberfläche startet …")
    }

    func showMessage(_ text: String) {
        let esc = text.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
        web.loadHTMLString("""
        <html><body style="margin:0;background:#0b0f0c;color:#7e9a86;font:15px -apple-system,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh">
        <div style="max-width:640px;white-space:pre-wrap;text-align:center">\(esc)</div></body></html>
        """, baseURL: nil)
    }

    // Instanz-Ordner
    func chooseInstance(force: Bool = false) -> String? {
        let defaults = UserDefaults.standard
        if !force {
            if let d = option("--dir") { return d }
            if let d = defaults.string(forKey: "instanceDir"), FileManager.default.fileExists(atPath: d) { return d }
            if let home = resource("phosphor_home") {
                let d = home + "/instance"
                if FileManager.default.fileExists(atPath: d + "/config/bbs.json") { return d }
            }
        }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.prompt = "Wählen"
        panel.message = "Instanz-Ordner der BBS wählen (der Ordner mit config/ und data/). Ein neuer, leerer Ordner startet die Einrichtung."
        if let home = resource("phosphor_home") { panel.directoryURL = URL(fileURLWithPath: home) }
        guard panel.runModal() == .OK, let url = panel.url else { return nil }
        defaults.set(url.path, forKey: "instanceDir")
        return url.path
    }

    @objc func switchInstance(_ sender: Any?) {
        guard let d = chooseInstance(force: true) else { return }
        gui?.stop()
        gui = nil
        startGui(instance: d)
    }

    func startGui(instance: String) {
        guard let home = resource("phosphor_home"), let python = resource("phosphor_python") else {
            showMessage("Diese App wurde nicht mit tools/build_mac_app.sh gebaut (Projekt- und Python-Pfad fehlen).")
            return
        }
        if !FileManager.default.isExecutableFile(atPath: python) {
            showMessage("Python wurde nicht gefunden:\n\(python)\n\nBaue die App mit tools/build_mac_app.sh neu.")
            return
        }
        let g = GuiProcess()
        g.onURL = { [weak self] url in
            self?.guiURL = url
            self?.web.load(URLRequest(url: url))
        }
        g.onExit = { [weak self] status, output in
            guard let self = self, !self.quitting else { return }
            if self.snapshotPath != nil { print("Oberfläche beendet (\(status)):\n\(output)"); NSApp.terminate(nil); return }
            self.showMessage("Die Steuer-Oberfläche wurde beendet (Code \(status)).\n\n\(output.suffix(900))\n\nMit ⌘R oder „Datei ▸ Neu starten“ erneut starten.")
            self.gui = nil
        }
        do { try g.start(python: python, home: home, instance: instance) }
        catch { showMessage("Start fehlgeschlagen: \(error.localizedDescription)"); return }
        gui = g
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in
            guard let self = self, self.guiURL == nil, let g = self.gui else { return }
            self.showMessage("Die Steuer-Oberfläche meldet sich nicht.\n\n\(g.output.suffix(900))")
        }
    }

    @objc func reload(_ sender: Any?) {
        if gui == nil, let d = UserDefaults.standard.string(forKey: "instanceDir") ?? option("--dir") {
            guiURL = nil
            startGui(instance: d)
        } else {
            web.reload()
        }
    }

    // Menü
    func buildMenu() {
        let main = NSMenu()
        func add(_ title: String, _ items: [NSMenuItem]) {
            let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
            let menu = NSMenu(title: title)
            items.forEach { menu.addItem($0) }
            item.submenu = menu
            main.addItem(item)
        }
        func mi(_ title: String, _ action: Selector?, _ key: String = "", _ mods: NSEvent.ModifierFlags = .command, target: AnyObject? = nil) -> NSMenuItem {
            let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
            i.keyEquivalentModifierMask = mods
            i.target = target
            return i
        }
        let sep = { NSMenuItem.separator() }
        add("Phosphor", [
            mi("Über Phosphor BBS", #selector(NSApplication.orderFrontStandardAboutPanel(_:))), sep(),
            mi("Phosphor ausblenden", #selector(NSApplication.hide(_:)), "h"),
            mi("Andere ausblenden", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            mi("Alle einblenden", #selector(NSApplication.unhideAllApplications(_:))), sep(),
            mi("Phosphor beenden", #selector(NSApplication.terminate(_:)), "q"),
        ])
        add("Datei", [
            mi("Instanz wählen …", #selector(switchInstance(_:)), "o", target: self),
            mi("Neu laden", #selector(reload(_:)), "r", target: self), sep(),
            mi("Fenster schließen", #selector(NSWindow.performClose(_:)), "w"),
        ])
        add("Bearbeiten", [
            mi("Widerrufen", Selector(("undo:")), "z"),
            mi("Wiederholen", Selector(("redo:")), "z", [.command, .shift]), sep(),
            mi("Ausschneiden", #selector(NSText.cut(_:)), "x"),
            mi("Kopieren", #selector(NSText.copy(_:)), "c"),
            mi("Einsetzen", #selector(NSText.paste(_:)), "v"),
            mi("Alles auswählen", #selector(NSText.selectAll(_:)), "a"),
        ])
        add("Ansicht", [
            mi("Größer", #selector(zoomIn(_:)), "+", target: self),
            mi("Kleiner", #selector(zoomOut(_:)), "-", target: self),
            mi("Normale Größe", #selector(zoomReset(_:)), "0", target: self), sep(),
            mi("Vollbild", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
        ])
        add("Fenster", [
            mi("Im Dock ablegen", #selector(NSWindow.performMiniaturize(_:)), "m"),
            mi("Zoomen", #selector(NSWindow.performZoom(_:))),
        ])
        NSApp.mainMenu = main
    }

    @objc func zoomIn(_ s: Any?) { web.pageZoom = min(3.0, web.pageZoom + 0.1) }
    @objc func zoomOut(_ s: Any?) { web.pageZoom = max(0.5, web.pageZoom - 0.1) }
    @objc func zoomReset(_ s: Any?) { web.pageZoom = 1.0 }

    // Prüf-Modus: Bild der Seite speichern
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard webView === web else { return }
        if let t = webView.title, !t.isEmpty { window.title = t }
        guard let path = snapshotPath, guiURL != nil else { return }
        let wait = Double(option("--wait") ?? "") ?? 1.5
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { [weak self] in
            guard let self = self else { return }
            let finish = {
                DispatchQueue.main.asyncAfter(deadline: .now() + wait) {
                    self.web.takeSnapshot(with: nil) { image, error in
                        if let image = image, let tiff = image.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
                           let png = rep.representation(using: .png, properties: [:]) {
                            try? png.write(to: URL(fileURLWithPath: path))
                            print("Bild gespeichert: \(path) (\(rep.pixelsWide)x\(rep.pixelsHigh))")
                        } else {
                            print("Kein Bild: \(error?.localizedDescription ?? "?")")
                        }
                        NSApp.terminate(nil)
                    }
                }
            }
            if let js = option("--js") {
                self.web.evaluateJavaScript(js) { result, error in
                    print("JS: \(result.map { "\($0)" } ?? "nil")\(error.map { " FEHLER \($0)" } ?? "")")
                    finish()
                }
            } else { finish() }
        }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { webView.reload() }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let url = action.request.url, let scheme = url.scheme, scheme == "http" || scheme == "https",
           !(url.host == "127.0.0.1" || url.host == "localhost") {
            NSWorkspace.shared.open(url)                 // fremde Adressen gehören in den Browser, nicht in dieses Fenster
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    // JavaScript-Dialoge (WKWebView zeigt sie nicht von selbst)
    func sheetParent(_ webView: WKWebView) -> NSWindow { webView.window ?? window }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping () -> Void) {
        let a = NSAlert()
        a.messageText = message
        a.addButton(withTitle: "OK")
        a.beginSheetModal(for: sheetParent(webView)) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (Bool) -> Void) {
        let a = NSAlert()
        a.messageText = message
        a.addButton(withTitle: "OK")
        a.addButton(withTitle: "Abbrechen")
        a.beginSheetModal(for: sheetParent(webView)) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (String?) -> Void) {
        let a = NSAlert()
        a.messageText = prompt
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 300, height: 24))
        field.stringValue = defaultText ?? ""
        a.accessoryView = field
        a.addButton(withTitle: "OK")
        a.addButton(withTitle: "Abbrechen")
        a.beginSheetModal(for: sheetParent(webView)) { completionHandler($0 == .alertFirstButtonReturn ? field.stringValue : nil) }
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.beginSheetModal(for: sheetParent(webView)) { completionHandler($0 == .OK ? panel.urls : nil) }
    }

    // window.open: lokale Adressen (zum Beispiel das Web-Terminal) in einem eigenen Fenster, alles andere im Browser
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction,
                 windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url, let scheme = url.scheme, scheme == "http" || scheme == "https",
           !(url.host == "127.0.0.1" || url.host == "localhost") {
            NSWorkspace.shared.open(url)
            return nil
        }
        let child = WKWebView(frame: .zero, configuration: configuration)
        child.uiDelegate = self
        child.navigationDelegate = self
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 980, height: 640),
                         styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        w.title = "Phosphor BBS"
        w.contentView = child
        w.isReleasedWhenClosed = false
        w.delegate = self
        w.center()
        w.makeKeyAndOrderFront(nil)
        extra.append(w)
        return child
    }

    func webViewDidClose(_ webView: WKWebView) {
        if let w = webView.window, w !== window { w.close() }
    }

    func windowWillClose(_ notification: Notification) {
        if let w = notification.object as? NSWindow { extra.removeAll { $0 === w } }
    }
}

let app = NSApplication.shared
let controller = Controller()
app.delegate = controller
app.run()
