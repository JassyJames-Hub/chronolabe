"""Start Chronolabe when you log in, as a macOS launch agent, and undo it again."""
import os
import plistlib
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "ai.chronolabe.app"
APP = os.path.expanduser("~/Applications/Chronolabe.app")
AGENT = os.path.expanduser("~/Library/LaunchAgents/%s.plist" % NAME)
LOG = os.path.expanduser("~/Library/Logs/Chronolabe.log")
BINARY = os.path.join(APP, "Contents", "MacOS", "Chronolabe")
ICON = os.path.join(HERE, "..", "assets", "icon.icns")
DOMAIN = "gui/%d" % os.getuid()


def info(script):
    why = "Chronolabe notices which project files change, by name and time. It never opens them."
    return dict(CFBundleIdentifier=NAME, CFBundleName="Chronolabe", CFBundleExecutable="Chronolabe",
                CFBundlePackageType="APPL", CFBundleShortVersionString="0.1", LSUIElement=True, CFBundleIconFile="icon",
                NSDocumentsFolderUsageDescription=why, NSDesktopFolderUsageDescription=why,
                NSDownloadsFolderUsageDescription=why, ChronolabePython=sys.executable, ChronolabeScript=script)


def agent():
    return dict(Label=NAME, ProgramArguments=[BINARY, "--run"], RunAtLoad=True, KeepAlive=dict(SuccessfulExit=False),
                ThrottleInterval=30, StandardErrorPath=LOG, AssociatedBundleIdentifiers=[NAME])


def _read(path):
    try:
        with open(path, "rb") as f:
            return plistlib.load(f)
    except (OSError, plistlib.InvalidFileException):
        return None


def _ours():
    """Never touch another app that happens to have the same name."""
    if os.path.exists(APP) and (_read(os.path.join(APP, "Contents", "Info.plist")) or {}).get("CFBundleIdentifier") != NAME:
        sys.exit("%s belongs to something else; Chronolabe left it alone." % APP)


def _build(script):
    source, plist = os.path.join(HERE, "app.swift"), os.path.join(APP, "Contents", "Info.plist")
    if _read(plist) == info(script) and os.path.exists(BINARY) \
            and os.path.getmtime(BINARY) >= max(os.path.getmtime(source), os.path.getmtime(ICON)):
        return  # a rebuilt app is a new app to macOS, and it would ask for access again
    os.makedirs(os.path.dirname(BINARY), exist_ok=True)
    os.makedirs(os.path.join(APP, "Contents", "Resources"), exist_ok=True)
    shutil.copyfile(ICON, os.path.join(APP, "Contents", "Resources", "icon.icns"))
    with open(plist, "wb") as f:
        plistlib.dump(info(script), f)
    subprocess.run(["swiftc", "-O", source, "-o", BINARY], check=True)
    subprocess.run(["codesign", "--force", "--sign", "-", APP], check=True, stderr=subprocess.DEVNULL)


def _stop():
    subprocess.run(["launchctl", "bootout", "%s/%s" % (DOMAIN, NAME)], stderr=subprocess.DEVNULL)


def on(script):
    _ours()
    _build(script)
    _stop()
    os.makedirs(os.path.dirname(AGENT), exist_ok=True)
    with open(AGENT, "wb") as f:
        plistlib.dump(agent(), f)
    subprocess.run(["launchctl", "enable", "%s/%s" % (DOMAIN, NAME)], check=True)
    for last in (False, True):  # macOS can need a moment to let go of the old one
        if subprocess.run(["launchctl", "bootstrap", DOMAIN, AGENT], stderr=None if last else subprocess.DEVNULL).returncode == 0:
            break
        if last:
            sys.exit("macOS did not accept the login item.")
        subprocess.run(["sleep", "3"])
    print("Chronolabe now runs, and starts each time you log in.\n"
          "If your Mac asks whether Chronolabe may use a folder, allow it.\n"
          "To see your day, open Chronolabe from the Applications folder in your home folder.")


def off():
    _ours()
    _stop()
    if os.path.exists(AGENT):
        os.remove(AGENT)
    if os.path.exists(APP):
        shutil.rmtree(APP)
    print("Chronolabe is stopped and no longer starts at login. Your record is still in the data folder.")
