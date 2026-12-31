"""What someone who makes their own pets and groups them has at hand: sheets, pet files, a file dialog that never shows, and
the places they click. For test_pets_families_*.py."""
import io
import json
import zipfile

from PIL import Image, ImageDraw
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QContextMenuEvent, QDesktopServices, QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

ANIMS = ["idle", "walk", "run", "sit", "sleep", "jump", "play", "stretch"]


def sheet(path, cols=6, cell=60, kind=None):
    """A sprite sheet they drew: in each place an L of its own colour, so that a mirrored or moved one is another picture."""
    im = Image.new("RGBA", (cols * cell, 8 * cell))
    d = ImageDraw.Draw(im)
    for r in range(8):
        for c in range(cols):
            x, y, colour = c * cell, r * cell, (30 + 28 * r, 20 + 200 * c // cols, 120, 255)
            d.rectangle((x + 10, y + 10, x + 20, y + 49), colour)
            d.rectangle((x + 10, y + 40, x + 45, y + 49), colour)
    im.save(path, kind)
    return path


def pet_file(path, name="olive", species="cat", by="Zoé", creator="a" * 32, **more):
    """A .deskpet file someone sent them."""
    out = io.BytesIO()
    sheet(out, kind="WEBP")
    about = {"format": 1, "name": name, "species": species, "by": by, "creator": creator, "config": {}, **more}
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("pet.json", json.dumps(about))
        z.writestr("sheet.webp", out.getvalue())
    return path


def pick(path):
    """What they will choose in the next file dialogs; None: they close them."""
    QFileDialog.getOpenFileName = staticmethod(lambda *a, **kw: (str(path or ""), ""))
    QFileDialog.exec = lambda self: bool(path)
    QFileDialog.selectedFiles = lambda self: [str(path)]


def browser():
    """No browser opens: the addresses it was asked for."""
    asked = []
    QDesktopServices.openUrl = staticmethod(lambda url: asked.append(bytes(url.toEncoded()).decode()) or True)
    return asked


def picture(user, pet, anim, i):
    return QImage(str(user.panel.catalogue.frame(pet, anim, i)))


def drag(user, widget, start, end, mods=Qt.NoModifier):
    QTest.mousePress(widget, Qt.LeftButton, mods, start)
    QApplication.sendEvent(widget, QMouseEvent(QEvent.MouseMove, QPointF(end), QPointF(widget.mapToGlobal(end)), Qt.NoButton,
                                               Qt.LeftButton, mods))
    widget.grab()  # paints the drag
    QTest.mouseRelease(widget, Qt.LeftButton, mods, end)
    user.wait()


def key(user, widget, k, mods=Qt.NoModifier):
    QTest.keyClick(widget, k, mods)
    user.wait()


def write(user, field, words, enter=False):
    """Types over what is in a field."""
    field.selectAll()
    key(user, field, Qt.Key_Backspace)
    if not words.isascii():  # Qt's test keyboard has no é nor 🐾: pasted
        field.insert(words)
        words = ""
    user.type(field, words, enter)


def card_of(user, pet):
    """A click on a pet's row: its card."""
    user.click(user.window("pets").rows[pet], at=QPoint(80, 12))
    return user.hub.card


def frames_of(user, pet):
    """The frame editor, by the pet's card."""
    card = card_of(user, pet)
    user.click(card, "Edit")
    user.click(card, "Edit frames…")
    return card.manager


def add_sheet(user, path):
    """The Add a pet page, once the sheet chosen there is cut (or refused)."""
    page = user.window("add")
    pick(path)
    user.click(page, "Choose a sheet")
    user.until(lambda: not page.poll.isActive(), "the sheet to be cut")
    user.wait()
    return page


def pop_up(user):
    """The pet shop, as from the menu-bar icon."""
    user.panel.reopen()
    user.wait()
    return user.panel


def right_click(user, widget):
    at = widget.rect().center()
    QApplication.sendEvent(widget, QContextMenuEvent(QContextMenuEvent.Mouse, at, widget.mapToGlobal(at)))
    user.wait()


def in_sight(widget, area):
    """Whether they can see all of it in a page that only scrolls up and down."""
    left = widget.mapTo(area, QPoint(0, 0)).x()
    return left >= 0 and left + widget.width() <= area.width()
