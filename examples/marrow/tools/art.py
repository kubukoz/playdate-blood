"""Draws the tiles, the cast and what the Playdate's launcher shows. Run: python3 tools/art.py"""
import math
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "bloodstream", "tools"))
sys.dont_write_bytecode = True
import art  # noqa: E402  Bloodstream's canvas and letters.

SOURCE = os.path.join(HERE, "..", "Source")
art.OUT = os.path.join(SOURCE, "launcher")
SIZE = 16
CLEAR, BLACK, WHITE = None, 0, 1
FRAMES = 24  # in the selected card's loop
LETTERS = {
    **art.LETTERS,
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "W": [[(0, 0), (1, 6), (2, 3), (3, 6), (4, 0)]],
}

# Left halves; the right ones mirror them. `o` is white, `#` black, and a black edge goes around.
CAST = {
    "hero": """
........
.....ooo
...ooooo
..oooooo
..oooooo
.ooooooo
.ooo#ooo
.ooo#ooo
.ooo#ooo
.ooooooo
.oooo#oo
..oooo##
..oooooo
...ooooo
.....ooo
........""",
    "hero, hurt": """
........
.....ooo
...ooooo
..oooooo
..oooooo
.ooooooo
.oo#o#oo
.ooo#ooo
.oo#o#oo
.ooooooo
.ooooo##
..ooo#oo
..oooooo
...ooooo
.....ooo
........""",
    "bacterium, asleep": """
........
..o..o..
..o..o..
.ooooooo
oo######
o#######
o#######
o##ooo##
o#######
o#######
oo######
.ooooooo
..o..o..
..o..o..
........
........""",
    "bacterium": """
........
..o..o..
..o..o..
.ooooooo
oo######
o##o####
o##oo###
o##ooo##
o#######
o###o#oo
oo######
.ooooooo
..o..o..
..o..o..
........
........""",
    "virus, asleep": """
.......o
......oo
.oo....o
.ooo.ooo
..ooo###
...o####
..o#####
ooo#oo##
.oo#####
..o#####
...o####
..ooo###
.ooo.ooo
.oo....o
......oo
.......o""",
    "virus": """
.......o
......oo
.oo....o
.ooo.ooo
..ooo###
...o####
..o#oo##
ooo#oo##
.oo#####
..o###oo
...o####
..ooo###
.ooo.ooo
.oo....o
......oo
.......o""",
    "osteoclast, asleep": """
...ooooo
..oo####
.oo#####
oo######
o#######
o##ooo##
o#######
o#######
o#######
o#######
o#######
o#######
oo######
.ooooooo
..oo.oo.
........""",
    "osteoclast": """
...ooooo
..oo####
.oo#####
oo######
o##ooo##
o##ooo##
o#######
o#######
o#######
o#oooooo
o##o#o#o
o#######
oo######
.ooooooo
..oo.oo.
........""",
    "osteoclast, ready": """
...ooooo
..oo####
.oo##o##
oo##oo##
o##ooo##
o##ooo##
o#######
o#oooooo
o#o#o#o#
o#######
o#######
o##o#o#o
o#oooooo
.ooooooo
..oo.oo.
........""",
    "red cell": """
........
........
........
.....ooo
...ooooo
..oooooo
..oooo##
..ooo###
..ooo###
..oooo##
..oooooo
...ooooo
.....ooo
........
........
........""",
    "red cell, gone": """
........
........
........
.....o.o
...o....
........
..o.....
........
........
..o.....
........
...o....
.....o.o
........
........
........""",
    "marrow": """
........
.......o
.......o
......oo
......oo
.....ooo
....oooo
...ooooo
...ooooo
...o#ooo
...o##oo
....oo##
.....ooo
........
........
........""",
    "puff": """
.......o
..o....o
...o...o
....o...
........
........
........
ooo.....
ooo.....
........
........
....o...
...o...o
..o....o
.......o
........""",
}


def picture(half):
    rows = [r + r[::-1] for r in half.split()]
    assert len(rows) == SIZE and all(len(r) == SIZE for r in rows), half
    out = [[{".": CLEAR, "#": BLACK, "o": WHITE}[p] for p in r] for r in rows]
    for y in range(SIZE):
        for x in range(SIZE):
            around = [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
            if rows[y][x] == "." and any(0 <= a < SIZE and 0 <= b < SIZE and rows[b][a] == "o" for a, b in around):
                out[y][x] = BLACK
    return out


def bone(sides):
    """A cell of bone. `sides` says where it's open: 1 above, 2 on the right, 4 below, 8 on the left."""
    up, right, down, left = (sides >> i & 1 for i in range(4))
    out = []
    for y in range(SIZE):
        row = []
        for x in range(SIZE):
            # Distance to each open side; corners between two of them are round.
            gaps = [d for d, is_open in ((y, up), (SIZE - 1 - x, right), (SIZE - 1 - y, down), (x, left)) if is_open]
            depth = min(gaps, default=SIZE)
            for a, da in ((up, y), (down, SIZE - 1 - y)):
                for b, db in ((left, x), (right, SIZE - 1 - x)):
                    if a and b and da < 6 and db < 6:
                        depth = min(depth, 6 - math.hypot(6 - da, 6 - db))
            if depth < 1:
                row.append(BLACK)
            elif depth < 3:
                row.append(WHITE)
            else:
                # A light grain that meets itself from cell to cell.
                row.append(BLACK if (x + 2 * y) % 8 == 0 and y % 2 == 0 else WHITE)
        out.append(row)
    return out


def hollow(dots):
    out = [[BLACK] * SIZE for _ in range(SIZE)]
    for x, y in dots:
        out[y][x] = WHITE
    return out


def way_out():
    """A vessel that leads down."""
    out = [[BLACK] * SIZE for _ in range(SIZE)]
    for y in range(SIZE):
        for x in range(SIZE):
            r = math.hypot(x - 7.5, y - 7.5)
            if 6 <= r < 7.8 or 3.2 <= r < 4.4 or r < 1:
                out[y][x] = WHITE
    return out


def save_table(name, pictures):
    """An image table for the SDK: pictures side by side, their size in the file's name."""
    path = os.path.join(SOURCE, "images", "%s-table-%d-%d.png" % (name, SIZE, SIZE))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = b"".join(
        b"\0" + b"".join(bytes((255 * (p[y][x] or 0), 0 if p[y][x] is CLEAR else 255)) for p in pictures for x in range(SIZE))
        for y in range(SIZE)
    )
    chunks = [
        (b"IHDR", struct.pack(">IIBBBBB", SIZE * len(pictures), SIZE, 8, 4, 0, 0, 0)),
        (b"IDAT", zlib.compress(data, 9)),
        (b"IEND", b""),
    ]
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        for kind, body in chunks:
            f.write(struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body)))


