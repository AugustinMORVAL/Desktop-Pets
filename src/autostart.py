"""Starting with the computer: a registry value on Windows, a launch agent on a Mac. Qt-free (docs/adr/0001).

A launch agent is a small file macOS reads at login; it needs no permission and no signed app. Writing it starts
nothing now, and deleting it is enough to turn it off. Both start this copy of the app with BACKGROUND.
"""
import plistlib
import sys
from pathlib import Path

BACKGROUND = "--background"  # started at login: straight to the tray, no window
IS_WIN, IS_MAC = sys.platform.startswith("win"), sys.platform == "darwin"
FROZEN = getattr(sys, "frozen", False)
SCRIPT = Path(__file__).resolve().with_name("pets.py")  # what to run when it isn't a built app
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
BUNDLE = "io.github.augustinmorval.desktoppets"  # the Mac app's identifier (.github/workflows/release.yml)
AGENT = Path.home() / "Library" / "LaunchAgents" / f"{BUNDLE}.plist"

AVAILABLE = IS_WIN or IS_MAC


def command():
    """What starts this copy of the app, as a list."""
    if FROZEN:
        return [sys.executable, BACKGROUND]
    quiet = Path(sys.executable).with_name("pythonw.exe")  # Windows: Python without a console window
    return [str(quiet if quiet.exists() else sys.executable), str(SCRIPT), BACKGROUND]


def why_not():
    """Why it can't be turned on from here, or ""."""
    # opened from the disk image, or from Downloads (macOS then runs it from a hidden copy): gone at the next login
    if IS_MAC and FROZEN and (sys.executable.startswith("/Volumes/") or "/AppTranslocation/" in sys.executable):
        return "Drag Desktop Pets into Applications first, then open it from there."
    return ""


def enabled():
    if IS_MAC:
        return AGENT.is_file()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "DesktopPets")
            return True
    except (ImportError, OSError):
        return False


def turn(on):
    """Returns what to tell the user if it didn't work, or ""."""
    if on and why_not():
        return why_not()
    try:
        _mac(on) if IS_MAC else _windows(on)
    except OSError as e:
        return f"That didn't work: {e.strerror or e}."
    return ""


def keep_up():
    """If it is on, start this copy from now on, wherever it now lives."""
    if AVAILABLE and enabled():
        turn(True)


def _mac(on):
    if not on:
        AGENT.unlink(missing_ok=True)
        return
    agent = plistlib.dumps({
        "Label": BUNDLE, "ProgramArguments": command(), "RunAtLoad": True,
        "LimitLoadToSessionType": "Aqua",  # only when someone logs in at the screen
        "ProcessType": "Interactive",  # not slowed down like background work
        "AssociatedBundleIdentifiers": BUNDLE,  # shown under the app's name in System Settings
    })
    if AGENT.is_file() and AGENT.read_bytes() == agent:
        return
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    AGENT.write_bytes(agent)


def _windows(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            line = " ".join(a if a == BACKGROUND else f'"{a}"' for a in command())
            winreg.SetValueEx(k, "DesktopPets", 0, winreg.REG_SZ, line)
            return
        try:
            winreg.DeleteValue(k, "DesktopPets")
        except OSError:
            pass  # it wasn't on
