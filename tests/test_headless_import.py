"""The scripting modules import under freecadcmd, where the GUI is not up."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import FreeCAD as App

REPO = Path(__file__).resolve().parents[1]

# Modules that hold the public factories an agent or a script calls without the GUI.
HEADLESS_MODULES = (
    "agent_tools",
    "create_bom",
    "create_end_miter_tool",
    "create_extend_cut_tool",
    "create_extruded_cutout_tool",
    "create_link",
    "create_notch_tool",
    "describe",
    "drill_hole",
    "folded_bar",
    "folded_corner",
    "interlock",
    "library_manager",
    "miter_finger_interlock",
    "parametric_line",
    "populate_ids",
    "profile",
    "profile_factory",
    "profile_pattern",
    "section_library",
    "tab_interlock",
)

CHILD_SCRIPT = """
import importlib, json, sys
import FreeCAD, freecad
freecad.__path__.insert(0, {package!r})
results = {{"gui_up": bool(FreeCAD.GuiUp)}}
for name in {modules!r}:
    try:
        importlib.import_module("freecad.maxproframe." + name)
        results[name] = "ok"
    except BaseException as error:
        results[name] = "%s: %s" % (type(error).__name__, error)
print("HEADLESS-RESULT " + json.dumps(results))
"""


def freecadcmd():
    """The command-line FreeCAD that ships next to the running FreeCAD."""
    bin_dir = Path(App.getHomePath()) / "bin"
    for name in ("freecadcmd", "FreeCADCmd", "FreeCADCmd.exe", "freecadcmd.exe"):
        candidate = bin_dir / name
        if candidate.is_file():
            return candidate
    return None


def run_headless(modules):
    """Import modules in a freecadcmd child and return its per-module results."""
    return run_in_freecadcmd(CHILD_SCRIPT.format(package=str(REPO / "freecad"), modules=list(modules)))


def run_in_freecadcmd(script, timeout=180):
    """Run ``script`` in a freecadcmd child and return the JSON it prints after "HEADLESS-RESULT ".

    The script goes through a file: freecadcmd 1.1.4 terminates on a ``-c`` text of a few kilobytes.
    """
    binary = freecadcmd()
    if binary is None:
        raise unittest.SkipTest(f"no freecadcmd in {App.getHomePath()}bin")
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "headless_script.py"
        path.write_text(script, encoding="utf-8")
        completed = subprocess.run(
            [str(binary), "-c", f"exec(compile(open({str(path)!r}, encoding='utf-8').read(), {str(path)!r}, 'exec'))"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=dict(os.environ),
        )
    for line in completed.stdout.splitlines():
        if line.startswith("HEADLESS-RESULT "):
            return json.loads(line[len("HEADLESS-RESULT ") :])
    raise AssertionError(
        f"freecadcmd exited {completed.returncode} without a result\n"
        f"stdout:\n{completed.stdout[-2000:]}\nstderr:\n{completed.stderr[-2000:]}"
    )


class HeadlessImportTest(unittest.TestCase):
    def test_every_scripting_module_imports_without_the_gui(self):
        results = run_headless(HEADLESS_MODULES)

        self.assertFalse(results.pop("gui_up"), "freecadcmd must run without the GUI")
        failures = {name: outcome for name, outcome in results.items() if outcome != "ok"}
        self.assertEqual({}, failures)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
