import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from freecad.maxproframe._utils import (
    is_extrudedcutout,
    is_foldedbar,
    is_fusion,
    is_group,
    is_link,
    is_part,
    is_profile,
    is_trimmedbody,
)
from freecad.maxproframe.best_fit import PieceTooLong
from freecad.maxproframe.create_bom import is_bom_source, make_bom_from_objects
from freecad.maxproframe.error_messages import color_errors, tell
from freecad.maxproframe.expression_fields import length_text, show_user_unit
from freecad.maxproframe.ff_tools import (
    ICONPATH,
    QT_TRANSLATE_NOOP,
    UIPATH,
    add_command,
    get_param_group,
    translate,
)
from freecad.maxproframe.qt_lifetime import keep_alive_until_destroyed
from freecad.maxproframe.ui_forms import load_form


class CreateBOMTaskPanel:
    def __init__(self):
        self.form = keep_alive_until_destroyed(load_form(os.path.join(UIPATH, "create_bom.ui")))
        show_user_unit(self.form, ("stock_length_sb", "kerf_sb"))
        self._translate_form()

        param = get_param_group()
        if not param.IsEmpty():
            self.form.full_parent_path.setChecked(param.GetBool("Full Parent Path", False))
            self.form.include_links_cb.setChecked(param.GetBool("Include Links in BOM", False))
            self.form.group_profiles_cb.setChecked(param.GetBool("Group BOM Items by Material/Size/Family", False))
            self.form.cut_list_cb.setChecked(param.GetBool("Generate Cut List", False))
            self.form.stock_length_sb.setValue(param.GetFloat("Stock Length", 6000.0))
            self.form.kerf_sb.setValue(param.GetFloat("Kerf", 1.0))

        self.label_errors = QtWidgets.QLabel()
        self.label_errors.setTextFormat(QtCore.Qt.PlainText)
        self.label_errors.setWordWrap(True)
        self.label_errors.hide()
        color_errors(self.label_errors)
        self.form.groupBox_2.layout().addWidget(self.label_errors)
        for changed in (
            self.form.cut_list_cb.toggled,
            self.form.stock_length_sb.valueChanged,
            self.form.kerf_sb.valueChanged,
        ):
            changed.connect(self.label_errors.hide)

    def _translate_form(self):
        """Designer strings are not in the catalog: set their translations here."""
        form = self.form
        for setter, text in (
            (form.setWindowTitle, translate("MaxProFrame", "Create BOM")),
            (form.groupBox.setTitle, translate("MaxProFrame", "BOM")),
            (form.label.setText, translate("MaxProFrame", "BOM Name")),
            (form.full_parent_path.setText, translate("MaxProFrame", "Full Parent Path")),
            (form.include_links_cb.setText, translate("MaxProFrame", "Include Links")),
            (form.group_profiles_cb.setText, translate("MaxProFrame", "Group Profiles / Links")),
            (form.groupBox_2.setTitle, translate("MaxProFrame", "Cut List")),
            (form.cut_list_cb.setText, translate("MaxProFrame", "Generate Cut List")),
            (form.label_2.setText, translate("MaxProFrame", "Stock Material Length")),
            (form.label_3.setText, translate("MaxProFrame", "Kerf")),
        ):
            setter(text)

    def open(self):
        App.Console.PrintMessage(translate("MaxProFrame", "Opening CreateBOM\n"))

        # create a TrimmedProfile object
        App.ActiveDocument.openTransaction("Make BOM")

    def reject(self):
        App.Console.PrintMessage(translate("MaxProFrame", "Rejecting CreateBOM\n"))

        self.clean()
        App.ActiveDocument.abortTransaction()

        return True

    def accept(self):
        sel = Gui.Selection.getSelection()

        bom_spreadsheet = None
        cutlist_spreadsheet = None

        if len(sel) >= 2:
            if sel[0].TypeId == "Spreadsheet::Sheet":
                # TODO : WarningBox
                bom_spreadsheet = sel[0]

            if sel[1].TypeId == "Spreadsheet::Sheet":
                # TODO : WarningBox
                cutlist_spreadsheet = sel[1]

            sel = [s for s in sel if s.TypeId != "Spreadsheet::Sheet"]

        if all(is_bom_source(s) for s in sel):
            param = get_param_group(writable=True)
            param.SetBool("Full Parent Path", self.form.full_parent_path.isChecked())
            param.SetBool("Include Links in BOM", self.form.include_links_cb.isChecked())
            param.SetBool("Group BOM Items by Material/Size/Family", self.form.group_profiles_cb.isChecked())
            param.SetBool("Generate Cut List", self.form.cut_list_cb.isChecked())
            param.SetFloat("Stock Length", self.form.stock_length_sb.value())
            param.SetFloat("Kerf", self.form.kerf_sb.value())

            try:
                make_bom_from_objects(
                    sel,
                    name=self.form.bom_name_te.text(),
                    full_parent_path=self.form.full_parent_path.isChecked(),
                    include_links=self.form.include_links_cb.isChecked(),
                    group=self.form.group_profiles_cb.isChecked(),
                    cut_list=self.form.cut_list_cb.isChecked(),
                    stock_length=self.form.stock_length_sb.value(),
                    kerf=self.form.kerf_sb.value(),
                    bom_spreadsheet=bom_spreadsheet,
                    cutlist_spreadsheet=cutlist_spreadsheet,
                    doc=App.ActiveDocument,
                    user_units=True,
                )
            except PieceTooLong as error:
                tell(
                    translate(
                        "MaxProFrame", "{} ({}) plus the kerf is longer than the stock ({}): no list was made."
                    ).format(error.part.name, length_text(error.part.length), length_text(error.stock_length)),
                    self.label_errors,
                )
                return False

            App.ActiveDocument.commitTransaction()
            App.ActiveDocument.recompute()

            return True

        else:
            App.ActiveDocument.abortTransaction()
            return False

    def clean(self):
        pass


class CreateBOMCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONPATH, "bom.svg"),
            "CmdType": "AlterDoc",
            "MenuText": QT_TRANSLATE_NOOP("MaxProFrame_CreateBOM", "Create BOM"),
            "Accel": "M, B",
            "ToolTip": QT_TRANSLATE_NOOP(
                "MaxProFrame_CreateBOM",
                "<b>Create a spreadsheet with profiles</b><br><br>Select fusions or profiles. To update an existing spreadsheet, first select the existing BOM and cut list.",
            ),
        }

    def IsActive(self):
        if App.ActiveDocument:
            if len(Gui.Selection.getSelection()) >= 1:
                return all(
                    [
                        is_fusion(sel)
                        or is_part(sel)
                        or is_group(sel)
                        or is_profile(sel)
                        or is_trimmedbody(sel)
                        or is_extrudedcutout(sel)
                        or is_foldedbar(sel)
                        or is_link(sel)
                        or sel.TypeId == "Spreadsheet::Sheet"
                        for sel in Gui.Selection.getSelection()
                    ]
                )

        return False

    def Activated(self):
        panel = CreateBOMTaskPanel()
        Gui.Control.showDialog(panel)


add_command("MaxProFrame_CreateBOM", CreateBOMCommand())
