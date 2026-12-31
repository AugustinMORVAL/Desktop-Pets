"""The marketplace: pets and families people share (server/, docs/adr/0003). Qt-free and stdlib only (docs/adr/0001).

No accounts: a creator is whoever holds the key kept in the app's preferences; the server knows them by a hash of
it. A shared pet that is added here remembers where it came from in pet.json, under "from":
{"id": the listing, "version": ..., "creator": hash, "by": the creator's name}, and "private": true when it is only for
its maker's friends.
The network is reached only through `opener`, so tests pass their own.
"""
import hashlib
import http.client
import io
import json
import os
import re
import secrets
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

import extract_frames
import pet_bio
from catalogue import clean_name, title_of
from updater import urlopen
from version import REPO

URL = "https://desktop-pets-market.augustin-morval-pro.workers.dev"  # the deployed server (server/README.md). Empty: the app has no marketplace. PETS_MARKET_URL overrides it.
AGENT = "DesktopPets"
TIMEOUT = 20  # seconds
MAX_SHEET = 2_000_000  # bytes; the server's limit too
MAX_PIXELS = 4096 * 4096  # a sheet bigger than this is not opened: it could fill the memory
PREVIEW_H = 128  # the preview's height: six walk frames side by side
FIELDS = ("flip", "frames", "boxes")  # what of pet.json travels with a pet
RETIRED = {  # sheets (sha256) that used to come with the app: people still have them, and they still can't be shared
    "4972bf68a36a9e7ce1c7033c2b973e84b9b2160b6886db6ad5ba5d1abbf59f8c",  # pinky_pie
    "aba2a41d234d3717e8c18e722ce87389866dc77095c5fc3fa11a009614b31458",  # olive
}


class MarketError(Exception):
    """What to tell the user, as the message."""
    status = None  # the server's answer, when there was one


@dataclass(frozen=True)
class SharedPet:
    id: str
    name: str
    species: str
    version: str
    creator: str
    by: str
    downloads: int
    config: dict
    bio: dict = field(default_factory=dict)
    private: bool = False  # only for its maker's friends: its pictures need your key
    visibility: str | tuple = "everyone"  # known for your own only: "everyone", "friends", or the ids of those picked

    @property
    def kind(self):
        """Its species, or "" for a pet with none: on disk, that is a species named like the pet."""
        return "" if self.species == self.name else self.species


@dataclass(frozen=True)
class SharedFamily:
    id: str
    name: str
    creator: str
    by: str
    pets: tuple[str, ...]  # listing ids


@dataclass(frozen=True)
class Friend:
    id: str
    name: str


@dataclass(frozen=True)
class Friends:
    """What the server knows of you and your friends."""
    code: str = ""  # "" before you have one
    friends: tuple[Friend, ...] = ()
    requests: tuple[Friend, ...] = ()  # who asks you
    asked: int = 0  # how many you asked, not answered yet
    pets: tuple[SharedPet, ...] = ()  # the private ones: theirs for you, and yours


def friend_code(text):
    """A friend code as the server knows it, however it was typed; "" when it can't be one."""
    code = re.sub(r"[\W_]", "", str(text)).upper()
    return code if re.fullmatch(r"[0-9A-Z]{10}", code) else ""


def shown_code(code):
    return f"{code[:5]}-{code[5:]}"


def headline(requests, pets):
    """(title, text) of the notification for what is new; None for nothing."""
    if not requests and not pets:
        return None
    if len(pets) == 1 and not requests:
        return f"{pet_bio.one_line(pets[0].by, 30)} shared {title_of(pets[0].name)} with you", "Click here to see it."
    if len(requests) == 1 and not pets:
        return f"{requests[0].name} wants to be your friend", "Click here to answer."
    counts = [f"{len(things)} {what}{'s' * (len(things) != 1)}"
              for things, what in ((requests, "friend request"), (pets, "new pet")) if things]
    return "News from your friends", f"{' and '.join(counts)}. Click here to see."


def explore(pets, kind=None, popular=False):
    """The shared pets of one kind (None: all of them), as listed (newest first) or most downloaded first."""
    found = [p for p in pets if kind is None or p.kind == kind]
    return sorted(found, key=lambda p: -p.downloads) if popular else found  # as many downloads: newest first


def kinds(pets):
    """[(kind, how many)] of the shared pets, by name; those with no species come last."""
    count = {}
    for p in pets:
        count[p.kind] = count.get(p.kind, 0) + 1
    return sorted(count.items(), key=lambda k: (k[0] == "", k[0]))


