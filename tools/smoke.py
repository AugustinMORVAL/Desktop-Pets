"""Start the whole app for a few seconds, let every pet out, poke it, then quit. Exit 1 on any error.

    python tools/smoke.py            (real display: Windows, macOS)
    QT_QPA_PLATFORM=offscreen python tools/smoke.py   (Linux CI)
Uses a throwaway settings scope and a copy of assets/pets/, so it never touches your own pets or their settings.
"""
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QImage, QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

errors = []
sys.excepthook = lambda *e: errors.append("".join(traceback.format_exception(*e)))

QCoreApplication.setOrganizationName("DesktopPetsSmoke")
app = QApplication(sys.argv)
QSettings().clear()  # the throwaway scope: what an earlier run left (families too) is forgotten
import pets  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
work = Path(tempfile.mkdtemp(prefix="pets-smoke-"))
shutil.copytree(ROOT / "assets" / "pets", work / "pets")
(work / "home" / ".claude").mkdir(parents=True)  # never your own AI tools' settings
Path.home = lambda: work / "home"
pets.hide_dock_icon()
tray, panel = pets.build_tray(app, work / "pets", work / "signals")
panel.catalogue.trash = lambda p: shutil.rmtree(p) or True  # never the real Trash
updates = panel.hub.updates
print(f"this computer asks for less motion: {panel.hub.companion.reduced_motion}")
panel.hub.companion.set_reduced_motion(False)  # the checks below are about pets that move
NEWER = (b'{"tag_name": "v99.0.0", "html_url": "https://example.invalid/r", "draft": false, "prerelease": false, '
         b'"assets": []}')
updates.fetch = lambda url: NEWER  # never GitHub: a pretend release, newer than any
announced = []
updates.announce = announced.append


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
    shop.toggle("biscuit")
    # a family: let out from its spot on the shelf, it sends everyone else home
    shop.create_family("Pack", ["honey", "kuma", "olive"])
    check("Pack" in panel.family_cards, "a new family gets a spot on the shelf")
    panel.family_cards["Pack"].click()
    check(set(shop.out()) == {"olive", "honey", "kuma"}, "letting a family out brings exactly its pets out")
    # rename, remove and a new arrival, through the shop's own cards
    panel.pet_menu("olive", QPoint(10, 10))
    panel.menu.edit.setText("Tom")
    panel.menu.rename()
    check("tom" in shop.out() and (work / "pets" / "cat" / "tom").is_dir(), "rename keeps the pet out, in its species")
    check("tom" in shop.family("Pack").pets, "a renamed pet stays in its family")
    panel.remove_pet("pinky_pie")
    check("pinky_pie" not in shop.names() and not (work / "pets" / "pony").exists(), "remove")
    sheet = work / "Smokey.webp"
    shutil.copy(ROOT / "assets" / "pets" / "raccoon" / "rascal" / "sheet.webp", sheet)
    global arrival
    arrival = pets.NewPetCard(panel, str(sheet))  # not shown: a popup may be closed by focus changes here


def adopt():
    arrival.step()
    check(arrival.edit.text() == "Smokey", "new arrival's suggested name")
    arrival.species.setEditText("Dog")
    arrival.add()
    shop = panel.shop
    check(shop.species_of("smokey") == "dog" and shop.is_out("smokey"), "adopt")
    check((work / "pets" / "dog" / "smokey").is_dir(), "a new arrival lands in its species' folder")
    check(not any((work / "pets" / ".incoming").iterdir()), "no draft left behind")


def day():
    """Focus, breathing, and an AI tool that needs the user, as told by a pet in its bubble."""
    hub, shop, it = panel.hub, panel.shop, panel.hub.companion
    windows = shop.stage.windows
    first = shop.out()[0]
    hub.go("focus")
    focus = hub.page["focus"]
    focus.start.click()
    check(shop.rest == "asleep" and "Focusing" in focus.hero.sub.text(), "focus: pets sleep while it lasts")
    hub.tick()
    focus.skip.click()
    check(windows[first][0].bubble.isVisible() and "break" in windows[first][0].bubble.text, "focus: a pet says it's a break")
    windows[first][0].bubble.grab()  # draws it
    focus.stop.click()
    check(not windows[first][0].bubble.isVisible(), "focus: stopped, the pet has nothing more to say")
    menu = QMenu()
    pets.fill_day_menu(menu, it, shop, first)
    check([a.text() for a in menu.actions()][:2] == ["Breathe with me", "Start focus (25 min)"], "a pet's menu")
    windows[first][0].on_menu(QPoint(200, 200))
    check(shop.stage.menu.actions()[-1].text().endswith("goes home"), "a right-click opens the pet's menu")
    shop.stage.menu.close()
    hub.go("play")
    next(b for b in hub.page["play"].paces.buttons() if b.value == "calm").click()
    check(shop.pace == "calm" and windows[first][0].life.pace == "calm", "play: the pace reaches the pets")
    shop.set_pace("balanced")
    # AI tools: connect one in a pretend home folder, then let it signal
    hub.go("ai")
    ai = hub.page["ai"]
    check("claude" in ai.switches, "ai: a tool found on the computer can be connected")
    ai.switches["claude"].click()
    check(hub.tools.connected("claude") and ai.message.property("tone") == "success", "ai: connect")
    (work / "signals" / "claude-1").write_text("needs\n/work/my app\n")
    it.tick(time.time())
    check("my app" in windows[first][0].bubble.text and "claude-1" in ai.times, "ai: a pet says who needs you, and the page")
    hub.tick()
    windows[first][0].bubble.clicked()
    check(not windows[first][0].bubble.isVisible(), "ai: a click takes the bubble away")
    ai.switches["claude"].click()
    check(not hub.tools.connected("claude") and not (work / "signals" / "claude-1").exists(), "ai: disconnect")
    hub.go("home")


