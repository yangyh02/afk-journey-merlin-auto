"""Scalable guild hall and heraldic artwork for AJA's native controls."""

import math
import random
from functools import lru_cache
from PIL import Image, ImageDraw

GOLD = "#edbd66"
PALE = "#ffe9a3"
BRONZE = "#a36134"


def spark(d, x, y, r, color=PALE):
    d.polygon(
        [
            (x, y - r),
            (x + r * 0.22, y - r * 0.2),
            (x + r * 0.67, y),
            (x + r * 0.22, y + r * 0.18),
            (x, y + r),
            (x - r * 0.22, y + r * 0.18),
            (x - r * 0.67, y),
            (x - r * 0.22, y - r * 0.2),
        ],
        color,
    )


def emblem(d, x, y, scale):
    """Paired gilt flourishes below a star and a crown."""

    def shape(points, color):
        d.polygon([(x + u * scale, y + v * scale) for u, v in points], color)

    for sign in (1, -1):

        def side(points, color):
            shape([(u * sign, v) for u, v in points], color)

        side(
            [
                (0, 6),
                (32, -29),
                (27, -7),
                (46, 34),
                (50, 22),
                (54, 42),
                (39, 38),
                (19, -1),
                (0, 21),
            ],
            GOLD,
        )
        side([(0, 6), (32, -29), (19, -1), (0, 21)], PALE)
        side([(0, -8), (39, 23), (22, -12), (47, 21), (42, 34), (0, 1)], "#fff1b4")
        side(
            [(0, -48), (15, -53), (30, -42), (47, -37), (33, -37), (14, -44), (0, -42)],
            GOLD,
        )
        spark(d, x + 46 * sign * scale, y - 37 * scale, 9 * scale)
    shape(
        [(-18, -64), (-8, -58), (0, -73), (8, -58), (18, -64), (14, -49), (-14, -49)],
        PALE,
    )
    shape([(-15, -52), (15, -52), (12, -46), (-12, -46)], GOLD)
    spark(d, x, y - 25 * scale, 18 * scale)
    spark(d, x, y + 19 * scale, 14 * scale)


@lru_cache(maxsize=3)
def standard():
    im = Image.new("RGBA", (520, 1040))
    d = ImageDraw.Draw(im)
    outline = [
        (68, 88),
        (452, 88),
        (442, 895),
        (414, 866),
        (376, 880),
        (342, 916),
        (260, 1024),
        (178, 916),
        (144, 880),
        (106, 866),
        (78, 895),
    ]
    d.polygon(outline, "#a76e39")
    d.polygon([(x, y - 9) for x, y in outline], PALE)
    d.polygon(
        [
            (85, 92),
            (435, 92),
            (424, 817),
            (403, 836),
            (366, 847),
            (326, 879),
            (260, 981),
            (194, 879),
            (154, 847),
            (117, 836),
            (96, 817),
        ],
        "#694489",
    )
    # Alternating woven squares darken in the folds.
    for i in range(8):
        for j in range(16):
            x = 96 + i * 41
            y = 115 + j * 44
            shade = [0, 10, 4, -5, 6, 12, -3, 3][i] + 8 * ((i + j) % 2)
            d.rectangle(
                (x, y, x + 40, y + 43),
                (65 + shade + j * 3, 36 + shade + j * 2, 88 + shade + j * 4),
            )
    for sign in (-1, 1):
        x = 260 + sign * 157
        d.line((x, 142, x, 800, 260 + sign * 74, 866, 260, 960), GOLD, 3)

        def side(coords, col):
            d.polygon([(260 + sign * u, v) for u, v in coords], col)

        side(
            [
                (0, 150),
                (52, 115),
                (119, 129),
                (57, 165),
                (35, 193),
                (43, 216),
                (20, 205),
                (17, 182),
                (65, 143),
                (41, 146),
                (0, 179),
            ],
            PALE,
        )
        side(
            [
                (0, 83),
                (66, 62),
                (158, 108),
                (225, 100),
                (225, 145),
                (160, 146),
                (70, 113),
                (0, 126),
            ],
            BRONZE,
        )
        side(
            [
                (0, 70),
                (66, 49),
                (159, 89),
                (225, 77),
                (225, 126),
                (154, 128),
                (70, 99),
                (0, 119),
            ],
            GOLD,
        )
        side(
            [
                (0, 70),
                (66, 49),
                (159, 89),
                (225, 77),
                (225, 92),
                (154, 104),
                (69, 63),
                (0, 80),
            ],
            PALE,
        )
        side([(0, 18), (36, 41), (90, 54), (118, 91), (43, 84), (0, 141)], "#bd8040")
        side([(0, 18), (36, 41), (90, 54), (43, 62), (0, 126)], PALE)
    d.polygon([(260, 26), (282, 70), (260, 122), (238, 70)], "#714380")
    spark(d, 260, 72, 21)
    spark(d, 260, 223, 23)
    emblem(d, 260, 514, 2.65)
    for dx in (-104, 104):
        spark(d, 260 + dx, 700, 17, GOLD)
    spark(d, 260, 849, 65)
    return im