def report_url(pet):
    """A new GitHub issue about a shared pet, ready to complete. What strangers typed goes on one line each in a code
    block, where GitHub reads neither markup nor @mentions; the title has only the pet's name, cleaned."""
    facts = (("Pet", pet.name), ("Listing", pet.id), ("Creator", pet.by), ("Creator id", pet.creator))
    body = ("What is wrong with this pet? (This report is public.)\n\n\n\n```text\n"
            + "".join(f"{what}: {pet_bio.one_line(value, 60)}\n" for what, value in facts) + "```\n")
    query = {"title": f"Report a pet: {title_of(clean_name(pet.name))[:60]}", "body": body}
    return f"https://github.com/{REPO}/issues/new?{urllib.parse.urlencode(query, quote_via=urllib.parse.quote)}"


def address(url):
    """The server's address, or "" when it isn't one the key may be sent to (https, or this computer)."""
    url = (url or "").strip().rstrip("/")
    return url if re.fullmatch(r"https://[^\s]+|http://(localhost|127\.0\.0\.1)(:\d+)?", url) else ""


def origin(folder):
    """Where a pet came from, if it was shared: pet.json's "from", or None."""
    try:
        found = extract_frames.config(Path(folder)).get("from")
    except (OSError, ValueError, AttributeError):
        return None
    ok = isinstance(found, dict) and all(isinstance(found.get(k), str) for k in ("id", "creator", "by"))
    return found if ok else None


def set_origin(folder, value):
    """Writes pet.json's "from" (None takes it away), leaving the rest of the file."""
    folder = Path(folder)
    conf = extract_frames.config(folder)
    conf.pop("from", None)
    if value:
        conf["from"] = value
    if conf:
        (folder / "pet.json").write_text(json.dumps(conf))
    else:
        (folder / "pet.json").unlink(missing_ok=True)


def local_name(taken, name, by):
    """The name a shared pet takes here: its own, or with its creator's when that one is taken (olive_zoe)."""
    base = clean_name(name) or "pet"
    for candidate in (base, f"{base}_{clean_name(by)}".rstrip("_")):
        if candidate not in taken:
            return candidate
    n = 2
    while f"{base}_{n}" in taken:
        n += 1
    return f"{base}_{n}"


def sheet_hash(folder):
    return hashlib.sha256(extract_frames.sheet_of(Path(folder)).read_bytes()).digest()


def is_webp(data):
    return data[:4] == b"RIFF" and data[8:12] == b"WEBP"


def _open_image(source):
    from PIL import Image
    try:
        im = Image.open(source)
        if im.width * im.height > MAX_PIXELS:
            raise MarketError("That sprite sheet is too large.")
        return im
    except MarketError:
        raise
    except Exception as e:
        raise MarketError("That sprite sheet can't be read.") from e


def pack(folder):
    """What sharing a pet sends: (sprite sheet, preview, drawing settings). Both pictures are WebP."""
    from PIL import Image
    folder = Path(folder)
    path = extract_frames.sheet_of(folder)
    with _open_image(path) as im:
        # a WebP goes as it is; anything else is converted, which also leaves its metadata (GPS...) behind
        sheet = path.read_bytes() if im.format == "WEBP" and "exif" not in im.info else b""
        for options in ({"lossless": True}, {"quality": 90}):
            if sheet and len(sheet) <= MAX_SHEET:
                break
            out = io.BytesIO()
            im.convert("RGBA").save(out, "WEBP", **options)
            sheet = out.getvalue()
    if len(sheet) > MAX_SHEET:
        raise MarketError("That sprite sheet is too big to share.")

    extract_frames.ensure(folder)
    frames = [Image.open(folder / "frames" / extract_frames.frame_name("walk", i)) for i in range(extract_frames.COLS)]
    width = max(1, round(frames[0].width * PREVIEW_H / frames[0].height))
    strip = Image.new("RGBA", (width * len(frames), PREVIEW_H))
    for i, frame in enumerate(frames):
        strip.paste(frame.resize((width, PREVIEW_H), Image.LANCZOS), (i * width, 0))
    out = io.BytesIO()
    strip.save(out, "WEBP", quality=85)
    config = {k: v for k, v in extract_frames.config(folder).items() if k in FIELDS}
    return sheet, out.getvalue(), config


