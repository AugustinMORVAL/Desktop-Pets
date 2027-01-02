"""Someone who keeps a few words in sight on small papers, on a laptop that goes from screen to screen."""
import pytest
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QContextMenuEvent, QGuiApplication, QMouseEvent
from PySide6.QtTest import QTest


def editor(user):
    return user.panel.board.editor


def write(user, words, paper=None):
    """Pin a note… from a pet's menu, the words, Enter. The note on the screen."""
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    e = editor(user)
    assert e.isVisible()
    if paper:
        user.click(e, f"{paper} paper")
    user.type(e.edit, words, enter=True)
    assert not e.isVisible()
    return paper_with(user, words)


def papers(user):
    """The notes on the screen, by their words; not those of the app before a restart."""
    return {n.text: w for n, w in user.panel.board.windows.items() if w.isVisible()}


def paper_with(user, words):
    return papers(user)[words]


def listed(user):
    """The notes on the My list page."""
    return user.window("list").others.notes


def drag(user, w, by):
    """Picked up by its middle, and let go further on."""
    grip, start = w.rect().center(), w.pos()
    for kind, way in ((QMouseEvent.MouseButtonPress, 0), (QMouseEvent.MouseMove, .5), (QMouseEvent.MouseMove, 1),
                      (QMouseEvent.MouseButtonRelease, 1)):
        user.app.sendEvent(w, QMouseEvent(kind, QPointF(grip), QPointF(start + grip + QPoint(*by) * way), Qt.LeftButton,
                                          Qt.LeftButton, Qt.NoModifier))
    user.wait()


def right_click(user, w):
    user.app.sendEvent(w, QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(60, 40), w.mapToGlobal(QPoint(60, 40))))
    user.wait()
    return user.panel.on_pet


def corner(user, w, name):
    """The paw, the cross or the pencil: the last two are there under the mouse only."""
    w.hover(True)
    user.click(w, name)


def screens(user, *boxes):
    """The screens there are now, each (x, y, w, h), and Qt says that they changed."""
    user.panel.board.screens = lambda: list(boxes)
    user.app.screenRemoved.emit(user.app.primaryScreen())
    user.wait()


