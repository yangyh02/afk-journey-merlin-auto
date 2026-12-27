"""Map portrait captures and input through the same reference coordinates."""

from dataclasses import dataclass

import cv2
import numpy as np

WIDTH, HEIGHT = 720, 1280


def supported(width, height):
    return width >= 540 and 1.25 <= height / width <= 2.5


def _resize(src, width, height):
    h, w = src.shape[:2]
    if (h, w) == (height, width):
        return src
    return cv2.resize(
        src,
        (width, height),
        interpolation=(
            cv2.INTER_AREA if w >= width and h >= height else cv2.INTER_LINEAR
        ),
    )


@dataclass(frozen=True)
class Viewport:
    left: int = 0
    top: int = 0
    width: int = WIDTH
    height: int = HEIGHT
    # Extra rows at the reference width. Compress the two intervening gaps
    # continuously instead of cutting rows out of controls near a fixed seam.
    extra: int = 0
    bands: tuple = (222, 238, 1004, 1020)

    def _rows(self):
        a, b, c, d = self.bands
        mid = self.extra // 2
        return (
            (0, a, 0, a),
            (a, b, a, b + mid),
            (b, c, b + mid, c + mid),
            (c, d, c + mid, d + self.extra),
            (d, HEIGHT, d + self.extra, HEIGHT + self.extra),
        )

    def point(self, x, y):
        if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            raise ValueError("操作位置超出游戏画面")
        # cv2.resize samples pixel centers, including in each transition band.
        row = y + 0.5
        if self.extra:
            for a, b, u, v in self._rows():
                if a <= y < b:
                    row = u + (row - a) * (v - u) / (b - a)
                    break
        px = int((x + 0.5) * self.width / WIDTH)
        py = int(row * self.height / (HEIGHT + self.extra))
        return self.left + min(self.width - 1, px), self.top + min(self.height - 1, py)

    def image(self, frame):
        if self == Viewport() and frame.shape[:2] == (HEIGHT, WIDTH):
            return frame
        src = frame[
            self.top : self.top + self.height, self.left : self.left + self.width
        ]
        out = _resize(src, WIDTH, HEIGHT + self.extra)
        if not self.extra:
            return out
        return np.concatenate(
            [_resize(out[u:v], WIDTH, b - a) for a, b, u, v in self._rows() if b > a]
        )


def _transition(low, high, preferred):
    """Leave space for entire annotated buttons on either side of a gap."""
    if low >= high:
        return None
    width = min(16, high - low)
    start = max(low, min(high - width, preferred))
    return start, start + width


def _black_bars(frame, centered):
    """Allow unequal black bars when the remaining area matches the 9:16 aspect."""
    h, w = frame.shape[:2]
    vertical = centered.height < h
    margin = h - centered.height if vertical else w - centered.width
    if margin < 2:
        return None
    # Fast path for borderless games. Only search the outer strips.
    lines = frame if vertical else np.swapaxes(frame, 0, 1)
    if lines[0].max() > 8 and lines[-1].max() > 8:
        return None
    first = np.flatnonzero(lines[: margin + 1].max(axis=(1, 2)) > 8)
    last = np.flatnonzero(lines[-1 : -margin - 2 : -1].max(axis=(1, 2)) > 8)
    if not len(first) or not len(last) or abs(int(first[0] + last[0]) - margin) > 2:
        return None
    before = min(margin, int(first[0]))
    return Viewport(
        0 if vertical else before,
        before if vertical else 0,
        centered.width,
        centered.height,
    )