def unpack(data, name, config, came, catalogue):
    """Someone else's sheet as a new arrival, once checked: only what FIELDS names is kept of `config`.
    came: its "from", or None for a pet of yours. Raises MarketError or BadSheet."""
    if len(data) > MAX_SHEET or not is_webp(data):
        raise MarketError("That sprite sheet is damaged.")
    _open_image(io.BytesIO(data)).close()
    config = {k: v for k, v in config.items() if k in FIELDS}
    flip = config.get("flip", [])
    if flip != "all" and not (isinstance(flip, list) and all(isinstance(row, str) for row in flip)):
        del config["flip"]
    if came:
        config["from"] = came
    with tempfile.TemporaryDirectory() as tmp:
        sheet = Path(tmp) / f"{name or 'pet'}.webp"
        sheet.write_bytes(data)
        return catalogue.unpack(sheet, config=config)


def multipart(meta, files):
    """(body, content type) of a multipart/form-data upload: `meta` as JSON, then each file."""
    boundary = secrets.token_hex(16)
    parts = [(f'--{boundary}\r\nContent-Disposition: form-data; name="meta"\r\n\r\n', json.dumps(meta).encode())]
    parts += [(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{name}.webp"\r\n'
               "Content-Type: image/webp\r\n\r\n", data) for name, data in files.items()]
    body = b"".join(head.encode() + data + b"\r\n" for head, data in parts) + f"--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


