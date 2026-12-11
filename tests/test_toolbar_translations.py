"""The MaxProFrame toolbars, menus and buttons show Spanish texts when FreeCAD runs in Spanish.

The toolbar and menu names stay English whatever the language: FreeCAD keeps the user's toolbar placement and
customizations under them (Addons#220 L3) and translates them only for display.
"""

import unittest

import FreeCADGui as Gui
from miter_helpers import use_language
from PySide import QtWidgets

from freecad.maxproframe import (  # noqa: F401  (importing registers the commands)
    create_bom_tool,
    create_drill_hole_tool,
    create_edit_balloons_tool,
    create_end_miter_tool,
    create_extend_cut_tool,
    create_extruded_cutout_tool,
    create_folded_bar_tool,
    create_interlock_tool,
    create_link,
    create_notch_tool,
    create_piece_table_tool,
    create_profile_pattern_tool,
    create_profiles_tool,
    library_manager_dialog,
    parametric_line,
    populate_ids_tool,
    utilities,
)
from freecad.maxproframe.init_gui import MaxProFrame

# command name -> (English menu text, Spanish menu text, Spanish tool tip fragment)
EXPECTED = {
    "MaxProFrame_ParametricLine": (
        "Create a Parametric Line",
        "Crear línea paramétrica",
        "Si no, se abre el panel con una línea desde cada vértice seleccionado (también dos del mismo croquis): hacé clic",
    ),
    "MaxProFrame_CreateProfiles": (
        "Create Profile",
        "Crear perfil",
        "Crea perfiles nuevos a partir de aristas",
    ),
    "MaxProFrame_ManageProfileLibraries": (
        "Manage Profile Libraries",
        "Gestionar Bibliotecas de Perfiles",
        "Crear, editar y gestionar bibliotecas y dimensiones de perfiles personalizados",
    ),
    "MaxProFrame_Notch": (
        "Notch",
        "Encastrar",
        "Seleccioná un perfil destino y luego los perfiles a encastrar en él. La separación deja esa luz alrededor del destino.",
    ),
    "MaxProFrame_ExtendCut": (
        "Extend / Cut",
        "Extender / cortar",
        "Seleccioná una cara o un perfil destino y luego los perfiles a extender o cortar hasta él.",
    ),
    "MaxProFrame_EndMiter": (
        "Create Miter Ends",
        "Crear ingletes",
        "Hacé clic en dos o más perfiles para unir en inglete las esquinas que forman.",
    ),
    "MaxProFrame_AddExtrudeCutout": (
        "Cutout / Hole",
        "Calado",
        "Dibujá el calado y cerrá el croquis para cortar.",
    ),
    "MaxProFrame_DrillHole": (
        "Drill Hole",
        "Agujero",
        "Hacé clic en una cara plana de un perfil, un perfil recortado, un calado o una barra plegada y luego en uno "
        "de sus nueve círculos",
    ),
    "MaxProFrame_ProfilePattern": (
        "Profile Pattern",
        "Patrón de perfiles",
        "las copias son enlaces ubicados por cantidad y paso",
    ),
    "MaxProFrame_FoldedBar": (
        "Folded Bar",
        "Barra plegada",
        "Hacé clic en dos o más perfiles de tubo (o piezas hechas con ellos) que se unan extremo con extremo",
    ),
    "MaxProFrame_UnfoldBar": (
        "Unfold Bar",
        "Desplegar barra",
        "para exportarla con Archivo > Exportar (STEP, IGES, BREP) a un láser de tubos",
    ),
    "MaxProFrame_Interlock": (
        "Interlock",
        "Encastre",
        "Una pared de un travesaño y la cara del larguero contra la que apoya (una unión en T)",
    ),
    "MaxProFrame_Link": (
        "Attached Link",
        "Enlace anclado",
        "Crea un enlace con anclaje",
    ),
    "MaxProFrame_PopulateIDs": (
        "Populate IDs",
        "Asignar IDs",
        "Asignar IDs a los objetos MaxProFrame seleccionados",
    ),
    "MaxProFrame_ResetIDs": (
        "Reset IDs",
        "Restablecer IDs",
        "Restablecer los IDs de los objetos MaxProFrame seleccionados",
    ),
    "MaxProFrame_CreateBalloons": (
        "Create Balloons",
        "Crear globos",
        "Crear un globo con el ID de cada pieza de una vista de TechDraw",
    ),
    "MaxProFrame_RefreshBalloons": (
        "Refresh Balloons",
        "Actualizar globos",
        "Seleccioná globos o una vista, o hacé clic en el botón y después en una vista",
    ),
    "MaxProFrame_CreatePieceTable": (
        "Piece Table",
        "Tabla de piezas",
        "Seleccioná una o más vistas, o hacé clic en el botón y después en una vista",
    ),
    "MaxProFrame_CreateBOM": (
        "Create BOM",
        "Crear lista de materiales",
        "Seleccioná fusiones o perfiles.",
    ),
    "MaxProFrame_RecomputeFrameForgeObjects": (
        "Recursively recompute all profiles and related MaxProFrame objects",
        "Recalcular recursivamente todos los perfiles y objetos MaxProFrame relacionados",
        "Recalcular recursivamente todos los perfiles y objetos MaxProFrame relacionados",
    ),
    "MaxProFrame_ExportTechDraw": (
        "Export all TechDraw Pages as PDF",
        "Exportar todas las páginas TechDraw a PDF",
        "Exportar todas las páginas TechDraw a PDF",
    ),
}


