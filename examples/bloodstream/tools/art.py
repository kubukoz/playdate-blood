"""Draws what the Playdate's launcher shows: the icon, the card, and the splash. Run: tools/art.py"""
import math
import os
import struct
import zlib

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Source", "launcher")
BLACK, WHITE = 0, 16
FRAMES = 32  # in the selected card's loop
BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]

# Strokes on a grid 4 wide and 6 high, with cut corners.
LETTERS = {
    "B": [[(0, 0), (3, 0), (4, 1), (4, 2), (3, 3), (4, 4), (4, 5), (3, 6), (0, 6), (0, 0)], [(0, 3), (3, 3)]],
    "L": [[(0, 0), (0, 6), (4, 6)]],
    "O": [[(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0)]],
    "D": [[(0, 0), (3, 0), (4, 1), (4, 5), (3, 6), (0, 6), (0, 0)]],
    "S": [[(4, 0), (1, 0), (0, 1), (0, 2), (1, 3), (3, 3), (4, 4), (4, 5), (3, 6), (0, 6)]],
    "T": [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    "R": [[(0, 6), (0, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)], [(2, 3), (4, 6)]],
    "E": [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3, 3)]],
    "A": [[(0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)], [(0, 4), (4, 4)]],
    "M": [[(0, 6), (0, 0), (2, 3), (4, 0), (4, 6)]],
}


class Canvas:
    """Shades from 0 (black) to 16 (white), dithered like the game's."""

    def __init__(self, width, height, shade=BLACK):
        self.width, self.height = width, height
        self.rows = [[shade] * width for _ in range(height)]

    def fill(self, inside, shade, left, top, right, bottom):
        for y in range(max(0, int(top) - 1), min(self.height, int(bottom) + 2)):
            for x in range(max(0, int(left) - 1), min(self.width, int(right) + 2)):
                if inside(x + 0.5, y + 0.5):
                    self.rows[y][x] = shade

    def disc(self, cx, cy, r, shade):
        self.fill(lambda x, y: math.hypot(x - cx, y - cy) <= r, shade, cx - r, cy - r, cx + r, cy + r)

    def line(self, x1, y1, x2, y2, width, shade):
        dx, dy, half = x2 - x1, y2 - y1, width / 2

        def inside(x, y):
            t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
            return math.hypot(x - x1 - t * dx, y - y1 - t * dy) <= half

        self.fill(inside, shade, min(x1, x2) - half, min(y1, y2) - half, max(x1, x2) + half, max(y1, y2) + half)

    def save(self, name):
        path = os.path.join(OUT, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = b"".join(
            b"\0" + bytes(255 if shade > BAYER[y % 4 * 4 + x % 4] else 0 for x, shade in enumerate(row))
            for y, row in enumerate(self.rows)
        )
        chunks = [
            (b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 0, 0, 0, 0)),
            (b"IDAT", zlib.compress(data, 9)),
            (b"IEND", b""),
        ]
        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
            for kind, body in chunks:
                f.write(struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body)))


def vessel(c, x, y, size, flow, pulse):
    """The artery, bending away towards the top right."""
    for i in range(-2, 14):
        z = 0.55 * 1.32 ** (i - flow)
        far = max(0, 1 - 0.55 / z)
        r = size * (1 - 0.05 * pulse) / z
        cx, cy = x + far * size * 0.42, y - far * size * 0.2
        c.disc(cx, cy, r + 1.5, BLACK)
        c.disc(cx, cy, r, min(8, max(0, 8 - (i - flow) / 2 - (3 if i % 2 else 0))))
    c.disc(cx, cy, size * 0.06, BLACK)


def virus(c, x, y, r, turn=0.2):
    for width, shade in ((r * 0.3 + 4, BLACK), (r * 0.3, WHITE)):
        for i in range(8):
            a = i * math.tau / 8 + turn
            tx, ty = x + r * 1.6 * math.cos(a), y + r * 1.6 * math.sin(a)
            c.line(x, y, tx, ty, width, shade)
            c.disc(tx, ty, width * 0.85, shade)
        c.disc(x, y, r + (2 if shade == BLACK else 0), shade)
    c.disc(x, y, r * 0.72, BLACK)
    c.disc(x - r * 0.2, y - r * 0.2, r * 0.24, WHITE)


