// Zeichnet das App-Symbol (leuchtendes ">_" auf dunklem Grund) als .iconset. Aufruf: icon <ordner.iconset>
import Cocoa

func render(_ px: Int) -> Data? {
    guard let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                                     hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0),
          let ctx = NSGraphicsContext(bitmapImageRep: rep) else { return nil }
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = ctx
    let s = CGFloat(px)
    let inset = s * 0.055
    let body = NSRect(x: inset, y: inset, width: s - 2 * inset, height: s - 2 * inset)
    let shape = NSBezierPath(roundedRect: body, xRadius: s * 0.225, yRadius: s * 0.225)
    NSGradient(colors: [NSColor(red: 0.04, green: 0.09, blue: 0.06, alpha: 1), NSColor(red: 0.07, green: 0.20, blue: 0.12, alpha: 1)])!
        .draw(in: shape, angle: -90)
    NSColor(red: 0.29, green: 0.87, blue: 0.5, alpha: 0.35).setStroke()
    shape.lineWidth = max(1, s * 0.008)
    shape.stroke()

    let glow = NSShadow()
    glow.shadowColor = NSColor(red: 0.29, green: 0.87, blue: 0.5, alpha: 0.85)
    glow.shadowBlurRadius = s * 0.05
    glow.shadowOffset = .zero
    let attrs: [NSAttributedString.Key: Any] = [
        .font: NSFont.monospacedSystemFont(ofSize: s * 0.46, weight: .bold),
        .foregroundColor: NSColor(red: 0.29, green: 0.87, blue: 0.5, alpha: 1),
        .shadow: glow,
    ]
    let text = NSAttributedString(string: ">_", attributes: attrs)
    let size = text.size()
    text.draw(at: NSPoint(x: (s - size.width) / 2, y: (s - size.height) / 2 - s * 0.01))
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])
}

guard CommandLine.arguments.count > 1 else { print("Aufruf: icon <ordner.iconset>"); exit(2) }
let dir = CommandLine.arguments[1]
try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
let sizes: [(String, Int)] = [("16x16", 16), ("16x16@2x", 32), ("32x32", 32), ("32x32@2x", 64), ("128x128", 128), ("128x128@2x", 256),
                              ("256x256", 256), ("256x256@2x", 512), ("512x512", 512), ("512x512@2x", 1024)]
for (name, px) in sizes {
    guard let png = render(px) else { print("Fehler bei \(name)"); exit(1) }
    try png.write(to: URL(fileURLWithPath: dir + "/icon_\(name).png"))
}
