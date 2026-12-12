---
name: release-build
description: Change or debug how Desktop Pets is packaged: the PyInstaller builds, the Inno Setup Windows installer (installer/DesktopPets.iss), the macOS .app/.dmg, build_exe.bat, and the Release GitHub workflow. Use when a release build fails, when adding files/assets/dependencies that must ship in the app, when changing installer behaviour, or when adding code signing.
---

# Desktop Pets: packaging and the release build

## Where things are
| What | File |
|---|---|
| CI release pipeline (tag `v*` → build → GitHub release; manual run = dry run) | `.github/workflows/release.yml` |
| Windows installer script (Inno Setup 6.3+) | `installer/DesktopPets.iss` |
| Local Windows build (+ installer if `iscc` is installed) | `build_exe.bat` |
| Version (single source) | `src/version.py` |
| App icon drawing (`.ico`; the mac `.icns` is generated in CI from `make_icon.draw()`) | `src/make_icon.py`, `assets/icon.ico` |
| Maintainer guide | `docs/RELEASING.md` |

## Invariants: check every change against these
- **PyInstaller arguments are duplicated** in `build_exe.bat`, the `windows` job and the `macos` job
  (mac uses `:` as the `--add-data` separator, Windows `;`). Change all three together.
- **Anything read at runtime from the repo** must be bundled with `--add-data` and found through
  `BASE = Path(getattr(sys, "_MEIPASS", ...))` (see `src/pets.py`, `src/sheet_prompt.py`). Bundled
  files are read-only. User data goes to the app-data folder, never next to the exe.
- **`src/extract_frames.py` runs before PyInstaller** so the app never cuts frames on first launch.
- **Installer:** per-user (`PrivilegesRequired=lowest`), fixed `AppId`, installs to
  `{localappdata}\Programs\DesktopPets`. The `[Run]` entry has no `skipifsilent`, because the updater runs
  `DesktopPets-Setup.exe /SILENT /SUPPRESSMSGBOXES /NORESTART` and relies on the relaunch.
  `[InstallDelete]` wipes `{app}\_internal` on upgrade. Uninstall removes the HKCU `Run` value `DesktopPets`.
  If the app's autostart value name changes, update it there too.
- **macOS:** editing `Info.plist` breaks the signature, so the job re-signs ad hoc (`codesign --sign -`).
  Keep that after any bundle edit. `macos-latest` is arm64, so Intel Macs are not supported (add a
  `macos-13` job for that).
- **Asset names** `DesktopPets-Setup.exe` and `DesktopPets-mac.dmg` are a contract (see the `release` skill).

## Debugging a failed run
1. `gh run list --workflow release.yml --limit 5`, then `gh run view <id> --log-failed`.
2. Typical causes:
   - `version` job: tag ≠ `v` + `__version__`.
   - PyInstaller missing module at runtime (app starts then dies): add `--hidden-import <mod>` in all three places.
   - ISCC `Source file ... does not exist`: PyInstaller output path changed, or the `Root` define in the `.iss` is wrong.
   - `iconutil` errors: the iconset needs the exact `icon_NxN[@2x].png` names.
   - `codesign --verify` fails: something modified the `.app` after signing.
3. Reproduce without releasing: push a branch, then `gh workflow run release.yml --ref <branch>`,
   `gh run watch <id>`, and `gh run download <id> -D <scratch dir>`.
4. You can't run Windows/mac builds from Linux/WSL. On this machine, the Windows side can be built from
   WSL by running `build_exe.bat` through `cmd.exe /c` from a Windows path, if the user agrees.

## Testing the installer by hand (Windows)
- Fresh install: run the Setup.exe. There should be no admin prompt, and you should get a Start menu
  entry and an "Add or remove programs" entry, then the app starts.
- Upgrade over a running copy: start the app, run the newer Setup.exe with `/SILENT`. The app closes,
  the files are replaced and the app restarts. The user's pets and settings must be unchanged.
- Uninstall: the files go, and the pets folder in `%APPDATA%\DesktopPets` stays.

## Adding code signing
Follow the "Code signing" section of `docs/RELEASING.md`. Keep secrets in repository secrets and never
in the repo. Ask the user before creating or touching secrets.
