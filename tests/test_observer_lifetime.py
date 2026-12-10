"""Observer lifetime (odd/tasks/addons-220-review.md, S2; FreeCAD/Addons#220, M2).

Importing a module adds no document or selection observer. Each observer is installed on first use of its object
type (a Folded Bar, a Profile Pattern, a trim made or opened; an Interlock shown in the GUI), once, under its name in
``observers``; a module run again (``importlib.reload``) replaces its observer, so one only is ever active; closing the
last open document removes them all, after each has seen that document close.
"""

import importlib.util
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

import FreeCAD as App
from test_folded_bar_tools import FoldedBarToolsFixture, close_documents, remove_observers

from freecad.maxproframe import folded_bar, trimmed_profile
from freecad.maxproframe.create_end_miter_tool import make_end_miter_profile

MODULES = ("folded_bar", "trimmed_profile", "profile_pattern", "interlock_highlight")
PROBE = "test_observer_lifetime.Probe"


def observers():
    """The observer registry (imported when used: the tests of imports run without it)."""
    from freecad.maxproframe import observers as module

    return module


def load_copy(name):
    """The module ``freecad.maxproframe.<name>`` run again, as ``importlib.reload`` runs it, under another name: the
    module in use stays as it is."""
    origin = importlib.util.find_spec(f"freecad.maxproframe.{name}").origin
    spec = importlib.util.spec_from_file_location(f"mpf_observer_copy_{name}", origin)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def added(spy, kind):
    """The observers of class ``kind`` the spied ``addDocumentObserver`` was given."""
    return [call.args[0] for call in spy.call_args_list if isinstance(call.args[0], kind)]


def events():
    """Run what waits in the event loop of the GUI (the teardown of the observers waits there)."""
    if App.GuiUp:
        from PySide import QtWidgets

        QtWidgets.QApplication.processEvents()


def spy_document_observers():
    return (
        patch.object(App, "addDocumentObserver", wraps=App.addDocumentObserver),
        patch.object(App, "removeDocumentObserver", wraps=App.removeDocumentObserver),
    )


class Probe:
    """Counts the objects created in any document while it is installed."""

    def __init__(self):
        self.created = 0

    def slotCreatedObject(self, obj):
        self.created += 1


class ReloadedProbe(Probe):
    """``Probe`` as a module run again makes it: another class under the same name."""


class ImportTest(unittest.TestCase):
    def test_importing_a_module_adds_no_observer(self):
        selection = None
        if App.GuiUp:
            import FreeCADGui as Gui

            selection = Gui.Selection
        for name in MODULES:
            if name == "interlock_highlight" and selection is None:
                continue
            with self.subTest(module=name), patch.object(App, "addDocumentObserver") as document:
                if selection is not None:
                    with patch.object(selection, "addObserver") as selected:
                        load_copy(name)
                    selected.assert_not_called()
                else:
                    load_copy(name)
                document.assert_not_called()


