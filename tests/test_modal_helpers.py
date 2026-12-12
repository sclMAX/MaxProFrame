"""Native checks for answer_modal when the click pumps events before its modal exec()."""

import time
import unittest

from modal_helpers import answer_modal
from PySide import QtCore, QtWidgets


class TestAnswerModal(unittest.TestCase):
    def setUp(self):
        self.dialogs = []
        self.returned = False
        self.received = []
        self.button = QtWidgets.QPushButton()

    def open_dialog(self, name):
        # The race: events are processed before exec(), so a timer armed before the click fires with no modal.
        QtWidgets.QApplication.processEvents()
        dialog = QtWidgets.QDialog()
        dialog.setObjectName(name)
        self.dialogs.append(dialog)
        dialog.exec()
        self.returned = True

    def click_opening(self, name):
        self.button.clicked.connect(lambda: self.open_dialog(name))
        return self.button.click

    def test_action_runs_on_the_dialog_opened_after_processing_events(self):
        def accept(modal):
            self.received.append(modal)
            modal.accept()

        answer_modal(self.click_opening("expected_dialog"), accept, "expected_dialog")
        self.assertEqual(self.received, self.dialogs)
        self.assertEqual(len(self.dialogs), 1)
        self.assertEqual(self.dialogs[0].result(), QtWidgets.QDialog.Accepted)
        self.assertTrue(self.returned)
        self.assertIsNone(QtWidgets.QApplication.activeModalWidget())

    def test_action_error_rejects_the_dialog_and_is_reraised(self):
        error = ValueError("action failed")

        def fail(modal):
            self.received.append(modal)
            raise error

        with self.assertRaises(ValueError) as raised:
            answer_modal(self.click_opening("expected_dialog"), fail, "expected_dialog")
        self.assertIs(raised.exception, error)
        self.assertEqual(self.received, self.dialogs)
        self.assertEqual(self.dialogs[0].result(), QtWidgets.QDialog.Rejected)
        self.assertTrue(self.returned)
        self.assertIsNone(QtWidgets.QApplication.activeModalWidget())

    def test_other_modal_is_rejected_at_the_deadline_and_reported(self):
        start = time.monotonic()
        with self.assertRaisesRegex(AssertionError, "'other_dialog'.*'expected_dialog'"):
            answer_modal(self.click_opening("other_dialog"), self.received.append, "expected_dialog", timeout_s=1)
        self.assertGreaterEqual(time.monotonic() - start, 1)
        self.assertEqual(self.received, [])
        self.assertEqual(self.dialogs[0].result(), QtWidgets.QDialog.Rejected)
        self.assertTrue(self.returned)
        self.assertIsNone(QtWidgets.QApplication.activeModalWidget())

    def test_click_without_modal_fails_and_stops_polling(self):
        self.button.clicked.connect(QtWidgets.QApplication.processEvents)
        with self.assertRaisesRegex(AssertionError, "no modal 'expected_dialog' opened"):
            answer_modal(self.button.click, self.received.append, "expected_dialog")
        # A matching modal opened afterwards must not be answered by a leftover poll.
        later = QtWidgets.QDialog()
        later.setObjectName("expected_dialog")
        QtCore.QTimer.singleShot(200, later.reject)
        later.exec()
        self.assertEqual(self.received, [])
        self.assertEqual(later.result(), QtWidgets.QDialog.Rejected)


if __name__ == "__main__":
    unittest.main()
