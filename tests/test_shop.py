from shop import Shop

ROSTER = [("cat", "cat"), ("golden", "dog"), ("puppy", "dog"), ("chow", "dog"), ("pony", "pony")]


class DictStore(dict):
    """QSettings' interface, saving str(v) like a string-only backend (Windows registry, INI)."""
    def value(self, key, default=None):
        return self.get(key, default)

    def setValue(self, key, v):
        self[key] = str(v)

    def remove(self, key):
        self.pop(key, None)


class FakeStage:
    def __init__(self):
        self.out, self.calls = set(), []

    def let_out(self, pet, size, chase):
        self.out.add(pet)
        self.calls.append(("let_out", pet, size, chase))

    def bring_home(self, pet):
        self.out.remove(pet)
        self.calls.append(("bring_home", pet))

    def configure(self, pet, size, chase):
        self.calls.append(("configure", pet, size, chase))

    def perform(self, pet, action):
        self.calls.append(("perform", pet, action))

    def rename(self, old, new):
        self.out.remove(old)
        self.out.add(new)


def shop(store=None, roster=ROSTER, active=""):
    store = DictStore(active=active) if store is None else store
    stage = FakeStage()
    return Shop(roster, store, stage), store, stage


def dog(s):
    return s.family("dog")


def test_toggle_family_lets_out_lead_when_none_out():
    s, store, stage = shop()
    s.toggle("dog")
    assert stage.out == {"golden"} and store["active"] == "golden"


def test_toggle_family_brings_every_variant_home_when_any_out():
    s, store, stage = shop(active="puppy,chow,cat")
    s.toggle("dog")
    assert stage.out == {"cat"} and store["active"] == "cat"


def test_letting_out_variant_makes_it_lead_across_restart():
    s, store, _ = shop()
    s.toggle("dog", "chow")
    assert dog(s).lead == "chow"
    s.toggle("dog", "chow")  # home again: still the lead
    again, _, stage = shop(store)
    assert dog(again).lead == "chow" and dog(again).shown == "chow"
    again.toggle("dog")
    assert stage.out == {"chow"}


def test_everyone_out_skips_families_already_partly_out():
    s, store, stage = shop(active="puppy")
    s.set_all(True)
    assert stage.out == {"cat", "puppy", "pony"}
    assert store["active"] == "cat,puppy,pony"  # shelf order
    assert dog(s).shown == "puppy"
    s.set_all(False)
    assert stage.out == set() and store["active"] == ""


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
    assert store["scale"] == "0.6" and ("configure", "cat", 0.6, True) in stage.calls
    again, _, stage = shop(store)
    assert again.size == 0.6
    again.toggle("pony")
    assert ("let_out", "pony", 0.6, True) in stage.calls


def test_chase_false_string_is_false():
    s, store, stage = shop(DictStore(active="cat", chase="false"))
    assert s.chase is False and stage.calls[0] == ("let_out", "cat", 0.45, False)
    s.set_chase(True)
    assert store["chase"] == "true" and ("configure", "cat", 0.45, True) in stage.calls


def test_interact_reaches_every_pet_out():
    s, _, stage = shop(active="cat,pony")
    s.interact("treat")
    assert [c for c in stage.calls if c[0] == "perform"] == [("perform", "cat", "treat"), ("perform", "pony", "treat")]


def test_remove_lead_promotes_first_variant_and_last_removal_drops_family():
    s, store, stage = shop(active="chow")
    s.toggle("dog", "chow")
    s.toggle("dog", "chow")
    assert dog(s).lead == "chow"
    s.toggle("dog", "chow")
    s.remove("chow")
    assert "chow" not in stage.out and dog(s).lead == "golden" and store["variant/dog"] == "golden"
    s.remove("golden")
    s.remove("puppy")
    assert s.family("dog") is None and "variant/dog" not in store
    assert [f.name for f in s.families()] == ["cat", "pony"]


def test_add_lets_the_new_pet_out_as_lead():
    s, store, stage = shop()
    s.add("fox", "dog")
    assert stage.out == {"fox"} and dog(s).lead == "fox" and dog(s).variants[-1] == "fox"


def test_rename_lone_pet_moves_its_family_and_keeps_it_out():
    s, store, stage = shop(active="cat")
    s.toggle("cat", "cat")
    s.toggle("cat", "cat")
    assert store["variant/cat"] == "cat"
    s.rename("cat", "kitty", "kitty")
    assert stage.out == {"kitty"} and store["active"] == "kitty"
    assert store["variant/kitty"] == "kitty" and "variant/cat" not in store
    assert [f.name for f in s.families()][0] == "kitty"


def test_rename_family_founder_keeps_family():
    roster = [("dog", "dog"), ("puppy", "dog")]
    s, store, _ = shop(roster=roster)
    s.rename("dog", "rex", "dog")
    assert s.family("dog").variants == ("rex", "puppy") and s.family("dog").lead == "rex"


def test_subscribers_hear_each_command_until_unsubscribed():
    s, _, _ = shop()
    heard = []
    stop = s.subscribe(lambda: heard.append(s.out()))
    s.toggle("cat")
    s.set_all(False)
    stop()
    s.toggle("cat")
    assert heard == [["cat"], []]
