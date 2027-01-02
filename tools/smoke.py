"""Start the whole app for a few seconds, let every pet out, poke it, then quit. Exit 1 on any error.

    python tools/smoke.py            (real display: Windows, macOS)
    QT_QPA_PLATFORM=offscreen python tools/smoke.py   (Linux CI)
Uses a throwaway settings scope and a copy of assets/pets/, so it never touches your own pets or their settings.
"""
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PIL import Image  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QRect, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QContextMenuEvent, QFileOpenEvent, QFocusEvent, QImage, QMouseEvent  # noqa: E402
from PySide6.QtNetwork import QLocalSocket  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QMenu, QPushButton, QScrollArea  # noqa: E402

os.environ["PETS_MARKET_URL"] = "https://market.invalid"  # a pretend marketplace, never a real one
errors = []
sys.excepthook = lambda *e: errors.append("".join(traceback.format_exception(*e)))

QCoreApplication.setOrganizationName("DesktopPetsSmoke")
import autostart  # noqa: E402
import focus_timer  # noqa: E402
import list_page  # noqa: E402
import market_page  # noqa: E402
import pets  # noqa: E402
from hub import PET_IDEAS, ZOOMS, FocusRing  # noqa: E402
from market import Friend, report_url  # noqa: E402
from rough_day import HELP  # noqa: E402

app = pets.App(sys.argv)
QSettings().clear()  # the throwaway scope: what an earlier run left (families too) is forgotten

ROOT = Path(__file__).resolve().parents[1]
work = Path(tempfile.mkdtemp(prefix="pets-smoke-"))
app.setQuitOnLastWindowClosed(False)  # as in main()
autostart.AGENT = work / "LaunchAgents" / "pets.plist"  # never your own login items
shutil.copytree(ROOT / "assets" / "pets", work / "pets")
pets.hide_dock_icon()
pets.reduced = lambda motion: False  # whatever this computer asks for: CI's Macs and Windows PCs ask for less motion
tray, panel = pets.build_tray(app, work / "pets")
panel.catalogue.trash = lambda p: shutil.rmtree(p) or True  # never the real Trash
updates = panel.hub.updates
NEWER = (b'{"tag_name": "v99.0.0", "html_url": "https://example.invalid/r", "draft": false, "prerelease": false, '
         b'"assets": []}')
updates.fetch = lambda url: NEWER  # never GitHub: a pretend release, newer than any
announced = []
updates.announce = announced.append
market = panel.hub.market
posted, asked = [], []
broken = set()  # paths answered with nonsense
circle = {"code": None, "friends": [], "requests": [], "asked": 0, "pets": []}  # what the server knows of your friends
notices = []
tray.showMessage = lambda *words: notices.append(words[:2])


TOM = {"id": "7" * 32, "name": "Tom <b>"}


def pretend_market(request, timeout):
    """The server's answers: Zoé shares two pets and their family."""
    path = request.full_url.removeprefix("https://market.invalid")
    asked.append(path)
    sheet = ROOT / "assets" / "pets" / "raccoon" / "rascal" / "sheet.webp"
    if request.get_method() != "GET":
        posted.append((request.get_method(), path, request.data))
        if path == "/friends/code":
            circle["code"] = "ABCDEFGHJK"
        if path == f"/friends/{TOM['id']}":
            circle["requests"].remove(TOM)
            if request.get_method() == "POST":
                circle["friends"].append(TOM)
        if path == "/friends":
            circle["asked"] += 1
        return io.BytesIO(json.dumps({"id": "mine", "version": "v1", "ok": True,
                                      "private": b'"visibility": ["' in (request.data or b"")}).encode())
    if path == "/friends":
        return io.BytesIO(json.dumps(circle).encode())
    if path == "/catalog":
        pet = {"species": "raccoon", "version": "v1", "creator": "h", "by": "Zoé", "downloads": 2, "config": {},
               "bio": {"text": "Steals <b>socks</b>.", "likes": "bins"}}
        return io.BytesIO(json.dumps({
            "pets": [{**pet, "id": "p1", "name": "bandito"},
                     {**pet, "id": "p2", "name": "biscuit", "species": "dog", "downloads": 9}],
            "families": [{"id": "f1", "name": "Masks", "creator": "h", "by": "Zoé", "pets": ["p1", "p2"]}],
        }).encode())
    if path in broken:
        return io.BytesIO(b"nope")
    return io.BytesIO(sheet.read_bytes())  # a sheet, and good enough as a preview


market.opener = pretend_market


def check(ok, what):
    if not ok:
        errors.append(f"failed: {what}")


def pause_when_locked():
    clock, pet = pets.ticker(), pets.ticker().pets[0]
    print(f"screen hidden here: {pets.screen_hidden()}")  # the real answer, for the CI log
    pets.screen_hidden = lambda: True
    clock.since_look, before = clock.LOOK_S, pet.life.t
    clock.tick()
    check(pet.life.t == before and clock.timer.interval() == clock.HIDDEN_MS, "locked screen: pets pause")
    pets.screen_hidden = lambda: False  # and for the rest of the run, whatever the machine says
    clock.tick()
    check(clock.timer.interval() < clock.HIDDEN_MS, "unlocked: pets go on")


def poke():
    check(pets.qt_rect(QRect(1920, 0, 1920, 1080)) == pets.Rect(1920, 0, 3840, 1080), "neighbouring screens touch")
    shop = panel.shop
    shop.set_all(True)
    pause_when_locked()
    for action in ("call", "treat", "play", "nap"):
        shop.interact(action)
    shop.set_size(pets.SIZES["Large"])
    shop.set_chase(False)
    panel.popup_at(tray.geometry())
    shop.toggle("biscuit")
    # a family: let out from its spot on the shelf, it sends everyone else home
    shop.create_family("Pack", ["honey", "kuma", "mistigri"])
    check("Pack" in panel.family_cards, "a new family gets a spot on the shelf")
    bar = panel.scroll.verticalScrollBar()
    check(panel.scroll.height() <= pets.SHELVES_H and bar.maximum() > 0, "many pets: the shelves scroll")
    room = QRect(0, 0, 1280, 560)
    panel.fit(room)
    check(panel.height() <= room.height(), "a small screen: the pop-up fits")
    panel.fit()
    panel.family_cards["Pack"].click()
    check(set(shop.out()) == {"mistigri", "honey", "kuma"}, "letting a family out brings exactly its pets out")
    # rename, remove and a new arrival, through the shop's own cards
    panel.pet_menu("mistigri", QPoint(10, 10))
    panel.menu.edit.setText("Tom")
    panel.menu.rename()
    check("tom" in shop.out() and (work / "pets" / "cat" / "tom").is_dir(), "rename keeps the pet out, in its species")
    check("tom" in shop.family("Pack").pets, "a renamed pet stays in its family")
    panel.remove_pet("newton")
    check("newton" not in shop.names() and not (work / "pets" / "snake").exists(), "remove")
    sheet = work / "Smokey.webp"
    with Image.open(ROOT / "assets" / "pets" / "raccoon" / "rascal" / "sheet.webp") as im:
        im.save(sheet, lossless=True)  # another file, so not one of the app's own pets
    global arrival
    arrival = pets.NewPetCard(panel, str(sheet))  # not shown: a popup may be closed by focus changes here


def focus_session():
    """Focus: pets sleep, one of them on the cushion; stopped from the cushion, then finished."""
    home, shop, focus, cushion = panel.hub.page["home"], panel.shop, panel.focus, panel.cushion
    stage = shop.stage
    paces = lambda: {w[0].life.pace for w in shop.stage.windows.values()}  # noqa: E731
    hidden = lambda: [p for p, w in shop.stage.windows.items() if w[0].isHidden()]  # noqa: E731
    home.needs["focus"].click()
    check(not home.choices["focus"].isHidden() and home.focusing.isHidden(), "home: Focus opens its choice under the tiles")
    home.thing.setText("Reply to <b>Zoé</b> about the holidays in July")
    home.focus_btn.click()
    check(focus.thing.startswith("Reply") and not home.thing.text() and cushion.height() > focus_timer.H
          and "&lt;b&gt;" in cushion.toolTip(), "focus: the one thing is on the cushion, whole in its tooltip")
    check("<b>" in home.focusing.title.text() and not home.hold_btn.isHidden() and home.offers[0].isHidden(),
          "home: it is there too, with a place for a thought")
    check(paces() == {"asleep"} and hidden() == [focus.pet], "focus: pets sleep, one of them on the cushion only")
    check(cushion.isVisible() and home.focusing.btn.text() == "Stop" and "Stop" in panel.focus_btn.text(),
          "focus: the cushion shows, and it can be stopped from the window and the pop-up")
    check(not home.focusing.isHidden() and home.choices["focus"].isHidden() and not home.needs["focus"].isEnabled(),
          "home: a focus going on comes first, and can't be started twice")
    home.focusing.btn.click()
    check(focus.state is None and home.focusing.isHidden() and home.needs["focus"].isEnabled(), "home: Stop ends the focus")
    home.focus_btn.click()
    cushion.grab()
    cross = focus_timer.CROSS.center().toPoint()
    QTest.mouseClick(cushion, Qt.LeftButton, pos=cross)
    check(focus.state == "focus", "focus: the cross asks first")
    QTest.mouseClick(cushion, Qt.LeftButton, pos=cross)
    check(focus.state is None and not hidden() and paces() == {"balanced"} and not cushion.isVisible(),
          "focus: stopped, everyone is awake and back")
    check(stage.bubble.isVisible() and "still counts" in stage.bubble.text.text(), "focus: stopped early, a kind word")
    hold_thoughts()
    break_from_home()
    panel.focus_btn.click()
    told = len(notices)
    focus.until = focus.now
    focus.tick(focus.now)
    check(focus.state == "done" and len(notices) == told + 1 and paces() == {"balanced"}, "focus: time is up, once")
    check([b.text() for b in home.offers if not b.isHidden()] == ["Breathe", "Stretch", "Look away", "Play"]
          and home.hold_btn.isHidden() and not home.focusing.isHidden(), "home: time is up, it offers the same as the cushion")
    cushion.grab()
    stage.bubble.leave()
    focus.tick(focus.now + 3)
    check("brought you" in stage.bubble.text.text() and stage.bubble.art.isVisible(), "break: the treasure, with the question")
    game = panel.game
    bubble, exercises, pet = shop.stage.bubble, panel.exercises, focus.pet
    offered = lambda: [b for b in bubble.findChildren(QPushButton) if b.isVisible()]  # noqa: E731
    pick = lambda name: next(b for b in offered() if name in b.text()).click()  # noqa: E731
    check(bubble.over is cushion and [b.text().split(" ", 1)[1] for b in offered()] == ["Breathe", "Stretch", "Look away", "Play"]
          and all(bubble.rect().contains(b.geometry()) for b in offered()), "break: the cushion offers what to do")
    pick("Stretch")
    check((exercises.pet, exercises.kind) == (pet, "stretch") and not hidden() and cushion.isVisible(),
          "break: the pet steps down from the cushion to stretch")
    cushion.grab()
    exercises.stop()
    check(focus.offers() and not hidden() and bubble.over is shop.stage.windows[pet][0], "break: it goes on after that")
    QTest.mouseClick(cushion, Qt.LeftButton, pos=cushion.rect().center())
    pick("Play")
    check(game.isVisible() and not cushion.isVisible() and hidden() == [focus.pet], "break: the game opens from there")
    game.timer.stop()  # time goes by here only
    stroll, run = game.modes
    check(stroll.isChecked() and stroll.isVisible() and game.game.stroll, "game: someone new is offered a stroll first")
    game.grab()
    app.sendEvent(run, QFocusEvent(QEvent.FocusIn))  # as the arrow keys do, in an active window
    check(run.isChecked() and not game.game.stroll, "game: the arrow keys pick")
    stroll.click()
    game.paused = False
    for _ in range(400):
        game.paused = False
        game.advance(0.05)
    game.grab()
    check(game.game.state == "running" and not run.isVisible() and focus.best == 0, "game: a stroll has no end and no score")
    focus.until, was_until = focus.now, focus.until
    focus.tick(focus.now)
    check(game.isVisible() and focus.playing, "game: the end of the break doesn't cut it short")
    focus.until = was_until
    QTest.keyClick(game, Qt.Key_Escape)
    QTest.mouseClick(cushion, Qt.LeftButton, pos=cushion.rect().center())
    pick("Play")
    game.timer.stop()
    check(stroll.isChecked(), "game: how they played is remembered")
    run.setChecked(True)
    QTest.keyClick(game, Qt.Key_Space)
    game.paused = False  # a runner's desktop may never make the window active
    QTest.keyClick(game, Qt.Key_Space)
    game.advance(0.1)
    check(game.game.state == "running" and game.game.up > 0, "game: space starts, then jumps")
    for _ in range(200):
        game.paused = False
        game.advance(0.05)
        game.grab()
    check(game.game.state == "over" and focus.best == game.game.score > 0 and focus.best_pet == focus.pet,
          "game: it ends on the first thing not jumped, and the score is kept")
    was = focus.pet
    focus.pet = next(p for p in shop.out() if p != was)
    game.refresh()
    game.grab()
    check(game.pet == focus.pet, "game: if its pet leaves the shop, another goes on")
    QTest.keyClick(game, Qt.Key_Escape)
    check(focus.state == "done" and cushion.isVisible() and not game.isVisible(), "game: closed, back to the cushion")
    QTest.mouseClick(cushion, Qt.LeftButton, pos=cross)
    check(focus.state is None and not hidden() and not cushion.isVisible(), "focus: the cross puts the cushion away")
    check(str(focus.best) in home.focus_line.text(), "game: the best score is on Home, under Focus")


