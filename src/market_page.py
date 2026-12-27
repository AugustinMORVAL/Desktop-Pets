"""The marketplace in the Desktop Pets window: the page to browse and add, the window to share a pet or a family,
and the profile rows in Settings. A Qt face on market.py, built from hub.py's pieces.

Every name shown here may have been typed by a stranger: labels showing one are plain text."""
import sys
import threading
import traceback

from PySide6.QtCore import QElapsedTimer, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QSizePolicy,
                               QToolButton, QVBoxLayout, QWidget)

from catalogue import BadSheet, CatalogueError, say, title_of
from extract_frames import COLS
from hub import (Hero, Strip, Switch, add_row, button, empty_state, group, label, page_body, paw_pixmap, pets_line,
                 repolish, scrolling, setting, settings_group)
from market import MarketError, local_name, origin, set_origin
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


def plain(text, name, **kw):
    """A label that never reads its text as rich text."""
    w = label("", name, **kw)
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    return w


def literal(text):
    """A button's text shown as typed: no & shortcut."""
    return text.replace("&", "&&")


def tell(line, text, error=False):
    """A status line under a form or a page."""
    line.setProperty("error", error)
    repolish(line)
    line.setText(text)
    line.setVisible(bool(text))


def armed(b, question, then):
    """A button that asks first: the first click shows `question`, a second one within 4 s runs then()."""
    text = b.text()
    calm = QTimer(b, singleShot=True, interval=4000)
    calm.timeout.connect(lambda: b.setText(text))

    def click():
        if b.text() != question:
            b.setText(question)
            calm.start()
            return
        calm.stop()
        b.setEnabled(False)
        then()
    b.clicked.connect(click)


# ---------------------------------------------------------------- the page
class Walker(QWidget):
    """A shared pet's preview (six walk frames side by side) walking on a ground line; a paw until it arrives."""

    def __init__(self):
        super().__init__()
        self.strip, self.i = QPixmap(), 0
        self.setFixedHeight(88)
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
        if self.strip.isNull():
            paw = paw_pixmap(20)
            qp.drawPixmap(QPointF(r.center().x() - 10, r.center().y() - 10), paw)
            return
        fw, fh = self.strip.width() / COLS, self.strip.height()
        k = min((r.height() - 16) / fh, (r.width() - 12) / fw)
        qp.drawPixmap(QRectF(r.center().x() - fw * k / 2, ground - fh * k, fw * k, fh * k), self.strip,
                      QRectF((self.i % COLS) * fw, 0, fw, fh))


class SharedCard(QFrame):
    """One shared pet: walking, its name, who made it, and a button to add it (or remove it, when it is yours)."""

    def __init__(self, page, pet):
        super().__init__(objectName="group")
        self.page, self.pet = page, pet
        self.setMinimumWidth(160)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(4)
        self.walker = Walker()
        lay.addWidget(self.walker)
        lay.addWidget(plain(title_of(pet.name), "rowTitle"))
        by = button(literal(f"by {pet.by}"), "link", lambda: page.see_creator(pet.creator, pet.by))
        by.setToolTip("See everything this creator shares")
        lay.addWidget(by, 0, Qt.AlignLeft)
        foot = QHBoxLayout()
        mine = pet.creator == page.market.creator_id
        foot.addWidget(label(("Yours · " if mine else "") + f"↓ {pet.downloads}", "rowSub"), 1)
        if mine:
            self.action = button("Remove", "danger", lambda: None)
            armed(self.action, "Sure?", lambda: page.remove(pet))
            self.action.setToolTip("Take it off the marketplace; your own copy stays")
        else:
            self.action = button("Add", "primary", lambda: page.add(pet))
        self.mine = mine
        foot.addWidget(self.action)
        lay.addLayout(foot)

    def show_state(self, added):
        if self.mine:
            return
        busy = self.pet.id in self.page.adding
        self.action.setText("Adding…" if busy else "✓ Added" if added else "Add")
        self.action.setEnabled(not busy and not added)
        self.action.setObjectName("ghost" if added else "primary")
        repolish(self.action)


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
        if self.mine:
            return
        busy = self.family.id in self.page.adding
        self.action.setText("Adding…" if busy else "✓ Added" if added else "Add family")
        self.action.setEnabled(not busy and not added)
        self.action.setObjectName("ghost" if added else "primary")
        repolish(self.action)


