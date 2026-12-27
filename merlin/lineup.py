"""Two independent identity rankings for the five slots of a confirmed lineup."""

from zipfile import BadZipFile

import cv2
import numpy as np

from merlin.metric import MetricClassifier, needs_review
from merlin.roster_data import IDS
from merlin.shape import ShapeClassifier, active_bank
from recognition import Hit, crop, lineup_cards, measure_border


def resolve(shape, neural):
    """Compare ranks within each model. Scores from different models aren't interchangeable."""
    strong_shape = not needs_review(shape)
    name, score = shape[0]
    if not neural:
        return (name if strong_shape else None), score, 0.85
    other, similarity = neural[0]
    strong_net = similarity >= 0.40 and similarity - neural[1][1] >= 0.08
    if name == other:
        if strong_shape:
            return name, score, 0.85
        if similarity >= 0.32:
            return name, similarity, 0.32
    elif strong_shape and not strong_net:
        return name, score, 0.85
    elif strong_net and not strong_shape:
        return other, similarity, 0.40
    # Two contradictory strong matches or two weak matches are not proof of identity.
    return None, score, 0.85


MODEL_ERRORS = (OSError, ValueError, KeyError, EOFError, BadZipFile, cv2.error)


class LineupMatcher:
    def __init__(self, legacy, log):
        self.log = log
        self.legacy = legacy
        self.shape = self.network = None
        self.cache = None

    def load(self):
        bank = active_bank()
        try:
            self.shape = ShapeClassifier(bank)
            model = MetricClassifier(gallery=bank)
            if not np.array_equal(model.labels, self.shape.labels):
                raise ValueError("两个角色库的名单不一致")
            self.network = model
        except MODEL_ERRORS as exc:
            fallback = "轮廓识别" if self.shape is not None else "旧版模板"
            self.log(f"双路识别不可用，使用{fallback} · {exc}")
        return self

    def recognize(self, frame, lineup):
        key = lineup, crop(frame, lineup).tobytes()
        if self.cache is not None and key == self.cache[0]:
            return self.cache[1]
        if self.shape is None:
            return self.legacy.recognize(frame, lineup)
        boxes = lineup_cards(lineup)
        cards = [crop(frame, box) for box in boxes]
        ranks = [self.shape.rank(card) for card in cards]
        neural = [None] * len(cards)
        if self.network is not None:
            try:
                neural = self.network.rank_batch(cards)
            except MODEL_ERRORS as exc:
                self.network = None
                self.log(f"网络推理失败，使用轮廓识别 · {exc}")
        results = []
        for i, (a, b) in enumerate(zip(ranks, neural)):
            name, score, threshold = resolve(a, b)
            hero = IDS.get(name)
            results.append(
                Hit(
                    f"{i + 1}. {name or '未知'}",
                    score,
                    threshold,
                    boxes[i],
                    ("角色",),
                    hero,
                    measure_border(cards[i]),
                )
            )
        self.cache = key, results
        return results
