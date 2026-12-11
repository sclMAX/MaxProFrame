#!/usr/bin/env python3
"""Build the `release` branch, the one the FreeCAD Addon Manager installs, with only the addon files.

The release commit holds package.xml, freecad/, README.md, CHANGELOG.md and the LICENSE* files of a source commit
(HEAD by default), with the current release tip as its parent, so users' updates stay fast-forwards. It is built with
git plumbing in a temporary index: the working tree, the index and HEAD are left as they are.

Nothing is pushed or published (odd/tasks/ci-policy.md S6): the tool prints the push and tag commands to run by hand.

    python3 tools/build_release_branch.py [--source main] [--branch release] [--dry-run]
"""

import argparse
import fnmatch
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

RELEASE_FILES = ("package.xml", "README.md", "CHANGELOG.md")
RELEASE_DIRS = ("freecad",)
RELEASE_FILE_PATTERNS = ("LICENSE*",)
REMOTE = "origin"
PACKAGE_NAMESPACE = "{https://wiki.freecad.org/Package_Metadata}"


class ReleaseError(Exception):
    """A condition under which no release is built; the message tells the user why."""


def is_release_path(path):
    """Whether a repository path (slash separated, relative to the root) belongs on the release branch."""
    parts = path.strip("/").split("/")
    top = parts[0]
    if len(parts) > 1:
        return top in RELEASE_DIRS
    return top in RELEASE_FILES or any(fnmatch.fnmatchcase(top, pattern) for pattern in RELEASE_FILE_PATTERNS)


def git(*args, env=None, input_text=None, check=True):
    result = subprocess.run(["git", *args], capture_output=True, text=True, env=env, input=input_text, check=False)
    if check and result.returncode != 0:
        raise ReleaseError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def resolve(rev):
    """The object name of rev, or None when it does not exist."""
    result = git("rev-parse", "--verify", "--quiet", rev, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def tree_entries(commit):
    """Every file of the commit as (mode, type, object, path), in git's order."""
    output = git("ls-tree", "-r", "-z", "--full-tree", commit).stdout
    entries = []
    for record in filter(None, output.split("\0")):
        meta, path = record.split("\t", 1)
        mode, kind, obj = meta.split(" ")
        entries.append((mode, kind, obj, path))
    return entries


def release_entries(commit, source):
    entries = [entry for entry in tree_entries(commit) if is_release_path(entry[3])]
    paths = {entry[3] for entry in entries}
    if "package.xml" not in paths:
        raise ReleaseError(f"{source} has no package.xml at its root: it is not the addon source")
    if not any(path.startswith("freecad/") for path in paths):
        raise ReleaseError(f"{source} has no freecad/ package: it is not the addon source")
    return entries


def package_version(commit):
    text = git("show", f"{commit}:package.xml").stdout
    try:
        # Trusted input: the project's own package.xml from a commit of this repository, not a user file.
        root = ET.fromstring(text)  # nosec B314
    except ET.ParseError as exc:
        raise ReleaseError(f"package.xml cannot be read: {exc}") from exc
    for tag in (f"{PACKAGE_NAMESPACE}version", "version"):
        element = root.find(tag)
        if element is not None and (element.text or "").strip():
            return element.text.strip()
    raise ReleaseError("package.xml has no <version>")


def checked_out_in(branch_ref):
    """The worktrees that have branch_ref checked out; moving it would change their files."""
    output = git("worktree", "list", "--porcelain").stdout
    worktrees, current = [], None
    for line in output.splitlines():
        if line.startswith("worktree "):
            current = line[len("worktree ") :]
        elif line == f"branch {branch_ref}":
            worktrees.append(current)
    return worktrees


def target_tip(branch):
    branch_ref = f"refs/heads/{branch}"
    worktrees = checked_out_in(branch_ref)
    if worktrees:
        raise ReleaseError(f"{branch} is checked out in {', '.join(worktrees)}: switch that worktree to another branch")
    tip = resolve(f"{branch_ref}^{{commit}}")
    published = resolve(f"refs/remotes/{REMOTE}/{branch}^{{commit}}")
    if published and published != tip:
        is_ancestor = tip and git("merge-base", "--is-ancestor", published, tip, check=False).returncode == 0
        if not is_ancestor:
            raise ReleaseError(
                f"the local {branch} branch does not contain {REMOTE}/{branch}: the release would not be a "
                f"fast-forward for users. Update it first: git fetch {REMOTE} && git branch -f {branch} "
                f"{REMOTE}/{branch}"
            )
    return tip


def check_identity():
    """commit-tree needs an author and a committer; say so plainly instead of git's raw prompt."""
    for variable in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        if git("var", variable, check=False).returncode != 0:
            raise ReleaseError(
                "git does not know who makes the release commit: set user.name and user.email "
                '(git config user.name "Your Name" && git config user.email you@example.com)'
            )


def write_tree(entries):
    """Write the tree of entries through a temporary index, never the user's one."""
    with tempfile.TemporaryDirectory(prefix="mpf-release-index-") as scratch:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(scratch, "index"))
        git("read-tree", "--empty", env=env)
        index_info = "".join(f"{mode} {obj}\t{path}\0" for mode, _kind, obj, path in entries)
        git("update-index", "-z", "--index-info", env=env, input_text=index_info)
        return git("write-tree", env=env).stdout.strip()


