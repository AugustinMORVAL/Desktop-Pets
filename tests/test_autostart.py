import plistlib
import subprocess
import sys

import pytest

import autostart


@pytest.fixture
def mac(tmp_path, monkeypatch):
    """A Mac with the app in Applications, and a home folder of its own."""
    monkeypatch.setattr(autostart, "IS_MAC", True)
    monkeypatch.setattr(autostart, "AVAILABLE", True)
    monkeypatch.setattr(autostart, "FROZEN", True)
    monkeypatch.setattr(autostart, "AGENT", tmp_path / "LaunchAgents" / "pets.plist")
    monkeypatch.setattr(sys, "executable", "/Applications/DesktopPets.app/Contents/MacOS/DesktopPets")
    return autostart.AGENT


def test_on_and_off(mac):
    assert not autostart.enabled()
    assert autostart.turn(True) == "" and autostart.enabled()
    agent = plistlib.loads(mac.read_bytes())
    assert agent["ProgramArguments"] == [sys.executable, "--background"] and agent["RunAtLoad"] is True
    assert autostart.turn(False) == "" and not autostart.enabled()
    assert autostart.turn(False) == ""  # already off


@pytest.mark.skipif(sys.platform != "darwin", reason="plutil is a Mac's")
def test_macos_can_read_the_agent(mac):
    autostart.turn(True)
    subprocess.run(["/usr/bin/plutil", "-lint", str(mac)], check=True, capture_output=True)


def test_it_follows_the_app_only_while_on(mac, monkeypatch):
    autostart.keep_up()
    assert not mac.exists()
    autostart.turn(True)
    monkeypatch.setattr(sys, "executable", "/Users/zoe/Apps/DesktopPets.app/Contents/MacOS/DesktopPets")
    autostart.keep_up()
    assert plistlib.loads(mac.read_bytes())["ProgramArguments"][0] == sys.executable


@pytest.mark.parametrize("place", ["/Volumes/Desktop Pets/DesktopPets.app/Contents/MacOS/DesktopPets",
                                   "/private/var/folders/x/AppTranslocation/1/d/DesktopPets.app/Contents/MacOS/DesktopPets"])
def test_an_app_that_will_not_stay_there_is_refused(mac, monkeypatch, place):
    autostart.turn(True)
    before = mac.read_bytes()
    monkeypatch.setattr(sys, "executable", place)
    assert "Applications" in autostart.turn(True)
    autostart.keep_up()
    assert mac.read_bytes() == before  # the copy in Applications still starts
    assert autostart.turn(False) == "" and not mac.exists()  # turning it off always works


def test_a_folder_that_cannot_be_written_says_so(mac):
    mac.parent.write_text("in the way")
    assert "didn't work" in autostart.turn(True)


def test_from_source_it_runs_the_script(monkeypatch):
    monkeypatch.setattr(autostart, "FROZEN", False)
    assert autostart.command()[1:] == [str(autostart.SCRIPT), "--background"] and autostart.SCRIPT.is_file()
