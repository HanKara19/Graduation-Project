"""On-screen overlay: skeleton of the tracked side and a status panel."""

from __future__ import annotations

import math
from typing import Dict, Optional, Sequence, Tuple

import cv2
import numpy as np

BONES = [
    ("shoulder", "elbow"), ("elbow", "wrist"), ("shoulder", "hip"),
    ("hip", "knee"), ("knee", "ankle"),
]

# BGR colours
WHITE = (255, 255, 255)
INK = (25, 25, 25)
MUTED = (160, 160, 160)
ACCENT = (224, 125, 37)  # blue #257de0 in BGR
OK = (35, 172, 10)
WARN = (89, 138, 241)  # #f18a59 serious
BAD = (61, 60, 220)  # #dc3c3d critical


def _p(lm, key):
    v = lm.get(key) if lm else None
    if v is None:
        return None
    return int(round(v[0])), int(round(v[1])), v[2]


def draw_skeleton(img, lm: Optional[Dict], side: Optional[str], vertex: Optional[str] = None,
                  min_vis: float = 0.5, arc: bool = True) -> None:
    if not lm:
        return
    for s in ("left", "right"):
        main = s == side
        colour = ACCENT if main else MUTED
        thick = 4 if main else 2
        for a, b in BONES:
            pa, pb = _p(lm, f"{s}_{a}"), _p(lm, f"{s}_{b}")
            if pa and pb and pa[2] >= min_vis and pb[2] >= min_vis:
                cv2.line(img, pa[:2], pb[:2], colour, thick, cv2.LINE_AA)
        for j in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle"):
            p = _p(lm, f"{s}_{j}")
            if p and p[2] >= min_vis:
                cv2.circle(img, p[:2], 6 if main else 3, WHITE, -1, cv2.LINE_AA)
                cv2.circle(img, p[:2], 6 if main else 3, colour, 2, cv2.LINE_AA)
    if side:
        nose, sh = _p(lm, "nose"), _p(lm, f"{side}_shoulder")
        if nose and sh and nose[2] >= min_vis and sh[2] >= min_vis:
            r = max(8, int(0.55 * math.hypot(nose[0] - sh[0], nose[1] - sh[1])))
            cv2.circle(img, nose[:2], r, ACCENT, 3, cv2.LINE_AA)
    if vertex and side:
        p = _p(lm, f"{side}_{vertex}")
        if p and p[2] >= min_vis:
            cv2.circle(img, p[:2], 14, ACCENT, 2, cv2.LINE_AA)
            if arc:
                draw_angle_arc(img, lm, side, vertex, min_vis)


ARC_JOINTS = {"knee": ("hip", "ankle"), "elbow": ("shoulder", "wrist")}


def draw_angle_arc(img, lm, side: str, vertex: str, min_vis: float = 0.5) -> Optional[float]:
    """Arc between the two segments at the measured joint, with the angle in degrees (1.4).

    The same 2-D image angle the analysis uses; drawn only when all three points are visible.
    Returns the drawn angle (or None)."""
    ends = ARC_JOINTS.get(vertex)
    if not ends:
        return None
    v, a, b = _p(lm, f"{side}_{vertex}"), _p(lm, f"{side}_{ends[0]}"), _p(lm, f"{side}_{ends[1]}")
    if not (v and a and b) or min(v[2], a[2], b[2]) < min_vis:
        return None
    la, lb = math.hypot(a[0] - v[0], a[1] - v[1]), math.hypot(b[0] - v[0], b[1] - v[1])
    if la < 4 or lb < 4:
        return None
    ta, tb = math.degrees(math.atan2(a[1] - v[1], a[0] - v[0])), math.degrees(math.atan2(b[1] - v[1], b[0] - v[0]))
    sweep = (tb - ta) % 360
    if sweep > 180:            # draw the inner (measured) angle
        ta, sweep = tb, 360 - sweep
    angle = sweep
    r = int(max(26, min(70, 0.5 * min(la, lb))))
    overlay = img.copy()
    cv2.ellipse(overlay, v[:2], (r, r), 0, ta, ta + sweep, ACCENT, -1, cv2.LINE_AA)
    cv2.addWeighted(overlay, 0.28, img, 0.72, 0, img)
    cv2.ellipse(img, v[:2], (r, r), 0, ta, ta + sweep, ACCENT, 3, cv2.LINE_AA)
    # label on the outer side of the joint (opposite the arc), with a white backing for contrast
    mid = math.radians(ta + sweep / 2 + 180)
    text = f"{angle:.0f}"
    scale = max(0.6, min(1.1, r / 40))
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)
    d = 22 + max(tw, th) / 2
    cx, cy = int(v[0] + d * math.cos(mid)), int(v[1] + d * math.sin(mid))
    x0, y0 = cx - tw // 2, cy + th // 2
    cv2.rectangle(img, (x0 - 6, y0 - th - 6), (x0 + tw + 14, y0 + 6), WHITE, -1)
    cv2.putText(img, text, (x0, y0), cv2.FONT_HERSHEY_SIMPLEX, scale, INK, 2, cv2.LINE_AA)
    cv2.circle(img, (x0 + tw + 7, y0 - th + 4), max(3, int(4 * scale)), INK, 2, cv2.LINE_AA)   # degree sign
    return angle


