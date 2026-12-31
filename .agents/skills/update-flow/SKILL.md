---
name: update-flow
description: Work on or test Desktop Pets' in-app updater: the GitHub release check, the "Update now" button / tray entry / notification, the silent Windows install and relaunch, and the Mac fallback. Use when changing src/updater.py or the Updates class in src/pets.py, when an installed app doesn't offer or fails an update, or to test an update end to end.
---

# Desktop Pets: the in-app updater

## How it works
- **`src/updater.py`** has no Qt and uses only the standard library (ADR 0001; `tests/test_qt_free.py` enforces it).
  - `check()` and `latest_release()` read `https://api.github.com/repos/{REPO}/releases/latest`. They skip drafts, pre-releases and non-`X.Y.Z` tags, and return `None` on any failure. They must never raise.
  - `is_newer()` compares versions. `platform_key()` and `ASSETS` choose `DesktopPets-Setup.exe` or `DesktopPets-mac.dmg`.
  - `can_self_install()` is true only for a frozen build when the release has the installer. On a Mac the `.app` must also be replaceable: not run from the disk image or a translocated copy.
  - `prepare()` (Mac) copies the new `.app` out of the disk image to `.DesktopPets-new.app` beside the installed one and checks its signature, while the app still runs.
  - `download()` writes to a temp folder with progress, and deletes the file if it is incomplete or its sha256 doesn't match GitHub's digest.
  - `launch_installer()` runs the installer with `SILENT` (`/SILENT /SUPPRESSMSGBOXES /NORESTART`), detached. On a Mac it runs `MAC_SWAP` instead: wait for the app to quit, swap the bundles (or put the old one back), reopen.
  - Network functions are passed in (`fetch=`, `opener=`, `popen=`), and tests use fakes.
- **`src/pets.py`, `class Updates(QObject)`**:
  - Checks run in a daemon thread. A 150 ms QTimer moves the results onto the Qt thread. Never touch widgets from the worker thread.
  - It checks 5 s after launch, then every 24 h, while QSettings `updates/auto` is on (the default).
  - It announces each version once (`updates/announced`).
  - `install()`: on a frozen build it downloads, prepares, launches the installer and quits about 500 ms later; the installer relaunches the app. Anywhere else it opens the release page.
- **UI**:
  - `src/hub.py` Settings → General → "Updates" group (`updates_group()`, `show_update()`): version, status, Check now, Update now and the auto switch.
  - The Windows tray menu gets "Update to vX.Y.Z".
  - The tray notification opens Settings; it doesn't install directly, on purpose.
- **Contract with the release side:** asset names, the silent flags, and the installer relaunching the app even under `/SILENT`. See the `release-build` skill.

## Rules
- Keep the logic in `updater.py`, with tests in `tests/test_updater.py`. Qt glue only does threading and UI.
- No telemetry and no identifying data: the only request is the anonymous GitHub API call with User-Agent `DesktopPets-updater`. Unauthenticated, it is limited to 60 requests an hour per IP, so don't add checks more often than daily.
- Users' pets and settings live outside the install folder, so an update must never write there.
- User-facing text is plain and non-technical: "Version X is out", not "release" or "asset".

## Testing
1. **Unit:** `python -m pytest -q tests/test_updater.py` (and the whole suite).
2. **Smoke:** `QT_QPA_PLATFORM=offscreen python tools/smoke.py`. It fakes a v99.0.0 release. It checks that Settings shows Update now and that the notification fires once.
3. **See the UI offer an update without a real release:** run from source with `__version__` temporarily set to `0.0.1` in `src/version.py`. Revert it afterwards and never commit it. From source, Update now opens the browser instead of installing.
4. **Real end-to-end on Windows**, which needs two published releases:
   - Install the older Setup.exe and add or rename a pet.
   - Publish the newer one (`release` skill).
   - Settings → Check now → Update now.
   - Expect: the download percentage, the app closes, a silent install, and the app reopens on the new version with the pet change still there. "Add or remove programs" shows the new version.
   - If the app doesn't reopen, check the `[Run]` entry in `installer/DesktopPets.iss` (no `skipifsilent`).
5. **Offline:** turn the network off, then Check now. It should say "Couldn't reach GitHub…", with no crash and no traceback.

## Debugging "the app doesn't see the update"
- `gh api repos/AugustinMORVAL/Desktop-Pets/releases/latest --jq '.tag_name, .prerelease, [.assets[].name]'`: the tag must be plain `vX.Y.Z` and newer than the installed `__version__`, not a pre-release, and the asset must be named exactly.
- The auto-check may be off (`updates/auto`), or the version was already announced (`updates/announced` only silences the notification; Settings still shows it).
- Rate limit: `curl -sI https://api.github.com/rate_limit`.
