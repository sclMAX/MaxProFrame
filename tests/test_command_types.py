"""Every MaxProFrame command declares the CmdType FreeCAD uses to enable it while a task dialog is open.

Commands that change the document wait for the open task dialog (AlterDoc); the ones that do not stay usable inside it
(ForEdit).
"""

import importlib
import pkgutil
import unittest

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

import freecad.maxproframe as maxproframe
from freecad.maxproframe.ff_tools import COMMANDS
from freecad.maxproframe.init_gui import MaxProFrame  # noqa: F401 (registers the workbench)

ALTER_DOC = (
    "MaxProFrame_AddExtrudeCutout",
    "MaxProFrame_CreateBOM",
    "MaxProFrame_CreateBalloons",
    "MaxProFrame_CreatePieceTable",
    "MaxProFrame_CreateProfiles",
    "MaxProFrame_DrillHole",
    "MaxProFrame_EndMiter",
    "MaxProFrame_ExtendCut",
    "MaxProFrame_FoldedBar",
    "MaxProFrame_Interlock",
    "MaxProFrame_Link",
    "MaxProFrame_Notch",
    "MaxProFrame_ParametricLine",
    "MaxProFrame_PopulateIDs",
    "MaxProFrame_ProfilePattern",
    "MaxProFrame_RecomputeFrameForgeObjects",
    "MaxProFrame_RefreshBalloons",
    "MaxProFrame_ResetIDs",
    "MaxProFrame_UnfoldBar",
)
# What each command declares. Without a CmdType FreeCAD takes a Python command for AlterDoc, Alter3DView and
# AlterSelection, and disables it while a task dialog is open.
EXPECTED = dict.fromkeys(ALTER_DOC, "AlterDoc")
# They change nothing in the document, so they stay usable beside an open panel: the library manager edits only the
# profile libraries (beside Create Profile), the export only writes PDF files of the pages.
EXPECTED["MaxProFrame_ManageProfileLibraries"] = "ForEdit"
EXPECTED["MaxProFrame_ExportTechDraw"] = "ForEdit"


def register_every_command():
    # Importing a command module registers its commands; discover them so new tools need a decision here.
    modules = ["create_link", "library_manager_dialog", "parametric_line", "utilities"]
    modules += [info.name for info in pkgutil.iter_modules(maxproframe.__path__) if info.name.endswith("_tool")]
    for name in modules:
        importlib.import_module(f"freecad.maxproframe.{name}")


class _Panel:
    def __init__(self):
        self.form = QtWidgets.QWidget()


class TestCommandTypes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        register_every_command()

    def test_every_command_declares_its_type(self):
        self.assertEqual(sorted(COMMANDS), sorted(EXPECTED))
        for name, command in COMMANDS.items():
            with self.subTest(command=name):
                self.assertEqual(command.GetResources().get("CmdType"), EXPECTED[name])


class TestCommandsInsideATaskDialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        register_every_command()

    def setUp(self):
        previous = Gui.activeWorkbench().name()
        # The workbench puts the commands on its toolbars, which creates the actions FreeCAD enables.
        Gui.activateWorkbench("MaxProFrame")
        self.addCleanup(Gui.activateWorkbench, previous)
        self.doc = App.newDocument("CommandTypes")
        self.addCleanup(App.closeDocument, self.doc.Name)

    def open_dialog(self):
        Gui.Control.showDialog(_Panel())
        self.addCleanup(Gui.Control.closeDialog)

    def enabled(self, name):
        # What a toolbar button shows: FreeCAD tests the command's own IsActive and its CmdType. The main window
        # does it from a timer; its slot runs that test now.
        # The slot is private to FreeCAD: if it is ever renamed the call fails, and the test must say so instead of
        # reading a stale state.
        self.assertTrue(QtCore.QMetaObject.invokeMethod(Gui.getMainWindow(), "_updateActions"), "_updateActions")
        actions = Gui.Command.get(name).getAction()
        self.assertTrue(actions, name)
        return actions[0].isEnabled()

    def test_document_commands_wait_for_the_open_task_dialog(self):
        self.assertTrue(self.enabled("MaxProFrame_CreateProfiles"))

        self.open_dialog()

        for name in ("MaxProFrame_CreateProfiles", "MaxProFrame_DrillHole", "MaxProFrame_RefreshBalloons"):
            with self.subTest(command=name):
                self.assertFalse(self.enabled(name))

    def test_the_library_manager_and_the_pdf_export_stay_available_inside_a_task_dialog(self):
        self.open_dialog()

        self.assertTrue(self.enabled("MaxProFrame_ManageProfileLibraries"))
        self.assertTrue(self.enabled("MaxProFrame_ExportTechDraw"))
