"""For the tests of the marketplace and of friends: the real server on this computer (market_server.js), other people who
use it with the app's own market.py, and what someone does on those pages."""
import io
import shutil
import subprocess
import threading
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


class Prefs(dict):
    def value(self, key, default=None):
        return self.get(key, default)

    def setValue(self, key, value):
        self[key] = value


class Line:
    """The way to the server. .down: what to do instead of asking it (raise, or give bytes); .hold: closed, answers wait.
    .asked: what was asked, as "GET /catalog"."""

    def __init__(self):
        self.down, self.asked, self.hold = None, [], threading.Event()
        self.hold.set()

    def __call__(self, request, timeout):
        from updater import urlopen
        self.asked.append(f"{request.get_method()} /{request.full_url.split('/', 3)[3]}")
        self.hold.wait(30)
        if self.down:
            return io.BytesIO(self.down(request))
        return urlopen(request, timeout)


def offline(request):
    raise urllib.error.URLError("no network")


def answers(status, body):
    """A server that answers this to everything."""
    def answer(request):
        if status != 200:
            raise urllib.error.HTTPError(request.full_url, status, "", {}, io.BytesIO(body))
        return body
    return answer


def put(field, words):
    """Pastes words into a field, or picks them from the emoji keyboard: QTest can only press ASCII keys."""
    field.setFocus()
    field.insert(words)


def draw(folder, like, shade):
    """A pet nobody has: a bundled one with one pixel changed."""
    from PIL import Image
    folder.mkdir(parents=True)
    with Image.open(next((ROOT / "assets" / "pets").glob(f"*/{like}/sheet.*"))) as im:
        im = im.convert("RGBA")
    im.putpixel((0, 0), (shade, 1, 1, 1))
    im.save(folder / "sheet.webp", "WEBP", lossless=True)
    for conf in (ROOT / "assets" / "pets").glob(f"*/{like}/pet.json"):
        shutil.copy(conf, folder)
    return folder


class Person:
    """Someone else, on their own computer: market.py with their own settings and pets."""

    def __init__(self, street, name):
        from market import Market
        self.street, self.home = street, street.user.work / f"computer{len(street.people)}"
        self.market = Market(Prefs({"market/name": name}), url=street.url)
        self.market.key()

    def pet(self, name, species=None, bio=None, like="biscuit"):
        import pet_bio
        folder = self.home / (species or name) / name
        if not folder.exists():
            draw(folder, like, sum(map(ord, name)) % 250)
        if bio:
            pet_bio.write(folder, bio)
        return folder, name, species or name

    def share(self, name, species=None, visibility=None, **kw):
        """Shares one of theirs; its listing's id."""
        from market import origin
        folder, name, species = self.pet(name, species, **kw)
        self.market.share_pet(folder, name, species, visibility)
        return origin(folder)["id"]

    def share_family(self, name, *pets):
        self.market.share_family(name, [self.pet(p) for p in pets])

    def sees(self):
        """The names on their Marketplace page."""
        return sorted(p.name for p in self.market.shelf()[0])

    def gets(self):
        """The names of the private pets their friends let them see."""
        return sorted(p.name for p in self.market.friends().pets if p.creator != self.market.creator_id)

    def code(self):
        self.market.new_code()
        return self.market.friends().code


class Street:
    """The server, and everyone on it. .line is the user's own way to it."""

    def __init__(self, user, url):
        self.user, self.url, self.people, self.line = user, url, [], Line()
        self.connect()

    def connect(self):
        """After reopen() too."""
        market = self.user.hub.market
        market.url, market.opener = self.url, self.line

    def person(self, name):
        self.people.append(Person(self, name))
        return self.people[-1]

    # what the user does
    def reopen(self):
        self.user.reopen()
        self.connect()

    def own_pet(self, name, species=None, like="kuma"):
        """A pet the user made, in their shop and out."""
        hub = self.user.hub
        sheet = draw(self.user.work / "drawings" / name, like, sum(map(ord, name)) % 250) / "sheet.webp"
        entry = hub.catalogue.adopt(hub.catalogue.unpack(sheet), name, species)
        hub.shop.add(entry.name, entry.species)
        self.user.wait()

    def page(self, key="market"):
        """The Marketplace or Friends page, once it shows what the server says now."""
        self.user.window("home")  # the Friends page asks when it is opened
        page = self.user.window(key)
        if key == "market":
            page.load()
        self.settled(page)
        return page

    def settled(self, page):
        self.user.until(lambda: not page.jobs.busy, "the page's work", 40)  # cutting a pet's frames takes a while
        self.user.wait()

    def titles(self, page):
        """The names on the cards, in order."""
        from PySide6.QtWidgets import QLabel
        return [c.findChild(QLabel, "rowTitle").text() for c in page.cards.values() if c.isVisible()]

    def open_card(self, pet):
        """A click on a pet of theirs, on the Pets page."""
        self.user.click(self.user.window("pets").rows[pet])
        return self.user.hub.card

    def share_window(self, pet):
        """Share, on the card of a pet of theirs."""
        card = self.open_card(pet)
        self.user.click(card.share_btn)
        dialog = self.user.hub.dialog
        self.user.until(lambda: not dialog.friend_jobs.busy, "who their friends are")
        self.user.wait()
        return dialog

    def fill(self, dialog, name="Tom"):
        dialog.name.clear()
        put(dialog.name, name)
        self.user.click(dialog.agree)

    def send(self, dialog):
        """The Share button. What the window says then."""
        self.user.click(dialog.share_btn)
        self.user.until(lambda: not dialog.jobs.busy, "the upload")
        self.user.wait()
        return dialog.line.text()

    def share(self, pet, name="Tom"):
        """All of it: from the pet's card to Done."""
        dialog = self.share_window(pet)
        self.fill(dialog, name)
        said = self.send(dialog)
        assert "Shared" in said, said
        self.user.click(dialog, "Done")
        self.user.hub.card.reject()


@pytest.fixture
def street(user):
    if user is None:
        yield None  # the test runs elsewhere (conftest.py)
        return
    node = shutil.which("node")
    assert node, "these tests run the marketplace's server: they need Node 24 or later"
    server = subprocess.Popen([node, str(Path(__file__).with_name("market_server.js"))], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, encoding="utf-8")
    url = server.stdout.readline().strip()
    assert url.startswith("http"), "the marketplace's server didn't start: it needs Node 24 or later (node:sqlite)"
    here = Street(user, url)
    yield here
    here.line.hold.set()
    server.stdin.close()
    server.wait(10)
