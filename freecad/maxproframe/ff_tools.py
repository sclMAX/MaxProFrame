import os

import FreeCAD

RESSOURCESPATH = os.path.join(os.path.dirname(__file__), "resources")

PROFILESPATH = os.path.join(RESSOURCESPATH, "profiles")

ICONPATH = os.path.join(RESSOURCESPATH, "icons")
PROFILEIMAGES_PATH = os.path.join(RESSOURCESPATH, "images", "profiles")
UIPATH = os.path.join(RESSOURCESPATH, "ui")
TRANSLATIONSPATH = os.path.join(RESSOURCESPATH, "translations")


translate = FreeCAD.Qt.translate
# Marks texts FreeCAD translates itself: command texts (with the command name as context) and the toolbar and menu
# names of the workbench (with Workbench).
QT_TRANSLATE_NOOP = FreeCAD.Qt.QT_TRANSLATE_NOOP


PREFERENCES_PATH = "User parameter:BaseApp/Preferences/Mod/MaxProFrame"
# Where releases up to 1.16.1 stored the settings; kept untouched after the one-time copy.
LEGACY_PREFERENCES_PATH = "User parameter:BaseApp/Preferences/MaxProFrame"
LEGACY_MIGRATION_MARKER = "MigratedFromLegacyPath"

_PARAMETER_TYPES = {
    "String": "SetString",
    "Integer": "SetInt",
    "Float": "SetFloat",
    "Boolean": "SetBool",
    "Unsigned Long": "SetUnsigned",
}

# Checked once per session; the marker in the new group makes the copy happen once overall.
_legacy_preferences_checked = False


def get_param_group(writable=False):
    """Returns the MaxProFrame preference group (User parameter:BaseApp/Preferences/Mod/MaxProFrame)."""
    global _legacy_preferences_checked
    if not _legacy_preferences_checked:
        _legacy_preferences_checked = True
        _migrate_legacy_preferences()
    return FreeCAD.ParamGet(PREFERENCES_PATH)


def _migrate_legacy_preferences():
    """Copy the settings stored under the legacy path into the new group, once.

    Values already set under the new path win; the legacy group is left in place. A failure only
    warns, so preferences keep working, and the copy is retried in the next session: a key deleted from the new
    group in that session then comes back from the legacy group. A legacy key whose name is set under the new path
    with another type is copied next to it; each reader keeps reading its own type.
    """
    try:
        group = FreeCAD.ParamGet(PREFERENCES_PATH)
        if group.GetBool(LEGACY_MIGRATION_MARKER, False):
            return
        parent, name = LEGACY_PREFERENCES_PATH.rsplit("/", 1)
        # ParamGet would create the legacy group, so only open one that exists.
        if FreeCAD.ParamGet(parent).HasGroup(name):
            _copy_missing_parameters(FreeCAD.ParamGet(LEGACY_PREFERENCES_PATH), group)
        group.SetBool(LEGACY_MIGRATION_MARKER, True)
    except Exception as exc:
        FreeCAD.Console.PrintWarning(f"MaxProFrame: could not migrate the legacy preferences: {exc}\n")


def _copy_missing_parameters(source, target):
    """Copy every parameter and subgroup of source that target does not have yet."""
    present = {(kind, key) for kind, key, _value in target.GetContents() or ()}
    for kind, key, value in source.GetContents() or ():
        setter = _PARAMETER_TYPES.get(kind)
        if setter is not None and (kind, key) not in present:
            getattr(target, setter)(key, value)
    for name in source.GetGroups():
        _copy_missing_parameters(source.GetGroup(name), target.GetGroup(name))


# Every command registered by add_command, by name: what each declares, before any user customization.
COMMANDS = {}


def add_command(name, cmd_obj):
    """Register a command under the given name.

    Does nothing without the GUI (freecadcmd), so scripts can import the modules that register commands.
    """
    if not FreeCAD.GuiUp:
        return
    try:
        import FreeCADGui as Gui
    except ImportError:
        return

    Gui.addCommand(name, cmd_obj)
    COMMANDS[name] = cmd_obj


def move_profile_to_parent_if_supported(obj, parent):
    """Keep a new profile at document root when its parent rejects its type."""
    try:
        parent.addObject(obj)
    except ValueError:
        FreeCAD.Console.PrintMessage(
            f"MaxProFrame: parent {parent.Label} ({parent.TypeId}) does not accept {obj.TypeId}, "
            "keeping at document root\n"
        )


def nearest_group(obj):
    """Closest group holding obj: a folder (getParentGroup) or else a Part/Body (getParentGeoFeatureGroup)."""
    folder = obj.getParentGroup() if hasattr(obj, "getParentGroup") else None
    if folder is not None:
        return folder
    return obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None


def place_in_container_of(obj, source):
    """Put ``obj`` in the closest folder or Part/Body holding ``source``, like Create Profile does.

    Call it before ``obj`` links to anything: a Part receiving an object also pulls in every object
    reachable through its local-scope links, such as the profiles of other Parts a trim is cut against.
    An object already in that container is left alone: adding it again would drag them in as well.
    """
    group = nearest_group(source)
    if group is not None and obj not in group.Group:
        move_profile_to_parent_if_supported(obj, group)


class FormProxy(object):
    def __init__(self, form):
        self.members = {o: f for f in form for o in vars(f)}

    def __getattr__(self, name):
        if name not in self.members:
            raise ValueError(f"{name} not a member of one of the forms")

        val = getattr(self.members[name], name)
        if hasattr(val, "widget") and callable(val.widget):
            real_w = val.widget()
            if real_w is not None:
                return real_w
        return val
