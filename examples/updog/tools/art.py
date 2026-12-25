"""Draws what the Playdate's launcher shows: the icon, the card, and the splash. Run: python3 tools/art.py"""
import importlib.util
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
# Conveyor Bork's curves, on Bloodstream's canvas.
spec = importlib.util.spec_from_file_location("bork_art", os.path.join(HERE, "..", "..", "bork", "tools", "art.py"))
bork = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bork)
art = bork.art

art.OUT = os.path.join(HERE, "..", "Source", "launcher")
BLACK, WHITE = 0, 16
FUR, FAR = 12, 6
FRAMES = 36  # in the selected card's loop, in which the shiba turns over once
STOREY = 62

# As in src/draw.blood: x and y in turn, for a shiba that faces right.
LETTERS = [
    [0, 0, 0, 5, 1, 6, 3, 6, 4, 5, 4, 0],
    [0, 6, 0, 0, 3, 0, 4, 1, 4, 2, 3, 3, 0, 3],
    [0, 0, 3, 0, 4, 1, 4, 5, 3, 6, 0, 6, 0, 0],
    [1, 0, 3, 0, 4, 1, 4, 5, 3, 6, 1, 6, 0, 5, 0, 1, 1, 0],
    [4, 1, 3, 0, 1, 0, 0, 1, 0, 5, 1, 6, 3, 6, 4, 5, 4, 3, 2, 3],
]
TAIL = [-13, -5, -18, -10, -17.5, -17, -12, -21, -6.5, -18, -7.5, -13]
BODY = [-14, -6, -6, -9, 4, -10, 12, -11, 16, -3, 13, 6, 4, 7, -6, 5, -14, 5]
CHEST = [14.5, -4, 12.5, 5, 2, 6, 8, 0]
HEAD = [4, -15, 7, -23, 14, -25, 20, -21, 22, -16.5, 27.5, -14, 27.5, -9, 21, -5.5, 11, -4, 4.5, -8]
CHEEK = [21, -14, 26.5, -12.5, 26.5, -10, 20, -6.5, 11, -5, 10, -10, 15, -11]
FAR_EAR = [12.5, -24, 17, -31, 19.5, -21]
EAR = [5.5, -20, 8, -31, 14, -23.5]


def pairs(numbers):
    return list(zip(numbers[::2], numbers[1::2]))


class Pose(bork.Pose):
    """Tilted, in turns."""

    def __init__(self, canvas, x, y, size, tilt=0):
        super().__init__(canvas, x, y, size)
        self.cos, self.sin = math.cos(tilt * math.tau), math.sin(tilt * math.tau)

    def at(self, x, y):
        return self.x + self.size * (x * self.cos - y * self.sin), self.y + self.size * (x * self.sin + y * self.cos)


