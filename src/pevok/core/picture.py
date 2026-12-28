"""Decides whether bytes someone sent are a small picture.

Only PNG. The page turns any other picture into one, and unlike SVG it cannot carry a script.
"""

import struct

LARGEST = 400_000
WIDEST = 1024
START = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"


class NotAPicture(Exception):
    pass


def check_png(data: bytes) -> None:
    if len(data) > LARGEST or not data.startswith(START) or len(data) < len(START) + 8:
        raise NotAPicture
    width, height = struct.unpack_from(">II", data, len(START))
    if not (0 < width <= WIDEST and 0 < height <= WIDEST and b"IEND" in data[-12:]):
        raise NotAPicture
