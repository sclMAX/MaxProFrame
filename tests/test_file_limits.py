"""S5 (library-security): files that come from other people are refused before they are read whole when larger than
the ZIP member limit. Runs without FreeCAD."""

import json
import os
import shutil
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch

from freecad.maxproframe import file_limits, library_archive
from freecad.maxproframe.file_limits import FileTooLarge, NotARegularFile, load_bounded_json, read_bounded_bytes


class FileLimitsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="mpf_file_limits_")
        self.addCleanup(shutil.rmtree, self.root)
        limit = patch.object(file_limits, "MAX_FILE_BYTES", 1024)
        limit.start()
        self.addCleanup(limit.stop)

    def write(self, name, data):
        path = os.path.join(self.root, name)
        with open(path, "wb") as stream:
            stream.write(data)
        return path

    def test_limit_is_the_zip_member_limit(self):
        self.assertEqual(library_archive.MAX_MEMBER_BYTES, 64 * 1024 * 1024)
        with patch.object(file_limits, "MAX_FILE_BYTES", library_archive.MAX_MEMBER_BYTES):
            self.assertIn("64 MiB", str(FileTooLarge("/any/where/x.json")))

    def test_files_up_to_the_limit_are_read(self):
        for size in (0, 1, 1024):
            with self.subTest(size=size):
                data = b"a" * size
                self.assertEqual(read_bounded_bytes(self.write("small.bin", data)), data)

    def test_file_over_the_limit_is_refused_by_its_size_before_reading(self):
        path = self.write("big.dxf", b"a" * 2048)
        with patch.object(file_limits.os, "open", wraps=os.open) as opened:
            with self.assertRaises(FileTooLarge) as caught:
                read_bounded_bytes(path)
        self.assertIsInstance(caught.exception, ValueError)
        message = str(caught.exception)
        self.assertIn("'big.dxf'", message)
        self.assertIn("1 KiB", message)
        self.assertNotIn(self.root, message)
        self.assertEqual(caught.exception.limit, 1024)
        # Refused by its size: the file was never opened, so nothing of it was read.
        opened.assert_not_called()

    def test_file_that_grows_past_the_limit_after_the_size_check_is_refused(self):
        path = self.write("grown.json", b"a" * 2048)
        real_stat = os.stat

        class SmallStat:
            st_size = 10
            st_mode = real_stat(path).st_mode

        def stale_stat(target, *args, **kwargs):
            return SmallStat() if os.fspath(target) == path else real_stat(target, *args, **kwargs)

        with patch.object(file_limits.os, "stat", side_effect=stale_stat):
            with self.assertRaises(FileTooLarge) as caught:
                read_bounded_bytes(path)
        self.assertIn("'grown.json'", str(caught.exception))
        self.assertIn("1 KiB", str(caught.exception))

    def test_explicit_limit_overrides_the_default(self):
        path = self.write("data.bin", b"a" * 100)
        self.assertEqual(len(read_bounded_bytes(path, limit=100)), 100)
        with self.assertRaisesRegex(FileTooLarge, "'data.bin'.*99 bytes"):
            read_bounded_bytes(path, limit=99)

    def test_json_under_the_limit_is_loaded(self):
        path = self.write("library.json", json.dumps({"_metadata": {"name": "Ñandú"}}).encode("utf-8"))
        self.assertEqual(load_bounded_json(path), {"_metadata": {"name": "Ñandú"}})

    def test_json_over_the_limit_is_refused(self):
        path = self.write("library.json", json.dumps({"pad": "a" * 2048}).encode("utf-8"))
        with self.assertRaisesRegex(FileTooLarge, "'library.json'.*1 KiB"):
            load_bounded_json(path)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX FIFOs")
    def test_a_fifo_is_refused_without_waiting_for_a_writer(self):
        # A shared folder can hold a FIFO named library.json: opening it for reading must not wait for a writer.
        path = os.path.join(self.root, "library.json")
        os.mkfifo(path)
        with self.assertRaisesRegex(NotARegularFile, r"^File 'library\.json' is not a regular file\.$"):
            read_bounded_bytes(path)

    @unittest.skipUnless(os.path.exists("/dev/zero"), "POSIX devices")
    def test_a_link_to_a_device_is_refused(self):
        link = os.path.join(self.root, "zero.json")
        os.symlink("/dev/zero", link)
        # Refused by its kind before it is opened: opening some devices has side effects.
        with patch.object(file_limits.os, "open", wraps=os.open) as opened:
            with self.assertRaisesRegex(NotARegularFile, "'zero.json'"):
                read_bounded_bytes(link)
        opened.assert_not_called()

    def test_a_regular_file_is_read_in_blocking_mode(self):
        # O_NONBLOCK only guards the open against a FIFO; reads must not stop early on a mount that honours it.
        path = self.write("library.json", b"a" * 300)
        flags = []
        real_read = file_limits._read_chunks

        def spy(stream, descriptor, limit):
            if hasattr(os, "O_NONBLOCK"):
                import fcntl

                flags.append(fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_NONBLOCK)
            return real_read(stream, descriptor, limit)

        with patch.object(file_limits, "_read_chunks", side_effect=spy):
            self.assertEqual(len(read_bounded_bytes(path)), 300)
        self.assertTrue(all(flag == 0 for flag in flags))

    def test_a_small_file_does_not_allocate_the_whole_limit(self):
        path = self.write("folders.json", b"{}")
        with patch.object(file_limits, "MAX_FILE_BYTES", library_archive.MAX_MEMBER_BYTES):
            tracemalloc.start()
            try:
                self.assertEqual(read_bounded_bytes(path), b"{}")
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        self.assertLess(peak, 1024 * 1024)

    def test_json_errors_are_unchanged(self):  # PRESERVE: callers keep telling bad JSON and bad text apart
        with self.assertRaises(json.JSONDecodeError):
            load_bounded_json(self.write("bad.json", b"{bad"))
        with self.assertRaises(UnicodeDecodeError):
            load_bounded_json(self.write("bad_text.json", b'"\xff"'))
        with self.assertRaises(FileNotFoundError):
            load_bounded_json(os.path.join(self.root, "missing.json"))


if __name__ == "__main__":
    unittest.main()