def shiba(c, x, y, size, tilt, wag=0.0, blink=False):
    """In the air, on the way up. The point is the middle of it."""
    p = Pose(c, x, y, size, tilt)
    edge = max(2, 1.6 * size)
    rim = edge / size
    for aside, shade in ((3, FAR), (0, FUR)):
        for hip, paw_x, paw_y in ((-9, -17, 13), (9, 16, 10)):
            hip, paw_x = hip + aside, paw_x + aside
            p.line(hip, 2, paw_x, paw_y - 3, 4.2 + 2 * rim)
            p.disc(paw_x + 1, paw_y - 3, 2.6 + rim, BLACK)
            p.line(hip, 2, paw_x, paw_y - 3, 4.2, shade)
            p.disc(paw_x + 1, paw_y - 3, 2.6, WHITE)
    tail = pairs(TAIL)
    for grow in (rim, 0):
        for i in range(41):
            (x1, y1), (x2, y2) = tail[i // 8], tail[min(i // 8 + 1, 5)]
            part, along = i % 8 / 8, i / 40
            shade = BLACK if grow else WHITE if i > 30 else FUR
            p.disc(x1 + (x2 - x1) * part + wag * along, y1 + (y2 - y1) * part, 4.4 - along + grow, shade)
    p.disc(-12 + wag * 0.6, -14.5, 1.2, BLACK)
    p.blob(pairs(BODY), FUR, edge)
    p.blob(pairs(CHEST), WHITE)
    p.blob(pairs(FAR_EAR), FAR, edge)
    p.blob(pairs(HEAD), FUR, edge)
    p.blob(pairs(CHEEK), WHITE)
    p.blob(pairs(EAR), FUR, edge)
    p.disc(27.5, -13.5, 2.4, BLACK)
    p.disc(17, -20, 1.5, WHITE)
    if blink:
        p.line(15.5, -16, 20, -16, 1.2)
    else:
        p.disc(18, -16.5, 2, BLACK)
        p.disc(18.6, -17.2, 0.7, WHITE)
    p.line(20, -9, 25.5, -9, 1.2)


def star(c, x, y, r):
    points = [(x + (r if i % 2 == 0 else r * 0.38) * math.sin(i * math.tau / 8), y - (r if i % 2 == 0 else r * 0.38) * math.cos(i * math.tau / 8)) for i in range(8)]
    sides = list(zip(points, points[1:] + points[:1]))
    for a, b in sides:
        c.line(*a, *b, 4, BLACK)
    for a, b in sides:
        c.line(*a, *b, 1, WHITE)
        c.line(x, y, *a, r * 0.4, WHITE)


def tower(c, rise, wall):
    """Bricks at the back at half the speed, and the walls."""
    top = c.height
    for row in range(-2, top // 20 + 3):
        for column in range(-1, c.width // 50 + 2):
            if (row % 2 * 4 + column * 5) % 7 < 3:
                x, y = column * 50 - row % 2 * 25, row * 20 + rise / 2 % 40
                c.fill(lambda a, b: x + 1 <= a <= x + 49 and y + 1 <= b <= y + 19, 14, x, y, x + 50, y + 20)
    for left, right in ((0, wall), (c.width - wall, c.width)):
        c.fill(lambda a, b: left <= a <= right, BLACK, left, 0, right, top)
        for row in range(-2, top // 12 + 2):
            y = row * 12 + rise % 24
            middle = (left + right) / 2
            c.fill(
                lambda a, b: left + 1 < a < right - 1 and y + 1 <= b < y + 11 and (row % 2 or abs(a - middle) > 1),
                12, left, y, right, y + 12,
            )


def floor(c, x, y, width):
    c.line(x + 5, y + 6, x + width - 5, y + 6, 13, BLACK)
    c.line(x + 5, y + 5, x + width - 5, y + 5, 7, WHITE)
    for i in range(24, width - 6, 24):
        c.line(x + i, y + 2, x + i, y + 9, 2, BLACK)


def title(c, left, top, wide, high, stroke, gap):
    for width, shade in ((stroke + 7, BLACK), (stroke, WHITE)):
        for n, letter in enumerate(LETTERS):
            up = -3 if n % 2 else 2
            at = [(left + n * (4 * wide + gap) + x * wide, top + up + y * high) for x, y in pairs(letter)]
            for a, b in zip(at, at[1:]):
                c.line(*a, *b, width, shade)


def card(t):
    """`t` goes from 0 to 1 in a loop."""
    c = art.Canvas(350, 155, WHITE)
    # Four storeys go by, which both the bricks and the floors repeat after.
    rise = t * STOREY * 4
    # The bricks need whole rows to repeat, so they go by a little slower.
    tower(c, t * 240, 16)
    places = [40, 190, 90, 230]
    for i in range(-5, 5):
        y = i * STOREY + rise + 14
        if -20 < y < 170:
            floor(c, places[i % 4], y, 96)
    for i in range(1, 4):
        star(c, 84 - i * 11, 88 + i * 17 + 3 * math.sin((t * 2 + i / 3) * math.tau), 9 - i * 1.5)
    shiba(c, 92, 72, 1.75, t - 0.03, 2 * math.sin(t * 4 * math.tau))
    title(c, 151, 46, 6, 9, 6, 14)
    return c


def splash():
    c = art.Canvas(400, 240, WHITE)
    tower(c, 0, 20)
    for x, y, width in ((40, 26, 120), (230, 84, 130), (60, 206, 140), (250, 196, 110)):
        floor(c, x, y, width)
    for i in range(1, 5):
        star(c, 92 - i * 13, 142 + i * 20, 12 - i * 1.7)
    shiba(c, 108, 118, 2.4, -0.06)
    title(c, 176, 102, 6.5, 11, 7, 15)
    return c


def icon(up):
    c = art.Canvas(32, 32, WHITE)
    # The head from the side fills it.
    p = Pose(c, -1, 32 if up else 34, 1)
    p.blob(pairs(FAR_EAR), FAR, 2)
    p.blob(pairs(HEAD), FUR, 2)
    p.blob(pairs(CHEEK), WHITE)
    p.blob(pairs(EAR), FUR, 2)
    p.disc(27.5, -13.5, 2.6, BLACK)
    p.disc(18, -16.5, 2, BLACK)
    p.line(20, -9, 25.5, -9, 1.2)
    if up:
        p.line(21, -7.5, 19, -4, 3)
    return c


if __name__ == "__main__":
    card(0).save("card.png")
    icon(False).save("icon.png")
    splash().save("launchImage.png")
    for i in range(FRAMES):
        card(i / FRAMES).save("card-highlighted/%d.png" % (i + 1))
    for i in range(2):
        icon(i == 0).save("icon-highlighted/%d.png" % (i + 1))
    # Shown at 20 frames a second.
    for folder, frames in (("card", ", ".join(str(i + 1) for i in range(FRAMES))), ("icon", "1x6, 2x6")):
        with open(os.path.join(art.OUT, folder + "-highlighted", "animation.txt"), "w") as f:
            f.write("frames = %s\n" % frames)
