"""docs/scripting.md: its worked example runs headless, as a script writer runs it, so the page cannot rot.

The one Python block under the "Worked example" heading runs in a freecadcmd child (``run_in_freecadcmd``); the
checks then read the document and the variables it left.
"""

import re
import sys
import unittest

from test_headless_import import REPO, run_in_freecadcmd

DOC = REPO / "docs" / "scripting.md"
SECTION = re.compile(r"^## Worked example\n(.*?)(?=^## |\Z)", re.S | re.M)
PYTHON_BLOCK = re.compile(r"^```python\n(.*?)^```", re.S | re.M)

CHECKS = """
import json, traceback
import FreeCAD

results = {"gui_up": bool(FreeCAD.GuiUp)}
scope = {"__name__": "__main__"}
try:
    exec(compile(EXAMPLE, "docs/scripting.md", "exec"), scope)
    from freecad.maxproframe.describe import describe

    doc, miters, bom, cut_list = scope["doc"], scope["miters"], scope["bom"], scope["cut_list"]
    results["invalid"] = [obj.Name for obj in doc.Objects if not obj.isValid()]
    results["described"] = [describe(miter) for miter in miters]
    results["sheets"] = [bom.Name, cut_list.Name]
    # BOM piece rows from row 3: Length in column E, Name (label) in N, a text cell (its quote dropped).
    rows = range(3, 3 + len(miters))
    results["bom"] = {
        bom.getContents("N%d" % row).removeprefix("'"): float(bom.getContents("E%d" % row)) for row in rows
    }
    # Cut list piece rows: Length in column D, Quantity in H.
    cuts = []
    for row in range(2, 100):
        quantity = cut_list.getContents("H%d" % row)
        if quantity.isdigit():
            cuts += [float(cut_list.getContents("D%d" % row))] * int(quantity)
    results["cut_list"] = sorted(cuts)
except BaseException:
    results["error"] = traceback.format_exc()
print("HEADLESS-RESULT " + json.dumps(results))
"""


def worked_example():
    """The Python block of the "Worked example" section of docs/scripting.md."""
    section = SECTION.search(DOC.read_text(encoding="utf-8"))
    if section is None:
        raise AssertionError(f"{DOC} has no '## Worked example' section")
    (block,) = PYTHON_BLOCK.findall(section.group(1))
    return block


class ScriptingDocExampleTest(unittest.TestCase):
    """The worked example builds a mitered rectangular frame and its BOM under freecadcmd."""

    @classmethod
    def setUpClass(cls):
        prelude = (
            f"import freecad\nfreecad.__path__.insert(0, {str(REPO / 'freecad')!r})\nEXAMPLE = {worked_example()!r}\n"
        )
        cls.results = run_in_freecadcmd(prelude + CHECKS, timeout=600)

    def setUp(self):
        self.assertFalse(self.results["gui_up"], "freecadcmd must run without the GUI")
        self.assertNotIn("error", self.results, self.results.get("error"))

    def test_example_builds_four_mitered_tubes(self):
        self.assertEqual([], self.results["invalid"])
        described = self.results["described"]
        self.assertEqual([440.0, 440.0, 640.0, 640.0], sorted(round(piece["length"], 3) for piece in described))
        for piece in described:
            self.assertEqual(("EndMiter", "global"), (piece["type"], piece["frame"]))
            self.assertEqual([], piece["unresolved_treatments"])
            for end in "AB":
                (treatment,) = piece["ends"][end]
                self.assertEqual("miter", treatment["type"], (piece["name"], end))
                self.assertAlmostEqual(45.0, treatment["angle"], places=3, msg=(piece["name"], end))

    def test_bom_and_cut_list_give_the_described_lengths(self):
        described = self.results["described"]
        bom_sheet, cut_list_sheet = self.results["sheets"]
        self.assertEqual(bom_sheet + "_CutList", cut_list_sheet)
        self.assertEqual({piece["label"]: round(piece["length"], 1) for piece in described}, self.results["bom"])
        self.assertEqual(sorted(round(piece["length"], 1) for piece in described), self.results["cut_list"])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
