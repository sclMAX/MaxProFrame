---
title: 0008 — The release branch holds only the addon and is built by a local tool
owner: sclMAX
sources:
  - tools/build_release_branch.py
  - tools/compile_translations.py
  - package.xml
  - odd/tasks/addons-220-review.md
  - odd/tasks/ci-policy.md
verified: c87fbb4f
status: current
---

# 0008. The release branch holds only the addon and is built by a local tool

- **Status:** accepted (confirmed by sclMAX, 2026-12-11)
- **Date:** 2026-12-10 (commit `2f4fdf1`, "build a pruned release branch with a local tool")
- **Deciders:** the user ("Todo el review", `odd/tasks/addons-220-review.md` L3), within the CI policy of
  [0003](0003-reproducible-ci-with-pinned-freecad.md)
- **Affects:** delivery: [deployment](../architecture/deployment.md), [deploy and rollback](../operations/deploy-and-rollback.md)

## Context

The FreeCAD Addon Manager installs MaxProFrame from the `release` branch (`package.xml` `<url type="repository"
branch="release">`). The FreeCAD/Addons#220 review of release 1.16.1 found that "The release branch ships
development material ... Prune the release branch, for example with a release workflow that commits only
package.xml, freecad/, README.md, CHANGELOG.md and LICENSE", and that `compile_translations.py`, a build tool, sat
inside the runtime package (S4). No workflow touched `release`; it was updated by hand, and the CI policy forbids
automatic releases (L5; `odd/tasks/ci-policy.md` S6: "Sin commits, publicaciones ni releases automáticos").

## Decision

We will build each release commit with `tools/build_release_branch.py`, run by hand:

- the commit holds only `package.xml`, `freecad/`, `README.md`, `CHANGELOG.md` and `LICENSE*` of a source commit
  (`RELEASE_FILES`, `RELEASE_DIRS`, `RELEASE_FILE_PATTERNS`, `is_release_path`);
- its parent is the current `release` tip, "so users' updates stay fast-forwards" (module docstring);
- it is built with git plumbing in a temporary index, leaving the working tree, index and HEAD as they are;
- nothing is pushed or published: the tool prints the push and tag commands to run by hand.

`compile_translations.py` moved to `tools/`; the demo video and documentation are linked from `main` (CHANGELOG
v1.17.1, "Packaging").

## Alternatives considered

| Option | Why not |
|---|---|
| A release workflow that commits the pruned tree (the reviewer's example) | `odd/tasks/ci-policy.md` S6 forbids automatic commits and releases, so S4 became "a local tool the user runs, not a workflow" (L5) |

## Consequences

- **Good:** Addon Manager users get only the addon files; updates stay fast-forwards; the tool cannot publish by
  itself.
- **Bad:** releasing stays a manual, multi-step procedure (build, push, tag) that depends on the person running it;
  `--dry-run` also refuses without a git identity, kept by decision because it predicts the real run (L9).
- **Bad:** README links that only exist on `main` must point there; tests check that the README's `main` URLs map to
  existing files (T10).
- **Follow-ups:** who creates the GitHub Release for each tag is an open question in [deployment](../architecture/deployment.md#open-questions).
