"""
Shared helpers for tests: temporary directories and a minimal PNG reader.
"""

import struct
import tempfile
import unittest
import zlib
from collections.abc import Iterator
from os import makedirs, path

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class TempDirTestCase(unittest.TestCase):
    """A test case with a fresh temporary directory (self.tmp) per test."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def p(self, *parts: str) -> str:
        """Path within the temporary directory."""
        return path.join(self.tmp, *parts)

    def write(self, rel: str, content: str | bytes = "") -> str:
        """Writes a file within the temporary directory, returning its path."""
        fname = self.p(rel)
        makedirs(path.dirname(fname), exist_ok=True)
        data = content.encode("utf-8") if isinstance(content, str) else content
        with open(fname, "wb") as f:
            f.write(data)
        return fname

    def read(self, rel: str) -> str:
        """Reads a (UTF-8) file within the temporary directory."""
        with open(self.p(rel), "r", encoding="utf-8") as f:
            return f.read()

    def read_bytes(self, rel: str) -> bytes:
        """Reads a file within the temporary directory as bytes."""
        with open(self.p(rel), "rb") as f:
            return f.read()


def _chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if not data.startswith(_PNG_SIGNATURE):
        raise ValueError("not a PNG")

    chunks = []
    pos = len(_PNG_SIGNATURE)
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        chunks.append((kind, data[pos + 8 : pos + 8 + length]))
        pos += 12 + length

    return chunks


def png_size(data: bytes) -> tuple[int, int]:
    """(width, height) of a PNG."""
    kind, ihdr = _chunks(data)[0]
    assert kind == b"IHDR"
    width, height = struct.unpack(">II", ihdr[:8])
    return width, height


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _rows(data: bytes) -> Iterator[bytearray]:
    """Unfiltered rows of an 8-bit RGBA, non-interlaced PNG (as resvg makes)."""

    chunks = _chunks(data)
    ihdr = chunks[0][1]
    # bit depth, color type, interlace
    assert (ihdr[8], ihdr[9], ihdr[12]) == (8, 6, 0), "only 8-bit RGBA supported"
    (width,) = struct.unpack(">I", ihdr[:4])

    raw = zlib.decompress(b"".join(c for k, c in chunks if k == b"IDAT"))
    stride = width * 4
    prev = bytearray(stride)

    for start in range(0, len(raw), stride + 1):
        ftype = raw[start]
        line = bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride):
            a = line[i - 4] if i >= 4 else 0
            c = prev[i - 4] if i >= 4 else 0
            pred = (0, a, prev[i], (a + prev[i]) // 2, _paeth(a, prev[i], c))[ftype]
            line[i] = (line[i] + pred) & 0xFF
        yield line
        prev = line


def png_pixel(data: bytes, x: int, y: int) -> tuple[int, int, int, int]:
    """RGBA of one pixel of an 8-bit RGBA, non-interlaced PNG (as resvg makes)."""

    for row, line in enumerate(_rows(data)):
        if row == y:
            r, g, b, a = line[x * 4 : x * 4 + 4]
            return r, g, b, a

    raise IndexError("pixel out of range")
