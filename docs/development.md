---
title: "Development: formatting, lint and releasing"
owner: sclMAX
sources:
  - .pre-commit-config.yaml
  - pyproject.toml
  - ci/requirements-dev.txt
  - ci/requirements-format.txt
  - ci/install_format_hook.py
  - tools/build_release_branch.py
verified: 95c3a0d0
status: current
---

# Automatic Python formatting

Install the hook once per clone. Python 3.12 with `venv` and network access are required for the tool installation and initial hook environment setup. From the repository root:

```sh
python3.12 -m venv .git/format-tools
PIP_NO_CACHE_DIR=1 .git/format-tools/bin/python -m pip install --no-cache-dir -r ci/requirements-dev.txt
/usr/bin/python3 ci/install_format_hook.py
```

The installer refuses an existing foreign hook or `core.hooksPath`; it does not overwrite either. It supports normal clones with a `.git` directory. The hook uses caches in the clone's Git common directory. The first commit may download hook environments. To prepare them beforehand, run:

```sh
PRE_COMMIT_HOME="$PWD/.git/pre-commit" VIRTUALENV_APP_DATA="$PWD/.git/virtualenv" PIP_CACHE_DIR="$PWD/.git/pip-cache" PIP_NO_CACHE_DIR=1 .git/format-tools/bin/python -m pre_commit install-hooks
```

On each commit, pre-commit runs isort then Black on staged Python files using `pyproject.toml`. If either modifies files, the commit stops: review the changes, stage the intended result explicitly, and commit again. Unstaged changes are temporarily stashed by pre-commit and restored. The hook never stages changes for you. CI remains the independent formatting check.

# Lint and security scan

The CI format job also lints the runtime package with ruff (rules in `pyproject.toml`) and scans it with bandit at medium and high severity. Both are pinned in `ci/requirements-format.txt`, so the venv above already has them. Run them before pushing:

```sh
.git/format-tools/bin/ruff check freecad
.git/format-tools/bin/bandit -ll -r freecad
```

A finding fails the build. Mark an accepted bandit finding with `# nosec <test id>` on its line and a comment that says why it is safe.

# Releasing

The FreeCAD Addon Manager installs the `release` branch. It holds only the addon: `package.xml`, `freecad/`, `README.md`, `CHANGELOG.md` and the `LICENSE*` files. Tests, CI, tools, documentation and design files stay on `main`, so the README links to them and to its images on `main`.

`tools/build_release_branch.py` builds the next release commit from a source commit, on top of the current `release` tip, so users get a fast-forward update. It works in a temporary index and does not change your working tree, index or checked-out branch. It never pushes. From the repository root, with `main` up to date and the version and changelog already bumped:

```sh
git fetch origin
git branch -f release origin/release     # only if your local release branch is missing or behind
python3 tools/build_release_branch.py --source origin/main --dry-run   # list the files, change nothing
python3 tools/build_release_branch.py --source origin/main
```

It refuses, without changing anything, when the source has no `package.xml` or `freecad/` or no readable `<version>`, when `release` already holds the same files, when `release` is checked out in a worktree, when the local `release` does not contain `origin/release`, or when git has no `user.name` and `user.email` for the commit. The file list is printed only once those checks pass. On success it prints the commands to publish by hand: review the commit, then push the branch and tag the source commit.

```sh
git log --stat -1 release
git push origin release
git tag v<version> <source commit> && git push origin v<version>
```
