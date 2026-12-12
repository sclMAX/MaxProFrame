"""Size limits for files that come from other people (library-security S5). Runs without FreeCAD.

A DXF or library JSON file larger than the ZIP member limit is refused before it is read whole: its size is checked
first, and at most one byte more than the limit is ever read, so a file that grows after the check is refused too.
"""

import json
import os
import stat

try:
    import fcntl
except ImportError:  # Windows: no FIFOs, files open in blocking mode
    fcntl = None

from freecad.maxproframe.library_archive import MAX_MEMBER_BYTES

# Patched by tests through this module, so every reader picks it up at call time.
MAX_FILE_BYTES = MAX_MEMBER_BYTES


def _limit_text(limit):
    for unit, size in (("MiB", 1024 * 1024), ("KiB", 1024)):
        if limit >= size and limit % size == 0:
            return f"{limit // size} {unit}"
    return f"{limit} bytes"


class FileTooLarge(ValueError):
    """A file larger than the limit; the message names the file (base name only) and the limit."""

    def __init__(self, path, limit=None):
        self.path = os.fspath(path)
        self.limit = MAX_FILE_BYTES if limit is None else limit
        name = os.path.basename(self.path) or self.path
        super().__init__(f"File '{name}' is larger than the {_limit_text(self.limit)} limit.")


class NotARegularFile(ValueError):
    """A FIFO, device or other special file where a DXF or library JSON file is expected."""

    def __init__(self, path):
        self.path = os.fspath(path)
        name = os.path.basename(self.path) or self.path
        super().__init__(f"File '{name}' is not a regular file.")


_CHUNK_BYTES = 64 * 1024
# Opening a FIFO for reading waits for a writer unless it is non-blocking (POSIX only; Windows has no FIFOs here).
_OPEN_FLAGS = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)


def _read_chunks(stream, descriptor, limit):
    """Up to limit + 1 bytes of an open regular file, read in chunks."""
    chunks = []
    size = 0
    while size <= limit:
        chunk = stream.read(min(_CHUNK_BYTES, limit + 1 - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    return b"".join(chunks)


def read_bounded_bytes(path, limit=None):
    """The bytes of path, or FileTooLarge when it holds more than limit bytes (MAX_FILE_BYTES by default).

    Only a regular file is read (NotARegularFile otherwise): its kind is checked before it is opened, so a device is
    never opened, and again on the open descriptor, which is opened without waiting on a FIFO and then read in
    blocking mode and in chunks, so a small file never costs a buffer of the whole limit.
    """
    limit = MAX_FILE_BYTES if limit is None else limit
    info = os.stat(path)
    if not stat.S_ISREG(info.st_mode):
        raise NotARegularFile(path)
    if info.st_size > limit:
        raise FileTooLarge(path, limit)
    descriptor = os.open(path, _OPEN_FLAGS)
    with os.fdopen(descriptor, "rb", buffering=0) as stream:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise NotARegularFile(path)
        if fcntl is not None:
            fcntl.fcntl(descriptor, fcntl.F_SETFL, fcntl.fcntl(descriptor, fcntl.F_GETFL) & ~os.O_NONBLOCK)
        data = _read_chunks(stream, descriptor, limit)
    if len(data) > limit:
        raise FileTooLarge(path, limit)
    return data


def load_bounded_json(path, limit=None, encoding="utf-8"):
    """JSON decoded from path read with read_bounded_bytes; bad text and bad JSON raise as json.load would."""
    return json.loads(read_bounded_bytes(path, limit).decode(encoding))
