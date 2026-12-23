import hashlib
import io
import json
import sys

import pytest

import updater
from updater import Release


def answer(tag="v1.2.0", **extra):
    """What GitHub's latest-release endpoint says, as bytes, served by a fake fetch."""
    data = {"tag_name": tag, "html_url": f"https://github.com/o/r/releases/tag/{tag}", "draft": False,
            "prerelease": False,
            "assets": [{"name": "DesktopPets-Setup.exe", "browser_download_url": "https://dl/setup.exe", "size": 3},
                       {"name": "DesktopPets-mac.dmg", "browser_download_url": "https://dl/mac.dmg"}]}
    data.update(extra)
    body = json.dumps(data).encode()
    return lambda url: body


def offline(url):
    raise OSError("no network")


@pytest.mark.parametrize("text, want", [("v1.2.3", (1, 2, 3)), ("1.2", (1, 2, 0)), ("v2", (2, 0, 0)),
                                        (" 0.10.0 ", (0, 10, 0)), ("v1.2.3-beta", None), ("latest", None),
                                        ("", None), (None, None)])
def test_parse_version(text, want):
    assert updater.parse_version(text) == want


@pytest.mark.parametrize("latest, current, newer", [("v0.2.0", "0.1.0", True), ("v0.10.0", "0.9.0", True),
                                                    ("v1.0", "0.99.99", True), ("v0.1.0", "0.1.0", False),
                                                    ("v0.1", "0.1.0", False), ("v0.0.9", "0.1.0", False),
                                                    ("nonsense", "0.1.0", False), ("v0.2.0", "dev", False)])
def test_is_newer(latest, current, newer):
    assert updater.is_newer(latest, current) is newer


def test_a_newer_release_is_offered_with_this_platforms_installer():
    r = updater.check("0.1.0", "o/r", answer("v1.2.0"), "win32")
    assert r == Release("1.2.0", "https://github.com/o/r/releases/tag/v1.2.0", "https://dl/setup.exe",
                        "DesktopPets-Setup.exe", 3, None)
    assert updater.check("0.1.0", "o/r", answer("v1.2.0"), "darwin").asset_url == "https://dl/mac.dmg"


def test_the_same_or_an_older_release_is_not_offered():
    assert updater.check("1.2.0", "o/r", answer("v1.2.0"), "win32") is None
    assert updater.check("1.3.0", "o/r", answer("v1.2.0"), "win32") is None


def test_drafts_prereleases_and_odd_tags_are_ignored():
    assert updater.check("0.1.0", "o/r", answer(draft=True)) is None
    assert updater.check("0.1.0", "o/r", answer(prerelease=True)) is None
    assert updater.check("0.1.0", "o/r", answer("v2.0.0-rc1")) is None
    assert updater.check("0.1.0", "o/r", answer("nightly")) is None


@pytest.mark.parametrize("body", [b"", b"not json", b"[]", b"null", b'{"message": "Not Found"}', b"\xff\xfe"])
def test_malformed_answers_mean_no_update(body):
    assert updater.check("0.1.0", "o/r", lambda url: body) is None


def test_network_failure_means_no_update():
    assert updater.latest_release("o/r", offline) is None
    assert updater.check("0.1.0", "o/r", offline) is None


def test_a_release_without_this_platforms_installer_still_points_at_its_page():
    r = updater.check("0.1.0", "o/r", answer(assets=[{"name": "notes.txt", "browser_download_url": "x"}]), "win32")
    assert r.version == "1.2.0" and r.asset_url is None and r.page.endswith("/v1.2.0")
    assert updater.check("0.1.0", "o/r", answer(assets=None), "linux").asset_url is None


def test_the_check_asks_githubs_latest_release_of_the_repo():
    asked = []
    updater.latest_release("me/app", lambda url: asked.append(url) or b"{}")
    assert asked == ["https://api.github.com/repos/me/app/releases/latest"]


def test_digest_is_kept_for_checking_the_download():
    assets = [{"name": "DesktopPets-Setup.exe", "browser_download_url": "u", "digest": "sha256:ABC"}]
    assert updater.check("0.1.0", "o/r", answer(assets=assets), "win32").sha256 == "abc"


def test_only_the_built_windows_app_installs_itself():
    with_exe = Release("1.0.0", "p", "u", "DesktopPets-Setup.exe")
    without = Release("1.0.0", "p", None, None)
    assert updater.can_self_install(with_exe, "win32", frozen=True)
    assert not updater.can_self_install(with_exe, "win32", frozen=False)  # running from source
    assert not updater.can_self_install(with_exe, "darwin", frozen=True)  # Mac: the release page
    assert not updater.can_self_install(with_exe, "linux", frozen=True)
    assert not updater.can_self_install(without, "win32", frozen=True)


class Response(io.BytesIO):
    @property
    def headers(self):
        return {"Content-Length": str(len(self.getvalue()))}


def test_download_saves_the_installer_and_reports_progress(tmp_path):
    body = b"abcdef"
    release = Release("1.0.0", "p", "https://dl/setup.exe", "DesktopPets-Setup.exe", 6,
                      hashlib.sha256(body).hexdigest())
    seen = []
    path = updater.download(release, lambda d, t: seen.append((d, t)), lambda url: Response(body), tmp_path)
    assert path == tmp_path / "DesktopPets-Setup.exe" and path.read_bytes() == body
    assert seen[-1] == (6, 6)


def test_a_broken_download_leaves_nothing(tmp_path):
    def cut(url):
        raise OSError("connection reset")
    release = Release("1.0.0", "p", "https://dl/setup.exe", "DesktopPets-Setup.exe")
    assert updater.download(release, None, cut, tmp_path) is None
    short = Release("1.0.0", "p", "https://dl/setup.exe", "DesktopPets-Setup.exe", 100)
    assert updater.download(short, None, lambda url: Response(b"abc"), tmp_path) is None
    altered = Release("1.0.0", "p", "https://dl/setup.exe", "DesktopPets-Setup.exe", None, "0" * 64)
    assert updater.download(altered, None, lambda url: Response(b"abc"), tmp_path) is None
    assert not any(tmp_path.iterdir())
    assert updater.download(Release("1.0.0", "p", None, None), opener=cut, folder=tmp_path) is None


def test_the_installer_runs_silently_on_its_own(tmp_path):
    calls = []
    assert updater.launch_installer(tmp_path / "setup.exe", lambda cmd, **kw: calls.append((cmd, kw)))
    cmd, kw = calls[0]
    assert cmd == [str(tmp_path / "setup.exe"), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
    assert kw["close_fds"]

    def refuse(cmd, **kw):
        raise OSError("blocked")
    assert updater.launch_installer(tmp_path / "setup.exe", refuse) is False


@pytest.mark.skipif(sys.platform != "darwin", reason="the Mac's certificate file")
def test_on_a_mac_certificates_are_found_where_the_built_app_has_none(monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", "/nowhere")  # what the built app sees on a Mac without python.org's Python
    monkeypatch.setenv("SSL_CERT_DIR", "/nowhere")
    seen = []
    monkeypatch.setattr(updater.urllib.request, "urlopen", lambda request, **kw: seen.append(kw["context"]))
    updater.urlopen("https://example.invalid", 1)
    assert seen[0].cert_store_stats()["x509_ca"] > 0
