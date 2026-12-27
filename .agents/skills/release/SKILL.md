---
name: release
description: Cut a Desktop Pets release (bump src/version.py, tag vX.Y.Z, push, watch the Release workflow, verify the installer and disk image and the download links). Use when asked to release, ship a version, publish a new version, bump the version, or check why a release didn't appear.
---

# Release Desktop Pets

A release is the git tag `v<__version__>`. Pushing it runs `.github/workflows/release.yml`, which builds
`DesktopPets-Setup.exe` (Windows) and `DesktopPets-mac.dmg` (macOS) and attaches them to a GitHub release.
Installed apps then offer the update, and the download page (`site/`) serves the new files.
The maintainer's own guide is `docs/RELEASING.md`. Keep this skill and that guide in agreement.

## Contract: never break these
- Asset names `DesktopPets-Setup.exe` and `DesktopPets-mac.dmg`: the download page, the in-app updater
  (`src/updater.py`) and `/releases/latest/download/<name>` links all depend on them.
- Version is plain `X.Y.Z` (Inno Setup's `VersionInfoVersion` rejects `-beta` etc.).
- The tag must equal `v` + `src/version.py`'s `__version__`, or the `version` job fails.
- `AppId` in `installer/DesktopPets.iss` never changes.

## Steps
1. **Pre-flight.** On `main`, clean tree (`git status`), up to date with `origin/main`. Run
   `python -m pytest -q`. CI (`.github/workflows/ci.yml`) and the latest **Download page** run
   (`pages.yml`) must be green on `main` (`gh run list --branch main --limit 4`). Stop and report if not.
   Pages "Not Found" means Pages got turned off; see `docs/RELEASING.md`.
2. **Pick the version.** Read the last tag (`git describe --tags --abbrev=0`, may be none) and the commits
   since (`git log <last>..HEAD --oneline`). Suggest: fix-only → patch, any `feat:` → minor, breaking
   pets-folder/settings format → major. Draft the
   **highlights** from the same commits: `## Highlights`, then 3 to 5 bullets (fewer for a small release),
   biggest change first, each `**Name:** what the user can now do`, in plain words. Leave out CI, refactors
   and docs. Ask the user to confirm the number and the highlights.
3. **Bump.** Edit `__version__` in `src/version.py`. Commit `chore: release X.Y.Z` (with the session's
   attribution trailer).
4. **Confirm, then publish.** Pushing a tag publishes to every user. Show the user the exact commands
   and ask for an explicit yes before running them:
   `git push origin main && git tag vX.Y.Z && git push origin vX.Y.Z`
5. **Watch.** `gh run list --workflow release.yml --limit 1`, then `gh run watch <id> --exit-status`
   (~10 min). On failure: `gh run view <id> --log-failed`, then use the `release-build` skill.
6. **Add the highlights** above the generated list, once the release exists. Write the approved text to
   `highlights.md` in a temporary folder outside the repo, then from that folder (run once, it prepends):
   `gh release view vX.Y.Z -R AugustinMORVAL/Desktop-Pets --json body --jq .body > generated.md && (cat highlights.md; echo; cat generated.md) > notes.md && gh release edit vX.Y.Z -R AugustinMORVAL/Desktop-Pets --notes-file notes.md`
7. **Verify.**
   - `gh release view vX.Y.Z --json body --jq .body` starts with the highlights and still has the generated list.
   - `gh release view vX.Y.Z --json assets --jq '.assets[].name'` lists both files.
   - `curl -sIL https://github.com/AugustinMORVAL/Desktop-Pets/releases/latest/download/DesktopPets-Setup.exe | grep -i '^location' | tail -1` points at the new tag (same for the .dmg).
   - `gh api repos/AugustinMORVAL/Desktop-Pets/releases/latest --jq .tag_name` is the new tag (that's what the updater reads).
   - `curl -s -o /dev/null -w '%{http_code}' https://augustinmorval.github.io/Desktop-Pets/` is 200 (the download page).
8. **Report** the release URL and remind the user that the first launch shows SmartScreen / Gatekeeper
   warnings (unsigned builds).

## Fixing a bad release
- Tag/version mismatch, nothing published: `git tag -d vX.Y.Z && git push --delete origin vX.Y.Z`, fix, re-tag.
- A broken release already published: don't reuse the number. Installed apps may have already
  updated to it. Fix forward with the next patch version. If needed, mark the broken one as a
  pre-release on GitHub (`gh release edit vX.Y.Z --prerelease`) so `releases/latest` and the updater
  skip it. Ask the user before editing or deleting a published release.

## Dry run (no release)
`gh workflow run release.yml --ref <branch>` builds both files as workflow artifacts only.
Download with `gh run download <id>`. Use it before the first real release and after touching the
workflow or the installer.