# Toolbar identifier, the name user customizations refer to -> its Spanish title.
TOOLBARS = {
    "MaxProFrame Drawing Primitives": "MaxProFrame Primitivas de dibujo",
    "MaxProFrame": "MaxProFrame",
    "MaxProFrame Folded Miters": "MaxProFrame Ingletes plegados",
    "MaxProFrame Profiles Group": "MaxProFrame Grupos de perfiles",
    "MaxProFrame Part Primitives": "MaxProFrame Primitivas de pieza",
    "MaxProFrame Output": "MaxProFrame Salida",
    "MaxProFrame Utilities": "MaxProFrame Utilidades",
}

# Submenu of the MaxProFrame menu -> its Spanish title.
SUBMENUS = {
    "Profiles and Cuts": "Perfiles y cortes",
    "Folded Miters": "Ingletes plegados",
    "Profiles Group": "Grupos de perfiles",
    "Output": "Salida",
    "Utilities": "Utilidades",
}


class SpanishProbe(MaxProFrame):
    """A second MaxProFrame workbench, so that its toolbars and menus are built while FreeCAD runs in Spanish."""


def toolbar_titles():
    """{identifier: shown title} of the MaxProFrame toolbars of the main window."""
    QtWidgets.QApplication.processEvents()
    return {
        bar.objectName(): bar.windowTitle()
        for bar in Gui.getMainWindow().findChildren(QtWidgets.QToolBar)
        if bar.objectName().startswith("MaxProFrame") or bar.windowTitle().startswith("MaxProFrame")
    }


def submenu_titles():
    """{identifier: shown title} of the submenus of the MaxProFrame menu of the menu bar."""
    QtWidgets.QApplication.processEvents()
    for item in Gui.getMainWindow().menuBar().actions():
        if item.objectName() == "MaxProFrame" and item.menu() is not None:
            return {entry.objectName(): entry.text() for entry in item.menu().actions() if entry.menu() is not None}
    return {"menu bar": [item.objectName() for item in Gui.getMainWindow().menuBar().actions()]}


def toolbar_commands():
    """Every MaxProFrame-owned command placed on a workbench toolbar."""
    toolboxes = (
        MaxProFrame.toolbox_drawing
        + MaxProFrame.toolbox_maxproframe
        + MaxProFrame.toolbox_folded
        + MaxProFrame.toolbox_group
        + MaxProFrame.toolbox_part
        + MaxProFrame.toolbox_output
        + MaxProFrame.toolbox_utilities
    )
    return [name for name in toolboxes if name.startswith("MaxProFrame_")]


def action(name):
    # A language switch reaches the actions through a posted LanguageChange event.
    QtWidgets.QApplication.processEvents()
    command = Gui.Command.get(name)
    actions = command.getAction()
    return actions[0]


