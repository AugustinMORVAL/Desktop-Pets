"""Where a distracting idea is typed during a focus: one line by the cushion. What becomes of it is thoughts.py's."""
from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QLabel, QLineEdit, QVBoxLayout, QWidget

from thoughts import LONGEST

HINT = "Enter to keep it, Esc to close"
WHOLE = "That's as much as fits in one thought"
FULL = "My paws are full: tick some away first"
CSS = """
* { font-family: "Arial Rounded MT Bold", "Chalkboard SE"; font-size: 13px; color: #5a3519; }
QLabel#hint { font-size: 11px; color: #8a6040; }
QLineEdit { background: #fffdf6; border: 2px solid #d9924a; border-radius: 9px; padding: 5px 9px;
            selection-background-color: #ffdca6; selection-color: #5a3519; }
"""


class ThoughtBox(QWidget):
    """Opened by the user, so it takes the keyboard; opened(widget) is called as it opens, to have it given back after
    aboutToHide. kept() is called once a thought is held. What was typed when it closes is there when it opens again."""
    aboutToHide = Signal()

    def __init__(self, thoughts, cushion, opened=lambda w: None, kept=lambda: None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        for a in (Qt.WA_TranslucentBackground, Qt.WA_MacAlwaysShowToolWindow):
            self.setAttribute(a)
        self.setWindowTitle("Hold this thought")
        self.setStyleSheet(CSS)
        self.thoughts, self.cushion, self.opened, self.kept = thoughts, cushion, opened, kept
        self.edit = QLineEdit(maxLength=LONGEST, placeholderText="Hold this thought…")
        self.edit.setAccessibleName("Hold this thought")
        self.edit.setAccessibleDescription(HINT)
        self.edit.returnPressed.connect(self.keep)
        self.edit.textEdited.connect(lambda t: self.hint.setText(HINT if len(t) < LONGEST else WHOLE))
        self.hint = QLabel(HINT, objectName="hint")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 11, 12, 9)
        lay.setSpacing(5)
        lay.addWidget(self.edit)
        lay.addWidget(self.hint)
        self.setFixedWidth(280)

    def open(self):
        """Over the cushion, or under it if there is no room; whole on its screen."""
        self.hint.setText(HINT)
        self.adjustSize()
        by = self.cushion.frameGeometry()
        g = (QGuiApplication.screenAt(by.center()) or QGuiApplication.primaryScreen()).availableGeometry()
        y = by.top() - self.height() - 4
        y = y if y >= g.top() else by.bottom() + 4
        self.move(QPoint(min(max(g.left() + 4, by.center().x() - self.width() // 2), g.right() - self.width() - 4), y))
        self.opened(self)
        self.show()
        self.raise_()
        self.activateWindow()
        self.edit.setFocus()

    def keep(self):
        if not self.edit.text().strip():
            self.close()
        elif self.thoughts.keep(self.edit.text()):
            self.edit.clear()
            self.close()
            self.kept()
        else:
            self.hint.setText(FULL)

    def keyPressEvent(self, e):
        self.close() if e.key() == Qt.Key_Escape else super().keyPressEvent(e)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.aboutToHide.emit()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setBrush(QColor(255, 248, 232))
        qp.setPen(QPen(QColor(205, 160, 110), 2))
        qp.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)
