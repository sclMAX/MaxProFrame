"""Without the GUI, a Folded Bar and a Profile Pattern follow a new piece at the next recompute, with no other call.

FreeCAD 1.1.4 never calls ``slotBeforeRecomputeDocument`` on a Python document observer under freecadcmd
(odd/tasks/headless-factories.md, L10 and L13): ``observers.PieceFollower`` still follows the new pieces in that
same recompute, once. The scenarios run in a freecadcmd child (``run_in_freecadcmd``).
"""

import sys
import unittest

from test_headless_factories import BUILDERS
from test_headless_import import REPO, run_in_freecadcmd

from freecad.maxproframe import observers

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


class StateAt:
    # The State of ``watched`` when the recompute has computed ``at``, and whether FreeCAD called
    # ``slotBeforeRecomputeDocument`` (FreeCAD 26.3 does, 1.1.4 without the GUI does not).
    def __init__(self, watched, at):
        self.watched, self.at, self.state, self.before = watched, at, None, False

    def slotBeforeRecomputeDocument(self, doc):
        self.before = True

    def slotRecomputedObject(self, obj):
        if obj.Name == self.at.Name and self.state is None:
            self.state = list(self.watched.State)


def touched_bar_with_new_cutout(name, unfold=False):
    # A Folded Bar, with its Unfolded Bar when ``unfold``, touched (a setting of its corner changed) before a cutout is
    # made in the top wall of its first tube: (doc, bar, Unfolded Bar or None, cutout, height inside that wall).
    from freecad.maxproframe.create_extruded_cutout_tool import make_extruded_cutout
    from freecad.maxproframe.unfolded_geometry import CornerSettings

    doc, path, bottom, right = frame(name)
    settings = CornerSettings(outer_radius=5.0, k_factor=0.4, key=False)
    bar = folded_bar.make_folded_bar([bottom, right], settings, doc=doc)
    doc.recompute()
    unfolded = folded_bar.make_unfolded_bar(bar, doc=doc) if unfold else None
    bar.Corners[0].OuterRadius = 6.0
    hole = doc.addObject("Sketcher::SketchObject", "Hole")
    hole.Placement.Base = App.Vector(0, 0, 25)
    hole.addGeometry(Part.Circle(App.Vector(150, 0, 0), App.Vector(0, 0, 1), 5.0))
    index, face = next(
        (index, face)
        for index, face in enumerate(bottom.Shape.Faces, start=1)
        if isinstance(face.Surface, Part.Plane) and face.normalAt(0, 0).getAngle(App.Vector(0, 0, 1)) < 1e-6
    )
    cutout = make_extruded_cutout(hole, (bottom, f"Face{index}"))
    return doc, bar, unfolded, cutout, face.CenterOfMass.z - 1.0


def recompute_watching(doc, bar, cutout):
    # (follows, StateAt) of one recompute of ``doc``.
    at = StateAt(bar, cutout)
    App.addDocumentObserver(at)
    try:
        follows = follows_during(doc.recompute)
    finally:
        App.removeDocumentObserver(at)
    return follows, at


@scenario
def touched_bar_folds_new_cutout():
    # Without ``slotBeforeRecomputeDocument`` the recompute computes the touched bar before the new cutout, against
    # the tube it linked (it fails then: ``bar at cutout``), and the bar is computed again once the recompute is over.
    doc, bar, unfolded, cutout, wall = touched_bar_with_new_cutout("FollowTouchedBar")
    follows, at = recompute_watching(doc, bar, cutout)
    return {
        "follows": follows,
        "before": at.before,
        "bar at cutout": at.state,
        "segments": [obj.Name for obj in bar.Segments],
        "cutout": cutout.Name,
        "status": bar.getStatusString(),
        "hole cut": not bar.Shape.isInside(App.Vector(150, 0, wall), 1e-6, True),
        "wall kept": bar.Shape.isInside(App.Vector(100, 0, wall), 1e-6, True),
        "cutout shown": cutout.Visibility,
        "touched": touched(doc),
        "follows next": follows_during(doc.recompute),
    }


