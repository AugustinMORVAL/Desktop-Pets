import io
import json
import urllib.error
import urllib.parse

import pytest
from PIL import Image

import extract_frames
import market
import pet_bio
from catalogue import Catalogue
from market import Market, MarketError, SharedPet


class Prefs(dict):
    def value(self, key, default=None):
        return self.get(key, default)

    def setValue(self, key, value):
        self[key] = value


class Server:
    """Answers by (method, path); keeps what it was sent."""

    def __init__(self, answers):
        self.answers, self.sent = answers, []

    def __call__(self, request, timeout):
        self.sent.append(request)
        answer = self.answers[request.get_method(), request.full_url.removeprefix("https://market.test")]
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer if isinstance(answer, bytes) else json.dumps(answer).encode())


def make_market(answers, **prefs):
    server = Server(answers)
    return Market(Prefs(prefs), url="https://market.test/", opener=server), server


def webp(sheet, path):
    png = sheet(path.with_suffix(".png"))
    Image.open(png).save(path, "WEBP", lossless=True)
    return path.read_bytes()


def test_the_key_is_only_sent_over_https_or_to_this_computer():
    assert market.address("https://pets.example.workers.dev/") == "https://pets.example.workers.dev"
    assert market.address("http://127.0.0.1:8787") == "http://127.0.0.1:8787"
    for bad in ("", "http://pets.example.com", "file:///etc", "http://localhost.evil.com", "ftp://x"):
        assert market.address(bad) == ""
    assert not Market(Prefs(), url="").available


def test_the_key_is_made_once_and_others_see_only_its_hash():
    m, _ = make_market({})
    assert m.creator_id == ""
    key = m.key()
    assert key == m.key() and len(key) == 64 and len(m.creator_id) == 32 and m.creator_id not in key
    assert not m.set_key("nope")
    assert m.set_key("AB" * 32) and m.key() == "ab" * 32


def test_a_taken_name_gets_the_creators():
    assert market.local_name(set(), "olive", "Zoé") == "olive"
    assert market.local_name({"olive"}, "olive", "Zoé") == "olive_zoe"
    assert market.local_name({"olive", "olive_zoe"}, "olive", "Zoé") == "olive_2"
    assert market.local_name(set(), "../../etc", "x") == "etc"


def test_share_sends_the_sheet_and_a_preview_and_remembers_the_listing(tmp_path, sheet):
    folder = tmp_path / "cat" / "olive"
    sheet(folder / "sheet.png")
    (folder / "pet.json").write_text(json.dumps({"flip": ["idle"], "note": "mine"}))
    m, server = make_market({("POST", "/pets"): {"id": "abc", "version": "v1"}},
                            **{"market/name": "Zoé"})
    m.share_pet(folder, "olive", "cat")
    request = server.sent[0]
    assert request.get_header("Authorization") == f"Bearer {m.key()}"
    assert b'"agreed": true' in request.data and b'"flip": ["idle"]' in request.data
    assert b'"note"' not in request.data and request.data.count(b"WEBP") == 2
    assert market.origin(folder) == {"id": "abc", "version": "v1", "creator": m.creator_id, "by": "Zoé"}
    assert extract_frames.config(folder)["note"] == "mine"
    assert b'"bio": {}' in request.data
    pet_bio.write(folder, {"text": "Steals socks"})
    m.share_pet(folder, "olive", "cat")  # again: the server is told which listing to update
    assert b'"id": "abc"' in server.sent[1].data and b'"bio": {"text": "Steals socks"}' in server.sent[1].data


def test_someone_elses_pet_is_not_shared_again(tmp_path, sheet):
    folder = tmp_path / "cat" / "olive"
    sheet(folder / "sheet.png")
    market.set_origin(folder, {"id": "abc", "creator": "theirs", "by": "Zoé"})
    m, server = make_market({}, **{"market/name": "Thief"})
    with pytest.raises(MarketError, match="Zoé"):
        m.share_pet(folder, "olive", "cat")
    assert server.sent == []


def test_the_shelf_leaves_out_entries_that_make_no_sense():
    good = {"id": "1", "name": "Olive", "species": "cat", "version": "v", "creator": "c", "by": "Zoé",
            "downloads": 3, "config": {}}
    m, _ = make_market({("GET", "/catalog"): {"pets": [good, {"id": "2"}, None],
                                              "families": [{"id": "f", "name": "Owls", "creator": "c", "by": "H",
                                                            "pets": ["1"]}, {}]}})
    pets, families = m.shelf()
    assert pets[0].bio == {}  # a server from before bios
    assert [p.name for p in pets] == ["olive"] and families[0].pets == ("1",)


