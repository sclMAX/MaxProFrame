---
title: Deployment
owner: sclMAX
sources:
  - .github/workflows/**
  - ci/*.py
  - ci/targets.json
  - ci/run-tests.FCMacro
  - tools/build_release_branch.py
  - package.xml
  - pyproject.toml
verified: 0e7f30c
status: current
---

# Deployment

MaxProFrame has no server: it is deployed by publishing a commit on the `release` branch of
`https://github.com/sclMAX/MaxProFrame`, which the FreeCAD Addon Manager clones into the user's FreeCAD `Mod`
folder (`package.xml` `<url type="repository" branch="release">`; `README.md` "Installation"). CI only tests; no
workflow builds, tags or pushes a release ("No automated commits, releases, or package publications",
[CI policy S6](../ci.md#policy-summary)). The release procedure is in
[deploy and rollback](../operations/deploy-and-rollback.md).

```mermaid
flowchart TB
    dev(["Maintainer"])
    subgraph gh["GitHub sclMAX/MaxProFrame"]
        main["main branch<br/>code, tests, ci, tools, docs"]
        ci["GitHub Actions<br/>ci.yml, nightly.yml, weekly-bump.yml"]
        release["release branch<br/>package.xml, freecad/, README,<br/>CHANGELOG, LICENSE*"]
        tags["version tags, e.g. v1.17.1"]
    end
    tool["tools/build_release_branch.py<br/>(local, no push)"]
    am["FreeCAD Addon Manager"]
    mod[("User FreeCAD Mod/MaxProFrame")]
    dev -->|"PR, merge"| main
    main -->|"push, PR"| ci
    dev -->|"runs"| tool
    tool -->|"commit on top of release tip"| release
    dev -->|"git push, git tag"| tags
    release --> am --> mod
```

| Environment | Where it runs | Deployed by | Data |
|---|---|---|---|
| User installation | The user's FreeCAD, `<FreeCAD user data>/Mod/MaxProFrame` (README "Manual installation") | Addon Manager from the `release` branch, or `git clone --branch release` | The user's documents, preferences and libraries |
| CI | GitHub-hosted `ubuntu-24.04` and `windows-latest` runners (`ci.yml` `runners`) | `.github/workflows/ci.yml` on every PR to and push on `main` | Temporary isolated FreeCAD profiles (`ci/run_tests.py`) |
| Local test profiles | `.freecad-test/<version>/` in the checkout | `tools/freecad-test.py` | Isolated; see [local setup](../operations/local-setup.md) |

There is no staging channel: the `release` tip is what every Addon Manager user gets.

> Inferred: a user who wants unreleased code clones `main` into `Mod/` by hand; nothing in the repository documents
> or supports that path.

## What ships

`tools/build_release_branch.py` (constants `RELEASE_FILES`, `RELEASE_DIRS`, `RELEASE_FILE_PATTERNS`) puts exactly
`package.xml`, `README.md`, `CHANGELOG.md`, `LICENSE*` and the whole `freecad/` tree of a source commit on the
release commit. Tests, `ci/`, `tools/`, `docs/`, `design/` and `odd/` stay on `main`
([development: Releasing](../development.md#releasing)).

| Manifest | Field | Value | Read by |
|---|---|---|---|
| `package.xml` | `<name>`, `<version>`, `<date>` | `MaxProFrame`, `1.17.1`, `2026-12-10` | Addon Manager; `build_release_branch.py:package_version` |
| `package.xml` | `<freecadmin>`, `<pythonmin>` | `1.1.4`, `3.11` | Addon Manager |
| `package.xml` | `<depend type="internal">` | Sketcher, Part, PartDesign, TechDraw | Addon Manager |
| `package.xml` | `<content><workbench><classname>` | `MaxProFrame` (the class in `init_gui.py`) | FreeCAD |
| `package.xml` | `<license>` | `LGPL-3.0-only` for `LICENSE-Code` and `LICENSE-Assets` | Addon Manager |
| `pyproject.toml` | `version`, `requires-python` | `1.17.1`, `>=3.11` | `tests/test_version_property.py`, `ci/tests/test_package_metadata.py` |
| `pyproject.toml` | `[tool.setuptools.packages.find]`, `package-data` | `freecad.maxproframe`, `resources/**/*` | setuptools |
| `freecad/maxproframe/version.py` | `__version__` | `1.17.1` | The `MaxProFrameVersion` property of new profiles, trims, links and cutouts (`tests/test_version_property.py`) |

The add-on has no third-party runtime dependency (`pyproject.toml` `dependencies = []`); `safe_xml.py` uses
`defusedxml` only when it happens to be installed.

## CI/CD flow

The full CI policy, pinned runtimes and how to reproduce each job are in [docs/ci.md](../ci.md); this is the map.

| Workflow | Trigger | Jobs | What it proves |
|---|---|---|---|
| `.github/workflows/ci.yml` "CI" | PR to `main`, push to `main`, `workflow_dispatch` | `format` (Black, isort via `ci/check_format.py`, `ruff check freecad`, `bandit -ll -r freecad`); `targets` (reads `ci/targets.json`); `test` (one job per target shard, `ci/run_tests.py`; a draft PR runs only stable); `policy` (the CI policy tests, `ci/tests`); `native` (one gate per target) | Formatting and lint of changed files, the CI policy, the native suite on every pinned target |
| `.github/workflows/nightly.yml` "Nightly native flakiness" | daily cron `17 4 * * *`, `workflow_dispatch` | `flakiness`: the stable suite in all its shards, 1–7 times in order plus one shuffled run | Flaky tests on the stable target |
| `.github/workflows/weekly-bump.yml` "Weekly FreeCAD bump" | Wednesday cron `23 6 * * 3`, `workflow_dispatch` | `detect` (read-only, `ci/bump_weekly.py detect`), `open-pr` (write, `ci/bump_weekly.py apply`, opens a PR) | Keeps the pinned weekly FreeCAD in `ci/targets.json` current |

```mermaid
sequenceDiagram
    participant Dev as Maintainer
    participant GH as GitHub
    participant CI as ci.yml
    participant Run as ci/run_tests.py
    participant FC as Pinned FreeCAD
    Dev->>GH: open PR to main
    GH->>CI: pull_request
    CI->>CI: ci/changed_files.py plans the run
    CI->>CI: format job (Black, isort, ruff, bandit)
    CI->>CI: targets job reads ci/targets.json
    CI->>CI: policy job runs ci/tests
    loop each target shard
        CI->>Run: --target T --shard i/n --timeout s
        Run->>FC: launch offscreen with run-tests.FCMacro
        FC-->>Run: summary.json
        Run-->>CI: exit 0, non-zero on failure, 124 on timeout
    end
    CI->>CI: native gate per target (only blocking targets can fail)
    CI-->>GH: required checks
    Dev->>GH: merge