def build(source, branch, dry_run):
    checked = git("check-ref-format", "--branch", branch, check=False)
    # --branch also expands shorthands such as @{-1}: the name must be a branch name as written.
    if checked.returncode != 0 or checked.stdout.strip() != branch:
        raise ReleaseError(f"{branch!r} is not a valid branch name")
    commit = resolve(f"{source}^{{commit}}")
    if commit is None:
        raise ReleaseError(f"{source} is not a commit of this repository")
    entries = release_entries(commit, source)
    version = package_version(commit)
    tip = target_tip(branch)
    if tip is not None and tree_entries(tip) == entries:
        raise ReleaseError(f"nothing to release: {branch} ({tip[:7]}) already holds these files")
    check_identity()

    # Only now, with every refusal checked, the files are listed.
    if dry_run:
        print(
            f"Dry run: {branch} would get these {len(entries)} files from {source} ({commit[:7]}), "
            f"MaxProFrame {version}; nothing is changed."
        )
        print_files(entries)
        return 0

    tree = write_tree(entries)
    message = f"release: MaxProFrame {version} from {commit[:7]}\n\nSource commit: {commit}\n"
    parent_args = ["-p", tip] if tip else []
    new = git("commit-tree", tree, *parent_args, input_text=message).stdout.strip()
    # The expected old value makes the update fail if the branch moved meanwhile ("" means it must not exist).
    git(
        "update-ref", "-m", f"build_release_branch: {version} from {commit[:7]}", f"refs/heads/{branch}", new, tip or ""
    )

    print(
        f"Created {new[:7]} on {branch} (parent {tip[:7] if tip else 'none'}): MaxProFrame {version} from "
        f"{source} ({commit[:7]}), {len(entries)} files. Nothing was pushed."
    )
    print_files(entries)
    print("Review it, then publish it by hand:")
    print(f"  git log --stat -1 {branch}")
    print(f"  git push {REMOTE} {branch}")
    print(f"  git tag v{version} {commit} && git push {REMOTE} v{version}")
    return 0


def print_files(entries):
    for _mode, _kind, _obj, path in entries:
        print(f"  {path}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--source", default="HEAD", help="commit to release (default: HEAD)")
    parser.add_argument("--branch", default="release", help="branch to update (default: release)")
    parser.add_argument("--dry-run", action="store_true", help="list the release files and change nothing")
    args = parser.parse_args(argv)
    try:
        return build(args.source, args.branch, args.dry_run)
    except ReleaseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
