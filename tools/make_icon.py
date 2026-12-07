"""Generate assets/profilelauncher.ico: a blue rounded square with three stacked windows.

Run once with ``python tools/make_icon.py``; the .ico is kept in the repo.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

SIZES = (16, 20, 24, 32, 40, 48, 64, 256)
BG = (61, 139, 253)
FG = (255, 255, 255)
FG_DIM = (205, 225, 255)


def _in_round_rect(x, y, x0, y0, x1, y1, r) -> bool:
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def render(size: int) -> list[list[tuple[int, int, int, int]]]:
    ss = 4 if size <= 64 else 2
    bars = [  # (x0, x1, y0, y1, colour): three offset "windows", back to front
        (0.40, 0.80, 0.20, 0.52, (140, 184, 255)),
        (0.30, 0.70, 0.34, 0.66, (196, 220, 255)),
        (0.20, 0.60, 0.48, 0.80, FG),
    ]
    rows = []
    for py in range(size):
        row = []
        for px in range(size):
            acc = [0.0, 0.0, 0.0, 0.0]
            for sy in range(ss):
                for sx in range(ss):
                    u = (px + (sx + 0.5) / ss) / size
                    v = (py + (sy + 0.5) / ss) / size
                    colour, alpha = None, 0.0
                    if _in_round_rect(u, v, 0.02, 0.02, 0.98, 0.98, 0.22):
                        colour, alpha = BG, 1.0
                        for x0, x1, y0, y1, c in bars:
                            if _in_round_rect(u, v, x0, y0, x1, y1, 0.05):
                                colour = c
                    if colour:
                        for i in range(3):
                            acc[i] += colour[i] * alpha
                        acc[3] += alpha
            n = ss * ss
            a = acc[3] / n
            if a > 0:
                row.append(tuple(int(acc[i] / acc[3]) for i in range(3)) + (int(a * 255),))
            else:
                row.append((0, 0, 0, 0))
        rows.append(row)
    return rows


def bmp_entry(size: int, rows) -> bytes:
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = b"".join(bytes((b, g, r, a)) for row in reversed(rows) for (r, g, b, a) in row)
    mask_row = ((size + 31) // 32) * 4
    return header + pixels + b"\0" * mask_row * size


def png_entry(size: int, rows) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\0" + b"".join(bytes(p) for p in row) for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main() -> None:
    images = [(s, png_entry(s, render(s)) if s == 256 else bmp_entry(s, render(s))) for s in SIZES]
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for size, data in images:
        out += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    out += b"".join(data for _, data in images)
    target = Path(__file__).resolve().parent.parent / "assets" / "profilelauncher.ico"
    target.write_bytes(out)
    print(f"wrote {target} ({len(out)} bytes)")


if __name__ == "__main__":
    main()
