"""CPU retrieval with MobileNet features. Independent of the training runtime."""

from pathlib import Path
import numpy as np
import cv2

ENCODER = Path(__file__).resolve().parent / "models" / "hero_encoder.onnx"


def portrait(card):
    # Keep hair, eyes and the lower face. Avoid the level text and frame.
    scaled = cv2.resize(card, (128, 176), interpolation=cv2.INTER_LINEAR)
    return scaled[36:132, 16:112, ::-1].copy()


def inputs(images):
    x = np.stack(images).astype(np.float32) / 255
    x = (x - np.float32([0.485, 0.456, 0.406])) / np.float32([0.229, 0.224, 0.225])
    return np.ascontiguousarray(x.transpose(0, 3, 1, 2))


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-8)


def needs_review(ranks):
    if len(ranks) < 2:
        return True
    return ranks[0][1] < 0.85 or ranks[0][1] - ranks[1][1] < 0.02


class MetricClassifier:
    def __init__(self, *, gallery):
        path = ENCODER
        data = np.frombuffer(path.read_bytes(), dtype=np.uint8)
        self.net = cv2.dnn.readNetFromONNX(data)
        with np.load(gallery, allow_pickle=False) as bank:
            self.mean = bank["mean"]
            raw = bank["raw"]
            names = bank["names"]
        if (
            raw.shape != (names.size, 1728)
            or not names.size
            or self.mean.shape != (1728,)
            or not np.isfinite(raw).all()
            or not np.isfinite(self.mean).all()
        ):
            raise ValueError("网络特征库不匹配")
        self.labels, idx = np.unique(names, return_inverse=True)
        self.index = idx.ravel()
        self.gallery = self.transform(raw)

    def transform(self, x):
        z = x - self.mean
        return np.ascontiguousarray(unit(z), dtype=np.float32)

    def rank_batch(self, cards):
        if not cards:
            return []
        self.net.setInput(inputs([portrait(c) for c in cards]))
        v = self.transform(self.net.forward().reshape(len(cards), -1))
        sim = cv2.gemm(v, self.gallery, 1, None, 0, flags=cv2.GEMM_2_T)
        ranked = []
        for row in sim:
            scores = np.full(len(self.labels), -np.inf)
            np.maximum.at(scores, self.index, row)
            ranked.append(
                [
                    (str(self.labels[i]), float(scores[i]))
                    for i in (-scores).argsort()[:2]
                ]
            )
        return ranked
