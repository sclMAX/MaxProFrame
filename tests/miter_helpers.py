"""Shared set-up for the End Miter panel tests: GUI language and the remembered preview check box."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from freecad.maxproframe.create_end_miter_tool import AUTO_PREVIEW_PARAM
from freecad.maxproframe.ff_tools import TRANSLATIONSPATH, get_param_group


def use_language(test, language, qt_locale):
    """Switch the GUI language and the Qt default locale for one test, restoring both afterwards.

    The LanguageChange the switch posts to the windows is delivered here, not in the next event loop of the test.
    """
    prefs = App.ParamGet("User parameter:BaseApp/Preferences/General")
    previous, locale, qt_default = prefs.GetString("Language", ""), Gui.getLocale(), QtCore.QLocale()

    def restore():
        prefs.SetString("Language", previous)
        Gui.setLocale(locale)
        Gui.updateLocale()
        QtCore.QLocale.setDefault(qt_default)
        deliver_language_change()

    test.addCleanup(restore)
    Gui.addLanguagePath(TRANSLATIONSPATH)
    prefs.SetString("Language", language)
    Gui.setLocale(language)
    Gui.updateLocale()
    QtCore.QLocale.setDefault(QtCore.QLocale(qt_locale))
    deliver_language_change()


def deliver_language_change():
    """Deliver the language change posted to the windows now, not inside the next test.

    A late one puts back the standard texts of the open dialogs, as Apply over Apply and continue.
    """
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.LanguageChange)


def keep_auto_preview(test, value=None):
    """Restore the remembered check box state after ``test``; ``value`` None starts from the default."""
    param = get_param_group(writable=True)
    stored = AUTO_PREVIEW_PARAM in param.GetBools()
    previous = param.GetBool(AUTO_PREVIEW_PARAM, True)

    def restore():
        if stored:
            param.SetBool(AUTO_PREVIEW_PARAM, previous)
        else:
            param.RemBool(AUTO_PREVIEW_PARAM)

    test.addCleanup(restore)
    if value is None:
        param.RemBool(AUTO_PREVIEW_PARAM)
    else:
        param.SetBool(AUTO_PREVIEW_PARAM, value)


def close_by_freecad(test):
    """Close the dialog as FreeCAD does by itself, and check that nothing is recomputed before the dialog is deleted: a
    recompute runs events, and while FreeCAD deletes the dialog they can crash it (1.1.4)."""
    recomputed = []

    class Observer:
        def slotRecomputedDocument(self, doc):
            recomputed.append(doc.Name)

    observer = Observer()
    App.addDocumentObserver(observer)
    try:
        Gui.Control.closeDialog()
        test.assertEqual([], recomputed)
        QtWidgets.QApplication.processEvents()
    finally:
        App.removeDocumentObserver(observer)
