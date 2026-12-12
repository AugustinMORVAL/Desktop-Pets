"""Start the whole app for a few seconds, let every pet out, poke it, then quit. Exit 1 on any error.

    python tools/smoke.py            (real display: Windows, macOS)
    QT_QPA_PLATFORM=offscreen python tools/smoke.py   (Linux CI)
Uses a throwaway settings scope and a copy of assets/pets/, so it never touches your own pets or their settings.
"""
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PySide6.QtCore import QCoreApplication, QPoint, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

errors = []
sys.excepthook = lambda *e: errors.append("".join(traceback.format_exception(*e)))

QCoreApplication.setOrganizationName("DesktopPetsSmoke")
app = QApplication(sys.argv)
import pets  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
work = Path(tempfile.mkdtemp(prefix="pets-smoke-"))
shutil.copytree(ROOT / "assets" / "pets", work / "pets")
pets.hide_dock_icon()
tray, panel = pets.build_tray(app, work / "pets")
panel.catalogue.trash = lambda p: shutil.rmtree(p) or True  # never the real Trash


def check(ok, what):
    if not ok:
        errors.append(f"failed: {what}")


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
    # rename, remove and a new arrival, through the shop's own cards
    panel.pet_menu("cat", QPoint(10, 10))
    panel.menu.edit.setText("Tom")
    panel.menu.rename()
    check("tom" in shop.out() and (work / "pets" / "tom" / "tom").is_dir(), "rename keeps the pet out")
    panel.remove_pet("pony")
    check("pony" not in shop.names() and not (work / "pets" / "pony").exists(), "remove")
    sheet = work / "Smokey.webp"
    shutil.copy(ROOT / "assets" / "pets" / "raccoon" / "raccoon" / "sheet.webp", sheet)
    global arrival
    arrival = pets.NewPetCard(panel, str(sheet))  # not shown: a popup may be closed by focus changes here


def adopt():
    arrival.step()
    check(arrival.edit.text() == "Smokey", "new arrival's suggested name")
    arrival.family.setEditText("Dog")
    arrival.add()
    shop = panel.shop
    check(shop.family("dog") and "smokey" in shop.family("dog").variants and shop.is_out("smokey"), "adopt")
    check((work / "pets" / "dog" / "smokey").is_dir(), "a new arrival lands in its family's folder")
    check(not any((work / "pets" / ".incoming").iterdir()), "no draft left behind")


def window():
    """The Desktop Pets window drives the same shop: a switch, rename and remove on a row, a new arrival."""
    hub, shop = panel.hub, panel.shop
    hub.present()
    for page in ("play", "settings", "pets"):
        hub.go(page)
    pets_page = hub.page["pets"]
    was = shop.is_out("giraffe")
    pets_page.rows["giraffe"].switch.click()
    check(shop.is_out("giraffe") != was, "window: a switch lets a pet out or home")
    row = pets_page.rows["giraffe"]
    row.rename_btn.click()
    row.edit.setText("Gigi")
    row.rename_btn.click()
    check("gigi" in shop.names() and (work / "pets" / "gigi" / "gigi").is_dir(), "window: rename")
    row = pets_page.rows["gigi"]
    row.remove_btn.click()
    row.remove_btn.click()  # the second click removes
    check("gigi" not in shop.names() and "gigi" not in pets_page.rows, "window: remove")
    hub.go("add")
    add = hub.page["add"]
    add.load(str(work / "Smokey.webp"))
    add.worker.join()
    add.check()
    add.name.setText("Bandit")
    add.family.setEditText("Raccoon")
    add.add()
    check(shop.family_of("bandit") == "raccoon" and shop.is_out("bandit"), "window: add a pet to a family")
    check(hub.pages.currentWidget() is pets_page and "bandit" in pets_page.rows, "window: back on the pets page")


QTimer.singleShot(500, poke)
QTimer.singleShot(3000, adopt)
QTimer.singleShot(4000, window)
QTimer.singleShot(5500, app.quit)
app.exec()
print(f"pets out: {panel.shop.out()}")
shutil.rmtree(work, ignore_errors=True)
if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print("smoke OK")