def window():
    """The Desktop Pets window drives the same shop: a switch, rename and remove on a row, a new arrival."""
    hub, shop = panel.hub, panel.shop
    hub.present()
    check(hub.pages.currentWidget() is hub.page["home"], "home: the window opens on Home")
    for page in ("play", "settings", "families", "pets", "home"):
        hub.go(page)
    # Home: a random idea goes to "Make your own" on Add a pet
    home = hub.page["home"]
    home.random_idea()
    idea = home.describe.text()
    home.make()
    check(hub.pages.currentWidget() is hub.page["add"] and hub.page["add"].describe.text() == idea,
          "home: Make it opens Add a pet with the description")
    hub.page["add"].describe.clear()
    hub.go("home")
    # Settings: its sections take the sidebar's place, Back returns to where it was opened from
    hub.go("play")
    hub.go("settings")
    settings = hub.page["settings"]
    check(hub.sidebar.currentWidget() is settings.nav, "settings: its sections fill the sidebar")
    for key, _ in settings.SECTIONS:
        settings.show_section(key)
    settings.palette_tiles[1].preview.click()
    hub.step_zoom(1)
    check(hub.palette == "warm" and hub.zoom == 1.1, "settings: palette and text size apply")
    hub.step_zoom(0)
    hub.set_palette("neutral")
    settings.copy_info()
    hub.back()
    check(hub.pages.currentWidget() is hub.page["play"] and hub.sidebar.currentWidget() is hub.main_side,
          "settings: back to the page it was opened from")
    hub.go("pets")
    pets_page = hub.page["pets"]
    was = shop.is_out("noodle")
    pets_page.rows["noodle"].switch.click()
    check(shop.is_out("noodle") != was, "window: a switch lets a pet out or home")
    row = pets_page.rows["noodle"]
    row.looks_btn.click()
    hub.tick()
    check(row.looks.isVisibleTo(row), "window: a pet row opens its animations")
    # the frame manager: drag frames and animations, crop, undo; the pet on screen shows the edits at once
    if not shop.is_out("noodle"):
        shop.toggle("noodle")
    row.frames_btn.click()
    fm = row.manager
    QCoreApplication.processEvents()
    check(fm is not None and fm.isVisible(), "frames: the manager opens")
    stock = panel.catalogue
    frame = lambda a, i: stock.frame("noodle", a, i).read_bytes()  # noqa: E731

    def drag(widget, start, end, mods=Qt.NoModifier):
        QTest.mousePress(widget, Qt.LeftButton, mods, start)
        QCoreApplication.sendEvent(widget, QMouseEvent(QEvent.MouseMove, QPointF(end),
                                                       QPointF(widget.mapToGlobal(end)), Qt.NoButton, Qt.LeftButton, mods))
        widget.grab()  # paints the drag
        QTest.mouseRelease(widget, Qt.LeftButton, mods, end)

    at = lambda a, i=None: fm.grid.rect_of(a, i).center().toPoint()  # noqa: E731
    walk, run = frame("walk", 0), frame("run", 0)
    drag(fm.grid, at("walk", 0), at("run", 0))
    check((frame("walk", 0), frame("run", 0)) == (run, walk), "frames: dragging swaps two frames")
    window_pet = panel.shop.stage.windows["noodle"][0]
    shown = window_pet.raw[("walk", 0)].toImage()
    check(shown == QImage(str(stock.frame("noodle", "walk", 0))).convertToFormat(shown.format()),
          "frames: the pet on screen shows the edit")
    fm.undo_btn.click()
    check((frame("walk", 0), frame("run", 0)) == (walk, run), "frames: Undo")
    drag(fm.grid, at("walk", 0), at("walk", 1), Qt.AltModifier)
    check(frame("walk", 1) == walk, "frames: Alt-drag copies a frame")
    drag(fm.grid, at("walk"), at("run"))
    check(frame("run", 0) == walk, "frames: dragging a name swaps animations")
    fm.all_btn.click()
    check((frame("walk", 0), frame("run", 0)) == (walk, run), "frames: Reset all")
    fm.select(("walk", 0))
    r = fm.crop.box_rect()
    drag(fm.crop, QPointF(r.right(), r.center().y()).toPoint(), QPointF(r.center().x(), r.center().y()).toPoint())
    check(frame("walk", 0) != walk, "frames: dragging the crop's side cuts the frame again")
    if os.environ.get("SHOT"):
        fm.grab().save(os.environ["SHOT"])
    fm.crop_btn.click()
    check(frame("walk", 0) == walk, "frames: Reset crop")
    fm.accept()
    row.rename_btn.click()
    row.edit.setText("Gigi")
    row.rename_btn.click()
    check("gigi" in shop.names() and (work / "pets" / "giraffe" / "gigi").is_dir(), "window: rename")
    row = pets_page.rows["gigi"]
    row.remove_btn.click()
    row.remove_btn.click()  # the second click removes
    check("gigi" not in shop.names() and "gigi" not in pets_page.rows, "window: remove")
    shop.create_family("Bandits", [])
    hub.go("add")
    add = hub.page["add"]
    add.fam_chips["Bandits"].click()
    check(add.example.isVisibleTo(add) and not add.example.pm.isNull(), "window: the banner shows an example sheet")
    add.load(str(work / "Smokey.webp"))
    add.worker.join()
    add.check()
    check(add.looks_row.isVisibleTo(add), "window: a new arrival shows every animation")
    hub.tick()
    add.name.setText("Bandit")
    add.species.setEditText("Raccoon")
    add.add()
    check(shop.species_of("bandit") == "raccoon" and shop.is_out("bandit"), "window: add a pet to a species")
    check(hub.pages.currentWidget() is pets_page and "bandit" in pets_page.rows, "window: back on the pets page")
    check(shop.families_of("bandit") == ["Bandits"], "window: a new pet joins the families picked")
    check(not any(c.isChecked() for c in add.fam_chips.values()), "window: the family picks are cleared after adding")
    # families page: build one, pick its pets, let it out, rename, delete
    hub.go("families")
    fam_page = hub.page["families"]
    fam_page.name.setText("Night owls")
    fam_page.create()
    box = fam_page.boxes.get("Night owls")
    check(box is not None and not box.editor.isHidden(), "window: a new family opens its pet picker")
    before = set(shop.family("Night owls").pets)
    check(before == set(shop.out()), "window: a new family starts with the pets out")
    box.chips["bandit"].click()
    box.chips["kuma"].click()
    check(set(shop.family("Night owls").pets) == before ^ {"bandit", "kuma"},
          "window: chips put pets in a family or take them out")
    box.let_btn.click()
    check(shop.family_is_out("Night owls"), "window: let a family out")
    box.rename_btn.click()
    box.edit.setText("Owls")
    box.rename_btn.click()
    check(shop.family("Owls") and "Owls" in fam_page.boxes, "window: rename a family")
    box = fam_page.boxes["Owls"]
    box.remove_btn.click()
    box.remove_btn.click()
    check(shop.family("Owls") is None and "Owls" not in fam_page.boxes, "window: delete a family")


