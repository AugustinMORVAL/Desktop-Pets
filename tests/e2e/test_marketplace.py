"""The Marketplace page, sharing a pet or a family, and your profile. Zoé is someone else, on another computer."""
import http.client

import pytest
from neighbours import answers, offline, put, street  # noqa: F401  (a fixture)


def pick(user, box, words):
    box.setCurrentIndex(next(i for i in range(box.count()) if words in box.itemText(i)))
    user.wait()


def press(widget, key):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.keyClick(widget, getattr(Qt, f"Key_{key}"))


# looking around
def test_someone_browses_what_zoe_shares(user, street):
    """The newest comes first, each with its maker, and its preview arrives."""
    zoe = street.person("Zoé")
    zoe.share("smokey", "cat")
    zoe.share("fig")
    page = street.page()
    assert street.titles(page) == ["Fig", "Smokey"]
    assert "by Zoé" in user.reads(page)
    user.until(lambda: all(not c.walker.strip.isNull() for c in page.cards.values()), "the previews")


def test_an_empty_marketplace_says_to_be_the_first(user, street):
    page = street.page()
    assert "Nothing here yet" in user.reads(page)
    user.click(page.hero, "Share yours")
    assert user.hub.page["add"].isVisible()  # nothing of yours to share yet


def test_one_species_then_the_most_downloaded(user, street):
    zoe = street.person("Zoé")
    for pet, species in (("smokey", "cat"), ("fig", "cat"), ("dot", None)):
        zoe.share(pet, species)
    smokey = next(p for p in zoe.market.shelf()[0] if p.name == "smokey")
    zoe.market.request("GET", f"/sheet/{smokey.id}/{smokey.version}")
    page = street.page()
    pick(user, page.kind_box, "Cat (2)")
    assert street.titles(page) == ["Fig", "Smokey"]
    pick(user, page.sort_box, "Most downloaded")
    assert street.titles(page) == ["Smokey", "Fig"]
    pick(user, page.kind_box, "No species (1)")
    assert street.titles(page) == ["Dot"]


def test_a_search_by_pet_or_creator_and_back(user, street):
    street.person("Zoé").share("smokey")
    street.person("Eva").share("fig")
    page = street.page()
    user.type(page.search, "SMO")
    assert street.titles(page) == ["Smokey"]
    page.search.clear()
    user.type(page.search, "eva")
    assert street.titles(page) == ["Fig"]
    page.search.clear()
    put(page.search, "<b>é🐾</b>" * 20)
    user.wait()
    assert street.titles(page) == [] and "No pet matches" in user.reads(page)
    user.click(page, "Show everyone's")
    assert street.titles(page) == ["Fig", "Smokey"] and page.search.text() == ""


def test_everything_one_creator_shares(user, street):
    zoe = street.person("Zoé")
    zoe.share("smokey", "cat")
    zoe.share_family("Crew", "dot")
    street.person("Zoé").share("fig")  # someone else with the same name
    page = street.page()
    user.click(page.cards[next(p.id for p in page.pets if p.name == "smokey")], "by Zoé")
    assert street.titles(page) == ["Dot", "Smokey"]
    user.click(page, "Families")
    assert street.titles(page) == ["Crew"]
    user.click(page, "By Zoé")
    user.click(page, "Pets")
    assert street.titles(page) == ["Fig", "Dot", "Smokey"]


def test_a_card_tells_all_about_a_pet_before_adding_it(user, street):
    """Its bio, what it does and the maker's other pets. Looking isn't a download."""
    zoe = street.person("Zoé")
    zoe.share("fig")
    smokey = zoe.share("smokey", "cat", bio={"text": "Steals <b>socks</b>", "likes": "🧦"})
    page = street.page()
    press(page.cards[smokey], "Return")  # the keyboard opens it too
    card = page.details
    said = user.reads(card)
    assert "Smokey" in said and "Cat" in said and "Steals <b>socks</b>" in said and "not downloaded yet" in said
    user.click(card.show_.actions["sleep"])
    user.until(lambda: not page.jobs.busy and card.show_.anim == "sleep", "what it does")
    assert zoe.market.shelf()[0][0].downloads == 0
    user.click(card.neighbours[0])
    user.until(lambda: "Fig" in card.windowTitle(), "the other pet's card")
    press(card, "Escape")
    assert page.details is None


