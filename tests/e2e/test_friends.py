"""The Friends page, and pets shared with friends only. Zoé and Eva are other people, on their own computers."""
import pytest
from neighbours import offline, put, street  # noqa: F401  (a fixture)


def befriend(user, street, name="Zoé"):
    """Someone who is the user's friend, and the Friends page."""
    them = street.person(name)
    page = start(user, street)
    page.market.ask(them.code())
    them.market.accept(them.market.friends().requests[0])
    return them, street.page("friends")


def start(user, street, name="Tom"):
    """The Friends page, with a code of one's own."""
    page = street.page("friends")
    if page.name:
        page.name.clear()
        put(page.name, name)
        user.click(page, "Get my friend code")
        street.settled(page)
    return page


def ask(user, street, page, code):
    page.code.clear()
    put(page.code, code)
    user.click(page, "Add friend")
    street.settled(page)


def to_friends(user, street, pet):
    """Shares a pet of theirs with all their friends, from its card."""
    dialog = street.share_window(pet)
    user.click(dialog, "Friends")
    if not dialog.agree.isChecked():
        user.click(dialog.agree)
    assert "your friends can see" in street.send(dialog)
    user.click(dialog, "Done")
    user.hub.card.reject()


def look_for_news(user, street):
    """What the app does by itself every half hour, with its window closed."""
    page = user.hub.page["friends"]
    user.hub.hide()
    page.look_for_news()
    street.settled(page)
    return page


# becoming friends
def test_a_code_needs_a_name_and_can_be_copied(user, street):
    from PySide6.QtGui import QGuiApplication
    page = street.page("friends")
    assert not page.start_btn.isEnabled() and not page.share_btn.isVisible()
    page.name.insert("   ")
    assert not page.start_btn.isEnabled()
    start(user, street)
    user.click(page, "Copy")
    code = QGuiApplication.clipboard().text()
    assert code in user.reads(page) and "Copied" in user.reads(page)
    zoe = street.person("Zoé")
    zoe.market.ask(f" {code.lower()} ")
    assert zoe.market.friends().asked == 1


def test_a_code_that_is_wrong_says_why_and_can_be_corrected(user, street):
    zoe = street.person("Zoé")
    code = zoe.code()
    page = start(user, street)
    for typed, words in (("nope", "10 letters and digits"), ("<b>é🐾</b>" * 20, "10 letters and digits"),
                         ("0000000000", "Nobody has that code"), (page.known.code, "That is your own code")):
        ask(user, street, page, typed)
        assert words in user.reads(page) and page.code.text() == typed
    ask(user, street, page, code)
    assert "Asked. You are friends once they accept." in user.reads(page) and page.code.text() == ""
    assert "1 of your requests is waiting" in user.reads(page)
    assert "Zoé" not in user.reads(page)  # whose code it is stays unsaid until they accept


def test_they_accept_and_you_are_friends(user, street):
    zoe, page = befriend(user, street)
    assert "Zoé" in user.reads(page) and "Nothing yet" in user.reads(page)
    assert [f.name for f in zoe.market.friends().friends] == ["Tom"]


def test_a_request_shows_as_a_notification_and_a_dot(user, street):
    page = start(user, street)
    zoe = street.person("Zoé")
    zoe.market.ask(page.known.code)
    look_for_news(user, street)
    look_for_news(user, street)
    assert user.notices == [("Zoé wants to be your friend", "Click here to answer.")]
    assert "1 new from friends" in user.tray.toolTip()
    from PySide6.QtWidgets import QSystemTrayIcon
    user.tray.activated.emit(QSystemTrayIcon.Trigger)
    street.settled(page)
    assert page.isVisible() and user.tray.toolTip() == "Desktop Pets"
    user.click(page, "Accept")
    street.settled(page)
    assert "You and Zoé are friends now." in user.reads(page)
    assert [f.name for f in zoe.market.friends().friends] == ["Tom"]


def test_a_request_can_be_declined(user, street):
    page = start(user, street)
    zoe = street.person("Zoé")
    zoe.market.ask(page.known.code)
    street.page("friends")
    user.click(page, "Decline")
    street.settled(page)
    assert "Zoé" not in user.reads(page) and zoe.market.friends().friends == ()


def test_two_who_ask_each_other_are_friends_at_once(user, street):
    page = start(user, street)
    zoe = street.person("Zoé")
    code = zoe.code()
    zoe.market.ask(page.known.code)
    ask(user, street, page, code)
    assert "You are friends now." in user.reads(page) and page.known.friends


