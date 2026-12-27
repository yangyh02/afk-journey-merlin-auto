"""Read balances only on the main trial page, relative to each badge icon."""

from dataclasses import dataclass
import re
import unicodedata

import cv2

from recognition import match_template, relative_box


@dataclass(frozen=True)
class Badges:
    normal: int | None
    refined: int | None

    @property
    def label(self):
        return "普通徽记 {} · 精致徽记 {}".format(
            self.normal if self.normal is not None else "?",
            self.refined if self.refined is not None else "?",
        )


class TrialReader:
    def __init__(self, boxes, icons):
        from rapidocr_onnxruntime import RapidOCR

        self.boxes, self.icons = boxes, icons
        self.ocr = RapidOCR(use_text_det=False, use_angle_cls=False).text_recognizer

    def counter_inputs(self, frame, name):
        inputs = []
        if (
            name not in self.boxes
            or name not in self.icons
            or name + "图标" not in self.boxes
        ):
            return []
        ref = self.boxes[name + "图标"]
        score, box = match_template(
            frame, self.icons[name], (ref[0] - 100, 0, 225, 156)
        )
        if not box or score < 0.80:
            return []
        numbers = relative_box(self.boxes[name], ref, box, frame.shape[1::-1])
        if not numbers:
            return []
        self.locations[name] = numbers
        center = numbers[0] + numbers[2] // 2
        _, y, _, h = box
        mid = y + h // 2
        if not (
            17 <= mid <= frame.shape[0] - 17 and 45 <= center <= frame.shape[1] - 45
        ):
            return []
        gray = cv2.cvtColor(
            frame[mid - 17 : mid + 17, center - 45 : center + 45],
            cv2.COLOR_BGR2GRAY,
        )
        for threshold in (210, 235):
            mask = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)[1]
            x, y, w, h = cv2.boundingRect(mask)
            if not 10 <= h <= 32 or not 5 <= w <= 77:
                return []
            ink = 255 - mask[max(0, y - 1) : y + h + 1, max(0, x - 5) : x + w + 5]
            inputs.append(
                cv2.cvtColor(
                    cv2.copyMakeBorder(ink, 4, 4, 3, 3, cv2.BORDER_CONSTANT, value=255),
                    cv2.COLOR_GRAY2BGR,
                )
            )
        return inputs

    def read(self, frame):
        self.locations = {}
        inputs = []
        indexes = []
        for name in ("徽记", "精致徽记"):
            pair = self.counter_inputs(frame, name)
            indexes.append(len(inputs) if pair else None)
            inputs.extend(pair)
        results = self.ocr(inputs)[0] if inputs else []

        def agreed(index, pattern, minimum):
            readings = [
                unicodedata.normalize("NFKC", t).strip()
                for t, c in results[index : index + 2]
                if c >= minimum
            ]
            if (
                len(readings) == 2
                and readings[0] == readings[1]
                and re.fullmatch(pattern, readings[0])
            ):
                return readings[0]

        numbers = [
            agreed(i, r"[0-9]{1,3}", 0.30) if i is not None else None for i in indexes
        ]
        return Badges(*(int(n) if n else None for n in numbers))
