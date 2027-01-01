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
  - ci/targets.json
  - freecad/maxproframe/view_restore.py
  - freecad/maxproframe/proxy_restore.py
verified: 7c27173c
status: current
---

# Deploy and rollback

A deploy is a new commit on the `release` branch, published by hand; the Addon Manager offers it to users as an update
([update](../installation.md#update)). No workflow releases anything ([CI policy S6](../ci.md#policy-summary)). How the pieces fit
is in [deployment](../architecture/deployment.md); the exact commands of the release tool and its refusals are in
[development.md: Releasing](../development.md#releasing).

## Deploy

The steps below are the ones the last releases followed: PR #347, the 1.23.1 release (commit `ad6cf353`), changed
`CHANGELOG.md`, `freecad/maxproframe/version.py`, `package.xml`, `pyproject.toml` and `tests/test_version_property.py`
(the 1.22.0 one, `6cc0bb8e`, also brought `README.md` up to date).
`origin/release` holds `6203259b release: MaxProFrame 1.23.1 from edae93a`; the tag `v1.23.1` is on that source commit,
the merge `edae93af`.
1.17.5 took another path: see [Hotfix](#hotfix).

1. **Bump the version** in one PR to `main`, all to the same value:
   - `package.xml` `<version>` and `<date>`;
   - `pyproject.toml` `version`;
   - `freecad/maxproframe/version.py` `__version__`;
   - `tests/test_version_property.py` `VERSION` (its `test_version_module_and_package_metadata_match_the_release`
     fails if any of the four differ);
   - `CHANGELOG.md`: turn the `* Unreleased` section into `* v<version> (<date>)` (the change `8c47f7fd` made).

   Changes merged between releases add their entries under `* Unreleased` (odd/tasks/addons-220-review.md L19).
2. **Merge** once the required checks `Native FreeCAD (stable)` and `Code Formatting (Black & isort)` pass
   (`.github/workflows/ci.yml`). The first also fails when a `26.3` shard or the CI policy tests fail. A draft runs only
   `stable`: mark the PR ready for review before trusting it.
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

5. **Create the GitHub Release** of the tag, with the notes of the version: [installation](../installation.md#update)
   sends users there before they update. No workflow or tool creates it; every tag from `v1.0.0` to `v1.23.1` has one,
   published by `sclMAX`.

### Hotfix

A fix that cannot wait for what is already on `main` can be released from a branch made at the last release tag, as
1.17.5 was: `hotfix/1.17.5` starts at `v1.17.4` (`204826d5`) and holds the fix, the version bump and the changelog
entry; the release commit was built from its tip (`33babdc2 release: MaxProFrame 1.17.5 from b2ff284`), and `v1.17.5`
tags that tip. The branch was never merged: the fix and the changelog entry went to `main` in PRs of their own (#284,
#287).

1. Branch from the last tag, commit the fix and the bump of step 1 above.
2. Run the CI on the branch by hand (`workflow_dispatch`): `ci.yml` starts by itself only for pull requests to `main`
   and pushes to `main`.
3. Build and publish as in steps 3 to 5, with `--source <hotfix branch>`.
4. Bring the fix and the changelog entry to `main`.

> Inferred: step 2 is what the triggers of `ci.yml` require; the repository does not show whether it was done for
> 1.17.5.

## Verify

- `git log --stat -1 release` lists only `package.xml`, `README.md`, `CHANGELOG.md`, `LICENSE*` and `freecad/…`
  (`build_release_branch.py:is_release_path`).
- `git log --oneline -2 origin/release` shows the previous release commit as the parent: users get a fast-forward.
- In FreeCAD, **Tools → Addon Manager** shows the update for MaxProFrame ([update](../installation.md#update)); after it and a restart,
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
> the old tag avoids the question, and is what the 1.17.5 [hotfix](#hotfix) did. See Open questions.

### Data and settings

- **Preferences**: since 1.17.1 they live in `User parameter:BaseApp/Preferences/Mod/MaxProFrame`. The first read
  copies missing values from the legacy `Preferences/MaxProFrame` group and sets `MigratedFromLegacyPath`; the legacy
  group is left in place (`ff_tools.py:_migrate_legacy_preferences`). A user who goes back to 1.16.1 or older finds
  their pre-1.17.1 values there; changes made after the upgrade are not copied back. See [config](config.md).
- **Documents**: new objects record the add-on version in `MaxProFrameVersion` (`trimmed_profile.py`,
  `tests/test_version_property.py`); several objects migrate old properties when a document opens
  (`onDocumentRestored`, for example `parametric_line.py:ParametricLine.onDocumentRestored`), and one
  saved without the GUI gets its view providers then (`view_restore.py:restore_view`). Whether a document saved
  with a newer version opens correctly in an older one is TBD (owner: sclMAX).
- **Documents saved while the add-on did not load**, for example after a failed update: their pieces lose their proxies.
  The workbench repairs them while it is active (`proxy_restore.py:ProjectRepair`), except the Parametric Lines of 1.0.0
  to 1.9.0. The user recomputes and saves to keep the repair: see the
  [tutorial](../tutorial.md#a-project-saved-without-maxproframe).
- **Libraries**: folder libraries and their registry (`<user profiles dir>/.registry/folders.json`,
  `library_manager.py:LibraryManager`) are user files; a release does not migrate them.

## Open questions

- Does the Addon Manager offer a release whose `<version>` is lower than the installed one? This decides whether
  "rebuild an old tag" is a usable rollback. (owner: sclMAX)
- What is the smoke test after a release, and on which FreeCAD versions? (owner: sclMAX)
- Which checks must a hotfix branch pass before it is released, given that CI does not start on it by itself?
  (owner: sclMAX)
- Are documents saved by a newer MaxProFrame expected to open in an older one? (owner: sclMAX)