def test_a_new_code_stops_the_old_one_and_keeps_the_friends(user, street):
    from market import MarketError
    _, page = befriend(user, street)
    old = page.known.code
    user.click(page, "Get a new code")
    assert page.known.code == old
    user.click(page, "The old one stops working")
    street.settled(page)
    assert page.known.code != old and "Your friends are still here" in user.reads(page) and page.known.friends
    with pytest.raises(MarketError, match="Nobody has that code"):
        street.person("Eva").market.ask(old)


# what you share with them
def test_a_pet_for_friends_is_seen_by_them_only(user, street):
    zoe, page = befriend(user, street)
    eva = street.person("Eva")
    street.own_pet("mochi")
    user.click(user.window("friends"), "Share a pet")
    user.click(page.picker, "Mochi")
    dialog = user.hub.dialog
    user.until(lambda: not dialog.friend_jobs.busy, "who their friends are")
    user.click(dialog.agree)
    assert dialog.share_btn.text() == "Share with friends" and "marketplace's owner" in user.reads(dialog)
    assert "your friends can see Mochi now" in street.send(dialog)
    user.click(dialog, "Done")
    assert zoe.gets() == ["mochi"] and eva.gets() == [] and zoe.sees() == eva.sees() == []
    assert "shared with friends" in user.window("pets").rows["mochi"].sub.text()
    assert street.titles(street.page()) == []


def test_only_the_friends_picked_see_it(user, street):
    zoe, _ = befriend(user, street)
    eva, _ = befriend(user, street, "Eva")
    street.own_pet("mochi")
    dialog = street.share_window("mochi")
    user.click(dialog, "Friends")
    user.click(dialog.agree)
    user.click(dialog.all_friends)
    assert not dialog.share_btn.isEnabled()  # nobody is picked yet
    user.click(dialog, "Eva")
    street.send(dialog)
    user.click(dialog, "Done")
    user.hub.card.reject()
    assert eva.gets() == ["mochi"] and zoe.gets() == []
    dialog = street.share_window("mochi")  # it still says who
    assert not dialog.all_friends.isChecked()
    assert user.button(dialog, "Eva").isChecked() and not user.button(dialog, "Zoé").isChecked()


def test_from_everyone_to_friends_and_back(user, street):
    zoe, _ = befriend(user, street)
    eva = street.person("Eva")
    street.own_pet("mochi")
    street.share("mochi")
    assert eva.sees() == ["mochi"]
    to_friends(user, street, "mochi")
    assert eva.sees() == [] and zoe.gets() == ["mochi"]
    dialog = street.share_window("mochi")
    user.click(dialog, "Everyone")
    user.click(dialog.agree)
    street.send(dialog)
    assert eva.sees() == ["mochi"] and zoe.gets() == []


def test_a_friend_removed_no_longer_sees_it(user, street):
    zoe, page = befriend(user, street)
    street.own_pet("mochi")
    to_friends(user, street, "mochi")
    assert zoe.gets() == ["mochi"]
    street.page("friends")
    user.click(page, "Remove")
    assert zoe.gets() == ["mochi"]  # it asks first
    user.click(page, "Remove this friend?")
    street.settled(page)
    assert "Zoé is no longer your friend." in user.reads(page) and zoe.gets() == []


def test_stop_sharing_takes_it_from_friends_too(user, street):
    zoe, _ = befriend(user, street)
    street.own_pet("mochi")
    to_friends(user, street, "mochi")
    dialog = street.share_window("mochi")
    user.click(dialog.stop_btn)
    user.click(dialog.stop_btn)
    user.until(lambda: user.hub.card.share_btn.text() == "Share", "the pet to be theirs only again")
    assert zoe.gets() == []


def test_a_family_cant_have_a_pet_for_friends(user, street):
    zoe, _ = befriend(user, street)
    street.own_pet("mochi")
    to_friends(user, street, "mochi")
    user.shop.create_family("Crew", ["mochi"])
    user.window("families")
    user.click(user.hub.page["families"].boxes["Crew"].share_btn)
    street.fill(user.hub.dialog)
    assert "Mochi is only for friends" in street.send(user.hub.dialog) and zoe.sees() == []


def test_without_friends_the_share_window_leads_to_the_page(user, street):
    street.own_pet("mochi")
    dialog = street.share_window("mochi")
    user.click(dialog, "Friends")
    user.click(dialog.agree)
    assert not dialog.share_btn.isEnabled()
    user.click(dialog, "Add a friend")
    assert user.hub.page["friends"].isVisible()


def test_a_pet_for_friends_never_goes_to_everyone_when_they_cant_be_checked(user, street):
    zoe, page = befriend(user, street)
    street.own_pet("mochi")
    user.window("friends")
    street.settled(page)
    street.line.down = offline
    user.click(page, "Share a pet")
    user.click(page.picker, "Mochi")
    dialog = user.hub.dialog
    user.until(lambda: not dialog.friend_jobs.busy, "who their friends are")
    user.click(dialog.agree)
    assert "Check your connection" in user.reads(dialog) and not dialog.share_btn.isEnabled()
    assert zoe.sees() == zoe.gets() == []


