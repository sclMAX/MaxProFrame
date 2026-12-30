import os

import FreeCAD as App

from freecad.maxproframe._utils import getRootObject, resolve_object
from freecad.maxproframe.ff_tools import ICONPATH, QT_TRANSLATE_NOOP, add_command
from freecad.maxproframe.version import __version__ as ff_version


def makeLink(source: "App.DocumentObject | str", *, doc: "App.Document | None" = None) -> "App.DocumentObject":
    """A MaxProFrame Link to ``source`` in ``doc``, labelled ``<source label>_Link``, then ``doc`` is recomputed.

    ``source``: the object to link, or its Name (looked up in ``doc``). ``doc``: the document the link is made in, by
    default the active one. The link carries an attachment (``MapMode`` "Deactivated": it stays where ``source`` is
    until attached), a ``MaxProFrameVersion`` and an empty ``PID``. No transaction, no GUI: the command opens the
    attachment editor on it. ValueError for a Name in no object of ``doc``.
    """
    doc = doc if doc is not None else App.ActiveDocument
    source = resolve_object(source, doc)

    link = add_link(doc, source.Label + "_Link")
    link.LinkedObject = source

    doc.recompute()
    return link


def add_link(doc, name):
    """A MaxProFrame Link named ``name`` in ``doc``, linked to nothing yet: an attachment, a version and an ID.

    No recompute: a caller placing it in a Part links it once it is there.
    """
    link = doc.addObject("App::Link", name)

    link.addExtension("Part::AttachExtensionPython")
    link.MapMode = "Deactivated"

    link.addProperty(
        "App::PropertyString",
        "MaxProFrameVersion",
        "MaxProFrame",
        "MaxProFrame version used to create the object",
    ).MaxProFrameVersion = ff_version

    link.addProperty(
        "App::PropertyString",
        "PID",
        "MaxProFrame",
        "Profile ID",
    ).PID = ""

    return link


class LinkCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(ICONPATH, "link.svg"),
            "CmdType": "AlterDoc",
            "MenuText": QT_TRANSLATE_NOOP("MaxProFrame_Link", "Attached Link"),
            "Accel": "M, K",
            "ToolTip": QT_TRANSLATE_NOOP(
                "MaxProFrame_Link",
                "Create a link with attachment",
            ),
        }

    def IsActive(self):
        import FreeCADGui as Gui

        # With a panel open the attachment editor cannot open.
        return bool(App.ActiveDocument) and bool(Gui.Selection.getSelection()) and not Gui.Control.activeDialog()

    def Activated(self):
        # The attachment editor needs the GUI: imported here, so makeLink and add_link run without it.
        import AttachmentEditor.TaskAttachmentEditor as TaskAttachmentEditor
        import FreeCADGui as Gui

        from freecad.maxproframe.qt_lifetime import invalidate_wrapper_on_destroy

        sel = Gui.Selection.getSelection()
        if not sel:
            return

        App.ActiveDocument.openTransaction("Create Links")
        roots = set()
        for obj in sel:
            roots.add(getRootObject(obj))

        links = [makeLink(root) for root in roots]
        # The editor attaches one link, and FreeCAD shows one panel at a time.
        if len(links) == 1:
            panel = TaskAttachmentEditor.AttachmentEditorTaskPanel(links[0])
            invalidate_wrapper_on_destroy(panel.form)
            Gui.Control.showDialog(panel)
        App.ActiveDocument.commitTransaction()


add_command("MaxProFrame_Link", LinkCommand())
