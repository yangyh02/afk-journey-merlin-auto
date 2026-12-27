"""Illustrated dividers, chapter covers and parchment controls for the desktop."""

import math
import random
import tkinter as tk
from tkinter import ttk
from functools import lru_cache
from PIL import Image, ImageDraw, ImageTk, ImageColor

from merlin.ui.chapters import chapter
from merlin.ui.daily_art import crest_layout, daily_cover
from merlin.ui.guild_art import hall
from merlin.ui.theme import (
    AMBER,
    BRASS,
    CARD,
    FONT,
    GOLD,
    GREEN,
    INK,
    LINE,
    MUTED,
    TINT,
    Banner,
    button,
    label,
    crest,
    compass,
    _star,
)

# Sky, horizon, distant mountains, foothills, ink.
SCHEMES = {
    "日常任务": ("#493148", "#ffd490", "#c97763", "#7d4855", "#392637"),
    "公会玩法": ("#243f40", "#f9c17e", "#b88257", "#686952", "#283e37"),
    "推图": ("#312444", "#efae80", "#b76b65", "#70435c", "#332138"),
    "竞技场": ("#592532", "#ffc674", "#ca6d44", "#893936", "#401e24"),
    "角色管理": ("#1c384d", "#f6c695", "#977575", "#4b566b", "#1c3041"),
    "设备设置": ("#432630", "#ffcc85", "#ce8651", "#874734", "#432220"),
}


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