def test_errors_are_words_for_the_user():
    refused = urllib.error.HTTPError("u", 429, "no", {}, io.BytesIO(b'{"error": "Too many are waiting."}'))
    m, _ = make_market({("GET", "/catalog"): refused})
    with pytest.raises(MarketError, match="Too many are waiting."):
        m.shelf()
    m, _ = make_market({("GET", "/catalog"): urllib.error.URLError("down")})
    with pytest.raises(MarketError, match="Couldn't reach"):
        m.shelf()
    m, _ = make_market({("GET", "/catalog"): b"<html>"})
    with pytest.raises(MarketError, match="makes no sense"):
        m.shelf()


def test_a_downloaded_pet_is_cut_with_its_settings_and_says_who_made_it(tmp_path, sheet):
    data = webp(sheet, tmp_path / "src" / "sheet.webp")
    stock = Catalogue(tmp_path / "pets", lambda p: False)
    (tmp_path / "pets").mkdir()
    pet = SharedPet("abc", "olive", "cat", "v1", "them", "Zoé", 0,
                    {"flip": "all", "from": {"id": "forged"}, "other": 1})
    m, _ = make_market({("GET", "/sheet/abc/v1"): data})
    draft = m.download(pet, stock)
    entry = stock.adopt(draft, "olive", "cat")
    folder = stock.folder_of(entry.name)
    assert market.origin(folder) == {"id": "abc", "version": "v1", "creator": "them", "by": "Zoé"}
    assert extract_frames.config(folder).keys() == {"flip", "from"}
    assert extract_frames.up_to_date(folder)


def test_a_shared_pets_bio_is_cleaned_and_kept(tmp_path, sheet):
    listed = {"id": "abc", "name": "olive", "species": "cat", "version": "v1", "creator": "them", "by": "Zoé",
              "downloads": 0, "config": {}, "bio": {"text": "a\u202eb" + "c" * 500, "likes": 3, "evil": "x"}}
    m, _ = make_market({("GET", "/catalog"): {"pets": [listed, {**listed, "bio": "junk"}]},
                        ("GET", "/sheet/abc/v1"): webp(sheet, tmp_path / "src" / "sheet.webp")})
    (pet, junk), _ = m.shelf()
    assert pet.bio == {"text": "a b" + "c" * 137} and junk.bio == {}
    draft = m.download(pet, Catalogue(tmp_path / "pets", lambda p: False))
    assert pet_bio.read(draft.folder) == pet.bio and market.origin(draft.folder)["by"] == "Zoé"


def test_looking_at_a_pet_says_so_and_checks_its_sheet_like_a_download(tmp_path, sheet):
    data = webp(sheet, tmp_path / "src" / "sheet.webp")
    stock = Catalogue(tmp_path / "pets", lambda p: False)
    pet = SharedPet("abc", "olive", "cat", "v1", "them", "Zoé", 0, {})
    m, _ = make_market({("GET", "/sheet/abc/v1?look=1"): data})
    assert stock.frame(m.download(pet, stock, look=True), "sleep", 0).is_file()
    m, _ = make_market({("GET", "/sheet/abc/v1?look=1"): b"not an image"})
    with pytest.raises(MarketError, match="damaged"):
        m.download(pet, stock, look=True)


@pytest.mark.parametrize("data", [b"not an image", b"RIFF\x00\x00\x00\x00WEBPjunk"])
def test_a_damaged_download_leaves_nothing_behind(tmp_path, data):
    stock = Catalogue(tmp_path, lambda p: False)
    m, _ = make_market({("GET", "/sheet/abc/v1"): data})
    with pytest.raises(MarketError):
        m.download(SharedPet("abc", "olive", "cat", "v1", "them", "H", 0, {}), stock)
    assert not list(tmp_path.rglob("sheet.*"))


def test_a_big_png_is_converted_to_fit(tmp_path, sheet, monkeypatch):
    folder = tmp_path / "cat" / "olive"
    sheet(folder / "sheet.png")
    data, preview, config = market.pack(folder)
    assert market.is_webp(data) and market.is_webp(preview) and config == {}
    strip = Image.open(io.BytesIO(preview))
    assert strip.height == market.PREVIEW_H and strip.width % 6 == 0
    monkeypatch.setattr(market, "MAX_SHEET", 10)
    with pytest.raises(MarketError, match="too big"):
        market.pack(folder)