def test_a_friend_who_left_meanwhile_isnt_shared_with(user, street):
    zoe, page = befriend(user, street)
    street.own_pet("mochi")
    dialog = street.share_window("mochi")
    user.click(dialog, "Friends")
    user.click(dialog.agree)
    user.click(dialog.all_friends)
    user.click(dialog, "Zoé")
    zoe.market.drop(zoe.market.friends().friends[0])
    assert "isn't your friend any more" in street.send(dialog)
    assert zoe.gets() == zoe.sees() == []


# what they share with you
def test_a_friends_pet_is_announced_seen_and_added(user, street):
    """The notification opens its card; it is told once, even after a restart, and stays if the friend leaves."""
    zoe, page = befriend(user, street)
    zoe.share("smokey", "cat", "friends", bio={"text": "Steals socks"})
    look_for_news(user, street)
    assert user.notices == [("Zoé shared Smokey with you", "Click here to see it.")]
    assert "1 new from friends" in user.tray.toolTip()
    street.reopen()
    user.notices.clear()
    page = look_for_news(user, street)
    assert user.notices == [] and "1 new from friends" in user.tray.toolTip()

    zoe.share("fig", None, "friends")
    look_for_news(user, street)
    assert user.notices == [("Zoé shared Fig with you", "Click here to see it.")]
    user.tray.messageClicked.emit()
    street.settled(page)
    assert "Fig" in user.reads(page.details) and "only for friends" in user.reads(page.details)
    assert not page.details.report_btn.isVisible()
    user.click(page.details, "Add to shop")
    street.settled(page)
    assert user.shop.is_out("fig") and user.tray.toolTip() == "Desktop Pets"
    user.click(page.details, "Close")
    assert street.titles(page) == ["Fig", "Smokey"]

    zoe.market.drop(zoe.market.friends().friends[0])
    street.page("friends")
    assert page.pets == [] and "fig" in user.shop.names()
    card = street.open_card("fig")
    assert "by Zoé" in user.reads(card) and not card.share_btn.isVisible()


def test_your_key_on_a_new_computer_brings_the_news_too(user, street):
    """Without opening the Friends page there first."""
    old = street.person("Tom")  # their old computer
    zoe = street.person("Zoé")
    zoe.market.ask(old.code())
    old.market.accept(old.market.friends().requests[0])
    user.window("settings")
    settings = user.hub.page["settings"]
    settings.show_section("market")
    user.wait()
    user.click(settings, "Use another…")
    from PySide6.QtWidgets import QLineEdit
    paste = next(e for e in settings.findChildren(QLineEdit) if e.placeholderText() == "Paste the key")
    user.type(paste, old.market.key())
    user.click(settings, "Use it")
    street.settled(user.hub.page["friends"])
    zoe.share("smokey", "cat", "friends")
    look_for_news(user, street)
    assert user.notices == [("Zoé shared Smokey with you", "Click here to see it.")]


# trouble, and people who don't use it
def test_someone_who_never_used_it_sends_nothing(user, street):
    page = street.page("friends")
    look_for_news(user, street)
    assert page.name is not None and not [a for a in street.line.asked if "friends" in a]


def test_offline_says_so_and_try_again_brings_them_back(user, street):
    befriend(user, street)
    street.reopen()
    street.line.down = offline
    page = street.page("friends")
    assert "Your friends can't be shown" in user.reads(page) and "Check your connection" in user.reads(page)
    street.line.down = None
    user.click(page, "Try again")
    street.settled(page)
    assert "Zoé" in user.reads(page)


def test_a_request_that_fails_keeps_what_was_typed(user, street):
    zoe = street.person("Zoé")
    code = zoe.code()
    page = start(user, street)
    street.line.down = offline
    ask(user, street, page, code)
    assert "Check your connection" in user.reads(page) and page.code.text() == code
    street.line.down = None
    user.click(page, "Add friend")
    street.settled(page)
    assert "Asked." in user.reads(page) and len(zoe.market.friends().requests) == 1


def test_a_hostile_name_is_shown_as_typed(user, street):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    name = "<b>é🐾</b> <img src=x> & co"
    page = start(user, street)
    eve = street.person(name)
    eve.market.ask(page.known.code)
    street.page("friends")
    assert name in user.reads(page)
    user.click(page, "Accept")
    street.settled(page)
    eve.share("smokey", "cat", "friends")
    street.page("friends")
    user.click(page.cards[page.pets[0].id])
    for place in (page, page.details):
        shown = [w for w in place.findChildren(QLabel) if "<b>" in w.text()]
        assert shown and all(w.textFormat() == Qt.PlainText for w in shown)
