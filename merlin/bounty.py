"""Read the scrolling three-column guild board on 720×1280 MuMu frames."""

import re
from dataclasses import dataclass

import cv2
import numpy as np

from recognition import Hit, Box, crop, read_image, match_template

SIZE = (720, 1280)


@dataclass(frozen=True)
class Card:
    level: int | None
    joined: bool
    remaining: int | None
    box: Box

    @property
    def readable(self):
        return self.joined or (self.remaining is not None and self.level is not None)


@dataclass(frozen=True)
class Board:
    cards: tuple[Card, ...]
    searches: int | None

    @property
    def remaining(self):
        counts = {c.remaining for c in self.cards if c.remaining is not None}
        return next(iter(counts)) if len(counts) == 1 else None

    def best(self, minimum):
        if not self.remaining or any(not c.readable for c in self.cards):
            return None
        return max(
            (c for c in self.cards if not c.joined and c.level >= minimum),
            key=lambda c: c.level,
            default=None,
        )

    def matches(self, other):
        return (
            isinstance(other, Board)
            and self.searches == other.searches
            and len(self.cards) == len(other.cards)
            and all(
                (a.level, a.joined, a.remaining) == (b.level, b.joined, b.remaining)
                and max(abs(x - y) for x, y in zip(a.box, b.box)) <= 4
                for a, b in zip(self.cards, other.cards)
            )
        )


def green(image):
    b, g, r = cv2.split(image.astype(np.int16))
    return ((g - r > 20) & (g - b > 20)).mean() > 0.40


