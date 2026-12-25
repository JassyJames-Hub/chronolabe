// The small Mac app around Chronolabe. macOS gives folder access to an app, not to a script, so this is
// what it asks about. Opened by hand it shows the page; started at login (--run) it keeps Chronolabe running.
import Cocoa

let info = Bundle.main.infoDictionary ?? [:]
let python = info["ChronolabePython"] as? String ?? "", script = info["ChronolabeScript"] as? String ?? ""

func fail(_ text: String) -> Never {
  FileHandle.standardError.write((text + "\n").data(using: .utf8)!)
  exit(0)  // a calm exit: login start only tries again after a crash
}

// Reading the script is what makes macOS ask, the first time; it waits here for the answer.
guard (try? Data(contentsOf: URL(fileURLWithPath: script))) != nil else {
  fail("Chronolabe can't read \(script). Allow it in System Settings, Privacy & Security, Files and Folders, or run --at-login again if you moved it.")
}

if CommandLine.arguments.contains("--run") {
  let child = Process()
  child.executableURL = URL(fileURLWithPath: python)
  child.arguments = [script]
  signal(SIGTERM, SIG_IGN)
  let stop = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .global())
  stop.setEventHandler { child.terminate() }
  stop.resume()
  do { try child.run() } catch { fail("Chronolabe can't start \(python): \(error.localizedDescription)") }
  child.waitUntilExit()
  exit(child.terminationStatus)
}

let key = URL(fileURLWithPath: script).deletingLastPathComponent().appendingPathComponent("../data/token")
guard let token = try? String(contentsOf: key, encoding: .utf8) else { fail("Chronolabe has not run yet.") }
NSWorkspace.shared.open(URL(string: "http://127.0.0.1:5610/?k=\(token)")!)
