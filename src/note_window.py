"""Pinned notes on the screen: small papers held by a paw-shaped pin, and the one being written.
What is on them and where they go is notes.py's; this draws them and passes clicks on."""
import html

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (QAbstractTextDocumentLayout, QColor, QCursor, QGuiApplication, QPainter, QPalette, QPen, QTextDocument,
                           QTextOption)
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from notes import LONGEST, PAPERS, free_spot, on_a_screen
from pixel_art import BED, BED_LIGHT, FLEECE, LINE, PAW, PX, blow_up, grid_image, outlined, words_font

COLORS = {"butter": ("#ffeeb5", "#ecd38c"), "rose": ("#ffdad6", "#ecb7b2"), "mint": ("#d8f0ca", "#b3d5a2"),
          "sky": ("#d5e8f7", "#aecbe3")}  # the paper, and its shade
W, TAB_W, TAB_H = 184, 152, 42
TOP = 8                 # px of the pin above the paper
TEXT = (14, TOP + 24)   # where the words begin
LEAST = 88              # px high at least, however few the words
FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint
HINT = "Enter keeps it. New line: Shift + Enter"
WHOLE = "That's as much as fits on one note"


def draw_paper(qp, w, h, paper):
    """The whole window: the paper, a corner of it turned up, and the pin."""
    face, shade = map(QColor, COLORS[paper])
    gw, gh, top, ear = w // PX, h // PX, TOP // PX, 5
    im = grid_image(gw, gh)
    art = QPainter(im)
    for inset, color in ((0, LINE), (1, face)):
        art.fillRect(inset + 1, top + inset, gw - 2 * inset - 2, gh - top - 2 * inset, color)
        art.fillRect(inset, top + inset + 1, gw - 2 * inset, gh - top - 2 * inset - 2, color)
    art.fillRect(2, gh - 2, gw - 4, 1, shade)
    art.setCompositionMode(QPainter.CompositionMode_Clear)
    for i in range(ear + 1):  # the corner is off the paper…
        art.fillRect(gw - 1 - i, gh - 1 - ear + i, i + 1, 1, LINE)
    art.setCompositionMode(QPainter.CompositionMode_SourceOver)
    for i in range(ear + 1):  # …and folded over it
        art.fillRect(gw - 1 - ear, gh - 1 - ear + i, ear - i, 1, shade)
        art.fillRect(gw - 1 - i, gh - 1 - ear + i, 1, 1, LINE)
    art.fillRect(gw - 2 - ear, gh - 1 - ear, 1, ear, LINE)
    art.fillRect(gw - 1 - ear, gh - 2 - ear, ear, 1, LINE)
    outlined(art, PAW, 7, 1, BED, BED_LIGHT)
    art.end()
    blow_up(qp, im)


def words_on(text):
    """The words, wrapped to the paper's width; a long link breaks where it must."""
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    font = words_font(13)
    font.setBold(False)
    doc.setDefaultFont(font)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(option)
    doc.setPlainText(text)
    doc.setTextWidth(W - 2 * TEXT[0])
    return doc


class Corner(QAbstractButton):
    """What a note can be asked: the pin (drawn with the paper), and a cross and a pencil, there under the mouse."""

    def __init__(self, note, what, name, act):
        super().__init__(note)
        self.what = what
        self.setFixedSize(*((30, 26) if what == "pin" else (20, 20)))
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.clicked.connect(act)

    def paintEvent(self, _):
        if self.what == "pin":
            return
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setPen(QPen(LINE, 1.5))
        qp.setBrush(FLEECE)
        qp.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        qp.setPen(QPen(LINE, 2, Qt.SolidLine, Qt.RoundCap))
        c = QRectF(self.rect()).center()
        if self.what == "cross":
            for k in (-1, 1):
                qp.drawLine(c + QPointF(-3, -3 * k), c + QPointF(3, 3 * k))
        else:  # a pencil: its body, and its tip on the paper
            qp.setPen(QPen(LINE, 3.4, Qt.SolidLine, Qt.FlatCap))
            qp.drawLine(c + QPointF(-1.5, 1.5), c + QPointF(4, -4))
            qp.setPen(QPen(LINE, 1.4, Qt.SolidLine, Qt.RoundCap))
            qp.drawLine(c + QPointF(-4, 4), c + QPointF(-1, 1))


