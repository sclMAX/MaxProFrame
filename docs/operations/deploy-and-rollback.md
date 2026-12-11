---
title: Deploy and rollback
owner: sclMAX
sources:
  - tools/build_release_branch.py
  - package.xml
  - pyproject.toml
  - freecad/maxproframe/version.py
  - freecad/maxproframe/ff_tools.py
  - tests/test_version_property.py
  - CHANGELOG.md
  - .github/workflows/**
verified: 0e7f30c
status: current
---

# Deploy and rollback

A deploy is a new commit on the `release` branch, published by hand; the Addon Manager offers it to users as an update
(`README.md` "Updating"). No workflow releases anything ([CI policy S6](../ci.md#policy-summary)). How the pieces fit
is in [deployment](../architecture/deployment.md); the exact commands of the release tool and its refusals are in
[development.md: Releasing](../development.md#releasing).

## Deploy

The steps below are the ones the last releases followed: PR #208 "chore(release): 1.17.1" (commit `2045875`) changed
exactly `CHANGELOG.md`, `freecad/maxproframe/version.py`, `package.xml`, `pyproject.toml` and
`tests/test_version_property.py`, and `origin/release` holds `b19f35a release: MaxProFrame 1.17.1 from 2045875`,
tagged `v1.17.1`.

1. **Bump the version** in one PR to `main`, all to the same value:
   - `package.xml` `<version>` and `<date>`;
   - `pyproject.toml` `version`;
   - `freecad/maxproframe/version.py` `__version__`;
   - `tests/test_version_property.py` `VERSION` (its `test_version_module_and_package_metadata_match_the_release`
     fails if any of the four differ);
   - `CHANGELOG.md`: turn the `* Unreleased` section into `* v<version> (<date>)` (the change `2045875` made).

   Changes merged between releases add their entries under `* Unreleased` (odd/tasks/addons-220-review.md L19).
2. **Merge** once the required checks `Native FreeCAD (stable)` and `Code Formatting (Black & isort)` pass
   (`.github/workflows/ci.yml`).
3. **Build the release commit** locally from the merged `main`, first as a dry run:

   ```bash
   git fetch origin
   git branch -f release origin/release     # only if the local release branch is missing or behind
   python3 tools/build_release_branch.py --source origin/main --dry-run
   python3 tools/build_release_branch.py --source origin/main
   ```

   `tools/build_release_branch.py:build` writes the tree in a temporary index, commits it with the current `release`
   tip as parent (message `release: MaxProFrame <version> from <sha>`), and moves `refs/heads/release` only if it has
   not moved meanwhile. It changes no working tree, index or `HEAD`, and never pushes.
4. **Publish** with the commands the tool prints:

   ```bash
   git log --stat -1 release
   git push origin release
   git tag v<version> <source commit> && git push origin v<version>
   ```

## Verify

- `git log --stat -1 release` lists only `package.xml`, `README.md`, `CHANGELOG.md`, `LICENSE*` and `freecad/…`
  (`build_release_branch.py:is_release_path`).
- `git log --oneline -2 origin/release` shows the previous release commit as the parent: users get a fast-forward.
- In FreeCAD, **Tools → Addon Manager** shows the update for MaxProFrame (README "Updating"); after it and a restart,
  `freecad.maxproframe.__version__` is the new version.
- Post-release smoke test on an installed copy: TBD (owner: sclMAX).

## Roll back

There is no rollback tool. The release branch only moves forward:
`build_release_branch.py:target_tip` refuses when the local `release` does not contain `origin/release`, and the
tool never pushes; the documented publish command is a plain `git push origin release`.

1. **Before pushing** (step 4 not done): the release commit exists only locally. Reset the local branch to the
   published tip: `git branch -f release origin/release`. Nothing reached users.
2. **After pushing**: ship a new release commit. Either fix forward on `main` and release again, or rebuild the
   content of a known good tag on top of the current tip:

   ```bash
   python3 tools/build_release_branch.py --source v1.17.0 --dry-run
   python3 tools/build_release_branch.py --source v1.17.0
   git push origin release
   ```

   The tool accepts any commit as `--source` and refuses only if `release` already holds the same files
   (`build`: "nothing to release").

> Inferred: rebuilding an old tag ships its `package.xml` with a lower `<version>` than the one users have; whether
> the Addon Manager then offers it as an update is not established here. Bumping the version on a fix branch made from
> the old tag avoids the question. See Open questions.

### Data and settings

- **Preferences**: since 1.17.1 they live in `User parameter:BaseApp/Preferences/Mod/MaxProFrame`. The first read
  copies missing values from the legacy `Preferences/MaxProFrame` group and sets `MigratedFromLegacyPath`; the legacy
  group is left in place (`ff_tools.py:_migrate_legacy_preferences`). A user who goes back to 1.16.1 or older finds
  their pre-1.17.1 values there; changes made after the upgrade are not copied back. See [config](config.md).
- **Documents**: new objects record the add-on version in `MaxProFrameVersion` (`trimmed_profile.py`,
  `tests/test_version_property.py`); several objects migrate old properties when a document opens
  (`onDocumentRestored`, for example `parametric_line.py:ParametricLine.onDocumentRestored`). Whether a document saved
  with a newer version opens correctly in an older one is TBD (owner: sclMAX).
- **Libraries**: folder libraries and their registry (`<user profiles dir>/.registry/folders.json`,
  `library_manager.py:LibraryManager`) are user files; a release does not migrate them.

## Open questions

- Does the Addon Manager offer a release whose `<version>` is lower than the installed one? This decides whether
  "rebuild an old tag" is a usable rollback. (owner: sclMAX)
- Is a GitHub Release (with notes) created for every tag, and by whom? (owner: sclMAX)
- What is the smoke test after a release, and on which FreeCAD versions? (owner: sclMAX)
- Are documents saved by a newer MaxProFrame expected to open in an older one? (owner: sclMAX)
