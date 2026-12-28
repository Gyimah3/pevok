import struct
import zlib


def png(width: int, height: int, red: int = 200) -> bytes:
    """A real picture of one colour."""

    def part(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    size = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    rows = (b"\0" + bytes([red, 60, 90]) * width) * height
    start = b"\x89PNG\r\n\x1a\n"
    return start + part(b"IHDR", size) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")
