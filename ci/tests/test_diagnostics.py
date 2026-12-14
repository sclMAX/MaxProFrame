"""Deterministic diagnostics tests; no native Qt dependency."""

import json
import pathlib
import signal
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

from ci import diagnostics


class TestDiagnostics(unittest.TestCase):
    def test_snapshot_is_read_only_bounded_and_excludes_widget_text(self):
        widget = mock.Mock()
        widget.metaObject.return_value.className.return_value = "QMessageBox"
        widget.isVisible.return_value = True
        widget.isModal.return_value = True
        app = mock.Mock()
        app.activeModalWidget.return_value = widget
        snapshot = diagnostics.modal_snapshot(app)
        self.assertEqual(snapshot, {"active_modal": "QMessageBox"})
        # Wrapping every top-level widget at a timer tick crashed PySide on a widget Qt was destroying.
        app.topLevelWidgets.assert_not_called()
        app.allWidgets.assert_not_called()
        for forbidden in ("accept", "reject", "close", "done", "text", "windowTitle", "objectName"):
            getattr(widget, forbidden).assert_not_called()
        app.processEvents.assert_not_called()

    def test_stack_dump_never_on_a_timer_and_bounded_timer_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            timer = mock.Mock()
            qt = mock.Mock()
            qt.QTimer.return_value = timer
            widgets = mock.Mock()
            widgets.QApplication.instance.return_value = mock.Mock()
            with (
                mock.patch.object(diagnostics.faulthandler, "dump_traceback_later") as arm,
                mock.patch.object(diagnostics.faulthandler, "enable") as enable,
                mock.patch.object(diagnostics.faulthandler, "register", create=True),
            ):
                session = diagnostics.start(directory, qt, widgets)
                # No watchdog thread: it walks the frames of the running main thread and crashed FreeCAD (#220).
                arm.assert_not_called()
                enable.assert_called_once_with(file=session.stack_file, all_threads=True)
            timer.start.assert_called_once_with(30000)
            callback = timer.timeout.connect.call_args.args[0]
            for _ in range(30):
                callback()
            lines = (pathlib.Path(directory) / "modal-state.jsonl").read_text().splitlines()
            self.assertEqual(len(lines), 20)
            timer.stop.assert_called()
            with (
                mock.patch.object(diagnostics.faulthandler, "unregister", create=True),
                mock.patch.object(diagnostics.faulthandler, "disable") as disable,
            ):
                session.stop()
                disable.assert_called_once_with()
            self.assertTrue(session.stack_file.closed)

    @unittest.skipUnless(hasattr(signal, "SIGUSR1"), "SIGUSR1 only exists on POSIX")
    def test_stack_dump_on_sigusr1_registered_at_start_and_unregistered_at_stop(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                mock.patch.object(diagnostics.faulthandler, "enable"),
                mock.patch.object(diagnostics.faulthandler, "register") as register,
            ):
                session = diagnostics.start(directory)
                # The runner sends SIGUSR1 on a timeout, just before the kill.
                register.assert_called_once_with(signal.SIGUSR1, file=session.stack_file, all_threads=True)
            with (
                mock.patch.object(diagnostics.faulthandler, "unregister") as unregister,
                mock.patch.object(diagnostics.faulthandler, "disable"),
            ):
                session.stop()
                unregister.assert_called_once_with(signal.SIGUSR1)
            self.assertTrue(session.stack_file.closed)

    def test_failed_start_unregisters_the_dump_signal_before_closing_its_file(self):
        # Otherwise a later SIGUSR1 would make faulthandler write to a closed (possibly reused) descriptor.
        usr1 = 10
        with tempfile.TemporaryDirectory() as directory:
            closed_at_unregister = []
            with (
                mock.patch.object(diagnostics, "signal", types.SimpleNamespace(SIGUSR1=usr1)),
                mock.patch.object(diagnostics.faulthandler, "register", create=True) as register,
                mock.patch.object(diagnostics.faulthandler, "enable", side_effect=RuntimeError("enable")),
                mock.patch.object(diagnostics.faulthandler, "unregister", create=True) as unregister,
            ):
                unregister.side_effect = lambda _: closed_at_unregister.append(register.call_args.kwargs["file"].closed)
                with self.assertRaises(RuntimeError):
                    diagnostics.start(directory)
            unregister.assert_called_once_with(usr1)
            self.assertEqual(closed_at_unregister, [False])
            self.assertTrue(register.call_args.kwargs["file"].closed)

    def test_without_sigusr1_no_dump_signal_is_registered(self):
        # Windows has no SIGUSR1: the crash handler still writes the stacks, the runner sends no signal.
        with tempfile.TemporaryDirectory() as directory:
            with (
                mock.patch.object(diagnostics, "signal", types.SimpleNamespace(), create=True),
                mock.patch.object(diagnostics.faulthandler, "dump_traceback_later") as arm,
                mock.patch.object(diagnostics.faulthandler, "enable") as enable,
                mock.patch.object(diagnostics.faulthandler, "register", create=True) as register,
                mock.patch.object(diagnostics.faulthandler, "unregister", create=True) as unregister,
                mock.patch.object(diagnostics.faulthandler, "disable") as disable,
            ):
                session = diagnostics.start(directory)
                session.stop()
            arm.assert_not_called()
            register.assert_not_called()
            unregister.assert_not_called()
            enable.assert_called_once_with(file=session.stack_file, all_threads=True)
            disable.assert_called_once_with()
            self.assertTrue(session.stack_file.closed)

    @unittest.skipUnless(hasattr(signal, "SIGUSR1"), "SIGUSR1 only exists on POSIX")
    def test_sigusr1_writes_the_python_stack_of_every_thread_and_the_process_goes_on(self):
        # What the runner gets from a hung FreeCAD on a timeout (#220).
        root = pathlib.Path(__file__).resolve().parents[2]
        script = (
            "import os, signal, sys\n"
            "from ci import diagnostics\n"
            "diagnostics.start(sys.argv[1])\n"
            "def hanging_test():\n"
            "    os.kill(os.getpid(), signal.SIGUSR1)\n"
            "hanging_test()\n"
            "print('still running')\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            proc = subprocess.run(
                [sys.executable, "-c", script, directory], cwd=root, capture_output=True, text=True, timeout=60
            )
            stacks = (pathlib.Path(directory) / "python-stacks.log").read_text(encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "still running\n")
        self.assertIn("line 5 in hanging_test", stacks)
        self.assertIn("(most recent call first)", stacks)
        self.assertNotIn("Fatal Python error", stacks)

    def test_modal_snapshots_continue_past_360_seconds_until_the_longest_timeout(self):
        # Run 48977619659 hung after the old 12-snapshot cap (359.7 s) and before its 480 s timeout.
        timeouts = json.loads((pathlib.Path(__file__).resolve().parents[1] / "targets.json").read_text())
        longest = max(entry["timeout"] for entry in timeouts.values())
        with tempfile.TemporaryDirectory() as directory:
            timer = mock.Mock()
            qt = mock.Mock()
            qt.QTimer.return_value = timer
            widgets = mock.Mock()
            app = widgets.QApplication.instance.return_value
            app.activeModalWidget.return_value = None
            with (
                mock.patch.object(diagnostics.faulthandler, "enable"),
                mock.patch.object(diagnostics.faulthandler, "register", create=True),
            ):
                session = diagnostics.start(directory, qt, widgets)
            callback = timer.timeout.connect.call_args.args[0]
            for _ in range(longest // 30 - 1):
                callback()
            timer.stop.assert_not_called()
            callback()
            timer.stop.assert_called_once_with()
            callback()
            lines = (pathlib.Path(directory) / "modal-state.jsonl").read_text().splitlines()
            self.assertEqual(len(lines), longest // 30)
            self.assertEqual(json.loads(lines[-1])["active_modal"], None)
            app.processEvents.assert_not_called()
            with (
                mock.patch.object(diagnostics.faulthandler, "unregister", create=True),
                mock.patch.object(diagnostics.faulthandler, "disable"),
            ):
                session.stop()

    def test_a_native_crash_writes_the_python_stack_of_every_thread(self):
        # A SIGSEGV in a native test leaves no other trace of the Python code that ran into it (#69).
        root = pathlib.Path(__file__).resolve().parents[2]
        script = (
            "import faulthandler, sys\n"
            "from ci import diagnostics\n"
            "diagnostics.start(sys.argv[1])\n"
            "def crashing_test():\n"
            "    faulthandler._sigsegv()\n"
            "crashing_test()\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            proc = subprocess.run(
                [sys.executable, "-c", script, directory], cwd=root, capture_output=True, text=True, timeout=60
            )
            self.assertNotEqual(proc.returncode, 0)
            stacks = (pathlib.Path(directory) / "python-stacks.log").read_text(encoding="utf-8", errors="replace")
        self.assertIn("Fatal Python error: Segmentation fault", stacks)
        self.assertIn("line 5 in crashing_test", stacks)
        self.assertIn("(most recent call first)", stacks)

    def test_qt_snapshot_failure_is_nonfatal_and_does_not_record_exception_text(self):
        app = mock.Mock()
        app.activeModalWidget.side_effect = RuntimeError("private text")
        self.assertEqual(diagnostics.modal_snapshot(app), {"unavailable": True})
