import shutil

from catalogue import seed


def bundle_of(tmp_path, *names):
    """Each name is its own species; "dog/rex" puts rex in the dog species."""
    bundle = tmp_path / "bundle"
    for n in names:
        folder = bundle / (n if "/" in n else f"{n}/{n}")
        folder.mkdir(parents=True)
        (folder / "sheet.png").write_bytes(folder.name.encode())
    return bundle


def test_seed_copies_bundled_pets_into_empty_target(tmp_path):
    bundle, target = bundle_of(tmp_path, "cat", "dog"), tmp_path / "app" / "pets"
    seed(bundle, target)
    assert sorted(p.name for p in target.iterdir() if p.is_dir()) == ["cat", "dog"]
    assert (target / "dog" / "dog" / "sheet.png").read_bytes() == b"dog"


def test_seed_does_not_restore_a_removed_pet(tmp_path):
    bundle, target = bundle_of(tmp_path, "cat", "dog"), tmp_path / "pets"
    seed(bundle, target)
    shutil.rmtree(target / "cat")
    seed(bundle, target)
    assert not (target / "cat").exists()


def test_seed_adds_a_pet_new_to_the_bundle(tmp_path):
    bundle, target = bundle_of(tmp_path, "cat"), tmp_path / "pets"
    seed(bundle, target)
    (target / "cat" / "cat" / "sheet.png").write_bytes(b"mine")  # the user's own changes stay
    bundle_of(tmp_path, "dog/fox")
    seed(bundle, target)
    assert (target / "dog" / "fox").is_dir()
    assert (target / "cat" / "cat" / "sheet.png").read_bytes() == b"mine"


def test_seed_keeps_a_user_pet_with_a_bundled_name(tmp_path):
    bundle, target = bundle_of(tmp_path, "fox"), tmp_path / "pets"
    (target / "mine" / "fox").mkdir(parents=True)  # same name, another species
    (target / "mine" / "fox" / "sheet.png").write_bytes(b"mine")
    seed(bundle, target)
    assert (target / "mine" / "fox" / "sheet.png").read_bytes() == b"mine" and not (target / "fox").exists()


def test_seed_moves_a_flat_target_into_species_folders_first(tmp_path):
    bundle, target = bundle_of(tmp_path, "cat"), tmp_path / "pets"
    seed(bundle, target)
    shutil.move(target / "cat" / "cat", tmp_path / "old")  # as an older version left it: pets/cat/
    shutil.rmtree(target / "cat")
    shutil.move(tmp_path / "old", target / "cat")
    seed(bundle, target)
    assert (target / "cat" / "cat" / "sheet.png").read_bytes() == b"cat"