class BountyReader:
    def __init__(self, specs, counter_icon=None):
        self.counter_icon = counter_icon

        def reference(name):
            if (SIZE, name) not in specs:
                raise ValueError(f"缺少狩猎悬赏标注 · {name}")
            spec, path = specs[SIZE, name][0]
            return spec["box"], read_image(path / spec["file"])

        # Keep only 等级 from the middle, nearly horizontal example.
        _, sample = reference("悬赏等级2")
        self.marker = cv2.cvtColor(sample[10:31, 3:41], cv2.COLOR_BGR2GRAY)
        self.markers, self.offset = self.calibrate(specs)
        _, count = reference("搜寻精怪次数")
        self.suffix = cv2.cvtColor(count[7:29, 47:79], cv2.COLOR_BGR2GRAY)
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise RuntimeError("悬赏识别需要 rapidocr-onnxruntime 1.2.3") from exc
        self.ocr = RapidOCR(use_text_det=False, use_angle_cls=False).text_recognizer
        # A green 0/3 button still consumes a tap. Use labeled zero examples as
        # an independent veto, including when another card was misread by OCR.
        self.empty = []
        examples = [
            read_image(path / spec["file"])
            for (size, name), samples in specs.items()
            if size == SIZE and name.startswith("加入次数")
            for spec, path in samples
        ]
        if examples:
            for image, (text, score) in zip(examples, self.ocr(examples)[0]):
                if text.strip() == "加入0/3" and score >= 0.70:
                    h, w = image.shape[:2]
                    self.empty.append(
                        image[h // 2 - 14 : h // 2 + 14, w // 2 - 6 : w // 2 + 33]
                    )

    def calibrate(self, specs):
        """Align all marked levels to the same glyphs, then pair by position within each screenshot."""
        markers, offsets = [self.marker], []
        for (size, name), samples in specs.items():
            if size != SIZE or not name.startswith("悬赏等级"):
                continue
            for spec, path in samples:
                x, y, w, h = spec["box"]
                gray = cv2.cvtColor(read_image(path / spec["file"]), cv2.COLOR_BGR2GRAY)
                score, local = match_template(gray, self.marker, (0, 0, w, h))
                if not local or score < 0.60:
                    continue
                if score < 0.96:
                    markers.append(crop(gray, local).copy())
                mx, my = x + local[0], y + local[1]
                for (dims, tag), buttons in specs.items():
                    if dims != SIZE or not tag.startswith(("加入次数", "已加入")):
                        continue
                    for button, source in buttons:
                        if source != path:
                            continue
                        bx, by, bw, bh = button["box"]
                        dx, dy = bx + bw // 2 - mx, by + bh // 2 - my
                        if 25 < dx < 95 and 95 < dy < 160:
                            offsets.append((dx, dy))
        offset = tuple(map(int, np.median(offsets, axis=0))) if offsets else (61, 130)
        return markers, offset

    def locations(self, gray):
        # Find the word 等级 anywhere. The annotated boxes supply examples,
        # not fixed screen coordinates. Only complete level/button pairs count.
        scores = cv2.matchTemplate(gray, self.marker, cv2.TM_CCOEFF_NORMED)
        kernel = np.ones((31, 31), np.uint8)
        # Fall back to the other tilt angles when the first pass misses posters.
        if (
            np.count_nonzero((scores >= 0.61) & (scores == cv2.dilate(scores, kernel)))
            < 6
        ):
            for marker in self.markers[1:]:
                np.maximum(
                    scores,
                    cv2.matchTemplate(gray, marker, cv2.TM_CCOEFF_NORMED),
                    out=scores,
                )
        peaks = (scores >= 0.61) & (scores == cv2.dilate(scores, kernel))
        dx, dy = self.offset
        points = [
            (int(x), int(y))
            for y, x in zip(*np.where(peaks))
            if max(5, 50 - dx) <= x <= gray.shape[1] - max(66, dx + 50)
            and 5 <= y <= gray.shape[0] - dy - 27
        ]
        # Within one row the cards have slightly different tilt angles.
        return sorted(
            points, key=lambda p: (sum(y < p[1] - 40 for _, y in points), p[0])
        )

    def button_box(self, frame, x, y):
        # Center the text under this particular level, accounting for poster tilt.
        dx, dy = self.offset
        left, top = x + dx - 50, y + dy - 30
        ink = frame[top : top + 57, left : left + 100].min(axis=2)
        rows = np.nonzero(ink > 220)[0]
        offset = int(np.median(rows)) if len(rows) >= 30 else 30
        return left, min(frame.shape[0] - 33, top + offset - 17), 100, 33

    def read(self, frame):
        if frame.shape[:2] != SIZE[::-1]:
            raise ValueError("狩猎悬赏目前支持 720×1280 竖屏")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        points = self.locations(gray)
        # When full the countdown vanishes and the counter can move horizontally.
        score, (sx, sy, _, _) = match_template(
            gray, self.suffix, (24, 3, SIZE[0] - 26, SIZE[1] - 11)
        )
        # A single digit moves the ticket icon into a two-digit crop.
        leading = frame[sy : sy + 22, sx - 21 : sx - 14].min(axis=2)
        digits_width = 24 if np.count_nonzero(leading > 210) >= 4 else 14
        count_box = (sx - digits_width, sy - 3, digits_width + 34, 26)
        top_box = (600, 11, 43, 28)
        if self.counter_icon is not None:
            quality, marker = match_template(
                frame, self.counter_icon, (365, 0, 250, 156)
            )
            if marker and quality >= 0.85:
                top_box = (marker[0] + 81, marker[1], 43, 28)
        boxes = [count_box, top_box]
        for x, y in points:
            boxes.extend([(x - 5, y - 5, 71, 30), self.button_box(frame, x, y)])
        readings, _ = self.ocr([crop(frame, b) for b in boxes])
        results = [
            (t.replace(" ", "").replace("／", "/"), float(s)) for t, s in readings
        ]
        (count, conf), (top, top_conf) = results[:2]
        searches = None
        # PP-OCRv3 averages in a trailing blank on one-character inputs.
        if (
            score >= 0.75
            and conf >= 0.60
            and top_conf >= (0.40 if len(top) == 1 else 0.50)
            and re.fullmatch(r"([0-9]|1[0-9]|2[0-4])/24", count)
            and top == count.split("/")[0]
        ):
            searches = int(top)
        hits = [
            Hit(
                f"搜寻 {searches if searches is not None else '?'}/24",
                min(conf, score) if searches is not None else 0,
                0.60,
                count_box,
                ("数据区域",),
            )
        ]
        cards = []
        for i in range(2, len(results), 2):
            (level_text, ls), (label, bs) = results[i : i + 2]
            level = re.fullmatch(r"等级([1-9][0-9]{0,2})", level_text)
            number = int(level[1]) if level and ls >= 0.60 else None
            join = re.fullmatch(r"加入([0-3])/3", label)
            box = boxes[i + 1]
            joined = label == "已加入" and bs >= 0.60
            remaining = (
                int(join[1])
                if join and bs >= 0.65 and green(crop(frame, box))
                else None
            )
            if remaining and any(
                match_template(frame, t, (box[0] + 20, box[1] - 12, 80, 58))[0] >= 0.84
                for t in self.empty
            ):
                remaining = None
            cards.append(Card(number, joined, remaining, box))
            hits.extend(
                [
                    Hit(
                        level_text or "等级待确认",
                        ls if number else 0,
                        0.60,
                        boxes[i],
                        ("数据区域",),
                    ),
                    Hit(
                        label or "加入待确认",
                        bs if joined or remaining is not None else 0,
                        0.60 if joined else 0.65,
                        box,
                        ("状态",),
                    ),
                ]
            )
        return Board(tuple(cards), searches), hits
