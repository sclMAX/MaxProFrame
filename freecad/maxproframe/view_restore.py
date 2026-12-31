"""Documents built without the GUI open in the GUI as if built there (odd/tasks/headless-factories.md, T7, T7b).

A factory gives an object its MaxProFrame view provider only when the GUI is up. A document saved by freecadcmd has
no view data: opened in the GUI, each object gets FreeCAD's default view provider, with no MaxProFrame proxy (no
icon, no children in the tree, no editing), and FreeCAD 1.1.4 hides every object as it opens it, whatever
``Visibility`` the file saves (``saved_visibility``).

``restore_view`` gives each such object the view provider its factory gives it in the GUI (``VIEW_PROVIDERS``), and
shows it or hides it as the file saves it and as the GUI does: hidden as well when a piece made from it replaces it
(``replaced``), whatever the file saves: the view providers of the pieces made from it hide it in the GUI anyway (a
trim as FreeCAD updates its view, a cutout, drill hole or interlock piece as the tree lists it). A profile gets the
colour of the Create Profile panel, and the Parts and groups holding the object are shown unless the file saves them
hidden. The proxies call it from ``onDocumentRestored``: by then FreeCAD has restored the view providers saved with
the document, and a view provider set once the document is open is never attached. An object that has its view
provider (a document saved by the GUI, every kind: T7c, L40) is left as it is. An error is reported on the console and
the document opens.
"""

import functools
import importlib
import os
import zipfile

import FreeCAD as App

from freecad.maxproframe import safe_xml
from freecad.maxproframe._utils import is_foldedbar
from freecad.maxproframe.ff_tools import nearest_group

PACKAGE = "freecad.maxproframe"

# "module:Class" of an object's proxy -> "module:Class" of the view provider its factory gives it, in PACKAGE.
VIEW_PROVIDERS = {
    "profile:Profile": "profile:ViewProviderProfile",
    "trimmed_profile:TrimmedProfile": "trimmed_profile:ViewProviderTrimmedProfile",
    "extruded_cutout:ExtrudedCutout": "extruded_cutout:ViewProviderExtrudedCutout",
    "drill_hole:DrillHole": "drill_hole:ViewProviderDrillHole",
    "tab_interlock:TabPiece": "tab_interlock:ViewProviderTabPiece",
    "tab_interlock:SlotPiece": "tab_interlock:ViewProviderSlotPiece",
    "miter_finger_interlock:FingerPiece": "miter_finger_interlock:ViewProviderFingerPiece",
    "interlock:Interlock": "interlock:ViewProviderInterlock",
    "folded_bar:FoldedBar": "folded_bar:ViewProviderFoldedBar",
    "folded_bar:UnfoldedBar": "folded_bar:ViewProviderUnfoldedBar",
    "folded_corner:FoldedCorner": "folded_corner:ViewProviderFoldedCorner",
    "profile_pattern:ProfilePattern": "profile_pattern:ViewProviderProfilePattern",
    "parametric_line:ParametricLine": "parametric_line:ParametricLineViewProvider",
}


def _view_provider(obj):
    """The view provider class the factory of ``obj`` gives it in the GUI, or None for no MaxProFrame object."""
    proxy = type(getattr(obj, "Proxy", None))
    module = proxy.__module__.removeprefix(PACKAGE + ".")
    name = VIEW_PROVIDERS.get(f"{module}:{proxy.__name__}")
    if name is None:
        return None
    if name == "profile:ViewProviderProfile":
        from freecad.maxproframe.profile_factory import CUSTOM_FAMILY

        # A Custom Profile has its own icon (profile_factory.make_profile).
        if getattr(obj, "Family", None) == CUSTOM_FAMILY:
            name = "profile:ViewProviderCustomProfile"
    module, cls = name.split(":")
    return getattr(importlib.import_module(f"{PACKAGE}.{module}"), cls)


def replaced(obj):
    """Whether the GUI hides ``obj``: a trim, cutout, drill hole or interlock piece is made from it, or a Folded Bar
    folds it."""
    from freecad.maxproframe.drill_hole import _builds_on

    return any(_builds_on(user, obj) or (is_foldedbar(user) and obj in user.Segments) for user in obj.InList)


