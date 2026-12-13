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


# The mark ``PieceFollower._followed`` keeps for a document whose recompute has had its chance to follow, from that
# chance until ``slotRecomputedDocument``; no mark: no recompute running, or one that has computed nothing yet.
# - ``_BEFORE``: FreeCAD called ``slotBeforeRecomputeDocument`` (the GUI, FreeCAD 26.3), which followed if needed.
# - ``_FIRST_OBJECT``: it did not (FreeCAD 1.1.4 without the GUI); the chance came at the first object computed, and
#   nothing was waiting (or the follow raised).
# - ``_FOLLOWED_AT_FIRST_OBJECT``: as ``_FIRST_OBJECT``, and it followed there: at its end, the followers the recompute
#   computed before the follow, and what uses them, are computed again (``_recompute_touched_followers``).
_BEFORE = "before"
_FIRST_OBJECT = "first object"
_FOLLOWED_AT_FIRST_OBJECT = "followed at first object"
# Names of the documents whose followers are computed again now, when their recompute is over: what that computes is
# not a recompute of the document for any follower (each observer is another ``PieceFollower``).
_COMPUTING_AGAIN = set()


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
    the new piece, and the objects relinked are computed later in that same recompute. A follower that recompute had
    already computed (or failed to compute) against the piece it linked before, and is left touched, is computed once
    more when the recompute is over (L18), and then the objects using it (an Unfolded Bar), so that one recompute
    leaves nothing touched (L23); the objects using one that fails again stay touched, as FreeCAD leaves the objects
    using a failed one (L26). A recompute that computes nothing follows nothing, nor does the recompute of one
    object; the mark stays for the next one. It runs once per recompute either way.

    A recompute that ends without ``slotRecomputedDocument`` leaves its ``_followed`` mark. FreeCAD 1.1.4 always calls
    it unless the recompute raises something other than a ``Base::Exception``: the recompute right after, when nothing
    is done in the document in between, takes that mark for its own (it follows nothing, and at its end computes again
    the followers it leaves touched); the one after follows. Anything done in the document outside a recompute
    (a new piece, the recompute of one object) shows that it is over and removes the mark at once.
    """

    # The properties of an object that follows its pieces (``is_follower``) naming the pieces it starts from.
    OWN_LINKS = ()

    def __init__(self):
        self._waiting = set()
        # Names of the documents whose recompute running now has had its chance to follow: name -> how (``_BEFORE``,
        # ``_FIRST_OBJECT`` or ``_FOLLOWED_AT_FIRST_OBJECT``, the marks described where they are defined).
        self._followed = {}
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
        self._over_unless_recomputing(doc)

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
        self._followed[doc.Name] = _BEFORE
        self._follow_if_waiting(doc)

    def slotRecomputedObject(self, obj):
        # Where FreeCAD does not call ``slotBeforeRecomputeDocument``: at the first object the recompute computed.
        # Not at the recompute of one object (``obj.recompute()``), which the document is not ``Recomputing`` for.
        doc = getattr(obj, "Document", None)
        if doc is None or doc.Name in _COMPUTING_AGAIN:
            return
        if not getattr(doc, "Recomputing", False):
            self._over_unless_recomputing(doc)
            return
        if doc.Name in self._followed:
            return
        self._followed[doc.Name] = _FIRST_OBJECT
        if self._follow_if_waiting(doc):
            self._followed[doc.Name] = _FOLLOWED_AT_FIRST_OBJECT

    def slotRecomputedDocument(self, doc):
        # Removed first: the followers computed again here start no other round.
        if self._followed.pop(doc.Name, None) == _FOLLOWED_AT_FIRST_OBJECT:
            self._recompute_touched_followers(doc)

    def _recompute_touched_followers(self, doc):
        """Compute once more each follower of ``doc`` the recompute left touched, then the objects using it.

        The follower was computed before the follow relinked it, against the piece it linked then, and FreeCAD does
        not compute it again in that recompute, nor the objects using it, which it skipped or computed against the
        follower as it was. Each is computed after the objects it uses, once, while it is touched, and only when every
        object of this pass it uses ended valid and untouched: so are the objects using one computed here; those
        using one that fails again (directly or not) stay touched, even those the recompute had left touched, as
        FreeCAD leaves the objects using a failed one (L26).
        """
        _COMPUTING_AGAIN.add(doc.Name)
        try:
            followers = [obj for obj in doc.Objects if self.is_follower(obj) and "Touched" in obj.State]
            ordered = _with_users_in_order(followers)
            in_pass = {_key(obj) for obj in ordered}
            for obj in ordered:
                if "Touched" not in obj.State or any(
                    _key(used) in in_pass and not _up_to_date(used) for used in obj.OutList
                ):
                    continue
                # Recomputing still: the document is not recomputed again here (FreeCAD ignores that), the object is.
                # As the recompute does with an object it computed, it is no longer touched, and the objects using it
                # are.
                if obj.recompute():
                    obj.purgeTouched()
                    for user in obj.InList:
                        user.touch()
        finally:
            _COMPUTING_AGAIN.discard(doc.Name)

    def _over_unless_recomputing(self, doc):
        """Forget that a recompute of ``doc`` followed at its first object once ``doc`` is not recomputing: one that
        ended without ``slotRecomputedDocument`` would keep the next one from following.

        A ``_BEFORE`` mark stays: where FreeCAD calls ``slotBeforeRecomputeDocument`` it sets the mark anew at the
        start of every recompute, so a mark left by one that ended early keeps no other from following.
        """
        if self._followed.get(doc.Name, _BEFORE) != _BEFORE and not getattr(doc, "Recomputing", False):
            del self._followed[doc.Name]

    def _follow_if_waiting(self, doc):
        """Run ``follow(doc)`` when ``doc`` is marked; returns whether it ran."""
        if doc.Name not in self._waiting:
            return False
        self._waiting.discard(doc.Name)
        if not self.concerns(doc):
            return False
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
        return True

    def slotDeletedDocument(self, doc):
        self._waiting.discard(doc.Name)
        self._followed.pop(doc.Name, None)


def _with_users_in_order(objects):
    """``objects`` and the objects using them (``InList``), directly or not, each after every one of them it uses."""
    seen, finished = set(), []

    def visit(obj):
        key = _key(obj)
        if key in seen:
            return
        seen.add(key)
        for user in obj.InList:
            visit(user)
        # After its users: reversed, the list has each object before them.
        finished.append(obj)

    for obj in objects:
        visit(obj)
    return finished[::-1]


def _key(obj):
    """What tells ``obj`` from every other object of every document."""
    return (obj.Document.Name, obj.Name)


def _up_to_date(obj):
    """Whether ``obj`` is valid and not touched."""
    return "Touched" not in obj.State and "Invalid" not in obj.State
