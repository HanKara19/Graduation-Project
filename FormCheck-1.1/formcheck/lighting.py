"""Lighting check for the live camera (FormCheck 1.3).

Two common recording problems make pose estimation unreliable: a picture that is too
dark, and back light (a bright window behind the person, who then appears dark).
Measured on a small grey copy of the frame; guidance only, it never blocks a set.

Prototype thresholds on 0-255 grey values, not validated on recordings.
"""
from __future__ import annotations

import math
from collections import deque
from statistics import median
from typing import Dict, Optional

import cv2
import numpy as np

DARK_MEAN = 55          # mean grey value below this: too dark
BRIGHT_SHARE = 0.15     # share of near-white pixels that suggests a window / lamp in the picture
PERSON_GAP = 40         # person this much darker than the whole picture: back light
VIS = 0.5


def assess(img, landmarks: Optional[Dict] = None) -> Dict:
    h, w = img.shape[:2]
    small = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img, (96, 54),
                       interpolation=cv2.INTER_AREA)
    mean = float(small.mean())
    bright = float((small >= 245).mean())
    person = None
    pts = [(p[0], p[1]) for p in (landmarks or {}).values()
           if p is not None and len(p) >= 3 and p[2] >= VIS and all(math.isfinite(v) for v in p[:2])]
    if len(pts) >= 4 and w and h:
        xs = [min(95, max(0, int(x / w * 96))) for x, _ in pts]
        ys = [min(53, max(0, int(y / h * 54))) for _, y in pts]
        x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
        if (x1 - x0) * (y1 - y0) >= 4:
            person = float(small[y0:y1, x0:x1].mean())
    if mean < DARK_MEAN:
        level = "dark"
    elif bright >= BRIGHT_SHARE and (person is None or mean - person >= PERSON_GAP or person < DARK_MEAN):
        level = "backlit"
    else:
        level = "ok"
    return {"level": level, "mean": round(mean, 1), "bright_share": round(bright, 3),
            "person_mean": None if person is None else round(person, 1)}


class LightingMeter:
    """Most frequent level over the last few checks, so one frame does not flip the message."""

    def __init__(self, every: int = 5, window: int = 9):
        self.every, self.n = every, 0
        self.recent = deque(maxlen=window)
        self.counts = {"ok": 0, "dark": 0, "backlit": 0}
        self.last: Optional[Dict] = None

    def update(self, img, landmarks=None) -> None:
        self.n += 1
        if self.n % self.every != 1 and self.every > 1:
            return
        a = assess(img, landmarks)
        self.recent.append(a)
        self.counts[a["level"]] += 1
        self.last = a

    def status(self) -> Optional[Dict]:
        if not self.recent:
            return None
        levels = [a["level"] for a in self.recent]
        level = max(("ok", "dark", "backlit"), key=lambda l: (levels.count(l), l == "ok"))
        return {"level": level, "mean": round(median(a["mean"] for a in self.recent), 1)}

    def summary(self) -> Dict:
        total = sum(self.counts.values())
        return {"checks": total, **({f"{k}_share": round(v / total, 3) for k, v in self.counts.items()} if total else {})}
