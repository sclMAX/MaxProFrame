"""The document and selection observers of MaxProFrame, installed on first use and removed on teardown.

FreeCAD keeps an observer for the life of the process: importing a module adds none (FreeCAD/Addons#220, M2;
odd/tasks/addons-220-review.md, S2). The object type that needs one installs it when it is made or opened
(``ensure``), once, under its name; the same name with another factory (the module run again by ``importlib.reload``)
replaces it, so one only is ever active. Closing the last open document removes them all, after each one has seen
that document close; ``remove_all`` removes them at once (a workbench teardown, the tests).

Typical use, in the proxy that needs the observer::

    def __init__(self, obj):
        observers.ensure(MY_OBSERVER, MyObserver)
"""

from collections import namedtuple

import FreeCAD as App

Installed = namedtuple("Installed", "factory observer selection")

# Kept when this module itself is run again: the observers installed stay known, so they can be removed.
if "_INSTALLED" not in globals():
    # name -> Installed
    _INSTALLED = {}
    # [the teardown observer] while one is installed.
    _TEARDOWN = []


def installed():
    """{name: observer} of the observers installed now."""
    return {name: entry.observer for name, entry in _INSTALLED.items()}


def ensure(name, factory, selection=False):
    """The observer installed as ``name``; ``factory()`` installed first when there is none, or one of another factory.

    It is added as a document observer, and with ``selection`` as a selection observer of the GUI too.
    """
    entry = _INSTALLED.get(name)
    if entry is not None and entry.factory is factory:
        return entry.observer
    if entry is not None:
        _remove(name)
    observer = factory()
    App.addDocumentObserver(observer)
    if selection:
        import FreeCADGui as Gui

        Gui.Selection.addObserver(observer)
    _INSTALLED[name] = Installed(factory, observer, selection)
    _teardown_last()
    return observer


def remove_all():
    """Remove every observer installed, and the one waiting for the last document to close."""
    for name in list(_INSTALLED):
        _remove(name)
    while _TEARDOWN:
        _quietly(App.removeDocumentObserver, _TEARDOWN.pop())


def _remove(name):
    entry = _INSTALLED.pop(name)
    _quietly(App.removeDocumentObserver, entry.observer)
    if entry.selection:
        import FreeCADGui as Gui

        _quietly(Gui.Selection.removeObserver, entry.observer)


def _quietly(remove, observer):
    try:
        remove(observer)
    except Exception as error:
        App.Console.PrintLog(f"MaxProFrame: observer not removed: {error}\n")


def _teardown_last():
    """Have the teardown observer added after every other: FreeCAD calls the observers in the order they were added,
    so each one sees the last document close before it is removed."""
    while _TEARDOWN:
        _quietly(App.removeDocumentObserver, _TEARDOWN.pop())
    teardown = Teardown()
    App.addDocumentObserver(teardown)
    _TEARDOWN.append(teardown)


class Teardown:
    """Removes every observer installed when the last open document closes."""

    def slotDeletedDocument(self, doc):
        if all(name == doc.Name for name in App.listDocuments()):
            remove_all()
