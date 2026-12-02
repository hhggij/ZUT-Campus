import AppKit
import Foundation
import QuartzCore
import Darwin

let app = NSApplication.shared
func configureApplicationMenu() {
app.setActivationPolicy(.accessory)
let mainMenu = NSMenu()
let applicationItem = NSMenuItem()
let applicationMenu = NSMenu()
applicationMenu.addItem(withTitle: "退出 ZUT Campus", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
applicationItem.submenu = applicationMenu
mainMenu.addItem(applicationItem)
let windowItem = NSMenuItem()
let windowMenu = NSMenu(title: "窗口")
windowMenu.addItem(withTitle: "关闭窗口", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
windowItem.submenu = windowMenu
mainMenu.addItem(windowItem)
app.mainMenu = mainMenu
}
func output(_ value: [String: Any]) {
    if let d = try? JSONSerialization.data(withJSONObject: value), let t = String(data: d, encoding: .utf8) { print(t) }
}
func label(_ text: String, _ size: CGFloat = 13, _ weight: NSFont.Weight = .regular) -> NSTextField {
    let f = NSTextField(wrappingLabelWithString: text)
    f.font = .systemFont(ofSize: size, weight: weight)
    return f
}
// Native Liquid Glass on macOS 26+, with a vibrancy fallback on older systems.
func glassSurface(_ frame: NSRect, radius: CGFloat, tint: NSColor? = nil, interactive: Bool = false) -> (NSView, NSView) {
    let content = NSView(frame: NSRect(origin: .zero, size: frame.size))
    content.autoresizingMask = [.width, .height]
    if #available(macOS 26.0, *) {
        let glass = NSGlassEffectView(frame: frame)
        glass.style = .regular
        glass.cornerRadius = radius
        glass.tintColor = tint
        if #available(macOS 27.0, *) { glass.effectIsInteractive = interactive }
        glass.contentView = content
        return (glass, content)
    }
    let effect = NSVisualEffectView(frame: frame)
    effect.material = .hudWindow
    effect.blendingMode = .withinWindow
    effect.state = .active
    effect.wantsLayer = true
    effect.layer?.cornerRadius = radius
    effect.layer?.masksToBounds = true
    content.wantsLayer = true
    content.layer?.backgroundColor = tint?.cgColor
    effect.addSubview(content)
    return (effect, content)
}

func setGlassTint(_ surface: NSView, _ color: NSColor?) {
    if #available(macOS 26.0, *), let glass = surface as? NSGlassEffectView { glass.tintColor = color; return }
    if let content = (surface as? NSVisualEffectView)?.subviews.first {
        content.wantsLayer = true
        content.layer?.backgroundColor = color?.cgColor
    }
}

final class ThemeBackdrop: NSView {
    var appearanceChanged: (() -> Void)?
    override func hitTest(_ point: NSPoint) -> NSView? { nil }
    override func viewDidChangeEffectiveAppearance() {
        super.viewDidChangeEffectiveAppearance()
        appearanceChanged?()
    }
}

final class GlassButton: NSButton {
    weak var glassSurface: NSView?
    let highlight = CALayer()
    private var hoverArea: NSTrackingArea?
    private var hovering = false
    private var pressing = false
    private var radius: CGFloat = 16
    var themeAccent: NSColor? { didSet { updateHighlightColors() } }

    func attach(to surface: NSView, radius: CGFloat) {
        glassSurface = surface
        self.radius = radius
        wantsLayer = true
        highlight.cornerRadius = radius
        highlight.borderWidth = 1
        highlight.opacity = 0
        layer?.insertSublayer(highlight, at: 0)
        updateHighlightColors()
    }
    private func updateHighlightColors() {
        let dark = effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
        highlight.backgroundColor = NSColor.white.withAlphaComponent(dark ? 0.10 : 0.18).cgColor
        highlight.borderColor = (themeAccent ?? .white).withAlphaComponent(dark ? 0.48 : 0.60).cgColor
    }
    override func viewDidChangeEffectiveAppearance() {
        super.viewDidChangeEffectiveAppearance()
        updateHighlightColors()
    }
    override func layout() {
        super.layout()
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        highlight.frame = bounds.insetBy(dx: 1, dy: 1)
        CATransaction.commit()
    }
    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        if let old = hoverArea { removeTrackingArea(old) }
        let area = NSTrackingArea(rect: .zero, options: [.mouseEnteredAndExited, .activeInActiveApp, .inVisibleRect], owner: self, userInfo: nil)
        addTrackingArea(area)
        hoverArea = area
    }
    override var isEnabled: Bool {
        didSet {
            if !isEnabled { hovering = false; pressing = false }
            if #available(macOS 27.0, *), let glass = glassSurface as? NSGlassEffectView {
                glass.effectIsInteractive = isEnabled
            }
            animateFeedback()
        }
    }
    override func mouseEntered(with event: NSEvent) {
        super.mouseEntered(with: event)
        hovering = true
        animateFeedback()
    }
    override func mouseExited(with event: NSEvent) {
        super.mouseExited(with: event)
        hovering = false
        animateFeedback()
    }
    override func mouseDown(with event: NSEvent) {
        guard isEnabled else { return }
        pressing = true
        animateFeedback()
        super.mouseDown(with: event)
        pressing = false
        hovering = window.map { bounds.contains(convert($0.mouseLocationOutsideOfEventStream, from: nil)) } ?? false
        animateFeedback()
    }
    private func animateFeedback() {
        guard let surface = glassSurface else { return }
        surface.wantsLayer = true
        let reducedMotion = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        let active = isEnabled && hovering
        let scale: CGFloat = reducedMotion ? 1 : pressing && isEnabled ? 0.985 : active ? 1.025 : 1
        let dx = surface.bounds.width * (1 - scale) / 2
        let dy = surface.bounds.height * (1 - scale) / 2
        let transform = CATransform3DTranslate(CATransform3DMakeScale(scale, scale, 1), dx / scale, dy / scale, 0)
        let opacity: Float = active || pressing ? 1 : 0
        let oldTransform = surface.layer?.presentation()?.transform ?? surface.layer?.transform ?? CATransform3DIdentity
        let oldOpacity = highlight.presentation()?.opacity ?? highlight.opacity
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        surface.layer?.transform = transform
        highlight.opacity = opacity
        CATransaction.commit()
        if !reducedMotion {
            let motion = CABasicAnimation(keyPath: "transform")
            motion.fromValue = NSValue(caTransform3D: oldTransform)
            motion.toValue = NSValue(caTransform3D: transform)
            motion.duration = 0.18
            motion.timingFunction = CAMediaTimingFunction(name: .easeOut)
            surface.layer?.add(motion, forKey: "glassHover")
            let light = CABasicAnimation(keyPath: "opacity")
            light.fromValue = oldOpacity
            light.toValue = opacity
            light.duration = 0.18
            highlight.add(light, forKey: "glassHighlight")
        } else {
            surface.layer?.removeAnimation(forKey: "glassHover")
            highlight.removeAnimation(forKey: "glassHighlight")
        }
    }
}