PHASE_TEXT = {
    "wait_top": "waiting for start position",
    "top": "start position",
    "in_rep": "moving",
    "finishing": "finishing rep",
}


def _ascii(text: str) -> str:
    # OpenCV's built-in font has no degree sign or accented letters.
    text = text.replace("°", " deg").replace("–", "-").replace("—", "-").replace("’", "'")
    return text.encode("ascii", "replace").decode()


def _text(img, text, org, scale=0.6, colour=INK, thick=1):
    cv2.putText(img, _ascii(text), org, cv2.FONT_HERSHEY_SIMPLEX, scale, colour, thick, cv2.LINE_AA)


def draw_panel(img, *, exercise: str, reps: int, phase: str, angle_label: str, angle: float,
               side: Optional[str], tracking_ok: bool, baseline_text: str, message: str,
               message_level: str = "info", hint: str = "") -> None:
    h, w = img.shape[:2]
    pw = 270
    overlay = img.copy()
    cv2.rectangle(overlay, (0, 0), (pw, 210), WHITE, -1)
    cv2.rectangle(overlay, (0, h - 46), (w, h), WHITE, -1)
    cv2.addWeighted(overlay, 0.85, img, 0.15, 0, img)

    _text(img, exercise.upper(), (14, 28), 0.6, MUTED, 1)
    _text(img, str(reps), (14, 92), 2.2, INK, 4)
    (tw, _), _ = cv2.getTextSize(str(reps), cv2.FONT_HERSHEY_SIMPLEX, 2.2, 4)
    _text(img, "reps counted", (14 + tw + 12, 88), 0.55, MUTED, 1)
    ang = "--" if angle is None or not math.isfinite(angle) else f"{angle:.0f} deg"
    _text(img, f"{angle_label}: {ang}", (14, 126), 0.6, INK, 1)
    _text(img, f"Phase: {phase}", (14, 152), 0.55, MUTED, 1)
    _text(img, f"Side: {side or 'detecting...'}", (14, 176), 0.55, MUTED, 1)
    _text(img, baseline_text, (14, 200), 0.5, MUTED, 1)

    if not tracking_ok:
        cv2.rectangle(img, (pw + 10, 10), (pw + 330, 44), BAD, -1)
        _text(img, "Body points not visible", (pw + 20, 33), 0.6, WHITE, 2)

    colour = {"info": INK, "ok": OK, "warn": WARN, "bad": BAD}.get(message_level, INK)
    cv2.circle(img, (18, h - 23), 7, colour, -1, cv2.LINE_AA)
    msg = _ascii(message or hint)
    while msg and cv2.getTextSize(msg, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)[0][0] > w - 50:
        msg = msg[:-4].rstrip() + "..."
    _text(img, msg, (34, h - 16), 0.55, INK, 1)


def message_level(msg: str) -> str:
    if msg.startswith("Not counted") or "unclear" in msg:
        return "warn"
    if "CHANGE" in msg:
        return "bad"
    if "deviation" in msg or "check:" in msg:
        return "warn"
    if "consistent" in msg or "baseline ready" in msg:
        return "ok"
    return "info"


def blank_canvas(w: int = 640, h: int = 480) -> np.ndarray:
    img = np.full((h, w, 3), 245, np.uint8)
    cv2.line(img, (0, 435), (w, 435), (200, 200, 200), 2)
    return img