class TestToolbarTranslations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        # Toolbar actions only exist once the workbench has built its toolbars.
        if "MaxProFrame" not in Gui.listWorkbenches():
            Gui.addWorkbench(MaxProFrame())
        previous = Gui.activeWorkbench().name() if Gui.activeWorkbench() else None
        Gui.activateWorkbench("MaxProFrame")
        if previous and previous != "MaxProFrame":
            cls.addClassCleanup(Gui.activateWorkbench, previous)

    def test_every_toolbar_command_has_a_translation(self):
        self.assertEqual(sorted(toolbar_commands()), sorted(EXPECTED))

    def test_toolbar_buttons_are_spanish(self):
        use_language(self, "Spanish", "es_ES")
        for name, (_, menu_text, tool_tip) in EXPECTED.items():
            with self.subTest(command=name):
                button = action(name)
                self.assertEqual(button.text(), menu_text)
                self.assertIn(tool_tip, button.toolTip())

    def test_toolbar_buttons_are_spanish_in_argentina(self):
        use_language(self, "Spanish (Argentina)", "es_AR")
        self.assertEqual(action("MaxProFrame_ParametricLine").text(), "Crear línea paramétrica")
        self.assertEqual(action("MaxProFrame_CreateBOM").text(), "Crear lista de materiales")

    def test_toolbars_and_menus_keep_english_identifiers_and_show_spanish_titles(self):
        use_language(self, "Spanish", "es_ES")
        previous = Gui.activeWorkbench().name()
        Gui.addWorkbench(SpanishProbe())
        self.addCleanup(Gui.removeWorkbench, "SpanishProbe")
        self.addCleanup(Gui.activateWorkbench, previous)
        # Initialize() runs now, in Spanish: what it names the toolbars and menus with must still be English.
        Gui.activateWorkbench("SpanishProbe")
        probe = Gui.getWorkbench("SpanishProbe")

        # FreeCAD's own toolbars and menus come first.
        self.assertEqual(probe.listToolbars()[-len(TOOLBARS) :], list(TOOLBARS))
        self.assertIn("MaxProFrame", probe.listMenus())
        self.assertEqual(toolbar_titles(), TOOLBARS)
        self.assertEqual(submenu_titles(), SUBMENUS)

    def test_toolbar_titles_stay_english_in_english(self):
        Gui.activateWorkbench("MaxProFrame")  # whatever an earlier test left active
        use_language(self, "English", "en_US")
        self.assertEqual(toolbar_titles(), {name: name for name in TOOLBARS})
        self.assertEqual(submenu_titles(), {name: name for name in SUBMENUS})

    def test_toolbar_buttons_stay_english_in_english(self):
        use_language(self, "English", "en_US")
        for name, (menu_text, _, _) in EXPECTED.items():
            with self.subTest(command=name):
                self.assertEqual(action(name).text(), menu_text)


class TestSharedWorkbenchNames(unittest.TestCase):
    """FreeCAD installs addon translators for the whole application: a generic Workbench-context name we translate
    ("Utilities", "Output"...) also retitles another workbench's toolbar or menu of that name, so our translation
    must be the one FreeCAD itself uses."""

    def test_our_workbench_names_translate_as_freecad_does(self):
        import os
        import xml.etree.ElementTree as ET  # nosec B405 - the catalogs of this repository

        from PySide import QtCore

        from freecad.maxproframe.ff_tools import TRANSLATIONSPATH

        if "FemWorkbench" not in Gui.listWorkbenches():
            self.skipTest("this FreeCAD has no FEM workbench")
        previous = Gui.activeWorkbench().name() if Gui.activeWorkbench() else None
        Gui.activateWorkbench("FemWorkbench")  # loads FemGui, whose resources hold its catalogs
        if previous:
            self.addCleanup(Gui.activateWorkbench, previous)
        names = sorted(
            {
                message.findtext("source")
                for catalog in ("maxproframe_es.ts", "maxproframe_ru.ts")
                for context in ET.parse(os.path.join(TRANSLATIONSPATH, catalog)).getroot().iter("context")  # nosec B314
                if context.findtext("name") == "Workbench"
                for message in context.iter("message")
            }
        )
        self.assertIn("Utilities", names)
        checked = []
        for language in ("ru", "es-ES"):
            ours, fem = QtCore.QTranslator(), QtCore.QTranslator()
            self.assertTrue(ours.load(os.path.join(TRANSLATIONSPATH, f"maxproframe_{language}.qm")))
            if not fem.load(f":/translations/Fem_{language}.qm"):
                self.skipTest(f"FEM ships no {language} catalog under this resource name")
            for name in names:
                theirs = fem.translate("Workbench", name)
                if theirs:
                    checked.append((language, name))
                    with self.subTest(language=language, name=name):
                        self.assertEqual(ours.translate("Workbench", name), theirs)
        # FEM names a toolbar Utilities in both languages: the test compares at least those.
        self.assertIn(("ru", "Utilities"), checked)
        self.assertIn(("es-ES", "Utilities"), checked)
