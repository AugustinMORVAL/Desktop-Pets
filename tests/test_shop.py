import pytest

from shop import Family, FamilyError, Shop

ROSTER = [("cat", "cat"), ("golden", "dog"), ("puppy", "dog"), ("chow", "dog"), ("pony", "pony")]


class DictStore(dict):
    """QSettings' interface, saving str(v) like a string-only backend (Windows registry, INI)."""
    def value(self, key, default=None):
        return self.get(key, default)

    def setValue(self, key, v):
        self[key] = str(v)

    def remove(self, key):
        self.pop(key, None)

    def sync(self):
        pass


class FakeStage:
    def __init__(self):
        self.out, self.calls = set(), []
        self.exercises = self.ended = self.said = self.lasts = self.shown = None

    def let_out(self, pet, size, chase, pace):
        self.out.add(pet)
        self.calls.append(("let_out", pet, size, chase, pace))

    def bring_home(self, pet):
        self.out.remove(pet)
        self.calls.append(("bring_home", pet))

    def configure(self, pet, size, chase, pace):
        self.calls.append(("configure", pet, size, chase, pace))

    def perform(self, pet, action):
        self.calls.append(("perform", pet, action))
        if self.exercises and pet == self.exercises[0]:
            self.exercises = None
            self.ended(False)

    def exercise(self, pet, kind, ended):
        self.exercises, self.ended = (pet, kind), ended

    def arrive(self):
        """The exercise goes to its end."""
        self.exercises = None
        self.ended(True)

    def say(self, pet, text, choices=(), lasts=None, show=None):
        self.said, self.lasts, self.choices, self.shown = (pet, text), lasts, dict(choices), show

    def tuck(self, pet):
        self.tucked = pet

    def rename(self, old, new):
        self.out.remove(old)
        self.out.add(new)

    def redraw(self, pet):
        self.calls.append(("redraw", pet))


def shop(store=None, roster=ROSTER, active=""):
    store = DictStore(active=active) if store is None else store
    stage = FakeStage()
    return Shop(roster, store, stage), store, stage


def dog(s):
    return next(sp for sp in s.species() if sp.name == "dog")


def test_species_group_pets_in_shelf_order():
    s, _, _ = shop(active="puppy")
    assert [(sp.name, sp.pets) for sp in s.species()] == [
        ("cat", ("cat",)), ("dog", ("golden", "puppy", "chow")), ("pony", ("pony",))]
    assert dog(s).out == ("puppy",) and s.species_of("chow") == "dog"


def test_toggle_lets_a_pet_out_or_brings_it_home():
    s, store, stage = shop()
    s.toggle("chow")
    assert stage.out == {"chow"} and store["active"] == "chow"
    s.toggle("chow")
    assert stage.out == set() and store["active"] == ""


def test_everyone_out_lets_every_pet_out():
    s, store, stage = shop(active="puppy")
    s.set_all(True)
    assert stage.out == {"cat", "golden", "puppy", "chow", "pony"}
    assert store["active"] == "cat,golden,puppy,chow,pony"  # shelf order
    s.set_all(False)
    assert stage.out == set() and store["active"] == ""


def test_old_lead_keys_are_dropped():
    s, store, _ = shop(DictStore(active="", **{"variant/dog": "chow"}))
    assert "variant/dog" not in store


def test_restore_drops_unknown_active_pets():
    s, store, stage = shop(active="ghost,pony,cat")
    assert stage.out == {"pony", "cat"} and s.out() == ["cat", "pony"]
    assert store["active"] == "cat,pony"


def test_first_launch_lets_the_first_pet_out():
    s, store, stage = shop(DictStore())
    assert stage.out == {"cat"}


def test_size_round_trips_string_store_and_reaches_pets_out():
    s, store, stage = shop(active="cat")
    s.set_size(0.6)
    assert store["scale"] == "0.6" and ("configure", "cat", 0.6, True, "balanced") in stage.calls
    again, _, stage = shop(store)
    assert again.size == 0.6
    again.toggle("pony")
    assert ("let_out", "pony", 0.6, True, "balanced") in stage.calls


