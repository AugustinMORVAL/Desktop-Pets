"""The marketplace in the Desktop Pets window: the page to browse and add, the window to share a pet or a family,
and the profile rows in Settings. A Qt face on market.py, built from hub.py's pieces.

Every name shown here may have been typed by a stranger: labels showing one are plain text."""
import sys
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QObject, QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QSizePolicy, QToolButton, QVBoxLayout, QWidget)
from shiboken6 import isValid

from catalogue import BadSheet, CatalogueError, say, title_of
from extract_frames import COLS
from hub import (Hero, Opens, Strip, Switch, add_row, armed, button, choice, empty_state, group, label, page_body, pets_line,
                 plain, repolish, scrolling, setting, settings_group, tell)
from market import Friends, MarketError, explore, kinds, local_name, origin, report_url, set_origin
from pet_card import ActionShow, bio_lines, draw_standing, fit_height
from pet_file import SUFFIX, save as save_pet_file
from shop import FamilyError


class Jobs(QObject):
    """Runs work off the GUI thread and hands done(result, error) back on it; `error` is words for the user.
    It goes with its parent: a window closed meanwhile is never called back."""

    def __init__(self, parent):
        super().__init__(parent)
        self.waiting = []  # (answer, done)
        self.timer = QTimer(self, interval=80)
        self.timer.timeout.connect(self.collect)

    def run(self, work, done):
        answer = []

        def task():
            try:
                answer.append((work(), None))
            except MarketError as e:
                answer.append((None, str(e)))
            except (BadSheet, CatalogueError) as e:
                answer.append((None, say(e)))
            except Exception:
                traceback.print_exc(file=sys.stderr)
                answer.append((None, "Something went wrong."))
        threading.Thread(target=task, daemon=True).start()
        self.waiting.append((answer, done))
        self.timer.start()

    def collect(self):
        for job in [j for j in self.waiting if j[0]]:
            self.waiting.remove(job)
            job[1](*job[0][0])
        if not self.waiting:
            self.timer.stop()

    @property
    def busy(self):
        return bool(self.waiting)


def literal(text):
    """A button's text shown as typed: no & shortcut."""
    return text.replace("&", "&&")


# ---------------------------------------------------------------- the page
class Walker(QWidget):
    """A shared pet's preview (six walk frames side by side) walking on a ground line; a paw until it arrives."""

    def __init__(self, height=88):
        super().__init__()
        self.strip, self.i = QPixmap(), 0
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def show_frame(self, strip, i):
        self.strip, self.i = strip, i
        self.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor(0, 0, 0, 60))
        qp.drawRoundedRect(r, 8, 8)
        ground = r.bottom() - 10
        qp.setPen(QColor(255, 255, 255, 30))
        qp.drawLine(QPointF(10, ground), QPointF(r.right() - 10, ground))
        draw_standing(qp, self.strip, self.i, COLS, r.adjusted(6, 8, -6, -8), ground)


def pet_action(page, pet, removed=lambda: None):
    """The button that adds a shared pet, or takes it off the marketplace when it is yours."""
    if pet.creator != page.market.creator_id:
        return button(add_text(pet), "primary", lambda: page.add(pet))
    b = button("Remove", "danger", lambda: None)

    def remove():
        page.remove(pet)
        removed()
    armed(b, "Sure?", remove)
    b.setToolTip("Take it off the marketplace; your own copy stays")
    return b


def add_text(pet):
    return "Add to shop" if pet.private else "Add"


def show_action(b, busy, added, text="Add"):
    """An Add button's state."""
    b.setText("Adding…" if busy else "✓ Added" if added else text)
    b.setEnabled(not busy and not added)
    b.setObjectName("ghost" if added else "primary")
    repolish(b)


class SharedCard(Opens, QFrame):
    """One shared pet: walking, its name, who made it, and a button to add it (or remove it, when it is yours).
    A click on it opens its details."""

    def __init__(self, page, pet):
        super().__init__(objectName="group")
        self.page, self.pet = page, pet
        self.setMinimumWidth(160)
        self.make_link(f"{title_of(pet.name)}: details")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(4)
        self.walker = Walker()
        lay.addWidget(self.walker)
        lay.addWidget(plain(title_of(pet.name), "rowTitle"))
        foot = QHBoxLayout()
        mine = pet.creator == page.market.creator_id
        if pet.private:
            lay.addWidget(plain(f"by {pet.by}", "rowSub"))
            foot.addStretch()
        else:
            by = button(literal(f"by {pet.by}"), "link", lambda: page.see_creator(pet.creator, pet.by))
            by.setToolTip("See everything this creator shares")
            lay.addWidget(by, 0, Qt.AlignLeft)
            foot.addWidget(label(("Yours · " if mine else "") + f"↓ {pet.downloads}", "rowSub"), 1)
        self.action = pet_action(page, pet)
        self.mine = mine
        foot.addWidget(self.action)
        lay.addLayout(foot)

    def opened(self):
        self.page.open_pet(self.pet)

    def show_state(self, added):
        if not self.mine:
            show_action(self.action, self.pet.id in self.page.adding, added, add_text(self.pet))


