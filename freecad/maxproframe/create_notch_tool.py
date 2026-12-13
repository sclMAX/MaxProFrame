import os

import FreeCAD as App

from freecad.maxproframe.create_extend_cut_tool import (
    ExtendCutTaskPanel,
    _selected_items,
    make_target_joint,
    show_panel,
    trimmed_body_problem,
)
from freecad.maxproframe.ff_tools import ICONPATH, QT_TRANSLATE_NOOP, add_command, translate


def make_notch_profile(
    body: "App.DocumentObject | str",
    target: "App.DocumentObject | str",
    gap: float = 0.0,
    *,
    doc: "App.Document | None" = None,
) -> "App.DocumentObject":
    """Notch of ``body`` into the whole ``target`` profile, placed in the body's own container.

    ``body`` and ``target``: each an object or its Name (``body`` in ``doc``, by default the active document, and
    ``target`` in the document of the body). ``gap`` is the clearance (mm) left all around the target. ValueError,
    before anything is made, as for make_target_joint. No transaction, no recompute.
    """
    obj = make_target_joint(body, (target, ()), "Notch", doc=doc)
    obj.TrimGap = gap
    return obj


class NotchTaskPanel(ExtendCutTaskPanel):
    """The Extend / Cut panel for a Notch: the target is a whole profile, the Gap a clearance all around it.

    A click on any face or edge of a profile picks the whole profile as the target.
    """

    joint = "Notch"
    # The target is a whole profile: a click on a Folded Bar, a bend included, picks its nearest tube.
    face_target = False
    auto_preview_param = "Notch Auto Preview"
    # A notch is a heavy boolean: its preview waits until asked for.
    auto_preview_default = False

    def texts(self):
        return {
            "title": translate("MaxProFrame", "Notch"),
            "edit_title": translate("MaxProFrame", "Edit Notch"),
            "hint": translate("MaxProFrame", "Click the profiles to notch. Ctrl+click drops one."),
            "edit_hint": translate("MaxProFrame", "Click a profile to change the target."),
            "no_target": translate("MaxProFrame", "Click the target profile, or select it in the tree."),
            "pick_target": translate("MaxProFrame", "Click the new target profile, or select it in the tree."),
            "missing_target": translate("MaxProFrame", "Select the target profile."),
            "missing_profiles": translate("MaxProFrame", "Select the profiles to notch."),
        }

    def _target_faces(self, obj, subs):
        # The notch copies the whole target: a face or an edge only picks it.
        return (), trimmed_body_problem(None, obj)

    def _make(self, body, gap):
        return make_notch_profile(body, self.target[0], gap)


class NotchCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONPATH, "corner-notch.svg"),
            "CmdType": "AlterDoc",
            "MenuText": QT_TRANSLATE_NOOP("MaxProFrame_Notch", "Notch"),
            "Accel": "M, N",
            "ToolTip": QT_TRANSLATE_NOOP(
                "MaxProFrame_Notch",
                "<b>Notch</b><br><br>Select a target profile, then the profiles to notch into it. Gap leaves that clearance all around the target.",
            ),
        }

    def IsActive(self):
        # Any selection opens the panel, which explains what it cannot use.
        return App.ActiveDocument is not None

    def Activated(self):
        show_panel(NotchTaskPanel(_selected_items()))


add_command("MaxProFrame_Notch", NotchCommand())
