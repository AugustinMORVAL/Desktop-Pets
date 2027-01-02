"""Remind me: a few words, then one click on a moment, or one they type. What becomes of it is reminders.py's."""
import time
from datetime import datetime, timedelta

from PySide6.QtCore import QDate, QLocale, QRect, QSize, Qt, QTime, QTimer
from PySide6.QtGui import QColor, QCursor, QTextCharFormat
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDateEdit, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSpinBox,
                               QTimeEdit, QVBoxLayout, QWidget)

from reminders import EVERY, FULL, LONGEST, NOT_VITAL, easy_moments, instant, on
from sheet_prompt import BASE
from thought_box import CSS, ThoughtBox

WHEN = "When? Click one, or type your own time."
WORDS_FIRST = "First a few words: what should I remind you of?"
PASSED = "That moment has passed already. A later one?"
MORE, LESS = "Every day, or even while I focus…", "Fewer choices"
BOX_CSS = CSS + """
QPushButton { background: #ffdca6; border: 2px solid #d9924a; border-radius: 9px; padding: 5px 8px; font-size: 12px; }
QPushButton:hover, QPushButton:focus { background: #ffd08a; }
QPushButton:pressed { background: #f5c074; }
QPushButton[quiet="true"] { background: #fffaf0; border-color: #ecd6b3; }
QPushButton[quiet="true"]:hover, QPushButton[quiet="true"]:focus { background: #fff0d8; }
QPushButton[quiet="true"]:checked { background: #ffdca6; border-color: #d9924a; }
QPushButton#more { background: transparent; border: none; color: #8a6040; font-size: 11px; padding: 2px; text-align: left; }
QPushButton#more:hover, QPushButton#more:focus { color: #5a3519; text-decoration: underline; }
QCheckBox { font-size: 12px; }
QDateEdit, QTimeEdit, QSpinBox { background: #fffdf6; border: 2px solid #ecd6b3; border-radius: 9px; padding: 4px 6px; font-size: 12px;
                       selection-background-color: #ffdca6; selection-color: #5a3519; }
QDateEdit:focus, QTimeEdit:focus, QSpinBox:focus { border-color: #d9924a; }
QDateEdit::drop-down { border: none; width: 20px; }
QDateEdit::down-arrow { image: url("CHEVRON"); width: 10px; height: 6px; }
QCalendarWidget QWidget { background: #fff8e8; alternate-background-color: #ffefd2; }
QCalendarWidget QToolButton { background: transparent; border: none; padding: 4px; }
QCalendarWidget QAbstractItemView { selection-background-color: #ffc35c; selection-color: #3d2620; }
QCalendarWidget QAbstractItemView:disabled { color: #cbb39a; }
""".replace("CHEVRON", (BASE / "assets" / "chevron.svg").as_posix())