QTimer.singleShot(500, poke)
QTimer.singleShot(3000, adopt)
QTimer.singleShot(4000, day)
QTimer.singleShot(4200, window)


def when_idle(then, wait=10_000):
    """Runs then() once the update worker has answered: a slow runner can't be beaten by a fixed delay."""
    left = [wait]

    def poll():
        left[0] -= 50
        if updates.busy and left[0] > 0:
            QTimer.singleShot(50, poll)
        else:
            then()
    QTimer.singleShot(50, poll)


def look_for_update():
    updates.check(by_hand=True)
    check(updates.busy, "updates: Check now looks in the background")
    when_idle(update_found)


def update_found():
    settings = panel.hub.page["settings"]
    check(updates.release is not None and updates.release.version == "99.0.0", "updates: a newer release is found")
    check(not settings.update_btn.isHidden() and "99.0.0" in settings.update_line.text(),
          "updates: Settings offers Update now")
    check([r.version for r in announced] == ["99.0.0"], "updates: the tray announces it")
    updates.check()
    when_idle(announced_once)


def announced_once():
    check(len(announced) == 1, "updates: a version is announced only once")
    second_launch()


def second_launch():
    hub = panel.hub
    hub.close()
    check(QSettings().value("tips/closed_to_tray", False, type=bool) or not tray.isVisible(),
          "close: the tray says where the app went")
    check(not hub.isVisible(), "close: the window hides, the app goes on")
    name = f"DesktopPetsSmoke-{os.getpid()}"
    global server
    server = pets.listen_for_copies(hub.present, name)
    check(pets.tell_running_copy(name), "second launch: finds the running copy")
    QTimer.singleShot(700, opened_again)


def opened_again():
    check(panel.hub.isVisible(), "second launch: the running copy shows its window")
    check(pets.BACKGROUND in pets.autostart_command(), "login start: straight to the tray")
    app.quit()


# after the app's own first look (Updates.FIRST), so the two can't overlap
QTimer.singleShot(pets.Updates.FIRST + 600, lambda: when_idle(look_for_update))
app.exec()
print(f"pets out: {panel.shop.out()}")
shutil.rmtree(work, ignore_errors=True)
if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print("smoke OK")