def cell(c, x, y, r, rim=3):
    """The player: a wobbly blob, a nucleus and a scowl."""
    for grow, shade in ((rim, BLACK), (0, WHITE)):
        edge = lambda a: r + grow + r * 0.09 * math.sin(a * 3 + 0.6)
        c.fill(
            lambda px, py: math.hypot(px - x, py - y) <= edge(math.atan2(py - y, px - x)),
            shade, x - r * 1.3 - grow, y - r * 1.3 - grow, x + r * 1.3 + grow, y + r * 1.3 + grow,
        )
    c.disc(x + r * 0.1, y + r * 0.35, r * 0.4, 9)
    for side in (-1, 1):
        c.disc(x + side * r * 0.36, y - r * 0.14, r * 0.15, BLACK)
        c.line(x + side * r * 0.6, y - r * 0.5, x + side * r * 0.16, y - r * 0.3, max(1.5, r * 0.11), BLACK)


def title(c, text, centre, top, wide, high, gap, stroke):
    """Slanted lettering: white with a black edge."""
    left = centre - (len(text) * (wide + gap) - gap) / 2
    for width, shade in ((stroke + 7, BLACK), (stroke, WHITE)):
        for n, letter in enumerate(text):
            for path in LETTERS[letter]:
                at = [(left + n * (wide + gap) + px * wide / 4 + (3 - py) * high * 0.03, top + py * high / 6) for px, py in path]
                for a, b in zip(at, at[1:]):
                    c.line(*a, *b, width, shade)


def heartbeat(c, y, beat_at, size, width=2):
    """A trace on a monitor, right across the picture."""
    points = [(0, 0), (-30, 0), (-22, -5), (-14, 0), (-8, 0), (-3, 6), (3, -26), (9, 14), (14, 0), (24, 0), (31, -6), (39, 0)]
    path = [(-9, y)] + [(beat_at + px * size, y + py * size) for px, py in points[1:]] + [(c.width + 9, y)]
    for grow, shade in ((5, BLACK), (0, WHITE)):
        for a, b in zip(path, path[1:]):
            c.line(*a, *b, width + grow, shade)


def card(flow, pulse):
    c = Canvas(350, 155, 7)
    vessel(c, 175, 60, 112, flow, pulse)
    virus(c, 292, 40, 13, 0.2 + flow * math.tau / 16)
    virus(c, 238, 30, 6, 0.5 + flow * math.tau / 16)
    cell(c, 82, 52, 30 + 3 * pulse)
    title(c, "BLOODSTREAM", 175, 106, 23, 34, 7, 5)
    return c


def splash():
    c = Canvas(400, 240, 7)
    vessel(c, 200, 88, 165, 0, 0)
    virus(c, 338, 52, 18)
    virus(c, 268, 44, 8, 0.5)
    cell(c, 100, 78, 42)
    title(c, "BLOODSTREAM", 200, 148, 26, 42, 8, 6)
    heartbeat(c, 220, 318, 0.6)
    return c


def icon(pulse):
    c = Canvas(32, 32, WHITE)
    c.disc(16, 16, 16, BLACK)
    cell(c, 16, 16, 11 + pulse, 2)
    return c


if __name__ == "__main__":
    card(0, 0).save("card.png")
    icon(0).save("icon.png")
    splash().save("launchImage.png")
    # A step of the vessel's two alternating shades is half a loop, so two steps make it seamless.
    # There's a heartbeat in each: a quick swell, then a slower fall.
    for i in range(FRAMES):
        beat = i * 2 / FRAMES % 1
        pulse = max(1 - beat / 0.7, (beat - 0.8) / 0.2, 0)
        card(i * 2 / FRAMES, pulse).save("card-highlighted/%d.png" % (i + 1))
    for i in range(2):
        icon(1.5 * (1 - i)).save("icon-highlighted/%d.png" % (i + 1))
    # Shown at 20 frames a second.
    for folder, frames in (("card", ", ".join(str(i + 1) for i in range(FRAMES))), ("icon", "1x4, 2x12")):
        with open(os.path.join(OUT, folder + "-highlighted", "animation.txt"), "w") as f:
            f.write("frames = %s\n" % frames)
