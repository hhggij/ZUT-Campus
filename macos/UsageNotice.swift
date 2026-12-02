import AppKit
import CryptoKit
import Foundation

func consentSHA256(_ text: String) -> String {
    SHA256.hash(data: Data(text.utf8)).map { String(format: "%02x", $0) }.joined()
}
struct UsageNoticeDocument {
    let text: String
    let version: String
    let sha256: String
    init(text: String) throws {
        let canonical = text.replacingOccurrences(of: "\r\n", with: "\n").replacingOccurrences(of: "\r", with: "\n")
        guard canonical.utf8.count <= 131072,
              let line = canonical.components(separatedBy: "\n").first(where: { $0.hasPrefix("文档版本：") }) else { throw CocoaError(.fileReadCorruptFile) }
        let version = String(line.dropFirst("文档版本：".count))
        guard version.range(of: "^[0-9A-Za-z._-]{1,64}$", options: .regularExpression) != nil else { throw CocoaError(.fileReadCorruptFile) }
        self.text = canonical
        self.version = version
        sha256 = consentSHA256(canonical)
    }
    static func load(from file: URL) throws -> UsageNoticeDocument {
        try UsageNoticeDocument(text: String(contentsOf: file, encoding: .utf8))
    }
}
struct ConsentReceipt: Codable, Equatable {
    let schema: Int
    let decision: String
    let id: String
    let documentVersion: String
    let documentSHA256: String
    let documentText: String
    let acceptedAt: String
    let appVersion: String
    let receiptSHA256: String
    var computedSHA256: String {
        consentSHA256(["ZUT Campus Consent Receipt v1", id, decision, documentVersion,
                       documentSHA256, acceptedAt, appVersion].joined(separator: "\n") + "\n")
    }
    var isConsistent: Bool {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        guard schema == 1, decision == "agree", UUID(uuidString: id) != nil,
              formatter.date(from: acceptedAt) != nil,
              appVersion.range(of: "^[0-9A-Za-z._-]{1,64}$", options: .regularExpression) != nil,
              let document = try? UsageNoticeDocument(text: documentText) else { return false }
        return documentVersion == document.version && documentSHA256 == document.sha256 && receiptSHA256 == computedSHA256
    }
}
final class ConsentStore {
    let root: URL
    var file: URL { root.appendingPathComponent("consent.json") }
    init(root: URL) { self.root = root }
    func receipt(for document: UsageNoticeDocument) -> ConsentReceipt? {
        guard let data = try? Data(contentsOf: file), data.count <= 262144,
              let receipt = try? JSONDecoder().decode(ConsentReceipt.self, from: data), receipt.isConsistent,
              receipt.documentVersion == document.version, receipt.documentSHA256 == document.sha256 else { return nil }
        return receipt
    }
    func hasAccepted(_ document: UsageNoticeDocument) -> Bool { receipt(for: document) != nil }
    @discardableResult func accept(_ document: UsageNoticeDocument, appVersion: String, at date: Date = Date(), id: UUID = UUID()) throws -> ConsentReceipt {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        let acceptedAt = formatter.string(from: date)
        let preimage = ["ZUT Campus Consent Receipt v1", id.uuidString, "agree", document.version,
                        document.sha256, acceptedAt, appVersion].joined(separator: "\n") + "\n"
        let receipt = ConsentReceipt(schema: 1, decision: "agree", id: id.uuidString, documentVersion: document.version,
            documentSHA256: document.sha256, documentText: document.text, acceptedAt: acceptedAt,
            appVersion: appVersion, receiptSHA256: consentSHA256(preimage))
        guard receipt.isConsistent else { throw CocoaError(.coderInvalidValue) }
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        let data = try encoder.encode(receipt)
        let history = root.appendingPathComponent("consent-history", isDirectory: true)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        try FileManager.default.createDirectory(at: history, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        let archive = history.appendingPathComponent(receipt.receiptSHA256 + ".json")
        try data.write(to: archive, options: .atomic)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: archive.path)
        try data.write(to: file, options: .atomic)
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: file.path)
        return receipt
    }
}

final class UsageNoticeUI: NSObject {
    let document: UsageNoticeDocument
    let store: ConsentStore
    init(document: UsageNoticeDocument, store: ConsentStore) { self.document = document; self.store = store }
    @objc func showDetails() {
        let alert = NSAlert()
        alert.messageText = "使用须知与免责声明"
        alert.informativeText = "文档版本：" + document.version
        let box = NSView(frame: NSRect(x: 0, y: 0, width: 540, height: 400))
        let scroll = NSScrollView(frame: NSRect(x: 0, y: 111, width: 540, height: 289))
        scroll.hasVerticalScroller = true
        scroll.borderType = .bezelBorder
        let text = NSTextView(frame: scroll.bounds)
        text.isEditable = false
        text.isSelectable = true
        text.isRichText = false
        text.font = .systemFont(ofSize: 12)
        text.textColor = .labelColor
        text.textContainerInset = NSSize(width: 12, height: 10)
        text.isVerticallyResizable = true
        text.isHorizontallyResizable = false
        text.autoresizingMask = [.width]
        text.textContainer?.widthTracksTextView = true
        text.string = document.text
        scroll.documentView = text
        box.addSubview(scroll)
        let receipt = store.receipt(for: document)
        let metadata = NSTextField(wrappingLabelWithString: "协议 SHA-256：\n" + document.sha256 +
            (receipt.map { "\n同意记录 SHA-256：\n" + $0.receiptSHA256 + "\n同意时间：" + $0.acceptedAt } ?? "\n尚未同意当前版本"))
        metadata.font = .monospacedSystemFont(ofSize: 10, weight: .regular)
        metadata.textColor = .secondaryLabelColor
        metadata.isSelectable = true
        metadata.frame = NSRect(x: 2, y: 24, width: 536, height: 80)
        box.addSubview(metadata)
        let copy = NSButton(title: "复制同意哈希", target: self, action: #selector(copyHash))
        copy.bezelStyle = .rounded
        copy.frame = NSRect(x: 400, y: 0, width: 140, height: 24)
        copy.isEnabled = receipt != nil
        box.addSubview(copy)
        alert.accessoryView = box
        alert.addButton(withTitle: "返回")
        alert.runModal()
    }
    @objc func copyHash() {
        guard let receipt = store.receipt(for: document) else { return }
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(receipt.receiptSHA256, forType: .string)
    }
    func requestConsent(appVersion: String) -> Bool {
        if store.hasAccepted(document) { return true }
        NSApplication.shared.activate(ignoringOtherApps: true)
        let alert = NSAlert()
        alert.messageText = "使用该软件即同意《使用须知与免责声明》"
        alert.informativeText = "请先查看详情，并选择是否同意。"
        let link = NSButton(title: "查看详情", target: self, action: #selector(showDetails))
        link.isBordered = false
        link.font = .systemFont(ofSize: 11)
        link.contentTintColor = .linkColor
        link.alignment = .center
        link.frame = NSRect(x: 0, y: 0, width: 320, height: 25)
        link.setAccessibilityLabel("查看使用须知与免责声明详情")
        alert.accessoryView = link
        let agree = alert.addButton(withTitle: "同意")
        agree.keyEquivalent = ""
        let exit = alert.addButton(withTitle: "退出")
        exit.keyEquivalent = "\u{1b}"
        while true {
            guard alert.runModal() == .alertFirstButtonReturn else { return false }
            do { try store.accept(document, appVersion: appVersion); return true }
            catch { alert.informativeText = "同意记录未能保存，请重试；也可以选择退出。" }
        }
    }
}
