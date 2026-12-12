"""Start the whole app for a few seconds, let every pet out, poke it, then quit. Exit 1 on any error.

    python tools/smoke.py            (real display: Windows, macOS)
    QT_QPA_PLATFORM=offscreen python tools/smoke.py   (Linux CI)
Uses a throwaway settings scope so it never touches your own pets' settings.
"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QCoreApplication, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

errors = []
sys.excepthook = lambda *e: errors.append("".join(traceback.format_exception(*e)))

QCoreApplication.setOrganizationName("DesktopPetsSmoke")
app = QApplication(sys.argv)
import pets  # noqa: E402

pets.hide_dock_icon()
tray, panel = pets.build_tray(app)


def poke():
    panel.set_all(True)
    for action in ("call", "treat", "play", "nap"):
        panel.everyone(lambda p, a=action: p.perform(a))
    panel.popup_at(tray.geometry())


QTimer.singleShot(500, poke)
QTimer.singleShot(4000, app.quit)
app.exec()
print(f"pets out: {sorted(panel.pets)}")
if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print("smoke OK")