class ScreenMapper:
    """Choose between scaled, centered and edge-anchored layouts from UI evidence."""

    def __init__(self, examples):
        self.markers = []
        self.cache = {}
        for _, size, items in examples:
            if size != (WIDTH, HEIGHT):
                continue
            for item, roles, template in items:
                if template is None or min(template.shape[:2]) < 10:
                    continue
                x, y, w, h = item["box"]
                if not {"场景锚点", "操作按钮", "状态"}.intersection(roles):
                    continue
                # Small textured central patches are sufficient for layout selection.
                tw, th = min(w, 60), min(h, 32)
                x0, y0 = (w - tw) // 2, (h - th) // 2
                part = cv2.cvtColor(
                    template[y0 : y0 + th, x0 : x0 + tw], cv2.COLOR_BGR2GRAY
                )
                if part.std() >= 18:
                    self.markers.append((x + x0, y + y0, part, y, y + h))

    def _evidence(self, gray, offset=0, *, edges=False):
        # Deduplicate the same control repeated across multiple labels/screens.
        matches = {}
        for x, y, t, top, end in self.markers:
            h, w = t.shape
            row = y if edges and end < HEIGHT // 2 else y + offset
            patch = gray[max(0, row - 4) : row + h + 4, max(0, x - 4) : x + w + 4]
            if patch.shape[0] < h or patch.shape[1] < w:
                continue
            value = cv2.minMaxLoc(cv2.matchTemplate(patch, t, cv2.TM_CCOEFF_NORMED))[1]
            if value >= 0.76:
                key = ((x + w // 2) // 24, (y + h // 2) // 24)
                if key not in matches or value > matches[key][0]:
                    matches[key] = (value, top, end)
        return matches

    @staticmethod
    def _score(found):
        return sum(sorted((s for s, _, _ in found.values()), reverse=True)[:6])

    def score(self, image):
        return self._score(self._evidence(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)))

    def _tall_layouts(self, frame, extra, centered):
        h, w = frame.shape[:2]
        gray = cv2.cvtColor(_resize(frame, WIDTH, HEIGHT + extra), cv2.COLOR_BGR2GRAY)
        # Measure top, center and bottom offsets separately. Preserve every
        # observed control in its original scale, including its outer edges.
        middle = self._evidence(gray, extra // 2)
        yield centered, self._score(middle)
        pinned = {}
        upper, lower = [], []
        for k, (s, y, bottom) in self._evidence(gray, extra, edges=True).items():
            if s <= middle.get(k, (0,))[0]:
                continue
            if bottom < HEIGHT // 2:
                upper.append(bottom)
            elif y > HEIGHT // 2:
                lower.append(y)
            else:
                continue
            middle.pop(k, None)
            pinned[k] = (s, y, bottom)
        if not upper and not lower:
            return
        start = min((y for _, y, _ in middle.values()), default=HEIGHT // 2)
        end = max((bottom for _, _, bottom in middle.values()), default=HEIGHT // 2)
        top = _transition(max(upper, default=0), min(HEIGHT // 2, start), 222)
        bottom = _transition(max(HEIGHT // 2, end), min(lower, default=HEIGHT), 1004)
        if top and bottom:
            yield (
                Viewport(0, 0, w, h, extra, top + bottom),
                self._score(middle | pinned),
            )

    def prepare(self, frame):
        h, w = frame.shape[:2]
        if not supported(w, h):
            raise ValueError(f"需要竖屏游戏画面，当前 {w} × {h}，建议 720 × 1280")
        full = Viewport(0, 0, w, h)
        if abs(h - w * HEIGHT / WIDTH) <= 2:
            return full.image(frame), full
        width, height = (
            min(w, round(h * WIDTH / HEIGHT)),
            min(h, round(w * HEIGHT / WIDTH)),
        )
        centered = Viewport((w - width) // 2, (h - height) // 2, width, height)
        bars = _black_bars(frame, centered)
        if bars:
            return bars.image(frame), bars
        full_image = full.image(frame)
        options = [(full, self.score(full_image))]
        extra = round(h * WIDTH / w) - HEIGHT
        if extra > 0:
            options.extend(self._tall_layouts(frame, extra, centered))
        else:
            options.append((centered, self.score(centered.image(frame))))
        # A modal may use a different layout from the page behind it. A cached
        # layout should only resolve ties, never outrank stronger evidence.
        cached = self.cache.get((w, h))
        view, score = max(options, key=lambda pair: (pair[1], pair[0] == cached))
        if score >= 1.5:
            self.cache[w, h] = view
        return (full_image if view == full else view.image(frame)), view