class NoteWindow(QWidget):
    """One note. Drag it anywhere; it never takes the keyboard."""

    def __init__(self, board, note):
        super().__init__(None, FLAGS | Qt.WindowDoesNotAcceptFocus)
        for a in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_MacAlwaysShowToolWindow,
                  Qt.WA_AlwaysShowToolTips):
            self.setAttribute(a)
        self.setFocusPolicy(Qt.NoFocus)
        self.setWindowTitle("Desktop Pet's note")
        self.board, self.note, self.doc = board, note, None
        self.press = None  # (where the mouse went down, where the window was); a drag once it moved
        self.dragged = False
        notes = board.notes
        self.pin = Corner(self, "pin", "Fold", lambda: notes.fold(note))
        self.pin.move(8, 0)
        self.cross = Corner(self, "cross", "Take down. It stays in your list", lambda: notes.take_down(note))
        self.pencil = Corner(self, "pencil", "Edit", lambda: board.edit(note))
        self.refresh()

    def refresh(self):
        """Its words, its paper or its fold changed, or a screen did."""
        n = self.note
        self.doc = words_on(n.text)
        w, h = (TAB_W, TAB_H) if n.folded else (W, max(LEAST, round(self.doc.size().height()) + TEXT[1] + 16))
        self.setFixedSize(w, h + h % PX)
        self.pin.setAccessibleName("Unfold" if n.folded else "Fold")
        self.pin.setToolTip(self.pin.accessibleName())
        self.setToolTip(f"<span>{html.escape(n.text)}</span>" if n.folded else "")
        self.setAccessibleName(f"Note: {n.text}")
        self.cross.move(w - 26, TOP + (9 if n.folded else 5))
        self.pencil.move(w - 50, TOP + 5)
        self.hover(self.underMouse())
        if not self.press:
            self.move(*self.board.place(n, (w, self.height())))
        self.update()

    def hover(self, on):
        self.cross.setVisible(on)
        self.pencil.setVisible(on and not self.note.folded)

    def paintEvent(self, _):
        qp = QPainter(self)
        draw_paper(qp, self.width(), self.height(), self.note.paper)
        if self.note.folded:
            font = words_font(12)
            font.setBold(False)
            qp.setFont(font)
            qp.setPen(LINE)
            box = QRectF(32, TOP + 2, self.width() - 46, self.height() - TOP - 4)
            first = qp.fontMetrics().elidedText(self.note.text.split("\n")[0], Qt.ElideRight, round(box.width()))
            qp.drawText(box, Qt.AlignVCenter | Qt.AlignLeft | Qt.TextSingleLine, first)
        else:
            qp.translate(*TEXT)
            look = QAbstractTextDocumentLayout.PaintContext()
            palette = QPalette()
            palette.setColor(QPalette.Text, LINE)
            look.palette = palette
            self.doc.documentLayout().draw(qp, look)
        qp.end()

    # ------------------------------------------------------------ mouse
    def enterEvent(self, _):
        self.hover(True)

    def leaveEvent(self, _):
        self.hover(False)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press, self.dragged = (e.globalPosition().toPoint(), self.pos()), False

    def mouseMoveEvent(self, e):
        if self.press:
            by = e.globalPosition().toPoint() - self.press[0]
            self.dragged = self.dragged or by.manhattanLength() > 6
            if self.dragged:
                self.move(self.press[1] + by)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self.press:
            return
        self.press = None
        if self.dragged:
            self.board.notes.move(self.note, *on_a_screen(self.geometry().getRect(), self.board.screens()))
        elif self.note.folded:
            self.board.notes.fold(self.note)

    def mouseDoubleClickEvent(self, e):
        self.press = None
        if e.button() == Qt.LeftButton and not self.note.folded:
            self.board.edit(self.note)

    def contextMenuEvent(self, e):
        self.board.on_menu(self.note, e.globalPos())


class Words(QPlainTextEdit):
    """Enter is done, Shift + Enter a new line."""

    def __init__(self, done):
        super().__init__(tabChangesFocus=True)
        self.done = done

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not e.modifiers() & Qt.ShiftModifier:
            self.done()
        else:
            super().keyPressEvent(e)


class PaperDot(QAbstractButton):
    """One of the papers to pick from."""

    def __init__(self, paper):
        super().__init__(checkable=True)
        self.paper = paper
        self.setFixedSize(20, 20)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"{paper.capitalize()} paper")
        self.setToolTip(self.accessibleName())

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setPen(QPen(LINE, 2 if self.isChecked() else 1))
        qp.setBrush(QColor(COLORS[self.paper][0]))
        inset = 2 if self.isChecked() else 4
        qp.drawEllipse(QRectF(self.rect()).adjusted(inset, inset, -inset, -inset))