def stamp(c, pic, left, top, scale):
    """Puts a picture on a canvas, with big square pixels."""
    for y, row in enumerate(pic):
        for x, p in enumerate(row):
            if p is not CLEAR:
                a, b = left + x * scale, top + y * scale
                c.fill(lambda px, py: a <= px < a + scale and b <= py < b + scale, p * 16, a, b, a + scale, b + scale)


def title(c, text, centre, top, wide, high, gap, stroke):
    """White letters with a black edge."""
    left = centre - (len(text) * (wide + gap) - gap) / 2
    for width, shade in ((stroke + 7, 0), (stroke, 16)):
        for n, letter in enumerate(text):
            for path in LETTERS[letter]:
                at = [(left + n * (wide + gap) + px * wide / 4, top + py * high / 6) for px, py in path]
                for a, b in zip(at, at[1:]):
                    c.line(*a, *b, width, shade)


def scene(c, top, scale, t):
    """A strip of bone along the bottom; `t` goes from 0 to 1 in a loop."""
    cast = {name: picture(half) for name, half in CAST.items()}
    size = SIZE * scale
    columns = c.width // size + 1
    rows = (c.height - top) // size + 1
    solid = lambda x, y: y != 1
    for y in range(rows):
        for x in range(columns):
            sides = sum(1 << i for i, (dx, dy) in enumerate(((0, -1), (1, 0), (0, 1), (-1, 0))) if not solid(x + dx, y + dy))
            stamp(c, bone(sides) if solid(x, y) else hollow([(3, 4), (11, 10)] if x % 2 else [(8, 13)]), x * size, top + y * size, scale)
    # Everyone hops one cell to the right, and the turn is taken back again.
    hop = max(0, min(1, 4 * abs(t - 0.5) - 0.5))
    lift = -6 * math.sin(hop * math.pi)
    y = top + size
    stamp(c, cast["marrow"], 4.5 * size, y, scale)
    stamp(c, cast["hero"], (2 + hop) * size, y + lift, scale)
    stamp(c, cast["osteoclast, ready" if hop < 0.5 else "osteoclast"], (0.4 + hop * 0.6) * size, y, scale)
    stamp(c, cast["virus"], (columns - 2) * size - 8, y, scale)


def card(t):
    c = art.Canvas(350, 155, 0)
    scene(c, 48, 3, t)
    title(c, "BONE", 90, 11, 18, 27, 9, 5)
    title(c, "MARROW", 235, 11, 18, 27, 9, 5)
    return c


def splash():
    c = art.Canvas(400, 240, 0)
    scene(c, 128, 3, 0.5)
    title(c, "BONE", 200, 16, 32, 38, 15, 8)
    title(c, "MARROW", 200, 76, 32, 38, 15, 8)
    return c


def icon(hurt):
    c = art.Canvas(32, 32, 0)
    stamp(c, picture(CAST["hero, hurt" if hurt else "hero"]), 0, 0, 2)
    return c


if __name__ == "__main__":
    # src/draw.blood knows these by their places.
    save_table("cast", [picture(half) for half in CAST.values()])
    floors = [hollow(d) for d in ([], [(4, 5), (12, 11)], [(9, 3), (3, 12), (4, 12)], [(12, 6)])]
    save_table("tiles", [bone(sides) for sides in range(16)] + floors + [way_out()])
    card(0.5).save("card.png")
    icon(False).save("icon.png")
    splash().save("launchImage.png")
    for i in range(FRAMES):
        card(i / FRAMES).save("card-highlighted/%d.png" % (i + 1))
    for i in range(2):
        icon(i == 1).save("icon-highlighted/%d.png" % (i + 1))
    for folder, frames in (("card", ", ".join(str(i + 1) for i in range(FRAMES))), ("icon", "1x16, 2x4")):
        with open(os.path.join(art.OUT, folder + "-highlighted", "animation.txt"), "w") as f:
            f.write("frames = %s\n" % frames)