@lru_cache(maxsize=12)
def landscape(width, height, group, portrait):
    """Paint the landscape at twice the display resolution for fine gold linework."""
    w, h = width * 2, height * 2
    sky, light, mountain, hill, ink = map(ImageColor.getrgb, SCHEMES[group])
    im = Image.new("RGB", (w, h), sky)
    d = ImageDraw.Draw(im)
    rng = random.Random(61)
    horizon = int(h * 0.79)
    for y in range(h):
        t = min(1, y / horizon) ** (2.7 if portrait else 1.35)
        d.line((0, y, w, y), fill=mix(sky, light, t))
    for _ in range(95):
        x = rng.randrange(w)
        y = rng.randrange(horizon)
        _star(
            d,
            x,
            y,
            rng.choice([1, 2, 3, 4, 6]),
            rng.choice([BRASS, "#ffe7b9", mix(sky, light, 0.55)]),
        )
    # A small astrolabe around the setting sun.
    cx = int(w * (0.34 if portrait else 0.66))
    cy = int(h * (0.58 if portrait else 0.41))
    unit = min(w * 0.62, h * 0.48) if portrait else min(w * 0.32, h * 0.9)
    r = int(unit * 0.165)
    for scale in [1.22, 1.34, 1.82]:
        radius = r * scale
        d.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius),
            outline="#ffd890",
            width=1,
        )
    for n in range(32):
        a = math.pi * n / 16
        x, y = math.cos(a) * r, math.sin(a) * r
        end = 1.82 if n % 4 == 0 else 1.5
        d.line(
            (cx + x * 1.34, cy + y * 1.34, cx + x * end, cy + y * end),
            fill="#ffdfa2",
            width=2,
        )
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#ffe7ab")
    if group in ("推图", "角色管理"):
        d.ellipse(
            (cx - r * 0.56, cy - r * 0.98, cx + r, cy + r * 0.57),
            fill=mix(sky, light, 0.32),
        )
        _star(d, cx + r * 0.45, cy - r * 0.14, r * 0.44, "#fff0b9")

    # Distant peaks behind the cards.
    def ridge(base, amplitude, color, phase, trees=False):
        pts = []
        for x in range(0, w + 3, 3):
            y = (
                base
                + amplitude
                * (
                    0.58 * math.sin(x / unit * 6 + phase)
                    + 0.35 * math.cos(x / unit * 13.2 + phase)
                    + 0.12 * math.sin(x / unit * 40)
                )
                + rng.uniform(-3, 3)
            )
            pts.append((x, int(y)))
        d.polygon([(0, h), *pts, (w, h)], fill=color)
        if trees:
            for x, y in pts[::5]:
                length = (
                    unit
                    * rng.uniform(0.045, 0.17)
                    * (1 + 1.7 * (abs(x / w - 0.5) > 0.42))
                )
                for i in range(4):
                    top = y - length + i * 0.20 * length
                    radius = length * (0.08 + 0.033 * i)
                    d.polygon(
                        [
                            (x, top),
                            (x - radius, top + length * 0.44),
                            (x + radius, top + length * 0.44),
                        ],
                        fill=color,
                    )

    base = int(h * (0.8 if portrait else 0.72))
    ridge(base - unit * 0.09, unit * 0.16, mountain, 2)
    ridge(base + unit * 0.03, unit * 0.145, mix(mountain, hill, 0.55), 5)
    # Stamped hero cards or a single enchanted display.
    size = min(unit * 0.93, w * 0.58)
    x0 = w * (0.5 if portrait else 0.76)
    for idx in [-1, 1, 0] if group == "角色管理" else [0]:
        face = Image.new("RGBA", (260, 370))
        card = ImageDraw.Draw(face)
        card.rounded_rectangle(
            (6, 6, 253, 363), radius=22, fill=ink, outline=BRASS, width=7
        )
        card.rounded_rectangle(
            (20, 20, 239, 348),
            radius=13,
            fill=mix(hill, sky, 0.55),
            outline="#c99560",
            width=3,
        )
        if group == "角色管理":
            card.ellipse((52, 76, 208, 232), fill=hill, outline=BRASS, width=4)
            card.ellipse((91, 99, 169, 191), fill=ink)
            card.polygon(
                [
                    (70, 134),
                    (129, 82),
                    (190, 134),
                    (139, 121),
                    (128, 149),
                    (119, 121),
                ],
                fill=BRASS,
            )
            card.polygon(
                [(47, 259), (62, 208), (129, 173), (199, 208), (213, 259)], fill=ink
            )
            _star(card, 130, 226, 23, BRASS)
            for dx in (-42, 0, 42):
                _star(card, 130 + dx, 306, 19, BRASS)
        else:
            card.line((97, 44, 163, 44), fill=BRASS, width=7)
            card.ellipse((116, 302, 144, 330), outline=BRASS, width=4)
            for r in (32, 57, 82):
                card.arc(
                    (130 - r, 198 - r, 130 + r, 198 + r),
                    216,
                    324,
                    fill=BRASS,
                    width=9,
                )
            _star(card, 130, 211, 27, BRASS)
        face = face.resize(
            (int(size * 0.46), int(size * 0.65)), Image.Resampling.LANCZOS
        ).rotate(-19 * idx, resample=Image.Resampling.BICUBIC, expand=True)
        im.paste(
            face,
            (
                int(x0 + size * idx * 0.34 - face.width / 2),
                int(base + size * (0.09 * abs(idx) - 0.195) - face.height / 2),
            ),
            face,
        )
    ridge(base + unit * 0.18, unit * 0.125, mix(hill, ink, 0.52), 2, True)
    ridge(h * 0.972, unit * 0.12, ink, 4, True)
    if not portrait:
        mask = Image.new("L", (w, 1))
        mask.putdata([max(0, min(255, int((0.65 - x / w) * 645))) for x in range(w)])
        im.paste(sky, (0, 0, w, h), mask.resize((w, h)))
    # Inset gold ruling and diamond corner studs.
    d = ImageDraw.Draw(im)
    d.rectangle((11, 11, w - 12, h - 12), outline="#d19c65", width=2)
    for x in [12, w - 12]:
        for y in [12, h - 12]:
            _star(d, x, y, 12, "#ffdf95")
    return im.resize((width, height), Image.Resampling.LANCZOS)


