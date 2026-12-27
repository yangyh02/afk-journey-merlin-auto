"""Small fixed templates used by both hall recognition and card localization."""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).parent / "models" / "warehouse_layout.npz"
BOXES = {
    "共鸣之手": (36, 214, 90, 25),
    "共鸣骑士": (36, 475, 90, 24),
    "退出": (33, 1199, 60, 51),
}


def extract(reference):
    source = cv2.imdecode(
        np.frombuffer(reference.read_bytes(), np.uint8), cv2.IMREAD_COLOR
    )
    if source is None or source.shape[:2] != (1280, 720):
        raise ValueError("英雄厅堂标定图应为 720×1280")
    gray = cv2.cvtColor(source, cv2.COLOR_BGR2GRAY)
    return {
        **{
            name: source[y : y + h, x : x + w].copy()
            for name, (x, y, w, h) in BOXES.items()
        },
        "large": np.stack([gray[398:417, x : x + 19] for x in (126, 260, 395)]),
        "small": np.stack(
            [gray[633:651, x : x + 16] for x in (119, 228, 338, 447, 557, 666)]
        ),
    }


@lru_cache(maxsize=1)
def layout():
    if not MODEL.is_file():
        raise ValueError("缺少英雄厅堂识别模板 warehouse_layout.npz")
    with np.load(MODEL, allow_pickle=False) as data:
        return dict(data)
