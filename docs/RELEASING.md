# Releasing

A release is a git tag `v<version>`. Pushing it makes `.github/workflows/release.yml` build the
Windows installer and the macOS disk image and publish them as a GitHub release.

0. Check that the latest **CI** and **Download page** runs on `main` are green
   (`gh run list --branch main --limit 4`). A red run on `main` blocks the release.
1. Bump `__version__` in `src/version.py` (for example `0.2.0`; plain `X.Y.Z`, the Windows
   installer's file version needs numbers only).
2. Commit it: `git commit -am "release 0.2.0"` and `git push`.
3. Tag and push the tag: `git tag v0.2.0 && git push --tags`.
4. Wait for the **Release** workflow (Actions tab, about 10 minutes). It fails straight away if the
   tag is not `v` + `src/version.py`'s version: fix one or the other, delete the tag
   (`git tag -d v0.2.0 && git push --delete origin v0.2.0`) and tag again.
5. Done. The release holds `DesktopPets-Setup.exe` and `DesktopPets-mac.dmg`, with notes generated
   from the merged pull requests and commits. Edit them on GitHub to add a `## Highlights` section on
   top: 3 to 5 plain-language bullets, biggest change first (the `release` skill drafts them for your
   approval and adds them). The app's **Changelog** link opens these notes. The download links
   `https://github.com/AugustinMORVAL/Desktop-Pets/releases/latest/download/<file>` now serve the new
   version, and installed apps offer the update. The download page
   (https://augustinmorval.github.io/Desktop-Pets/) reads the version from GitHub when it loads and
   links to `releases/latest`, so it needs no redeploy. Open it and check that it shows the new number.

**Download page:** `.github/workflows/pages.yml` deploys `site/` when it changes on `main`. GitHub
Pages must stay set to "GitHub Actions" in the repository settings. If it is turned off, every deploy
fails with "Get Pages site failed ... Not Found". To turn it back on:
`gh api -X POST repos/AugustinMORVAL/Desktop-Pets/pages -f build_type=workflow`.

**Dry run:** Actions > Release > Run workflow builds both files and attaches them to the workflow
run as artifacts, without making a release. Use it after touching the workflow or the installer.

**Locally (Windows):** `build_exe.bat` builds `dist\DesktopPets\`, and also
`dist\DesktopPets-Setup.exe` if [Inno Setup 6](https://jrsoftware.org/isinfo.php) is installed.

## What gets built

- **Windows:** PyInstaller folder build (same arguments as `build_exe.bat`), packed by Inno Setup
  (`installer/DesktopPets.iss`) into a per-user installer: no admin prompt, installs to
  `%LOCALAPPDATA%\Programs\DesktopPets`, Start menu shortcut, uninstall entry, closes a running
  copy and relaunches the app when done (also under `/SILENT`, which the in-app updater uses).
  Never change the `AppId` in the `.iss`: it is how an update finds the existing install.
- **macOS:** PyInstaller `.app`, versioned through its `Info.plist`, in a `.dmg` with an
  Applications shortcut to drag it onto. Built on `macos-latest`, which is Apple silicon: the app
  runs on M-series Macs, not Intel ones.

User data (your own pets, settings) lives outside the install folder, so updating or uninstalling
never touches it.

## Code signing

Neither file is signed, so first launches warn:

- **Windows SmartScreen:** "Windows protected your PC". Users click **More info > Run anyway**
  (the download page shows them how, and what to do if Edge holds back the download).
  The warning fades as a signed file builds reputation; an unsigned one never quite does.
- **macOS Gatekeeper:** the app "cannot be opened because Apple cannot check it" (it is only
  ad-hoc signed). Users go to **System Settings > Privacy & Security > Open Anyway** (or, on
  older macOS, right-click the app > Open). The download page and a text file in the `.dmg`
  (`installer/If your Mac blocks it.txt`) walk them through it.

Where signing would plug in, both in `release.yml`:

- **Windows:** a code-signing certificate (or Azure Trusted Signing), stored as repository
  secrets. Sign `dist\DesktopPets\DesktopPets.exe` after PyInstaller, and the installer itself
  through Inno Setup's `SignTool=` directive (or `signtool sign` on `dist\DesktopPets-Setup.exe`
  after `iscc`).
- **macOS:** an Apple Developer ID Application certificate (paid Apple Developer account),
  imported into a temporary keychain from secrets. Replace the ad-hoc
  `codesign --force --deep --sign -` with
  `codesign --force --deep --options runtime --timestamp --sign "Developer ID Application: ..."`,
  then notarize the `.dmg` (`xcrun notarytool submit --wait`) and staple it
  (`xcrun stapler staple`).