def test_chase_false_string_is_false():
    s, store, stage = shop(DictStore(active="cat", chase="false"))
    assert s.chase is False and stage.calls[0] == ("let_out", "cat", 0.45, False, "balanced")
    s.set_chase(True)
    assert store["chase"] == "true" and ("configure", "cat", 0.45, True, "balanced") in stage.calls


def test_pace_is_saved_and_leaves_chase_as_it_was():
    s, store, stage = shop(active="cat")
    assert s.pace == "balanced"
    s.set_pace("calm")
    assert store["pace"] == "calm" and stage.calls[-1] == ("configure", "cat", 0.45, True, "calm")
    assert s.chase is True and "chase" not in store
    again, _, stage = shop(store)
    assert again.pace == "calm" and stage.calls[0] == ("let_out", "cat", 0.45, True, "calm")


@pytest.mark.parametrize("stored", ["hyper", "", ["calm", "playful"]])
def test_unknown_pace_is_balanced(stored):
    assert shop(DictStore(pace=stored))[0].pace == "balanced"


def test_someone_new_starts_calm_and_stays_so():
    s, store, stage = shop(DictStore())
    assert s.pace == "calm" and stage.calls[0][-1] == "calm"
    assert shop(store)[0].pace == "calm"


def test_whoever_used_the_app_before_keeps_balanced():
    for active in ("cat", ""):  # everyone home is still someone who used it
        s, store, _ = shop(DictStore(active=active))
        assert s.pace == "balanced" and shop(store)[0].pace == "balanced"


def test_less_motion_keeps_pets_in_their_place_unless_turned_off():
    s, store, stage = shop(active="cat")
    s.set_reduced(True)
    assert s.less_motion and stage.calls[-1][-1] == "still" and s.pace == "balanced"
    s.set_asleep(True)
    assert stage.calls[-1][-1] == "asleep"
    s.set_asleep(False)
    s.set_follow_motion(False)
    assert not s.less_motion and stage.calls[-1][-1] == "balanced"
    stage = FakeStage()
    assert Shop(ROSTER, store, stage, reduced=True).follow_motion is False and stage.calls[0][-1] == "balanced"


def test_a_pet_on_the_cushion_is_not_on_the_screen():
    s, _, stage = shop(active="cat,pony")
    s.tuck("cat")
    assert stage.tucked == "cat" and s.on_screen() == ["pony"] and s.out() == ["cat", "pony"]


def test_interact_with_nobody_on_the_screen_brings_one_out_already_on_the_ground():
    s, _, stage = shop()
    s.interact("play")
    assert s.out() == ["cat"] and stage.calls == [("let_out", "cat", 0.45, True, "still"),
                                                  ("configure", "cat", 0.45, True, "balanced"), ("perform", "cat", "play")]
    s, _, stage = shop(active="cat")
    s.tuck("cat")  # on the cushion: not on the screen
    s.interact("play")
    assert s.out() == ["cat", "golden"] and not s.hushed
    s, _, _ = shop(roster=[])
    s.interact("play")
    assert s.out() == []


def test_interact_reaches_every_pet_out():
    s, _, stage = shop(active="cat,pony")
    s.interact("treat")
    assert [c for c in stage.calls if c[0] == "perform"] == [("perform", "cat", "treat"), ("perform", "pony", "treat")]


def test_family_holds_any_pets_once_and_survives_restart():
    s, store, _ = shop()
    assert s.create_family("  Morning   crew ", ["cat", "chow", "cat", "ghost"]) == "Morning crew"
    s.set_member("Morning crew", "pony", True)
    s.set_member("Morning crew", "pony", True)
    again, _, _ = shop(store)
    assert again.families() == [Family("Morning crew", ("cat", "chow", "pony"))]
    assert again.families_of("chow") == ["Morning crew"]