@functools.lru_cache(maxsize=1)
def _saved(path, _stamp):
    """{Name: Visibility} of the objects of the Document.xml of the .FCStd file at ``path``. ``_stamp`` tells the
    file saved again: it is read once per document opened, not once per object. {} when it cannot be read, reported
    once on the console."""
    try:
        with zipfile.ZipFile(path) as archive:
            root = safe_xml.fromstring(archive.read("Document.xml"))
        saved = {}
        for obj in root.iterfind("ObjectData/Object"):
            for prop in obj.iterfind("Properties/Property[@name='Visibility']"):
                value = prop.find("Bool")
                if value is None:
                    raise ValueError(f"the Visibility of {obj.get('name')} has no Bool")
                saved[obj.get("name")] = value.get("value") == "true"
        return saved
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        App.Console.PrintWarning(
            f"MaxProFrame: the saved visibility of {path} was not read, its pieces open shown unless another is made"
            f" from them: {error}\n"
        )
        return {}


def saved_visibility(obj):
    """The ``Visibility`` the file ``obj`` opens from saves for it; True when no file saves one or it cannot be read.

    The file is read: as FreeCAD 1.1.4 opens a document, it hides every object before reading the view data saved
    with it, and a file saved without the GUI has none, so ``obj.Visibility`` is False by ``onDocumentRestored``.
    An object merged or imported into a document (Merge project, ``mergeProject``) keeps the ``Visibility`` its own
    file saves: FreeCAD does not hide it, and does not tell that file; the document's file saves other objects.
    """
    if "Importing" in obj.State:
        return obj.Visibility
    path = obj.Document.FileName
    if not os.path.isfile(path):
        return True
    stat = os.stat(path)
    return _saved(path, (stat.st_mtime_ns, stat.st_size)).get(obj.Name, True)


def _show_groups(obj):
    """Show the Parts and groups holding ``obj`` that the file saves shown (L37)."""
    group = nearest_group(obj)
    while group is not None:
        view = getattr(group, "ViewObject", None)
        if view is not None and not view.Visibility and saved_visibility(group):
            view.Visibility = True
        group = nearest_group(group)


def _restore(obj):
    view = getattr(obj, "ViewObject", None)
    proxy = getattr(view, "Proxy", None)
    # Restored without one, the proxy is None, or the int FreeCAD sets once the object is restored: a Folded Corner is
    # restored before the Folded Bar that restores its view.
    if view is None or (proxy is not None and not isinstance(proxy, int)):
        return
    provider = _view_provider(obj)
    if provider is None:
        return
    # Read before anything changes: an error leaves the object as FreeCAD restored it.
    shown = saved_visibility(obj) and not replaced(obj)
    # Its object is known before FreeCAD attaches it, which it never does in an open document (proxy_restore): setting
    # it updates the view, and claimChildren below reads it.
    view_provider = provider.__new__(provider)
    view_provider.ViewObject, view_provider.Object = view, obj
    view_provider.__init__(view)
    _show_groups(obj)
    view.Visibility = shown
    from freecad.maxproframe.profile import PROFILE_COLOR, ViewProviderProfile

    if isinstance(view.Proxy, ViewProviderProfile):
        view.ShapeColor = PROFILE_COLOR
    # What the view provider hides as the tree lists its children (the sketch of a cutout) is hidden now, while
    # FreeCAD restores the document: hidden once it is open, it would touch the Part holding it.
    if hasattr(view.Proxy, "claimChildren"):
        view.Proxy.claimChildren()


def restore_view(*objs):
    """Give each of ``objs`` opened in the GUI without its view provider the one its factory gives it, shown or hidden
    as the module docstring tells, and show the Parts and groups holding it. Nothing happens without the GUI or to an
    object that has its view provider. An error is reported on the console, and the next object restored.

    For ``onDocumentRestored``: set once the document is open, a view provider is never attached (FreeCAD 1.1.4).
    """
    for obj in objs:
        try:
            _restore(obj)
        except Exception as error:
            label = getattr(obj, "Label", obj)
            App.Console.PrintError(f"MaxProFrame: the view of {label} was not restored: {error}\n")
