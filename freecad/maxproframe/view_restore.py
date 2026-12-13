"""Documents built without the GUI open in the GUI as if built there (odd/tasks/headless-factories.md, T7).

A factory gives an object its MaxProFrame view provider only when the GUI is up. A document saved by freecadcmd has
no view data: opened in the GUI, each object gets FreeCAD's default view provider, with no MaxProFrame proxy (no
icon, no children in the tree, no editing), and every object is shown, the profiles under their trims too.

``restore_view`` gives each such object the view provider its factory gives it in the GUI (``VIEW_PROVIDERS``), and
shows it or hides it as the GUI does: hidden when a piece made from it replaces it (``replaced``). The proxies call
it from ``onDocumentRestored``: by then FreeCAD has restored the view providers saved with the document, and a
view provider set once the document is open is never attached. An object that has its view provider (a document
saved by the GUI) is left as it is.
"""

import importlib

from freecad.maxproframe._utils import is_foldedbar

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


def restore_view(*objs):
    """Give each of ``objs`` opened in the GUI without its view provider the one its factory gives it, shown unless
    ``replaced``. Nothing happens without the GUI or to an object that has its view provider.

    For ``onDocumentRestored``: set once the document is open, a view provider is never attached (FreeCAD 1.1.4).
    """
    for obj in objs:
        view = getattr(obj, "ViewObject", None)
        if view is None or getattr(view, "Proxy", None) is not None:
            continue
        provider = _view_provider(obj)
        if provider is None:
            continue
        provider(view)
        view.Visibility = not replaced(obj)
        # What the view provider hides as the tree lists its children (the sketch of a cutout) is hidden now, while
        # FreeCAD restores the document: hidden once it is open, it would touch the Part holding it.
        if hasattr(view.Proxy, "claimChildren"):
            view.Proxy.claimChildren()
