import AppKit

let width: CGFloat = 680, height: CGFloat = 430
guard CommandLine.arguments.count == 2 else { exit(1) }
let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 1360, pixelsHigh: 860,
    bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
    colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
bitmap.size = NSSize(width: width, height: height)
let context = NSGraphicsContext(bitmapImageRep: bitmap)!
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = context
let gradient = NSGradient(starting: NSColor(calibratedRed: 0.98, green: 0.99, blue: 1, alpha: 1),
                          ending: NSColor(calibratedRed: 0.91, green: 0.96, blue: 0.99, alpha: 1))!
gradient.draw(in: NSRect(x: 0, y: 0, width: width, height: height), angle: -90)
func text(_ value: String, top: CGFloat, size: CGFloat, weight: NSFont.Weight, color: NSColor) {
    let attributes: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: size, weight: weight), .foregroundColor: color]
    let string = value as NSString
    let size = string.size(withAttributes: attributes)
    string.draw(at: NSPoint(x: (width - size.width) / 2, y: height - top - size.height), withAttributes: attributes)
}
text("安装 ZUT Campus", top: 35, size: 28, weight: .semibold,
     color: NSColor(calibratedRed: 0.08, green: 0.16, blue: 0.25, alpha: 1))
text("将图标拖入「应用程序」", top: 82, size: 15, weight: .medium,
     color: NSColor(calibratedRed: 0.31, green: 0.41, blue: 0.51, alpha: 1))
for x: CGFloat in [90, 430] {
    let rect = NSRect(x: x, y: 134, width: 160, height: 170)
    let card = NSBezierPath(roundedRect: rect, xRadius: 30, yRadius: 30)
    NSColor.white.withAlphaComponent(0.56).setFill()
    card.fill()
    NSColor.white.withAlphaComponent(0.95).setStroke()
    card.lineWidth = 1
    card.stroke()
}
let arrow = NSBezierPath()
arrow.move(to: NSPoint(x: 292, y: 220))
arrow.line(to: NSPoint(x: 388, y: 220))
arrow.move(to: NSPoint(x: 372, y: 236))
arrow.line(to: NSPoint(x: 388, y: 220))
arrow.line(to: NSPoint(x: 372, y: 204))
arrow.lineWidth = 4
arrow.lineCapStyle = .round
arrow.lineJoinStyle = .round
NSColor(calibratedRed: 0.22, green: 0.54, blue: 0.80, alpha: 0.85).setStroke()
arrow.stroke()
text("拖入后，从「应用程序」打开 ZUT Campus", top: 340, size: 13, weight: .regular,
     color: NSColor(calibratedRed: 0.39, green: 0.48, blue: 0.57, alpha: 1))
NSGraphicsContext.restoreGraphicsState()
try bitmap.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
