"""Portrait MuMu warehouse. Only propose names, never infer ownership from absence."""

from dataclasses import dataclass
import cv2
import numpy as np

from merlin.shape import ShapeClassifier, active_bank
from merlin.warehouse_rim import RimClassifier
from recognition import crop, read_image as read_image
from merlin.warehouse_layout import layout, extract


@dataclass
class Card:
    box: tuple
    name: str
    score: float
    second: str
    margin: float
    level: str | None

    @property
    def reliable(self):
        return self.score >= 0.85 and self.margin >= 0.02


class WarehouseScanner:
    def __init__(self, reference=None, bank=None):
        parts = layout() if reference is None else extract(reference)
        self.markers = [
            cv2.cvtColor(parts[name], cv2.COLOR_BGR2GRAY)
            for name in ("共鸣之手", "共鸣骑士")
        ]
        self.large, self.small = parts["large"], parts["small"]
        self.model = ShapeClassifier(bank or active_bank())
        self.rim = RimClassifier()

    def offset(self, frame):
        if frame.shape[:2] != (1280, 720):
            return None
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        shifts = []
        for y, marker in zip((214, 475), self.markers):
            score = cv2.matchTemplate(
                gray[y - 8 : y + 385, 20:147], marker, cv2.TM_CCOEFF_NORMED
            )
            _, peak, _, (_, dy) = cv2.minMaxLoc(score)
            if peak < 0.85:
                return None
            shifts.append(dy - 8)
        if abs(shifts[0] - shifts[1]) <= 3:
            return shifts[0]
        return None

    def is_warehouse(self, frame):
        return self.offset(frame) is not None

    def locate(self, frame):
        shift = self.offset(frame)
        if shift is None:
            return []
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        boxes = []
        for top, bottom, templates, dx, dy, w, h in [
            (244, 440, self.large, 102, 151, 134, 190),
            (505, 1033, self.small, 83, 123, 110, 154),
        ]:
            top += shift
            bottom = min(1033, bottom + shift)
            scores = np.maximum.reduce(
                [
                    cv2.matchTemplate(gray[top:bottom], t, cv2.TM_CCOEFF_NORMED)
                    for t in templates
                ]
            )
            peak = cv2.dilate(scores, np.ones((27, 41), np.uint8))
            for j, i in zip(*np.where((scores == peak) & (scores >= 0.65))):
                x, y = int(i) - dx, top + int(j) - dy
                if x >= 0 and x + w <= 720 and y >= top - 3 and y + h <= bottom + 8:
                    boxes.append((x, y, w, h))
        return sorted(boxes, key=lambda b: (b[1] // 6, b[0]))

    def identify(self, frame, box):
        card = crop(frame, box)
        (name, score), (second, next_score) = self.model.rank(card)
        return Card(
            box, name, score, second, score - next_score, self.rim.classify(card)
        )

    def scan(self, frame):
        return [self.identify(frame, box) for box in self.locate(frame)]
