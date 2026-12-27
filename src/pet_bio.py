"""What a pet's maker says about it on its card: a short bio, its character, its favourite thing. Kept in pet.json under
"bio", and carried by a pet file. Qt-free (docs/adr/0001). It may come from someone else: clean() what is read."""
import json

import extract_frames

FIELDS = {"text": 140, "character": 60, "likes": 60}  # the most characters each can have


def one_line(text, limit):
    """Text typed by someone, without line breaks or characters that don't show (which can disguise the others)."""
    shown = "".join(c if c.isprintable() or c == "\u200d" else " " for c in text)  # U+200D: joins emoji
    return " ".join(shown.split())[:limit].strip()


def clean(raw):
    """The fields that say something, as they can be shown; {} when there are none."""
    raw = raw if isinstance(raw, dict) else {}
    found = {k: one_line(raw[k], limit) for k, limit in FIELDS.items() if isinstance(raw.get(k), str)}
    return {k: v for k, v in found.items() if v}


def read(folder):
    try:
        return clean(extract_frames.config(folder).get("bio"))
    except (OSError, ValueError, AttributeError):
        return {}


def write(folder, bio):
    """Keeps the rest of pet.json; with nothing left to say, the file goes."""
    conf = extract_frames.config(folder)
    conf.pop("bio", None)
    if bio := clean(bio):
        conf["bio"] = bio
    if conf:
        (folder / "pet.json").write_text(json.dumps(conf))
    else:
        (folder / "pet.json").unlink(missing_ok=True)
