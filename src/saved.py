"""Lists of things the user typed, kept in the app's settings on this computer: never sent, never logged.
No Qt here (docs/adr/0001)."""
import json


def load(store, key, make):
    """What was saved, as a list of make(dict). What can't be read is left out, the rest is there; then the whole value is
    also put aside under `<key>_damaged`, so that the next save loses nothing."""
    text = store.value(key)
    out, whole = [], True
    try:
        raw = json.loads(text or "[]")
        whole = isinstance(raw, list)
    except (TypeError, ValueError):
        raw, whole = [], False
    for item in raw if whole else []:
        try:
            out.append(make(item))
        except (TypeError, ValueError, KeyError, AttributeError, OverflowError, OSError):
            whole = False
    if not whole:
        store.setValue(f"{key}_damaged", str(text))
        store.sync()
    return out


def save(store, key, items):
    """items: dataclass objects."""
    store.setValue(key, json.dumps([vars(i) for i in items]))
    store.sync()  # to the disk now, not in a while


def words_of(raw, longest):
    """The text of a saved item; ValueError if it isn't one."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(raw)
    return raw[:longest]