class NoteEditor(QWidget):
    """The paper being written on. It takes the keyboard, and gives it back after aboutToHide. However it closes, the words
    are kept."""
    aboutToHide = Signal()
    SIZE = (232, 176)

    def __init__(self, notes, opened=lambda w: None):
        super().__init__(None, FLAGS)
        for a in (Qt.WA_TranslucentBackground, Qt.WA_MacAlwaysShowToolWindow):
            self.setAttribute(a)
        self.setWindowTitle("Pin a note")
        self.setFixedSize(*self.SIZE)
        self.notes, self.opened = notes, opened
        self.note, self.paper, self.front = None, PAPERS[0], False
        self.wrote = None  # the note, once this closed; None if there were no words
        self.setStyleSheet(f"""
            QPlainTextEdit {{ background: transparent; border: none; color: {LINE.name()}; font-size: 13px;
                              font-family: "Arial Rounded MT Bold", "Segoe UI"; selection-background-color: #ffc35c;
                              selection-color: {LINE.name()}; }}
            QLabel {{ color: #6b4a35; font-family: "Arial Rounded MT Bold", "Segoe UI"; font-size: 10px; }}""")
        self.edit = Words(self.close)
        self.edit.setPlaceholderText("A few words to keep in sight…")
        self.edit.setAccessibleName("Note")
        self.edit.setAccessibleDescription(HINT)
        self.edit.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.edit.document().setDocumentMargin(0)
        self.edit.textChanged.connect(self.limit)
        self.hint = QLabel(HINT)
        self.dots = QButtonGroup(self)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch()
        for p in PAPERS:
            b = PaperDot(p)
            b.clicked.connect(lambda _=False, p=p: self.pick(p))
            self.dots.addButton(b)
            row.addWidget(b)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(TEXT[0], TOP + 5, 14, 10)
        lay.setSpacing(4)
        lay.addLayout(row)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.hint)

    def open(self, note, spot):
        """note: None for a new one."""
        self.note, self.front = note, False
        self.edit.setPlainText(note.text if note else "")
        self.edit.moveCursor(self.edit.textCursor().MoveOperation.End)
        self.pick(note.paper if note else self.paper)
        self.move(*spot)
        self.opened(self)
        self.show()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()

    def pick(self, paper):
        self.paper = paper
        next(b for b in self.dots.buttons() if b.paper == paper).setChecked(True)
        self.update()

    def limit(self):
        text = self.edit.toPlainText()
        if len(text) > LONGEST:  # what they add is cut, before the cursor, never what they had after it
            cursor = self.edit.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start, cursor.MoveMode.KeepAnchor)
            at = len(cursor.selectedText())
            after = text[at:][:LONGEST]
            before = text[:at][:LONGEST - len(after)]
            self.edit.setPlainText(before + after)
            cursor.setPosition(len(before.encode("utf-16-le")) // 2)  # as Qt counts: an emoji is two
            self.edit.setTextCursor(cursor)
        self.hint.setText(WHOLE if len(text) >= LONGEST else HINT)

    def paintEvent(self, _):
        qp = QPainter(self)
        draw_paper(qp, self.width(), self.height(), self.paper)
        qp.end()

    def keyPressEvent(self, e):
        self.close() if e.key() == Qt.Key_Escape else super().keyPressEvent(e)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.ActivationChange:
            if self.front and not self.isActiveWindow():  # a click elsewhere
                self.close()
            self.front = self.isActiveWindow()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.front = False
        self.wrote = self.notes.write(self.edit.toPlainText(), self.paper, self.note, (self.x(), self.y()))
        self.aboutToHide.emit()


class Board:
    """The notes that are up, each in its window. shown(widget) is called each time one appears, opened(widget) as one is
    being written on, on_menu(note, global point) for a right-click."""
    on_menu = staticmethod(lambda note, point: None)

    def __init__(self, notes, shown=lambda w: None, opened=lambda w: None):
        self.notes, self.shown, self.windows = notes, shown, {}
        self.editor = NoteEditor(notes, opened)
        self.editor.aboutToHide.connect(self.refresh)
        app = QGuiApplication.instance()
        for screen in app.screens():
            screen.availableGeometryChanged.connect(self.refresh)
        app.screenAdded.connect(lambda s: (s.availableGeometryChanged.connect(self.refresh), self.refresh()))
        app.screenRemoved.connect(self.refresh)
        notes.subscribe(self.refresh)
        self.refresh()

    def refresh(self, *_):
        there = [] if self.notes.hidden else self.notes.up()
        for n in [n for n in self.windows if n not in there]:
            w = self.windows.pop(n)
            w.hide()
            w.deleteLater()  # later: its cross may be what was just clicked
        for n in there:
            if n in self.windows:
                self.windows[n].refresh()
            else:
                w = self.windows[n] = NoteWindow(self, n)
                w.show()
                self.shown(w)
            self.windows[n].setVisible(not (self.editor.isVisible() and self.editor.note is n))

    def edit(self, note=None) -> bool:
        """Write on this one, or on a new one. False if there is no room for a new one."""
        if self.editor.isVisible():
            self.editor.close()
        if note is None and (self.notes.full() or not self.notes.room()):
            return False
        if note in self.windows:
            at = self.windows[note].geometry().getRect()
        else:
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            at = free_spot(NoteEditor.SIZE, self.boxes(), screen.availableGeometry().getRect())
        self.editor.open(note, on_a_screen((*at[:2], *NoteEditor.SIZE), self.screens()))
        self.refresh()
        return True

    def screens(self):
        return [s.availableGeometry().getRect() for s in QGuiApplication.screens()] or [QRect(0, 0, 1280, 800).getRect()]

    def boxes(self):
        return [w.geometry().getRect() for w in self.windows.values()]

    def place(self, note, size):
        """Where it is shown: where they left it, as long as that is on a screen."""
        if note.x is None:
            others = [w.geometry().getRect() for n, w in self.windows.items() if n is not note]
            note.x, note.y = free_spot(size, others, QGuiApplication.primaryScreen().availableGeometry().getRect())
        return on_a_screen((note.x, note.y, *size), self.screens())