def test_a_pet_can_be_in_several_families():
    s, _, _ = shop()
    s.create_family("Dogs", ["golden", "puppy"])
    s.create_family("Small", ["puppy", "cat"])
    assert s.families_of("puppy") == ["Dogs", "Small"]


def test_family_names_must_be_given_and_unique():
    s, _, _ = shop()
    s.create_family("Dogs")
    with pytest.raises(FamilyError):
        s.create_family("   ")
    with pytest.raises(FamilyError):
        s.create_family("dogs")
    s.create_family("Cats")
    with pytest.raises(FamilyError):
        s.rename_family("Cats", "DOGS")
    assert s.rename_family("Dogs", "dogs") == "dogs"  # its own name, another case
    assert [f.name for f in s.families()] == ["dogs", "Cats"]


def test_letting_a_family_out_brings_everyone_else_home():
    s, store, stage = shop(active="cat,pony")
    s.create_family("Dogs", ["golden", "chow"])
    s.let_out_family("Dogs")
    assert stage.out == {"golden", "chow"} and s.family_is_out("Dogs")
    assert ("bring_home", "cat") in stage.calls and store["active"] == "golden,chow"


def test_letting_out_a_family_already_out_brings_it_home():
    s, _, stage = shop()
    s.create_family("Dogs", ["golden", "chow"])
    s.let_out_family("Dogs")
    s.let_out_family("Dogs")
    assert stage.out == set()


def test_a_family_is_not_out_when_others_are_out_too():
    s, _, _ = shop()
    s.create_family("Dogs", ["golden"])
    s.let_out_family("Dogs")
    s.toggle("cat")
    assert not s.family_is_out("Dogs")
    s.let_out_family("Dogs")  # back to exactly the family
    assert s.out() == ["golden"]


def test_renamed_pet_stays_in_its_families_and_removed_pet_leaves_them():
    s, store, _ = shop()
    s.create_family("Dogs", ["golden", "chow"])
    s.rename("chow", "fluffy", "dog")
    assert s.family("Dogs").pets == ("golden", "fluffy")
    s.remove("golden")
    s.remove("fluffy")
    again, _, _ = shop(store)
    assert again.family("Dogs").pets == ()  # emptied, not gone


def test_deleting_a_family_leaves_its_pets_as_they_are():
    s, _, stage = shop()
    s.create_family("Dogs", ["golden"])
    s.let_out_family("Dogs")
    s.delete_family("Dogs")
    assert s.families() == [] and stage.out == {"golden"}


def test_broken_families_key_is_ignored():
    s, _, _ = shop(DictStore(active="", families="not json"))
    assert s.families() == []


def test_add_lets_the_new_pet_out():
    s, _, stage = shop()
    s.add("fox", "dog")
    assert stage.out == {"fox"} and dog(s).pets[-1] == "fox"


def test_rename_lone_pet_moves_its_species_and_keeps_it_out():
    s, store, stage = shop(active="cat")
    s.rename("cat", "kitty", "kitty")
    assert stage.out == {"kitty"} and store["active"] == "kitty"
    assert s.species()[0].name == "kitty"


def test_subscribers_hear_each_command_until_unsubscribed():
    s, _, _ = shop()
    heard = []
    stop = s.subscribe(lambda: heard.append(s.out()))
    s.toggle("cat")
    s.set_all(False)
    stop()
    s.toggle("cat")
    assert heard == [["cat"], []]


def test_redraw_reaches_the_screen_and_tells_subscribers_which_pet():
    s, _, stage = shop(active="cat")
    seen = []
    s.subscribe(lambda: seen.append(s.redrawn))
    s.redraw("cat")
    s.redraw("pony")  # at home: nothing on screen to redraw
    assert [c for c in stage.calls if c[0] == "redraw"] == [("redraw", "cat")]
    assert seen == ["cat", "pony"] and s.redrawn is None