class Cover(tk.Canvas):
    def __init__(self, parent, group, name, caption, key=None, *, portrait=False):
        super().__init__(
            parent, bd=0, highlightthickness=0, width=1, height=1, bg=SCHEMES[group][0]
        )
        self.group, self.name, self.caption, self.key = group, name, caption, key
        self.portrait = portrait
        self.bind("<Configure>", self.paint)

    def paint(self, event):
        w, h = event.width, event.height
        if w < 90 or h < 76:
            return
        self.delete("all")
        if self.group == "日常任务":
            art = daily_cover(w, h, self.key if self.portrait else None)
        elif self.group in ("推图", "竞技场"):
            art = chapter(w, h, self.group, self.portrait)
        elif self.key == "hunt":
            art = chapter(w, h, "狩猎悬赏", True)
        elif self.group == "公会玩法":
            art = hall(w, h, self.portrait)
        else:
            art = landscape(w, h, self.group, self.portrait)
        self.image = ImageTk.PhotoImage(art, master=self)
        self.create_image(0, 0, image=self.image, anchor="nw")
        if self.portrait:
            x = w // 2
            if self.group == "日常任务":
                y, size, title_y = crest_layout(h)
            else:
                y = min(h * 0.19, 115)
                size = min(88, max(60, int(h * 0.17)))
                title_y = y + size // 2 + 22
            self.icon = ImageTk.PhotoImage(
                crest(self.key, size) if self.key else compass(size), master=self
            )
            self.create_image(x, y, image=self.icon)
            y = title_y
            self.create_text(
                x, y, text=self.name, font=(FONT, -21, "bold"), fill="#fff0ca"
            )
            self.create_text(
                x, y + 32, text=self.caption, font=(FONT, -13), fill="#ffe2a9"
            )
            self.create_line(x - 57, y + 58, x + 57, y + 58, fill="#d59d60")
            self.create_polygon(
                x - 7, y + 58, x, y + 53, x + 7, y + 58, x, y + 63, fill=BRASS
            )
        else:
            x = 36
            self.create_text(
                x,
                h * 0.5 - 16,
                text=self.name,
                anchor="w",
                fill="#fff1cd",
                font=(FONT, -26, "bold"),
            )
            self.create_text(
                x,
                h * 0.5 + 23,
                text=self.caption,
                anchor="w",
                fill="#ffebc7",
                font=(FONT, -15),
            )
            if h >= 160:
                self.create_line(x, h * 0.5 - 54, x + 122, h * 0.5 - 54, fill=BRASS)
                self.create_text(
                    x + 130,
                    h * 0.5 - 54,
                    text="✦",
                    fill=BRASS,
                    font=("Segoe UI Symbol", -17),
                )


def option_block(parent):
    """Keep the label, control and help together as the window grows."""
    frame = tk.Frame(
        parent,
        bg="#fae7c4",
        highlightthickness=1,
        highlightbackground="#e1bc84",
        padx=14,
        pady=5,
    )
    frame.pack(fill="both", expand=True, pady=(10, 0))
    block = tk.Frame(frame, bg=frame["bg"])
    block.pack(fill="x", expand=True)
    return block


def heading(parent, title, caption, command):
    header = Banner(parent, AMBER)
    header.pack(fill="x", pady=(0, 12))
    action = button(header, "返回调度", command)
    action.configure(bg=BRASS, fg=INK)
    action.pack(side="right", padx=18)
    label(header, title, 18, "#fff5d8", True).pack(anchor="w", padx=20, pady=(12, 5))
    note = label(header, caption, 10, "#ffe3b5")
    note.pack(anchor="w", padx=20)
    return note, action


