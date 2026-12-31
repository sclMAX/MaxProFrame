import os

import FreeCAD as App
import FreeCADGui as Gui

from freecad.maxproframe.ff_tools import ICONPATH, QT_TRANSLATE_NOOP, TRANSLATIONSPATH

# Add translations path
Gui.addLanguagePath(TRANSLATIONSPATH)
Gui.updateLocale()


class MaxProFrame(Gui.Workbench):
    """
    MaxProFrame workbench for FreeCAD.
    """

    MenuText = "MaxProFrame"
    ToolTip = "Create Profiles, Miters, and Cuts from Sketches and Edges"
    Icon = os.path.join(ICONPATH, "metalwb.svg")

    toolbox_drawing = ["Sketcher_NewSketch", "MaxProFrame_ParametricLine"]

    toolbox_maxproframe = [
        "MaxProFrame_CreateProfiles",
        "MaxProFrame_ManageProfileLibraries",
        "MaxProFrame_EndMiter",
        "MaxProFrame_ExtendCut",
        "MaxProFrame_Notch",
        "MaxProFrame_Interlock",
        "MaxProFrame_AddExtrudeCutout",
        "MaxProFrame_DrillHole",
        "MaxProFrame_ProfilePattern",
    ]

    # Folded miters: one tube folded at its corners, its straight bar, and the interlocks of its corners.
    toolbox_folded = ["MaxProFrame_FoldedBar", "MaxProFrame_UnfoldBar"]

    toolbox_group = ["Std_Group", "Std_Part"]

    toolbox_part = ["MaxProFrame_Link", "Part_Fuse", "Part_Cut", "PartDesign_Body"]

    toolbox_output = [
        "MaxProFrame_PopulateIDs",
        "MaxProFrame_ResetIDs",
        "MaxProFrame_CreateBalloons",
        "MaxProFrame_RefreshBalloons",
        "MaxProFrame_CreatePieceTable",
        "MaxProFrame_CreateBOM",
    ]

    toolbox_utilities = ["MaxProFrame_RecomputeFrameForgeObjects", "MaxProFrame_ExportTechDraw"]

    def GetClassName(self):
        return "Gui::PythonWorkbench"

    def Initialize(self):
        """
        This function is called at the first activation of the workbench.
        here is the place to import all the commands
        """
        # The toolbars borrow Sketcher_NewSketch, Part_Fuse, Part_Cut and PartDesign_Body: their workbenches
        # register them when loaded, which FreeCAD does on their first use. Opened first, MaxProFrame would
        # show them as unknown commands.
        for module in ("PartGui", "SketcherGui", "PartDesignGui"):
            try:
                __import__(module)
            except Exception as error:
                # Without it only its borrowed commands are missing: the workbench still opens.
                App.Console.PrintWarning(f"MaxProFrame: {module} is not available: {error}\n")
        from freecad.maxproframe import (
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
            edit_profile_tool,
            library_manager_dialog,
            parametric_line,
            populate_ids_tool,
            utilities,
        )

        # Every group keeps its toolbar; the menu bar gets one MaxProFrame menu with a submenu per group of its own
        # commands. The Sketcher, Part and PartDesign commands stay on their toolbars only.
        # The names are identifiers: FreeCAD keeps the user's toolbar placement and customizations under them and
        # translates them only for display, with the Workbench context. Translated here they would change with the
        # language and lose those customizations (Addons#220 L3).
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "MaxProFrame Drawing Primitives"), self.toolbox_drawing)
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "MaxProFrame"), self.toolbox_maxproframe)
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "MaxProFrame Folded Miters"), self.toolbox_folded)
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "MaxProFrame Profiles Group"), self.toolbox_group)
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "MaxProFrame Part Primitives"), self.toolbox_part)
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "MaxProFrame Output"), self.toolbox_output)
        self.appendToolbar(QT_TRANSLATE_NOOP("Workbench", "MaxProFrame Utilities"), self.toolbox_utilities)

        menu = QT_TRANSLATE_NOOP("Workbench", "MaxProFrame")
        self.appendMenu([menu, QT_TRANSLATE_NOOP("Workbench", "Profiles and Cuts")], self.toolbox_maxproframe)
        self.appendMenu([menu, QT_TRANSLATE_NOOP("Workbench", "Folded Miters")], self.toolbox_folded)
        self.appendMenu([menu, QT_TRANSLATE_NOOP("Workbench", "Profiles Group")], self.toolbox_group)
        self.appendMenu([menu, QT_TRANSLATE_NOOP("Workbench", "Output")], self.toolbox_output)
        self.appendMenu([menu, QT_TRANSLATE_NOOP("Workbench", "Utilities")], self.toolbox_utilities)

    def Activated(self):
        from freecad.maxproframe.proxy_restore import project_repair

        project_repair.install()

    def Deactivated(self):
        from freecad.maxproframe.proxy_restore import project_repair

        project_repair.remove()


Gui.addWorkbench(MaxProFrame())