class RegistryTest(unittest.TestCase):
    """The registry on its own: idempotent, replaced by another factory, emptied by the last document closed."""

    def setUp(self):
        # Closing the last document is what these tests do: none an earlier test left open may stay.
        close_documents()
        self.assertEqual([], list(App.listDocuments()))
        remove_observers(self)

    def new_document(self, name):
        doc = App.newDocument(name)
        name = doc.Name
        self.addCleanup(lambda: App.closeDocument(name) if name in App.listDocuments() else None)
        return doc

    def test_ensuring_twice_installs_once_and_another_factory_replaces_it(self):
        doc = self.new_document("ObserverRegistry")
        (add, remove) = spy_document_observers()
        with add as added_spy, remove as removed_spy:
            first = observers().ensure(PROBE, Probe)
            self.assertIs(first, observers().ensure(PROBE, Probe))
            # The module run again: its class is another one.
            second = observers().ensure(PROBE, ReloadedProbe)
            self.assertIs(second, observers().ensure(PROBE, ReloadedProbe))

        self.assertEqual([first, second], added(added_spy, Probe))
        self.assertEqual([first], added(removed_spy, Probe))
        self.assertIs(second, observers().installed()[PROBE])
        # FreeCAD calls the new one only.
        doc.addObject("App::FeaturePython", "Created")
        self.assertEqual((0, 1), (first.created, second.created))

    def test_closing_the_last_document_removes_every_observer(self):
        doc = self.new_document("ObserverRegistry")
        other = self.new_document("ObserverRegistryOther")
        probe = observers().ensure(PROBE, Probe)

        App.closeDocument(other.Name)
        self.assertIs(probe, observers().installed()[PROBE])

        App.closeDocument(doc.Name)
        events()
        self.assertEqual({}, observers().installed())
        doc = self.new_document("ObserverRegistry")
        doc.addObject("App::FeaturePython", "Created")
        self.assertEqual(0, probe.created)

    @unittest.skipUnless(App.GuiUp, "the GUI removes the observers from its event loop")
    def test_the_observers_stay_when_a_document_opens_before_the_teardown_runs(self):
        doc = self.new_document("ObserverRegistry")
        probe = observers().ensure(PROBE, Probe)

        # FreeCAD is still closing the document while the observers would be removed: removed later, from the event
        # loop, unless a document is open again by then.
        App.closeDocument(doc.Name)
        self.assertIs(probe, observers().installed()[PROBE])
        doc = self.new_document("ObserverRegistry")
        events()

        self.assertIs(probe, observers().installed()[PROBE])
        doc.addObject("App::FeaturePython", "Created")
        self.assertEqual(1, probe.created)

    @unittest.skipUnless(App.GuiUp, "the tree selection is a GUI observer")
    def test_an_interlock_shown_installs_the_tree_selection_once(self):
        import FreeCADGui as Gui

        from freecad.maxproframe import interlock_highlight
        from freecad.maxproframe.interlock import ViewProviderInterlock

        doc = self.new_document("ObserverRegistry")
        self.assertNotIn(interlock_highlight.TREE_SELECTION_OBSERVER_KEY, observers().installed())
        with patch.object(Gui.Selection, "addObserver", wraps=Gui.Selection.addObserver) as selected:
            for name in ("Interlock", "Interlock001"):
                ViewProviderInterlock(doc.addObject("App::FeaturePython", name).ViewObject)

        tree = interlock_highlight.TREE_SELECTION
        self.assertIs(tree, observers().installed()[interlock_highlight.TREE_SELECTION_OBSERVER_KEY])
        self.assertEqual([tree], [call.args[0] for call in selected.call_args_list if call.args[0] is tree])

    def test_without_the_gui_the_teardown_leaves_itself_to_the_next_install(self):
        doc = self.new_document("ObserverRegistry")
        probe = observers().ensure(PROBE, Probe)

        # FreeCAD is calling the teardown: it removes every other observer at once, not itself.
        (add, remove) = spy_document_observers()
        with patch.object(App, "GuiUp", False), add, remove as removed_spy:
            App.closeDocument(doc.Name)

        self.assertEqual({}, observers().installed())
        self.assertEqual([probe], [call.args[0] for call in removed_spy.call_args_list])
        doc = self.new_document("ObserverRegistry")
        doc.addObject("App::FeaturePython", "Created")
        self.assertEqual(0, probe.created)

        # The next install, outside FreeCAD's call, replaces the teardown left.
        (add, remove) = spy_document_observers()
        with add as added_spy, remove as removed_spy:
            again = observers().ensure(PROBE, Probe)
        self.assertEqual(1, len(added(removed_spy, observers().Teardown)))
        self.assertEqual(1, len(added(added_spy, observers().Teardown)))
        doc.addObject("App::FeaturePython", "Created")
        self.assertEqual(1, again.created)


