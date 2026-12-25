// Draws the app icon. Run: swift assets/icon.swift <folder>.iconset && iconutil -c icns <folder>.iconset -o assets/icon.icns
import Cocoa

func color(_ hex: Int, _ alpha: CGFloat = 1) -> CGColor {
  CGColor(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255, blue: CGFloat(hex & 255) / 255, alpha: alpha)
}
let brass = color(0xE3AE4F), cream = color(0xFBF3E1), space = CGColorSpace(name: CGColorSpace.sRGB)!

func draw(_ px: Int) -> Data {
  let c = CGContext(data: nil, width: px, height: px, bitsPerComponent: 8, bytesPerRow: 0, space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
  let small = px <= 32, bold: CGFloat = small ? 1.35 : 1
  c.scaleBy(x: CGFloat(px) / 1024, y: CGFloat(px) / 1024)
  let tile = CGMutablePath()  // the soft square of a Mac icon
  for i in 0..<720 {
    let a = CGFloat(i) * .pi / 360, x = cos(a), y = sin(a)
    let p = CGPoint(x: 512 + 412 * copysign(pow(abs(x), 0.4), x), y: 512 + 412 * copysign(pow(abs(y), 0.4), y))
    if i == 0 { tile.move(to: p) } else { tile.addLine(to: p) }
  }
  tile.closeSubpath()
  c.saveGState()
  c.setShadow(offset: CGSize(width: 0, height: -10 * CGFloat(px) / 1024), blur: 24 * CGFloat(px) / 1024, color: color(0, 0.3))
  c.addPath(tile); c.setFillColor(color(0x1B5548)); c.fillPath()
  c.restoreGState()
  c.saveGState()
  c.addPath(tile); c.clip()
  c.drawLinearGradient(CGGradient(colorsSpace: space, colors: [color(0x23695A), color(0x143F36)] as CFArray, locations: nil)!,
                       start: CGPoint(x: 512, y: 924), end: CGPoint(x: 512, y: 100), options: [])
  c.restoreGState()

  let mid = CGPoint(x: 512, y: 470)
  func ring(_ at: CGPoint, _ r: CGFloat, _ width: CGFloat, _ ink: CGColor) {
    c.setStrokeColor(ink); c.setLineWidth(width); c.strokeEllipse(in: CGRect(x: at.x - r, y: at.y - r, width: 2 * r, height: 2 * r))
  }
  ring(CGPoint(x: 512, y: mid.y + 304), 42, 30 * bold, brass)  // the loop an astrolabe hangs from
  ring(mid, 238, 42 * bold, brass)
  if !small {
    ring(CGPoint(x: 512, y: mid.y + 42), 122, 12, color(0xE3AE4F, 0.5))  // the sun's path
    for h in 0..<12 {
      let a = CGFloat(h) * .pi / 6, long: CGFloat = h % 3 == 0 ? 30 : 14
      c.move(to: CGPoint(x: mid.x + 196 * cos(a), y: mid.y + 196 * sin(a)))
      c.addLine(to: CGPoint(x: mid.x + (196 - long) * cos(a), y: mid.y + (196 - long) * sin(a)))
    }
    c.setStrokeColor(brass); c.setLineWidth(12); c.setLineCap(.round); c.strokePath()
  }
  let a = CGFloat.pi / 4  // the rule, pointing at an hour
  c.move(to: CGPoint(x: mid.x - 62 * cos(a), y: mid.y - 62 * sin(a)))
  c.addLine(to: CGPoint(x: mid.x + 152 * cos(a), y: mid.y + 152 * sin(a)))
  c.setStrokeColor(cream); c.setLineWidth(36 * bold); c.setLineCap(.round); c.strokePath()
  let pin: CGFloat = small ? 0 : 40
  c.setFillColor(cream); c.fillEllipse(in: CGRect(x: mid.x - pin, y: mid.y - pin, width: 2 * pin, height: 2 * pin))
  c.setFillColor(color(0x1B5548)); c.fillEllipse(in: CGRect(x: mid.x - pin * 0.36, y: mid.y - pin * 0.36, width: pin * 0.72, height: pin * 0.72))
  return NSBitmapImageRep(cgImage: c.makeImage()!).representation(using: .png, properties: [:])!
}

let out = URL(fileURLWithPath: CommandLine.arguments[1])
try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
for size in [16, 32, 128, 256, 512] {
  try draw(size).write(to: out.appendingPathComponent("icon_\(size)x\(size).png"))
  try draw(size * 2).write(to: out.appendingPathComponent("icon_\(size)x\(size)@2x.png"))
}