def toggle(parent, variable, caption="", command=None):
    pics = []
    for enabled in (False, True):
        im = Image.new("RGBA", (144, 80))
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle(
            (2, 4, 141, 75),
            radius=36,
            fill=GREEN if enabled else "#dcc093",
            outline=GOLD,
            width=3,
        )
        cx = 105 if enabled else 39
        draw.ellipse(
            (cx - 27, 13, cx + 27, 67), fill="#ffefc5", outline="#936334", width=2
        )
        _star(draw, cx, 40, 21, GOLD)
        pics.append(
            ImageTk.PhotoImage(
                im.resize((40, 22), Image.Resampling.LANCZOS), master=parent
            )
        )
    check = tk.Checkbutton(
        parent,
        variable=variable,
        command=command,
        text=("  " + caption if caption else ""),
        image=pics[0],
        selectimage=pics[1],
        compound="left",
        indicatoron=False,
        relief="flat",
        overrelief="flat",
        offrelief="flat",
        bg=parent["bg"],
        selectcolor=parent["bg"],
        fg=INK,
        activebackground=parent["bg"],
        activeforeground=GREEN,
        highlightthickness=0,
        bd=0,
        cursor="hand2",
        font=(FONT, -14, "bold"),
    )
    check.art = pics
    return check


def entry(parent, var, width=10):
    return tk.Entry(
        parent,
        textvariable=var,
        bg="#ffedc5",
        fg=INK,
        disabledbackground=TINT,
        disabledforeground=MUTED,
        relief="flat",
        insertbackground=GREEN,
        highlightbackground=LINE,
        highlightcolor=GOLD,
        highlightthickness=1,
        font=(FONT, -15),
        width=width,
        selectbackground=GREEN,
        selectforeground=CARD,
    )


def install_styles(root):
    """Borrow only the needed clam elements, retaining native developer tools."""
    style = ttk.Style(root)
    for name, src in [
        ("Aja.field", "Combobox.field"),
        ("Aja.downarrow", "downarrow"),
        ("Aja.trough", "trough"),
        ("Aja.thumb", "thumb"),
    ]:
        if name not in style.element_names():
            style.element_create(name, "from", "clam", src)
    style.layout(
        "Aja.TCombobox",
        [
            ("Aja.downarrow", {"side": "right", "sticky": "ns"}),
            (
                "Aja.field",
                {
                    "sticky": "nswe",
                    "children": [
                        (
                            "Combobox.padding",
                            {
                                "sticky": "nswe",
                                "children": [("Combobox.textarea", {"sticky": "nswe"})],
                            },
                        )
                    ],
                },
            ),
        ],
    )
    style.configure(
        "Aja.TCombobox",
        fieldbackground="#ffedc5",
        foreground=INK,
        background=TINT,
        bordercolor=LINE,
        lightcolor=TINT,
        darkcolor=LINE,
        arrowcolor=GREEN,
        arrowsize=23,
        padding=(8, 5),
        selectbackground="#ffedc5",
        selectforeground=INK,
    )
    style.map(
        "Aja.TCombobox",
        fieldbackground=[("readonly", "#ffedc5")],
        foreground=[("readonly", INK)],
        selectforeground=[("readonly", INK)],
        selectbackground=[("readonly", "#ffedc5")],
        background=[("active", "#ecc48c")],
        bordercolor=[("focus", GOLD)],
    )
    for key, color in [
        ("background", CARD),
        ("foreground", INK),
        ("selectBackground", GREEN),
        ("selectForeground", CARD),
        ("font", (FONT, -14)),
    ]:
        root.option_add("*TCombobox*Listbox." + key, color)
    style.layout(
        "Aja.Vertical.TScrollbar",
        [
            (
                "Aja.trough",
                {
                    "sticky": "ns",
                    "children": [("Aja.thumb", {"sticky": "nswe", "unit": "1"})],
                },
            )
        ],
    )
    style.configure(
        "Aja.Vertical.TScrollbar",
        troughcolor=TINT,
        background="#be8855",
        lightcolor=LINE,
        darkcolor=LINE,
        bordercolor=LINE,
        arrowsize=11,
        width=11,
    )
    style.map("Aja.Vertical.TScrollbar", background=[("active", GOLD)])