def test_pets_that_come_with_the_app_are_not_shared(tmp_path, sheet):
    data = webp(sheet, tmp_path / "sheet.webp")
    app, theirs, own = (tmp_path / p for p in ("app/cat/olive", "pets/cat/tom", "pets/cat/mine"))
    for folder in (app, theirs, own):
        folder.mkdir(parents=True)
        (folder / "sheet.webp").write_bytes(data + (b"mine" if folder == own else b""))
    server = Server({})
    m = Market(Prefs({"market/name": "Zoé"}), url="https://market.test", opener=server, bundle=tmp_path / "app")
    assert m.comes_with_app(theirs) and not m.comes_with_app(own)  # known by its sheet, renamed or not
    with pytest.raises(MarketError, match="Tom came with the app"):
        m.share_pet(theirs, "tom", "cat")
    with pytest.raises(MarketError, match="Take it out"):
        m.share_family("Pack", [(own, "mine", "cat"), (theirs, "tom", "cat")])
    assert server.sent == []  # not even the pets before it


def test_a_pet_the_app_no_longer_ships_is_still_not_shared(tmp_path, monkeypatch):
    old = tmp_path / "pets" / "pony" / "old"
    old.mkdir(parents=True)
    (old / "sheet.webp").write_bytes(b"old art")
    app = lambda: Market(Prefs(), url="https://market.test", opener=Server({}), bundle=tmp_path / "app")  # noqa: E731
    assert not app().comes_with_app(old)
    monkeypatch.setattr(market, "RETIRED", {market.sheet_hash(old).hex()})
    assert app().comes_with_app(old)


def test_a_report_is_prefilled_and_strangers_cant_break_it():
    evil = "x&title=y#\n```\n@owner <b>\u202e\ud800"
    url = market.report_url(SharedPet("id&labels=z\n```", "olive_cat", "cat", "v1", "c" * 32, evil, 0, {}))
    parts = urllib.parse.urlsplit(url)
    assert url.isascii() and " " not in url and parts.fragment == ""
    assert (parts.scheme, parts.netloc, parts.path) == ("https", "github.com", "/AugustinMORVAL/Desktop-Pets/issues/new")
    found = urllib.parse.parse_qs(parts.query, strict_parsing=True)
    assert found.keys() == {"title", "body"} and found["title"] == ["Report a pet: Olive Cat"]
    asked, block = found["body"][0].split("```text\n")
    assert "public" in asked and "@" not in asked
    assert block.split("\n") == ["Pet: olive_cat", "Listing: id&labels=z ```", "Creator: x&title=y# ``` @owner <b>",
                                 "Creator id: " + "c" * 32, "```", ""]  # one fence closes it, the last


def test_explore_by_species_and_downloads():
    def pet(name, species, downloads):
        return market.SharedPet(name, name, species, "v1", "h", "Zoe", downloads, {})
    rex, tom, blob, ada = shelf = [pet("rex", "dog", 1), pet("tom", "cat", 5), pet("blob", "blob", 0), pet("ada", "dog", 5)]
    assert market.kinds(shelf) == [("cat", 1), ("dog", 2), ("", 1)]  # a pet named like its species has none
    assert market.explore(shelf) == shelf
    assert market.explore(shelf, "dog") == [rex, ada] and market.explore(shelf, "") == [blob]
    assert market.explore(shelf, popular=True) == [tom, ada, rex, blob]  # a tie keeps the newest first
    assert market.explore(shelf, "dog", popular=True) == [ada, rex]


# ---------------------------------------------------------------- friends
TOM, EVA = "a" * 32, "b" * 32
GIFT = {"id": "p7", "name": "gift", "species": "fox", "version": "v1", "creator": TOM, "by": "Tom", "downloads": 0,
        "config": {}, "bio": {}}


def test_someone_who_never_used_the_marketplace_sends_nothing_and_gets_no_key():
    m, server = make_market({})
    assert m.friends() == market.Friends() and not m.has_friends
    assert server.sent == [] and m.prefs == {}


def test_a_friend_code_is_read_however_it_is_typed():
    for text in ("K7MPQ3XWRT", " k7mpq-3xwrt\n", "K7MPQ 3XWRT", "k7mpq—3xw_rt"):
        assert market.friend_code(text) == "K7MPQ3XWRT"
    for text in ("", "K7MPQ", "K7MPQ3XWRT9", "é" * 10, "ab" * 32):
        assert market.friend_code(text) == ""
    assert market.shown_code("K7MPQ3XWRT") == "K7MPQ-3XWRT"
    m, server = make_market({("POST", "/friends"): {"friends": True}}, **{"market/name": "Zoé"})
    with pytest.raises(MarketError, match="10 letters"):
        m.ask("hello")
    assert m.ask("k7mpq-3xwrt") and json.loads(server.sent[0].data) == {"code": "K7MPQ3XWRT", "name": "Zoé"}