class Market:
    """The server as the app uses it. Calls block: run them off the GUI thread."""

    def __init__(self, prefs, url=None, opener=urlopen, bundle=None):
        """bundle: the folder of the pets that come with the app, which nobody can share as their own."""
        self.prefs, self.opener = prefs, opener  # prefs: QSettings' value()/setValue()
        self.bundled = ({sheet_hash(p) for p in extract_frames.pet_folders(Path(bundle))}
                        | {bytes.fromhex(h) for h in RETIRED}) if bundle else set()
        self.url = address(os.environ.get("PETS_MARKET_URL") or URL if url is None else url)

    @property
    def available(self):
        return bool(self.url)

    # who you are
    @property
    def name(self):
        return str(self.prefs.value("market/name", "") or "")

    def set_name(self, text):
        self.prefs.setValue("market/name", " ".join(str(text).split())[:30])

    def key(self):
        """The secret that makes your shared pets yours; made the first time it is needed."""
        key = str(self.prefs.value("market/key", "") or "")
        if not key:
            key = secrets.token_hex(32)
            self.prefs.setValue("market/key", key)
        return key

    def set_key(self, text):
        """A key saved from another computer. Returns False when the text isn't one."""
        key = str(text).strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", key):
            return False
        self.prefs.setValue("market/key", key)
        return True

    @property
    def creator_id(self):
        """What others see of your key; "" before you have one."""
        key = str(self.prefs.value("market/key", "") or "")
        return hashlib.sha256(key.encode()).hexdigest()[:32] if key else ""

    # the network
    def request(self, method, path, body=None, content_type=None, auth=False):
        headers = {"User-Agent": AGENT}
        if content_type:
            headers["Content-Type"] = content_type
        if auth:
            headers["Authorization"] = f"Bearer {self.key()}"
        req = urllib.request.Request(self.url + path, data=body, headers=headers, method=method)
        try:
            with self.opener(req, timeout=TIMEOUT) as r:
                return r.read(8_000_000)
        except urllib.error.HTTPError as e:
            try:
                message = json.loads(e.read())["error"]
            except Exception:
                message = "The marketplace had a problem. Try again later."
            error = MarketError(message)
            error.status = e.code
            raise error from e
        except (OSError, http.client.HTTPException) as e:  # HTTPException: an answer that isn't even HTTP
            raise MarketError("Couldn't reach the marketplace. Check your connection, then try again.") from e

    def _json(self, method, path, **kw):
        try:
            data = json.loads(self.request(method, path, **kw))
            assert isinstance(data, dict)
        except (ValueError, AssertionError) as e:
            raise MarketError("The marketplace sent an answer that makes no sense.") from e
        return data

    # reading
    @staticmethod
    def _pets(data, private=False):
        """The shared pets in an answer. Entries that make no sense are left out."""
        pets = []
        for p in data.get("pets") or []:
            try:
                seen = p.get("visibility", "friends" if private else "everyone")
                pets.append(SharedPet(str(p["id"]), clean_name(p["name"]), clean_name(p["species"]), str(p["version"]),
                                      str(p["creator"]), str(p["by"]), int(p["downloads"]), dict(p["config"]),
                                      pet_bio.clean(p.get("bio")), private,
                                      seen if isinstance(seen, str) else tuple(str(i) for i in seen)))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        return pets

    def shelf(self):
        """(shared pets, shared families), newest first. Entries that make no sense are left out."""
        data = self._json("GET", "/catalog")
        pets, families = self._pets(data), []
        for f in data.get("families") or []:
            try:
                families.append(SharedFamily(str(f["id"]), " ".join(str(f["name"]).split()), str(f["creator"]),
                                             str(f["by"]), tuple(str(i) for i in f["pets"])))
            except (KeyError, TypeError, ValueError):
                continue
        return pets, families

    def preview(self, pet):
        return self.request("GET", f"/thumb/{pet.id}/{pet.version}", auth=pet.private)

    def download(self, pet, catalogue, look=False):
        """A shared pet as a new arrival, cut and ready for catalogue.adopt(). Raises MarketError or BadSheet.
        look: only to see what it does; the server doesn't count it as a download."""
        data = self.request("GET", f"/sheet/{pet.id}/{pet.version}" + "?look=1" * look, auth=pet.private)
        came = {"id": pet.id, "version": pet.version, "creator": pet.creator, "by": pet.by}
        if pet.private:
            came["private"] = True
        draft = unpack(data, pet.name, pet.config, came, catalogue)
        if pet.bio:
            pet_bio.write(draft.folder, pet.bio)
        return draft

    # friends
    def friends(self):
        """What the server knows of you and your friends; None when it is one from before friends.
        Nothing is sent for someone who never used the marketplace: they have no key."""
        if not self.creator_id:
            return Friends()
        try:
            data = self._json("GET", "/friends", auth=True)
        except MarketError as e:
            if e.status == 404:
                return None
            raise

        def people(raw):
            found = []
            for f in raw if isinstance(raw, list) else []:
                if isinstance(f, dict) and re.fullmatch(r"[0-9a-f]{32}", str(f.get("id"))):
                    found.append(Friend(f["id"], pet_bio.one_line(str(f.get("name")), 30) or "Someone"))
            return tuple(found)
        asked = data.get("asked")
        return Friends(friend_code(data.get("code") or ""), people(data.get("friends")), people(data.get("requests")),
                       asked if isinstance(asked, int) else 0, tuple(self._pets(data, private=True)))

    def _friends_post(self, path, **body):
        return self._json("POST", path, body=json.dumps(body).encode(), content_type="application/json", auth=True)

    def new_code(self):
        """Your first friend code, or a new one in place of it."""
        try:
            self._friends_post("/friends/code", name=self.name)
        except MarketError as e:
            if e.status == 404:  # a server from before friends
                raise MarketError("Friends aren't available yet. Try again later.") from e
            raise

    def ask(self, code):
        """Asks whoever has this code to be friends. True when they had asked you: you are friends now."""
        code = friend_code(code)
        if not code:
            raise MarketError("A friend code is 10 letters and digits, like K7MPQ-3XWRT.")
        return self._friends_post("/friends", code=code, name=self.name).get("friends") is True

    def accept(self, friend):
        self._friends_post(f"/friends/{friend.id}")

    def drop(self, friend):
        """Declines a request, or removes a friend."""
        self.request("DELETE", f"/friends/{friend.id}", auth=True)

    # what is new from them. "p:" a pet's listing, "r:" who asks
    def _ids(self, pref):
        try:
            return {i for i in json.loads(str(self.prefs.value(pref, "[]"))) if isinstance(i, str)}
        except (ValueError, TypeError):
            return set()

    def _remember(self, pref, found):
        """Adds what is there now. Someone who asks again after an answer counts as new."""
        kept = {i for i in self._ids(pref) if i.startswith("p:")}
        now = {"r:" + f.id for f in found.requests} | {"p:" + p.id for p in found.pets}
        self.prefs.setValue(pref, json.dumps(sorted(kept | now)))

    def _from_friends(self, found, have):
        """Their private pets that you don't have. have: the listings you do."""
        return [p for p in found.pets if p.creator != self.creator_id and p.id not in have]

    @property
    def has_friends(self):
        """Someone to ask the server about, as far as it last said: a friend, a request either way, or a code
        given out, which the first request comes from."""
        return bool(self.creator_id) and self.prefs.value("market/friends", False) in (True, "true")

    def news(self, found, have=()):
        """(requests, pets) not announced before; from now on they are, across restarts too."""
        told = self._ids("market/told")
        requests = [f for f in found.requests if "r:" + f.id not in told]
        pets = [p for p in self._from_friends(found, have) if "p:" + p.id not in told]
        self._remember("market/told", found)
        self.prefs.setValue("market/friends", bool(found.code or found.friends or found.requests or found.asked))
        return requests, pets

    def waiting(self, found, have=()):
        """(how many things wait for you, how many of them you haven't seen): requests wait for an answer, pets to be seen."""
        seen = self._ids("market/seen")
        pets = sum("p:" + p.id not in seen for p in self._from_friends(found, have))
        return len(found.requests) + pets, sum("r:" + f.id not in seen for f in found.requests) + pets

    def see(self, found):
        self._remember("market/seen", found)

    # sharing
    def comes_with_app(self, folder):
        """A pet that came with the app, now or in an older version, whatever it is called: known by its sprite sheet."""
        return bool(self.bundled) and sheet_hash(folder) in self.bundled

    def share_pet(self, folder, name, species, visibility=None):
        """Puts a pet on the marketplace, or updates it. visibility: "everyone", "friends" or a list of their ids;
        None: as it is now."""
        self._share_pet(folder, name, species, visibility)

    def check_yours(self, folder, name):
        """Raises MarketError unless this pet is yours to give, and you have a name to give it under.
        Returns its "from", when it is on the marketplace."""
        found = origin(folder)
        if found and found["creator"] != self.creator_id:
            raise MarketError(f"This pet is {found['by']}'s: only they can share it.")
        if not found and self.comes_with_app(folder):
            raise MarketError(f"{title_of(name)} came with the app, so it can't be shared.")
        if not self.name:
            raise MarketError("Give yourself a name first.")
        return found

    def _share_pet(self, folder, name, species, visibility=None):
        found = self.check_yours(folder, name)
        sheet, preview, config = pack(folder)
        meta = {"name": name, "species": species, "creator": self.name, "config": config,
                "bio": pet_bio.read(Path(folder)), "agreed": True}  # even with nothing to say: that clears the old one
        if found:
            meta["id"] = found["id"]
        if visibility is not None:
            meta["visibility"] = visibility
        self.key()
        body, content_type = multipart(meta, {"sheet": sheet, "thumb": preview})
        reply = self._json("POST", "/pets", body=body, content_type=content_type, auth=True)
        came = {"id": str(reply["id"]), "version": str(reply["version"]), "creator": self.creator_id, "by": self.name}
        if reply.get("private") is True:
            came["private"] = True
        set_origin(folder, came)
        return reply

    def share_family(self, name, members):
        """members: [(folder, pet name, species)]. Yours are shared with it; others' are listed as theirs."""
        if len(name.encode("utf-16-le")) > 60:  # the server's limit, counted as it does; before anything is sent
            raise MarketError("Give your family a name of 1 to 30 characters.")
        for folder, pet, _ in members:  # before anything is sent
            found = origin(folder)
            if found and not found["id"]:
                raise MarketError(f"{title_of(pet)} came as a file from {found['by']}, so it can't be shared. "
                                  "Take it out of the family first.")
            if found and found.get("private"):
                raise MarketError(f"{title_of(pet)} is only for friends, and a family is for everyone. "
                                  "Take it out of the family first.")
            if not found and self.comes_with_app(folder):
                raise MarketError(f"{title_of(pet)} came with the app, so it can't be shared. "
                                  "Take it out of the family first.")
        ids, mine = [], self.creator_id
        for folder, pet, species in members:
            found = origin(folder)
            if found and found["creator"] != mine:
                ids.append(found["id"])
            else:  # ponytail: sends every pet again; compare sheet hashes if families get big
                ids.append(str(self._share_pet(folder, pet, species)["id"]))
        body = json.dumps({"name": name, "creator": self.name, "pets": ids, "agreed": True}).encode()
        self._json("POST", "/families", body=body, content_type="application/json", auth=True)

    def unshare_pet(self, listing_id):
        self._unshare(f"/pets/{listing_id}")

    def unshare_family(self, listing_id):
        self._unshare(f"/families/{listing_id}")

    def _unshare(self, path):
        try:
            self.request("DELETE", path, auth=True)
        except MarketError as e:
            if e.status != 404:  # 404: gone already, from another computer or by the marketplace's owner
                raise