class SharedFamilyRow(QFrame):
    """One shared family: its pets walking, its name and maker, and a button to add the lot."""

    def __init__(self, page, family):
        super().__init__(objectName="group")
        self.page, self.family = page, family
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 16, 10)
        lay.setSpacing(12)
        self.strip = Strip()
        lay.addWidget(self.strip)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(plain(family.name, "rowTitle"))
        col.addWidget(button(literal(f"by {family.by}  ·  {pets_line(len(family.pets))}"), "link",
                             lambda: page.see_creator(family.creator, family.by)), 0, Qt.AlignLeft)
        lay.addLayout(col, 1)
        self.mine = family.creator == page.market.creator_id
        if self.mine:
            self.action = button("Remove", "danger", lambda: None)
            armed(self.action, "Sure?", lambda: page.remove(family))
        else:
            self.action = button("Add family", "primary", lambda: page.add_family(family))
        lay.addWidget(self.action, 0, Qt.AlignVCenter)

    def show_state(self, added):
        if not self.mine:
            show_action(self.action, self.family.id in self.page.adding, added, "Add family")


class Neighbour(Opens, QFrame):
    """Another pet of the same creator, small; a click shows its details instead."""

    def __init__(self, dialog, pet):
        super().__init__(objectName="group")
        self.dialog, self.pet = dialog, pet
        self.make_link(f"{title_of(pet.name)}: details")
        self.setFixedWidth(92)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)
        self.walker = Walker(52)
        lay.addWidget(self.walker)
        name = plain("", "rowSub", alignment=Qt.AlignCenter)
        name.setText(name.fontMetrics().elidedText(title_of(pet.name), Qt.ElideRight, 72))
        lay.addWidget(name)

    def opened(self):
        # on the next turn: showing another pet destroys this widget, still busy with the click
        QTimer.singleShot(0, self.dialog, lambda: self.dialog.show_pet(self.pet))


class PetDetails(QDialog):
    """A shared pet's card: doing what you pick in the shop window, its species, who made it, its bio and what else they share.
    The marketplace's preview only has it walking: the rest is fetched when it is first asked for."""

    WIDTH, NEIGHBOURS = 440, 4

    def __init__(self, page, pet):
        super().__init__(page.hub, objectName="hub")
        self.page = page
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFixedWidth(self.WIDTH)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 16, 16, 16)
        self.body = None
        self.show_pet(pet)

    def show_pet(self, pet):
        page, self.pet = self.page, pet
        if self.body:
            self.lay.removeWidget(self.body)
            self.body.hide()
            self.body.deleteLater()
        self.setWindowTitle(title_of(pet.name))
        self.body = QWidget()
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.here = page.installed().get(pet.id)  # the pet it became here
        self.show_ = ActionShow(page.hub, self.here or page.drafts.get((pet.id, pet.version)), pet.id, ask=self.look)
        lay.addWidget(self.show_)

        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(plain(title_of(pet.name), "heroTitle", wordWrap=True), 1)
        if pet.kind:
            pill = plain(title_of(pet.kind), "pill")
            pill.setFixedHeight(20)
            head.addWidget(pill, 0, Qt.AlignVCenter)
        lay.addLayout(head)
        self.mine = pet.creator == page.market.creator_id
        facts = QHBoxLayout()
        facts.setSpacing(8)
        self.by = plain(f"by {pet.by}", "rowSub") if pet.private else button(literal(f"by {pet.by}"), "link", self.see_creator)
        self.by.setToolTip("" if pet.private else "See everything this creator shares")
        facts.addWidget(self.by)
        times = f"downloaded {pet.downloads} time{'s' * (pet.downloads != 1)}" if pet.downloads else "not downloaded yet"
        if pet.private:
            times = "only for friends"
        facts.addWidget(label(f"·  {times}" + ("  ·  yours" if self.mine else ""), "rowSub"))
        facts.addStretch()
        lay.addLayout(facts)
        self.lines = bio_lines(pet.bio)
        for line in self.lines:
            lay.addWidget(line)

        others = [p for p in page.pets if p.creator == pet.creator and p.id != pet.id]
        self.neighbours = [Neighbour(self, p) for p in others[:self.NEIGHBOURS]]
        if others:
            lay.addWidget(plain("Your other pets" if self.mine else f"More from {pet.by}", "section"))
            row = QHBoxLayout()
            row.setSpacing(8)
            for n in self.neighbours:
                row.addWidget(n)
            row.addStretch()
            lay.addLayout(row)
            if len(others) > self.NEIGHBOURS and not pet.private:
                lay.addWidget(button(f"See all {len(others) + 1}", "link", self.see_creator), 0, Qt.AlignLeft)

        self.line = plain("", "rowSub", wordWrap=True)
        self.line.hide()
        lay.addWidget(self.line)
        foot = QHBoxLayout()
        self.report_btn = button("Report", "link", self.report)
        self.report_btn.setToolTip("Say that this pet shouldn't be on the marketplace")
        self.report_btn.setAutoDefault(False)
        if self.mine or pet.private:  # a report is public
            self.report_btn.hide()
        foot.addWidget(self.report_btn)
        foot.addStretch()
        close = button("Close", "ghost", self.reject)
        self.action = pet_action(page, pet, removed=self.accept)
        for b in (close, self.action):
            b.setAutoDefault(False)
            foot.addWidget(b)
        lay.addLayout(foot)
        self.lay.addWidget(self.body)
        self.body.show()  # a hidden widget takes no room
        self.refresh()
        self.tick(page.frame_i)
        fit_height(self)

    def say(self, text, error=True):
        tell(self.line, text, error=error)
        self.body.updateGeometry()  # or it is still measured with the line that just went
        fit_height(self)

    def look(self):
        self.say("Fetching what it can do…", error=False)
        self.page.look(self.pet)

    def looked(self, draft, error):
        if self.here:  # added meanwhile: it plays from your own copy
            return
        self.say(error or "")
        self.show_.arrived(draft)

    def report(self):
        """The first click says who will read it, the second opens the browser."""
        if self.report_btn.text() == "Report":
            self.report_btn.setText("Write it on GitHub ↗")
            self.say("A report is public: anyone can read it on GitHub, with your account's name. You need a GitHub "
                     "account, and nothing is sent until you post it there.", error=False)
        else:
            QDesktopServices.openUrl(QUrl(report_url(self.pet)))

    def see_creator(self):
        pet = self.pet
        self.accept()
        self.page.show_tab("pets")
        self.page.see_creator(pet.creator, pet.by)

    def refresh(self):
        here = self.page.installed().get(self.pet.id)
        if here != self.here:  # added, renamed or removed meanwhile
            self.show_pet(self.pet)
        elif not self.mine:
            show_action(self.action, self.pet.id in self.page.adding, bool(here), add_text(self.pet))

    def tick(self, i):
        if not self.show_.pet:
            self.show_.showcase.show_frame(self.page.pixmap(self.pet), i, COLS)
        for n in self.neighbours:
            n.walker.show_frame(self.page.pixmap(n.pet), i)


