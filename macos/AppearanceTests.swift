import AppKit
import Foundation

@main struct AppearanceTests {
    static func main() throws {
        var checks = 0
        func check(_ condition: @autoclosure () -> Bool, _ message: String) {
            guard condition() else { fatalError(message) }
            checks += 1
        }
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("zut-theme-tests-" + UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let store = AppearanceStore(root: root)
        check(store.value.choice == .blue, "An old installation starts with the blue theme")
        check(!FileManager.default.fileExists(atPath: root.path), "Reading appearance never writes files")
        let custom = ThemeRGB(red: 0.84, green: 0.15, blue: 0.62)
        check(ThemeRGB(NSColor(displayP3Red: 1, green: 0, blue: 0, alpha: 1))?.isValid == true, "Wide-gamut picker colors remain selectable")
        for choice in ThemeChoice.allCases {
            let settings = AppearanceSettings(choice: choice, custom: custom)
            try store.save(settings)
            check(AppearanceStore(root: root).value == settings, "Theme survives restart: " + choice.rawValue)
        }
        let auth = root.appendingPathComponent("preferences-v2.json")
        let authBytes = Data("{\"profile\":2,\"paused\":true}".utf8)
        try authBytes.write(to: auth)
        try store.save(AppearanceSettings(choice: .rose, custom: custom))
        let authAfterSave = try Data(contentsOf: auth)
        check(authAfterSave == authBytes, "Appearance never overwrites authentication preferences")
        let permissions = try FileManager.default.attributesOfItem(atPath: store.file.path)[.posixPermissions] as? NSNumber
        check(permissions?.intValue == 0o600, "Theme storage is user-only")
        let saved = try Data(contentsOf: store.file)
        do {
            try store.save(AppearanceSettings(choice: .custom, custom: ThemeRGB(red: 3, green: 0, blue: 0)))
            fatalError("Invalid color was accepted")
        } catch {}
        let afterRejectedSave = try Data(contentsOf: store.file)
        check(afterRejectedSave == saved, "Failed saves preserve the old theme")
        try Data("{\"choice\":\"unknown\",\"custom\":{\"red\":0,\"green\":0,\"blue\":0}}".utf8).write(to: store.file)
        check(AppearanceStore(root: root).value.choice == .blue, "Unknown themes fall back safely")
        try Data("{\"choice\":\"custom\",\"custom\":{\"red\":42,\"green\":0,\"blue\":0}}".utf8).write(to: store.file)
        check(AppearanceStore(root: root).value.choice == .blue, "Out-of-range colors fall back safely")
        try Data("broken json".utf8).write(to: store.file)
        check(AppearanceStore(root: root).value.choice == .blue, "Damaged theme files do not affect app startup")
        for dark in [false, true] {
            let appearance = NSAppearance(named: dark ? .darkAqua : .aqua)!
            appearance.performAsCurrentDrawingAppearance {
                for choice in ThemeChoice.allCases {
                    let settings = AppearanceSettings(choice: choice, custom: custom)
                    let accent = ThemeRGB(settings.readableAccent(dark: dark))!
                    let background = dark ? ThemeRGB(red: 0.12, green: 0.12, blue: 0.12) : ThemeRGB(red: 0.97, green: 0.97, blue: 0.97)
                    check(accent.contrast(background) >= 4.5, "Selected configuration remains legible")
                    let fill = ThemeRGB(settings.color)!.mixed(with: dark ? ThemeRGB(red: 0.12, green: 0.12, blue: 0.12) : ThemeRGB(red: 0.96, green: 0.96, blue: 0.96), amount: 0.1)
                    check(fill.contrast(ThemeRGB(settings.primaryTextColor(dark: dark))!) >= 4.5, "Primary button has readable text")
                }
            }
        }
        for choice in ThemeChoice.allCases {
            // Semantic status ignores theme hue, including the orange preset.
            _ = AppearanceSettings(choice: choice)
            let success = StatusPresentation.make(message: "连接成功", category: "warning", connected: true)
            check(success.category == "success", "A successful connection never becomes orange")
        }
        let pending = StatusPresentation.make(message: "联网检测暂不可用，不代表连接失败", category: "warning", connected: true)
        check(pending.headline == "已连接" && pending.category == "success", "Detection timeout preserves the connected status")
        check(pending.detail.contains("检测暂不可用") && !pending.headline.contains("😿"), "Detection details are retained without a failure badge")
        let stats = StatusPresentation.make(message: "统计暂未更新", category: "warning", connected: true)
        check(stats.category == "success" && stats.detail == "统计暂未更新", "Statistics do not turn connection status orange")
        let offline = StatusPresentation.make(message: "需要认证", category: "warning", connected: false)
        check(offline.category == "warning" && offline.headline.contains("😿"), "An unauthenticated network still shows its warning")
        check(StatusPresentation.make(message: "密码错误", category: "error", connected: true).category == "error", "Credential errors stay visible")
        check(StatusPresentation.make(message: "网络可用，校园网认证暂未确认", category: "warning", connected: true).detail.contains("暂未确认"), "Proxy caveat remains visible")
        check(StatusPresentation.make(message: "需要认证 😿", category: "warning", connected: false).headline == "需要认证 😿", "Failure badge is not duplicated")
        check(StatusPresentation.make(message: "统计暂未更新", category: "warning", connected: false).category == "warning" && StatusPresentation.make(message: "统计暂未更新", category: "warning", connected: true).category == "success", "Late-arriving connected metadata recolors the status")
        print("\(checks) appearance, persistence, contrast and connected-status checks passed")
    }
}
