// Prints one JSON line every 5 s: front app, seconds since last input, screen locked.
// With --details, and only if you allowed it in System Settings, also the front window's title and its page or file.
// It only ever reads: it changes nothing in other apps, sends nothing, and reads no page text, passwords or keys.
import ApplicationServices
import Cocoa

let anyInput = CGEventType(rawValue: ~0)!
let wanted = CommandLine.arguments.contains("--details")
let secret = ["1password", "bitwarden", "lastpass", "dashlane", "keepass", "enpass", "protonpass", "com.apple.passwords", "keychainaccess"]
let browsers = Set(NSWorkspace.shared.urlsForApplications(toOpen: URL(string: "https://example.com")!).compactMap { Bundle(url: $0)?.bundleIdentifier })
// The names these browsers end a normal window's title with. A private window has a note in brackets after the name.
let readable = ["com.google.Chrome": "Google Chrome", "org.chromium.Chromium": "Chromium"]

func read(_ element: AXUIElement, _ name: String) -> CFTypeRef? {
  var value: CFTypeRef?
  return AXUIElementCopyAttributeValue(element, name as CFString, &value) == .success ? value : nil
}
func text(_ value: CFTypeRef?) -> String {
  if let v = value, CFGetTypeID(v) == CFStringGetTypeID() { return v as! CFString as String }
  if let v = value, CFGetTypeID(v) == CFURLGetTypeID() { return (v as! CFURL as URL).absoluteString }
  return ""
}

/// The page's title, or nil unless this is surely a normal window: "Page - Google Chrome", then maybe a dash and a profile.
func normal(_ title: String, _ browser: String) -> String? {
  guard let end = title.range(of: " - " + browser, options: .backwards) else { return nil }
  let rest = title[end.upperBound...]
  let named = [" - ", " \u{2013} ", " \u{2014} "].contains(where: rest.hasPrefix)
  return (rest.isEmpty || named) && !rest.contains("(") ? String(title[..<end.lowerBound]) : nil
}

/// Safari's page address, or nil unless this is surely a normal window. Only normal windows have the tab group button,
/// and a private window adds words in the Mac's own language to the page's title.
func safari(_ window: AXUIElement, _ title: String) -> String? {
  var left = 200, normal = false, page: AXUIElement?
  func look(_ element: AXUIElement, _ depth: Int) {
    left -= 1
    if left < 0 || depth > 9 { return }
    if text(read(element, kAXRoleAttribute)) == "AXWebArea" { page = page ?? element; return }  // never into the page itself
    if text(read(element, "AXIdentifier")).hasPrefix("TabGroupPickerButton") { normal = true }
    for child in read(element, kAXChildrenAttribute) as? [AXUIElement] ?? [] { look(child, depth + 1) }
  }
  look(window, 0)
  guard normal, let found = page, !title.isEmpty, text(read(found, kAXDescriptionAttribute)) == title else { return nil }
  return text(read(found, kAXURLAttribute))
}

func details(_ app: NSRunningApplication) -> [String: Any] {
  let id = app.bundleIdentifier ?? ""
  if id.isEmpty || secret.contains(where: id.lowercased().contains) { return [:] }
  let element = AXUIElementCreateApplication(app.processIdentifier)
  AXUIElementSetMessagingTimeout(AXUIElementCreateSystemWide(), 1)  // how long we wait for a busy app; nothing changes in the app
  guard let w = read(element, kAXFocusedWindowAttribute), CFGetTypeID(w) == AXUIElementGetTypeID() else { return [:] }
  let window = w as! AXUIElement
  let title = text(read(window, kAXTitleAttribute)), document = text(read(window, kAXDocumentAttribute))
  if let name = readable[id] {
    guard let page = normal(title, name) else { return [:] }
    return ["title": page, "document": document]
  }
  if id == "com.apple.Safari" {
    guard let address = safari(window, title) else { return [:] }
    return ["title": title, "document": address]
  }
  if browsers.contains(id) { return [:] }  // we can't tell its private windows apart
  return ["title": title, "document": document]
}

func sample() {
  let app = NSWorkspace.shared.frontmostApplication
  let idle = CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: anyInput)
  let session = CGSessionCopyCurrentDictionary() as? [String: Any]
  let locked = session?["CGSSessionScreenIsLocked"] as? Bool ?? false
  var row: [String: Any] = ["t": Date().timeIntervalSince1970, "app": app?.localizedName ?? "Unknown", "idle": idle, "locked": locked]
  if wanted {
    let allowed = AXIsProcessTrusted()
    row["allowed"] = allowed
    if allowed, !locked, let app = app { row.merge(details(app)) { old, _ in old } }
  }
  if let data = try? JSONSerialization.data(withJSONObject: row), let line = String(data: data, encoding: .utf8) {
    print(line)
    fflush(stdout)
  }
}

if let i = CommandLine.arguments.firstIndex(of: "--check") {  // for the tests: which of these titles would be kept
  for title in CommandLine.arguments[(i + 1)...] { print(normal(title, "Google Chrome") ?? "(not kept)") }
  exit(0)
}
if CommandLine.arguments.contains("--ask") {
  _ = AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary)
}
sample()
Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { _ in sample() }
RunLoop.main.run()