@lru_cache(maxsize=12)
def hall(w, h, portrait=False):
    """Recessed lancet windows, hanging pennants and a dark gallery for the heading."""
    width, height = w * 2, h * 2
    im = Image.new("RGB", (width, height), "#271b32")
    d = ImageDraw.Draw(im)
    x0 = width * (0.5 if portrait else 0.735)
    unit = min(
        height * (0.54 if portrait else 0.95), width * (1.18 if portrait else 0.61)
    )
    base = height * (0.985 if portrait else 0.95)
    for y in range(height):
        t = y / height
        d.line(
            (0, y, width, y),
            fill=(36 + int(60 * t), 25 + int(24 * t), 49 + int(39 * t)),
        )

    def p(x, y):
        return (x0 + unit * x, base + unit * y)

    def poly(pts, color):
        d.polygon([p(*a) for a in pts], color)

    def line(pts, color, thick=0.004):
        d.line([p(*a) for a in pts], color, max(1, round(unit * thick)))

    def arch(center, rise, radius, depth, color):
        pts = [(center - radius, 0), (center - radius, -rise + depth)]
        for i in range(-30, 31):
            k = i / 30
            pts.append(
                (center + k * radius, -rise + depth * (1 - math.sqrt(1 - abs(k))))
            )
        pts.extend([(center + radius, -rise + depth), (center + radius, 0)])
        poly(pts, color)

    for i in range(-4, 5):
        x = i * 0.405
        rise = 1.07 if not i else 0.90
        for margin, color in [
            (0, "#231c38"),
            (0.009, "#ac764e"),
            (0.016, "#54344d"),
            (0.045, "#37233e"),
            (0.052, "#e3ab66"),
            (0.058, "#52365e"),
            (0.075, "#915579"),
            (0.089, "#fcbe7a"),
        ]:
            arch(x, rise - margin, 0.198 - margin, 0.28 - margin, color)
        for dx in [-0.054, 0.054]:
            arch(x + dx, rise - 0.19, 0.044, 0.105, "#784568")
            arch(x + dx, rise - 0.202, 0.033, 0.092, "#ffe39a")
            for y in [-0.49, -0.28, -0.11]:
                line([(x + dx - 0.035, y), (x + dx + 0.035, y)], "#a2615d", 0.008)
                spark(d, *p(x + dx, y), unit * 0.017, "#6e3959")
        spark(d, *p(x, -rise + 0.16), unit * 0.045, "#713956")
        for k in (-1, 1):
            a = x + 0.2 * k
            poly(
                [
                    (a - 0.027, -0.64),
                    (a + 0.027, -0.64),
                    (a + 0.042, 0),
                    (a - 0.042, 0),
                ],
                "#43263d",
            )
            line([(a - 0.022, -0.64), (a - 0.027, 0)], "#ac7854", 0.008)
            for y in (-0.65, -0.59, -0.17):
                line([(a - 0.043, y), (a + 0.043, y)], "#d39965", 0.017)
            spark(d, *p(a, -0.616), unit * 0.036)
    for y, color in [
        (-0.18, "#573247"),
        (-0.159, "#ad704c"),
        (-0.149, "#34203c"),
        (-0.07, "#754352"),
        (-0.062, "#412134"),
    ]:
        d.rectangle((0, p(0, y)[1], width, height), color)
    for i in range(1, 5):
        line([(-5, i * 0.012 - 0.054), (5, i * 0.012 - 0.054)], "#7a4e54")
    for sign in (-1, 1):
        for j in range(3):
            a = (0.25 + 0.11 * j) * sign
            line([(a, -1.15), (a, -0.48 - 0.109 * j)], "#dbad64", 0.003)
            spark(d, *p(a, -0.48 - 0.109 * j), unit * 0.032)
    if not portrait:
        for x in (-0.81, 0.81):
            sz = int(unit * 0.55)
            small = standard().resize((sz // 2, sz), Image.Resampling.LANCZOS)
            im.paste(small, (int(x0 + x * unit - sz / 4), -12), small)
    sz = int(unit * 1.01)
    main = standard().resize((sz // 2, sz), Image.Resampling.LANCZOS)
    im.paste(main, (int(x0 - sz * 0.25), int(base - unit * 1.00)), main)
    if portrait:
        mask = Image.new("L", (1, height))
        mask.putdata(
            [max(0, min(255, round((0.52 - y / height) * 1780))) for y in range(height)]
        )
    else:
        mask = Image.new("L", (width, 1))
        mask.putdata(
            [max(0, min(255, round((0.63 - x / width) * 810))) for x in range(width)]
        )
    im.paste("#291d35", (0, 0, width, height), mask.resize((width, height)))
    frame_and_dust(im, portrait)
    return im.resize((w, h), Image.Resampling.LANCZOS)


def frame_and_dust(im, portrait):
    d = ImageDraw.Draw(im)
    w, h = im.size
    rng = random.Random(19)
    for _ in range(66):
        x = rng.randrange(18, w - 18)
        y = rng.randrange(18, h - 18)
        if not portrait and x < w * 0.34 and h * 0.3 < y < h * 0.68:
            continue
        if portrait and w * 0.12 < x < w * 0.88 and h * 0.19 < y < h * 0.94:
            continue
        spark(
            d, x, y, rng.choice([1, 2, 3, 4, 5, 8]), rng.choice([GOLD, "#ac7e58", PALE])
        )
    d.rectangle((11, 11, w - 12, h - 12), outline="#d19c65", width=2)
    for x in (12, w - 12):
        for y in (12, h - 12):
            spark(d, x, y, 12)
