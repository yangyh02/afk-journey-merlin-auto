"""Only the left and right rims of a warehouse card are used for level inference."""

from pathlib import Path
import cv2
import numpy as np

MODEL = Path(__file__).resolve().parent / "models" / "warehouse_rim.onnx"


def rim_input(card):
    # Align the two sizes of warehouse cards, excluding stars, face and level text.
    im = cv2.resize(card, (110, 154), interpolation=cv2.INTER_AREA)
    sides = im[30:110]
    pair = np.concatenate([sides[:, :18], sides[:, :-19:-1]], axis=2)
    return np.ascontiguousarray(pair.transpose(2, 0, 1), dtype=np.float32) / 127.5 - 1


class RimClassifier:
    def __init__(self, path=MODEL):
        # Some Windows OpenCV builds cannot open a non-ASCII installation path.
        data = np.frombuffer(Path(path).read_bytes(), dtype=np.uint8)
        self.net = cv2.dnn.readNetFromONNX(data)

    def score(self, card):
        self.net.setInput(rim_input(card)[None])
        return float(self.net.forward().item())

    def classify(self, card):
        score = self.score(card)
        if score >= 0.8:
            return "高"
        if score <= 0.2:
            return "低"
        return None