class RemindBox(ThoughtBox):
    """The one-line box, with moments under it. kept(reminder) is called once one is set."""
    TITLE = "Remind me"
    LOOK = BOX_CSS

    def __init__(self, reminders, opened=lambda w: None, kept=lambda r: None):
        super().__init__(None, None, opened, kept)
        self.reminders, self.changing, self.opened_at = reminders, None, 0.0
        self.setFixedWidth(330)
        self.edit.setMaxLength(LONGEST)
        self.edit.setPlaceholderText("Call the dentist…")
        self.edit.setAccessibleDescription("What should I remind you of? Then pick a moment.")
        self.edit.textEdited.disconnect()
        self.edit.textEdited.connect(lambda t: self.hint.setText(WHEN if len(t) < LONGEST else "That's as much as fits."))
        lay = self.layout()
        self.moments = QGridLayout()
        self.moments.setSpacing(6)
        lay.addSpacing(2)
        lay.addLayout(self.moments)
        lay.addSpacing(4)
        self.wait = QSpinBox(minimum=1, maximum=24 * 60, prefix="In ", suffix=" min", buttonSymbols=QSpinBox.NoButtons)
        self.wait.setAccessibleName("In how many minutes")
        pick = QPushButton("Set", clicked=self.pick_wait)
        pick.setAccessibleName("Remind me in this many minutes")
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.wait, 1)
        row.addWidget(pick)
        lay.addLayout(row)
        english = QLocale(QLocale.English, QLocale.UnitedKingdom)
        self.day = QDateEdit(calendarPopup=True, displayFormat="ddd d MMM yyyy")
        self.hour = QTimeEdit(displayFormat="HH:mm", buttonSymbols=QTimeEdit.NoButtons)
        self.day.setAccessibleName("Day")
        self.hour.setAccessibleName("Time")
        for w in (self.day, self.hour):
            w.setLocale(english)
        self.day.calendarWidget().setLocale(english)
        ink = QTextCharFormat()
        ink.setForeground(QColor("#5a3519"))
        for d in (Qt.Saturday, Qt.Sunday):  # red otherwise
            self.day.calendarWidget().setWeekdayTextFormat(d, ink)
        pick = QPushButton("Set", clicked=self.pick_own)
        pick.setAccessibleName("Remind me on this day, at this time")
        row = QHBoxLayout()
        row.setSpacing(6)
        for w, stretch in ((self.day, 1), (self.hour, 0), (pick, 0)):
            row.addWidget(w, stretch)
        lay.addLayout(row)
        self.more = QPushButton(MORE, objectName="more", clicked=lambda: self.show_more(self.extra.isHidden()))
        lay.addWidget(self.more)

        self.extra = QWidget()
        rows = QVBoxLayout(self.extra)
        rows.setContentsMargins(0, 0, 0, 4)
        rows.setSpacing(8)
        self.every = QButtonGroup(self)
        row = QHBoxLayout()
        row.setSpacing(6)
        for key, name in EVERY.items():
            b = QPushButton(name, checkable=True, checked=not key)
            b.key = key
            b.setProperty("quiet", True)
            self.every.addButton(b)
            row.addWidget(b)
        rows.addLayout(row)
        self.vital = QLabel(NOT_VITAL, objectName="hint", wordWrap=True)
        rows.addWidget(self.vital)
        self.every.buttonToggled.connect(lambda *_: self.fit())
        self.anyway = QCheckBox("Even while I focus")
        rows.addWidget(self.anyway)
        lay.addWidget(self.extra)
        for b in self.findChildren(QPushButton):
            self.dress(b)

    @staticmethod
    def dress(b):
        b.setCursor(Qt.PointingHandCursor)
        b.setFocusPolicy(Qt.StrongFocus)  # with Tab on a Mac too

    def open(self, by=None, text=None, change=None):
        """by: as in ThoughtBox, else the mouse. text: to begin with, instead of what was left there. change: a reminder to set anew."""
        if self.isVisible() and not (text or change):
            self.activateWindow()
            return
        if change or self.changing:
            text = change.text if change else text or ""
        self.changing, self.opened_at = change, time.time()
        if text is not None:
            self.edit.setText(text)
        while self.moments.count():
            old = self.moments.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        for i, (name, at) in enumerate(easy_moments(self.opened_at)):
            b = QPushButton(name, clicked=lambda _=False, at=at: self.pick(at))
            self.dress(b)
            self.moments.addWidget(b, i // 2, i % 2)
        # whatever repeats stays so until they say otherwise; anything new comes once
        next(b for b in self.every.buttons() if b.key == (change.every if change else "")).setChecked(True)
        self.anyway.setChecked(bool(change and change.anyway))
        start = datetime.now() + timedelta(hours=1)
        due = instant(change.at) if change and change.every else change.due() if change else float("inf")  # its usual time
        start = datetime.fromtimestamp(due) if due < float("inf") else start.replace(minute=0)
        self.wait.setValue(30)
        self.day.setMinimumDate(QDate.currentDate())
        self.day.setDate(QDate(start.year, start.month, start.day))
        self.hour.setTime(QTime(start.hour, start.minute))
        self.extra.setVisible(bool(change))
        self.fit()
        super().open(by or QRect(QCursor.pos(), QSize(1, 1)))
        self.hint.setText(WHEN)

    def show_more(self, on):
        self.extra.setVisible(on)
        self.fit()

    def fit(self):
        """As tall as what it shows, and still whole on its screen."""
        self.more.setText(LESS if not self.extra.isHidden() else MORE)
        self.vital.setHidden(not self.every.checkedButton().key)
        self.layout().activate()
        self.setFixedHeight(self.layout().totalHeightForWidth(self.width()) if self.layout().hasHeightForWidth()
                            else self.layout().sizeHint().height())
        if self.isVisible():
            self.move(self.x(), min(self.y(), self.screen().availableGeometry().bottom() - self.height() - 4))

    def keep(self):
        """Enter, in the line: on to the moments."""
        if self.edit.text().strip():
            first = self.moments.itemAt(0).widget()  # in a moment: this Enter would click it as well
            QTimer.singleShot(0, first, lambda: first.setFocus(Qt.TabFocusReason))
        self.hint.setText(WHEN if self.edit.text().strip() else WORDS_FIRST)

    def pick_wait(self):
        self.pick(self.opened_at + self.wait.value() * 60.0)

    def pick_own(self):
        d, t = self.day.date(), self.hour.time()
        self.pick(on(d.toPython(), t.hour(), t.minute()))

    def pick(self, at):
        now = time.time()
        if isinstance(at, float):  # from now, not from when the box opened
            at += now - self.opened_at
        if not self.edit.text().strip():
            self.hint.setText(WORDS_FIRST)
            self.edit.setFocus()
        elif instant(at) <= now:
            self.hint.setText(PASSED)
        elif r := self.reminders.add(self.edit.text(), at, self.every.checkedButton().key, self.anyway.isChecked(),
                                     self.changing):
            self.edit.clear()
            self.changing = None
            self.close()
            self.kept(r)
        else:
            self.hint.setText(FULL)

    def keyPressEvent(self, e):
        b = self.focusWidget()
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and isinstance(b, QPushButton):
            b.click()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and b in (self.wait, self.day, self.hour):  # typed: Enter sets it
            self.pick_wait() if b is self.wait else self.pick_own()
        else:
            super().keyPressEvent(e)
