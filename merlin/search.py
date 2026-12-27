"""Coarse-to-fine search in the annotated region, with full-color verification."""

import cv2


# A small pyramid covers UI scale drift after global screen normalization.
SCALES = (
    (1.0, 1.0),
    (0.96, 0.96),
    (1.04, 1.04),
    (0.92, 0.92),
    (1.08, 1.08),
    (1.0, 0.92),
    (1.0, 1.08),
    (1.0, 1.16),
    (1.0, 0.86),
    (0.95, 1.0),
    (1.05, 1.0),
)


def intersect(a, b):
    x = max(a[0], b[0])
    y = max(a[1], b[1])
    return x, y, min(a[0] + a[2], b[0] + b[2]) - x, min(a[1] + a[3], b[1] + b[3]) - y


def nearby(box, radius):
    x, y, w, h = box
    return x - radius, y - radius, w + 2 * radius, h + 2 * radius


def peak(src, template, rect):
    x, y, w, h = rect
    th, tw = template.shape[:2]
    if w < tw or h < th:
        return -1.0, None
    result = cv2.matchTemplate(
        src[y : y + h, x : x + w], template, cv2.TM_CCOEFF_NORMED
    )
    _, score, _, (dx, dy) = cv2.minMaxLoc(result)
    return score, (x + dx, y + dy, tw, th)


def half(gray):
    return cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)


class Pyramid:
    def __init__(self, frame):
        self.frame = frame
        self.gray = None
        self.small = None

    def locate(self, template, roi, predicted, threshold, *, wide=True, scales=True):
        if self.small is None:
            self.gray = cv2.cvtColor(self.frame, cv2.COLOR_BGR2GRAY)
            self.small = half(self.gray)
        bounds = intersect(roi, (0, 0, self.frame.shape[1], self.frame.shape[0]))
        near = intersect(bounds, nearby(predicted, 104))
        th, tw = template.shape[:2]
        if min(tw, th) < 8:
            return -1.0, None
        mono = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
        if mono.std() < 4:
            return -1.0, None
        best = (-1.0, None)

        def coarse(t, region):
            x, y, w, h = region
            return peak(self.small, half(t), (x // 2, y // 2, w // 2, h // 2))

        def verify(pos, w, h):
            nonlocal best
            if not pos:
                return
            x, y = pos[0] * 2, pos[1] * 2
            color = template if (tw, th) == (w, h) else cv2.resize(template, (w, h))
            result = peak(self.frame, color, intersect(bounds, nearby((x, y, w, h), 6)))
            if result[0] > best[0]:
                best = result

        evidence = -1
        for region in [near, bounds] if wide and near != bounds else [near]:
            score, pos = coarse(mono, region)
            evidence = max(evidence, score)
            if score >= 0.42:
                verify(pos, tw, th)
                if best[0] >= threshold:
                    return best
        if not scales or evidence < 0.32:
            return best
        # Rank in grayscale and only verify the two strongest candidate sizes.
        candidates = []
        for sx, sy in SCALES[1:]:
            w, h = round(tw * sx), round(th * sy)
            score, pos = coarse(cv2.resize(mono, (w, h)), bounds if wide else near)
            if pos and score >= 0.46:
                candidates.append((score, pos, w, h))
        for _, pos, w, h in sorted(candidates, reverse=True)[:2]:
            verify(pos, w, h)
        return best