@scenario
def touched_bar_and_its_unfold_fold_new_cutout():
    # The Unfolded Bar uses the bar: computed again after it in that same recompute, it unfolds the cut too.
    doc, bar, unfolded, cutout, wall = touched_bar_with_new_cutout("FollowTouchedUnfold", unfold=True)
    follows, at = recompute_watching(doc, bar, cutout)
    return {
        "follows": follows,
        "segments": [obj.Name for obj in bar.Segments],
        "cutout": cutout.Name,
        "status": [bar.getStatusString(), unfolded.getStatusString()],
        "hole cut": not bar.Shape.isInside(App.Vector(150, 0, wall), 1e-6, True),
        # The Unfolded Bar against the bar's own unfold now, which holds the cut.
        "unfolded volume": unfolded.Shape.Volume,
        "bar unfold volume": bar.Proxy.unfolded_bar(bar).shape.Volume,
        "touched": touched(doc),
        "follows next": follows_during(doc.recompute),
    }


@scenario
def unfold_of_a_bar_failing_again_stays_touched():
    # The bar fails at every compute (its fold raises): the recompute leaves its Unfolded Bar touched, and so does the
    # bar's compute once more at its end, which fails again (L26).
    doc, bar, unfolded, cutout, wall = touched_bar_with_new_cutout("FollowFailingBar", unfold=True)
    # Touched as an Unfolded Bar not computed yet is: the recompute skips it once its bar has failed.
    unfolded.touch()
    fold, unfolded_bar = folded_bar.fold_bar, folded_bar.FoldedBar.unfolded_bar
    unfolds = []

    def refused(*args, **kwargs):
        raise RuntimeError("fold refused by the test")

    def counted_unfold(proxy, obj):
        # What the Unfolded Bar's compute asks its bar first (FreeCAD keeps the proxy's own execute: not patched).
        unfolds.append(obj.Name)
        return unfolded_bar(proxy, obj)

    folded_bar.fold_bar, folded_bar.FoldedBar.unfolded_bar = refused, counted_unfold
    try:
        follows = follows_during(doc.recompute)
    finally:
        folded_bar.fold_bar, folded_bar.FoldedBar.unfolded_bar = fold, unfolded_bar
    return {
        "follows": follows,
        "bar": bar.Name,
        "unfolded": unfolded.Name,
        "bar state": list(bar.State),
        "unfolded computed": len(unfolds),
        "touched": touched(doc),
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

    def test_touched_folded_bar_folds_a_new_cutout_at_one_recompute(self):
        result = self.scenario("touched_bar_folds_new_cutout")

        if not result["before"]:
            # FreeCAD 1.1.4 without the GUI: the follow comes too late for the bar's first compute.
            self.assertIn("Invalid", result["bar at cutout"], "the recompute computes the touched bar first")
        self.assertEqual(1, result["follows"])
        self.assertEqual([result["cutout"], "Profile001"], result["segments"])
        self.assertEqual("Valid", result["status"])
        self.assertTrue(result["hole cut"], "the bar folds the cut of the cutout")
        self.assertTrue(result["wall kept"], "the bar keeps the wall away from the cutout")
        self.assertFalse(result["cutout shown"], "the bar hides the piece it folds")
        self.assertEqual([], result["touched"])
        self.assertEqual(0, result["follows next"], "a recompute with nothing new follows nothing")

    def test_the_unfolded_bar_of_a_touched_folded_bar_unfolds_a_new_cutout_at_one_recompute(self):
        result = self.scenario("touched_bar_and_its_unfold_fold_new_cutout")

        self.assertEqual(1, result["follows"])
        self.assertEqual([result["cutout"], "Profile001"], result["segments"])
        self.assertEqual(["Valid", "Valid"], result["status"])
        self.assertTrue(result["hole cut"], "the bar folds the cut of the cutout")
        self.assertAlmostEqual(result["bar unfold volume"], result["unfolded volume"], delta=1e-3)
        self.assertEqual([], result["touched"])
        self.assertEqual(0, result["follows next"], "a recompute with nothing new follows nothing")

    def test_the_unfolded_bar_of_a_folded_bar_that_fails_again_stays_touched(self):
        result = self.scenario("unfold_of_a_bar_failing_again_stays_touched")

        self.assertEqual(1, result["follows"])
        self.assertIn("Invalid", result["bar state"])
        self.assertEqual(0, result["unfolded computed"], ("nothing computes the user of a failed bar", result))
        self.assertIn(result["bar"], result["touched"])
        self.assertIn(result["unfolded"], result["touched"], "as FreeCAD leaves the users of a failed object")

    def test_profile_pattern_follows_a_new_trim_at_one_recompute(self):
        result = self.scenario("pattern_follows_new_trim")

        self.assertEqual(1, result["follows"])
        self.assertEqual([result["miter"]] * 3, result["linked"])
        self.assertEqual(["Valid", "Valid"], result["status"])
        self.assertEqual([], result["touched"])
        self.assertEqual(0, result["follows next"], "a recompute with nothing new follows nothing")


class FakeDoc:
    """What ``PieceFollower`` reads on a document."""

    def __init__(self, name="Doc"):
        self.Name = name
        self.Recomputing = False
        self.Restoring = False
        self.Objects = []
        # Names of the objects computed by ``FakeObj.recompute``, in order.
        self.computed = []


class FakeObj:
    """An object of ``doc``: a follower (``follower``) or a piece; ``recompute`` signals ``observer`` as FreeCAD does,
    sets or clears ``Invalid`` and returns ``valid`` (FreeCAD leaves the touch to the caller)."""

    def __init__(self, doc, name, follower=False, observer=None):
        self.Document = doc
        self.Name = name
        self.follower = follower
        self.observer = observer
        self.valid = True
        self.State = []
        self.InList = []
        self.PropertiesList = ["TrimmedBody"]
        self.recomputes = 0
        doc.Objects.append(self)

    @property
    def OutList(self):
        # The objects of the document that ``InList`` says it uses.
        return [obj for obj in self.Document.Objects if self in obj.InList]

    def recompute(self):
        self.recomputes += 1
        self.Document.computed.append(self.Name)
        self.observer.slotRecomputedObject(self)
        self.State = [state for state in self.State if state != "Invalid"] + ([] if self.valid else ["Invalid"])
        return self.valid

    def purgeTouched(self):
        self.State = [state for state in self.State if state != "Touched"]

    def touch(self):
        if "Touched" not in self.State:
            self.State.append("Touched")


class Follower(observers.PieceFollower):
    """Counts its follows."""

    def __init__(self):
        super().__init__()
        self.follows = 0

    def follow(self, doc):
        self.follows += 1

    def concerns(self, doc):
        return True

    def is_follower(self, obj):
        return obj.follower


class FollowerSlotsTest(unittest.TestCase):
    """The slots of ``PieceFollower`` called as FreeCAD calls them, with and without ``slotBeforeRecomputeDocument``."""

    def setUp(self):
        self.observer = Follower()
        self.doc = FakeDoc()
        self.piece = FakeObj(self.doc, "Piece", observer=self.observer)

    def new_piece(self):
        # A trim, cutout or hole made outside a recompute: its link marks the document.
        self.observer.slotChangedObject(self.piece, "TrimmedBody")

    def recompute_without_before(self, ends=True):
        # FreeCAD 1.1.4 without the GUI: the objects computed, then the end (none when the recompute raised).
        self.doc.Recomputing = True
        for obj in list(self.doc.Objects):
            self.observer.slotRecomputedObject(obj)
        if ends:
            self.observer.slotRecomputedDocument(self.doc)
        self.doc.Recomputing = False

    def test_a_new_piece_after_a_recompute_that_did_not_end_is_followed(self):
        self.new_piece()
        self.recompute_without_before(ends=False)
        self.assertEqual(1, self.observer.follows)

        self.new_piece()
        self.recompute_without_before()

        self.assertEqual(2, self.observer.follows)

    def test_the_recompute_of_one_object_after_a_recompute_that_did_not_end_lets_the_next_one_follow(self):
        self.new_piece()
        self.doc.Recomputing = True
        self.observer.slotRecomputedObject(self.piece)
        # Marked during that recompute (a follow that failed marks again), which then raised.
        self.observer.wait(self.doc)
        self.doc.Recomputing = False
        self.piece.observer.slotRecomputedObject(self.piece)

        self.recompute_without_before()

        self.assertEqual(2, self.observer.follows)

    def test_a_mark_during_a_recompute_without_before_waits_for_the_next_recompute(self):
        # Pinning: once per recompute, as before.
        self.new_piece()
        self.doc.Recomputing = True
        self.observer.slotRecomputedObject(self.piece)
        self.observer.wait(self.doc)
        self.observer.slotRecomputedObject(self.piece)
        self.observer.slotRecomputedDocument(self.doc)
        self.doc.Recomputing = False
        self.assertEqual(1, self.observer.follows)

        self.recompute_without_before()

        self.assertEqual(2, self.observer.follows)

    def test_with_before_a_recompute_follows_once_and_computes_nothing_again(self):
        # Pinning: the GUI and FreeCAD 26.3 path is unchanged.
        bar = FakeObj(self.doc, "Bar", follower=True, observer=self.observer)
        bar.State = ["Touched"]
        self.new_piece()
        self.doc.Recomputing = True
        self.observer.slotBeforeRecomputeDocument(self.doc)
        self.observer.wait(self.doc)
        for obj in self.doc.Objects:
            self.observer.slotRecomputedObject(obj)
        self.observer.slotRecomputedDocument(self.doc)
        self.doc.Recomputing = False

        self.assertEqual(1, self.observer.follows)
        self.assertEqual(0, bar.recomputes)
        self.assertTrue(self.observer.is_waiting(self.doc), "the mark made during the recompute waits for the next")

    def followed_at_first_object(self, failed):
        # A recompute without before that follows at its first object and leaves ``failed`` touched and invalid
        # (computed against the piece they linked before the follow); a mark made then waits. Still recomputing.
        self.new_piece()
        self.doc.Recomputing = True
        self.observer.slotRecomputedObject(self.piece)
        for obj in failed:
            obj.State = ["Touched", "Invalid"]
        self.observer.wait(self.doc)

    def touched(self):
        return [obj.Name for obj in self.doc.Objects if "Touched" in obj.State]

    def test_a_follower_left_touched_by_a_recompute_that_followed_is_computed_once_more_with_its_users(self):
        bar = FakeObj(self.doc, "Bar", follower=True, observer=self.observer)
        user = FakeObj(self.doc, "Unfolded", observer=self.observer)
        bar.InList = [user]
        self.followed_at_first_object([bar])
        self.observer.slotRecomputedDocument(self.doc)

        self.assertEqual(["Bar", "Unfolded"], self.doc.computed)
        self.assertEqual([], self.touched(), "one recompute leaves nothing touched")
        self.assertEqual(1, self.observer.follows, "the objects computed again are no recompute that follows")
        self.assertTrue(self.observer.is_waiting(self.doc))
        self.doc.Recomputing = False

        self.recompute_without_before()

        self.assertEqual(2, self.observer.follows)
        self.assertEqual(["Bar", "Unfolded"], self.doc.computed, "nothing left touched: nothing computed again")

    def test_the_users_of_a_follower_computed_once_more_are_computed_after_what_they_use(self):
        bar = FakeObj(self.doc, "Bar", follower=True, observer=self.observer)
        unfolded = FakeObj(self.doc, "Unfolded", observer=self.observer)
        drawing = FakeObj(self.doc, "Drawing", observer=self.observer)
        # The drawing uses the bar and the Unfolded Bar, which uses the bar too.
        bar.InList = [drawing, unfolded]
        unfolded.InList = [drawing]
        self.followed_at_first_object([bar])
        self.observer.slotRecomputedDocument(self.doc)

        self.assertEqual(["Bar", "Unfolded", "Drawing"], self.doc.computed)
        self.assertEqual([], self.touched())

    def test_the_users_of_a_follower_that_fails_again_are_not_computed(self):
        bar = FakeObj(self.doc, "Bar", follower=True, observer=self.observer)
        user = FakeObj(self.doc, "Unfolded", observer=self.observer)
        bar.InList = [user]
        bar.valid = False
        self.followed_at_first_object([bar])
        self.observer.slotRecomputedDocument(self.doc)

        self.assertEqual(["Bar"], self.doc.computed)
        self.assertEqual(["Bar"], self.touched(), "the bar stays to recompute, as FreeCAD leaves a failed object")

    def test_a_touched_user_of_a_follower_that_fails_again_is_not_computed_and_stays_touched(self):
        # R3-users-of-refailing-follower-recomputed / R4-refollow-user-of-failed-follower (L26): the recompute left
        # the user of the failed bar touched; computed against the bar failing again, it would pass as up to date.
        bar = FakeObj(self.doc, "Bar", follower=True, observer=self.observer)
        user = FakeObj(self.doc, "Unfolded", observer=self.observer)
        bar.InList = [user]
        bar.valid = False
        self.followed_at_first_object([bar])
        user.State = ["Touched"]
        self.observer.slotRecomputedDocument(self.doc)

        self.assertEqual(["Bar"], self.doc.computed)
        self.assertEqual(["Bar", "Unfolded"], self.touched(), "as FreeCAD leaves the users of a failed object")

    def test_a_touched_object_is_computed_only_when_all_it_uses_in_the_pass_ended_valid_and_untouched(self):
        # The Unfolded Bar uses a bar computed again and one that fails again; the drawing uses the Unfolded Bar.
        bar = FakeObj(self.doc, "Bar", follower=True, observer=self.observer)
        failing = FakeObj(self.doc, "Failing", follower=True, observer=self.observer)
        unfolded = FakeObj(self.doc, "Unfolded", observer=self.observer)
        drawing = FakeObj(self.doc, "Drawing", observer=self.observer)
        bar.InList = [unfolded]
        failing.InList = [unfolded]
        unfolded.InList = [drawing]
        failing.valid = False
        self.followed_at_first_object([bar, failing])
        unfolded.State = ["Touched"]
        drawing.State = ["Touched"]
        self.observer.slotRecomputedDocument(self.doc)

        self.assertEqual(["Bar", "Failing"], sorted(self.doc.computed))
        self.assertEqual(["Failing", "Unfolded", "Drawing"], self.touched())

    def test_after_a_recompute_that_did_not_end_the_next_one_alone_takes_its_mark(self):
        # Pinning (R4-stuck-mark-immediate-retry): with nothing done in the document in between, the recompute right
        # after one that ended without slotRecomputedDocument finds that one's mark. It follows nothing (never twice)
        # and computes once more the followers it leaves touched; the mark goes at its end, so the next one follows.
        bar = FakeObj(self.doc, "Bar", follower=True, observer=self.observer)
        self.followed_at_first_object([])
        self.doc.Recomputing = False
        self.assertEqual(1, self.observer.follows)

        self.doc.Recomputing = True
        for obj in list(self.doc.Objects):
            self.observer.slotRecomputedObject(obj)
        bar.State = ["Touched", "Invalid"]
        self.observer.slotRecomputedDocument(self.doc)
        self.doc.Recomputing = False

        self.assertEqual(1, self.observer.follows)
        self.assertEqual(["Bar"], self.doc.computed)
        self.assertTrue(self.observer.is_waiting(self.doc))

        self.recompute_without_before()

        self.assertEqual(2, self.observer.follows)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
