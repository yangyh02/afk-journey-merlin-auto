"""Responsive panel illustrations drawn in the native desktop palette."""

import math
import random
from functools import lru_cache
from PIL import Image, ImageDraw, ImageColor
from merlin.ui.guild_art import frame_and_dust, spark


def sky(w, h, stops):
    im = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(im)
    for (a, c), (b, e) in zip(stops, stops[1:]):
        start, end = int(a * h), int(b * h)
        left, right = map(ImageColor.getrgb, (c, e))
        for y in range(start, end):
            t = (y - start) / (end - start)
            draw.line(
                (0, y, w, y),
                fill=tuple(round(u + (v - u) * t) for u, v in zip(left, right)),
            )
    return im


def ascent(w, h):
    """A continuous staircase with successively smaller checkpoint gates."""
    im = sky(
        w,
        h,
        [
            (0, "#221f47"),
            (0.28, "#65508e"),
            (0.53, "#f8a682"),
            (0.7, "#c58096"),
            (1, "#392b54"),
        ],
    )
    d = ImageDraw.Draw(im)
    rng = random.Random(77)
    cx = w * 0.5
    gold = "#f6c97a"
    light = "#fff1bb"
    for _ in range(105):
        spark(
            d,
            rng.random() * w,
            rng.random() * h * 0.58,
            rng.choice((2, 3, 5, 8)),
            light,
        )
    for r in (0.13, 0.158, 0.17, 0.27):
        r *= h
        d.ellipse(
            (cx - r, h * 0.32 - r, cx + r, h * 0.32 + r), outline="#c69ab3", width=2
        )
    d.ellipse((cx - 0.094 * h, h * 0.226, cx + 0.094 * h, h * 0.414), fill="#ffdb9e")
    spark(d, cx, h * 0.29, h * 0.079, "#ffffdb")
    for side in (-1, 1):
        for i in range(7):
            x = cx + side * (0.21 + rng.random() * 0.37) * w
            y = h * (0.18 + rng.random() * 0.4)
            r = h * rng.uniform(0.025, 0.08)
            d.polygon(
                [
                    (x - r, y),
                    (x + r, y),
                    (x + 0.2 * r, y + 1.3 * r),
                    (x - r * 0.5, y + r * 0.74),
                ],
                "#795381",
            )
            d.polygon(
                [
                    (x - r, y),
                    (x, y - r * 0.19),
                    (x + r, y),
                    (x + 0.3 * r, y + r * 0.22),
                ],
                gold,
            )
            spark(d, x, y - 0.43 * r, 0.23 * r, light)
    for layer, col in enumerate(("#a66386", "#704572", "#462f61")):
        for side in (-1, 1):
            for i in range(8):
                x = cx + side * w * (0.1 + i * 0.067)
                y = h * (0.66 + layer * 0.135 - rng.random() * 0.14)
                r = h * rng.uniform(0.11, 0.26)
                d.polygon(
                    [
                        (x - r, h),
                        (x - r * 0.4, y + r * 0.65),
                        (x, y),
                        (x + r * 0.46, y + r * 0.49),
                        (x + r, h),
                    ],
                    col,
                )

    # A widening runway with a golden line at the edge of each step.
    def step(y):
        return (
            cx + math.sin(y * 11.4) * w * y * 0.11,
            h * (0.31 + 0.74 * y),
            w * (0.014 + y * 0.34),
        )

    left = []
    right = []
    for n in range(101):
        x, y, r = step(n / 100)
        left.append((x - r, y))
        right.append((x + r, y))
    d.polygon(left + right[::-1], fill="#603964")
    for n in range(65):
        u = (n / 65) ** 2
        x, y, r = step(u)
        height = (1.5 * n + 1) / 4225 * h
        d.line((x - r, y, x + r, y), fill="#cb8593", width=max(1, int(height * 0.66)))
        d.line(
            (x - r, y, x + r, y),
            fill=light if n % 9 == 0 else "#ffba87",
            width=max(1, int(height * 0.15)),
        )
    for edge in (left, right):
        d.line(edge, fill=gold, width=max(2, int(w * 0.006)))
    for t in (0.09, 0.23, 0.45, 0.78):
        x, y, r = step(t)
        size = r * 1.08
        for sign in (-1, 1):
            a = x + sign * size
            thick = size * 0.15
            d.rectangle(
                (a - thick, y - size * 1.2, a + thick, y),
                fill="#372952",
                outline=gold,
                width=2,
            )
            d.rectangle(
                (a - thick * 1.5, y - size * 0.18, a + thick * 1.5, y),
                fill="#79567b",
                outline=gold,
                width=2,
            )
            d.line((a, y - size, a, y - size * 0.26), fill=gold, width=2)
            d.polygon(
                [
                    (a - thick, y - size * 1.17),
                    (a, y - size * 1.59),
                    (a + thick, y - size * 1.17),
                ],
                gold,
            )
            spark(d, a, y - size * 1.6, thick * 0.86)
        for rad, color, weight in [
            (1.05, "#372952", 0.18),
            (0.96, light, 0.027),
            (1.06, gold, 0.024),
            (0.82, gold, 0.024),
        ]:
            s = size * rad
            d.arc(
                (x - s, y - size - s, x + s, y - size + s),
                180,
                360,
                fill=color,
                width=max(1, int(size * weight)),
            )
        spark(d, x, y - size * 2, size * 0.2)
    return im