```

Required checks on `main` are `Native FreeCAD (stable)` and `Code Formatting (Black & isort)`
([ci.md: Required checks and gate jobs](../ci.md#required-checks-and-gate-jobs)). The CI scripts:

| Script | Role |
|---|---|
| `ci/changed_files.py` | Plans the run from the diff; documentation-only changes skip the native tests. |
| `ci/check_format.py` | Black and isort on changed Python files. |
| `ci/run_tests.py` | Launches FreeCAD offscreen in an isolated profile, enforces the timeout (exit 124), validates `summary.json`. |
| `ci/run-tests.FCMacro` | Runs inside FreeCAD: checks the runtime version against `ci/targets.json`, discovers and runs `tests/`. |
| `ci/crash_diagnosis.py`, `ci/gdb_driver.py`, `ci/native_diagnostics.py`, `ci/diagnostics.py` | Crash and timeout evidence ([ci.md](../ci.md#crash-diagnosis-automatic-diagnostic-only)). |
| `ci/bump_weekly.py` | Detects and applies a new weekly FreeCAD pin. |
| `ci/install_format_hook.py` | Installs the local pre-commit hook ([development](../development.md)). |

## Open questions

- Is a GitHub Release created for each tag, and by whom? The README links the releases page, but no workflow or tool
  creates one. (owner: sclMAX)
- Is there any plan for a pre-release channel (for example a second branch for testers)? (owner: sclMAX)
