"""Shared native desktop palette, artwork and controls."""

import math
import random
import tkinter as tk
from collections import namedtuple
from functools import lru_cache

from merlin.ui.guild_art import standard
from PIL import Image, ImageDraw, ImageTk

FONT = "Microsoft YaHei UI"
SYMBOL = "Segoe MDL2 Assets"
SERIF = "Georgia"
PAPER = "#e5d5b6"
CARD = "#fff2d6"
INK = "#4e3427"
MUTED = "#80614e"
GREEN = "#893f31"
NAV = "#40231f"
GOLD = "#a05c24"
BRASS = "#f6d18b"
LINE = "#cfac77"
TINT = "#f6dbb1"
RED = "#ac4c3c"

Palette = namedtuple(
    "Palette", "name paper card ink muted gold line accent tint bar row header"
)
JADE = Palette(
    "翡翠手册",
    "#f4f1e8",
    "#fffdf7",
    "#203835",
    "#687874",
    "#a97732",
    "#d9d1bd",
    "#176554",
    "#e1eee7",
    "#e9e3d4",
    "#f9f6ec",
    "#1a4742",
)
NIGHT = Palette(
    "暮夜星图",
    "#121d30",
    "#1c2c43",
    "#f8efd9",
    "#adbed1",
    "#efc580",
    "#394962",
    "#68d8bf",
    "#22464b",
    "#293953",
    "#24364e",
    "#182942",
)
AMBER = Palette(
    "暖棕羊皮卷",
    "#e5d5b6",
    "#fff2d6",
    "#4e3427",
    "#80614e",
    "#a05c24",
    "#cfac77",
    "#893f31",
    "#f6dbb1",
    "#ebd4ab",
    "#f8e6c7",
    "#70382c",
)


def label(parent, text, size=10, color=INK, bold=False, **kw):
    return tk.Label(
        parent,
        text=text,
        fg=color,
        bg=parent["bg"],
        bd=0,
        padx=0,
        pady=0,
        font=(FONT, -round(size * 1.4), "bold" if bold else "normal"),
        **kw,
    )


def button(parent, text, command, primary=False, *, compact=False):
    bg = GREEN if primary else "#edd4a8"
    return tk.Button(
        parent,
        text=text,
        command=command,
        bg=bg,
        fg="white" if primary else INK,
        font=(FONT, -13 if compact else -14, "bold"),
        relief="flat",
        bd=0,
        highlightthickness=0,
        cursor="hand2",
        disabledforeground="#96775a",
        activebackground="#713323" if primary else "#e7bc82",
        activeforeground="white" if primary else INK,
        padx=10 if compact else 18,
        pady=6 if compact else 9,
    )


def panel(parent, **kw):
    return tk.Frame(
        parent, bg=CARD, highlightbackground=LINE, highlightthickness=1, **kw
    )


def glyph(parent, char, color=MUTED, size=16):
    return tk.Label(
        parent,
        text=char,
        bg=parent["bg"],
        fg=color,
        font=(SYMBOL, -size),
        bd=0,
        padx=0,
        pady=0,
    )


def _star(draw, x, y, r, c):
    draw.polygon(
        [
            (x, y - r),
            (x + r * 0.22, y - r * 0.22),
            (x + r * 0.8, y),
            (x + r * 0.22, y + r * 0.22),
            (x, y + r),
            (x - r * 0.22, y + r * 0.22),
            (x - r * 0.8, y),
            (x - r * 0.22, y - r * 0.22),
        ],
        fill=c,
    )