def rotunda(w, h):
    """An open ring at sunset. Receding spectators' galleries frame the arena."""
    im = sky(
        w,
        h,
        [
            (0, "#28355b"),
            (0.18, "#6686a0"),
            (0.34, "#efb58f"),
            (0.5, "#ffdd99"),
            (1, "#371e37"),
        ],
    )
    d = ImageDraw.Draw(im)
    cx = w * 0.50
    sun = (cx, h * 0.295)
    unit = min(w, h)
    for r in (0.116, 0.129, 0.19, 0.214):
        r *= unit
        d.ellipse((cx - r, sun[1] - r, cx + r, sun[1] + r), outline="#ffe5ad", width=2)
    r = unit * 0.09
    d.ellipse((cx - r, sun[1] - r, cx + r, sun[1] + r), fill="#fff0bb")
    for x in (-1, 1):
        spark(d, cx + x * unit * 0.19, sun[1], unit * 0.021)
    rng = random.Random(11)
    for _ in range(42):
        spark(d, rng.uniform(0, w), rng.uniform(0, h * 0.36), rng.uniform(1, 6))
    # Every gallery follows the same ellipse. The arches get narrower toward the wings.
    for tier, (y, depth, level, wall, inside, trim) in enumerate(
        [
            (0.408, 0.27, 0.17, "#be7360", "#744059", "#ffdc90"),
            (0.565, 0.223, 0.195, "#834451", "#43253d", "#eeaa6a"),
            (0.735, 0.21, 0.196, "#532c40", "#281c33", "#bd7553"),
        ]
    ):

        def rim(u):
            return h * (y - depth * u * u)

        count = 9
        for i in range(-count, count):
            a = math.sin(math.pi * i / (2 * count))
            b = math.sin(math.pi * (i + 1) / (2 * count))
            x0, x1 = cx + a * w * 0.52, cx + b * w * 0.52
            top, bottom = rim((a + b) / 2), rim((a + b) / 2) + h * level
            d.polygon(
                [
                    (x0, rim(a)),
                    (x1, rim(b)),
                    (x1, rim(b) + h * level),
                    (x0, rim(a) + h * level),
                ],
                fill=wall,
            )
            d.line((x0, rim(a), x1, rim(b)), fill=trim, width=max(2, round(h * 0.007)))
            x = (x0 + x1) / 2
            rad = (x1 - x0) * 0.38
            t = top + 0.024 * h
            d.ellipse(
                (x - rad, t, x + rad, t + 2 * rad),
                fill=inside,
                outline=trim,
                width=max(2, int(h * 0.003)),
            )
            d.rectangle((x - rad, t + rad, x + rad, bottom), fill=inside)
            d.line((x - rad, t + rad, x - rad, bottom), fill=trim, width=2)
            if not tier and i in (-6, -4, -2, 1, 3, 5):
                pole = h * (0.09 + 0.035 * abs(a))
                d.line((x0, rim(a), x0, rim(a) - pole), fill="#674055", width=3)
                d.polygon(
                    [
                        (x0, rim(a) - pole),
                        (x0 + w * 0.053, rim(a) - pole * 0.85),
                        (x0, rim(a) - pole * 0.64),
                    ],
                    fill="#b14342",
                )
                spark(d, x0, rim(a) - pole, h * 0.012)
        for dy in (0.009, 0.017):
            d.line(
                [
                    (cx + w * 0.52 * i / 100, rim(i / 100) + dy * h)
                    for i in range(-100, 101)
                ],
                fill=trim,
                width=2,
            )
    # Framing standards with long, split tails.
    for sign in (-1, 1):
        for dx, r, top, bottom, color in [
            (0.314, 0.028, 0.24, 0.51, "#963a45"),
            (0.433, 0.05, 0.075, 0.56, "#173759"),
        ]:
            x = cx + sign * w * dx
            r *= w
            y = top * h
            end = h * bottom
            d.polygon(
                [
                    (x - r, y),
                    (x + r, y),
                    (x + r, end),
                    (x, end - r * 0.85),
                    (x - r, end),
                ],
                fill=color,
                outline="#f6c982",
                width=3,
            )
            d.line((x - r * 1.24, y, x + r * 1.24, y), fill="#ffde97", width=6)
            for s in (-1, 1):
                d.line(
                    (x + s * r * 0.8, y, x + s * r * 0.8, end - r * 0.4),
                    fill="#d5a367",
                    width=2,
                )
            spark(d, x, (y + end) * 0.48, r * 0.99)
    # Amber light on the stone, concentric inlaid bands and a central sunburst.
    floor = sky(
        w, h, [(0, "#d27c5b"), (0.64, "#d48662"), (0.77, "#944653"), (1, "#3b233f")]
    )
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).ellipse((-w * 0.14, h * 0.646, w * 1.14, h * 1.19), fill=255)
    im.paste(floor, (0, 0), mask)
    d = ImageDraw.Draw(im)
    for i in range(24):
        a = math.pi * 2 * i / 24
        d.line(
            (
                cx,
                h * 0.906,
                cx + math.cos(a) * w * 0.6,
                h * (0.906 + math.sin(a) * 0.25),
            ),
            fill="#c88159",
            width=2,
        )
    for r in (0.619, 0.605, 0.473, 0.451, 0.224, 0.208, 0.158):
        d.ellipse(
            (cx - r * w, h * (0.906 - r * 0.42), cx + r * w, h * (0.906 + r * 0.42)),
            outline="#f8bc71",
            width=max(2, round(h * 0.004)),
        )
    d.polygon(
        [
            (
                cx + w * (0.15 if i % 2 == 0 else 0.042) * math.cos(i * math.pi / 8),
                h
                * (
                    0.906 + (0.067 if i % 2 == 0 else 0.022) * math.sin(i * math.pi / 8)
                ),
            )
            for i in range(16)
        ],
        fill="#ffe097",
    )
    glow = (
        Image.radial_gradient("L")
        .point(lambda v: round(125 * ((255 - v) / 255) ** 2))
        .resize((w, h))
    )
    im.paste("#ffdc87", (0, -int(h * 0.09), w, h - int(h * 0.09)), glow)
    return im


