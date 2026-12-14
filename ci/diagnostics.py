"""Bounded, read-only native CI evidence. Never pump events or answer dialogs."""

import faulthandler
import json
import pathlib
import signal
import sys
import time
from collections import deque

# The runner timeout (ci/targets.json: 480, 540, 600 s) is not passed to the macro, so the snapshots
# cover the longest one.
SNAPSHOT_MS = 30000
SNAPSHOT_CAP = 20  # 20 x 30 s = 600 s, the longest timeout.


def modal_snapshot(app):
    """Only the class of the active modal widget; deliberately exclude titles, text and object names.

    The other top-level widgets are left alone: wrapping each of them at a timer tick crashed PySide
    (SIGSEGV in getWrapperForQObject) on a widget Qt was destroying, in the middle of a test.
    """
    try:
        active = app.activeModalWidget()
        return {"active_modal": str(active.metaObject().className())[:80] if active else None}
    except Exception:
        return {"unavailable": True}


class Session:
    def __init__(self, directory, qt, widgets):
        self.stack_file = open(pathlib.Path(directory) / "python-stacks.log", "wb")
        self.timer = None
        self.count = 0
        self.started = time.monotonic()
        self.path = pathlib.Path(directory) / "modal-state.jsonl"
        # CPython bounds each dump to 100 threads, 100 frames/thread and 500 characters/string. No locals
        # or source lines. No periodic dump (dump_traceback_later): its watchdog thread walks the frames of
        # the running main thread without the GIL and crashed FreeCAD with SIGSEGV (issue #220).
        self.dump_signal = getattr(signal, "SIGUSR1", None)  # None on Windows
        registered = False
        try:
            if self.dump_signal is not None:
                # On a timeout the runner sends SIGUSR1, then kills FreeCAD: the stack it hung in.
                faulthandler.register(self.dump_signal, file=self.stack_file, all_threads=True)
                registered = True
            # A native crash (SIGSEGV, SIGABRT) dumps the Python stack of every thread here, then
            # chains to the handler installed before (FreeCAD's): the exit code does not change.
            faulthandler.enable(file=self.stack_file, all_threads=True)
        except Exception:
            if registered:
                # Never leave SIGUSR1 writing to the descriptor closed just below.
                faulthandler.unregister(self.dump_signal)
            self.stack_file.close()
            raise
        if qt is not None and widgets is not None:
            self.attach_qt(qt, widgets)

    def attach_qt(self, qt, widgets):
        self.timer = qt.QTimer()
        self.timer.timeout.connect(lambda: self.snapshot(widgets.QApplication.instance()))
        self.timer.start(SNAPSHOT_MS)

    def snapshot(self, app):
        if self.count >= SNAPSHOT_CAP:
            return
        self.count += 1
        try:
            state = modal_snapshot(app)
            state["elapsed_seconds"] = round(time.monotonic() - self.started, 1)
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(state, ensure_ascii=True) + "\n")
        except Exception:
            pass
        if self.count == SNAPSHOT_CAP and self.timer is not None:
            self.timer.stop()

    def stop(self):
        if self.timer is not None:
            self.timer.stop()
        if self.dump_signal is not None:
            faulthandler.unregister(self.dump_signal)
        faulthandler.disable()
        self.stack_file.close()


def event_number(value):
    """PySide6 enums expose .value; PySide2 also accepts integer conversion."""
    return int(getattr(value, "value", value))


class StructuralObserver:
    def __init__(self, directory):
        self.path = pathlib.Path(directory) / "qt-events.jsonl"
        self.count = 0
        self.errors = set()
        self.ordinary = []
        self.modal = deque(maxlen=64)
        self.failures = []
        self.started = time.monotonic()

    def record(self, widget, kind):
        try:
            state = {
                "event": event_number(kind),
                "class": str(widget.metaObject().className())[:80],
                "visible": bool(widget.isVisible()),
                "modal": bool(widget.isModal()),
            }
        except Exception as exc:
            self.failure("event", exc)
            return
        self.write(state)

    def failure(self, phase, exc):
        key = (phase, type(exc).__name__[:80])
        if key not in self.errors and len(self.errors) < 16:
            self.errors.add(key)
            self.write({"phase": phase, "error": key[1]})

    def write(self, state):
        if "error" in state:
            if len(self.failures) >= 16:
                return
            self.failures.append(state)
        elif state.get("modal"):
            self.modal.append(state)
        else:
            if len(self.ordinary) >= 192:
                return
            self.ordinary.append(state)
        self.count = len(self.ordinary) + len(self.modal) + len(self.failures)
        state["elapsed_seconds"] = round(time.monotonic() - self.started, 3)
        # Reserve modal tail and error capacity: startup widgets cannot consume it.
        rows = sorted([*self.ordinary, *self.modal, *self.failures], key=lambda row: row["elapsed_seconds"])
        try:
            with self.path.open("w", encoding="utf-8") as stream:
                for row in rows:
                    stream.write(json.dumps(row) + "\n")
        except OSError as exc:
            key = ("write", type(exc).__name__[:80])
            if key not in self.errors:
                self.errors.add(key)
                sys.stderr.write(json.dumps({"phase": key[0], "error": key[1]}) + "\n")


def attach_structural(session, qt, widgets, directory):
    """Install a passive, retained application event filter in manual mode only."""
    observer = StructuralObserver(directory)
    kinds = {
        event_number(getattr(qt.QEvent, name)) for name in ("Show", "Hide", "Close", "WindowBlocked", "WindowUnblocked")
    }

    class Filter(qt.QObject):
        def eventFilter(self, watched, event):
            try:
                kind = event_number(event.type())
                if kind in kinds and isinstance(watched, widgets.QWidget):
                    observer.record(watched, kind)
            except Exception as exc:
                observer.failure("callback", exc)
            return False

    session.event_filter = Filter()
    session.observer = observer
    app = widgets.QApplication.instance()
    app.installEventFilter(session.event_filter)
    session.snapshot(app)


def start(directory, qt=None, widgets=None):
    return Session(directory, qt, widgets)