def own_pets(hub):
    """The pets you may share: not someone else's, nor the app's."""
    market, folder = hub.market, hub.catalogue.folder_of
    return [p for p in hub.shop.names() if (found["creator"] == market.creator_id if (found := hub.origin(p)) else
                                            not market.comes_with_app(folder(p)))]


class SharedPage(QWidget):
    """What a page of shared pets does, whoever they are for: their previews and cards, the details of one, adding it."""

    CARD_W = 180

    def __init__(self, hub):
        super().__init__()
        self.hub, self.market = hub, hub.market
        self.pets = []
        self.previews, self.pixmaps = {}, {}  # (pet id, version) -> the preview's bytes, then its pixmap
        self.drafts = {}  # (pet id, version) -> a pet looked at closely, as a new arrival; the next launch clears its files
        self.looking = set()  # the same keys, being fetched
        self.cards = {}  # listing id -> card or row shown
        self.details = None  # the PetDetails open, if any
        self.adding = set()  # listing ids being downloaded
        self.jobs = Jobs(self)
        self.frame_i = 0
        self.columns = 0  # of the cards; 0: none are shown
        self.status = plain("", "rowSub", wordWrap=True)
        self.status.hide()
        self.holder = QVBoxLayout()  # what rebuild() fills

    def clear(self):
        while self.holder.count():
            w = self.holder.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.cards, self.columns = {}, 0

    def want_previews(self, pets):
        missing = [p for p in pets if (p.id, p.version) not in self.previews]
        if missing:
            self.jobs.run(lambda: self.fetch_previews(missing), lambda *_: self.tick(self.frame_i))

    def fetch_previews(self, pets):
        todo = list(pets)

        def work():
            while todo:
                try:
                    pet = todo.pop()
                    self.previews[pet.id, pet.version] = self.market.preview(pet)
                except (IndexError, MarketError):
                    pass  # another worker took the last one, or this card keeps the paw
        # daemon threads, so quitting never waits for them
        workers = [threading.Thread(target=work, daemon=True) for _ in range(6)]
        for w in workers:
            w.start()
        for w in workers:
            w.join()

    def pixmap(self, pet):
        key = (pet.id, pet.version)
        if key not in self.pixmaps:
            if key not in self.previews:
                return QPixmap()
            pm = QPixmap()
            pm.loadFromData(self.previews[key])
            self.pixmaps[key] = pm
        return self.pixmaps[key]

    def card_grid(self, pets):
        lay = QGridLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.columns = self.fitting_columns()
        for i, pet in enumerate(pets):
            self.cards[pet.id] = SharedCard(self, pet)
            lay.addWidget(self.cards[pet.id], i // self.columns, i % self.columns)
        for c in range(self.columns):
            lay.setColumnStretch(c, 1)
        return lay

    def fitting_columns(self):
        return max(2, (self.width() - 48) // self.CARD_W)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.columns and self.cards and self.fitting_columns() != self.columns:
            self.rebuild()

    def installed(self):
        """listing id -> the pet it became here."""
        return {found["id"]: pet for pet in self.hub.shop.names() if (found := self.hub.origin(pet))}

    def open_pet(self, pet):
        self.details = PetDetails(self, pet)
        self.details.finished.connect(self.details_closed)
        self.details.open()

    def look(self, pet):
        """Fetches a pet's whole sheet for the details open on it, off the GUI thread, once."""
        key = (pet.id, pet.version)
        if key in self.looking:
            return
        self.looking.add(key)

        def done(draft, error):
            self.looking.discard(key)
            if draft:
                self.drafts[key] = draft
            if self.details and (self.details.pet.id, self.details.pet.version) == key:
                self.details.looked(draft, error)
        self.jobs.run(lambda: self.market.download(pet, self.hub.catalogue, look=True), done)

    def details_closed(self):
        self.details = None

    def refresh(self):
        if self.details:
            self.details.refresh()
        cards = [c for c in self.cards.values() if isinstance(c, SharedCard)]
        here = self.installed() if cards else {}
        for card in cards:
            card.show_state(card.pet.id in here)

    def tick(self, i):
        self.frame_i = i
        if self.details:
            self.details.tick(i)
        for card in self.cards.values():
            if isinstance(card, SharedCard):
                card.walker.show_frame(self.pixmap(card.pet), i)

    def walk_frame(self, pet, i, height):
        """One frame of a preview, at a height."""
        strip = self.pixmap(pet)
        if strip.isNull():
            return strip
        dpr = self.devicePixelRatioF() or 1.0
        width = strip.width() // COLS
        frame = strip.copy((i % COLS) * width, 0, width, strip.height())
        frame = frame.scaledToHeight(round(height * dpr), Qt.SmoothTransformation)
        frame.setDevicePixelRatio(dpr)
        return frame

    # adding
    def add(self, pet):
        self.fetch(pet.id, [pet], lambda: None)

    def fetch(self, listing, pets, then):
        """Downloads and cuts pets off the GUI thread, adopts them on it, then runs then()."""
        if listing in self.adding:
            return
        self.adding.add(listing)
        tell(self.status, "")
        if self.details:
            self.details.say("")
        catalogue = self.hub.catalogue

        def work():
            drafts = []
            try:
                for pet in pets:
                    drafts.append((pet, self.market.download(pet, catalogue)))
            except Exception:
                for _, draft in drafts:
                    catalogue.discard(draft)
                raise
            return drafts

        def done(drafts, error):
            self.adding.discard(listing)
            for pet, draft in drafts or []:
                if pet.id in self.installed():
                    catalogue.discard(draft)
                    continue
                name = local_name(set(self.hub.shop.names()), pet.name, pet.by)
                try:
                    entry = catalogue.adopt(draft, name, name if pet.species == pet.name else pet.species or name)
                except (CatalogueError, OSError) as e:
                    catalogue.discard(draft)
                    error = say(e) if isinstance(e, CatalogueError) else "Couldn't save that pet."
                    continue
                self.hub.shop.add(entry.name, entry.species)
            if error:
                tell(self.status, error, error=True)
                if self.details:  # it covers the page's own line
                    self.details.say(error)
            else:
                then()
            self.refresh()
        self.refresh()
        self.jobs.run(work, done)


class MarketPage(SharedPage):
    """What people share: pets as cards, families as rows; search, look at one species or one creator, sort."""

    STALE = 300_000  # ms: older than this, opening the page fetches it again

    def __init__(self, hub):
        super().__init__(hub)
        self.families = []
        self.creator = None  # (id, name) while looking at one creator's things
        self.tab = "pets"
        self.kind, self.popular = None, False  # the species picked (None: all; "": pets with none), and the order
        self.loading = False
        self.age = QElapsedTimer()

        body, lay = page_body()
        self.hero = Hero("Marketplace", "Pets and families people share. Add one and it comes out on your screen.")
        self.hero.add_action(button("Share yours", "primary", self.share_yours))
        self.hero.add_action(button("Refresh", "ghost", self.load))
        self.hero.finish_actions()
        lay.addWidget(self.hero)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit(placeholderText="Search a pet or a creator", clearButtonEnabled=True)
        self.search.findChild(QToolButton).setAccessibleName("Clear the search")
        self.search.textChanged.connect(lambda _: self.rebuild())
        bar.addWidget(self.search, 1)
        tabs = QHBoxLayout()
        tabs.setSpacing(0)
        self.tabs = QButtonGroup(self)
        for key, text in (("pets", "Pets"), ("families", "Families")):
            b = button(text, "seg", lambda _=False, k=key: self.show_tab(k), QToolButton)
            b.setCheckable(True)
            b.setChecked(key == self.tab)
            self.tabs.addButton(b)
            tabs.addWidget(b)
        bar.addLayout(tabs)
        bar.addWidget(button("My profile", "ghost", self.open_profile))
        lay.addLayout(bar)
        self.creator_btn = button("", "chip", lambda: self.see_creator(None, None), QToolButton)
        self.creator_btn.setToolTip("Show everyone's again")
        self.creator_btn.hide()
        self.kind_box = choice([(None, "All species")], None, self.see_kind)
        self.kind_box.setAccessibleName("Species")
        self.kind_box.setSizeAdjustPolicy(QComboBox.AdjustToContents)  # filled later, with names of any length
        self.sort_box = choice([(False, "Newest first"), (True, "Most downloaded")], False, self.sort)
        self.sort_box.setAccessibleName("Order")
        filters = QHBoxLayout()
        filters.setSpacing(8)
        for w in (self.kind_box, self.sort_box, self.creator_btn):
            filters.addWidget(w)
        filters.addStretch()
        lay.addLayout(filters)
        lay.addWidget(self.status)
        lay.addLayout(self.holder)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(body))

    # fetching
    def showEvent(self, e):
        if not self.loading and (not self.age.isValid() or self.age.elapsed() > self.STALE):
            self.load()
        super().showEvent(e)

    def load(self):
        if self.loading:
            return
        self.loading = True
        tell(self.status, "Fetching the marketplace…")
        self.jobs.run(self.market.shelf, self.loaded)

    def loaded(self, shelf, error):
        self.loading = False
        if error:
            tell(self.status, error, error=True)
            return
        self.pets, self.families = shelf
        self.fill_kinds()
        self.age.start()
        tell(self.status, "")
        self.rebuild()
        self.want_previews(self.pets)

    # what is shown
    def show_tab(self, tab):
        self.tab = tab
        for b in self.tabs.buttons():
            b.setChecked(b.text().lower() == tab)
        for box in (self.kind_box, self.sort_box):  # families have neither species nor downloads
            box.setVisible(tab == "pets")
        self.rebuild()

    def fill_kinds(self):
        """The species there are to pick from, keeping the one picked while someone still shares it."""
        found = kinds(self.pets)
        if self.kind not in dict(found):
            self.kind = None
        box = self.kind_box
        box.blockSignals(True)
        box.clear()
        box.addItem("All species", None)
        for kind, n in found:
            box.addItem(f"{title_of(kind) if kind else 'No species'} ({n})", kind)
        box.setCurrentIndex(0 if self.kind is None else 1 + [k for k, _ in found].index(self.kind))
        box.blockSignals(False)

    def see_kind(self, kind):
        self.kind = kind
        self.rebuild()

    def sort(self, popular):
        self.popular = popular
        self.rebuild()

    def see_creator(self, creator, name):
        self.creator = (creator, name) if creator else None
        if creator:
            self.creator_btn.setText(literal(f"By {name}   ✕"))
            self.search.clear()
            self.kind_box.setCurrentIndex(0)  # everything they share
        self.creator_btn.setVisible(bool(creator))
        self.rebuild()

    def show_all(self):
        self.search.clear()
        self.kind_box.setCurrentIndex(0)
        self.see_creator(None, None)

    def share_yours(self):
        """To the Pets page, where each pet's card has Share; to Add a pet while there is nothing of yours to share."""
        self.hub.go("pets" if own_pets(self.hub) else "add")

    def matches(self, *texts):
        words = self.search.text().lower().split()
        return all(any(w in t.lower() for t in texts) for w in words)

    def shown(self):
        by_creator = lambda x: not self.creator or x.creator == self.creator[0]  # noqa: E731
        if self.tab == "pets":
            return [p for p in explore(self.pets, self.kind, self.popular)
                    if by_creator(p) and self.matches(title_of(p.name), p.by, title_of(p.species))]
        return [f for f in self.families if by_creator(f) and self.matches(f.name, f.by)]

    def rebuild(self):
        self.clear()
        if not (self.age.isValid() or self.pets):
            return
        things = self.shown()
        if not things:
            filtered = self.search.text() or self.creator or (self.tab == "pets" and self.kind is not None)
            what = "pet" if self.tab == "pets" else "family"
            self.holder.addWidget(empty_state(
                self.hub, f"No {what} matches" if filtered else "Nothing here yet",
                "Try something else, or show everyone's again." if filtered else
                f"Be the first: share a {what} from your {'Pets' if what == 'pet' else 'Families'} page.",
                button("Show everyone's", "ghost", self.show_all) if filtered else
                button("Share yours", "ghost", self.share_yours if what == "pet" else
                       lambda: self.hub.go("families"))))
            return
        box = QWidget()
        if self.tab == "pets":
            lay = self.card_grid(things)
            box.setLayout(lay)
        else:
            lay = QVBoxLayout(box)
            for family in things:
                self.cards[family.id] = SharedFamilyRow(self, family)
                lay.addWidget(self.cards[family.id])
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.holder.addWidget(box)
        self.refresh()
        self.tick(self.frame_i)

    def add_family(self, family):
        by_id = {p.id: p for p in self.pets}
        here = self.installed()
        wanted = [by_id[i] for i in family.pets if i in by_id and i not in here]

        def lineup():
            now = self.installed()
            members = [now[i] for i in family.pets if i in now]
            taken = {f.name.lower() for f in self.hub.shop.families()}
            name = family.name if family.name.lower() not in taken else f"{family.name} ({family.by})"
            try:
                self.hub.shop.create_family(name, members)
            except FamilyError as e:
                tell(self.status, str(e), error=True)
        self.fetch(family.id, wanted, lineup)

    def refresh(self):
        super().refresh()
        rows = [c for c in self.cards.values() if isinstance(c, SharedFamilyRow)]
        here = self.installed() if rows else {}
        for row in rows:
            row.show_state(all(i in here for i in row.family.pets)
                           and any(f.name.startswith(row.family.name) for f in self.hub.shop.families()))

    def tick(self, i):
        super().tick(i)
        self.hero.set_walkers([w for p in self.pets[:3] if not (w := self.walk_frame(p, i, 56)).isNull()])
        by_id = {p.id: p for p in self.pets}
        for row in self.cards.values():
            if isinstance(row, SharedFamilyRow):
                row.strip.set_pixmaps([w for k in row.family.pets
                                       if k in by_id and not (w := self.walk_frame(by_id[k], i, 44)).isNull()])

    # yours
    def remove(self, thing):
        family = hasattr(thing, "pets")
        unshare = self.market.unshare_family if family else self.market.unshare_pet

        def done(_, error):
            if error:
                tell(self.status, error, error=True)
                self.rebuild()
                return
            for pet in self.hub.shop.names():
                found = self.hub.origin(pet)
                if found and found["id"] == thing.id:
                    set_origin(self.hub.catalogue.folder_of(pet), None)
            self.hub.refresh()
            self.load()
        self.jobs.run(lambda: unshare(thing.id), done)

    def open_profile(self):
        self.hub.go("settings")
        self.hub.page["settings"].show_section("market")


# ---------------------------------------------------------------- sharing
class ShareDialog(QDialog):
    """Puts a pet or a family on the marketplace: who it is shared as, who can see it (a pet), a yes that it is yours to
    share, and Share.
    A pet can be saved as a file instead, to give to someone."""

    def __init__(self, hub, what, members, send, shared_id=None, save=None, parent=None,
                 with_friends=False):
        """members: the pets to show. send(visibility): does the sharing, off the GUI thread;
        visibility is None to leave it as it is.
        shared_id: the pet's listing, when it is already on the marketplace.
        save(path): writes the pet to a file, off the GUI thread; None: there is no file to save (a family).
        with_friends: a pet not shared yet starts with Friends chosen."""
        super().__init__(parent or hub, objectName="hub")
        self.hub, self.what, self.members, self.send, self.shared_id = hub, what, members, send, shared_id
        self.save = save
        self.market = hub.market
        self.jobs = Jobs(hub)  # not of this window: closed while it sends, what is on its way still arrives
        self.sent = False
        self.setWindowTitle(f"Share {what}")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(12)
        lay.addWidget(plain(f"Share {what}", "heroTitle", wordWrap=True))
        lay.addWidget(label("Put it and its bio on the marketplace, or save it as a file to send to someone yourself." if save else
                            "It goes on the marketplace, with its pets' bios: anyone with Desktop Pets can add it to their screen.",
                            "rowSub", wordWrap=True))
        self.strip = Strip(480, 80)
        lay.addWidget(self.strip, 0, Qt.AlignHCenter)
        box = group()
        self.name = QLineEdit(self.market.name, placeholderText="Your name, e.g. Zoé")
        self.name.setMaxLength(30)
        self.name.setMinimumWidth(200)
        self.name.textChanged.connect(lambda _: self.check())
        add_row(box, setting("Shared as", "The name people see. No account needed.", self.name))
        self.agree = Switch()
        self.agree.toggled.connect(lambda _: self.check())
        add_row(box, setting("I made this", "Anyone who gets it may use it.", self.agree))
        self.who = None  # "everyone", "friends", or None: not known, left as it is
        self.friends, self.asking = Friends(), False
        self.with_friends = with_friends and not shared_id  # one already shared shows who sees it now
        if save:
            add_row(box, self.make_who())
        lay.addWidget(box)
        if save:
            lay.addWidget(self.picker)
        self.line = plain("", "rowSub", wordWrap=True)
        self.line.hide()
        lay.addWidget(self.line)
        foot = QHBoxLayout()
        self.stop_btn = button("Stop sharing", "danger", lambda: None)
        armed(self.stop_btn, "Take it off for everyone?", self.stop)
        self.stop_btn.setVisible(bool(shared_id))
        foot.addWidget(self.stop_btn)
        foot.addStretch()
        self.cancel_btn = button("Cancel", "ghost", self.reject)
        self.file_btn = button("Save as a file…", "ghost", self.choose_file)
        self.file_btn.setVisible(bool(save))
        self.share_btn = button("Update" if shared_id else "Share on the marketplace" if save else "Share", "primary",
                                self.share)
        self.share_btn.setDefault(True)
        foot.addWidget(self.cancel_btn)
        foot.addWidget(self.file_btn)
        foot.addWidget(self.share_btn)
        lay.addLayout(foot)
        self.i = 0
        self.timer = QTimer(self, interval=110)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.tick()
        if save:
            self.ask_friends()
        self.check()

    # who can see it
    def make_who(self):
        """The row to choose in; under it, the friends to pick from."""
        self.who_btn = {}
        both = QWidget()
        lay = QHBoxLayout(both)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        only_one = QButtonGroup(self)
        for key, text in (("everyone", "Everyone"), ("friends", "Friends")):
            b = self.who_btn[key] = button(text, "seg", lambda _=False, k=key: self.choose(k), QToolButton)
            b.setCheckable(True)
            only_one.addButton(b)
            lay.addWidget(b)
        self.who_row = setting("Who can see it", " ", both)
        self.who_sub = self.who_row.findChild(QLabel, "rowSub")
        self.who_sub.setTextFormat(Qt.PlainText)
        self.who_row.setEnabled(False)
        self.picker = group()
        self.picker.hide()
        self.all_friends = Switch(on=True)
        self.picks = {}  # friend id -> its chip
        return self.who_row

    def ask_friends(self):
        """Who they are, and who sees the pet now. Until that is known, nothing is sent: it could show it to the wrong people."""
        self.asking = True
        self.who_sub.setText("Checking…")
        self.friend_jobs = Jobs(self)
        self.friend_jobs.run(self.market.friends, self.friends_known)

    def friends_known(self, found, error):
        self.asking = False
        if self.with_friends and not found:  # asked for friends: never everyone instead
            self.asking = True
            self.who_sub.setText(error or "Friends aren't available yet. Try again later.")
        elif error:
            self.who_sub.setText("Couldn't check who your friends are. "
                                 + ("It stays as it is now." if self.shared_id else "Everyone will see it."))
        elif not found:  # a server from before friends
            self.who_row.hide()
        else:
            self.friends = found
            now = next((p.visibility for p in found.pets if p.creator == self.market.creator_id
                        and (p.id == self.shared_id or p.name == self.members[0])), None)
            self.was_private = now is not None
            now = now or ("friends" if self.with_friends else "everyone")
            self.fill_picker(now)
            self.who_row.setEnabled(True)
            self.choose("everyone" if now == "everyone" else "friends")
        self.check()

    def fill_picker(self, now):
        if not self.friends.friends:
            self.add_friend_btn = button("Add a friend", "ghost", self.add_friend)
            add_row(self.picker, setting("No friends yet", "Swap friend codes with someone first. It takes a minute.",
                                         self.add_friend_btn))
            return
        self.all_friends.setChecked(isinstance(now, str))
        self.all_friends.toggled.connect(lambda _: self.choose("friends"))
        add_row(self.picker, setting("All my friends", "Those you add later too. Turn it off to pick.", self.all_friends))
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setContentsMargins(16, 10, 16, 10)
        grid.setSpacing(6)
        for i, f in enumerate(self.friends.friends):
            chip = QToolButton(objectName="chip", checkable=True, checked=not isinstance(now, str) and f.id in now, toolTip="")
            chip.setText(literal("  " + chip.fontMetrics().elidedText(f.name, Qt.ElideRight, 110)))
            chip.setAccessibleName(f.name)
            chip.setCursor(Qt.PointingHandCursor)
            chip.toggled.connect(lambda _: self.check())
            grid.addWidget(chip, i // 3, i % 3, Qt.AlignLeft)
            self.picks[f.id] = chip
        grid.setColumnStretch(3, 1)
        self.chips = scrolling(inner)
        add_row(self.picker, self.chips)

    def choose(self, who):
        self.who = who
        self.who_btn[who].setChecked(True)
        self.who_sub.setText("Anyone with Desktop Pets can add it." if who == "everyone" else
                             "Nobody else can find it, except the marketplace's owner.")
        self.picker.setVisible(who == "friends")
        if self.picks:
            self.chips.setVisible(not self.all_friends.isChecked())
            self.chips.setFixedHeight(min(130, self.chips.widget().sizeHint().height()))
        if not self.sent:
            self.share_btn.setText("Update" if self.shared_id else "Share with friends" if who == "friends" else
                                   "Share on the marketplace")
        self.check()

    def visibility(self):
        """What to send; None when it isn't known, [] when nobody is picked."""
        if self.who != "friends" or (self.friends.friends and self.all_friends.isChecked()):
            return self.who
        if not self.friends.friends and self.was_private:  # the last friend is gone: it can still be updated
            return None
        return [i for i, chip in self.picks.items() if chip.isChecked()]

    def add_friend(self):
        self.reject()
        if self.hub.card:
            self.hub.card.done(0)
        self.hub.go("friends")

    def tick(self):
        self.i = (self.i + 1) % COLS
        pets = [self.hub.look(p, "walk", self.i, 72) for p in self.members]
        widths = [pm.width() / pm.devicePixelRatio() for pm in pets if not pm.isNull()]
        if widths:  # as wide as the pets in it (they overlap a little), so it sits centred
            self.strip.setFixedWidth(min(480, round(sum(widths[:-1]) * 0.7 + widths[-1]) + 24))
        self.strip.set_pixmaps(pets)

    def check(self):
        ready = not self.jobs.busy and bool(self.name.text().strip()) and self.agree.isChecked()
        self.share_btn.setEnabled(self.sent or (ready and not self.asking and self.visibility() != []))
        self.file_btn.setEnabled(ready)
        QTimer.singleShot(0, self, self.fit)  # once what just changed is laid out

    def fit(self):
        """As tall as its content: adjustSize() squeezes texts that wrap."""
        lay = self.layout()
        lay.invalidate()
        lay.activate()
        self.resize(self.width(), lay.heightForWidth(self.width()))

    def choose_file(self):
        ask = QFileDialog(self, f"Save {self.what} as a file", str(Path.home()), f"Desktop Pets files (*{SUFFIX})")
        ask.setAcceptMode(QFileDialog.AcceptSave)
        ask.setDefaultSuffix(SUFFIX[1:])
        ask.selectFile(self.members[0] + SUFFIX)
        if ask.exec():
            self.save_to(ask.selectedFiles()[0])

    def save_to(self, path):
        self.market.set_name(self.name.text())
        self.market.key()  # made here, on the GUI thread
        tell(self.line, "Saving…")

        def done(_, error):
            if not isValid(self):  # closed meanwhile
                return
            tell(self.line, error or f"Saved as {Path(path).name}. Send it as a document; they open it from Add a pet.",
                 error=bool(error))
            if not error:
                self.cancel_btn.setText("Close")
            self.check()
        self.jobs.run(lambda: self.save(path), done)
        self.check()

    def share(self):
        if self.sent:
            self.accept()
            return
        self.market.set_name(self.name.text())
        self.market.key()  # made here, on the GUI thread, before the upload reads it
        tell(self.line, "Sending…")
        self.cancel_btn.setText("Close")  # too late to cancel
        who = self.visibility()
        self.jobs.run(lambda: self.send(who), self.shared)
        self.check()

    def shared(self, _, error):
        if not error:
            self.hub.page["market"].age.invalidate()  # the page fetches the shelf again
            self.hub.refresh()
        if not isValid(self):  # closed meanwhile
            return
        if error:
            tell(self.line, error, error=True)
            self.cancel_btn.setText("Cancel")
        else:
            self.sent = True
            tell(self.line, f"Shared: your friends can see {self.what} now." if self.who == "friends" else
                 f"Shared: everyone can find {self.what} now.")
            if self.who:
                self.who_row.setEnabled(False)
                self.picker.setEnabled(False)
            self.share_btn.setText("Done")
            self.cancel_btn.hide()
            self.file_btn.hide()
            self.stop_btn.hide()
        self.check()

    def stop(self):
        def done(_, error):
            if error:
                if isValid(self):  # not closed meanwhile
                    tell(self.line, error, error=True)
                    self.stop_btn.setEnabled(True)
                return
            for pet in self.members:
                set_origin(self.hub.catalogue.folder_of(pet), None)
            self.hub.page["market"].age.invalidate()
            self.hub.refresh()
            if isValid(self):
                self.accept()
        self.jobs.run(lambda: self.market.unshare_pet(self.shared_id), done)


def share_pet_dialog(hub, pet, parent=None, with_friends=False):
    folder, species = hub.catalogue.folder_of(pet), hub.shop.species_of(pet)
    found = origin(folder)
    return ShareDialog(hub, title_of(pet), [pet], lambda who: hub.market.share_pet(folder, pet, species, who),
                       shared_id=found["id"] if found and found["creator"] == hub.market.creator_id else None,
                       save=lambda path: save_pet_file(hub.market, folder, pet, species, path), parent=parent,
                       with_friends=with_friends)


def share_family_dialog(hub, name):
    pets = list(hub.shop.family(name).pets)
    members = [(hub.catalogue.folder_of(p), p, hub.shop.species_of(p)) for p in pets]
    return ShareDialog(hub, name, pets, lambda _: hub.market.share_family(name, members))


# ---------------------------------------------------------------- Settings → Marketplace
def profile_settings(hub, lay):
    """Your name on the marketplace, and the key that makes your shared pets yours."""
    market = hub.market
    box = settings_group(lay, "Your profile", "There is no account. A key kept on this computer proves that what "
                                              "you shared is yours.")
    name = QLineEdit(market.name, placeholderText="e.g. Zoé")
    name.setMaxLength(30)
    name.setMinimumWidth(200)
    name.editingFinished.connect(lambda: market.set_name(name.text()))
    add_row(box, setting("Your name", "Shown on your pets the next time you share or update one.", name))
    done = plain("", "rowSub", wordWrap=True)
    done.hide()

    def copy():
        QGuiApplication.clipboard().setText(market.key())
        tell(done, "Key copied. Keep it somewhere safe, and don't post it: whoever has it can change your pets.")

    paste = QLineEdit(placeholderText="Paste the key")
    paste.setEchoMode(QLineEdit.Password)
    paste.setMinimumWidth(200)

    def use():
        if market.set_key(paste.text()):
            paste.clear()
            other.hide()
            tell(done, "Done: this computer now shares as that profile.")
            hub.page["market"].age.invalidate()  # which pets are yours changed
            hub.page["friends"].load()  # and so did your friends: from now on, the app looks for their news
            hub.refresh()
        else:
            tell(done, "That isn't a key: it is 64 letters and digits.", error=True)

    add_row(box, setting("Your key", "Copy it to keep your profile on a new computer.",
                         button("Copy", "ghost", copy), button("Use another…", "ghost", lambda: other.show())))
    other = group()
    add_row(other, setting("Use a saved key", "It replaces the one on this computer.", paste,
                           button("Use it", "ghost", use)))
    other.hide()
    lay.addWidget(other)
    lay.addWidget(done)
    return name
