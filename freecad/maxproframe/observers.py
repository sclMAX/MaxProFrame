"""The document and selection observers of MaxProFrame, installed on first use and removed on teardown.

FreeCAD keeps an observer for the life of the process: importing a module adds none (FreeCAD/Addons#220, M2;
odd/tasks/addons-220-review.md, S2). The object type that needs one installs it when it is made or opened
(``ensure``), once, under its name; the same name with another factory (the module run again by ``importlib.reload``)
replaces it, so one only is ever active. Closing the last open document is what removes them: with the GUI, from its
event loop once FreeCAD has finished closing it, unless a document is open again by then; without it, at once, all but
the teardown observer, which FreeCAD is calling then (``Teardown``). ``remove_all`` removes them all at once (the tests
use it).

Typical use, in the proxy that needs the observer::

    def __init__(self, obj):
        observers.ensure(MY_OBSERVER_KEY, MyObserver)

``PieceFollower`` is the base of the observers that have an object follow the newest piece built on a piece (the
Folded Bar and the Profile Pattern).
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

        try:
            Gui.Selection.addObserver(observer)
        except Exception:
            # Not left attached unrecorded: nothing could remove it later.
            App.removeDocumentObserver(observer)
            raise
    _INSTALLED[name] = Installed(factory, observer, selection)
    _teardown_last()
    return observer


def remove_all():
    """Remove every observer installed, and the one waiting for the last document to close."""
    _remove_installed()
    while _TEARDOWN:
        _quietly(App.removeDocumentObserver, _TEARDOWN.pop())


def _remove_installed():
    for name in list(_INSTALLED):
        _remove(name)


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


def _remove_all_without_documents():
    if not App.listDocuments():
        remove_all()


class Teardown:
    """Removes every observer installed when the last open document closes.

    With the GUI it waits for the event loop: FreeCAD is still telling the observers that the document closes.
    Without it there is no event loop to wait for: it removes the others at once, which FreeCAD has already called
    (it is added after them), but not itself: removing an observer frees it, and FreeCAD is running its method. It
    stays, with nothing to remove, until the next ``ensure`` replaces it or ``remove_all`` removes it, both outside
    FreeCAD's call.
    """

    def slotDeletedDocument(self, doc):
        if not all(name == doc.Name for name in App.listDocuments()):
            return
        if App.GuiUp:
            from PySide import QtCore

            QtCore.QTimer.singleShot(0, _remove_all_without_documents)
        else:
            _remove_installed()


# The properties of a trim, cutout or drill hole naming the piece it is made from: the links ``newest_piece`` walks.
PIECE_LINKS = ("TrimmedBody", "baseObject")


def is_piece_on_another(obj):
    """Whether ``obj`` is a trim, cutout or drill hole: made from another piece."""
    return any(prop in getattr(obj, "PropertiesList", ()) for prop in PIECE_LINKS)


class PieceFollower:
    """A document observer that has ``follow(doc)`` link the newest pieces of ``doc``, only when that may be needed.

    A document is marked (``wait``) when one of these happens in it: a Folded Bar or a pattern is made or opened, a
    ``PIECE_LINKS`` property changes, one of the ``OWN_LINKS`` of an object that follows its pieces is set other than
    by the follow or a recompute (by hand, by a panel), an object is removed, an object is restored into it (opened,
    pasted, duplicated: ``Document.importObjects``, ``copyObject``), an Undo or Redo runs, or a piece is shown or
    hidden other than by a recompute (``newest_piece`` goes by what is shown). Before the next recompute of a marked
    document that ``concerns`` the follower, ``follow(doc)`` runs and the mark goes; one that fails stays marked for
    the next recompute. No other recompute runs it. A command that makes a piece and recomputes in its own Undo step
    has the relink in that step, so one Undo takes back both.

    FreeCAD 1.1.4 without the GUI (freecadcmd) never calls ``slotBeforeRecomputeDocument``
    (odd/tasks/headless-factories.md, L10 and L13): there it runs once the recompute has computed its first object,
    the new piece, and the objects relinked are computed later in that same recompute. A recompute that computes
    nothing follows nothing, nor does the recompute of one object; the mark stays for the next one. It runs once per
    recompute either way.
    """

    # The properties of an object that follows its pieces (``is_follower``) naming the pieces it starts from.
    OWN_LINKS = ()

    def __init__(self):
        self._waiting = set()
        # Names of the documents whose recompute running now has had its chance to follow.
        self._followed = set()
        # While ``follow`` runs: what it writes marks nothing, or each follow would ask for the next one.
        self._following = False

    def follow(self, doc):
        raise NotImplementedError

    def concerns(self, doc):
        """Whether ``doc`` holds an object that follows its pieces."""
        raise NotImplementedError

    def is_follower(self, obj):
        """Whether ``obj`` is an object that follows its pieces: its ``OWN_LINKS`` mark its document."""
        return False

    def wait(self, doc):
        """Mark ``doc``: follow its pieces before its next recompute."""
        self._waiting.add(doc.Name)

    def is_waiting(self, doc):
        return doc.Name in self._waiting

    def slotCreatedObject(self, obj):
        # Restored into the document: its properties are set while it restores, when no change marks it.
        doc = getattr(obj, "Document", None)
        if doc is not None and getattr(doc, "Restoring", False):
            self.wait(doc)

    def slotChangedObject(self, obj, prop):
        if prop in PIECE_LINKS:
            self._wait_unless_restoring(obj)
        elif prop == "Visibility" and is_piece_on_another(obj):
            # Not the pieces a recompute hides: a Folded Bar hides those it folds.
            if not getattr(getattr(obj, "Document", None), "Recomputing", False):
                self._wait_unless_restoring(obj)
        elif prop in self.OWN_LINKS and not self._following and self.is_follower(obj):
            # Not what a recompute writes: the object follows its pieces there itself.
            if not getattr(getattr(obj, "Document", None), "Recomputing", False):
                self._wait_unless_restoring(obj)

    def slotDeletedObject(self, obj):
        self._wait_unless_restoring(obj)

    def slotUndoDocument(self, doc):
        self.wait(doc)

    def slotRedoDocument(self, doc):
        self.wait(doc)

    def _wait_unless_restoring(self, obj):
        # A restored object marks its document once (``slotCreatedObject``), not each property it restores.
        doc = getattr(obj, "Document", None)
        if doc is not None and not getattr(doc, "Restoring", False):
            self.wait(doc)

    def slotBeforeRecomputeDocument(self, doc):
        self._followed.add(doc.Name)
        self._follow_if_waiting(doc)

    def slotRecomputedObject(self, obj):
        # Where FreeCAD does not call ``slotBeforeRecomputeDocument``: at the first object the recompute computed.
        # Not at the recompute of one object (``obj.recompute()``), which the document is not ``Recomputing`` for.
        doc = getattr(obj, "Document", None)
        if doc is None or not getattr(doc, "Recomputing", False) or doc.Name in self._followed:
            return
        self._followed.add(doc.Name)
        self._follow_if_waiting(doc)

    def slotRecomputedDocument(self, doc):
        self._followed.discard(doc.Name)

    def _follow_if_waiting(self, doc):
        if doc.Name not in self._waiting:
            return
        self._waiting.discard(doc.Name)
        if not self.concerns(doc):
            return
        self._following = True
        try:
            self.follow(doc)
        except Exception:
            # Marked again, so the next recompute retries; raised, so FreeCAD reports it in the Report view as
            # before: a follow that keeps failing must not go unseen.
            self.wait(doc)
            raise
        finally:
            self._following = False

    def slotDeletedDocument(self, doc):
        self._waiting.discard(doc.Name)
        self._followed.discard(doc.Name)
