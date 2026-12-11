"""MaxProFrame stores its settings under Preferences/Mod/MaxProFrame and copies the legacy ones there once."""

import unittest
import uuid
from unittest.mock import patch

import FreeCAD as App

from freecad.maxproframe import ff_tools

PREFERENCES = "User parameter:BaseApp/Preferences"
MARKER = "MigratedFromLegacyPath"


def contents(group):
    return sorted(group.GetContents() or ())


class TestPreferencesPath(unittest.TestCase):
    def test_get_param_group_returns_the_mod_group(self):
        self.assertEqual(ff_tools.PREFERENCES_PATH, PREFERENCES + "/Mod/MaxProFrame")
        self.assertEqual(ff_tools.LEGACY_PREFERENCES_PATH, PREFERENCES + "/MaxProFrame")
        # The migration itself is covered below on throwaway groups.
        with patch.object(ff_tools, "_legacy_preferences_checked", True):
            for group in (ff_tools.get_param_group(), ff_tools.get_param_group(writable=True)):
                self.assertEqual(group.GetGroupName(), "MaxProFrame")
                self.assertEqual(group.Parent().GetGroupName(), "Mod")
                self.assertEqual(group.Parent().Parent().GetGroupName(), "Preferences")


class TestLegacyPreferencesMigration(unittest.TestCase):
    def setUp(self):
        self.name = "MaxProFrameTest" + uuid.uuid4().hex
        self.root = f"{PREFERENCES}/{self.name}"
        self.legacy_path = self.root + "/Legacy"
        self.new_path = self.root + "/Mod/MaxProFrame"
        for patcher in (
            patch.object(ff_tools, "LEGACY_PREFERENCES_PATH", self.legacy_path),
            patch.object(ff_tools, "PREFERENCES_PATH", self.new_path),
            patch.object(ff_tools, "_legacy_preferences_checked", False),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(App.ParamGet(PREFERENCES).RemGroup, self.name)

    def legacy(self):
        return App.ParamGet(self.legacy_path)

    def new(self):
        return App.ParamGet(self.new_path)

    def fill_legacy(self):
        legacy = self.legacy()
        legacy.SetString("Material", "Steel")
        legacy.SetString("Empty", "")
        legacy.SetInt("Count", -3)
        legacy.SetFloat("Kerf", 1.75)
        legacy.SetBool("Flag", True)
        legacy.SetUnsigned("Color", 4000000000)
        nested = legacy.GetGroup("Library").GetGroup("Recent")
        nested.SetString("Path", "/tmp/lib")
        nested.SetBool("Pinned", False)
        return legacy

    def test_every_type_and_nested_group_is_copied_and_legacy_kept(self):
        legacy = self.fill_legacy()
        legacy_before = contents(legacy)
        nested_before = contents(legacy.GetGroup("Library").GetGroup("Recent"))

        group = ff_tools.get_param_group()

        self.assertEqual(group.GetGroupName(), "MaxProFrame")
        self.assertEqual(group.GetString("Material"), "Steel")
        self.assertEqual(group.GetString("Empty", "default"), "")
        self.assertEqual(group.GetInt("Count"), -3)
        self.assertEqual(group.GetFloat("Kerf"), 1.75)
        self.assertTrue(group.GetBool("Flag"))
        self.assertEqual(group.GetUnsigned("Color"), 4000000000)
        self.assertTrue(group.GetBool(MARKER, False))
        self.assertEqual(
            [entry for entry in contents(group) if entry[1] != MARKER],
            legacy_before,
        )
        self.assertEqual(group.GetGroups(), ["Library"])
        self.assertEqual(contents(group.GetGroup("Library").GetGroup("Recent")), nested_before)
        # The legacy group stays in place, unchanged.
        self.assertTrue(App.ParamGet(self.root).HasGroup("Legacy"))
        self.assertEqual(contents(self.legacy()), legacy_before)
        self.assertEqual(contents(self.legacy().GetGroup("Library").GetGroup("Recent")), nested_before)

    def test_values_already_set_under_the_new_path_are_not_overwritten(self):
        self.fill_legacy()
        new = self.new()
        new.SetString("Material", "Aluminium")
        new.SetInt("Count", 9)
        new.GetGroup("Library").GetGroup("Recent").SetString("Path", "/new/lib")

        group = ff_tools.get_param_group(writable=True)

        self.assertEqual(group.GetString("Material"), "Aluminium")
        self.assertEqual(group.GetInt("Count"), 9)
        self.assertEqual(group.GetGroup("Library").GetGroup("Recent").GetString("Path"), "/new/lib")
        # Keys the new group lacked are still copied.
        self.assertEqual(group.GetFloat("Kerf"), 1.75)
        self.assertFalse(group.GetGroup("Library").GetGroup("Recent").GetBool("Pinned", True))

    def test_a_key_set_with_another_type_under_the_new_path_is_kept(self):
        self.legacy().SetString("Count", "three")
        self.new().SetInt("Count", 5)

        group = ff_tools.get_param_group()

        self.assertEqual(group.GetInt("Count"), 5)
        # A parameter is its type and name: the string is another one, copied beside the integer.
        self.assertEqual(group.GetString("Count"), "three")

    def test_a_partial_copy_is_completed_in_the_next_session_only(self):
        self.fill_legacy()
        with (
            patch.dict(ff_tools._PARAMETER_TYPES, {"Float": "SetFloatBroken"}),
            patch.object(App.Console, "PrintWarning") as warn,
        ):
            group = ff_tools.get_param_group()
            self.assertEqual(warn.call_count, 1)
            self.assertEqual(group.GetString("Material"), "Steel")
            self.assertEqual(group.GetFloat("Kerf", -1.0), -1.0)
            self.assertFalse(group.GetBool(MARKER, False))

            # No retry in the same session.
            ff_tools.get_param_group()
            self.assertEqual(warn.call_count, 1)
            self.assertEqual(group.GetFloat("Kerf", -1.0), -1.0)

        with patch.object(ff_tools, "_legacy_preferences_checked", False):
            group = ff_tools.get_param_group()

        self.assertEqual(group.GetFloat("Kerf"), 1.75)
        self.assertEqual(group.GetString("Material"), "Steel")
        self.assertEqual(group.GetGroup("Library").GetGroup("Recent").GetString("Path"), "/tmp/lib")
        self.assertTrue(group.GetBool(MARKER, False))

    def test_many_calls_check_the_legacy_path_once(self):
        self.fill_legacy()
        with patch.object(
            ff_tools, "_migrate_legacy_preferences", wraps=ff_tools._migrate_legacy_preferences
        ) as migrate:
            groups = [ff_tools.get_param_group() for _ in range(20)]

        self.assertEqual(migrate.call_count, 1)
        self.assertTrue(all(group.GetString("Material") == "Steel" for group in groups))

    def test_migration_runs_once(self):
        legacy = self.fill_legacy()
        ff_tools.get_param_group()
        migrated = contents(self.new())

        legacy.SetString("Material", "Brass")
        legacy.SetInt("Added", 5)
        # A new session: the marker, not the per-session flag, stops a second copy.
        with patch.object(ff_tools, "_legacy_preferences_checked", False):
            group = ff_tools.get_param_group()
        group_again = ff_tools.get_param_group()

        self.assertEqual(group.GetString("Material"), "Steel")
        self.assertEqual(group.GetInt("Added", 0), 0)
        self.assertEqual(contents(group), migrated)
        self.assertEqual(contents(group_again), migrated)

    def test_empty_legacy_group_only_sets_the_marker(self):
        self.legacy()  # ParamGet creates the empty group.

        group = ff_tools.get_param_group()

        self.assertEqual(contents(group), [("Boolean", MARKER, True)])
        self.assertEqual(group.GetGroups(), [])

    def test_missing_legacy_group_is_not_created(self):
        group = ff_tools.get_param_group()

        self.assertEqual(contents(group), [("Boolean", MARKER, True)])
        self.assertFalse(App.ParamGet(self.root).HasGroup("Legacy"))

    def test_a_failing_migration_warns_and_still_returns_the_new_group(self):
        self.fill_legacy()
        with (
            patch.object(ff_tools, "_copy_missing_parameters", side_effect=RuntimeError("boom")),
            patch.object(App.Console, "PrintWarning") as warn,
        ):
            group = ff_tools.get_param_group()

        self.assertEqual(group.GetGroupName(), "MaxProFrame")
        self.assertEqual(group.Parent().GetGroupName(), "Mod")
        self.assertFalse(group.GetBool(MARKER, False))
        self.assertEqual(warn.call_count, 1)
        self.assertIn("boom", warn.call_args.args[0])
        self.assertTrue(warn.call_args.args[0].endswith("\n"))