def forest(w, h):
    """Moonlit trail, layers of mist and a stag silhouetted on a ridge."""
    im = sky(
        w,
        h,
        [
            (0, "#103239"),
            (0.32, "#287479"),
            (0.59, "#eac283"),
            (0.8, "#39776d"),
            (1, "#152f32"),
        ],
    )
    d = ImageDraw.Draw(im)
    rng = random.Random(73)
    cx = 0.53 * w
    cy = 0.395 * h
    unit = min(w, h)
    for r in (0.236, 0.25, 0.32):
        r *= unit
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline="#caa870", width=1)
    r = 0.199 * unit
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#ffe9ae")
    for _ in range(80):
        spark(d, rng.uniform(0, w), rng.uniform(0, 0.56 * h), rng.uniform(1, 6))

    def pine(x, y, size, color):
        d.line((x, y, x, y - size), color, width=max(1, int(size * 0.024)))
        for k in range(7):
            sy = y - size + k * size * 0.112
            r = size * (0.056 + k * 0.023)
            d.polygon(
                [
                    (x, sy),
                    (x - r, sy + size * 0.30),
                    (x, sy + size * 0.25),
                    (x + r, sy + size * 0.30),
                ],
                color,
            )

    for i, color in enumerate(("#689285", "#386b64", "#1c514f", "#123338")):
        points = []
        for x in range(0, w + 7, 6):
            y = h * (
                0.62
                + i * 0.11
                + math.sin(x / w * 6 + i * 3) * 0.048
                - 0.18 * abs(2 * x / w - 1)
            )
            points.append((x, y))
            if abs(x / w - 0.5) > 0.13:
                pine(
                    x,
                    y,
                    unit * rng.uniform(0.08, 0.26) * (0.2 + abs(2 * x / w - 1)),
                    color,
                )
        d.polygon([(0, h), *points, (w, h)], color)

    # A receding trail and stars reflected in the water.
    def trail(t):
        return (
            w * (0.53 + 0.13 * t * math.sin(10 * t)),
            h * (0.585 + 0.42 * t),
            w * (0.018 + 0.145 * t * t),
        )

    path = [trail(i / 100) for i in range(101)]
    d.polygon(
        [(x - r, y) for x, y, r in path] + [(x + r, y) for x, y, r in path[::-1]],
        "#719586",
    )
    for i in range(65):
        x, y, r = rng.choice(path)
        dx = rng.uniform(-0.68, 0.68) * r
        d.line((x + dx - r * 0.22, y, x + dx + r * 0.22, y), fill="#fed88b", width=2)
    for i in range(6):
        x, y, r = trail(0.28 + i * 0.107)
        spark(d, x + r * 0.36 * (-1) ** i, y, r * 0.37, "#fff1b7")
    ink = "#142f32"
    d.polygon(
        [
            (0, h),
            (0.19 * w, 0.587 * h),
            (0.31 * w, 0.551 * h),
            (0.485 * w, 0.555 * h),
            (0.68 * w, 0.57 * h),
            (0.60 * w, 0.616 * h),
            (0.32 * w, 0.73 * h),
            (0.24 * w, h),
        ],
        ink,
    )

    # Stag turns to the right, with branching gilt antlers.
    def pt(x, y):
        return (cx + x * unit / 300, h * 0.56 + y * unit / 300)

    def animal(points):
        d.polygon([pt(x, y) for x, y in points], ink)

    animal(
        [
            (-65, -44),
            (-60, -51),
            (-50, -53),
            (-32, -51),
            (-14, -52),
            (-6, -59),
            (5, -78),
            (10, -88),
            (17, -93),
            (28, -91),
            (36, -83),
            (47, -80),
            (45, -74),
            (34, -74),
            (23, -76),
            (15, -66),
            (12, -48),
            (8, -35),
            (0, -29),
            (-15, -29),
            (-35, -35),
            (-49, -30),
            (-63, -35),
            (-71, -50),
        ]
    )
    for leg in [
        [(-64, -40), (-43, -36), (-58, -19), (-65, 1), (-69, 1), (-64, -22)],
        [(-46, -38), (-37, -36), (-43, -21), (-33, 2), (-37, 2), (-52, -20)],
        [(-13, -37), (-4, -36), (-11, 4), (-16, 4)],
        [(0, -37), (8, -36), (12, 4), (7, 4)],
    ]:
        animal(leg)
    animal([(15, -83), (-3, -96), (1, -86)])
    d.ellipse((*pt(26, -86), *pt(29, -83)), fill="#f3d392")
    for sign in (-1, 1):
        for points in [
            [(0, 0), (14, -12), (23, -27), (21, -40)],
            [(14, -12), (34, -17), (39, -27)],
            [(9, -10), (8, -24)],
            [(22, -28), (32, -36)],
        ]:
            d.line(
                [pt(19 + sign * x, y - 88) for x, y in points],
                fill="#774620",
                width=max(2, int(unit * 0.009)),
            )
    spark(d, *pt(19, -126), unit * 0.041, "#fff6ca")
    for side in (-1, 1):
        for x, y, t in [
            (0.038, 0.97, 0.81),
            (0.14, 1.03, 0.52),
            (0.006, 0.68, 0.53),
            (0.203, 1.05, 0.33),
        ]:
            pine(w * (x if side < 0 else 1 - x), h * y, t * h, ink)
    return im


@lru_cache(maxsize=10)
def chapter(width, height, group, portrait):
    w, h = 2 * width, 2 * height
    shade = {"推图": "#271f46", "竞技场": "#44243c", "狩猎悬赏": "#123338"}[group]
    room = Image.new("RGB", (w, h), shade)
    painter = {"推图": ascent, "竞技场": rotunda, "狩猎悬赏": forest}[group]
    if portrait:
        art = painter(w, int(h * 0.59))
        mask = Image.new("L", (1, art.height))
        mask.putdata([min(255, int(1750 * y / art.height)) for y in range(art.height)])
        room.paste(art, (0, h - art.height), mask.resize(art.size))
    else:
        art = painter(int(w * 0.71), h)
        mask = Image.new("L", (art.width, 1))
        mask.putdata([min(255, int(750 * x / art.width)) for x in range(art.width)])
        room.paste(art, (w - art.width, 0), mask.resize(art.size))
    frame_and_dust(room, portrait)
    return room.resize((width, height), Image.Resampling.LANCZOS)
