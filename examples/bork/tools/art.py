"""Draws what the Playdate's launcher shows: the icon, the card, and the splash. Run: python3 tools/art.py"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "bloodstream", "tools"))
sys.dont_write_bytecode = True
import art  # noqa: E402  Bloodstream's canvas and letters.

art.OUT = os.path.join(HERE, "..", "Source", "launcher")
BLACK, WHITE = 0, 16
FUR, GRAY = 10, 11
FRAMES = 48  # in the selected card's loop, in which three dishes go by
SPACING = 58
LETTERS = {
    **art.LETTERS,
    "C": [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5)]],
    "N": [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    "V": [[(0, 0), (2, 6), (4, 0)]],
    "Y": [[(0, 0), (2, 3), (4, 0)], [(2, 3), (2, 6)]],
    "K": [[(0, 0), (0, 6)], [(4, 0), (0, 3), (4, 6)]],
}

# Right sides of shapes that mirror themselves, as in src/draw.blood.
HEAD = [(0, -38), (14, -38), (23, -42), (34, -64), (41, -58), (45, -30), (50, -10), (59, 10), (56, 25), (44, 36), (24, 44), (10, 47), (0, 47)]
MASK = [(0, 1), (9, 3), (17, 11), (32, 7), (46, 12), (47, 25), (38, 33), (22, 41), (0, 43)]
BODY = [(0, -20), (30, -8), (50, 14), (58, 50), (0, 56)]
CHEST = [(0, -10), (22, 0), (30, 20), (28, 50), (0, 54)]
TAIL = [(0, 0), (14, -1), (26, -9), (31, -22), (26, -34), (14, -36), (7, -27), (13, -19)]
NOSE = [(0, 9), (6, 9), (8, 13), (4, 17), (0, 19)]
MOUTH = [(0, 20), (10, 21), (9, 32), (0, 38)]
TONGUE = [(0, 29), (5, 30), (4, 35), (0, 37)]
ONIGIRI = [(0, -15), (6, -12), (15, 5), (12, 12), (0, 13)]
BONE = [(0, -4), (8, -4), (10, -9), (15, -10), (18, -5), (15, 0), (18, 5), (15, 10), (10, 9), (8, 4), (0, 4)]
RIND = [(0, -9), (10, -9), (18, -9), (14, 4), (7, 10), (0, 12)]
FLESH = [(0, -8), (8, -8), (13, -8), (10, 1), (5, 6), (0, 7)]


class Pose:
    """Draws around a point, at a size."""

    def __init__(self, canvas, x, y, size):
        self.c, self.x, self.y, self.size = canvas, x, y, size

    def moved(self, x, y):
        return Pose(self.c, self.x + x * self.size, self.y + y * self.size, self.size)

    def at(self, x, y):
        return self.x + x * self.size, self.y + y * self.size

    def disc(self, x, y, r, shade):
        self.c.disc(*self.at(x, y), r * self.size, shade)

    def line(self, x1, y1, x2, y2, width, shade=BLACK):
        self.c.line(*self.at(x1, y1), *self.at(x2, y2), max(width * self.size, 1.5), shade)

    def blob(self, points, shade, edge=0):
        """Catmull and Rom's spline, filled and maybe edged."""
        out, n = [], len(points)
        for i in range(n):
            a, b, c, d = (points[(i + k) % n] for k in (-1, 0, 1, 2))
            for t in (0, 0.25, 0.5, 0.75):
                w = (((2 - t) * t - 1) * t / 2, ((3 * t - 5) * t * t + 2) / 2, ((4 - 3 * t) * t + 1) * t / 2, (t - 1) * t * t / 2)
                out.append(self.at(*(sum(p[k] * v for p, v in zip((a, b, c, d), w)) for k in (0, 1))))
        sides = list(zip(out, out[1:] + out[:1]))

        def inside(x, y):
            return sum((y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1 for (x1, y1), (x2, y2) in sides) % 2

        xs, ys = [p[0] for p in out], [p[1] for p in out]
        self.c.fill(inside, shade, min(xs), min(ys), max(xs), max(ys))
        if edge:
            for a, b in sides:
                self.c.line(*a, *b, edge, BLACK)

    def twin(self, half, shade, edge=0):
        self.blob(half + [(-x, y) for x, y in half[-2:0:-1]], shade, edge)


def food(p, kind):
    if kind == 0:
        p.twin(ONIGIRI, WHITE, 2)
        for x in range(-5, 6):
            p.line(x, 3, x, 12, 2)
    elif kind == 1:
        p.twin(BONE, WHITE, 2)
    else:
        p.twin(RIND, WHITE, 2)
        p.twin(FLESH, 5)
        for x, y in ((-6, -4), (6, -4), (0, 1)):
            p.disc(x, y, 1.5, WHITE)


def shiba(c, x, y, size, look, wag=0, blink=False):
    """Everything above the counter; the point is the middle of the head."""
    p = Pose(c, x, y, size)
    tail = p.moved(47, 42)
    for edge in (2.5, 0):
        for i in range(29):
            (x1, y1), (x2, y2) = TAIL[i // 4], TAIL[min(i // 4 + 1, 7)]
            part, along = i % 4 / 4, i / 28
            shade = BLACK if edge else WHITE if i > 23 else FUR
            tail.disc(x1 + (x2 - x1) * part + wag * along, y1 + (y2 - y1) * part, 9 - 3 * along + edge, shade)
    body = p.moved(0, 40)
    body.twin(BODY, FUR, 3)
    body.twin(CHEST, WHITE)
    p.twin(HEAD, FUR, 3.5)
    for s in (-1, 1):
        p.blob([(s * 33, -56), (s * 39, -36), (s * 27, -40)], WHITE, 1.5)
    face = p.moved(look * 5, 0)
    face.twin(MASK, WHITE)
    for s in (-1, 1):
        face.disc(s * 15, -17, 5, WHITE)
        if blink:
            face.line(s * 20 - 6, -1, s * 20 + 6, -1, 2.5)
        else:
            face.disc(s * 20, -2, 6.5, BLACK)
            face.disc(s * 20 + look * 2.5 - 1, -4, 2.2, WHITE)
    muzzle = face.moved(look * 3, 0)
    muzzle.twin(MOUTH, BLACK)
    muzzle.twin(TONGUE, 12)
    muzzle.twin(NOSE, BLACK)
    muzzle.disc(-3, 12, 1.3, WHITE)


def belt(c, top, middle, shift, size=1.0):
    """The counter and the belt. `shift` is how many dishes have gone by, to the left."""
    p = Pose(c, middle, top, size)
    wide = c.width / size
    for side in (-1, 1):
        q = p.moved(side * 22, -3)
        q.disc(0, 0, 12, BLACK)
        q.disc(0, 0, 9.5, WHITE)
        for x in (-3, 3):
            q.line(x, -4, x, 2, 1.2)
    for y1, y2, shade in ((0, 9, WHITE), (9, 50, 4), (50, 99, WHITE)):
        a, b = p.at(0, y1)[1], p.at(0, y2)[1]
        c.fill(lambda x, y: a <= y < b, shade, 0, a, c.width, b)
        c.line(-9, a, c.width + 9, a, 3 * size, BLACK)
    count = int(wide / SPACING) + 5
    for i in range(-count * 2, count * 2):
        x = (i + 0.5 - shift * 2 % 1) * SPACING / 2
        p.line(x + 3, 11, x - 3, 49, 2)
    for i in range(-count, count):
        x = (i - shift % 1) * SPACING
        q = p.moved(x, 33)
        for rx, ry, dy, shade in ((25, 10, 3, BLACK), (22.5, 7, 2, WHITE)):
            cx, cy = q.at(0, dy)
            c.fill(
                lambda a, b: ((a - cx) / rx / size) ** 2 + ((b - cy) / ry / size) ** 2 <= 1,
                shade, cx - rx * size, cy - ry * size, cx + rx * size, cy + ry * size,
            )
        food(q.moved(0, -8), (i + math.floor(shift)) % 3)


def title(c, text, centre, top, wide, high, gap, stroke):
    """Round letters that don't stand quite in line: white with a black edge."""
    left = centre - (len(text) * (wide + gap) - gap) / 2
    for width, shade in ((stroke + 7, BLACK), (stroke, WHITE)):
        for n, letter in enumerate(text):
            up = -3 if n % 2 else 2
            for path in LETTERS[letter]:
                at = [(left + n * (wide + gap) + px * wide / 4, top + up + py * high / 6) for px, py in path]
                for a, b in zip(at, at[1:]):
                    c.line(*a, *b, width, shade)


def card(t):
    """`t` goes from 0 to 1 in a loop."""
    c = art.Canvas(350, 155, 13)
    # The eyes follow the rice ball, then find the next.
    away = (1.5 - t * 3) / 1.5
    shiba(c, 82, 68, 0.95, away, 5 * math.sin(t * 4 * math.tau), 0.94 <= t)
    belt(c, 109, 82, t * 3 - 1.5)
    title(c, "CONVEYOR", 243, 18, 17, 30, 8, 5)
    title(c, "BORK", 243, 64, 23, 32, 11, 6)
    return c


def splash():
    c = art.Canvas(400, 240, 13)
    shiba(c, 92, 109, 1.3, 0.8)
    belt(c, 166, 92, 0, 1.3)
    title(c, "CONVEYOR", 293, 34, 17, 34, 8, 5)
    title(c, "BORK", 293, 88, 26, 38, 13, 7)
    return c


def icon(happy):
    c = art.Canvas(32, 32, WHITE)
    p = Pose(c, 16, 17.5, 0.26)
    p.twin(HEAD, 13, 2)
    p.twin(MASK, WHITE)
    for s in (-1, 1):
        p.disc(s * 21, -4, 13, WHITE)
        if happy:
            p.line(s * 21 - 8, 0, s * 21, -8, 5)
            p.line(s * 21, -8, s * 21 + 8, 0, 5)
        else:
            p.disc(s * 21, -3, 8, BLACK)
    p.disc(0, 13, 7, BLACK)
    if happy:
        p.disc(0, 28, 8, BLACK)
    return c


if __name__ == "__main__":
    # The card at rest shows a moment with a dish in front of the shiba.
    card(0.5).save("card.png")
    icon(False).save("icon.png")
    splash().save("launchImage.png")
    for i in range(FRAMES):
        card(i / FRAMES).save("card-highlighted/%d.png" % (i + 1))
    for i in range(2):
        icon(i == 0).save("icon-highlighted/%d.png" % (i + 1))
    # Shown at 20 frames a second.
    for folder, frames in (("card", ", ".join(str(i + 1) for i in range(FRAMES))), ("icon", "1x8, 2x12")):
        with open(os.path.join(art.OUT, folder + "-highlighted", "animation.txt"), "w") as f:
            f.write("frames = %s\n" % frames)
