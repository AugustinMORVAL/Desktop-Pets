"""Removing a pet (from its card) or a family (from its row) destroys the row under the mouse: that must not take
the app down.
In a process of its own, since the failure is a segfault."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"

SCRIPT = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from catalogue import Catalogue
from hub import Hub
from shop import Shop

tmp, page = Path(sys.argv[2]), sys.argv[3]
QSettings.setDefaultFormat(QSettings.IniFormat)  # never the user's own settings
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp / "settings"))
app = QApplication([])
app.setOrganizationName("DesktopPetsTest")


class Stage:
    def __getattr__(self, _):
        return lambda *a: None


stock = Catalogue(tmp / "pets", lambda folder: bool(folder.rename(tmp / "trashed")))
shop = Shop([(e.name, e.species) for e in stock.pets()], QSettings(), Stage())
shop.create_family("Crew", ["rex"])
shop.create_family("Pals", ["tom"])
hub = Hub(shop, stock, {"Small": 0.45}, quit=app.quit)
hub.go(page)
hub.resize(1600, 1200)  # room for the whole row, however wide the system's fonts are
hub.show()
assert QTest.qWaitForWindowExposed(hub)
row = hub.page["pets"].rows["rex"] if page == "pets" else hub.page["families"].boxes["Crew"]
place = row if page == "pets" else row.remove_btn
QTest.qWait(50)
where = place.mapTo(hub, place.rect().center())
QTest.mouseMove(hub.windowHandle(), where)
assert place.underMouse(), f"mouse at {where}, over {hub.childAt(where)}, window {hub.geometry()}"
if page == "pets":
    QTest.mouseClick(hub.windowHandle(), Qt.LeftButton, Qt.NoModifier, where)
    row = hub.card
    row.edit_btn.click()
for _ in range(2):  # the first click arms the button, the second removes
    QTest.qWait(50)
    row.remove_btn.click()
QTest.qWait(50)  # the old row is destroyed here
assert "rex" not in shop.names() if page == "pets" else [f.name for f in shop.families()] == ["Pals"]
assert hub.card is None
box = hub.page["families"].boxes["Pals"]  # and the buttons still answer the mouse: boxed under it, flat elsewhere
hub.go("families")
QTest.mouseMove(hub.windowHandle(), QPoint(5, 5))
QTest.qWait(50)
assert box.rename_btn.property("quiet") is True
QTest.mouseMove(hub.windowHandle(), box.mapTo(hub, box.rect().center()))
QTest.qWait(50)
assert box.rename_btn.property("quiet") is False
print("still running")
"""


@pytest.mark.parametrize("page", ["pets", "families"])
def test_removing_the_row_under_the_mouse_keeps_the_app_running(page, tmp_path, sheet):
    pytest.importorskip("PySide6.QtWidgets")
    for name in ("rex", "tom"):
        sheet(tmp_path / "pets" / name / name / "sheet.png")
    done = subprocess.run([sys.executable, "-c", SCRIPT, str(SRC), str(tmp_path), page], capture_output=True, text=True,
                          env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "still running" in done.stdout