def compass(size):
    im = Image.new("RGBA", (240, 240))
    d = ImageDraw.Draw(im)
    for r in (79, 89):
        d.ellipse((120 - r, 120 - r, 120 + r, 120 + r), outline="#cba96d", width=3)
    for i in range(16):
        a = math.pi * i / 8
        cx, cy = math.cos(a), math.sin(a)
        d.line(
            (120 + 69 * cx, 120 + 69 * cy, 120 + 78 * cx, 120 + 78 * cy),
            fill=BRASS,
            width=3,
        )
    for i in range(8):
        a = math.pi * i / 4
        r = 112 if i % 2 == 0 else 62
        tip = (120 + r * math.cos(a), 120 + r * math.sin(a))
        for sign, col in ((1, "#b68c4e"), (-1, "#ffedbc")):
            b = a + sign * math.pi / 8
            d.polygon(
                [(120, 120), tip, (120 + 35 * math.cos(b), 120 + 35 * math.sin(b))],
                fill=col,
            )
    d.polygon([(120, 91), (143, 120), (120, 149), (97, 120)], fill=NAV)
    _star(d, 120, 120, 17, BRASS)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def night_forest():
    """Layered sky, mountains and conifers for the sidebar."""
    rng = random.Random(23)
    w, h = 600, 930
    im = Image.new("RGB", (w, h), NAV)
    d = ImageDraw.Draw(im)
    stops = [
        (0, (64, 35, 31)),
        (320, (121, 57, 40)),
        (550, (215, 134, 72)),
        (735, (243, 204, 143)),
    ]
    for (a, c1), (b, c2) in zip(stops, stops[1:]):
        for y in range(a, b):
            d.line(
                (0, y, w, y),
                fill=tuple(
                    round(u + (v - u) * (y - a) / (b - a)) for u, v in zip(c1, c2)
                ),
            )
    for i in range(68):
        x, y = rng.uniform(0, w), rng.uniform(64, 544)
        _star(
            d,
            x,
            y,
            rng.choice((2, 3, 4, 5, 8, 11)),
            rng.choice(("#f3bc75", "#c58158", BRASS)),
        )
    d.ellipse((260, 245, 458, 443), outline="#d79a5d", width=2)
    d.ellipse((277, 262, 441, 426), outline="#d79a5d", width=2)
    d.ellipse((300, 285, 418, 403), fill="#f3dda6")
    d.ellipse((324, 274, 445, 388), fill="#793928")
    _star(d, 387, 333, 23, "#ffdfa4")
    for x, y in [(95, 315), (288, 163), (504, 233), (206, 399)]:
        _star(d, x, y, 12, BRASS)
    # Constellation and a lantern-lit watchtower above the foothills.
    points = [(56, 204), (133, 237), (191, 153), (246, 172), (295, 95)]
    d.line(points, fill="#b57950", width=2)
    for x, y in points:
        _star(d, x, y, 9, "#ffde97")
    for idx, (col, ridge) in enumerate(
        [
            ("#d69358", [481, 443, 498, 554, 493, 407, 442, 495, 380]),
            ("#b36a3b", [397, 472, 531, 605, 534, 577, 507, 473, 505]),
            ("#924332", [477, 535, 590, 642, 674, 602, 625, 560, 522]),
            ("#743929", [562, 613, 680, 735, 695, 647, 602, 614, 576]),
            ("#562c26", [591, 688, 755, 769, 801, 731, 710, 667, 661]),
            ("#321b1a", [737, 755, 821, 845, 862, 814, 797, 753, 713]),
        ]
    ):
        pts = []
        for x in range(0, w + 1, 3):
            i = min(7, x // 75)
            t = (x - 75 * i) / 75
            y = (
                ridge[i] * (1 - t)
                + ridge[i + 1] * t
                + 5 * math.sin(x / 12)
                + rng.randint(-4, 4)
            )
            pts.append((x, y))
        d.polygon([(0, h), *pts, (w, h)], fill=col)
        if idx == 1:
            for x, y, r in [(140, 403, 20), (96, 363, 26), (62, 427, 14)]:
                d.rectangle((x - r, y, x + r, 495), fill=col)
                d.polygon(
                    [(x - r - 7, y), (x, y - 2 * r), (x + r + 7, y)], fill="#85422c"
                )
                d.line((x, y - 2 * r, x, y - 2 * r - 30), fill=col, width=3)
                d.polygon(
                    [
                        (x, y - 2 * r - 30),
                        (x + 30, y - 2 * r - 23),
                        (x, y - 2 * r - 15),
                    ],
                    fill="#f7bc6e",
                )
                for dx in (-8, 8):
                    d.rectangle((x + dx - 2, y + 8, x + dx + 2, y + 26), fill="#ffe8a2")
        if idx < 2:
            continue
        for x, y in pts[:: 2 + idx * 2]:
            length = rng.randint(13, 41) * (idx - 1)
            if idx == 5 and (x < 90 or x > 513):
                length += rng.randint(80, 216)
            d.line((x, y + 10, x, y - length), fill=col, width=3)
            for k in range(7):
                top = y - length + k * length * 0.12
                r = length * (0.046 + k * 0.025)
                d.polygon(
                    [
                        (x, top),
                        (x - r, top + length * 0.26),
                        (x, top + length * 0.22),
                        (x + r, top + length * 0.26),
                    ],
                    fill=col,
                )
    return im.resize((200, 310), Image.Resampling.LANCZOS)


# Each task has its own heraldic mark, also used on the settings page.
COLORS = {
    "mail": ("#833348", "#f8e0dc"),
    "friends": ("#195654", "#d8e9df"),
    "trial": ("#383469", "#e6e2f7"),
    "scan": ("#35657b", "#dae8ed"),
    "guild": ("#694589", "#f9deab"),
    "hunt": ("#226954", "#dcece1"),
    "front": ("#226954", "#dcece1"),
    "push": ("#624d8a", "#eae3f5"),
    "phantom": ("#624d8a", "#eae3f5"),
    "normal": ("#624d8a", "#eae3f5"),
    "cycle": ("#624d8a", "#eae3f5"),
    "arena": ("#a05435", "#f6e3d6"),
}


@lru_cache(maxsize=48)
def crest(key, size):
    ink = COLORS[key][0]
    im = Image.new("RGBA", (128, 128))
    d = ImageDraw.Draw(im)
    gold = "#ffdf98"
    pale = "#fff9de"
    d.polygon([(64, 0), (117, 27), (117, 90), (64, 128), (11, 90), (11, 27)], fill=ink)
    d.line(
        [(64, 8), (110, 31), (110, 87), (64, 119), (18, 87), (18, 31), (64, 8)],
        fill=gold,
        width=3,
    )
    if key == "guild":
        return standard().resize((round(size * 0.74), size), Image.Resampling.LANCZOS)
    if key == "mail":
        # A folded envelope with a vermilion wax seal.
        _star(d, 64, 31, 10, gold)
        d.rounded_rectangle((29, 45, 99, 89), 4, fill=gold)
        d.polygon([(31, 88), (64, 58), (97, 88)], fill="#ffeebe")
        d.polygon([(30, 45), (64, 75), (98, 45)], fill=pale)
        d.line([(29, 47), (64, 74), (99, 47)], fill=ink, width=5)
        d.ellipse((52, 58, 76, 82), fill="#dd4936", outline=ink, width=3)
        if size >= 40:
            _star(d, 64, 70, 7, pale)
            for x in (46, 82):
                _star(d, x, 35, 4, gold)
    elif key == "friends":
        # Two loops meet at the knot of the ribbon.
        for side in (-1, 1):
            d.polygon(
                [
                    (64 + side * x, y)
                    for x, y in [
                        (0, 48),
                        (12, 32),
                        (21, 30),
                        (27, 37),
                        (25, 45),
                        (15, 51),
                        (0, 51),
                    ]
                ],
                fill=gold,
            )
            d.polygon(
                [
                    (64 + side * x, y)
                    for x, y in [(7, 46), (16, 36), (20, 40), (17, 44)]
                ],
                fill=ink,
            )
        d.rounded_rectangle((35, 65, 93, 92), 3, fill="#ed8264")
        d.rounded_rectangle((30, 50, 98, 61), 2, fill="#ffac7d")
        d.rectangle((57, 49, 71, 92), fill=pale)
        d.ellipse((56, 41, 72, 54), fill=gold)
        if size >= 40:
            _star(d, 46, 78, 6, pale)
            _star(d, 82, 78, 6, pale)
    elif key == "trial":
        # Upturned crescent cradling a faceted star.
        d.chord((28, 24, 100, 96), 345, 195, fill=gold)
        d.chord((29, 8, 99, 78), 10, 170, fill=ink)
        for side, color in ((-1, pale), (1, gold)):
            d.polygon(
                [
                    (64, 20),
                    (64 + side * 8, 42),
                    (64 + side * 24, 49),
                    (64 + side * 8, 55),
                    (64, 72),
                ],
                fill=color,
            )
        if size >= 40:
            d.polygon([(64, 36), (69, 48), (64, 59), (59, 48)], fill="#9680c5")
            _star(d, 64, 103, 5, pale)
        for x in (40, 88):
            _star(d, x, 35, 7, gold)
    elif key == "scan":
        d.ellipse((30, 29, 82, 81), outline=pale, width=7)
        d.line((73, 74, 95, 96), fill=gold, width=10)
        _star(d, 56, 55, 16, gold)
    elif key == "hunt":
        # Gilt paw print, paired leaves.
        for x, y in [(39, 55), (55, 42), (73, 42), (89, 55)]:
            d.ellipse((x - 7, y - 10, x + 7, y + 10), fill=pale)
        d.polygon(
            [
                (64, 54),
                (76, 59),
                (90, 77),
                (85, 87),
                (64, 82),
                (43, 87),
                (38, 77),
                (52, 59),
            ],
            fill=gold,
        )
        _star(d, 64, 70, 11, ink)
        for sign in (-1, 1):
            d.polygon(
                [(64, 100), (64 + sign * 28, 88), (64 + sign * 16, 99)], fill=pale
            )
    elif key == "front":
        d.polygon(
            [
                (35, 39),
                (64, 30),
                (93, 39),
                (90, 73),
                (80, 86),
                (64, 98),
                (48, 86),
                (38, 73),
            ],
            fill=gold,
        )
        d.polygon([(64, 37), (86, 44), (83, 72), (64, 90)], fill=ink)
    elif key in {"push", "normal", "cycle", "phantom"}:
        for i in range(4):
            y = 92 - 10 * i
            span = 30 - 6 * i
            d.rectangle(
                (64 - span, y - 6, 64 + span, y), fill=gold if i % 2 == 0 else pale
            )
        if key == "cycle":
            for sign in (-1, 1):
                x = 64 + sign * 14
                d.ellipse((x - 14, 29, x + 14, 53), outline=pale, width=6)
        else:
            d.arc((41, 26, 87, 72), 180, 360, fill=gold, width=6)
            for x in [41, 87]:
                d.line((x, 48, x, 68), fill=gold, width=6)
            if key == "phantom":
                d.ellipse((54, 34, 74, 54), fill=pale)
                d.ellipse((60, 31, 77, 49), fill=ink)
            elif key == "normal":
                d.polygon([(54, 53), (64, 36), (74, 53)], fill=pale)
            else:
                _star(d, 64, 46, 12, pale)
    elif key == "arena":
        d.polygon(
            [(29, 39), (64, 46), (99, 39), (99, 78), (64, 95), (29, 78)], fill=gold
        )
        for x, y in ((42, 61), (64, 68), (86, 61)):
            d.ellipse((x - 6, y - 7, x + 6, y + 7), fill=ink)
            d.rectangle((x - 6, y, x + 6, y + 18), fill=ink)
        _star(d, 64, 29, 12, pale)
    return im.resize((size, size), Image.Resampling.LANCZOS)


def banner(w, h, skin=JADE):
    """Paint a miniature landscape behind the task controls."""
    w, h = max(w, 1), max(h, 1)
    im = Image.new("RGB", (w, h), skin.header)
    d = ImageDraw.Draw(im)
    if skin != JADE:
        rng = random.Random(6)
        cx, cy = min(int(0.67 * w), w - 296), int(h * 0.54)
        if skin == NIGHT:
            for i in range(95):
                _star(
                    d,
                    rng.randrange(int(0.47 * w), w),
                    rng.randrange(h),
                    rng.choice([1, 2, 3, 4]),
                    "#d5c497",
                )
            for r in (34, 51, 88, 130):
                d.ellipse((cx - r, cy - r, cx + r, cy + r), outline="#53627a")
            d.ellipse((cx - 23, cy - 23, cx + 23, cy + 23), fill=BRASS)
            d.ellipse((cx - 10, cy - 30, cx + 29, cy + 12), fill=skin.header)
            pts = [
                (cx + x, cy + y)
                for x, y in [
                    (-131, 9),
                    (-95, -22),
                    (-63, -8),
                    (-49, 23),
                    (5, -15),
                    (47, -36),
                    (92, 12),
                    (136, 4),
                ]
            ]
            d.line(pts, fill="#948870")
            for x, y in pts:
                _star(d, x, y, 6, "#f8db94")
        else:
            for r in (46, 56, 76, 100, 148):
                d.ellipse((cx - r, cy - r, cx + r, cy + r), outline="#996044")
            for i in range(48):
                a = math.pi * i / 24
                d.line(
                    (
                        cx + 65 * math.cos(a),
                        cy + 65 * math.sin(a),
                        cx + 130 * math.cos(a),
                        cy + 130 * math.sin(a),
                    ),
                    fill="#86513a",
                )
            for side in (-1, 1):
                for dx, dy, r in [
                    (94, -14, 5),
                    (126, 3, 3),
                    (162, -27, 3),
                    (77, 16, 3),
                ]:
                    _star(d, cx + side * dx, cy + dy, r, "#f7c881")
            im.paste(compass(96), (cx - 48, cy - 48), compass(96))
            for y in (5, h - 7):
                d.line((4, y, w - 5, y), fill="#b37646")
        d.line((0, h - 2, w, h - 2), fill="#c9a561", width=2)
        return im
    for x in range(w):
        p = math.exp(-(((x / w - 0.67) / 0.19) ** 2))
        d.line(
            (x, 0, x, h), fill=(26 + int(57 * p), 71 + int(49 * p), 66 + int(38 * p))
        )
    sun = int(w * 0.68)
    for r in (int(h * 0.41), int(h * 0.47)):
        d.ellipse((sun - r, h * 0.54 - r, sun + r, h * 0.54 + r), outline="#98a982")
    d.ellipse((sun - 23, h * 0.54 - 23, sun + 23, h * 0.54 + 23), fill="#f4d695")
    rng = random.Random(128)
    for _ in range(34):
        x = rng.uniform(0.40, 0.85) * w
        _star(d, x, rng.uniform(5, h * 0.69), rng.choice([1, 2, 3, 4]), "#f1db9d")
    for j, c in enumerate(["#74927c", "#487464", "#305d54", "#19433e"]):
        pts = []
        for x in range(0, w + 3, 3):
            y = h * (
                0.54
                + 0.115 * j
                + 0.118 * math.sin(x / 51 + j)
                + 0.07 * math.sin(x / 22 + 3 * j)
                + 0.025 * math.sin(x / 7)
            )
            y += max(0, w * 0.565 - x) * 0.35 + rng.uniform(-2, 2)
            pts.append((x, y))
            if j >= 2 and rng.random() < 0.4:
                a = rng.randint(4, 17)
                d.polygon([(x - 3, y + 2), (x, y - a), (x + 3, y + 2)], fill=c)
        d.polygon([(0, h), *pts, (w, h)], fill=c)
    d.line((0, h - 2, w, h - 2), fill="#c9a561", width=2)
    return im


class Banner(tk.Frame):
    def __init__(self, parent, skin=JADE):
        self.skin = skin
        super().__init__(parent, bg=skin.header, height=90)
        self.pack_propagate(False)
        self.back = tk.Label(self, bg=self["bg"], bd=0)
        self.back.place(x=0, y=0, relwidth=1, relheight=1)
        self.bind("<Configure>", self.paint)

    def paint(self, event):
        self.picture = ImageTk.PhotoImage(banner(event.width, event.height, self.skin))
        self.back.configure(image=self.picture)