class ObjectObserversTest(FoldedBarToolsFixture):
    """The observers of a Folded Bar and of a trim, installed by the objects that need them."""

    def setUp(self):
        super().setUp()
        remove_observers(self)

    def test_a_folded_bar_installs_one_new_piece_observer(self):
        (add, remove) = spy_document_observers()
        with add as added_spy, remove:
            self.make_legs()
            self.make_legs()

        (installed,) = added(added_spy, folded_bar.NewPieceObserver)
        self.assertIs(installed, observers().installed()[folded_bar.NEW_PIECE_OBSERVER_KEY])
        self.assertNotIn(trimmed_profile.TRIM_PLACEMENT_OBSERVER_KEY, observers().installed())

    def test_a_trim_installs_one_placement_observer_and_the_last_document_closed_clears_its_memory(self):
        (bottom, right, _, _), _ = self.make_legs()
        (add, remove) = spy_document_observers()
        with add as added_spy, remove:
            miter = make_end_miter_profile(right, [bottom])
            self.doc.recompute()
            make_end_miter_profile(bottom, [right])
            self.doc.recompute()

        (installed,) = added(added_spy, trimmed_profile.TrimPlacementObserver)
        self.assertIs(installed, observers().installed()[trimmed_profile.TRIM_PLACEMENT_OBSERVER_KEY])
        self.assertIn((self.doc.Name, miter.Name), trimmed_profile._TRIM_MOVES)
        # Its document is to be the last one closed.
        close_documents(but=(self.doc.Name,))
        self.assertEqual([self.doc.Name], list(App.listDocuments()))

        name = self.doc.Name
        App.closeDocument(name)
        events()
        installed = observers().installed()
        self.doc = App.newDocument(name)

        # Each observer saw the document close before it was removed.
        self.assertEqual([], [key for key in trimmed_profile._TRIM_MOVES if key[0] == name])
        self.assertEqual({}, installed)

    def test_a_selection_observer_that_cannot_be_added_leaves_no_document_observer(self):
        import FreeCADGui as Gui

        class Probe:
            pass

        (add, remove) = spy_document_observers()
        with (
            add as added_spy,
            remove as removed_spy,
            patch.object(Gui.Selection, "addObserver", side_effect=RuntimeError("no selection")),
        ):
            with self.assertRaises(RuntimeError):
                observers().ensure("probe-selection", Probe, selection=True)
        (probe,) = added(added_spy, Probe)
        self.assertEqual([probe], [call.args[0] for call in removed_spy.call_args_list])
        self.assertNotIn("probe-selection", observers().installed())

    def test_a_reopened_bar_installs_its_observer(self):
        (bottom, right, _, _), bar = self.make_legs()
        make_end_miter_profile(right, [bottom])
        self.doc.recompute()
        bar_name = bar.Name
        folder = tempfile.mkdtemp(prefix="mpf_observer_lifetime_")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, f"{self.doc.Name}.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        observers().remove_all()  # the cleanup of setUp installs them again

        (add, remove) = spy_document_observers()
        with add as added_spy, remove:
            # The cleanup of the fixture closes the document by this same name.
            self.doc = App.openDocument(path)

        self.assertIsNotNone(self.doc.getObject(bar_name))
        (installed,) = added(added_spy, folded_bar.NewPieceObserver)
        self.assertIs(installed, observers().installed()[folded_bar.NEW_PIECE_OBSERVER_KEY])
        # The trims of the file come back with their placement observer too.
        (trims,) = added(added_spy, trimmed_profile.TrimPlacementObserver)
        self.assertIs(trims, observers().installed()[trimmed_profile.TRIM_PLACEMENT_OBSERVER_KEY])

    def test_a_bar_of_a_module_run_again_replaces_the_observer(self):
        self.make_legs()
        before = observers().installed()[folded_bar.NEW_PIECE_OBSERVER_KEY]
        copy = load_copy("folded_bar")

        (add, remove) = spy_document_observers()
        with add as added_spy, remove as removed_spy:
            copy.FoldedBar(self.doc.addObject("Part::FeaturePython", "FoldedBar"))

        after = observers().installed()[copy.NEW_PIECE_OBSERVER_KEY]
        self.assertIsInstance(after, copy.NewPieceObserver)
        self.assertEqual([after], added(added_spy, copy.NewPieceObserver))
        self.assertEqual([before], added(removed_spy, folded_bar.NewPieceObserver))


if __name__ == "__main__":
    unittest.main()
