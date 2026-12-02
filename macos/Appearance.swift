import AppKit
import Foundation

enum ThemeChoice: String, Codable, CaseIterable {
    case system, blue, mint, violet, rose, orange, graphite, custom
    var title: String {
        switch self {
        case .system: return "跟随系统强调色"
        case .blue: return "冰蓝"
        case .mint: return "薄荷绿"
        case .violet: return "紫罗兰"
        case .rose: return "樱花粉"
        case .orange: return "暖橙"
        case .graphite: return "石墨灰"
        case .custom: return "自定颜色"
        }
    }
}
struct ThemeRGB: Codable, Equatable {
    var red: Double, green: Double, blue: Double
    static let blue = ThemeRGB(red: 0.0, green: 0.48, blue: 1.0)
    var isValid: Bool { [red, green, blue].allSatisfy { $0.isFinite && (0...1).contains($0) } }
    var color: NSColor { NSColor(srgbRed: red, green: green, blue: blue, alpha: 1) }
    init(red: Double, green: Double, blue: Double) { self.red = red; self.green = green; self.blue = blue }
    init?(_ color: NSColor) {
        guard let rgb = color.usingColorSpace(.sRGB) else { return nil }
        let components = [Double(rgb.redComponent), Double(rgb.greenComponent), Double(rgb.blueComponent)]
        guard components.allSatisfy({ $0.isFinite }) else { return nil }
        // Map wide-gamut picker colors to a persistable sRGB color.
        red = min(1, max(0, components[0])); green = min(1, max(0, components[1])); blue = min(1, max(0, components[2]))
    }
    var luminance: Double {
        func linear(_ x: Double) -> Double { x <= 0.04045 ? x / 12.92 : pow((x + 0.055) / 1.055, 2.4) }
        return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)
    }
    func contrast(_ other: ThemeRGB) -> Double {
        (max(luminance, other.luminance) + 0.05) / (min(luminance, other.luminance) + 0.05)
    }
    func mixed(with other: ThemeRGB, amount: Double) -> ThemeRGB {
        ThemeRGB(red: red * (1 - amount) + other.red * amount,
                 green: green * (1 - amount) + other.green * amount,
                 blue: blue * (1 - amount) + other.blue * amount)
    }
}
struct AppearanceSettings: Codable, Equatable {
    var choice: ThemeChoice = .blue
    var custom: ThemeRGB = .blue
    var normalized: AppearanceSettings { custom.isValid ? self : AppearanceSettings() }
    var color: NSColor {
        switch choice {
        case .system: return .controlAccentColor
        case .blue: return .systemBlue
        case .mint: return .systemMint
        case .violet: return .systemPurple
        case .rose: return .systemPink
        case .orange: return .systemOrange
        case .graphite: return NSColor(srgbRed: 0.42, green: 0.45, blue: 0.50, alpha: 1)
        case .custom: return custom.color
        }
    }
    func primaryTextColor(dark: Bool) -> NSColor {
        let base = ThemeRGB(color) ?? .blue
        let background = dark ? ThemeRGB(red: 0.12, green: 0.12, blue: 0.12) : ThemeRGB(red: 0.96, green: 0.96, blue: 0.96)
        let fill = base.mixed(with: background, amount: 0.10)
        let white = ThemeRGB(red: 1, green: 1, blue: 1), ink = ThemeRGB(red: 0, green: 0, blue: 0)
        return fill.contrast(white) >= fill.contrast(ink) ? .white : ink.color
    }
    func readableAccent(dark: Bool) -> NSColor {
        var rgb = ThemeRGB(color) ?? .blue
        let background = dark ? ThemeRGB(red: 0.12, green: 0.12, blue: 0.12) : ThemeRGB(red: 0.97, green: 0.97, blue: 0.97)
        let target = dark ? ThemeRGB(red: 1, green: 1, blue: 1) : ThemeRGB(red: 0, green: 0, blue: 0)
        for _ in 0..<30 where rgb.contrast(background) < 4.5 { rgb = rgb.mixed(with: target, amount: 0.12) }
        return rgb.color
    }
}
final class AppearanceStore {
    let file: URL
    private(set) var value = AppearanceSettings()
    init(root: URL) {
        file = root.appendingPathComponent("appearance.json")
        if let data = try? Data(contentsOf: file), let saved = try? JSONDecoder().decode(AppearanceSettings.self, from: data) {
            value = saved.normalized
        }
    }
    func save(_ settings: AppearanceSettings) throws {
        guard settings.custom.isValid else { throw CocoaError(.coderInvalidValue) }
        let data = try JSONEncoder().encode(settings)
        try FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true,
                                                attributes: [.posixPermissions: 0o700])
        try data.write(to: file, options: .atomic)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
        value = settings
    }
}
// Theme hue never replaces the semantic success/error colors.
struct StatusPresentation {
    var headline: String, detail: String, category: String
    static func make(message: String, category: String, connected: Bool) -> StatusPresentation {
        let text = message.replacingOccurrences(of: "（经系统代理）", with: "")
        let positive = ["连接成功", "已联网", "已连接", "网络可用"].contains { text.hasPrefix($0) }
        let success = category != "error" && (positive || (connected && category == "warning"))
        if connected && category == "warning" && !positive {
            return StatusPresentation(headline: "已连接", detail: text, category: "success")
        }
        let effective = success ? "success" : category
        let unavailable = ["未连接校园网", "未连接校园网络", "需要认证", "未确认联网", "请先连接", "联网检测暂不可用", "连接失败", "网络不可用", "请求失败", "网络请求超时", "未取得校园认证页", "认证入口跳转异常", "认证页 IP 与本机 Wi-Fi 不一致"]
        var display = text
        if (category == "error" || (!connected && unavailable.contains(where: text.contains))) && !display.contains("😿") { display += " 😿" }
        let parts = display.components(separatedBy: "，")
        return StatusPresentation(headline: parts[0], detail: parts.dropFirst().joined(separator: "，"), category: effective)
    }
}
