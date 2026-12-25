// Prints one JSON line every 5 s: front app, seconds since last input, screen locked.
// Reads no window titles, text, keys or web addresses, so macOS asks for no permission.
import Cocoa

let anyInput = CGEventType(rawValue: ~0)!

func sample() {
  let app = NSWorkspace.shared.frontmostApplication?.localizedName ?? "Unknown"
  let idle = CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: anyInput)
  let session = CGSessionCopyCurrentDictionary() as? [String: Any]
  let locked = session?["CGSSessionScreenIsLocked"] as? Bool ?? false
  let row: [String: Any] = ["t": Date().timeIntervalSince1970, "app": app, "idle": idle, "locked": locked]
  if let data = try? JSONSerialization.data(withJSONObject: row), let line = String(data: data, encoding: .utf8) {
    print(line)
    fflush(stdout)
  }
}

sample()
Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { _ in sample() }
RunLoop.main.run()
