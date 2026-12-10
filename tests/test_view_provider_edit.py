"""``edit()`` of the profile and cutout view providers opens the object in edit mode."""

import unittest
from unittest.mock import MagicMock, patch

from freecad.maxproframe import extruded_cutout, profile


class ViewProviderEditTest(unittest.TestCase):
    def _check(self, module, view_provider_class):
        view_provider = view_provider_class.__new__(view_provider_class)
        view_provider.Object = object()
        gui = MagicMock()
        with patch.object(module, "Gui", gui):
            view_provider.edit()
        gui.ActiveDocument.setEdit.assert_called_once_with(view_provider.Object, 0)

    def test_profile_edit(self):
        self._check(profile, profile.ViewProviderProfile)

    def test_cutout_edit(self):
        self._check(extruded_cutout, extruded_cutout.ViewProviderExtrudedCutout)


if __name__ == "__main__":
    unittest.main()
