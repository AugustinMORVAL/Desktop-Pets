"""Updates: is there a newer release on GitHub, and getting its installer. Qt-free and stdlib only (docs/adr/0001).

A release is the tag v<version> on the project's GitHub page, with the installers as assets. Nothing here raises
on a network or format problem: the answer is None and the app carries on as it is. The network is reached only
through `fetch` / `opener`, so tests pass their own.
"""
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from version import REPO, __version__

API = "https://api.github.com/repos/{repo}/releases/latest"
AGENT = "DesktopPets-updater"
TIMEOUT = 5  # seconds, for the check; a download allows longer between chunks
ASSETS = {"win": "DesktopPets-Setup.exe", "mac": "DesktopPets-mac.dmg"}
MAC_CERTS = "/etc/ssl/cert.pem"  # every Mac has it
SILENT = ("/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART")  # Inno Setup: no questions; it closes and relaunches the app


@dataclass(frozen=True)
class Release:
    version: str  # "1.2.0", the tag without its v
    page: str  # the release's web page: what to open when the app can't install it itself
    asset_url: str | None  # this platform's installer, if the release has one
    asset_name: str | None
    size: int | None = None
    sha256: str | None = None  # GitHub's digest of the asset, when it gives one


def parse_version(text):
    """"v1.2.3" / "1.2" -> (1, 2, 3) / (1, 2, 0); anything else (a pre-release suffix included) -> None."""
    m = re.fullmatch(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", str(text).strip())
    if not m:
        return None
    return tuple(int(g or 0) for g in m.groups())


def is_newer(latest, current=__version__):
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


def platform_key(platform=sys.platform):
    if platform.startswith("win"):
        return "win"
    if platform == "darwin":
        return "mac"
    return None


def urlopen(request, timeout):
    """urllib's, that also trusts the Mac's own certificates. The built app's OpenSSL looks for them where only a
    python.org Python puts them, so without this every HTTPS request fails on most Macs."""
    context = ssl.create_default_context()
    if sys.platform == "darwin" and os.path.exists(MAC_CERTS):
        context.load_verify_locations(MAC_CERTS)
    return urllib.request.urlopen(request, timeout=timeout, context=context)


def http_get(url, timeout=TIMEOUT):
    """The real fetch: the response body as bytes. Raises on any failure; callers catch."""
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/vnd.github+json"})
    with urlopen(req, timeout) as r:
        return r.read()


def latest_release(repo=REPO, fetch=http_get, platform=sys.platform):
    """The newest published release, or None (no network, no release, a draft or pre-release, an odd answer)."""
    try:
        data = json.loads(fetch(API.format(repo=repo)))
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name")
    if parse_version(tag) is None:
        return None
    version = ".".join(map(str, parse_version(tag)))
    page = data.get("html_url") or f"https://github.com/{repo}/releases/latest"
    want = ASSETS.get(platform_key(platform))
    asset = next((a for a in data.get("assets") or [] if isinstance(a, dict) and a.get("name") == want), None)
    url = asset.get("browser_download_url") if asset else None
    digest = str(asset.get("digest") or "") if asset else ""
    return Release(version, page, url, want if url else None,
                   asset.get("size") if asset and isinstance(asset.get("size"), int) else None,
                   digest[7:].lower() if digest.startswith("sha256:") else None)


def check(current=__version__, repo=REPO, fetch=http_get, platform=sys.platform):
    """The release to update to, or None when this is the newest (or we can't tell)."""
    release = latest_release(repo, fetch, platform)
    return release if release and is_newer(release.version, current) else None


def can_self_install(release=None, platform=sys.platform, frozen=None):
    """Whether "Update now" downloads and runs the installer: only the built Windows app, from a release that
    has its installer. Elsewhere (a Mac, or running from source) it opens the release page instead."""
    if frozen is None:
        frozen = getattr(sys, "frozen", False)
    return bool(frozen) and platform_key(platform) == "win" and (release is None or bool(release.asset_url))


def open_download(url):
    return urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), 30)


def download(release, progress=None, opener=open_download, folder=None):
    """Saves the release's installer to a temp folder; progress(done, total) is called along the way (total may
    be None). Returns its path, or None if anything went wrong (the partial file is removed)."""
    if not release or not release.asset_url:
        return None
    folder = Path(folder or tempfile.mkdtemp(prefix="desktop-pets-update-"))
    path = folder / release.asset_name
    sha = hashlib.sha256()
    done = 0
    try:
        with opener(release.asset_url) as r, open(path, "wb") as out:
            total = release.size or int(r.headers.get("Content-Length") or 0) or None
            while chunk := r.read(64 * 1024):
                out.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        altered = release.sha256 and sha.hexdigest() != release.sha256
        if not done or (release.size and done != release.size) or altered:
            raise ValueError("incomplete or altered download")
        return path
    except Exception:
        path.unlink(missing_ok=True)
        return None


def launch_installer(path, popen=subprocess.Popen):
    """Starts the installer on its own, so it outlives the app it is about to replace. True if it started."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        popen([str(path), *SILENT], creationflags=flags, close_fds=True)
        return True
    except OSError:
        return False
