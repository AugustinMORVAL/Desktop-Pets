import json

from notes import LONGEST, MOST, MOST_UP, Note, Notes, beside, free_spot, on_a_screen
from test_shop import DictStore

SCREEN = (0, 0, 1000, 800)


def test_a_note_stays_where_it_was_left_until_thrown_away():
    store = DictStore()
    notes = Notes(store)
    n = notes.write("  wifi:   <b>blue</b> door \n\n", "mint")
    notes.move(n, 40, 50)
    notes.fold(n)
    n, = Notes(store).all
    assert (n.text, n.paper, n.x, n.y, n.folded, n.up) == ("wifi: <b>blue</b> door", "mint", 40, 50, True, True)
    notes = Notes(store)
    n = notes.all[0]
    notes.take_down(n)
    assert not Notes(store).up() and Notes(store).all
    assert notes.put_up(n) and (n.x, n.y) == (40, 50) and not n.folded
    notes.throw_away(n)
    assert not Notes(store).all
    notes.undo()
    assert Notes(store).up()[0].text == n.text


def test_no_words_no_note_and_an_emptied_one_keeps_its_words():
    notes = Notes(DictStore())
    assert notes.write(" \n ", "rose") is None and not notes.all
    n = notes.write("a\nb", "rose")
    assert n.text == "a\nb" and notes.write("  ", "sky", n) is None and (n.text, n.paper) == ("a\nb", "rose")
    assert len(notes.write("x" * 500, "rose", n).text) == LONGEST


def test_five_at_once():
    store = DictStore()
    notes = Notes(store)
    for i in range(MOST_UP):
        assert notes.write(str(i), "butter")
    assert notes.write("one more", "butter") is None
    down = notes.all[0]
    notes.take_down(down)
    assert notes.write("one more", "butter") and not notes.put_up(down) and not down.up
    notes.throw_away(notes.all[1])
    notes.put_up(down)
    notes.undo()  # no room left: it is in the list
    assert len(notes.up()) == MOST_UP and len(notes.all) == MOST_UP + 1
    store["notes"] = json.dumps([{"text": str(i), "up": True} for i in range(9)])
    assert len(Notes(store).up()) == MOST_UP and len(Notes(store).all) == 9
    store["notes"] = json.dumps([{"text": str(i), "up": False} for i in range(MOST)])
    assert Notes(store).write("too many", "butter") is None


def test_hidden_for_a_call_and_still_so_after_a_restart():
    store = DictStore()
    notes = Notes(store)
    notes.write("private", "butter")
    notes.hide(True)
    assert Notes(store).hidden and Notes(store).up()
    down = notes.write("written during the call", "butter")
    notes.take_down(down)
    notes.put_up(down)
    assert notes.hidden  # a new one never shows the others
    notes.hide(False)
    assert not Notes(store).hidden


def test_a_broken_one_takes_nothing_else_with_it():
    good = {"text": "ok", "paper": "sky", "x": 3, "y": 4, "up": True}
    raw = json.dumps([good, 7, {"paper": "sky"}, {"text": ""}, {"text": "odd", "paper": ["?"], "x": "a", "up": 1}])
    store = DictStore(notes=raw)
    assert [(n.text, n.paper, n.x, n.up) for n in Notes(store).all] == [("ok", "sky", 3, True), ("odd", "butter", None, False)]
    assert store["notes_damaged"] == raw
    for v in ("nope", "{}", "3", '["'):
        store = DictStore(notes=v)
        assert Notes(store).all == [] and store["notes_damaged"] == v
        assert Notes(store).write("new", "butter") and store["notes_damaged"] == v


def test_back_on_a_screen_if_its_own_is_gone():
    left, right = (0, 0, 1000, 800), (1000, 0, 1000, 800)
    box = (1500, 300, 180, 120)
    assert on_a_screen(box, [left, right]) == (1500, 300)
    assert on_a_screen(box, [left]) == (820, 300)
    assert on_a_screen((-50, 790, 180, 120), [left]) == (0, 680)
    assert on_a_screen((0, 0, 180, 900), [left]) == (0, 0)  # taller than the screen: its top is in sight


def test_a_new_one_covers_no_other():
    taken = []
    for _ in range(MOST_UP * 3):
        spot = free_spot((180, 200), taken, SCREEN)
        box = (*spot, 180, 200)
        assert on_a_screen(box, [SCREEN]) == spot
        assert not any(box[0] < b[0] + b[2] and b[0] < box[0] + 180 and box[1] < b[1] + b[3] and b[1] < box[1] + 200
                       for b in taken)
        taken.append(box)
    assert free_spot((180, 200), [(0, 0, 1000, 800)], SCREEN) == (806, 14)


def test_a_note_is_itself_only():
    assert Note("a") != Note("a")  # two with the same words are two notes


def test_a_pet_beside_a_note():
    notes = [(500, 600, 180, 150)]
    assert beside((430, 700, 60, 60), notes) and beside((700, 700, 60, 60), notes)
    assert not beside((560, 700, 60, 60), notes) and not beside((300, 700, 60, 60), notes)
    assert not beside((430, 400, 60, 60), notes) and not beside((430, 700, 60, 60), [])