let dataRoot = URL(fileURLWithPath: ProcessInfo.processInfo.environment["ZUT_DATA_DIR"] ??
    FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/ZUTAutoLogin").path)
let openDashboardNotification = Notification.Name("com.zut.campus.open-dashboard")

final class Dashboard: NSObject, NSWindowDelegate, NSMenuDelegate {
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 340, height: 348),
                          styleMask: [.titled, .closable, .miniaturizable, .fullSizeContentView], backing: .buffered, defer: false)
    let status = label("就绪", 22, .bold), detail = label("", 11)
    let autoLabel = label("自动连接", 11)
    let durationLabel = label("时长 —", 12)
    let statusIcon = NSImageView()
    let spinner = NSProgressIndicator()
    var clockTimer: Timer?
    var usage: [String: Any] = [:]
    var usageTimestamp: Double = -1
    var usageConnected = false
    var anchorUptime: Double = 0, initialElapsed: Double = 0
    var buttons: [NSButton] = []
    var autoButton: NSButton?
    var autoEnabled = true
    var refreshButton: NSButton!
    var connectButton: NSButton!
    var selectedProfile = 1
    var configuredProfiles = [false, false]
    var busy = false
    var timer: Timer?
    var settingsWindow: NSWindow?
    var logsWindow: NSWindow?
    var logsTextView: NSTextView?
    let appearanceStore = AppearanceStore(root: dataRoot)
    let themeWash = ThemeBackdrop()
    var statusCard: NSView?
    var themePopup: NSPopUpButton?
    var themeColorWell: NSColorWell?
    let appearanceStatus = label("即时生效，自动保存", 10)
    var themeObserver: NSObjectProtocol?
    var statusMessage = "就绪", statusCategory = "info", statusExtraDetail = ""
    let settingsStatus = label("", 11)
    let root = dataRoot
    var trayItem: NSStatusItem!
    let trayMenu = NSMenu()
    let trayStatus = NSMenuItem(title: "ZUT Campus", action: nil, keyEquivalent: "")
    let trayConnect = NSMenuItem(title: "连接", action: nil, keyEquivalent: "")
    var trayProfiles: [NSMenuItem] = []
    var openObserver: NSObjectProtocol?
    let preview = CommandLine.arguments.contains("--preview") || (Bundle.main.object(forInfoDictionaryKey: "ZUTPreview") as? Bool ?? false)
    init(startHidden: Bool = false) {
        super.init()
        window.title = preview ? "ZUT Campus · 界面预览" : "ZUT Campus"
        window.delegate = self
        window.isReleasedWhenClosed = false
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.isOpaque = false
        window.backgroundColor = .clear
        window.isMovableByWindowBackground = true
        let backdrop = NSVisualEffectView(frame: NSRect(x: 0, y: 0, width: 340, height: 348))
        backdrop.material = .underWindowBackground
        backdrop.blendingMode = .behindWindow
        backdrop.state = .active
        window.contentView = backdrop
        themeWash.frame = backdrop.bounds
        themeWash.autoresizingMask = [.width, .height]
        themeWash.wantsLayer = true
        backdrop.addSubview(themeWash)
        durationLabel.font = .monospacedDigitSystemFont(ofSize: 12, weight: .medium)
        durationLabel.textColor = .secondaryLabelColor
        durationLabel.alignment = .right
        durationLabel.toolTip = "本地计时；点击右上角刷新时按认证页读数校正。"
        let (card, cardContent) = glassSurface(NSRect(x: 16, y: 224, width: 308, height: 88), radius: 20)
        statusCard = card
        backdrop.addSubview(card)
        statusIcon.image = NSImage(systemSymbolName: "wifi", accessibilityDescription: "网络状态")
        statusIcon.symbolConfiguration = NSImage.SymbolConfiguration(pointSize: 21, weight: .semibold)
        statusIcon.contentTintColor = .secondaryLabelColor
        statusIcon.frame = NSRect(x: 15, y: 45, width: 25, height: 25)
        cardContent.addSubview(statusIcon)
        status.frame = NSRect(x: 48, y: 39, width: 145, height: 36)
        cardContent.addSubview(status)
        durationLabel.frame = NSRect(x: 194, y: 48, width: 99, height: 20)
        cardContent.addSubview(durationLabel)
        detail.textColor = .secondaryLabelColor
        detail.frame = NSRect(x: 16, y: 10, width: 277, height: 27)
        cardContent.addSubview(detail)
        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false
        spinner.frame = NSRect(x: 282, y: 70, width: 12, height: 12)
        cardContent.addSubview(spinner)
        connectButton = button("连接", "connect", 16, 166, 308, true)
        for index in 1...2 {
            let y: CGFloat = index == 1 ? 124 : 82
            let row = button("配置\(index)", "select\(index)", 16, y, 308)
            row.alignment = .center
            row.imagePosition = .noImage
        }
        refreshButton = GlassButton(image: NSImage(systemSymbolName: "arrow.clockwise", accessibilityDescription: nil)!, target: self, action: #selector(clicked(_:)))
        refreshButton.identifier = NSUserInterfaceItemIdentifier("check")
        refreshButton.isBordered = false
        refreshButton.imagePosition = .imageOnly
        refreshButton.symbolConfiguration = NSImage.SymbolConfiguration(pointSize: 13, weight: .medium)
        refreshButton.contentTintColor = .secondaryLabelColor
        refreshButton.toolTip = "检查网络并校正联网时长"
        refreshButton.setAccessibilityLabel("刷新状态")
        add(refreshButton, x: 296, y: 315, w: 28, h: 26)
        buttons.append(refreshButton)
        autoLabel.textColor = .secondaryLabelColor
        autoLabel.alignment = .center
        _ = button("设置", "settings", 16, 40, 308)
        add(autoLabel, x: 22, y: 10, w: 296, h: 20)
        themeWash.appearanceChanged = { [weak self] in self?.applyTheme() }
        themeObserver = NotificationCenter.default.addObserver(forName: NSColor.systemColorsDidChangeNotification,
            object: nil, queue: .main) { [weak self] _ in self?.applyTheme() }
        applyTheme()
        window.center()
        setupTray()
        if !preview {
            openObserver = DistributedNotificationCenter.default().addObserver(forName: openDashboardNotification,
                object: root.path, queue: .main) { [weak self] _ in self?.openDashboard() }
        }
        if !startHidden { openDashboard() }
        if preview {
            render(["auto": true, "profile": 1, "configured": [true, true]])
            show("已联网", "success")
            applyUsage(["duration_seconds": 1560,
                        "sampled_at": Date().timeIntervalSince1970, "fresh": true, "connected": true])
        } else {
            refresh()
            timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in
                if self?.busy == false { self?.refresh() }
            }
        }
        clockTimer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.tickUsage() }
    }
    func add(_ view: NSView, x: CGFloat, y: CGFloat, w: CGFloat, h: CGFloat) {
        view.frame = NSRect(x: x, y: y, width: w, height: h)
        window.contentView!.addSubview(view)
    }
    func button(_ title: String, _ action: String, _ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ primary: Bool = false, in parent: NSView? = nil) -> NSButton {
        let b = GlassButton(title: title, target: self, action: #selector(clicked(_:)))
        b.identifier = NSUserInterfaceItemIdentifier(action)
        b.bezelStyle = .rounded
        b.isBordered = false
        b.controlSize = .regular
        b.font = .systemFont(ofSize: primary ? 14 : 12, weight: primary ? .semibold : .medium)
        let symbols = ["connect": "power", "select1": "circle", "select2": "circle", "edit1": "slider.horizontal.3", "edit2": "slider.horizontal.3", "logout": "rectangle.portrait.and.arrow.right", "check": "checkmark.shield", "toggle": "pause.circle", "settings": "gearshape", "logs": "doc.text", "star": "star", "improve": "bubble.left.and.bubble.right", "closeSettings": "xmark"]
        b.image = NSImage(systemSymbolName: symbols[action] ?? "wifi", accessibilityDescription: nil)
        b.imagePosition = .imageLeading
        b.imageHugsTitle = true
        b.symbolConfiguration = NSImage.SymbolConfiguration(pointSize: primary ? 14 : 12, weight: .medium)
        b.contentTintColor = primary ? .white : .labelColor
        let height: CGFloat = primary ? 44 : 32
        let (surface, content) = glassSurface(NSRect(x: x, y: y, width: w, height: height), radius: primary ? 16 : 13,
                                             tint: primary ? NSColor.systemBlue.withAlphaComponent(0.82) : nil, interactive: true)
        b.frame = content.bounds
        b.autoresizingMask = [.width, .height]
        content.addSubview(b)
        b.attach(to: surface, radius: primary ? 16 : 13)
        (parent ?? window.contentView!).addSubview(surface)
        buttons.append(b)
        applyButtonTheme(b)
        return b
    }
    func applyButtonTheme(_ button: NSButton) {
        let settings = appearanceStore.value
        let dark = window.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
        let action = button.identifier?.rawValue ?? ""
        let primary = action == "connect"
        let selected = action == "select\(selectedProfile)"
        let accent = settings.readableAccent(dark: dark)
        button.contentTintColor = primary ? settings.primaryTextColor(dark: dark) : selected || action == "check" ? accent : .labelColor
        if let glassButton = button as? GlassButton {
            glassButton.themeAccent = accent
            if let surface = glassButton.glassSurface {
                setGlassTint(surface, primary ? settings.color.withAlphaComponent(0.90) : selected ? settings.color.withAlphaComponent(0.14) : nil)
            }
        }
    }
    func applyTheme() {
        window.effectiveAppearance.performAsCurrentDrawingAppearance {
            let color = appearanceStore.value.color
            themeWash.layer?.backgroundColor = color.withAlphaComponent(0.055).cgColor
            if let card = statusCard { setGlassTint(card, color.withAlphaComponent(0.055)) }
            buttons.forEach { applyButtonTheme($0) }
            themePopup?.selectItem(at: ThemeChoice.allCases.firstIndex(of: appearanceStore.value.choice) ?? 1)
            themeColorWell?.color = color
        }
    }
    func saveAppearance(_ settings: AppearanceSettings) {
        do {
            try appearanceStore.save(settings)
            appearanceStatus.stringValue = "已保存，重启后保留"
        } catch {
            appearanceStatus.stringValue = "外观未能保存，请重试"
        }
        applyTheme()
    }
    @objc func themeSelected(_ sender: NSPopUpButton) {
        guard let raw = sender.selectedItem?.representedObject as? String, let choice = ThemeChoice(rawValue: raw) else { return }
        var settings = appearanceStore.value
        settings.choice = choice
        saveAppearance(settings)
    }
    @objc func customColorSelected(_ sender: NSColorWell) {
        guard let rgb = ThemeRGB(sender.color) else { return }
        var settings = appearanceStore.value
        settings.choice = .custom
        settings.custom = rgb
        saveAppearance(settings)
    }
    func show(_ text: String, _ category: String, extraDetail: String = "") {
        statusMessage = text
        statusCategory = category
        statusExtraDetail = extraDetail.contains("流量") ? "" : extraDetail
        presentStatus()
    }
    func presentStatus() {
        let value = StatusPresentation.make(message: statusMessage, category: statusCategory, connected: usageConnected)
        let colors: [String: NSColor] = ["success": .systemGreen, "warning": .systemOrange, "error": .systemRed, "info": .labelColor]
        status.textColor = colors[value.category] ?? .labelColor
        statusIcon.contentTintColor = colors[value.category] ?? .secondaryLabelColor
        let symbol = value.category == "success" ? "wifi" : value.category == "error" ? "wifi.exclamationmark" : value.category == "warning" ? "exclamationmark.circle" : "wifi"
        statusIcon.image = NSImage(systemSymbolName: symbol, accessibilityDescription: "网络状态")
        status.stringValue = value.headline
        detail.stringValue = [value.detail, statusExtraDetail].filter { !$0.isEmpty }.joined(separator: "；")
        status.font = .systemFont(ofSize: value.headline.count > 6 ? 14 : 22, weight: .bold)
        updateTray()
    }
    func render(_ value: [String: Any]) {
        if let metrics = value["metrics"] as? [String: Any] { applyUsage(metrics) }
        if let on = value["auto"] as? Bool {
            autoLabel.stringValue = "自动连接：" + (on ? "已开启" : "已暂停")
            autoEnabled = on
            autoButton?.title = on ? "暂停自动连接" : "恢复自动连接"
            autoButton?.image = NSImage(systemSymbolName: on ? "pause.circle" : "play.circle", accessibilityDescription: nil)
        }
        if let p = value["profile"] as? Int, (1...2).contains(p) { selectedProfile = p }
        if let c = value["configured"] as? [Bool], c.count == 2 { configuredProfiles = c }
        updateSelection()
        if let text = value["message"] as? String {
            show(text, value["category"] as? String ?? "info", extraDetail: value["detail"] as? String ?? "")
        }
    }
    func updateSelection() {
        for index in 1...2 {
            if let row = buttons.first(where: { $0.identifier?.rawValue == "select\(index)" }) {
                let selected = selectedProfile == index
                row.title = "配置\(index)" + (configuredProfiles[index-1] ? "" : " · 未设置")
                row.image = nil
                row.imagePosition = .noImage
                row.font = .systemFont(ofSize: 12, weight: selected ? .semibold : .medium)
                applyButtonTheme(row)
                row.setAccessibilityValue(selected ? "已选择" : "未选择")
            }
        }
        connectButton.title = usageConnected ? "断开" : "连接"
        connectButton.toolTip = usageConnected ? "注销当前校园网账号" : "使用配置\(selectedProfile)连接"
        updateTray()
    }
    func refresh() {
        // Cached metadata only: opening the window never submits login or probes the network.
        if let d = try? Data(contentsOf: root.appendingPathComponent("preferences-v2.json")),
           let p = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any] {
            render(["auto": (p["enabled"] as? Bool ?? true) && !(p["paused"] as? Bool ?? false),
                    "profile": p["profile"] ?? 1, "configured": p["configured"] ?? [false, false]])
        }
        if let d = try? Data(contentsOf: root.appendingPathComponent("result.json")),
           let r = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any] { render(r) }
        if let d = try? Data(contentsOf: root.appendingPathComponent("metrics.json")),
           let r = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any] { applyUsage(r) }
    }
    func applyUsage(_ value: [String: Any]) {
        let timestamp = (value["sampled_at"] as? NSNumber)?.doubleValue ?? -1
        let connected = value["connected"] as? Bool ?? false
        if timestamp != usageTimestamp || connected != usageConnected {
            usageTimestamp = timestamp
            usageConnected = connected
            anchorUptime = ProcessInfo.processInfo.systemUptime
            initialElapsed = connected && timestamp > 0 ? max(0, Date().timeIntervalSince1970 - timestamp) : 0
        }
        usage = value
        presentStatus()
        updateSelection()
        tickUsage()
    }
    func tickUsage() {
        if let seconds = (usage["duration_seconds"] as? NSNumber)?.doubleValue {
            let elapsed = usageConnected ? (initialElapsed + max(0, ProcessInfo.processInfo.systemUptime - anchorUptime)) : 0
            let total = max(0, Int(seconds + elapsed))
            let clock = String(format: "%02d:%02d:%02d", (total / 3600) % 24, (total / 60) % 60, total % 60)
            durationLabel.stringValue = "时长 " + (total >= 86400 ? "\(total / 86400)天 " : "") + clock
        } else { durationLabel.stringValue = "时长 —" }
    }
    @objc func clicked(_ sender: NSButton) {
        guard !busy, let requested = sender.identifier?.rawValue else { return }
        if requested == "settings" { openSettings(); return }
        if requested == "logs" { openLogs(); return }
        if requested == "notice" { openNotice(); return }
        if requested == "star" || requested == "improve" {
            let address = requested == "star" ? "https://github.com/hhggij/ZUT-Campus" : "https://github.com/hhggij/ZUT-Campus/issues"
            if let url = URL(string: address), !NSWorkspace.shared.open(url) {
                settingsStatus.stringValue = "无法打开浏览器，请稍后重试"
            }
            return
        }
        if requested == "closeSettings" { closeSettings(); return }
        let selecting = requested == "select1" || requested == "select2"
        let targetProfile = requested == "select2" ? 2 : 1
        if selecting && targetProfile == selectedProfile { return }
        let action = selecting ? (usageConnected ? "switch\(targetProfile)" : "select\(targetProfile)") : requested == "connect" ? (usageConnected ? "logout" : "connect\(selectedProfile)") : requested
        if preview {
            if requested == "edit1" || requested == "edit2" {
                settingsStatus.stringValue = "界面预览，不修改真实配置"
                return
            }
            if selecting {
                selectedProfile = targetProfile
                updateSelection()
                if usageConnected {
                    applyUsage(["duration_seconds": 0, "sampled_at": Date().timeIntervalSince1970, "connected": true])
                    show("连接成功", "success")
                }
                return
            }
            if action == "logout" {
                var value = usage
                value["connected"] = false
                applyUsage(value)
                autoEnabled = false
                autoLabel.stringValue = "自动连接：已暂停"
                show("已断开", "info")
            } else if action == "toggle" {
                autoEnabled.toggle()
                autoButton?.title = autoEnabled ? "暂停自动连接" : "恢复自动连接"
                autoLabel.stringValue = "自动连接：" + (autoEnabled ? "已开启" : "已暂停")
                settingsStatus.stringValue = autoEnabled ? "自动连接已恢复" : "自动连接已暂停"
            } else {
                applyUsage(["duration_seconds": 0, "sampled_at": Date().timeIntervalSince1970, "connected": true])
                show("连接成功", "success")
            }
            if action == "check" {
                show("已联网", "success")
                applyUsage(["duration_seconds": 1560, "sampled_at": Date().timeIntervalSince1970, "connected": true])
            }
            return
        }
        busy = true
        buttons.forEach { $0.isEnabled = false }
        updateTray()
        spinner.startAnimation(nil)
        if !selecting || usageConnected {
        status.textColor = .labelColor
        statusIcon.contentTintColor = .secondaryLabelColor
        status.font = .systemFont(ofSize: 14, weight: .semibold)
        status.stringValue = selecting ? (usageConnected ? "正在切换配置…" : "正在选择配置…") : requested == "check" ? "正在检查…" : "正在" + sender.title + "…"
        detail.stringValue = "请稍候"
        }
        DispatchQueue.global(qos: .userInitiated).async {
            let process = Process(), pipe = Pipe()
            process.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
            process.arguments = [self.root.appendingPathComponent("campus.py").path, "action", action]
            process.standardOutput = pipe
            process.standardError = FileHandle.nullDevice
            var response: [String: Any] = ["message": "操作暂未完成，请稍后重试", "category": "warning"]
            do {
                try process.run()
                let data = pipe.fileHandleForReading.readDataToEndOfFile()
                process.waitUntilExit()
                if let value = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] { response = value }
            } catch {}
            let finalResponse = response
            DispatchQueue.main.async {
                self.busy = false
                self.buttons.forEach { $0.isEnabled = true }
                self.spinner.stopAnimation(nil)
                self.render(finalResponse)
                if requested == "edit1" || requested == "edit2" || requested == "toggle" {
                    self.settingsStatus.stringValue = finalResponse["message"] as? String ?? ""
                }
            }
        }
    }
    func setupTray() {
        trayItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        trayMenu.autoenablesItems = false
        trayMenu.delegate = self
        trayStatus.isEnabled = false
        trayMenu.addItem(trayStatus)
        trayMenu.addItem(.separator())
        trayConnect.target = self
        trayConnect.action = #selector(trayAction(_:))
        trayConnect.representedObject = "connect"
        trayMenu.addItem(trayConnect)
        let chooser = NSMenuItem(title: "选择配置", action: nil, keyEquivalent: "")
        let choices = NSMenu()
        choices.autoenablesItems = false
        for index in 1...2 {
            let item = NSMenuItem(title: "配置\(index)", action: #selector(trayAction(_:)), keyEquivalent: "")
            item.target = self
            item.representedObject = "select\(index)"
            choices.addItem(item)
            trayProfiles.append(item)
        }
        chooser.submenu = choices
        trayMenu.addItem(chooser)
        trayMenu.addItem(.separator())
        let open = NSMenuItem(title: "打开应用", action: #selector(openDashboard), keyEquivalent: "")
        open.target = self
        trayMenu.addItem(open)
        let quit = NSMenuItem(title: "退出菜单栏", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "")
        quit.target = app
        trayMenu.addItem(quit)
        trayItem.menu = trayMenu
        updateTray()
    }
    func updateTray() {
        guard trayItem != nil else { return }
        let title = busy ? "正在处理…" : usageConnected ? "已连接" : "未连接"
        trayStatus.title = title + " · 配置\(selectedProfile)"
        trayConnect.title = usageConnected ? "断开" : "连接"
        trayConnect.isEnabled = !busy
        trayConnect.image = NSImage(systemSymbolName: usageConnected ? "power" : "wifi", accessibilityDescription: nil)
        for (offset, item) in trayProfiles.enumerated() {
            item.state = selectedProfile == offset + 1 ? .on : .off
            item.isEnabled = !busy
            item.title = "配置\(offset + 1)" + (configuredProfiles[offset] ? "" : " · 未设置")
        }
        let image = NSImage(systemSymbolName: usageConnected ? "network" : "network.slash", accessibilityDescription: "ZUT Campus")
            ?? NSImage(systemSymbolName: "network", accessibilityDescription: "ZUT Campus")
        image?.isTemplate = true
        image?.size = NSSize(width: 18, height: 18)
        trayItem.button?.image = image
        trayItem.button?.setAccessibilityLabel(preview ? "ZUT Campus 预览" : "ZUT Campus")
        trayItem.button?.toolTip = "ZUT Campus · " + trayStatus.title
    }
    func menuWillOpen(_ menu: NSMenu) {
        if !busy && !preview { refresh() }
        updateTray()
    }
    @objc func trayAction(_ sender: NSMenuItem) {
        guard !busy, let action = sender.representedObject as? String else { return }
        if action == "connect" && !usageConnected && !configuredProfiles[selectedProfile-1] { openDashboard() }
        if action.hasPrefix("select"), let digit = action.last?.wholeNumberValue,
           (1...2).contains(digit), usageConnected && !configuredProfiles[digit-1] { openDashboard() }
        let proxy = NSButton(title: sender.title, target: nil, action: nil)
        proxy.identifier = NSUserInterfaceItemIdentifier(action)
        clicked(proxy)
    }
    @objc func openDashboard() {
        app.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
    }
    func openSettings() {
        if let panel = settingsWindow { panel.makeKeyAndOrderFront(nil); return }
        let panel = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 320, height: 550),
                             styleMask: [.titled], backing: .buffered, defer: false)
        panel.title = "设置"
        panel.isReleasedWhenClosed = false
        let background = NSVisualEffectView(frame: NSRect(x: 0, y: 0, width: 320, height: 550))
        background.material = .sheet
        background.state = .active
        panel.contentView = background
        let heading = label("设置", 20, .bold)
        heading.frame = NSRect(x: 22, y: 508, width: 276, height: 28)
        background.addSubview(heading)
        _ = button("修改配置1", "edit1", 20, 463, 280, in: background)
        _ = button("修改配置2", "edit2", 20, 421, 280, in: background)
        autoButton = button(autoEnabled ? "暂停自动连接" : "恢复自动连接", "toggle", 20, 379, 280, in: background)
        autoButton?.image = NSImage(systemSymbolName: autoEnabled ? "pause.circle" : "play.circle", accessibilityDescription: nil)
        let appearanceHeading = label("外观个性化 · 主题色", 12, .semibold)
        appearanceHeading.frame = NSRect(x: 22, y: 339, width: 276, height: 22)
        background.addSubview(appearanceHeading)
        let chooser = NSPopUpButton(frame: NSRect(x: 20, y: 300, width: 224, height: 30))
        for choice in ThemeChoice.allCases {
            chooser.addItem(withTitle: choice.title)
            chooser.lastItem?.representedObject = choice.rawValue
        }
        chooser.target = self
        chooser.action = #selector(themeSelected(_:))
        chooser.setAccessibilityLabel("主题色")
        chooser.toolTip = "选择预设颜色，或点击右侧色块自定颜色"
        background.addSubview(chooser)
        themePopup = chooser
        let well = NSColorWell(frame: NSRect(x: 256, y: 301, width: 44, height: 28))
        well.colorWellStyle = .minimal
        if #available(macOS 14.0, *) { well.supportsAlpha = false }
        well.isContinuous = true
        well.target = self
        well.action = #selector(customColorSelected(_:))
        well.setAccessibilityLabel("自定主题色")
        well.toolTip = "点击选择任意颜色"
        background.addSubview(well)
        themeColorWell = well
        appearanceStatus.stringValue = "即时生效，自动保存"
        appearanceStatus.textColor = .secondaryLabelColor
        appearanceStatus.frame = NSRect(x: 22, y: 271, width: 276, height: 20)
        background.addSubview(appearanceStatus)
        _ = button("查看日志", "logs", 20, 228, 280, in: background)
        let notice = button("使用须知与免责声明", "notice", 20, 186, 280, in: background)
        notice.image = NSImage(systemSymbolName: "doc.text", accessibilityDescription: nil)
        let star = button("给作者一颗 ⭐️", "star", 20, 144, 280, in: background)
        star.toolTip = "打开 GitHub 项目主页，由你选择是否点 Star"
        let improve = button("加入改进", "improve", 20, 102, 280, in: background)
        improve.toolTip = "打开 GitHub Issues，反馈问题或提出建议"
        let license = label("ZUT Campus 2.17 · MIT 开源", 11, .medium)
        license.alignment = .center
        license.textColor = .secondaryLabelColor
        license.frame = NSRect(x: 22, y: 76, width: 276, height: 18)
        background.addSubview(license)
        settingsStatus.stringValue = ""
        settingsStatus.textColor = .secondaryLabelColor
        settingsStatus.frame = NSRect(x: 22, y: 44, width: 276, height: 30)
        background.addSubview(settingsStatus)
        let done = button("完成", "closeSettings", 216, 10, 84, in: background)
        done.keyEquivalent = "\u{1b}"
        settingsWindow = panel
        applyTheme()
        window.beginSheet(panel)
    }
    func closeSettings() {
        guard let panel = settingsWindow else { return }
        if logsWindow != nil { closeLogs() }
        themeColorWell?.deactivate()
        window.endSheet(panel)
        panel.orderOut(nil)
        settingsWindow = nil
        autoButton = nil
        themePopup = nil
        themeColorWell = nil
        buttons.removeAll { ["edit1", "edit2", "toggle", "logs", "notice", "star", "improve", "closeSettings"].contains($0.identifier?.rawValue ?? "") }
    }
    func openNotice() {
        do {
            let document = try UsageNoticeDocument.load(from: root.appendingPathComponent("notice.txt"))
            let viewer = UsageNoticeUI(document: document, store: ConsentStore(root: root))
            withExtendedLifetime(viewer) { viewer.showDetails() }
        } catch { settingsStatus.stringValue = "无法读取使用须知，请重新安装应用。" }
    }
    func openLogs() {
        guard logsWindow == nil else { return }
        let panel = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 520, height: 356),
                             styleMask: [.titled], backing: .buffered, defer: false)
        panel.title = "运行日志"
        panel.isReleasedWhenClosed = false
        let content = NSView(frame: NSRect(x: 0, y: 0, width: 520, height: 356))
        panel.contentView = content
        let hint = label("最近200条记录", 11)
        hint.textColor = .secondaryLabelColor
        hint.frame = NSRect(x: 18, y: 326, width: 480, height: 18)
        content.addSubview(hint)
        let scroll = NSScrollView(frame: NSRect(x: 16, y: 55, width: 488, height: 260))
        scroll.hasVerticalScroller = true
        scroll.borderType = .bezelBorder
        let text = NSTextView(frame: scroll.bounds)
        text.isEditable = false
        text.isSelectable = true
        text.isRichText = false
        text.font = .monospacedSystemFont(ofSize: 11, weight: .regular)
        text.textColor = .labelColor
        text.textContainerInset = NSSize(width: 10, height: 10)
        text.autoresizingMask = [.width]
        text.isVerticallyResizable = true
        text.isHorizontallyResizable = false
        text.textContainer?.widthTracksTextView = true
        scroll.documentView = text
        content.addSubview(scroll)
        let refresh = NSButton(title: "刷新", target: self, action: #selector(refreshLogs))
        refresh.bezelStyle = .rounded
        refresh.frame = NSRect(x: 16, y: 12, width: 84, height: 30)
        content.addSubview(refresh)
        let done = NSButton(title: "关闭", target: self, action: #selector(closeLogs))
        done.bezelStyle = .rounded
        done.keyEquivalent = "\u{1b}"
        done.frame = NSRect(x: 420, y: 12, width: 84, height: 30)
        content.addSubview(done)
        logsWindow = panel
        logsTextView = text
        refreshLogs()
        (settingsWindow ?? window).beginSheet(panel)
    }
    @objc func refreshLogs() {
        guard let text = logsTextView else { return }
        if preview {
            text.string = "2026-12-01 23:00:00 自动连接已启动\n2026-12-01 23:00:03 配置1：连接成功\n（界面预览示例）"
            return
        }
        // Read only a bounded tail; log viewing never runs authentication or reads Keychain.
        do {
            let file = try FileHandle(forReadingFrom: root.appendingPathComponent("mac-v2.log"))
            defer { try? file.close() }
            let size = try file.seekToEnd()
            let offset = size > 65536 ? size - 65536 : 0
            try file.seek(toOffset: offset)
            let data = try file.readToEnd() ?? Data()
            var lines = String(decoding: data, as: UTF8.self).components(separatedBy: "\n")
            if offset > 0 { lines.removeFirst() }
            if lines.last == "" { lines.removeLast() }
            text.string = lines.isEmpty ? "暂无运行日志" : lines.suffix(200).joined(separator: "\n")
        } catch { text.string = "暂无运行日志，连接后可在这里查看。" }
        text.scrollToEndOfDocument(nil)
    }
    @objc func closeLogs() {
        guard let panel = logsWindow else { return }
        panel.sheetParent?.endSheet(panel)
        panel.orderOut(nil)
        logsWindow = nil
        logsTextView = nil
    }
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        sender.orderOut(nil)
        return false
    }
}
@main enum CampusMain {
static func main() {
configureApplicationMenu()
let iconURL = ProcessInfo.processInfo.environment["ZUT_DATA_DIR"].map { URL(fileURLWithPath: $0) }
    ?? URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent()
if let icon = NSImage(contentsOf: iconURL.appendingPathComponent("Campus.icns")) { app.applicationIconImage = icon }
let mode = CommandLine.arguments.dropFirst().first ?? "dashboard"
let isPreview = CommandLine.arguments.contains("--preview") || (Bundle.main.object(forInfoDictionaryKey: "ZUTPreview") as? Bool ?? false)
if !isPreview {
    do {
        let document = try UsageNoticeDocument.load(from: dataRoot.appendingPathComponent("notice.txt"))
        let store = ConsentStore(root: dataRoot)
        if !store.hasAccepted(document) {
            if mode == "tray" { exit(0) }
            let viewer = UsageNoticeUI(document: document, store: store)
            guard viewer.requestConsent(appVersion: "2.17") else { exit(0) }
        }
    } catch {
        let alert = NSAlert()
        alert.messageText = "无法读取使用须知"
        alert.informativeText = "请重新安装 ZUT Campus。"
        alert.addButton(withTitle: "退出")
        if mode != "tray" { alert.runModal() }
        exit(0)
    }
}
if mode == "config" {
    app.activate(ignoringOtherApps: true)
    let data = FileHandle.standardInput.readDataToEndOfFile()
    let old = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
    let alert = NSAlert()
    alert.messageText = "修改配置\(old["profile"] as? Int ?? 1)"
    alert.informativeText = "学号不加后缀。已有密码时留空即可保留，密码保存在钥匙串。"
    let box = NSView(frame: NSRect(x: 0, y: 0, width: 320, height: 112))
    let account = NSTextField(frame: NSRect(x: 0, y: 80, width: 320, height: 24))
    account.placeholderString = "学号"
    account.stringValue = old["account"] as? String ?? ""
    let password = NSSecureTextField(frame: NSRect(x: 0, y: 42, width: 320, height: 24))
    password.placeholderString = "密码（留空保留原密码）"
    let carrier = NSPopUpButton(frame: NSRect(x: 0, y: 0, width: 320, height: 28))
    let suffixes = ["@cmcc", "@telecom", "@unicom"]
    carrier.addItems(withTitles: ["中国移动", "中国电信", "中国联通"])
    carrier.selectItem(at: suffixes.firstIndex(of: old["suffix"] as? String ?? "") ?? 0)
    [account, password, carrier].forEach { box.addSubview($0) }
    alert.accessoryView = box
    alert.addButton(withTitle: "保存")
    alert.addButton(withTitle: "取消")
    alert.window.initialFirstResponder = account
    if alert.runModal() == .alertFirstButtonReturn {
        output(["account": account.stringValue.trimmingCharacters(in: .whitespacesAndNewlines),
                "password": password.stringValue, "suffix": suffixes[carrier.indexOfSelectedItem]])
    } else { output(["cancel": true]) }
} else if mode == "message" {
    app.activate(ignoringOtherApps: true)
    let alert = NSAlert()
    alert.messageText = "ZUT Campus"
    alert.informativeText = String(data: FileHandle.standardInput.readDataToEndOfFile(), encoding: .utf8) ?? ""
    alert.addButton(withTitle: "好")
    alert.runModal()
} else {
    let preview = CommandLine.arguments.contains("--preview") || (Bundle.main.object(forInfoDictionaryKey: "ZUTPreview") as? Bool ?? false)
    var instanceLock: Int32 = -1
    if !preview {
        try? FileManager.default.createDirectory(at: dataRoot, withIntermediateDirectories: true)
        instanceLock = Darwin.open(dataRoot.appendingPathComponent("ui.lock").path, O_CREAT | O_RDWR | O_CLOEXEC, S_IRUSR | S_IWUSR)
        if instanceLock < 0 { exit(1) }
        if flock(instanceLock, LOCK_EX | LOCK_NB) != 0 {
            if mode != "tray" {
                DistributedNotificationCenter.default().postNotificationName(openDashboardNotification, object: dataRoot.path,
                    userInfo: nil, deliverImmediately: true)
            }
            Darwin.close(instanceLock)
            exit(0)
        }
    }
    let dashboard = Dashboard(startHidden: mode == "tray")
    app.run()
    withExtendedLifetime(dashboard) {}
    if instanceLock >= 0 { Darwin.close(instanceLock) }
}
}
}
