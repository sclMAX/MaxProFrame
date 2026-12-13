"""Without the GUI, a Folded Bar and a Profile Pattern follow a new piece at the next recompute, with no other call.

FreeCAD 1.1.4 never calls ``slotBeforeRecomputeDocument`` on a Python document observer under freecadcmd
(odd/tasks/headless-factories.md, L10 and L13): ``observers.PieceFollower`` still follows the new pieces in that
same recompute, once. The scenarios run in a freecadcmd child (``run_in_freecadcmd``).
"""

import sys
import unittest

from test_headless_factories import BUILDERS
from test_headless_import import REPO, run_in_freecadcmd

SCENARIOS = r"""
import json
import traceback

from freecad.maxproframe import folded_bar, profile_pattern

results = {"gui_up": bool(App.GuiUp)}
FOLLOWS = []


def counted(module, name):
    # Counts the follows of the observer, which calls the module function by its name.
    follow = getattr(module, name)

    def wrapper(doc):
        FOLLOWS.append(doc.Name)
        return follow(doc)

    setattr(module, name, wrapper)


counted(folded_bar, "follow_new_pieces")
counted(profile_pattern, "follow_newest_pieces")


def follows_during(call):
    FOLLOWS.clear()
    call()
    return len(FOLLOWS)


def touched(doc):
    return sorted(obj.Name for obj in doc.Objects if "Touched" in obj.State)


def scenario(function):
    try:
        results[function.__name__] = function()
    except BaseException as error:
        results[function.__name__] = {
            "error": "%s: %s" % (type(error).__name__, error), "trace": traceback.format_exc()[-3000:]
        }
    return function


@scenario
def bar_folds_new_cutout():
    from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout
    from freecad.maxproframe.unfolded_geometry import CornerSettings

    doc, path, bottom, right = frame("FollowBar")
    settings = CornerSettings(outer_radius=5.0, k_factor=0.4, key=False)
    bar = folded_bar.make_folded_bar([bottom, right], settings, doc=doc)
    doc.recompute()
    volume = bar.Shape.Volume
    hole = doc.addObject("Sketcher::SketchObject", "Hole")
    hole.Placement.Base = App.Vector(0, 0, 25)
    hole.addGeometry(Part.Circle(App.Vector(150, 0, 0), App.Vector(0, 0, 1), 5.0))
    top = next(
        f"Face{index}"
        for index, face in enumerate(bottom.Shape.Faces, start=1)
        if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).getAngle(App.Vector(0, 0, 1)) < 1e-6
    )
    cutout = make_extruded_cutout(hole, (bottom, top))
    # Only a document recompute follows: not the recompute of one object (the hole sketch stays to recompute).
    single = follows_during(cutout.recompute)
    follows = follows_during(doc.recompute)
    return {
        "follows single": single,
        "follows": follows,
        "segments": [obj.Name for obj in bar.Segments],
        "cutout": cutout.Name,
        "status": bar.getStatusString(),
        "cut": volume - bar.Shape.Volume > 1.0,
        "cutout shown": cutout.Visibility,
        "touched": touched(doc),
        "follows next": follows_during(doc.recompute),
    }


@scenario
def pattern_follows_new_trim():
    from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

    doc, path, bottom, right = frame("FollowPattern")
    direction = sketch(doc, ((0, 0, 0), (0, 1000, 0)))
    pattern = profile_pattern.make_profile_pattern(bottom, (direction, "Edge1"), count=3, pitch=200.0, doc=doc)
    doc.recompute()
    miter = make_end_miter_profile(bottom, [right])
    follows = follows_during(doc.recompute)
    return {
        "follows": follows,
        "linked": [copy.LinkedObject.Name for copy in pattern.Copies],
        "miter": miter.Name,
        "status": [obj.getStatusString() for obj in (pattern, miter)],
        "touched": touched(doc),
        "follows next": follows_during(doc.recompute),
    }


print("HEADLESS-RESULT " + json.dumps(results))
"""


class HeadlessFollowTest(unittest.TestCase):
    """A new cutout or trim is followed at the single recompute after it, in freecadcmd, without follow_* calls."""

    @classmethod
    def setUpClass(cls):
        prelude = f"import freecad\nfreecad.__path__.insert(0, {str(REPO / 'freecad')!r})\n"
        cls.results = run_in_freecadcmd(prelude + BUILDERS + SCENARIOS, timeout=600)

    def scenario(self, name):
        self.assertFalse(self.results["gui_up"], "freecadcmd must run without the GUI")
        result = self.results[name]
        self.assertNotIn("error", result, result.get("trace"))
        return result

    def test_folded_bar_folds_a_new_cutout_at_one_recompute(self):
        result = self.scenario("bar_folds_new_cutout")

        self.assertEqual(0, result["follows single"], "the recompute of one object follows nothing")
        self.assertEqual(1, result["follows"])
        self.assertEqual([result["cutout"], "Profile001"], result["segments"])
        self.assertEqual("Valid", result["status"])
        self.assertTrue(result["cut"], "the bar folds the cut of the cutout")
        self.assertFalse(result["cutout shown"], "the bar hides the piece it folds")
        self.assertEqual([], result["touched"])
        self.assertEqual(0, result["follows next"], "a recompute with nothing new follows nothing")

    def test_profile_pattern_follows_a_new_trim_at_one_recompute(self):
        result = self.scenario("pattern_follows_new_trim")

        self.assertEqual(1, result["follows"])
        self.assertEqual([result["miter"]] * 3, result["linked"])
        self.assertEqual(["Valid", "Valid"], result["status"])
        self.assertEqual([], result["touched"])
        self.assertEqual(0, result["follows next"], "a recompute with nothing new follows nothing")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
