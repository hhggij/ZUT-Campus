import Foundation

@main struct ConsentTests {
    static func main() throws {
        let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        let store = ConsentStore(root: root)
        var count = 0
        func check(_ ok: Bool, _ message: String) {
            guard ok else { fatalError(message) }
            count += 1
        }
        let text = "Synthetic test notice\n文档版本：test.1\nThis fixture does not record a real user's consent.\n"
        let doc = try UsageNoticeDocument(text: text)
        check(consentSHA256("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "SHA-256 test vector")
        check(try UsageNoticeDocument(text: text.replacingOccurrences(of: "\n", with: "\r\n")).sha256 == doc.sha256, "Line ending normalization")
        check(!store.hasAccepted(doc), "Fresh installations require explicit consent")
        check(!FileManager.default.fileExists(atPath: root.path), "Checking for consent creates no files")
        let receipt = try store.accept(doc, appVersion: "test", at: Date(timeIntervalSince1970: 1796198400),
            id: UUID(uuidString: "11111111-2222-4333-8444-555555555555")!)
        try Data(doc.text.utf8).write(to: root.appendingPathComponent("notice.txt"))
        check(receipt.isConsistent, "Saved receipt validates")
        check(receipt.documentSHA256 == doc.sha256, "Exact notice hash retained")
        check(receipt.receiptSHA256 == receipt.computedSHA256, "Decision record hash retained")
        check(receipt.receiptSHA256 != receipt.documentSHA256, "Document and receipt hashes are distinct")
        check(store.hasAccepted(doc), "Accepted document is remembered")
        check(ConsentStore(root: root).hasAccepted(doc), "Consent survives restart")
        check(receipt.documentText == doc.text, "Agreed document is retained")
        let firstHistory = root.appendingPathComponent("consent-history/" + receipt.receiptSHA256 + ".json")
        check(FileManager.default.fileExists(atPath: firstHistory.path), "History archive exists")
        let permissions = try FileManager.default.attributesOfItem(atPath: store.file.path)[.posixPermissions] as? NSNumber
        check(permissions?.intValue == 0o600, "Receipt file permissions")
        let changed = try UsageNoticeDocument(text: text + "Changed terms.\n")
        check(!store.hasAccepted(changed), "Changed text requires renewed consent even with the same version")
        let second = try store.accept(changed, appVersion: "test-update")
        try Data(changed.text.utf8).write(to: root.appendingPathComponent("notice.txt"))
        check(store.hasAccepted(changed), "New text may be explicitly accepted")
        check(second.receiptSHA256 != receipt.receiptSHA256, "Each decision has its own record hash")
        check(FileManager.default.fileExists(atPath: firstHistory.path), "Previous consent is not overwritten")
        check(try FileManager.default.contentsOfDirectory(atPath: root.appendingPathComponent("consent-history").path).count == 2, "Both receipts remain available")
        let saved = try Data(contentsOf: store.file)
        var modified = try JSONSerialization.jsonObject(with: saved) as! [String: Any]
        modified["acceptedAt"] = "2020-01-01T00:00:00.000Z"
        try JSONSerialization.data(withJSONObject: modified).write(to: store.file)
        check(!store.hasAccepted(changed), "Modified timestamp fails hash validation")
        try saved.write(to: store.file)
        check(store.hasAccepted(changed), "Original receipt remains verifiable")
        print("\(count) native consent and audit checks passed")
    }
}
