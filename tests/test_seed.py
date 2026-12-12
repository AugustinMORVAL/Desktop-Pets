import shutil

from catalogue import seed


def bundle_of(tmp_path, *names):
    bundle = tmp_path / "bundle"
    for n in names:
        (bundle / n).mkdir(parents=True)
        (bundle / n / "sheet.png").write_bytes(n.encode())
    return bundle


def test_seed_copies_bundled_pets_into_empty_target(tmp_path):
    bundle, target = bundle_of(tmp_path, "cat", "dog"), tmp_path / "app" / "pets"
    seed(bundle, target)
    assert sorted(p.name for p in target.iterdir() if p.is_dir()) == ["cat", "dog"]
    assert (target / "dog" / "sheet.png").read_bytes() == b"dog"


def test_seed_does_not_restore_a_removed_pet(tmp_path):
    bundle, target = bundle_of(tmp_path, "cat", "dog"), tmp_path / "pets"
    seed(bundle, target)
    shutil.rmtree(target / "cat")
    seed(bundle, target)
    assert not (target / "cat").exists()


def test_seed_adds_a_pet_new_to_the_bundle(tmp_path):
    bundle, target = bundle_of(tmp_path, "cat"), tmp_path / "pets"
    seed(bundle, target)
    (target / "cat" / "sheet.png").write_bytes(b"mine")  # the user's own changes stay
    (bundle / "fox").mkdir()
    seed(bundle, target)
    assert (target / "fox").is_dir()
    assert (target / "cat" / "sheet.png").read_bytes() == b"mine"


def test_seed_keeps_a_user_pet_with_a_bundled_name(tmp_path):
    bundle, target = bundle_of(tmp_path, "fox"), tmp_path / "pets"
    (target / "fox").mkdir(parents=True)
    (target / "fox" / "sheet.png").write_bytes(b"mine")
    seed(bundle, target)
    assert (target / "fox" / "sheet.png").read_bytes() == b"mine"