def double_click(user, page, name):
    """The second click goes to whatever is under the mouse by then."""
    b = user.button(page, name)
    window = b.window()
    user.hub.page["list"].scroll.ensureWidgetVisible(b)
    user.wait()
    at = b.mapTo(window, b.rect().center())
    user.click(b)
    under = window.childAt(at)
    for kind in (QMouseEvent.MouseButtonDblClick, QMouseEvent.MouseButtonRelease):
        user.app.sendEvent(under, QMouseEvent(kind, QPointF(under.mapFrom(window, at)), QPointF(window.mapToGlobal(at)),
                                              Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
    user.wait()


# ---------------------------------------------------------------- writing
def test_a_code_on_a_mint_paper(user):
    """Shift + Enter for a new line, Enter to pin it; it is still there, as it was, after a restart."""
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    e = editor(user)
    user.click(e, "Mint paper")
    user.type(e.edit, "door")
    QTest.keyClick(e.edit, Qt.Key_Return, Qt.ShiftModifier)
    user.type(e.edit, "1234", enter=True)
    w = paper_with(user, "door\n1234")
    look, at = w.grab().toImage(), w.pos()
    user.reopen()
    w = paper_with(user, "door\n1234")
    assert w.pos() == at and w.grab().toImage() == look


def test_four_papers_look_different(user):
    looks = [write(user, "x" * n, p).grab().toImage().pixelColor(60, 60).name()
             for n, p in enumerate(("Butter", "Rose", "Mint", "Sky"), 1)]
    assert len(set(looks)) == 4


def test_the_papers_with_the_keyboard(user):
    """Tab goes from the words to the papers, Space picks one, Esc closes and keeps the words."""
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    e = editor(user)
    user.type(e.edit, "tea")
    QTest.keyClick(e.edit, Qt.Key_Tab)
    assert e.focusWidget() in user.buttons(e)
    dot = user.button(e, "Sky paper")
    dot.setFocus(Qt.TabFocusReason)
    QTest.keyClick(dot, Qt.Key_Space)
    QTest.keyClick(e.edit, Qt.Key_Escape)
    assert not e.isVisible() and paper_with(user, "tea").note.paper == "sky"


def test_nothing_written_no_note(user):
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    user.type(editor(user).edit, "   ", enter=True)
    assert not editor(user).isVisible() and not papers(user)
    assert "No notes yet" in user.reads(listed(user))


def test_a_click_elsewhere_keeps_the_words(user):
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    user.type(editor(user).edit, "half a thou")
    user.until(lambda: editor(user).front, "the paper to have the keyboard")
    user.window("home")
    user.hub.activateWindow()
    user.until(lambda: not editor(user).isVisible(), "the paper to be pinned")
    assert "half a thou" in papers(user)


def test_quit_while_writing_keeps_the_words(user):
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    user.type(editor(user).edit, "half a thou")
    user.reopen()
    assert "half a thou" in papers(user)


def test_two_hundred_letters(user):
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    e = editor(user)
    user.type(e.edit, "x" * 210)
    assert e.edit.toPlainText() == "x" * 200 and "as much as fits" in user.reads(e)
    QTest.keyClick(e.edit, Qt.Key_Return)
    user.wait()
    w = paper_with(user, "x" * 200)
    assert w.screen().availableGeometry().contains(w.geometry())


@pytest.mark.parametrize("more", ["!", "a longer line, pasted", "🐾🐾"])
def test_more_words_in_the_middle_of_a_full_note(user, more):
    """What doesn't fit is what they add, never the end of what they had."""
    w = write(user, "b" * 100 + "e" * 100)
    corner(user, w, "Edit")
    e = editor(user)
    cursor = e.edit.textCursor()
    cursor.setPosition(100)
    e.edit.setTextCursor(cursor)
    QGuiApplication.clipboard().setText(more)
    e.edit.paste()
    user.wait()
    assert e.edit.toPlainText() == "b" * 100 + "e" * 100
    QTest.keyClick(e.edit, Qt.Key_Backspace)
    user.type(e.edit, "c", enter=True)
    assert "b" * 99 + "c" + "e" * 100 in papers(user)


def test_odd_letters_mean_nothing(user):
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    QGuiApplication.clipboard().setText("<b>é🐾</b> & https://example.com/" + "a" * 60)
    editor(user).edit.paste()
    QTest.keyClick(editor(user).edit, Qt.Key_Return)
    user.wait()
    words, = papers(user)
    assert words.startswith("<b>é🐾</b> & https://")
    w = paper_with(user, words)
    corner(user, w, "Fold")
    assert "&lt;b&gt;" in w.toolTip()
    assert "<b>é🐾</b>" in user.reads(listed(user)).replace("\u200b", "")


# ---------------------------------------------------------------- on the screen
def test_dragged_it_stays_there(user):
    w = write(user, "wifi")
    before = w.pos()
    drag(user, w, (-300, 200))
    assert w.pos() == before + QPoint(-300, 200) and not editor(user).isVisible()
    at = w.pos()
    user.reopen()
    assert paper_with(user, "wifi").pos() == at


def test_dragged_off_the_screen_it_comes_back(user):
    w = write(user, "wifi")
    drag(user, w, (3000, 3000))
    assert w.screen().availableGeometry().contains(w.geometry())


def test_folded_with_its_paw(user):
    """And open again: with the paw, or a click on the tab. Folded after a restart too."""
    w = write(user, "wifi")
    tall = w.height()
    corner(user, w, "Fold")
    assert w.height() < tall and w.toolTip()
    user.reopen()
    w = paper_with(user, "wifi")
    assert w.height() < tall
    corner(user, w, "Unfold")
    assert w.height() == tall
    corner(user, w, "Fold")
    user.click(w, at=QPoint(90, 25))
    assert w.height() == tall
    drag(user, w, (-200, 60))
    corner(user, w, "Fold")
    at = w.pos()
    drag(user, w, (-50, 40))
    assert w.height() < tall and w.pos() == at + QPoint(-50, 40)  # moved, not opened


@pytest.mark.parametrize("how", ["double click", "pencil", "menu", "list"])
def test_edit(user, how):
    w = write(user, "wifi")
    at = w.pos()
    if how == "double click":
        QTest.mouseDClick(w, Qt.LeftButton, pos=QPoint(90, 60))
    elif how == "pencil":
        corner(user, w, "Edit")
    elif how == "menu":
        user.choose(right_click(user, w), "Edit")
    else:
        user.click(listed(user), "Edit: wifi")
    user.wait()
    e = editor(user)
    assert e.isVisible() and e.edit.toPlainText() == "wifi" and not papers(user)
    user.type(e.edit, "!", enter=True)
    assert list(papers(user)) == ["wifi!"] and paper_with(user, "wifi!").pos() == at


def test_emptied_it_keeps_its_words(user):
    corner(user, write(user, "wifi"), "Edit")
    editor(user).edit.selectAll()
    QTest.keyClick(editor(user).edit, Qt.Key_Backspace)
    QTest.keyClick(editor(user).edit, Qt.Key_Return)
    user.wait()
    assert list(papers(user)) == ["wifi"]


def test_taken_down_put_up_again_thrown_away(user):
    w = write(user, "wifi")
    at = w.pos()
    corner(user, w, "Take down")
    page = listed(user)
    assert not papers(user) and "Taken down" in user.reads(page)
    user.click(page, "Put up: wifi")
    assert paper_with(user, "wifi").pos() == at and "On your screen" in user.reads(page)
    user.click(page, "Throw away: wifi")
    assert not papers(user) and "No notes yet" in user.reads(page)
    user.click(page, "Undo")
    assert "wifi" in papers(user)
    user.click(page, "Throw away: wifi")
    user.window("home")
    assert "Undo" not in user.reads(listed(user))
    user.reopen()
    assert not papers(user)


@pytest.mark.parametrize("what", ["Throw away", "Take down"])
def test_a_double_click_in_the_list_is_for_one_note(user, what):
    for i in range(5):
        write(user, f"note {i}")
    double_click(user, listed(user), f"{what}: note 0")
    assert set(papers(user)) == {f"note {i}" for i in range(1, 5)}


# ---------------------------------------------------------------- a call
@pytest.mark.parametrize("how", ["pet", "note", "list", "shop"])
def test_hidden_for_a_call(user, how):
    """All at once, still so after a restart, until Show notes."""
    write(user, "private")
    w = write(user, "secret")
    if how == "pet":
        user.choose(user.menu(user.shop.on_screen()[0]), "Hide notes")
    elif how == "note":
        user.choose(right_click(user, w), "Hide all notes")
    elif how == "list":
        user.click(listed(user), "Hide notes")
    else:
        user.panel.popup_at(QRect(300, 0, 20, 20))
        user.wait()
        user.click(user.panel, "Hide notes")
        user.panel.hide()
    assert not papers(user)
    user.reopen()
    assert not papers(user) and "Hidden for now" in user.reads(listed(user))
    user.choose(user.menu(user.shop.on_screen()[0]), "Show notes")
    assert set(papers(user)) == {"private", "secret"}


def test_written_during_a_call(user):
    """It joins the hidden ones, and a pet says where it is."""
    write(user, "private")
    user.choose(user.menu(user.shop.on_screen()[0]), "Hide notes")
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    user.type(editor(user).edit, "ask Zoe", enter=True)
    assert not papers(user) and "hidden notes" in user.bubble()
    user.click(user.stage.bubble, "Show notes")
    assert set(papers(user)) == {"private", "ask Zoe"}


def test_no_hide_notes_without_notes(user):
    menu = user.menu(user.shop.on_screen()[0])
    assert not any("notes" in a.text() for a in menu.actions())
    menu.close()


# ---------------------------------------------------------------- five
def test_five_are_plenty(user):
    """Side by side; for a sixth a pet, or the page, says to take one down first."""
    for i in range(5):
        write(user, f"note {i}")
    boxes = [w.geometry() for w in papers(user).values()]
    assert len(boxes) == 5 and not any(a.intersects(b) for a in boxes for b in boxes if a is not b)
    user.hub.hide()
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Pin a note…")
    assert not editor(user).isVisible() and "Five notes are plenty" in user.bubble()
    page = listed(user)
    user.hub.activateWindow()
    user.until(user.hub.isActiveWindow, "the window to be in front")
    user.click(page, "Pin a note…")
    assert "Five notes are plenty" in user.reads(page)
    user.click(page, "Take down: note 0")
    user.click(page, "Pin a note…")
    user.type(editor(user).edit, "note 5", enter=True)
    assert set(papers(user)) == {f"note {i}" for i in range(1, 6)}
    user.click(page, "Put up: note 0")
    assert "Five notes are plenty" in user.reads(page) and "note 0" not in papers(user)


def test_no_pet_out_and_five_up(user):
    """Nobody to say it: the list opens instead."""
    for i in range(5):
        write(user, f"note {i}")
    user.shop.set_all(False)
    user.hub.hide()
    user.panel.pin()
    user.wait()
    assert user.hub.page["list"].isVisible() and not editor(user).isVisible()


# ---------------------------------------------------------------- screens
def test_a_screen_goes_away_and_comes_back(user):
    """The note moves to the screen that is left, whole, and goes back once the other returns; a restart in between or not."""
    laptop, desk = (0, 0, 800, 800), (800, 0, 1600, 1000)
    screens(user, laptop, desk)
    w = write(user, "wifi")
    drag(user, w, tuple((QPoint(1500, 600) - w.pos()).toTuple()))
    assert w.pos() == QPoint(1500, 600)
    screens(user, laptop)
    assert QRect(*laptop).contains(w.geometry())
    corner(user, w, "Fold")
    corner(user, w, "Unfold")
    screens(user, laptop, desk)
    assert w.pos() == QPoint(1500, 600)
    user.reopen()
    screens(user, laptop)
    assert QRect(*laptop).contains(paper_with(user, "wifi").geometry())
    screens(user, laptop, desk)
    assert paper_with(user, "wifi").pos() == QPoint(1500, 600)


def test_edited_while_its_screen_is_away(user):
    """New words don't change where it belongs."""
    laptop, desk = (0, 0, 800, 800), (800, 0, 1600, 1000)
    screens(user, laptop, desk)
    w = write(user, "wifi")
    drag(user, w, tuple((QPoint(1500, 600) - w.pos()).toTuple()))
    screens(user, laptop)
    corner(user, w, "Edit")
    assert QRect(*laptop).contains(editor(user).geometry())
    user.type(editor(user).edit, "!", enter=True)
    screens(user, laptop, desk)
    assert paper_with(user, "wifi!").pos() == QPoint(1500, 600)


def test_a_pet_sits_down_beside_a_note(user):
    """Now and then, one that passes by."""
    user.pets.BY_A_NOTE = 0
    pet = user.shop.on_screen()[0]
    life = user.stage.life(pet)
    user.until(lambda: not life.airborne, "the pet to land")
    w = write(user, "wifi")
    asked = []
    perform, user.stage.perform = user.stage.perform, lambda *what: (asked.append(what), perform(*what))

    def sat():
        """It walks on meanwhile: the note is put beside it until it takes notice, on the side with more room."""
        right = life.x + life.sw / 2 + 4
        x = right if right + w.width() < w.screen().availableGeometry().right() else life.x - life.sw / 2 - 4 - w.width()
        drag(user, w, (round(x) - w.x(), round(life.y - life.sh) - w.y()))
        user.panel.look_around.timeout.emit()
        return (pet, "listen") in asked
    user.until(sat, "the pet to sit down by the note")
