#!/usr/bin/env python3
"""Select the native test modules a change can reach, from a static import graph (no FreeCAD needed).

The graph covers freecad/maxproframe/**.py and tests/*.py: `import`, `from ... import` (relative too) and
`importlib.import_module` / `importlib.util.find_spec` / `__import__` with a string literal. A module that imports
with a computed name depends on every runtime module. A test module is selected when it, or a module it reaches
through its imports, changed. A change the graph cannot map (ci/, resources, startup files, files that are not
plain modules) selects the full suite; documentation selects nothing.

Changed paths: `git diff <base>...HEAD` plus uncommitted and untracked files, or the explicit --paths.
"""

import argparse
import ast
import collections
import pathlib
import subprocess
import sys

PACKAGE = "freecad.maxproframe"
PACKAGE_DIR = pathlib.PurePosixPath("freecad/maxproframe")
RESOURCES_DIR = PACKAGE_DIR / "resources"
# FreeCAD loads these by path when the workbench starts; no test imports them the way the workbench does.
STARTUP_FILES = {"__init__.py", "init.py", "init_gui.py"}
IMPORT_CALLS = {"import_module", "find_spec", "__import__"}
DEFAULT_BASE = "origin/main"

Selection = collections.namedtuple("Selection", "modules fallback reasons")


def module_name(path):
    """The import name of a repository-relative .py path in the graph, or None."""
    path = pathlib.PurePosixPath(path)
    if path.suffix != ".py":
        return None
    if path.parent == pathlib.PurePosixPath("tests"):
        return path.stem
    if PACKAGE_DIR in path.parents and RESOURCES_DIR not in path.parents:
        return ".".join(path.with_suffix("").parts)
    return None


def imported_names(tree, name, is_package):
    """The names one module's AST imports, and whether it imports a computed name."""
    package = name.split(".") if is_package else name.split(".")[:-1]
    names, dynamic = set(), False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            parts = package[: len(package) - node.level + 1] if node.level else []
            base = ".".join(parts + ([node.module] if node.module else []))
            names.add(base)
            names.update(f"{base}.{alias.name}" for alias in node.names if alias.name != "*")
        elif isinstance(node, ast.Call):
            func = node.func
            called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
            if called not in IMPORT_CALLS or not node.args:
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                names.add(arg.value)
            else:
                dynamic = True
    names.discard("")
    return names, dynamic


def import_graph(root):
    """(importers by imported name, modules with computed imports, test modules, parse errors) of the tree."""
    root = pathlib.Path(root)
    importers, dynamic, tests, errors = collections.defaultdict(set), set(), set(), []
    files = sorted(root.glob(f"{PACKAGE_DIR}/**/*.py")) + sorted(root.glob("tests/*.py"))
    for path in files:
        relative = path.relative_to(root).as_posix()
        name = module_name(relative)
        if name is None:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=relative)
        except (SyntaxError, UnicodeDecodeError, ValueError) as exc:
            errors.append(f"{relative} cannot be parsed ({type(exc).__name__})")
            continue
        names, computed = imported_names(tree, name, path.name == "__init__.py")
        for imported in names:
            importers[imported].add(name)
        if computed:
            dynamic.add(name)
        if relative.startswith("tests/test_"):
            tests.add(name)
    return importers, dynamic, tests, errors


def classify(path, importers):
    """'docs', 'graph' or the reason the change selects the full suite."""
    pure = pathlib.PurePosixPath(path)
    top = pure.parts[0] if pure.parts else ""
    if top in ("docs", "odd") or (pure.suffix == ".md" and top != "freecad"):
        return "docs"
    if top == "ci":
        return f"{path} is ci/ test infrastructure (runner, macro, diagnostics)"
    if top == "freecad":
        if RESOURCES_DIR in pure.parents:
            return f"{path} is one of the resources, loaded by path and not imported"
        if pure.name in STARTUP_FILES:
            return f"{path} is a startup file FreeCAD loads by path"
        if module_name(path) is None:
            return f"{path} has an unknown file type in the runtime package"
        return "graph"
    if top == "tests":
        name = module_name(path)
        if name is None:
            return f"{path} is test infrastructure, not a plain importable module"
        if not name.startswith("test_") and not importers.get(name):
            return f"{path} is a tests/ helper not imported by any test module"
        return "graph"
    return f"{path} is outside the import graph"


def select(root, paths):
    """The test modules the changed ``paths`` reach, or the full-suite fallback reason."""
    root = pathlib.Path(root)
    importers, dynamic, tests, errors = import_graph(root)
    fallbacks, changed = list(errors), []
    for path in paths:
        kind = classify(path, importers)
        if kind == "graph":
            changed.append(module_name(path))
        elif kind != "docs":
            fallbacks.append(kind)
    if fallbacks:
        return Selection([], "; ".join(fallbacks), {})
    # Breadth-first from the changed modules to their importers; `via` keeps the first edge that reached a module.
    via = {name: None for name in changed}
    queue = collections.deque(changed)
    while queue:
        name = queue.popleft()
        reached = set(importers.get(name, ()))
        if name.startswith(PACKAGE + "."):
            reached |= dynamic
        for importer in sorted(reached - via.keys()):
            via[importer] = name
            queue.append(importer)
    reasons = {}
    for name in sorted(via.keys() & tests):
        if not (root / "tests" / f"{name}.py").is_file():
            continue  # A deleted test module has nothing to run.
        steps, current = [], name
        while via[current] is not None:
            target = via[current]
            if current not in importers.get(target, ()):
                steps.append("dynamic import")
            steps.append(target)
            current = target
        reasons[name] = " -> ".join(steps) + " (changed)" if steps else "changed"
    return Selection(sorted(reasons), None, reasons)


def git_lines(root, *args):
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip())
    return [line for line in done.stdout.splitlines() if line]


def changed_paths(root, base):
    """Paths changed since the merge base with ``base``, plus uncommitted and untracked files (renames as both)."""
    try:
        committed = git_lines(root, "diff", "--name-only", "--no-renames", f"{base}...HEAD", "--")
    except RuntimeError as exc:
        raise RuntimeError(f"cannot diff against {base}: {exc}") from exc
    local = git_lines(root, "diff", "--name-only", "--no-renames", "HEAD", "--")
    untracked = git_lines(root, "ls-files", "--others", "--exclude-standard")
    return sorted(set(committed + local + untracked))


def main():
    parser = argparse.ArgumentParser(description="List the native test modules (tests/test_*.py) a change reaches.")
    parser.add_argument(
        "--base",
        default=DEFAULT_BASE,
        help=f"Git ref the change is compared with: merge base to HEAD plus uncommitted and untracked files "
        f"(default: {DEFAULT_BASE})",
    )
    parser.add_argument(
        "--paths",
        nargs="+",
        metavar="PATH",
        help="Repository-relative changed paths to use instead of Git (--base is then ignored)",
    )
    parser.add_argument("--explain", action="store_true", help="Print the import chain that selected each module")
    args = parser.parse_args()
    root = pathlib.Path(__file__).resolve().parents[1]
    try:
        paths = args.paths if args.paths is not None else changed_paths(root, args.base)
    except RuntimeError as exc:
        sys.stderr.write(f"affected_tests error: {exc}\n")
        sys.exit(1)
    result = select(root, paths)
    if result.fallback:
        print(f"full suite: {result.fallback}")
    elif not result.modules:
        print("no test module is affected")
    for name in result.modules:
        print(f"{name}: {result.reasons[name]}" if args.explain else name)


if __name__ == "__main__":
    main()
