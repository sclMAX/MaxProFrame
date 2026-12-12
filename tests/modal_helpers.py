"""Answer a modal dialog that a click opens with exec()."""

import time

from PySide import QtCore, QtWidgets


def answer_modal(trigger, action, object_name, timeout_s=10):
    """Call trigger(), run action(modal) once on the modal named object_name, re-raise action errors.

    A timer that reads activeModalWidget() once can fire before the modal exists, when the click
    processes events before exec(); the dialog then opens with nobody to close it and the suite
    hangs. So poll until the expected modal is active. Past the deadline any other active modal is
    rejected and reported, so trigger() returns and the test fails instead of hanging.
    """
    app = QtWidgets.QApplication.instance()
    deadline = time.monotonic() + timeout_s
    state = {"answered": False, "error": None, "other": None}
    timer = QtCore.QTimer()
    timer.setSingleShot(True)

    def poll():
        modal = app.activeModalWidget()
        if modal is not None and modal.objectName() == object_name:
            state["answered"] = True
            try:
                action(modal)
            except BaseException as error:
                state["error"] = error
                modal.reject()
            return
        if modal is not None and time.monotonic() >= deadline:
            state["other"] = state["other"] or f"{type(modal).__name__} {modal.objectName()!r}"
            modal.reject()
        timer.start(10)

    timer.timeout.connect(poll)
    timer.start(0)
    try:
        trigger()
    finally:
        timer.stop()
    if state["error"] is not None:
        raise state["error"]
    if state["other"] is not None:
        raise AssertionError(f"{state['other']} was active instead of {object_name!r}; rejected after {timeout_s}s")
    if not state["answered"]:
        raise AssertionError(f"no modal {object_name!r} opened")