class MarketPage(QWidget):
    """What people share: pets as cards, families as rows; search, or look at one creator."""

    STALE = 300_000  # ms: older than this, opening the page fetches it again
    CARD_W = 180

    def __init__(self, hub):
        super().__init__()
        self.hub, self.market = hub, hub.market
        self.pets, self.families = [], []
        self.previews, self.pixmaps = {}, {}  # (pet id, version) -> the preview's bytes, then its pixmap
        self.cards = {}  # listing id -> card or row shown
        self.creator = None  # (id, name) while looking at one creator's things
        self.tab = "pets"
        self.adding = set()  # listing ids being downloaded
        self.loading = False
        self.age = QElapsedTimer()
        self.jobs = Jobs(self)
        self.frame_i = 0
        self.columns = 0

        body, lay = page_body()
        self.hero = Hero("Marketplace", "Pets and families people share. Add one and it comes out on your screen.")
        self.hero.add_action(button("Share yours", "primary", self.share_yours))
        self.hero.add_action(button("Refresh", "ghost", self.load))
        self.hero.finish_actions()
        lay.addWidget(self.hero)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit(placeholderText="Search a pet or a creator", clearButtonEnabled=True)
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
        lay.addWidget(self.creator_btn, 0, Qt.AlignLeft)
        self.status = plain("", "rowSub", wordWrap=True)
        self.status.hide()
        lay.addWidget(self.status)
        self.holder = QVBoxLayout()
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
        self.age.start()
        tell(self.status, "")
        self.rebuild()
        missing = [p for p in self.pets if (p.id, p.version) not in self.previews]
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

    # what is shown
    def show_tab(self, tab):
        self.tab = tab
        for b in self.tabs.buttons():
            b.setChecked(b.text().lower() == tab)
        self.rebuild()

    def see_creator(self, creator, name):
        self.creator = (creator, name) if creator else None
        if creator:
            self.creator_btn.setText(literal(f"By {name}   ✕"))
            self.search.clear()
        self.creator_btn.setVisible(bool(creator))
        self.rebuild()

    def show_all(self):
        self.search.clear()
        self.see_creator(None, None)

    def share_yours(self):
        """To the Pets page, where Share is; to Add a pet while there is nothing of yours to share."""
        market, folder = self.market, self.hub.catalogue.folder_of
        mine = any(found["creator"] == market.creator_id if (found := self.hub.origin(p)) else
                   not market.comes_with_app(folder(p)) for p in self.hub.shop.names())
        self.hub.go("pets" if mine else "add")

    def matches(self, *texts):
        words = self.search.text().lower().split()
        return all(any(w in t.lower() for t in texts) for w in words)

    def shown(self):
        by_creator = lambda x: not self.creator or x.creator == self.creator[0]  # noqa: E731
        if self.tab == "pets":
            return [p for p in self.pets if by_creator(p) and self.matches(title_of(p.name), p.by, title_of(p.species))]
        return [f for f in self.families if by_creator(f) and self.matches(f.name, f.by)]

    def rebuild(self):
        while self.holder.count():
            w = self.holder.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.cards = {}
        if not (self.age.isValid() or self.pets):
            return
        things = self.shown()
        if not things:
            filtered = self.search.text() or self.creator
            what = "pet" if self.tab == "pets" else "family"
            self.holder.addWidget(empty_state(
                self.hub, f"No {what} matches" if filtered else "Nothing here yet",
                "Try another word, or show everyone's again." if filtered else
                f"Be the first: share a {what} from your {'Pets' if what == 'pet' else 'Families'} page.",
                button("Show everyone's", "ghost", self.show_all) if filtered else
                button("Share yours", "ghost", self.share_yours if what == "pet" else
                       lambda: self.hub.go("families"))))
            return
        box = QWidget()
        if self.tab == "pets":
            lay = QGridLayout(box)
            self.columns = self.fitting_columns()
            for i, pet in enumerate(things):
                self.cards[pet.id] = SharedCard(self, pet)
                lay.addWidget(self.cards[pet.id], i // self.columns, i % self.columns)
            for c in range(self.columns):
                lay.setColumnStretch(c, 1)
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

    def fitting_columns(self):
        return max(2, (self.width() - 48) // self.CARD_W)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.tab == "pets" and self.cards and self.fitting_columns() != self.columns:
            self.rebuild()

    def installed(self):
        """listing id -> the pet it became here."""
        return {found["id"]: pet for pet in self.hub.shop.names() if (found := self.hub.origin(pet))}

    def refresh(self):
        if not self.cards:
            return
        here = self.installed()
        for listing, card in self.cards.items():
            if isinstance(card, SharedCard):
                card.show_state(listing in here)
            else:
                card.show_state(all(i in here for i in card.family.pets)
                                and any(f.name.startswith(card.family.name) for f in self.hub.shop.families()))

    def tick(self, i):
        self.frame_i = i
        self.hero.set_walkers([w for p in self.pets[:3] if not (w := self.walk_frame(p, i, 56)).isNull()])
        by_id = {p.id: p for p in self.pets}
        for card in self.cards.values():
            if isinstance(card, SharedCard):
                card.walker.show_frame(self.pixmap(card.pet), i)
            else:
                card.strip.set_pixmaps([w for k in card.family.pets
                                        if k in by_id and not (w := self.walk_frame(by_id[k], i, 44)).isNull()])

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

    def fetch(self, listing, pets, then):
        """Downloads and cuts pets off the GUI thread, adopts them on it, then runs then()."""
        if listing in self.adding:
            return
        self.adding.add(listing)
        tell(self.status, "")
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
            else:
                then()
            self.refresh()
        self.refresh()
        self.jobs.run(work, done)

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
    """Puts a pet or a family on the marketplace: who it is shared as, a yes that it is yours to share, and Share."""

    def __init__(self, hub, what, members, send, shared_id=None):
        """members: the pets to show. send(): does the sharing, off the GUI thread.
        shared_id: the pet's listing, when it is already on the marketplace."""
        super().__init__(hub, objectName="hub")
        self.hub, self.what, self.members, self.send, self.shared_id = hub, what, members, send, shared_id
        self.market = hub.market
        self.jobs = Jobs(self)
        self.sent = False
        self.setWindowTitle(f"Share {what}")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(12)
        lay.addWidget(plain(f"Share {what}", "heroTitle", wordWrap=True))
        lay.addWidget(label("It goes on the marketplace: anyone with Desktop Pets can add it to their screen.",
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
        add_row(box, setting("I made this", "Anyone may download it and use it.", self.agree))
        lay.addWidget(box)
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
        self.share_btn = button("Update" if shared_id else "Share", "primary", self.share)
        self.share_btn.setDefault(True)
        foot.addWidget(self.cancel_btn)
        foot.addWidget(self.share_btn)
        lay.addLayout(foot)
        self.i = 0
        self.timer = QTimer(self, interval=110)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.tick()
        self.check()

    def tick(self):
        self.i = (self.i + 1) % COLS
        pets = [self.hub.look(p, "walk", self.i, 72) for p in self.members]
        widths = [pm.width() / pm.devicePixelRatio() for pm in pets if not pm.isNull()]
        if widths:  # as wide as the pets in it (they overlap a little), so it sits centred
            self.strip.setFixedWidth(min(480, round(sum(widths[:-1]) * 0.7 + widths[-1]) + 24))
        self.strip.set_pixmaps(pets)

    def check(self):
        self.share_btn.setEnabled(self.sent or (not self.jobs.busy and bool(self.name.text().strip())
                                                and self.agree.isChecked()))

    def share(self):
        if self.sent:
            self.accept()
            return
        self.market.set_name(self.name.text())
        self.market.key()  # made here, on the GUI thread, before the upload reads it
        tell(self.line, "Sending…")
        self.jobs.run(self.send, self.shared)
        self.check()

    def shared(self, _, error):
        if error:
            tell(self.line, error, error=True)
        else:
            self.sent = True
            tell(self.line, f"Shared: everyone can find {self.what} now.")
            self.share_btn.setText("Done")
            self.cancel_btn.hide()
            self.stop_btn.hide()
            self.hub.page["market"].age.invalidate()  # the page fetches the shelf again
            self.hub.refresh()
        self.check()

    def stop(self):
        def done(_, error):
            if error:
                tell(self.line, error, error=True)
                self.stop_btn.setEnabled(True)
                return
            for pet in self.members:
                set_origin(self.hub.catalogue.folder_of(pet), None)
            self.hub.page["market"].age.invalidate()
            self.hub.refresh()
            self.accept()
        self.jobs.run(lambda: self.market.unshare_pet(self.shared_id), done)


def share_pet_dialog(hub, pet):
    folder, species = hub.catalogue.folder_of(pet), hub.shop.species_of(pet)
    found = origin(folder)
    return ShareDialog(hub, title_of(pet), [pet], lambda: hub.market.share_pet(folder, pet, species),
                       shared_id=found["id"] if found and found["creator"] == hub.market.creator_id else None)


def share_family_dialog(hub, name):
    pets = list(hub.shop.family(name).pets)
    members = [(hub.catalogue.folder_of(p), p, hub.shop.species_of(p)) for p in pets]
    return ShareDialog(hub, name, pets, lambda: hub.market.share_family(name, members))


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
