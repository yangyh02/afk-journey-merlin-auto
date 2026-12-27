"""Illustrated windows for the daily catalog and individual task settings."""

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from merlin.ui.chapters import sky
from merlin.ui.guild_art import frame_and_dust, spark

ART = Path(__file__).with_name("art")
PALETTES = {
    "mail": ("#351d31", "#642239", "#a34845"),
    "friends": ("#0d2831", "#16494a", "#577961"),
    "trial": ("#121836", "#252959", "#685679"),
}
GOLD, PALE = "#dbab66", "#ffe7ac"


@lru_cache(maxsize=3)
def illustration(key):
    with Image.open(ART / f"{key}.jpg") as source:
        return source.convert("RGB")


def hanging_star(draw, x, y, length, size):
    draw.line((x, y, x, y + length), fill="#b68b5c", width=1)
    spark(draw, x, y + length, size, PALE)


def crest_layout(height):
    """Badge center, diameter and title baseline in desktop pixels."""
    cy = min(height * 0.18, 111)
    size = min(88, max(60, int(height * 0.17)))
    return cy, size, cy + size // 2 + 31


def portrait(w, h, key):
    start, middle, end = PALETTES[key]
    room = sky(w, h, [(0, start), (0.42, middle), (1, end)])
    draw = ImageDraw.Draw(room)
    # The cover's title sits below the crest. Keep the focus of the painting
    # below its divider at every supported window height.
    badge, size, title = crest_layout(h // 2)
    cy, diameter = badge * 2, size * 2
    divider = (title + 58) * 2
    for r in (diameter * 0.55, diameter * 0.60):
        draw.ellipse((w / 2 - r, cy - r, w / 2 + r, cy + r), outline="#ab855b", width=1)
    for sign in (-1, 1):
        spark(draw, w / 2 + sign * diameter * 0.60, cy, 11, PALE)
        for dx, length in ((30, 0.87), (53, 0.55)):
            hanging_star(draw, w / 2 + sign * (w / 2 - dx), 12, cy * length, 9)
    height = round(min(w * 1.36, h - divider + min(28, w * 0.08), h))
    if height < 1:
        return room
    image = ImageOps.fit(
        illustration(key), (w, height), Image.Resampling.LANCZOS, centering=(0.5, 0.45)
    )
    fade = Image.new("L", (1, height))
    ramp = max(1, min(height * 0.28, 0.24 * w))
    fade.putdata([round(255 * min(1, y / ramp) ** 1.4) for y in range(height)])
    room.paste(image, (0, h - height), fade.resize(image.size))
    return room


def catalog(w, h):
    room = sky(w, h, [(0, "#301f38"), (0.55, "#653145"), (1, "#331e2e")])
    draw = ImageDraw.Draw(room)
    # A sweep of celestial lines ties the heading to three gilded arches.
    start = min(w * 0.58, max(586, w * 0.32))
    slot = (w - start - 0.015 * w) / 3
    width = max(12, round(slot * 0.88))
    for offset in (0, 12, 56):
        draw.arc(
            (-0.38 * w, h * 0.73 + offset, w * 0.77, h * 1.7 + offset),
            197,
            340,
            fill="#ac6956",
            width=2,
        )
    for x, y, size in ((0.15, 0.75, 13), (0.32, 0.73, 8), (0.65, 0.76, 16)):
        spark(draw, x * start, y * h, size, GOLD)
    for i, key in enumerate(PALETTES):
        cx = round(start + (i + 0.5) * slot)
        height = max(
            20,
            round(
                min(h * (0.86 if i == 1 else 0.76), width * (1.62 if i == 1 else 1.44))
            ),
        )
        x, y = cx - width // 2, (h - height) // 2
        radius = min(width // 2, round(height * 0.30))
        for inset, color in ((-8, "#8f6051"), (-3, GOLD), (0, "#382036")):
            draw.rounded_rectangle(
                (x + inset, y + inset, x + width - inset, y + height - inset),
                radius - inset,
                fill=color,
            )
        mask = Image.new("L", (width, height))
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, width - 1, height - 1), radius, fill=255
        )
        image = ImageOps.fit(
            illustration(key),
            (width, height),
            Image.Resampling.LANCZOS,
            centering=(0.5, 0.45),
        )
        room.paste(image, (x, y), mask)
        draw.rounded_rectangle(
            (x + 6, y + 6, x + width - 7, y + height - 7),
            max(1, radius - 6),
            outline="#f4cc8d",
            width=2,
        )
        for edge, sign in ((y, -1), (y + height, 1)):
            hanging_star(
                draw,
                cx,
                12 if sign < 0 else h - 12,
                edge - (12 if sign < 0 else h - 12),
                14,
            )
    return room


@lru_cache(maxsize=6)
def daily_cover(width, height, key=None):
    w, h = width * 2, height * 2
    room = portrait(w, h, key) if key else catalog(w, h)
    frame_and_dust(room, key is not None)
    return room.resize((width, height), Image.Resampling.LANCZOS)
