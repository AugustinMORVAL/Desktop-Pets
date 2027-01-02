"""The Friends page of the Desktop Pets window: who asks to be your friend, what your friends share with you, your friend
code and theirs. The cards, the details of a pet and adding it are the Marketplace page's (market_page.py).

Every name shown here was typed by someone else: labels showing one are plain text."""
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QToolButton, QVBoxLayout, QWidget

from catalogue import title_of
from hub import (Hero, add_row, armed, button, empty_state, page_body, plain, scrolling, setting, settings_group,
                 settings_group_head, tell)
from market import Friends, headline, shown_code
from market_page import SharedPage, literal, own_pets


def person(friend, *controls):
    """A friend's row."""
    row = setting("", "", *controls)
    name = row.findChild(QLabel, "rowTitle")
    name.setTextFormat(Qt.PlainText)
    name.setText(friend.name)
    return row


class PickPet(QDialog):
    """Which of your pets to share: a click on one goes on to the Share window."""

    PER_ROW = 3

    def __init__(self, hub, pets, picked):
        super().__init__(hub, objectName="hub")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Share a pet")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(12)
        lay.addWidget(plain("Which pet?", "heroTitle"))
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self.chips = {}
        for i, pet in enumerate(pets):
            def pick(_=False, pet=pet):
                self.accept()
                picked(pet)
            chip = self.chips[pet] = button("", "chip", pick, QToolButton)
            chip.setText(literal(chip.fontMetrics().elidedText(title_of(pet), Qt.ElideRight, 100)))
            chip.setAccessibleName(title_of(pet))
            chip.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            chip.setIcon(QIcon(hub.look(pet, "sit", 5, 40)))
            chip.setIconSize(QSize(48, 40))
            chip.setFixedSize(176, 52)
            grid.addWidget(chip, i // self.PER_ROW, i % self.PER_ROW)
        grid.setColumnStretch(self.PER_ROW, 1)
        area = scrolling(inner)
        area.setFixedSize(self.PER_ROW * 184 + 8, min(292, inner.sizeHint().height()))  # five rows, then it scrolls
        lay.addWidget(area)
        foot = QHBoxLayout()
        foot.addStretch()
        foot.addWidget(button("Cancel", "ghost", self.reject))
        lay.addLayout(foot)


class FriendsPage(SharedPage):
    """Someone without a friend code only sees how to get one."""

    FIRST, EVERY = 8_000, 30 * 60_000  # ms: when to look for news while the page is closed

    def __init__(self, hub):
        super().__init__(hub)
        self.known = None  # a market.Friends, once the server has answered; `pets` are those from friends
        self.error = ""
        self.asked = 0  # the latest question to the server: an older one's answer is out of date
        self.said = ("", False)  # what goes under the code box when the page is built again
        self.typed = None  # and in it; None: what is there now
        self.code = self.name = None  # the text boxes, while they are shown
        self.announce = None  # announce(title, text): the tray's notification (pets.py)
        self.on_waiting = None  # on_waiting(n, new): how many things wait, and how many of them haven't been seen
        self.news_pet = None  # what a click on the last notification opens; None: only the page
        self.watch = QTimer(self, interval=self.EVERY)
        self.watch.timeout.connect(self.look_for_news)

        body, lay = page_body()
        self.hero = Hero("Friends", "Share a pet with your friends only, and see what they share with you.")
        self.share_btn = button("Share a pet", "primary", self.share_a_pet)
        self.hero.add_action(self.share_btn)
        self.hero.finish_actions()
        self.share_btn.hide()
        lay.addWidget(self.hero)
        lay.addWidget(self.status)
        lay.addLayout(self.holder)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(body))

    # asking the server
    def showEvent(self, e):
        super().showEvent(e)
        self.load()
        self.count_waiting()

    def start_watching(self):
        QTimer.singleShot(self.FIRST, self, self.look_for_news)
        self.watch.start()

    def look_for_news(self):
        if self.market.has_friends:
            self.load()

    def load(self, redraw=False):
        """redraw: build the page again even when nothing changed."""
        self.asked += 1
        n = self.asked
        self.jobs.run(self.market.friends, lambda known, error: self.loaded(n, known, error, redraw))

    def loaded(self, n, known, error, redraw):
        if n != self.asked:
            return
        before = (self.known, self.error)
        self.error = error or ""
        self.hub.offer("friends", bool(known or error))  # neither: a server from before friends
        if not error:
            self.known = known
        if known:
            self.pets = [p for p in known.pets if p.creator != self.market.creator_id]
            self.want_previews(self.pets)
            requests, pets = self.market.news(known, self.installed()) if self.market.creator_id else ([], [])
            words = headline(requests, pets)
            if words and self.announce and not (self.isVisible() and self.isActiveWindow()):
                self.news_pet = pets[0] if len(pets) == 1 and not requests else None
                self.announce(*words)
        if redraw or before != (self.known, self.error):
            self.rebuild()
        self.count_waiting()

    def count_waiting(self):
        """What is on the page is seen once it is shown; a request goes on waiting for its answer."""
        known = self.known or Friends()
        if self.known and self.isVisible():
            self.market.see(known)
        if self.on_waiting:
            self.on_waiting(*self.market.waiting(known, self.installed()))

    def open_news(self):
        """What the notification was about, once the page is shown."""
        if self.news_pet and not self.details:
            self.open_pet(self.news_pet)

    # what is shown
    def rebuild(self):
        if self.typed is None and self.code:
            self.typed = self.code.text()
        self.clear()
        self.code = self.name = None
        self.box = QWidget()
        self.lay = QVBoxLayout(self.box)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(8)
        self.line = plain("", "rowSub", wordWrap=True)
        self.line.hide()
        self.share_btn.setVisible(bool(self.known and self.known.code))
        if not self.known:
            self.lay.addWidget(empty_state(self.hub, "Your friends can't be shown", "Try again in a moment.",
                                           button("Try again", "ghost", self.load)))
            self.lay.addWidget(self.line)
            self.said = (self.error, True)
        elif self.known.code:
            self.everything()
        else:
            self.start()
        if self.code:
            self.code.setText(self.typed or "")
        self.typed = None
        if self.said[0]:
            tell(self.line, *self.said)
        self.said = ("", False)
        self.holder.addWidget(self.box)
        self.refresh()
        self.tick(self.frame_i)

    def start(self):
        box = settings_group(self.lay, "Start here", "Choose the name your friends see. You get a code to give them.")
        self.name = QLineEdit(self.market.name, placeholderText="e.g. Zoé")
        self.name.setMaxLength(30)
        self.name.setMinimumWidth(120)  # the row fits a small window with large text
        self.start_btn = button("Get my friend code", "primary", self.get_code)
        self.name.returnPressed.connect(self.start_btn.click)
        self.name.textChanged.connect(lambda text: self.start_btn.setEnabled(bool(text.strip())))
        self.start_btn.setEnabled(bool(self.market.name))
        add_row(box, setting("Your name", "No account needed.", self.name, self.start_btn))
        self.lay.addWidget(self.line)

    def everything(self):
        known = self.known
        if known.requests:
            box = settings_group(self.lay, "They want to be your friend")
            for f in known.requests:
                add_row(box, person(f, button("Decline", "ghost", lambda _=False, f=f: self.run(lambda: self.market.drop(f), "")),
                                    button("Accept", "primary", lambda _=False, f=f: self.accept(f))))
        if known.friends:
            settings_group_head(self.lay, "From friends")
            if self.pets:
                shelf = QWidget()
                shelf.setLayout(self.card_grid(self.pets))
                self.lay.addWidget(shelf)
            else:
                self.lay.addWidget(empty_state(self.hub, "Nothing yet", "A pet a friend shares with you shows here."))
        box = settings_group(self.lay, "Add a friend", "Give them your code, or type theirs. One of you is enough.")
        self.copy_btn = button("Copy", "ghost", self.copy)
        mine = QLabel(shown_code(known.code), objectName="groupTitle", textInteractionFlags=Qt.TextSelectableByMouse)
        add_row(box, setting("Your friend code", "Their request shows on this page.", mine, self.copy_btn))
        self.code = QLineEdit(placeholderText="e.g. K7MPQ-3XWRT")
        self.code.setMinimumWidth(170)
        self.ask_btn = button("Add friend", "primary", self.ask)
        self.ask_btn.setEnabled(False)
        self.code.textChanged.connect(lambda text: self.ask_btn.setEnabled(bool(text.strip())))
        self.code.returnPressed.connect(self.ask_btn.click)
        waiting = f"{known.asked} of your requests {'is' if known.asked == 1 else 'are'} waiting for an answer." if known.asked else ""
        add_row(box, setting("Your friend's code", waiting, self.code, self.ask_btn))
        self.lay.addWidget(self.line)
        self.removers = {}
        if known.friends:
            box = settings_group(self.lay, "Your friends")
            for f in known.friends:
                b = self.removers[f.id] = button("Remove", "danger", lambda: None)
                b.setToolTip("You stop seeing each other's private pets. Pets already added stay.")
                armed(b, "Remove this friend?", lambda f=f: self.run(lambda: self.market.drop(f), f"{f.name} is no longer your friend."))
                add_row(box, person(f, b))
        self.renew_btn = button("Get a new code", "link", lambda: None)
        self.renew_btn.setToolTip("When someone you don't know has yours")
        armed(self.renew_btn, "The old one stops working. Click again to replace it.",
              lambda: self.run(self.market.new_code, "This is your new code. Your friends are still here."))
        self.lay.addWidget(self.renew_btn, 0, Qt.AlignLeft)

    def refresh(self):
        super().refresh()
        self.count_waiting()

    def tick(self, i):
        super().tick(i)
        theirs = [w for p in self.pets[:3] if not (w := self.walk_frame(p, i, 56)).isNull()]
        self.hero.set_walkers(theirs or [self.hub.look(p, "walk", i, 56) for p in self.hub.shop.out()[:3]])

    # what you do here
    def share_a_pet(self):
        """Pick one of yours, then the Share window, for friends. With none yet: to Add a pet."""
        pets = own_pets(self.hub)
        if not pets:
            self.hub.go("add")
            return
        self.picker = PickPet(self.hub, pets, lambda pet: self.hub.share_pet(pet, with_friends=True))
        self.picker.open()

    def get_code(self):
        self.market.set_name(self.name.text())
        self.market.key()  # made here, on the GUI thread
        self.run(self.market.new_code, "")

    def copy(self):
        QGuiApplication.clipboard().setText(shown_code(self.known.code))
        tell(self.line, "Copied. Send it to your friend.")

    def ask(self):
        text = self.code.text()
        self.run(lambda: self.market.ask(text), lambda friends: "You are friends now." if friends else
                 "Asked. You are friends once they accept.", clear=True)

    def accept(self, friend):
        self.run(lambda: self.market.accept(friend), f"You and {friend.name} are friends now.")

    def run(self, work, said, clear=False):
        """Sends something off the GUI thread, says how it went, and shows what changed.
        said: words, or a function of the answer. clear: the code typed has been used."""
        text = self.code.text() if self.code else ""
        self.box.setEnabled(False)

        def done(answer, error):
            self.said = (error, True) if error else (said(answer) if callable(said) else said, False)
            self.typed = "" if clear and not error else text
            self.load(redraw=True)
        self.jobs.run(work, done)