def test_what_the_server_says_of_friends_is_checked():
    m, server = make_market({("GET", "/friends"): {
        "code": "<b>", "asked": "many", "requests": "x",
        "friends": [{"id": TOM, "name": "a\u202eb" + "c" * 90}, {"id": "../pets", "name": "x"}, {"name": "x"}, None, "y"],
        "pets": [GIFT, {**GIFT, "id": "mine", "visibility": [TOM]}, {"id": "2"}, None, 3]}}, **{"market/key": "c" * 64})
    found = m.friends()
    assert found.code == "" and found.asked == 0 and found.requests == ()
    assert [(f.id, len(f.name)) for f in found.friends] == [(TOM, 30)] and "\u202e" not in found.friends[0].name
    assert [(p.id, p.private, p.visibility) for p in found.pets] == [("p7", True, "friends"), ("mine", True, (TOM,))]
    assert server.sent[0].get_header("Authorization") == "Bearer " + "c" * 64


def test_a_server_from_before_friends_only_has_no_friends():
    def gone():
        return urllib.error.HTTPError("u", 404, "no", {}, io.BytesIO(b'{"error": "Nothing here."}'))
    m, _ = make_market({("GET", "/friends"): gone(), ("POST", "/friends/code"): gone()}, **{"market/key": "c" * 64})
    assert m.friends() is None
    with pytest.raises(MarketError, match="aren't available"):
        m.new_code()


def test_the_key_goes_with_a_private_pets_pictures_only(tmp_path, sheet):
    data = webp(sheet, tmp_path / "src" / "sheet.webp")
    stock = Catalogue(tmp_path / "pets", lambda p: False)
    m, server = make_market({("GET", "/friends"): {"pets": [GIFT]}, ("GET", "/catalog"): {"pets": [{**GIFT, "id": "open"}]},
                             ("GET", "/thumb/p7/v1"): b"", ("GET", "/thumb/open/v1"): b"", ("GET", "/sheet/p7/v1"): data},
                            **{"market/key": "c" * 64})
    gift, (listed,) = m.friends().pets[0], m.shelf()[0]
    server.sent.clear()
    m.preview(gift)
    draft = m.download(gift, stock)
    m.preview(listed)
    assert [bool(r.get_header("Authorization")) for r in server.sent] == [True, True, False]
    assert market.origin(draft.folder)["private"] is True


def test_who_can_see_a_pet_is_sent_only_when_it_is_said(tmp_path, sheet):
    folder = tmp_path / "cat" / "olive"
    sheet(folder / "sheet.png")
    m, server = make_market({("POST", "/pets"): {"id": "abc", "version": "v1", "private": True}}, **{"market/name": "Zoé"})
    m.share_pet(folder, "olive", "cat", [TOM])
    m.share_pet(folder, "olive", "cat")
    assert f'"visibility": ["{TOM}"]'.encode() in server.sent[0].data and b"visibility" not in server.sent[1].data
    assert market.origin(folder)["private"] is True
    with pytest.raises(MarketError, match="only for friends"):
        m.share_family("Pack", [(folder, "olive", "cat")])
    assert len(server.sent) == 2


def test_news_is_told_once_across_restarts():
    prefs = {"market/key": "c" * 64}
    m, _ = make_market({}, **prefs)
    tom, eva = market.Friend(TOM, "Tom"), market.Friend(EVA, "Eva")
    gift = SharedPet("p7", "gift", "fox", "v1", TOM, "Tom", 0, {}, private=True)
    mine = SharedPet("p8", "own", "fox", "v1", m.creator_id, "Zoé", 0, {}, private=True)
    found = market.Friends("K7MPQ3XWRT", (tom,), (eva,), 0, (gift, mine))
    assert m.news(found) == ([eva], [gift]) and m.has_friends
    again = Market(m.prefs, url="https://market.test")
    assert again.news(found) == ([], [])
    assert again.waiting(found) == (2, 2) and again.waiting(found, have={"p7"}) == (1, 1)
    again.see(found)
    assert again.waiting(found) == (1, 0)  # the request waits until it is answered, but isn't new
    again.news(market.Friends(friends=(tom,)))  # declined
    again.see(market.Friends(friends=(tom,)))
    assert again.news(found) == ([eva], []) and again.waiting(found) == (1, 1)  # and asked again; the pet isn't new
    again.news(market.Friends())
    assert not again.has_friends
    again.news(market.Friends("K7MPQ3XWRT"))  # their first request may come any time
    assert again.has_friends


def test_several_things_make_one_notification():
    tom = market.Friend(TOM, "Tom")
    gift = SharedPet("p7", "gift", "fox", "v1", TOM, "Tom\n\u202e", 0, {})
    assert market.headline([], []) is None
    assert market.headline([tom], [])[0] == "Tom wants to be your friend"
    assert market.headline([], [gift])[0] == "Tom shared Gift with you"
    assert market.headline([tom], [gift, gift])[1].startswith("1 friend request and 2 new pets.")
