import AppKit
import CryptoKit
import Foundation

struct Payload {
    let directory: URL
    let hashes: [String: String]
}
enum LauncherError: LocalizedError {
    case invalid(String)
    var errorDescription: String? {
        if case let .invalid(message) = self { return message }
        return nil
    }
}
func digest(_ url: URL) throws -> String {
    SHA256.hash(data: try Data(contentsOf: url)).map { String(format: "%02x", $0) }.joined()
}
func verifiedPayload() throws -> Payload {
    guard let resources = Bundle.main.resourceURL else { throw LauncherError.invalid("应用资源不完整") }
    let directory = resources.appendingPathComponent("Payload")
    let data = try Data(contentsOf: resources.appendingPathComponent("Payload-SHA256.json"))
    let hashes = try JSONDecoder().decode([String: String].self, from: data)
    for name in ["CampusUI", "Campus.icns", "campus.py", "campus_metrics.py", "notice_core.py", "notice.txt", "install.py"] {
        guard hashes[name] != nil else { throw LauncherError.invalid("缺少应用文件：" + name) }
    }
    for (name, expected) in hashes {
        guard !name.contains("/"), name != ".", name != ".." else { throw LauncherError.invalid("应用文件名无效") }
        guard try digest(directory.appendingPathComponent(name)) == expected else {
            throw LauncherError.invalid("应用文件校验失败：" + name)
        }
    }
    guard FileManager.default.isExecutableFile(atPath: "/usr/bin/python3") else {
        throw LauncherError.invalid("需要先安装 macOS 命令行工具中的 Python 3")
    }
    return Payload(directory: directory, hashes: hashes)
}
let userRoot = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/ZUTAutoLogin")
func needsSetup(_ payload: Payload) -> Bool {
    let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
    if (try? String(contentsOf: userRoot.appendingPathComponent("app-version"), encoding: .utf8)) != version { return true }
    for name in ["CampusUI", "Campus.icns", "campus.py", "campus_metrics.py", "notice_core.py", "notice.txt"] {
        if (try? digest(userRoot.appendingPathComponent(name))) != payload.hashes[name] { return true }
    }
    for label in ["com.zut.camnet", "com.zut.campus.ui"] {
        let url = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/LaunchAgents/" + label + ".plist")
        if !FileManager.default.fileExists(atPath: url.path) { return true }
    }
    return false
}
let launcherApp = NSApplication.shared
final class AppLauncher: NSObject, NSApplicationDelegate {
    var progressWindow: NSWindow?
    var runtimeProcess: Process?
    func applicationDidFinishLaunching(_ notification: Notification) {
        do {
            let payload = try verifiedPayload()
            let document = try UsageNoticeDocument.load(from: payload.directory.appendingPathComponent("notice.txt"))
            let consent = ConsentStore(root: userRoot)
            let notice = UsageNoticeUI(document: document, store: consent)
            let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "2.17"
            guard notice.requestConsent(appVersion: version) else { launcherApp.terminate(nil); return }
            if needsSetup(payload) { setup(payload) } else { openRuntime() }
        } catch { fail(error.localizedDescription) }
    }
    func setup(_ payload: Payload) {
        launcherApp.activate(ignoringOtherApps: true)
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 360, height: 140),
                              styleMask: [.titled], backing: .buffered, defer: false)
        window.title = "ZUT Campus"
        window.isReleasedWhenClosed = false
        let spinner = NSProgressIndicator(frame: NSRect(x: 163, y: 75, width: 32, height: 32))
        spinner.style = .spinning
        spinner.startAnimation(nil)
        window.contentView?.addSubview(spinner)
        let text = NSTextField(labelWithString: "正在准备后台服务，请稍候…")
        text.alignment = .center
        text.frame = NSRect(x: 20, y: 32, width: 320, height: 24)
        window.contentView?.addSubview(text)
        window.center()
        window.makeKeyAndOrderFront(nil)
        progressWindow = window
        DispatchQueue.global(qos: .userInitiated).async {
            let process = Process(), pipe = Pipe()
            process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
            process.arguments = [payload.directory.appendingPathComponent("install.py").path, "--no-desktop"]
            var environment = ProcessInfo.processInfo.environment
            environment["PYTHONPYCACHEPREFIX"] = NSTemporaryDirectory() + "zut-app-pycache"
            process.environment = environment
            process.standardOutput = pipe
            process.standardError = pipe
            var succeeded = false, message = "后台服务准备未完成"
            do {
                try process.run()
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                process.waitUntilExit()
                succeeded = process.terminationStatus == 0
                message = String(decoding: data, as: UTF8.self)
            } catch { message = error.localizedDescription }
            let success = succeeded, detail = message
            DispatchQueue.main.async {
                self.progressWindow?.orderOut(nil)
                self.progressWindow = nil
                if success { self.openRuntime() } else { self.fail(detail) }
            }
        }
    }
    func openRuntime() {
        do {
            let process = Process()
            process.executableURL = userRoot.appendingPathComponent("CampusUI")
            process.arguments = ["dashboard"]
            process.standardOutput = FileHandle.nullDevice
            process.standardError = FileHandle.nullDevice
            try process.run()
            runtimeProcess = process
            // The menu-bar agent may still be starting. Deliver again once its observer is ready.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {
                DistributedNotificationCenter.default().postNotificationName(Notification.Name("com.zut.campus.open-dashboard"),
                    object: userRoot.path, userInfo: nil, deliverImmediately: true)
                launcherApp.terminate(nil)
            }
        } catch { fail(error.localizedDescription) }
    }
    func fail(_ message: String) {
        launcherApp.activate(ignoringOtherApps: true)
        let alert = NSAlert()
        alert.messageText = "ZUT Campus 暂未打开"
        alert.informativeText = String(message.suffix(4000))
        alert.addButton(withTitle: "好")
        alert.runModal()
        launcherApp.terminate(nil)
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
}
@main enum AppLauncherMain {
    static func main() {
        // Build-time integrity check: no UI, service registration, credential reads, or installation.
        if CommandLine.arguments.contains("--verify-only") {
            do {
                _ = try verifiedPayload()
                print("Application payload SHA-256 verification passed; setup was not run.")
                exit(0)
            } catch {
                fputs("\(error.localizedDescription)\n", stderr)
                exit(1)
            }
        }
        launcherApp.setActivationPolicy(.accessory)
        if let url = Bundle.main.url(forResource: "Campus", withExtension: "icns"), let icon = NSImage(contentsOf: url) {
            launcherApp.applicationIconImage = icon
        }
        let launcher = AppLauncher()
        launcherApp.delegate = launcher
        launcherApp.run()
        withExtendedLifetime(launcher) {}
    }
}
