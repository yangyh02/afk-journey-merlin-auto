"""Read the number between the diamond and 购买 on a verified arena dialog."""

from dataclasses import dataclass
from pathlib import Path
import re

import cv2
import numpy as np

from recognition import Box, crop, match_template


@dataclass(frozen=True)
class Price:
    amount: int | None
    box: Box | None = None
    score: float = 0.0
    reason: str = ""

    @property
    def label(self):
        return self.reason or f"门票消耗 {self.amount} 钻"


class TicketReader:
    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR

        # Fixed calibration from the verified 720x1280 free-ticket sample.
        # Diamond [597:629,259:293], 购买1 [594:629,313:405], 0 [593:632,293:313].
        # Never learn a new free price from an unlabelled dialog.
        with np.load(
            Path(__file__).parent / "models/arena_price.npz", allow_pickle=False
        ) as data:
            self.diamond, self.buy, self.zero = (
                data["diamond"],
                data["buy"],
                data["zero"],
            )
        self.ocr = RapidOCR(use_text_det=False, use_angle_cls=False).text_recognizer

    def read(self, frame):
        if frame.shape[:2] != (1280, 720):
            return Price(None, reason="购票分辨率不匹配")
        ds, (x, y, w, _) = match_template(frame, self.diamond, (95, 485, 320, 256))
        bs, (right, top, _, _) = match_template(
            frame, self.buy, (x + w + 12, y - 10, 180, 55)
        )
        if min(ds, bs) < 0.92 or abs(y - top - 3) > 2:
            return Price(None, reason="未确认钻石图标和购买文字")
        left = x + w
        width = right - left
        if not 16 <= width <= 86:
            return Price(None, reason="票价区域宽度异常")
        box = left, top - 1, width, 39
        digits = crop(frame, box)
        context = crop(frame, (left, top - 1, width + 51, 39))
        (number, score), (phrase, confidence) = self.ocr([digits, context])[0]
        number, phrase = number.strip(), phrase.replace(" ", "")
        # PP-OCRv3 averages a trailing blank into short numbers. Cross-check
        # against a longer crop, including the following two Chinese characters.
        if (
            not re.fullmatch(r"0|[1-9][0-9]{0,3}", number)
            or phrase != number + "购买"
            or not confidence >= 0.68
            or not score >= (0.40 if len(number) == 1 else 0.55)
            or abs(width - (2 + 18 * len(number))) > 4
        ):
            return Price(None, box, reason="票价数字未通过交叉核对")
        if number == "0":
            # Even if both OCR reads drop a leading digit, a wider field or a
            # different glyph cannot authorize a purchase.
            glyph = cv2.resize(digits, (20, 39))
            similarity = cv2.matchTemplate(
                glyph, self.zero, cv2.TM_CCOEFF_NORMED
            ).item()
            if not similarity >= 0.95 or abs(width - 20) > 2:
                return Price(None, box, reason="未确认免费票的零字形")
        return Price(int(number), box, float(confidence))