def hold_thoughts():
    """Just 5 minutes, two thoughts handed over meanwhile, then what the pet on the cushion says."""
    hub, focus, cushion, box, bubble = panel.hub, panel.focus, panel.cushion, panel.box, panel.shop.stage.bubble
    home, usual = hub.page["home"], focus.minutes
    kept = home.thoughts
    panel.aside_btn.click()
    check(focus.length == 5 and focus.minutes == usual and "Hold" in panel.aside_btn.text(),
          "just 5 minutes: from the pop-up")
    QTest.mouseClick(cushion, Qt.LeftButton, pos=cushion.rect().center())
    check(box.isVisible() and box.screen().availableGeometry().contains(box.geometry()), "thought: a click opens the box")
    QTest.keyClicks(box.edit, "buy <b>milk</b>")
    QTest.keyClick(box.edit, Qt.Key_Escape)
    check(not box.isVisible() and not panel.thoughts.kept, "thought: Esc keeps nothing")
    home.hold_btn.click()
    QTest.keyClick(box.edit, Qt.Key_Return)  # what was typed is still there
    check(not box.isVisible() and panel.thoughts.kept == ["buy <b>milk</b>"] and cushion.words() == "Got it.",
          "thought: Enter keeps it")
    panel.hold()
    box.edit.setText("call Tom")
    QTest.keyClick(box.edit, Qt.Key_Return)
    focus.until = focus.now
    focus.tick(focus.now)
    check(bubble.over is not cushion, "time is up: hearts first")
    panel.hold()
    focus.tick(focus.now + 3)
    check(bubble.over is not cushion, "time is up while typing a thought: the bubble waits")
    box.close()
    bubble.leave()
    focus.tick(focus.now + 1)
    choices = lambda: {b.text(): b for b in bubble.findChildren(QPushButton) if b.isVisible()}  # noqa: E731
    check(bubble.over is cushion and bubble.art.isVisible() and "Keep going?" in bubble.text.text()
          and list(choices()) == ["15 more", "Break time"], "just 5 minutes: the pet on the cushion asks, with its treasure")
    cushion.move(cushion.screen().availableGeometry().center())
    check(cushion.words() == "Well done!" and abs(bubble.geometry().center().x() - cushion.geometry().center().x()) < 3,
          "bubble: follows the cushion, which says nothing else meanwhile")
    bubble.grab()
    choices()["Break time"].click()
    check("What would you like" in bubble.text.text() and len(choices()) == 4 and not bubble.art.isVisible(),
          "just 5 minutes: then the usual question")
    check(cushion.under() == {"notes": "2 thoughts"} and cushion.height() > focus_timer.H, "thoughts: a tag says how many wait")
    cushion.grab()
    QTest.mouseClick(cushion, Qt.LeftButton, pos=QPoint(focus_timer.W // 2, cushion.height() - 8))
    check(not cushion.under() and cushion.height() == focus_timer.H, "thoughts: seen, the tag goes")
    check(hub.isVisible() and hub.pages.currentWidget() is home and kept.isVisible()
          and "Your thoughts (2)" in panel.thoughts_btn.text(), "thoughts: shown in the window")
    next(b for b in kept.findChildren(QAbstractButton) if b.accessibleName() == "Copy: call Tom").click()
    check(app.clipboard().text() == "call Tom", "thoughts: copied")
    next(b for b in kept.findChildren(QAbstractButton) if b.accessibleName() == "Done: call Tom").click()
    kept.undo.click()
    check(len(panel.thoughts.kept) == 2, "thoughts: a tick can be undone")
    for n in range(3):
        panel.thoughts.keep(f"thought {n}")
    dones = lambda: [b for b in kept.findChildren(QAbstractButton) if b.accessibleName().startswith("Done") and b.isVisible()]  # noqa: E731
    check(len(dones()) == 3 and kept.rest.text() == "Show 2 more", "thoughts: a few at once")
    kept.rest.click()
    check(len(dones()) == 5 and kept.rest.isHidden(), "thoughts: then all of them")
    kept.tick_all.click()
    check(not panel.thoughts.kept, "thoughts: all ticked away")
    check(kept.undo.isVisible(), "thoughts: the last tick can still be undone")
    hub.go("pets")
    hub.go("home")
    check(kept.isHidden() and not panel.thoughts.ticked, "thoughts: none, no place for them once they left the page")
    check(sum(panel.treasures.found.values()) == sum(s.n for s in hub.page["treasures"].shelf.spots) == 1,
          "treasures: on the shelf")
    focus.stop()
    panel.thoughts.keep("water the plants")
    panel.last_word.give_back()
    choices()["Show me"].click()
    check(kept.isVisible() and not panel.thoughts.fresh, "thoughts: with the cushion gone, a pet says so")
    panel.thoughts.tick()
    hub.go("home")


def break_from_home():
    """Home answers for the cushion: one bubble at most, and one treasure for a focus."""
    home, focus, exercises, cushion = panel.hub.page["home"], panel.focus, panel.exercises, panel.cushion
    bubble, found = panel.shop.stage.bubble, lambda: sum(panel.treasures.found.values())

    def finish():
        focus.until = focus.now
        focus.tick(focus.now)
        bubble.leave()
        focus.tick(focus.now + 3)
    had = found()
    home.five.start.click()
    finish()
    check(bubble.over is cushion and home.focusing.btn.text() == "15 more", "home: after 5 minutes, it asks as the cushion does")
    home.focusing.btn.click()
    check(focus.state == "focus" and focus.length == 15 and bubble.over is None, "home: 15 more, and the bubble's question goes")
    finish()
    home.offers[1].click()
    w = panel.shop.stage.windows[exercises.pet][0]
    for _ in range(100):
        w.apply(w.life.advance(0.05, pets.ticker().world()))
    check(exercises.kind == "stretch" and bubble.over is w and home.focusing.isHidden(),
          "home: a break picked there, and the pet's bubble takes the place of the cushion's")
    home.exercising.btn.click()
    check(focus.offers() and not home.focusing.isHidden() and found() == had + 2, "home: then it asks again, with no more treasures")
    home.focusing.btn.click()
    check(focus.state is None and home.focusing.isHidden() and not cushion.isVisible(), "home: Not now puts the cushion away")
    bubble.leave()


def exercise_together():
    """A pet's menu, its bubble, and exercises with it from there, the pop-up and Home."""
    shop, stage, exercises, home = panel.shop, panel.shop.stage, panel.exercises, panel.hub.page["home"]
    settings = panel.hub.page["settings"]
    pet, other = shop.out()[:2]
    w, bubble = stage.windows[pet][0], stage.bubble
    doing = w.life.step
    app.sendEvent(w, QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(5, 5), w.mapToGlobal(QPoint(5, 5))))
    menu = panel.on_pet
    entry = lambda text: next(a for a in menu.actions() if a.text() == text)  # noqa: E731
    check(menu.isVisible() and [a.text() for a in menu.actions()] == ["Focus for 25 min", "Just 5 minutes", "My list",
          "Take a break", "Play", "Rough day", "", "Open Desktop Pets", f"{pets.title_of(pet)} goes home"], "menu: a right-click on a pet opens it")
    check(w.life.step is doing and not w.life.press_pos and not w.life.clicks, "menu: a right-click isn't a click on the pet")
    breaks = entry("Take a break").menu()
    check([a.text() for a in breaks.actions()] == ["Breathe with me", "Stretch with me", "Look away"], "menu: the exercises")
    breaks.actions()[0].trigger()
    menu.close()
    check(exercises.pet == pet and w.life.exercising() and stage.windows[other][0].life.pace == "still",
          "breathing: the pet clicked breathes, the others keep their place")
    go_on = lambda seconds: [w.apply(w.life.advance(0.05, pets.ticker().world())) for _ in range(round(seconds * 20))]  # noqa: E731
    go_on(10)
    check(bubble.isVisible() and bubble.over is w and bubble.text.text() == w.frame.says != "", "breathing: the bubble says when")
    starts = home.starts
    check("Stop" in panel.break_btn.text() and not home.exercising.isHidden() and home.exercising.title.text() == "Breathe with me"
          and home.exercising.btn.text() == "Stop" and not home.needs["break"].isEnabled(),
          "breathing: it can be stopped elsewhere")
    w.grab()
    QTest.mouseClick(w, Qt.LeftButton, pos=w.rect().center())
    check(exercises.pet is None and bubble.over is w and "good" in bubble.text.text()
          and stage.windows[other][0].life.pace == "balanced", "breathing: a click ends it, with a kind word")
    home.needs["break"].click()
    starts["stretch"].click()
    check(exercises.pet in shop.out() and exercises.kind == "stretch" and home.choices["break"].isHidden(),
          "stretching: from Home, with one that is out")
    home.exercising.btn.click()
    check(exercises.pet is None and home.exercising.isHidden(), "stretching: stopped from Home")
    starts["stretch"].click()
    panel.break_btn.click()
    check(exercises.pet is None, "stretching: stopped from the pop-up")
    panel.break_btn.click()
    check(panel.breaks.isVisible() and len(panel.breaks.actions()) == 3, "pop-up: a menu of the exercises")
    panel.breaks.actions()[1].trigger()
    check(exercises.kind == "stretch" and not panel.isVisible(), "pop-up: out of the way of the pet")
    finished = []
    bring, exercises.done = exercises.done, lambda *done: (finished.append(done), bring(*done))
    exercises.start("look_away", pet)
    go_on(27)
    check(finished == [(pet, "look_away")] and bubble.over is w and "back" in bubble.text.text()
          and "brought you" in bubble.text.text() and bubble.art.isVisible(), "look away: it says when, with a treasure")
    bubble.fade()
    check(bubble.unseen is not None and bubble.wait.isActive(), "look away: its bubble waits for whoever looks elsewhere")
    bubble.unseen = bubble.unseen[0] + QPoint(9, 9), bubble.unseen[1]  # as if the mouse had moved
    bubble.fade()
    check(bubble.unseen is None and bubble.wait.interval() == bubble.usual <= 10_000, "look away: then it fades like any other")
    stage.say(pet, "Hello", lasts=math.inf)
    bubble.unseen = bubble.unseen[0], 0
    bubble.fade()
    check(bubble.unseen is None, "look away: nor does it wait forever for a mouse that never moves")
    bubble.underMouse = lambda: True  # a mouse left where the bubble came up
    bubble.fade()
    check(bubble.fading.state() == bubble.fading.State.Running, "bubble: fades over a mouse that stays put")
    del bubble.underMouse
    # a bubble with choices: one at a time, whole on the screen, gone with its pet
    picked = []
    stage.say(pet, "Tea?", (("Yes", lambda: picked.append("yes")), ("Later", lambda: picked.append("later"))))
    yes, later = bubble.findChildren(QPushButton)[-2:]
    check(bubble.rect().contains(later.geometry()) and bubble.wait.interval() == 10_000, "bubble: room for two choices")
    w.life.x = -500
    w.apply(w.life.frame())
    check(bubble.screen().availableGeometry().contains(bubble.geometry()), "bubble: stays on the screen")
    yes.click()
    check(picked == ["yes"] and not bubble.isVisible(), "bubble: a choice closes it and is told")
    stage.say(pet, "Hello")
    stage.say(other, "Hi")
    check(bubble.over is stage.windows[other][0] and bubble.text.text() == "Hi", "bubble: a new one replaces the old")
    bubble.fade()
    bubble.fading.setCurrentTime(bubble.fading.duration())  # not a wait: the next parts of this run would start meanwhile
    check(not bubble.isVisible(), "bubble: ignored, it fades")
    stage.say(pet, "Hello")
    shop.tuck(pet)
    check(not bubble.isVisible(), "bubble: leaves with a pet that goes to the cushion")
    stage.say(pet, "Hello")
    check(not bubble.isVisible(), "bubble: nothing from a pet that isn't on the screen")
    shop.tuck(None)
    stage.say(pet, "Hello")
    shop.toggle(pet)
    check(not bubble.isVisible(), "bubble: leaves with a pet that goes home")
    shop.toggle(pet)
    if pets.IS_WIN:
        tray_menu = panel.hub.tray_menu
        panel.exercises.start("breathe")
        tray_menu.aboutToShow.emit()
        words = [a.text() for a in tray_menu.actions()]
        check(words.count("Stop the exercise") == words.count("Play") == 1 and words[-1] == "Quit",
              "tray menu: the same entries, as things are now")
        panel.exercises.stop()
    # less motion
    shop.set_reduced(True)
    check({x[0].life.pace for x in stage.windows.values()} == {"still"} and not settings.chase.isEnabled(),
          "less motion: pets keep their place")
    settings.motion.click()
    check({x[0].life.pace for x in stage.windows.values()} == {"balanced"}, "less motion: the switch turns it off")
    settings.motion.click()
    shop.set_reduced(False)
    nameless = [type(b).__name__ for b in panel.hub.findChildren(QAbstractButton)
                if not (b.text() or b.accessibleName() or b.toolTip())]
    check(not nameless, f"window: a screen reader can name every button, not {nameless}")


def entries(fill, *args):
    menu = QMenu()
    fill(menu, *args)
    return {a.text(): a for a in menu.actions()}, menu


def throw_a_ball():
    """Fetch, from a pet's menu, the pop-up and Home, with the mouse and without."""
    shop, stage, fetch, toy, row = panel.shop, panel.shop.stage, panel.fetch, panel.ball, panel.hub.page["home"].fetch_row
    pet, other = shop.out()[:2]
    clock = pets.ticker()

    def go(seconds):
        for _ in range(round(seconds * 60)):
            for w in list(clock.pets):
                w.tick(1 / 60, clock.world())
    check(toy not in clock.pets and not toy.isVisible(), "fetch: nothing on the clock without a ball")
    games = entries(pets.fill_menu, panel, pet)
    games = games[0]["Play"].menu(), games
    check([a.text() for a in games[0].actions()] == ["Play", "Throw a ball"], "fetch: beside Play in the menu")
    menu = entries(pets.fill_fetch, fetch, pet)
    menu[0]["Throw a ball"].trigger()
    check(toy.isVisible() and toy in clock.pets and stage.life(pet).ball is fetch.ball and not stage.life(other).ball,
          "fetch: the ball is there, for the pet asked")
    check(panel.fetch_btn.text().endswith("Ball…") and not row.away_btn.isHidden(), "fetch: the pop-up and the page know")
    go(2)
    toy.grab()
    at = toy.rect().center()
    QTest.mousePress(toy, Qt.LeftButton, pos=at)
    QTest.mouseMove(toy, at + QPoint(30, -30))
    check(fetch.ball.state == "held", "fetch: dragged, it is in the user's hand")
    QTest.mouseRelease(toy, Qt.LeftButton, pos=at)
    check(fetch.ball.state == "thrown", "fetch: let go, it is thrown")
    for _ in range(60):
        go(1)
        if fetch.ball.state == "carried":
            x, y, w, h = stage.windows[pet][0].frame.window
            check(QRect(x, y, w, h).adjusted(-9, -9, 9, 9).contains(toy.geometry()), "fetch: carried in the pet's mouth")
        if fetch.ball.state == "rest":
            break
    check(fetch.ball.state == "rest", "fetch: and brought back")
    QTest.mouseClick(toy, Qt.LeftButton, pos=at)
    check(fetch.ball.state == "thrown", "fetch: a click throws it too")
    app.sendEvent(toy, QContextMenuEvent(QContextMenuEvent.Mouse, at, toy.mapToGlobal(at)))
    check(fetch.ball is None and not toy.isVisible() and toy not in clock.pets, "fetch: a right-click puts it away")
    row.throw_btn.click()
    row.away_btn.click()
    check(fetch.ball is None, "fetch: out and away from Home")
    was = shop.out()
    shop.set_all(False)
    row.throw_btn.click()
    check(fetch.ball is not None and len(shop.out()) == 1, "fetch: from Home with nobody out, one comes for it")
    fetch.stop()
    shop.set_all(False)
    shop.set_pets(was, True)
    panel.fetch_btn.click()
    panel.focus.start(0)
    check(fetch.ball is None and not row.throw_btn.isEnabled() and not panel.fetch_btn.isEnabled(), "fetch: not during a focus")
    panel.focus.stop()


def rough_day():
    shop, stage, rough, home, bubble = panel.shop, panel.shop.stage, panel.rough, panel.hub.page["home"], panel.shop.stage.bubble
    row = home.resting
    help_shown = lambda: not row.isHidden() and any(x.text() == HELP for x in row.findChildren(QLabel))  # noqa: E731
    panel.thoughts.keep("water the plants")
    panel.thoughts.given()
    paces = lambda: {w[0].life.pace for w in stage.windows.values()}  # noqa: E731
    was = paces()
    pet = shop.out()[0]
    menu = entries(pets.fill_rough_day, rough, pet)
    menu[0]["Rough day"].trigger()
    check(rough.on and paces() == {"asleep"} and bubble.over is stage.windows[pet][0], "rough day: the pet asked comes over")
    menu = entries(pets.fill_rough_day, rough)
    check(list(menu[0]) == ["One tiny idea", "It feels too heavy", "Back to usual"] and help_shown(),
          "rough day: its entries, and the words for when it is too much")
    check(home.thoughts.isHidden() and not home.needs["rough"].isEnabled(), "rough day: nothing else asks for them on Home")
    panel.hub.show_thoughts()
    check(not home.thoughts.isHidden(), "rough day: unless they ask for it")
    panel.thoughts.tick()
    panel.thoughts.forget()
    menu[0]["One tiny idea"].trigger()
    first = bubble.text.text()
    bubble.findChildren(QPushButton)[-1].click()
    check(bubble.text.text() not in ("", first) and bubble.isVisible(), "rough day: another idea")
    whole = entries(pets.fill_menu, panel, pet)
    check("It feels too heavy" in whole[0] and "Play" in whole[0] and not any("ball" in x for x in whole[0]),
          "rough day: help is right in the menu, and nothing that can't be used")
    panel.focus.start(0)
    menu[0]["It feels too heavy"].trigger()
    panel.focus.stop()
    check(bubble.text.text() == HELP and bubble.isVisible(), "rough day: a focus stopped early doesn't talk over the help")
    panel.focus.start(0, 5)
    menu[0]["It feels too heavy"].trigger()
    panel.focus.until = panel.focus.now
    panel.focus.tick(panel.focus.now)
    panel.focus.tick(panel.focus.now + 4)
    check(bubble.text.text() == HELP and bubble.isVisible(), "rough day: nor one that is finished")
    bubble.leave()
    panel.focus.tick(panel.focus.now + 1)
    check("Keep going?" in bubble.text.text(), "rough day: its last word comes afterwards")
    panel.focus.stop()
    menu[0]["It feels too heavy"].trigger()
    check(bubble.text.text() == HELP and bubble.screen().availableGeometry().contains(bubble.geometry()), "rough day: help is said")
    row.btn.click()
    check(not rough.on and paces() == was and row.isHidden(), "rough day: ended, the pace is back")
    home.needs["rough"].click()
    home.rough_btn.click()
    check(rough.on and home.choices["rough"].isHidden() and help_shown(), "rough day: from Home")
    home.idea_btn.click()
    check(bubble.isVisible(), "rough day: a tiny idea, from Home")
    row.btn.click()
    panel.rough_btn.click()
    panel.focus.start(0)
    panel.focus.stop()
    check(rough.on and paces() == {"asleep"}, "rough day: a focus doesn't end it")
    rough.tick(rough.until)
    check(not rough.on and paces() == was, "rough day: ends by itself")


def my_list():
    """Things kept from a pet's menu, done on the page and from the cushion, picked by a pet, and the end of the day."""
    hub, shop, focus, cushion, box, bubble = panel.hub, panel.shop, panel.focus, panel.cushion, panel.list_box, panel.shop.stage.bubble
    todo, page, home = hub.todo, hub.page["list"], hub.page["home"]
    choices = lambda: {b.text(): b for b in bubble.findChildren(QPushButton) if b.isVisible()}  # noqa: E731
    named = lambda name: next(b for b in page.findChildren(QAbstractButton) if b.accessibleName() == name and b.isVisibleTo(page))  # noqa: E731
    pet = shop.out()[0]

    def ask(what):
        menu = entries(pets.fill_list, panel, pet)
        menu[0][what].trigger()
    hub.go("list")
    check(page.pick_btn.isHidden() and page.today.count() == 1, "list: empty, there is a pet and nothing to choose from")
    menu = entries(pets.fill_menu, panel, pet)
    menu[0]["My list"].menu().actions()[0].trigger()
    w = shop.stage.windows[pet][0]
    check(box.isVisible() and box.screen().availableGeometry().contains(box.geometry())
          and abs(box.geometry().center().x() - w.geometry().center().x()) < 200, "list: Remember this opens the box by the pet")
    for words in ("water the <b>plants</b>", "call Tom", "write to Zoé & Ali", "x" * 200):
        box.edit.setText(words)
        QTest.keyClick(box.edit, Qt.Key_Return)
    check(box.isVisible() and "Later" in box.hint.text() and len(todo.today) == 3 and len(todo.later) == 1,
          "list: the box stays open, and says where each went")
    QTest.keyClick(box.edit, Qt.Key_Escape)
    check(not box.isVisible() and bubble.over is w and "remember" in bubble.text.text(), "list: the pet says it will remember")
    plants, tom, zoe = todo.today
    # by keyboard: tick, and take it back
    page.text.setFocus()
    page.keys[tom.id, "tick"].setFocus()
    QTest.keyClick(page.keys[tom.id, "tick"], Qt.Key_Space)
    check(todo.place_of(tom.id) == "done" and not page.undo.isHidden() and page.focusWidget() is page.undo,
          "list: ticked, it can be undone from where the keyboard is")
    page.undo.click()
    check([t.text for t in todo.today] == [plants.text, tom.text, zoe.text], "list: undone")
    # tiny steps
    named("More: " + plants.text).click()
    for words in ("fill the can", "the one by the window"):
        row = page.rows[plants.id]
        row.step.setText(words)
        QTest.keyClick(row.step, Qt.Key_Return)
    check(len(todo.get(plants.id).steps) == 2 and not page.rows[plants.id].step.text(), "list: steps, one after the other")
    page.unfold(None)
    page.keys[plants.id, "next"].click()
    page.keys[plants.id, "next"].click()
    check(todo.place_of(plants.id) == "today" and (plants.id, "Yes, it's done") in page.keys, "list: the last step only asks")
    page.later_btn.click()
    named("Move to Today: " + todo.later[0].text).click()
    check("three things" in page.line.text() and len(todo.today) == 3, "list: no room in Today, it says so")
    tabs = [b for b in list_page.stops(page.lay)]
    check(tabs.index(page.text) < tabs.index(page.keys[plants.id, "tick"]) < tabs.index(page.keys[todo.later[0].id, "tick"])
          < tabs.index(page.did), "list: Tab goes down the page")
    check(page.scroll.widget().minimumSizeHint().width() <= page.scroll.viewport().width(), "list: never wider than the page")
    # a pet picks one, and a focus starts with it
    ask("Pick one for me")
    first = page.lit
    choices()["Another one"].click()
    check(page.lit != first and page.rows[page.lit].property("lit") and bubble.over is w, "list: another one, never the same")
    choices()["Just 5 minutes"].click()
    check(focus.state == "focus" and focus.length == 5 and cushion.listed().id == page.lit, "list: 5 minutes for the one picked")
    check(not page.enough_btn.isEnabled() and list(entries(pets.fill_list, panel, pet)[0]) == [
        "Remember this…", "Open my list", "", "Remind me…", "Pin a note…"],
          "list: a focus is left alone")
    tag = QPoint(focus_timer.W // 2, cushion.height() - 8)
    done = cushion.listed().id
    QTest.mouseClick(cushion, Qt.LeftButton, pos=tag)
    cushion.grab()
    check(todo.place_of(done) == "done" and cushion.ticked() and not panel.box.isVisible(), "list: ticked on the cushion's tag")
    QTest.mouseClick(cushion, Qt.LeftButton, pos=tag)
    check(todo.place_of(done) == "today" and not cushion.ticked(), "list: and unticked there")
    focus.until = focus.now
    focus.tick(focus.now)
    panel.thoughts.keep("look up that song")
    check(list(cushion.under()) == ["thing", "notes"] and cushion.tag_at(cushion.height() - 8) == "notes",
          "list: in the break, a tag for it and one for the thoughts")
    QTest.mouseClick(cushion, Qt.LeftButton, pos=QPoint(focus_timer.W // 2, round((focus_timer.UNDER[1] + 7) * focus_timer.PX)))
    check(todo.place_of(done) == "done", "list: ticked after the focus")
    cushion.grab()
    focus.stop()
    # a thought goes on the list, and Today's things are there where a focus starts
    next(b for b in home.thoughts.findChildren(QAbstractButton) if b.accessibleName() == "Add to my list: look up that song").click()
    check(not panel.thoughts.kept and todo.today[-1].text == "look up that song", "list: a thought goes on it")
    home.picks.layout().itemAt(0).widget().click()
    check(home.thing.text() == todo.today[0].text, "list: Today's things can be the one thing")
    home.thing.clear()
    after = home.thing.nextInFocusChain()
    check(after is home.picks.layout().itemAt(0).widget(), "list: on Home, Tab goes from the one thing to Today's")
    panel.list_btn.click()
    check([a.text() for a in panel.asking.actions()][:4] == ["Remember this…", "Pick one for me", "Open my list", "Enough for today"],
          "list: the same entries in the pop-up")
    panel.asking.close()
    # the end of the day
    page.did.setText("got up")
    QTest.keyClick(page.did, Qt.Key_Return)
    hub.go("home")
    ask("Enough for today")
    check(hub.pages.currentWidget() is page and page.today_part.isHidden() and page.done.count() == 1 and "Rest well" in bubble.text.text(),
          "list: enough for today, with what was done")
    page.rest_btn.click()
    check(not todo.today and len(todo.later) == 4, "list: the rest can wait")
    page.back_btn.click()
    check(not page.today_part.isHidden() and page.card.count() == 0, "list: and they can go on")
    panel.rough.start(0)
    check(page.pick_btn.isHidden() and "Pick one for me" not in entries(pets.fill_list, panel)[0], "list: nothing to choose on a rough day")
    panel.rough.stop()
    hub.go("home")
    bubble.leave()
def remember():
    """Remind me: the box, a pet that comes over and says it, the sign on the icon, the list."""
    shop, stage, reminders, box = panel.shop, panel.shop.stage, panel.reminders, panel.remind_box
    bubble, teller, hub = stage.bubble, panel.teller, panel.hub
    pet = shop.out()[0]
    w = stage.windows[pet][0]
    panel.look_around.stop()  # time goes by here only
    pets.show_pet_menu(panel, pet, QPoint(300, 300))
    listed = next(a for a in panel.on_pet.actions() if a.text() == "My list").menu().actions()
    check([a.text() for a in listed] == ["Remember this…", "Pick one for me", "Open my list", "Enough for today", "",
                                         "Remind me…", "Pin a note…"], "menu: reminders and notes are with My list")
    listed[-2].trigger()
    panel.on_pet.close()
    check(box.isVisible() and box.screen().availableGeometry().contains(box.geometry()), "remind me: the box opens")
    first = lambda i=0: box.moments.itemAt(i).widget()  # noqa: E731
    first().click()
    check(box.isVisible() and "First a few words" in box.hint.text() and not reminders.all, "remind me: words first")
    QTest.keyClicks(box.edit, "call <b>Tom</b>")
    first().click()
    check(not box.isVisible() and [r.text for r in reminders.all] == ["call <b>Tom</b>"], "remind me: one click sets it")
    panel.remind(text="lunch")
    box.show_more(True)
    box.every.buttons()[1].click()
    check(box.vital.isVisible() and box.rect().contains(box.extra.geometry()), "remind me: every day, not for anything vital")
    box.day.setDate(box.day.date().addDays(3))
    box.pick_own()
    lunch = reminders.all[1]
    check(lunch.every == "day" and lunch.at[:10] == box.day.date().toString("yyyy-MM-dd"), "remind me: a day of their choice")
    now = pets.time.time()
    reminders.all[0].at = now - 1
    bubble.leave()
    teller.rng = SimpleNamespace(choice=lambda _: pet)
    while menu := app.activePopupWidget():  # what an earlier part of this run left open: a pet doesn't talk over a menu
        menu.close()
    teller.tick(now)
    check(teller.coming == pet and w.life.exercising() and not bubble.isVisible(), "reminder: a pet comes over first")
    for _ in range(300):
        if teller.coming:
            w.apply(w.life.advance(0.05, pets.ticker().world()))
    check(bubble.over is w and bubble.text.text() == "You asked me: call <b>Tom</b>", "reminder: then says it")
    icon = tray.icon().cacheKey()
    check("1 reminder waiting" in tray.toolTip() and "1 waiting" in panel.list_btn.text(), "reminder: a sign")
    next(b for b in bubble.findChildren(QPushButton) if b.text() == "Done" and b.isVisible()).click()
    check(reminders.all == [lunch] and tray.toolTip() == "Desktop Pets" and tray.icon().cacheKey() != icon,
          "reminder: done, no sign any more")
    for text in ("a", "b"):
        reminders.add(text, now - 1.0)
    out = shop.out()
    shop.set_all(False)
    told = len(notices)
    teller.tick(now + 5)
    check(notices[told:] == [("Desktop Pets", "2 things you asked me to remember")], "reminder: nobody out, a notification")
    tray.messageClicked.emit()
    page = hub.page["list"]
    check(hub.isVisible() and hub.pages.currentWidget() is page, "reminder: its click opens the list")
    page.show_reminders()
    check(not page.others.reminders.visibleRegion().isEmpty(), "reminder: the list shows those that wait")
    reminders.look()
    check(tray.toolTip() == "Desktop Pets" and len(reminders.waiting()) == 2, "reminder: seen, they wait without a sign")
    named = lambda name: next(b for b in page.findChildren(QAbstractButton) if b.accessibleName() == name)  # noqa: E731
    named("Done: a").click()
    named("Remove: lunch").click()
    page.others.reminders.undo.click()
    check([r.text for r in reminders.all] == ["lunch", "b"], "list: a removal can be undone")
    task = hub.todo.add("ring Zoé")
    page.unfold(task.id)
    named("Remind me: ring Zoé").click()
    check(box.isVisible() and box.edit.text() == "ring Zoé" and not box.extra.isVisible(), "list: a reminder for a thing on it")
    box.edit.clear()
    box.close()
    hub.todo.remove(task.id)
    named("Change: lunch").click()
    check(box.edit.text() == "lunch" and box.every.checkedButton().key == "day" and box.extra.isVisible(), "list: change one")
    first().click()
    check([r.text for r in reminders.all] == ["lunch", "b"] and reminders.all[0].later, "list: changed in its place")
    hub.grab()
    for r in list(reminders.all):
        reminders.remove(r)
    hub.go("home")
    check(not reminders.gone, "list: left, the last removal is forgotten")
    shop.set_pets(out, True)


def pin_notes():
    """Pinned notes: written, folded, moved, taken down, hidden."""
    notes, board, shop = panel.notes, panel.board, panel.shop
    page = panel.hub.page["list"].others.notes
    room = lambda w: w.screen().availableGeometry().contains(w.geometry())  # noqa: E731
    check(panel.pin() and board.editor.isVisible() and room(board.editor), "note: a paper to write on")
    QTest.keyClicks(board.editor.edit, "wifi <b>blue</b>")
    QTest.keyClick(board.editor.edit, Qt.Key_Return, Qt.ShiftModifier)
    QTest.keyClicks(board.editor.edit, "x" * 300)
    check(len(board.editor.edit.toPlainText()) == 200 and "as much as fits" in board.editor.hint.text(), "note: 200 letters")
    QTest.keyClick(board.editor.edit, Qt.Key_Return)
    note, = notes.all
    w = board.windows[note]
    check(note.text.startswith("wifi <b>blue</b>\nx") and w.isVisible() and room(w) and not board.editor.isVisible(),
          "note: pinned up")
    check(bool(w.windowFlags() & Qt.WindowDoesNotAcceptFocus), "note: never takes the keyboard")
    w.grab()
    tall = w.height()
    w.pin.click()
    check(note.folded and w.height() < tall and w.isVisible(), "note: its pin folds it")
    w.grab()
    w.pin.click()
    before, at = w.pos(), QPoint(90, 60)
    for kind, by in ((QEvent.MouseButtonPress, 0), (QEvent.MouseMove, -80), (QEvent.MouseButtonRelease, -80)):
        app.sendEvent(w, QMouseEvent(kind, QPointF(at), QPointF(before + at + QPoint(by, 0)), Qt.LeftButton,
                                     Qt.LeftButton, Qt.NoModifier))
    check(w.pos() == before + QPoint(-80, 0) and (note.x, note.y) == w.pos().toTuple(), "note: dragged, it stays there")
    QTest.mouseDClick(w, Qt.LeftButton, pos=QPoint(90, 60))
    check(board.editor.isVisible() and not w.isVisible(), "note: a double click edits it")
    board.editor.edit.setPlainText("  ")
    board.editor.close()
    check(note.text.startswith("wifi") and w.isVisible(), "note: emptied, it keeps its words")
    app.sendEvent(w, QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(5, 5), w.mapToGlobal(QPoint(5, 5))))
    next(a for a in panel.on_pet.actions() if a.text() == "Hide all notes").trigger()
    panel.on_pet.close()
    check(notes.hidden and not board.windows and page.hide_all.text() == "Show notes", "notes: all hidden")
    first = entries(pets.fill_menu, panel, None)
    first[0]["Show notes"].trigger()
    check(note in board.windows and "Hide notes" in panel.notes_btn.text(), "notes: back, from the first level of a menu")
    panel.notes_btn.click()
    check(notes.hidden and "Show notes" in panel.notes_btn.text(), "notes: hidden with one click in the pop-up")
    panel.pin()
    board.editor.edit.setPlainText("not now")
    board.editor.close()
    check(notes.hidden and not board.windows and "hidden notes" in shop.stage.bubble.text.text(),
          "notes: one written during a call shows no other")
    notes.throw_away(notes.all[-1])
    page.hide_all.click()
    board.windows[note].cross.click()
    check(not note.up and not board.windows and note in notes.all, "note: taken down into the list")
    for i in range(5):
        notes.write(str(i), "mint")
    check(len(board.windows) == 5 and all(room(x) for x in board.windows.values())
          and not any(a.geometry().intersects(b.geometry()) for a in board.windows.values() for b in board.windows.values()
                      if a is not b), "notes: five side by side")
    panel.hub.hide()
    check(not panel.pin() and not board.editor.isVisible() and "Five notes" in shop.stage.bubble.text.text(),
          "notes: a pet says that five are plenty")
    shop.stage.bubble.leave()
    for n in list(notes.all):
        notes.throw_away(n)
    check(not board.windows, "notes: thrown away")
    panel.hub.show()


def keyboard_focus():
    """The ring is there for whoever uses Tab, not after a click."""
    hub = panel.hub
    hub.go("home")
    home = hub.page["home"]
    home.open("focus")
    rings = lambda: [r.parent() for r in hub.findChildren(FocusRing) if r.isVisible()]  # noqa: E731
    first, second = home.lengths.buttons()[:2]
    hub.setAttribute(Qt.WA_KeyboardFocusChange, True)  # what Qt sets as Tab moves the focus
    app.focusChanged.emit(None, first)
    app.focusChanged.emit(first, second)
    check(rings() == [second], "focus ring: on the button the keyboard is on")
    hub.setAttribute(Qt.WA_KeyboardFocusChange, False)
    app.focusChanged.emit(second, first)
    check(not rings(), "focus ring: not after a click")
    home.needs["focus"].setFocus()
    QTest.keyClick(home.needs["focus"], Qt.Key_Space)
    check(home.choices["focus"].isHidden(), "home: a tile answers the keyboard, and closes its choice")
    order, w = [], hub.pages.nextInFocusChain()
    while w is not hub.pages:
        order.append(w)
        w = w.nextInFocusChain()
    spots = [order.index(b) for b in (home.focusing.btn, *home.needs.values(), home.thing, home.focus_btn, home.five.start, *home.starts.values(), *home.tiles,
                                      home.fetch_row.throw_btn, home.rough_btn)]
    check(spots == sorted(spots), "home: Tab goes from top to bottom")


def home_and_pages():
    """Home's Play works with nobody out; the pages keep their names; nothing is wider than a small window."""
    hub, shop = panel.hub, panel.shop
    home, was = hub.page["home"], shop.out()
    shop.set_all(False)
    home.needs["play"].click()
    home.tiles[2].click()
    check(len(shop.out()) == 1 and any(getattr(step, "anim", "") == "play" for step in
                                       shop.stage.windows[shop.out()[0]][0].life.queue),
          "home: with nobody out, one comes out to play")
    shop.set_all(False)
    shop.set_pets(was, True)
    under = ["families", "add", "treasures"]
    check([b.key for b in hub.nav.buttons()] == ["home", "list", "pets", *under, "market", "friends", "settings"],
          "window: six pages, and three under Pets")
    for key in ("pets", *under):
        hub.nav_button(key).click()
        check(hub.pages.currentWidget() is hub.page[key] and [b.key for b in hub.nav.buttons() if b.isChecked()] == [key]
              and not any(hub.nav_button(k).isHidden() for k in under), f"window: {key} is in the sidebar, under Pets")
    hub.go("play")
    check(hub.pages.currentWidget() is home and all(hub.nav_button(k).isHidden() for k in under),
          "window: the old Play page is Home, and what is under Pets is folded away")
    size = hub.size()
    hub.resize(hub.minimumSize())
    thing = hub.todo.add("write to everyone about the summer")
    hub.todo.add_step(thing.id, "open the message")
    panel.thoughts.keep("W" * 200)  # a long link, at its worst
    for zoom in ZOOMS:
        hub.set_zoom(zoom)
        for key in ("home", "list", "pets", "families", "add", "treasures"):
            hub.go(key)
            if key == "list":
                hub.page[key].unfold(thing.id)
            QCoreApplication.processEvents()
            area = hub.page[key].findChild(QScrollArea)
            wide, room = area.widget().minimumSizeHint().width(), area.viewport().width()
            # only the Mac's fonts are known here: a Linux or Windows machine's may be wider than what people have
            print(f"  {key} at {zoom}: {wide} of {room} px")
            check(wide <= room or sys.platform != "darwin", f"window: {key} fits a small window at {zoom}")
    hub.todo.remove(thing.id)
    panel.thoughts.tick("W" * 200)
    panel.thoughts.forget()
    hub.set_zoom(1.0)
    hub.resize(size)


def adopt():
    arrival.worker.join()  # a slow runner may still be cutting the sheet
    arrival.step()
    check(arrival.edit.text() == "Smokey", "new arrival's suggested name")
    arrival.species.setEditText("Dog")
    arrival.add()
    shop = panel.shop
    check(shop.species_of("smokey") == "dog" and shop.is_out("smokey"), "adopt")
    check((work / "pets" / "dog" / "smokey").is_dir(), "a new arrival lands in its species' folder")
    check(not any((work / "pets" / ".incoming").iterdir()), "no draft left behind")


def window():
    """The Desktop Pets window drives the same shop: a switch, rename and remove on a row, a new arrival."""
    hub, shop = panel.hub, panel.shop
    hub.present()
    check(hub.pages.currentWidget() is hub.page["home"], "home: the window opens on Home")
    for page in ("play", "settings", "families", "add", "pets", "home"):
        hub.go(page)
    # Add a pet: a random idea describes the pet, ready for an AI tool
    add = hub.page["add"]
    check(not any(b.isEnabled() for b in add.tool_buttons), "add: the AI tools wait for a description")
    add.random_idea()
    check(add.describe.text() in PET_IDEAS and all(b.isEnabled() for b in add.tool_buttons),
          "add: a random idea describes it")
    idea = add.idea
    add.idea_btn.click()
    check(add.describe.text() == idea, "add: so does the idea on the button")
    add.describe.clear()
    home_and_pages()
    # Settings: its sections take the sidebar's place, Back returns to where it was opened from
    hub.go("families")
    settings = hub.page["settings"]
    if sys.platform == "darwin" and app.platformName() == "cocoa":
        import ctypes
        window = pets.objc_send(int(next(iter(shop.stage.windows.values()))[0].winId()), b"window",
                                restype=ctypes.c_void_p)
        joins = lambda: pets.objc_send(window, b"collectionBehavior", restype=ctypes.c_ulong) & 3  # noqa: E731
        check(joins() == 1, "desktops: pets show on every one")
        settings.desktops.click()
        check(joins() == 2 and not shop.stage.every_desktop(), "desktops: switched off, pets stay on theirs")
        settings.desktops.click()
        check(joins() == 1, "desktops: and back on every one")
    # Settings, Your pets: a calm pace reaches the pets and rests Chase, here and in the pet shop, without forgetting it
    chase = shop.chase
    pace = lambda name: next(b for b in settings.paces.buttons() if b.value == name).click()  # noqa: E731
    pace("calm")
    check({w[0].life.pace for w in shop.stage.windows.values()} == {"calm"}, "settings: the pace reaches the pets")
    check(not settings.chase.isEnabled() and "Calm" in settings.chase_line.text() and not panel.chase.isEnabled()
          and shop.chase == chase, "settings: no Chase while calm, but it is remembered")
    pace("balanced")
    focus_session()
    exercise_together()
    throw_a_ball()
    rough_day()
    my_list()
    remember()
    pin_notes()
    keyboard_focus()
    check(settings.chase.isEnabled() and panel.chase.isEnabled(), "settings: Chase is back")
    settings.chase.click()
    check(panel.chase.isChecked() == shop.chase != chase, "settings: the pet shop's Chase follows")
    panel.chase.click()
    check(settings.chase.isChecked() == shop.chase == chase, "settings: and the other way round")
    hub.go("families")
    hub.go("settings")
    check(hub.sidebar.currentWidget() is settings.nav, "settings: its sections fill the sidebar")
    for key, _ in settings.SECTIONS:
        settings.show_section(key)
    if autostart.IS_MAC:
        settings.autostart.click()
        check(autostart.AGENT.is_file() and settings.autostart.isChecked(), "settings: start with your Mac")
        settings.autostart.click()
        check(not autostart.AGENT.exists(), "settings: and no longer")
        turn, autostart.turn = autostart.turn, lambda on: "No."
        settings.autostart.click()
        check(not settings.autostart.isChecked(), "settings: the switch goes back when it didn't work")
        autostart.turn = turn
        settings.autostart.click()
        settings.autostart.click()
    settings.palette_tiles[1].preview.click()
    hub.step_zoom(1)
    check(hub.palette == "warm" and hub.zoom == 1.1, "settings: palette and text size apply")
    hub.step_zoom(0)
    hub.set_palette("neutral")
    settings.copy_info()
    hub.back()
    check(hub.pages.currentWidget() is hub.page["families"] and hub.sidebar.currentWidget() is hub.main_side,
          "settings: back to the page it was opened from")
    hub.go("pets")
    pets_page = hub.page["pets"]
    was = shop.is_out("noodle")
    pets_page.rows["noodle"].switch.click()
    check(shop.is_out("noodle") != was, "window: a switch lets a pet out or home")
    row = pets_page.rows["noodle"]
    QTest.mouseClick(row, Qt.LeftButton)
    card = hub.card
    check(card is not None and card.isVisible() and card.pet == "noodle", "window: a click on a pet's row opens its card")
    # the frame manager: drag frames and animations, crop, undo; the pet on screen shows the edits at once
    if not shop.is_out("noodle"):
        shop.toggle("noodle")
    card.edit_btn.click()
    card.frames_btn.click()
    fm = card.manager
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
    click = lambda place, mods=Qt.NoModifier: QTest.mouseClick(fm.grid, Qt.LeftButton, mods, at(*place))  # noqa: E731
    line = lambda a: {(a, i) for i in range(6)}  # noqa: E731
    click(("walk",))
    check(fm.picked == line("walk"), "frames: clicking a name picks its line")
    click(("sit",), Qt.ControlModifier)
    click(("walk", 0), Qt.ControlModifier)
    check(fm.picked == line("walk") - {("walk", 0)} | line("sit") and fm.place in fm.picked,
          "frames: Ctrl-click adds a line and takes a frame away")
    click(("run", 1))
    click(("run", 1), Qt.ControlModifier)
    check(fm.picked == {("run", 1)}, "frames: something always stays picked")
    click(("sit", 3), Qt.ShiftModifier)
    check(fm.picked == {(a, i) for a in ("run", "sit") for i in (1, 2, 3)}, "frames: Shift-click picks a block")
    click(("walk",), Qt.ShiftModifier)
    check(fm.picked == line("walk") | line("run"), "frames: Shift-click on a name picks whole lines")
    fm.pick_all_btn.click()
    fm.mirror_btn.click()
    check(len(fm.picked) == 48 and all(fm.edits.slot(p) == (*p, True) for p in fm.picked) and frame("walk", 0) != walk,
          "frames: Select all, then Mirror, turns every frame")
    fm.undo_btn.click()
    check((frame("walk", 0), frame("run", 0)) == (walk, run)
          and not fm.frame_btn.isEnabled(), "frames: one Undo takes a grouped Mirror back")
    fm.redo_btn.click()
    fm.frame_btn.click()
    check((frame("walk", 0), frame("run", 0)) == (walk, run), "frames: Reset frame resets everything picked")
    fm.select(("walk", 0))
    r = fm.crop.box_rect()
    drag(fm.crop, QPointF(r.right(), r.center().y()).toPoint(), QPointF(r.center().x(), r.center().y()).toPoint())
    check(frame("walk", 0) != walk, "frames: dragging the crop's side cuts the frame again")
    if os.environ.get("SHOT"):
        fm.grab().save(os.environ["SHOT"])
    fm.crop_btn.click()
    check(frame("walk", 0) == walk, "frames: Reset crop")
    fm.select(("walk", None))
    was = {i: fm.edits.box(("walk", i)) for i in range(6)}
    r = fm.crop.box_rect()
    drag(fm.crop, r.center().toPoint(), (r.center() + QPointF(0, -20)).toPoint())
    now = {i: fm.edits.box(("walk", i)) for i in range(6)}
    up = {(was[i][1] - now[i][1], was[i][3] - now[i][3]) for i in range(6)}
    check(len(up) == 1 and min(up)[0] == min(up)[1] > 0, "frames: dragging the crop moves it, for every picked frame")
    fm.crop_btn.click()
    check(not fm.edits.boxes, "frames: Reset crop resets every picked frame")
    fm.edits.past.clear()  # as if just opened
    fm.mirror_btn.click()
    changed = frame("walk", 0) != walk
    fm.cancel_btn.click()
    check(changed and frame("walk", 0) == walk and not fm.isVisible(), "frames: Cancel closes and keeps nothing")
    card.name.setText("Honey")
    card.save_btn.click()
    check("already" in card.line.text() and card.editing, "card: a taken name says so, and stays to be changed")
    card.name.setText("Gigi")
    card.edits["text"].setText("Tall.")
    card.save_btn.click()
    QCoreApplication.processEvents()
    check("gigi" in shop.names() and (work / "pets" / "giraffe" / "gigi").is_dir(), "card: rename")
    check(hub.card is card and card.title == "Gigi" and card.lines[0].text() == "Tall.", "card: goes on under the new name")
    card.edit_btn.click()
    card.reject()
    check(hub.card is card and not card.editing, "card: Esc leaves the changes, then the card")
    card.edit_btn.click()
    card.remove_btn.click()
    card.remove_btn.click()  # the second click removes
    check(hub.card is None, "card: closes with its pet")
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
    # its frames can be edited before it is added
    incoming = lambda: list((work / "pets" / ".incoming").iterdir())  # noqa: E731
    was = hub.look(add.draft, "walk", 0, 72).toImage()
    add.frames_btn.click()
    fm = add.manager
    QCoreApplication.processEvents()
    check(fm is not None and fm.isVisible(), "new arrival: the frame manager opens")
    fm.select_all()
    fm.mirror_btn.click()
    check(hub.look(add.draft, "walk", 0, 72).toImage() != was, "new arrival: the page shows the edit")
    fm.accept()
    check(add.manager is None and add.draft is not None, "new arrival: still there once its frames are done")
    mirrored = stock.frame(add.draft, "walk", 0).read_bytes()
    add.name.setText("Bandit")
    add.species.setEditText("Raccoon")
    add.add()
    check(stock.frame("bandit", "walk", 0).read_bytes() == mirrored, "new arrival: its edits come along")
    # the pet shop's card hands its new arrival to the window, to edit its frames there
    card = pets.NewPetCard(panel, str(work / "Smokey.webp"))
    card.show_at(QPoint(300, 300))
    card.worker.join()
    card.step()
    card.edit.setText("Ziggy")
    card.species.setEditText("Lemur")
    card.frames_btn.click()
    QCoreApplication.processEvents()
    check(hub.pages.currentWidget() is add, "new arrival: the card's Edit frames opens Add a pet, "
          f"not {type(hub.pages.currentWidget()).__name__} (window shown: {hub.isVisible()})")
    check(add.manager is not None and add.manager.isVisible(), "new arrival: with the manager open "
          f"(there: {add.manager is not None}, window shown: {hub.isVisible()}, app: {app.applicationState()})")
    check((add.name.text(), add.species.currentText()) == ("Ziggy", "Lemur") and add.draft.folder.is_dir(),
          "new arrival: the card's name and species come along")
    add.manager.edits.mirror(("walk", 0))
    add.reset()
    check(add.manager is None and not incoming() and "ziggy" not in shop.names(),
          "new arrival: Cancel drops it and its edits")
    hub.go("pets")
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
    done.append("window")


done = []  # "window" once window() is over
QTimer.singleShot(500, poke)
QTimer.singleShot(3000, adopt)
QTimer.singleShot(4000, window)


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
    marketplace()


def settled(jobs, then):
    """Runs then() once the marketplace's background work is done."""
    def poll():
        QTimer.singleShot(50, poll) if jobs.busy else then()
    QTimer.singleShot(50, poll)


def marketplace():
    hub = panel.hub
    hub.present()
    hub.go("market")
    settled(hub.page["market"].jobs, market_listed)


def market_listed():
    page = panel.hub.page["market"]
    check(set(page.cards) == {"p1", "p2"}, "market: the shared pets are listed")
    # a click on a pet opens its details; from there, its creator's other pets, then Add
    QTest.mouseClick(page.cards["p2"].walker, Qt.LeftButton)
    details = page.details
    check(details is not None and details.isVisible() and details.pet.id == "p2", "market: a click opens a pet's details")
    check([n.pet.id for n in details.neighbours] == ["p1"], "market: the details show the creator's other pets")
    QTest.mouseClick(details.neighbours[0], Qt.LeftButton)
    QCoreApplication.processEvents()
    check(details.pet.id == "p1" and [n.pet.id for n in details.neighbours] == ["p2"],
          "market: a click on another pet shows its details")
    page.tick(1)
    check([x.text() for x in details.lines] == ["Steals <b>socks</b>.", "Favourite thing: bins"],
          "market: the details show its bio, as typed")
    global short
    short = details.height()
    check(not details.show_.showcase.strip.isNull() and not [p for p in asked if p.startswith("/sheet/")],
          "market: a pet you don't have walks, without its whole sheet")
    broken.add("/sheet/p1/v1?look=1")
    details.show_.actions["sleep"].click()
    settled(page.jobs, look_failed)


def look_failed():
    page = panel.hub.page["market"]
    details = page.details
    check("damaged" in details.line.text() and details.show_.anim == "walk", "market: a sheet that can't be read says so")
    broken.clear()
    details.show_.actions["sleep"].click()
    settled(page.jobs, looked)


def looked():
    page = panel.hub.page["market"]
    details = page.details
    show = details.show_
    check(details.height() == short, "market: the details close up once the sheet is here")
    check(details.line.isHidden() and show.anim == "sleep" and show.pet is page.drafts["p1", "v1"]
          and "bandito" not in panel.shop.names(), "market: a pet you don't have shows what it can do")
    for anim, b in show.actions.items():
        b.click()
        check(not show.showcase.strip.isNull(), f"market: look at {anim}")
    show.all_btn.click()
    check(show.sheet.isVisible() and details.height() >= details.sizeHint().height(), "market: every animation at once")
    show.all_btn.click()
    details.show_pet(details.pet)
    details.show_.actions["play"].click()
    check(not page.jobs.busy and asked.count("/sheet/p1/v1?look=1") == 2, "market: a pet looked at isn't fetched again")
    tall = details.height()
    details.say("Couldn't reach the marketplace.")
    check(details.height() > tall, "market: the details make room for an error")
    details.say("")
    opened = []
    market_page.QDesktopServices = SimpleNamespace(openUrl=opened.append)  # never the real browser
    details.report_btn.click()
    check(not opened and "public" in details.line.text() and details.height() > short,
          "report: says it is public before the browser opens")
    details.report_btn.click()
    check([bytes(u.toEncoded()).decode() for u in opened] == [report_url(details.pet)], "report: opens the filled-in issue")
    market.set_key("cd" * 32)
    zoe = details.pet
    details.show_pet(replace(zoe, creator=market.creator_id))
    check(details.report_btn.isHidden(), "report: not your own pets")
    details.show_pet(zoe)
    details.action.click()
    check(details.action.text() == "Adding…" and not page.cards["p1"].action.isEnabled(),
          "market: Add in the details shows on the page too")
    settled(page.jobs, market_added)


def market_added():
    hub, shop = panel.hub, panel.shop
    page = hub.page["market"]
    check(asked.count("/sheet/p1/v1") == 1, "market: Add is a download, looked at or not")
    check(page.details.action.text() == "✓ Added", "market: the details say it is added")
    details = page.details
    details.show_.actions["sleep"].click()
    check(details.here == "bandito" and details.show_.anim == "sleep", "market: a pet you have shows what it can do")
    page.details.by.click()
    check(page.details is None and page.creator == ("h", "Zoé"), "market: the details lead to the creator's page")
    page.show_all()
    check("bandito" in shop.names() and shop.is_out("bandito"), "market: Add brings the pet into the shop and out")
    check(not page.cards["p1"].action.isEnabled(), "market: an added pet can't be added twice")
    check("by Zoé" in hub.page["pets"].rows["bandito"].sub.text(), "market: the pet says who made it")
    hub.open_card("bandito")
    hub.card.edit_btn.click()
    check([x.text() for x in hub.card.lines] == ["Steals <b>socks</b>.", "Favourite thing: bins"],
          "market: an added pet keeps its bio")
    check(not hub.card.edits, "card: someone else's words can't be changed")
    hub.card.view()
    check(hub.card.share_btn.isHidden(), "market: someone else's pet can't be shared")
    hub.card.done(0)
    page.show_tab("families")
    page.cards["f1"].action.click()
    settled(page.jobs, family_added)


def family_added():
    hub, shop = panel.hub, panel.shop
    family = shop.family("Masks")
    check(family is not None and set(family.pets) == {"bandito", "biscuit_zoe"},
          "market: a family brings the pets you don't have; a taken name gets its creator's")
    hub.go("market")
    page = hub.page["market"]
    page.show_tab("pets")
    page.search.setText("zzz")
    check(not page.cards, "market: a search can find nothing")
    page.show_all()
    check(set(page.cards) == {"p1", "p2"}, "market: Show everyone's brings the shelf back")
    listed = lambda: [c.pet.id for c in page.cards.values()]  # noqa: E731
    page.sort_box.setCurrentIndex(1)
    check(listed() == ["p2", "p1"], "market: most downloaded first")
    page.sort_box.setCurrentIndex(0)
    page.kind_box.showPopup()
    menu, under = page.kind_box.view().window(), page.kind_box.mapToGlobal(QPoint(0, page.kind_box.height()))
    check(menu.isVisible() and menu.width() == page.kind_box.width() and menu.x() == under.x()
          and (menu.y() >= under.y() or menu.geometry().bottom() < under.y() - page.kind_box.height()),
          "market: the species open beside their box, not over it")
    page.kind_box.hidePopup()
    page.kind_box.setCurrentIndex(page.kind_box.findText("Dog (1)"))
    check(listed() == ["p2"], "market: one species")
    page.fill_kinds()
    check(page.kind == "dog" and page.kind_box.currentText() == "Dog (1)", "market: a refresh keeps the species picked")
    page.show_tab("families")
    check(page.kind_box.isHidden() and list(page.cards) == ["f1"], "market: families aren't filtered by species")
    page.show_tab("pets")
    page.see_creator("h", "Zoé")
    check(listed() == ["p1", "p2"], "market: a creator's page shows every species")
    page.show_all()
    page.share_yours()
    check(hub.pages.currentWidget() is hub.page["pets"], "market: Share yours goes to your pets")
    # a pet's card: its actions, and the bio its maker writes
    row = hub.page["pets"].rows["smokey"]
    QTest.mouseClick(row.pic, Qt.LeftButton)
    card = hub.card
    check(card is not None and card.isVisible() and card.by.text() == "Made by you", "card: a click on a pet's picture opens it")
    for anim, b in card.show_.actions.items():
        b.click()
        card.grab()
        check(card.show_.anim == anim and b.isChecked() and not card.show_.showcase.strip.isNull(), f"card: {anim}")
    card.edit_btn.click()
    card.edits["text"].setText("Sleeps all day, steals socks all night.")
    card.edits["character"].setText("greedy, a bit of a thief")
    card.save_btn.click()
    QCoreApplication.processEvents()
    check([line.text() for line in card.lines] == ["Sleeps all day, steals socks all night.",
                                                   "Character: greedy, a bit of a thief"], "card: shows its bio")
    check(not card.share_btn.isHidden(), "share: your own pets")
    card.show_.all_btn.click()
    card.grab()
    check(card.show_.sheet.isVisible() and card.show_.showcase.isHidden() and card.height() >= card.sizeHint().height(),
          "card: every animation at once")
    card.edit_btn.click()
    check(card.show_.showcase.isVisible() and card.show_.sheet.isHidden(), "card: Edit brings the window back")
    card.view()
    show = card.show_
    check(show.showcase.geometry().bottom() < show.choices.y() and show.height() >= show.sizeHint().height(),
          "card: nothing is squeezed once the bio is saved")
    card.reject()
    check(hub.card is None, "card: closed")
    hub.open_card("honey")
    check(hub.card.by.text() == "Came with the app", "card: the app's own pets have one too")
    check(hub.card.share_btn.isHidden(), "share: not the pets that come with the app")
    hub.card.reject()
    hub.share_pet("smokey")
    settled(hub.dialog.friend_jobs, share_dialog)


def share_dialog():
    hub = panel.hub
    dialog = hub.dialog
    check(dialog.who == "everyone" and dialog.picker.isHidden(), "share: for everyone, unless you say otherwise")
    dialog.who_btn["friends"].click()
    check(dialog.add_friend_btn.isVisible(), "share: without friends, Friends says how to add one")
    dialog.who_btn["everyone"].click()
    check([b.text() for b in panel.hub.page["market"].tabs.buttons()]
          == ["Pets", "Families"], "market: pets and families only")
    check(not dialog.share_btn.isEnabled(), "share: needs a name and a yes")
    check(not dialog.file_btn.isEnabled(), "share: a file needs them too")
    dialog.name.setText("Smoke")
    dialog.agree.setChecked(True)
    dialog.save_to(str(work / "smokey.deskpet"))
    settled(dialog.jobs, saved)


def saved():
    """The pet saved as a file, then opened as someone else would."""
    hub, dialog = panel.hub, panel.hub.dialog
    file = work / "smokey.deskpet"
    check(file.is_file() and "smokey.deskpet" in dialog.line.text() and not posted, "file: saved, and nothing is sent")
    key = market.key()
    market.set_key("ab" * 32)  # someone else's computer
    add = hub.page["add"]
    hub.go("add")
    add.load(str(file))
    add.worker.join()
    add.check()
    check(add.draft is not None and add.name.text() == "Smokey 2" and add.species.currentText() == "Dog",
          "file: opened, with its name and species")
    card = hub.card
    check(card is not None and card.isVisible() and card.by.text() == "by Smoke" and len(card.lines) == 2
          and card.edit_btn.isHidden(), "file: opens on the pet's card, its bio its maker's")
    check("Smoke" in add.maker.text() and not add.maker.isHidden(), "file: says who made it")
    page = add.findChild(QScrollArea)
    check(page.widget().width() <= page.viewport().width(), "window: Add a pet fits the window's width")
    card.add_btn.click()
    check(hub.card is None and "smokey_2" in panel.shop.names(), "file: Add on the card")
    row = hub.page["pets"].rows["smokey_2"]
    check("by Smoke" in row.sub.text(), "file: the pet stays its maker's")
    (work / "bad.deskpet").write_bytes(b"nope")
    add.load(str(work / "bad.deskpet"))
    add.worker.join()
    add.check()
    check("damaged" in add.error.text() and add.draft is None, "file: a damaged one says so")
    add.reset()
    card = pets.NewPetCard(panel, str(file))  # the pet shop's own way in
    card.worker.join()
    card.step()
    check("By Smoke" in card.sub.text() and card.species.currentText() == "Dog", "file: the shop's card opens it too")
    card.close()
    market.set_key(key)
    hub.refresh()
    dialog.share_btn.click()
    settled(dialog.jobs, shared)


def shared():
    hub = panel.hub
    check([p[:2] for p in posted] == [("POST", "/pets")] and b"Smoke" in posted[0][2], "share: the pet is sent")
    check("find" in hub.dialog.line.text(), "share: says everyone can find it")
    hub.dialog.share_btn.click()  # Done
    check("on the marketplace" in hub.page["pets"].rows["smokey"].sub.text(), "share: the row says so")
    hub.open_card("smokey")
    check(hub.card.share_btn.text() == "Shared", "share: the card says so too")
    hub.card.edit_btn.click()
    hub.card.edits["text"].setText("Gave the socks back.")
    hub.card.save_btn.click()
    QCoreApplication.processEvents()
    hub.card.share_btn.click()
    settled(hub.dialog.friend_jobs, share_again)


def share_again():
    dialog = panel.hub.dialog
    dialog.agree.setChecked(True)
    check(dialog.share_btn.text() == "Update" and dialog.share_btn.isEnabled(), "share: a new bio can be sent")
    dialog.share_btn.click()
    settled(dialog.jobs, updated)


def updated():
    hub = panel.hub
    check(b'"text": "Gave the socks back."' in posted[-1][2], "share: Update sends the new bio")
    hub.dialog.share_btn.click()  # Done
    hub.card.done(0)
    hub.go("settings")
    hub.page["settings"].show_section("market")
    global bare
    bare = pets.Hub(panel.shop, panel.catalogue, pets.SIZES, quit=app.quit)
    bare.open_card("smokey")
    check("market" not in bare.page and "friends" not in bare.page and bare.card.share_btn.isHidden(), "no server address: no marketplace anywhere")
    bare.card.done(0)
    friends_opened()


def friends_opened():
    """Get a code, ask someone, accept someone, share with them, and get what they share."""
    hub = panel.hub
    hub.go("friends")
    page = hub.page["friends"]
    settled(page.jobs, friends_started)


def friends_started():
    page = panel.hub.page["friends"]
    check(page.share_btn.isHidden(), "friends: nothing to share before there is a code")
    check(page.name.text() == "Smoke" and page.code is None, "friends: starts with your name, and one thing to do")
    page.start_btn.click()
    settled(page.jobs, friends_coded)


def friends_coded():
    page = panel.hub.page["friends"]
    page.copy_btn.click()
    check(QApplication.clipboard().text() == "ABCDE-FGHJK", "friends: your code is copied")
    page.code.setText("nope")
    page.ask_btn.click()
    settled(page.jobs, friends_mistyped)


def friends_mistyped():
    page = panel.hub.page["friends"]
    check("10 letters" in page.line.text() and page.code.text() == "nope" and posted[-1][1] == "/friends/code",
          "friends: a mistyped code says so, and stays to be changed")
    page.code.setText(" k7mpq 3xwrt ")
    circle["requests"].append(TOM)
    page.ask_btn.click()
    settled(page.jobs, friends_asked)


def friends_asked():
    hub = panel.hub
    page = hub.page["friends"]
    check(b'"K7MPQ3XWRT"' in posted[-1][2] and "once they accept" in page.line.text() and not page.code.text(),
          "friends: asking with a code")
    check(hub.nav_button("friends").count == "1" and tray.toolTip() == "Desktop Pets", "friends: a request on the page still waits, but isn't new")
    page.accept(Friend(**TOM))
    settled(page.jobs, friends_accepted)


def friends_accepted():
    hub = panel.hub
    page = hub.page["friends"]
    check(list(page.removers) == [TOM["id"]] and page.line.text() == "You and Tom <b> are friends now."
          and not hub.nav_button("friends").count, "friends: accepted")
    page.removers[TOM["id"]].click()
    check(posted[-1][0] == "POST", "friends: Remove asks first")
    page.share_btn.click()
    check("smokey" in page.picker.chips and "honey" not in page.picker.chips and "bandito" not in page.picker.chips,
          "friends: Share a pet offers your own pets only")
    page.picker.chips["smokey"].click()
    settled(hub.dialog.friend_jobs, share_public_from_friends)


def share_public_from_friends():
    """Smokey is on the marketplace already: it isn't changed without a word. Then as a pet not shared yet."""
    hub = panel.hub
    check(hub.dialog.who == "everyone", "friends: a pet everyone sees still says so")
    hub.dialog.reject()
    folder = panel.catalogue.folder_of("smokey")
    market_page.set_origin(folder, None)
    ask, market.friends = market.friends, lambda: None
    hub.share_pet("smokey", with_friends=True)
    market.friends = ask
    settled(hub.dialog.friend_jobs, share_without_friends)


def share_without_friends():
    dialog = panel.hub.dialog
    dialog.agree.setChecked(True)
    check(not dialog.share_btn.isEnabled(), "friends: when they can't be reached, it isn't shared with everyone instead")
    dialog.reject()
    panel.hub.share_pet("smokey", with_friends=True)
    settled(panel.hub.dialog.friend_jobs, share_with_tom)


def share_with_tom():
    dialog = panel.hub.dialog
    check(dialog.visibility() == "friends" and "owner" in dialog.who_sub.text(), "friends: all of them, and who else can see it")
    dialog.agree.setChecked(True)
    dialog.all_friends.setChecked(False)
    check(not dialog.share_btn.isEnabled(), "friends: pick someone")
    dialog.picks[TOM["id"]].click()
    dialog.share_btn.click()
    settled(dialog.jobs, shared_with_tom)


def shared_with_tom():
    hub = panel.hub
    check(b'"visibility": ["' + TOM["id"].encode() + b'"]' in posted[-1][2], "friends: shared with the one picked")
    check("shared with friends" in hub.page["pets"].rows["smokey"].sub.text(), "friends: the row says who it is for")
    hub.dialog.share_btn.click()  # Done
    hub.open_card("smokey")
    check(hub.card.share_btn.text() == "Shared", "friends: a private pet is still shared")
    hub.card.done(0)
    circle["pets"] = [{"id": "mine", "name": "smokey", "species": "dog", "version": "v1", "creator": market.creator_id,
                       "by": "Smoke", "downloads": 0, "config": {}, "bio": {}, "visibility": [TOM["id"]]}]
    hub.share_pet("smokey")
    settled(hub.dialog.friend_jobs, share_choice_kept)


def share_choice_kept():
    hub = panel.hub
    check(hub.dialog.visibility() == [TOM["id"]] and not hub.dialog.stop_btn.isHidden(),
          "friends: sharing again shows who can see it now")
    hub.dialog.reject()
    hub.close()  # what comes next is for someone who isn't looking
    circle["pets"].append({"id": "p7", "name": "gift", "species": "fox", "version": "v1", "creator": TOM["id"], "by": "Tom <b>",
                           "downloads": 0, "config": {}, "bio": {"text": "For you."}})
    notices.clear()
    hub.page["friends"].look_for_news()
    settled(hub.page["friends"].jobs, friend_news)


def friend_news():
    page = panel.hub.page["friends"]
    check(notices == [("Tom <b> shared Gift with you", "Click here to see it.")], "friends: a new pet is announced")
    check(tray.toolTip() == "Desktop Pets: 1 new from friends", "friends: and the tray keeps it in sight")
    page.look_for_news()
    settled(page.jobs, friend_news_once)


def friend_news_once():
    hub = panel.hub
    page = hub.page["friends"]
    check(len(notices) == 1, "friends: announced once")
    shown = []
    panel.popup_at, popup_at = shown.append, panel.popup_at
    tray.activated.emit(pets.QSystemTrayIcon.Trigger)
    check(hub.pages.currentWidget() is page and not shown, "friends: with its dot, the tray opens the Friends page")
    tray.activated.emit(pets.QSystemTrayIcon.Trigger)
    check(len(shown) == (not pets.IS_WIN), "friends: and once seen, what it always opens")
    panel.popup_at = popup_at
    tray.messageClicked.emit()
    details = page.details
    check(hub.isVisible() and details is not None and details.pet.id == "p7" and "gift" not in panel.shop.names(),
          "friends: the notification opens the pet's card first")
    check(hub.pages.currentWidget() is page and "p7" not in hub.page["market"].cards and not details.neighbours,
          "friends: on their own page, apart from the marketplace")
    check(details.report_btn.isHidden() and details.action.text() == "Add to shop", "friends: no Report, but Add to shop")
    check("p7" in page.cards and tray.toolTip() == "Desktop Pets", "friends: it is on the shelf, and seen")
    details.action.click()
    settled(page.jobs, friend_pet_added)


def friend_pet_added():
    hub = panel.hub
    page = hub.page["friends"]
    check(panel.shop.is_out("gift") and page.details.action.text() == "✓ Added", "friends: Add to shop, and it walks in")
    page.details.done(0)
    hub.open_card("gift")
    check(hub.card.share_btn.isHidden(), "friends: their pet can't be shared again")
    hub.card.done(0)
    market.friends = lambda: None  # a server from before friends
    page.load()
    settled(page.jobs, no_friends_there)


def no_friends_there():
    hub = panel.hub
    market_shown = hub.page["market"]
    check(hub.nav_button("friends").isHidden() and hub.pages.currentWidget() is market_shown and "p1" in market_shown.cards,
          "friends: a server that doesn't know them still has its marketplace")
    second_launch()


def second_launch():
    hub = panel.hub
    hub.close()
    check(QSettings().value("tips/closed_to_tray", False, type=bool) or not tray.isVisible(),
          "close: the tray says where the app went")
    check(not hub.isVisible(), "close: the window hides, the app goes on")
    name = f"DesktopPetsSmoke-{os.getpid()}"
    global server
    server = pets.listen_for_copies(app.show_window, name)
    early = work / "smokey.deskpet"
    app.sendEvent(app, QFileOpenEvent(str(early)))
    check(app.path == str(early) and not hub.isVisible(), "double-click: a file that comes before the window is kept")
    app.hub = hub
    for state, shown in ((Qt.ApplicationInactive, False), (Qt.ApplicationActive, False), (Qt.ApplicationActive, True)):
        app.applicationStateChanged.emit(state)
        check(hub.isVisible() == shown, "opened again on a Mac: shows the window, a mere switch to the app doesn't")
    hub.close()
    second_copy(name, [], lambda: hub.isVisible(), "shows the window", lambda: file_again(name))


def second_copy(name, args, ready, what, then):
    """A real second copy, up to where it leaves; then() once ready()."""
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import pets; "
            "sys.exit(not pets.tell_running_copy(sys.argv[2], pets.pet_file.in_args(sys.argv[3:])))")
    copy = subprocess.Popen([sys.executable, "-c", code, str(ROOT / "src"), name, *args], cwd=work)
    left = [400]

    def poll():
        left[0] -= 1
        if (copy.poll() is None or not ready()) and left[0] > 0:
            QTimer.singleShot(50, poll)
            return
        check(copy.poll() == 0 and ready(), f"second launch: {what}")
        then()
    poll()


def file_again(name):
    hub, add = panel.hub, panel.hub.page["add"]
    file = "Zoé's pet 宠物.deskpet"
    shutil.copy(work / "smokey.deskpet", work / file)
    before = panel.shop.names()
    hub.open_card("honey")
    hub.card.edit()
    editing = hub.card
    app.show_window(str(work / file))
    check(hub.card is editing, "double-click: what is being edited is not lost")
    editing.view()

    def opened():
        check(panel.shop.names() == before and not hub.card.add_btn.isHidden(), "double-click: never added by itself")
        hub.card.reject()
        add.reset()
        second_copy(name, [file], lambda: hub.card and hub.card.draft, "opens the pet file's card", damaged)

    def damaged():
        hub.card.reject()
        app.sendEvent(app, QFileOpenEvent(str(work / "gone.deskpet")))  # the way macOS does it
        when(lambda: add.error.text(), lambda: (check("damaged" in add.error.text() and hub.card is None,
                                                      "double-click: a missing file says so"), rude(name)))
    when(lambda: hub.card and hub.card.draft, opened)


def when(ready, then):
    QTimer.singleShot(50, lambda: then() if ready() else when(ready, then))


def rude(name):
    """Clients that say nothing, or far too much: no crash, nothing opened."""
    heard = []
    global server, callers
    server.close()
    server = pets.listen_for_copies(heard.append, name)
    callers = [QLocalSocket(), QLocalSocket()]
    for sock, words in zip(callers, (b"", b"open /" + b"x" * 200_000 + b".deskpet")):
        sock.connectToServer(name)
        sock.write(words)
    callers[0].disconnectFromServer()
    when(lambda: len(heard) == 2, lambda: (check(heard == ["", ""], "second launch: nonsense opens nothing"), opened_again()))


def opened_again():
    check(autostart.command()[-1] == autostart.BACKGROUND, "login start: straight to the tray")
    app.quit()


# a check that raises inside a timer breaks the chain and would leave the app running: give up instead
QTimer.singleShot(90_000, lambda: (errors.append("failed: gave up after 90 s"), app.quit()))
# after the app's own first look (Updates.FIRST), so the two can't overlap; and after window(), which lets timers run: on a
# slow machine the marketplace's part would start in the middle of it and change the page
QTimer.singleShot(pets.Updates.FIRST + 600, lambda: when(lambda: done, lambda: when_idle(look_for_update)))
app.exec()
print(f"pets out: {panel.shop.out()}")
shutil.rmtree(work, ignore_errors=True)
if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print("smoke OK")
