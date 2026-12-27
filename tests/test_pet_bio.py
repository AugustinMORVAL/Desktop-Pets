import json

import pet_bio
from pet_life import SCREEN_FPS, card_frame


def test_a_bio_is_kept_beside_the_rest(tmp_path):
    (tmp_path / "pet.json").write_text(json.dumps({"flip": "all"}))
    pet_bio.write(tmp_path, {"text": "  Steals\nsocks ", "character": "", "likes": "naps"})
    assert pet_bio.read(tmp_path) == {"text": "Steals socks", "likes": "naps"}
    pet_bio.write(tmp_path, {})
    assert json.loads((tmp_path / "pet.json").read_text()) == {"flip": "all"}


def test_nothing_to_say_leaves_no_file(tmp_path):
    assert pet_bio.read(tmp_path) == {}
    pet_bio.write(tmp_path, {"text": "hi"})
    pet_bio.write(tmp_path, {"text": " "})
    assert not (tmp_path / "pet.json").exists()


def test_what_someone_else_wrote_is_cleaned():
    assert pet_bio.clean([1]) == pet_bio.clean({"text": 3, "other": "x"}) == {}
    found = pet_bio.clean({"text": "a\u202eb" + "c" * 500, "likes": "\U0001f469\u200d\U0001f680"})
    assert found["text"].startswith("a b") and len(found["text"]) == 140
    assert found["likes"] == "\U0001f469\u200d\U0001f680"  # an emoji made of two stays whole


def test_a_pet_asked_to_sit_or_sleep_stays_so():
    assert [card_frame("walk", t / 10) for t in range(8)] == [0, 1, 2, 3, 4, 5, 0, 1]
    assert card_frame("sit", 0) == 0 and {card_frame("sit", t) for t in (1, 5, 60)} == {5}
    down = 6 / SCREEN_FPS["sleep"]
    assert card_frame("sleep", 0.3) == 1 and {card_frame("sleep", down + t / 4) for t in range(40)} == {3, 4, 5}
