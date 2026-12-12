import make_icon


def ico_sizes(path):
    from PIL import Image
    with Image.open(path) as im:
        return set(im.info["sizes"])


def test_icon_holds_every_size(tmp_path):
    ico = make_icon.make_icon(tmp_path / "out" / "app.ico")
    assert ico_sizes(ico) == {(s, s) for s in make_icon.SIZES}


def test_committed_icon_holds_every_size():
    """The app and build_exe.bat load assets/icon.ico: re-run make_icon after changing the drawing."""
    committed = make_icon.OUT
    assert committed.is_file(), "run python src/make_icon.py"
    assert ico_sizes(committed) == {(s, s) for s in make_icon.SIZES}
