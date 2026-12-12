"""Start the whole app for a few seconds, let every pet out, poke it, then quit. Exit 1 on any error.

    python tools/smoke.py            (real display: Windows, macOS)
    QT_QPA_PLATFORM=offscreen python tools/smoke.py   (Linux CI)
Uses a throwaway settings scope and a copy of pets/, so it never touches your own pets or their settings.
"""
import shutil
import sys
import tempfile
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

ROOT = Path(__file__).resolve().parents[1]
work = Path(tempfile.mkdtemp(prefix="pets-smoke-"))
shutil.copytree(ROOT / "pets", work / "pets")
pets.hide_dock_icon()
tray, panel = pets.build_tray(app, work / "pets")


def poke():
    shop = panel.shop
    shop.set_all(True)
    for action in ("call", "treat", "play", "nap"):
        shop.interact(action)
    shop.set_size(pets.SIZES["Large"])
    shop.set_chase(False)
    panel.popup_at(tray.geometry())
    panel.open_variants("dog")
    shop.toggle("dog", "puppy")
    shop.set_family("dog", False)


QTimer.singleShot(500, poke)
QTimer.singleShot(4000, app.quit)
app.exec()
print(f"pets out: {panel.shop.out()}")
shutil.rmtree(work, ignore_errors=True)
if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print("smoke OK")