def test_report_says_it_is_public_before_opening_the_browser(user, street, monkeypatch):
    import market_page
    opened = []
    monkeypatch.setattr(market_page.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    pet = street.person("Zoé").share("smokey")
    page = street.page()
    user.click(page.cards[pet])
    user.click(page.details, "Report")
    assert not opened and "A report is public" in user.reads(page.details)
    user.click(page.details, "Write it on GitHub")
    assert len(opened) == 1 and "/issues/new?" in opened[0] and pet in opened[0]


# adding
def test_add_brings_the_pet_out_and_it_stays(user, street):
    """Clicked twice, it comes once. It is still there after a restart, and says who made it."""
    zoe = street.person("Zoé")
    pet = zoe.share("smokey", "cat", bio={"text": "Steals socks"})
    page = street.page()
    street.line.hold.clear()
    add = page.cards[pet].action
    user.click(add)
    assert add.text() == "Adding…" and not add.isEnabled()
    page.add(page.cards[pet].pet)
    street.line.hold.set()
    street.settled(page)
    assert page.cards[pet].action.text() == "✓ Added"
    assert user.shop.is_out("smokey") and user.shop.species_of("smokey") == "cat"
    assert zoe.market.shelf()[0][0].downloads == 1
    street.reopen()
    assert user.shop.is_out("smokey")
    card = street.open_card("smokey")
    assert "by Zoé" in user.reads(card) and "Steals socks" in user.reads(card) and not card.share_btn.isVisible()


def test_a_name_already_used_gets_its_creators_too(user, street):
    pet = street.person("Zoé").share("biscuit", "dog")
    page = street.page()
    user.click(page.cards[pet].action)
    street.settled(page)
    assert {"biscuit", "biscuit_zoe"} <= set(user.shop.names())
    assert "Biscuit Zoe" in user.reads(user.window("pets"))


def test_add_family_brings_the_whole_lineup(user, street):
    street.person("Zoé").share_family("Crew", "smokey", "fig")
    user.shop.create_family("crew", ["honey"])  # they have one of that name
    page = street.page()
    user.click(page, "Families")
    user.click(page, "Add family")
    street.settled(page)
    assert {"smokey", "fig"} <= set(user.shop.out())
    assert set(user.shop.family("Crew (Zoé)").pets) == {"smokey", "fig"} and user.shop.family("crew").pets == ("honey",)
    assert "✓ Added" in user.reads(page)


def test_a_pet_taken_down_meanwhile_says_so(user, street):
    zoe = street.person("Zoé")
    pet = zoe.share("smokey")
    page = street.page()
    zoe.market.unshare_pet(pet)
    user.click(page.cards[pet].action)
    street.settled(page)
    assert "no longer shared" in user.reads(page) and "smokey" not in user.shop.names()


def test_quitting_while_a_pet_downloads_leaves_nothing_half_done(user, street):
    pet = street.person("Zoé").share("smokey")
    page = street.page()
    street.line.hold.clear()
    user.click(page.cards[pet].action)
    user.reopen()
    street.line.hold.set()
    street.connect()
    assert "smokey" not in user.shop.names()
    page = street.page()
    user.click(page.cards[pet].action)
    street.settled(page)
    assert user.shop.is_out("smokey")


# sharing
def test_sharing_a_pet_with_everyone(user, street):
    """It needs a name and a yes, then Zoé finds it at once."""
    zoe = street.person("Zoé")
    street.own_pet("mochi", "cat")
    dialog = street.share_window("mochi")
    assert not dialog.share_btn.isEnabled()
    user.type(dialog.name, "   ")
    user.click(dialog.agree)
    assert not dialog.share_btn.isEnabled()
    user.type(dialog.name, "Tom")
    assert "everyone can find Mochi now" in street.send(dialog)
    user.click(dialog, "Done")
    assert user.hub.card.share_btn.text() == "Shared"
    user.hub.card.reject()
    assert "on the marketplace" in user.window("pets").rows["mochi"].sub.text()
    found = zoe.market.shelf()[0][0]
    assert (found.name, found.species, found.by) == ("mochi", "cat", "Tom")
    page = street.page()
    assert street.titles(page) == ["Mochi"] and "Yours" in user.reads(page)


def test_an_update_sends_the_new_bio_and_the_new_name(user, street):
    zoe = street.person("Zoé")
    street.own_pet("mochi")
    street.share("mochi")
    card = street.open_card("mochi")
    user.click(card, "Edit")
    put(card.edits["text"], "Naps on <keyboards> 👩‍🚀")
    card.name.clear()
    user.type(card.name, "Mochi Two", enter=True)
    card.reject()
    dialog = street.share_window("mochi_two")
    assert dialog.share_btn.text() == "Update" and dialog.name.text() == "Tom"
    user.click(dialog.agree)
    assert "Shared" in street.send(dialog)
    pets = zoe.market.shelf()[0]
    assert [(p.name, p.bio["text"]) for p in pets] == [("mochi_two", "Naps on <keyboards> 👩‍🚀")]


def test_stop_sharing_asks_first_and_keeps_the_pet(user, street):
    zoe = street.person("Zoé")
    street.own_pet("mochi")
    street.share("mochi")
    dialog = street.share_window("mochi")
    user.click(dialog.stop_btn)
    assert zoe.sees() == ["mochi"] and "Take it off" in dialog.stop_btn.text()
    user.click(dialog.stop_btn)
    user.until(lambda: user.hub.card.share_btn.text() == "Share", "the pet to be theirs only again")
    assert zoe.sees() == [] and "mochi" in user.shop.names()


def test_remove_on_its_card_takes_it_down_too(user, street):
    zoe = street.person("Zoé")
    street.own_pet("mochi")
    street.share("mochi")
    page = street.page()
    user.click(page, "Remove")
    user.click(page, "Sure?")
    street.settled(page)
    assert zoe.sees() == [] and "Nothing here yet" in user.reads(page)
    assert "on the marketplace" not in user.window("pets").rows["mochi"].sub.text()


@pytest.mark.parametrize("where", ["the share window", "the marketplace"])
def test_a_pet_already_taken_down_elsewhere_can_be_let_go(user, street, where):
    """Removed by the owner or from another computer: Stop sharing and Remove still end it here."""
    from market import origin
    street.own_pet("mochi")
    street.share("mochi")
    page = street.page()
    user.hub.market.unshare_pet(origin(user.hub.catalogue.folder_of("mochi"))["id"])
    if where == "the share window":
        dialog = street.share_window("mochi")
        user.click(dialog.stop_btn)
        user.click(dialog.stop_btn)
        user.until(lambda: user.hub.card.share_btn.text() == "Share", "the pet to be theirs only again")
        user.hub.card.reject()
    else:
        user.click(page, "Remove")
        user.click(page, "Sure?")
        street.settled(page)
        assert "Nothing here yet" in user.reads(page)
    assert "on the marketplace" not in user.window("pets").rows["mochi"].sub.text()


def test_the_apps_own_pets_cant_be_shared_alone_or_in_a_family(user, street):
    zoe = street.person("Zoé")
    assert not street.open_card("honey").share_btn.isVisible()
    user.hub.card.reject()
    street.own_pet("mochi")
    user.shop.create_family("Mixed", ["mochi", "honey"])
    user.window("families")
    user.click(user.hub.page["families"].boxes["Mixed"].share_btn)
    street.fill(user.hub.dialog)
    assert "Honey came with the app" in street.send(user.hub.dialog)
    assert zoe.sees() == []


def test_sharing_a_family_shares_its_pets(user, street):
    zoe = street.person("Zoé")
    street.own_pet("mochi")
    street.own_pet("taro")
    user.shop.create_family("Rice & <b>co</b>", ["mochi", "taro"])
    user.window("families")
    user.click(user.hub.page["families"].boxes["Rice & <b>co</b>"].share_btn)
    street.fill(user.hub.dialog)
    assert "Shared" in street.send(user.hub.dialog)
    pets, (family,) = zoe.market.shelf()
    assert family.name == "Rice & <b>co</b>" and set(family.pets) == {p.id for p in pets} and len(pets) == 2


def test_a_family_whose_name_is_too_long_sends_nothing(user, street):
    """Its pets must not be put there without it."""
    zoe = street.person("Zoé")
    street.own_pet("mochi")
    name = "The very long name of a family of pets"
    user.shop.create_family(name, ["mochi"])
    user.window("families")
    user.click(user.hub.page["families"].boxes[name].share_btn)
    street.fill(user.hub.dialog)
    assert "30 characters" in street.send(user.hub.dialog)
    assert zoe.sees() == []


def test_closing_the_window_while_it_sends_still_says_what_is_shared(user, street):
    """The pet is on its way: the app must not go on as if it weren't."""
    zoe = street.person("Zoé")
    street.own_pet("mochi")
    dialog = street.share_window("mochi")
    street.fill(dialog)
    street.line.hold.clear()
    user.click(dialog.share_btn)
    press(dialog, "Escape")
    street.line.hold.set()
    user.until(lambda: zoe.sees() == ["mochi"], "the pet to arrive")
    user.until(lambda: user.hub.card.share_btn.text() == "Shared", "the card to say it is shared")


def test_closing_the_window_while_it_stops_sharing_still_stops(user, street):
    zoe = street.person("Zoé")
    street.own_pet("mochi")
    street.share("mochi")
    dialog = street.share_window("mochi")
    street.line.hold.clear()
    user.click(dialog.stop_btn)
    user.click(dialog.stop_btn)
    press(dialog, "Escape")
    street.line.hold.set()
    user.until(lambda: user.hub.card.share_btn.text() == "Share", "the card to say it isn't shared any more")
    assert zoe.sees() == []


def test_a_failed_upload_can_be_tried_again(user, street):
    zoe = street.person("Zoé")
    street.own_pet("mochi")
    dialog = street.share_window("mochi")
    street.fill(dialog)
    street.line.down = offline
    assert "Check your connection" in street.send(dialog)
    street.line.down = None
    assert "Shared" in street.send(dialog)
    assert zoe.sees() == ["mochi"]


# your profile
def test_your_key_moves_your_profile_to_a_new_computer(user, street):
    from PySide6.QtGui import QGuiApplication
    old = street.person("Tom")  # their old computer
    old.share("mochi")
    page = street.page()
    user.click(page, "My profile")
    settings = user.hub.page["settings"]
    user.click(settings, "Use another…")
    from PySide6.QtWidgets import QLineEdit
    paste = next(e for e in settings.findChildren(QLineEdit) if e.placeholderText() == "Paste the key")
    user.type(paste, "not a key")
    user.click(settings, "Use it")
    assert "That isn't a key" in user.reads(settings)
    paste.clear()
    user.type(paste, f"  {old.market.key().upper()} ")
    user.click(settings, "Use it")
    assert "now shares as that profile" in user.reads(settings)
    user.click(next(b for b in user.buttons(settings) if b.text() == "Copy" and b.parent().isVisible()))
    assert QGuiApplication.clipboard().text() == old.market.key()
    page = user.window("market")  # what they shared is theirs here too, at once
    street.settled(page)
    assert "Yours" in user.reads(page) and user.button(page, "Remove")


def test_your_name_is_kept_and_shown_when_you_share(user, street):
    user.window("settings")
    settings = user.hub.page["settings"]
    settings.show_section("market")
    user.wait()
    put(settings.profile_name, "  Tom   <b>&é🐾 " + "x" * 200)
    press(settings.profile_name, "Return")
    kept = "Tom <b>&é🐾 " + "x" * 200
    street.own_pet("mochi")
    name = street.share_window("mochi").name.text()
    assert name and kept.startswith(name) and len(name) > 20


# when the server is slow, away or wrong
@pytest.mark.parametrize("trouble, words", [
    (offline, "Check your connection"),
    (answers(200, b"<html>hello</html>"), "makes no sense"),
    (answers(200, b"[1, 2]"), "makes no sense"),
    (answers(500, b"<html>oops</html>"), "had a problem"),
    (answers(429, b'{"error": "Slow <b>down</b>."}'), "Slow <b>down</b>."),
    (lambda request: (_ for _ in ()).throw(http.client.BadStatusLine("junk")), "Check your connection"),
], ids=["offline", "html", "list", "error", "words", "junk"])
def test_trouble_says_so_and_refresh_tries_again(user, street, trouble, words):
    street.person("Zoé").share("smokey")
    street.line.down = trouble
    page = street.page()
    assert words in user.reads(page)
    street.line.down = None
    user.click(page, "Refresh")
    street.settled(page)
    assert street.titles(page) == ["Smokey"] and words not in user.reads(page)


def test_a_slow_server_never_stops_the_app(user, street):
    street.person("Zoé").share("smokey")
    street.line.hold.clear()
    page = user.window("market")
    assert "Fetching the marketplace" in user.reads(page)
    user.click(page, "Refresh")
    assert user.window("home").isVisible()
    street.line.hold.set()
    street.settled(page)
    assert street.line.asked.count("GET /catalog") == 1
    assert street.titles(user.window("market")) == ["Smokey"]


def test_a_damaged_sheet_isnt_added_and_can_be_tried_again(user, street):
    pet = street.person("Zoé").share("smokey")
    page = street.page()
    street.line.down = answers(200, b"RIFF1234WEBPjunk")
    user.click(page.cards[pet])
    user.click(page.details.action)
    street.settled(page)
    assert "can't be read" in user.reads(page.details) and "smokey" not in user.shop.names()
    street.line.down = None
    user.click(page.details.action)
    street.settled(page)
    assert user.shop.is_out("smokey") and page.details.action.text() == "✓ Added"


# names typed by strangers
def test_hostile_names_are_shown_as_typed(user, street):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    name = "<b>é🐾</b> & <i>x</i>"
    eve = street.person(name)
    eve.share_family("<b>Evil</b> <s>crew</s>", "smokey")
    page = street.page()
    user.click(page.cards[page.pets[0].id])
    assert f"by {name}" in user.reads(page.details).replace("&&", "&")
    user.click(page.details, "Close")
    user.click(page, "Families")
    user.click(page, "Add family")
    street.settled(page)

    def styled(where):
        """Labels that would read a stranger's words as HTML."""
        return [w.text() for w in where.findChildren(QLabel) if ("<b>" in w.text() or "<i>" in w.text())
                and w.textFormat() != Qt.PlainText]
    def shop_menu():
        """A right-click on the pet in the pet shop."""
        from PySide6.QtCore import QPoint
        user.panel.pet_menu("smokey", QPoint(300, 300))
        user.wait()
        return next(w for w in user.app.topLevelWidgets() if isinstance(w, user.pets.PetMenu))

    for go in (lambda: page, lambda: user.window("families"), lambda: user.window("pets"), lambda: street.open_card("smokey"),
               shop_menu):
        place = go()
        assert "<b>" in user.reads(place) and not styled(place)


@pytest.mark.parametrize("name", ["Zoé 👩‍🚀", "🏳️‍🌈 Tom", "👩🏽‍💻"])
def test_an_emoji_made_of_several_can_be_in_your_name(user, street, name):
    zoe = street.person("Zoé")
    street.own_pet("mochi")
    dialog = street.share_window("mochi")
    dialog.name.setText(name)
    user.click(dialog.agree)
    assert "Shared" in street.send(dialog)
    assert zoe.market.shelf()[0][0].by == name
