"""Updates: is there a newer release on GitHub, and getting its installer. Qt-free and stdlib only (docs/adr/0001).

A release is the tag v<version> on the project's GitHub page, with the installers as assets. Nothing here raises
on a network or format problem: the answer is None and the app carries on as it is. The network is reached only
through `fetch` / `opener`, so tests pass their own.
"""
import hashlib
import json
import os
import re
import shutil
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
MAC_APP = "DesktopPets.app"  # its name in the disk image
# app, new, old, pid: once the app has quit, puts the new one in its place (or the old one back) and opens it.
# An app that hasn't quit after a minute is left alone.
MAC_SWAP = """
app=$1 new=$2 old=$3 pid=$4 tries=0
while kill -0 "$pid" 2>/dev/null; do
  tries=$((tries + 1))
  [ "$tries" -gt 120 ] && exit 1
  sleep 0.5
done
[ -d "$new" ] && mv "$app" "$old" && { mv "$new" "$app" || mv "$old" "$app"; }
open "$app"
"""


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


def installed_app(executable=None):
    """The .app this runs from (X.app/Contents/MacOS/x), or None."""
    parents = Path(executable or sys.executable).parents
    return parents[2] if len(parents) > 2 and parents[2].suffix == ".app" else None


def replaceable(app):
    """Whether the app can be swapped where it is: not run from the disk image, nor from the read-only copy macOS
    makes of an app that was never moved out of Downloads."""
    return bool(app) and "/AppTranslocation/" not in str(app) and os.access(app.parent, os.W_OK) and os.access(app, os.W_OK)


def can_self_install(release=None, platform=sys.platform, frozen=None, app=None):
    """Whether "Update now" downloads and installs: only the built app, from a release that has this platform's
    installer, and on a Mac only where the app can be replaced. Elsewhere it opens the release page instead."""
    if frozen is None:
        frozen = getattr(sys, "frozen", False)
    if not frozen or (release is not None and not release.asset_url):
        return False
    key = platform_key(platform)
    return key == "win" or (key == "mac" and replaceable(app or installed_app()))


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


def prepare(path, platform=sys.platform, app=None, run=subprocess.run):
    """Gets a download ready while the app still runs; slow, so not on the Qt thread. On a Mac: copies the new app
    out of the disk image, next to the installed one, and checks its signature. Returns what launch_installer takes,
    or None if anything went wrong."""
    if not path or platform_key(platform) != "mac":
        return path
    app = app or installed_app()
    new = app.with_name(f".{app.stem}-new.app")
    mount = tempfile.mkdtemp(prefix="desktop-pets-mount-")

    def do(*cmd):
        run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
    try:
        shutil.rmtree(new, ignore_errors=True)  # left by an update that didn't finish
        do("/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", mount, str(path))
        try:
            do("/usr/bin/ditto", f"{mount}/{MAC_APP}", str(new))
        finally:
            run(("/usr/bin/hdiutil", "detach", "-force", mount), capture_output=True)
        do("/usr/bin/codesign", "--verify", "--deep", "--strict", str(new))
        return new
    except Exception:
        shutil.rmtree(new, ignore_errors=True)
        return None
    finally:
        Path(path).unlink(missing_ok=True)


def launch_installer(path, popen=subprocess.Popen, platform=sys.platform, app=None):
    """Starts the installer on its own, so it outlives the app it is about to replace. True if it started."""
    options = {}
    try:
        if platform_key(platform) == "mac":
            app = app or installed_app()
            old = Path(tempfile.mkdtemp(prefix="desktop-pets-old-")) / app.name  # macOS clears its temp folder
            cmd = ["/bin/sh", "-c", MAC_SWAP, "sh", str(app), str(path), str(old), str(os.getpid())]
            options["start_new_session"] = True
        else:
            cmd = [str(path), *SILENT]
            if os.name == "nt":
                options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        popen(cmd, close_fds=True, **options)
        return True
    except OSError:
        return False
