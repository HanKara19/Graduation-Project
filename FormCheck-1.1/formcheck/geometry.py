"""Joint-angle geometry with numerical safeguards.

Every function returns ``math.nan`` instead of raising when a point is
missing or the geometry is degenerate, so one bad frame never stops a session
(midterm report, section 4.2.3).
"""

from __future__ import annotations

import math
from typing import Optional, Sequence

Point = Optional[Sequence[float]]


def _valid(p: Point) -> bool:
    return (
        p is not None
        and len(p) >= 2
        and all(isinstance(v, (int, float)) and math.isfinite(v) for v in p[:2])
    )


def joint_angle_3d(a: Point, b: Point, c: Point) -> float:
    """Angle ABC in degrees from 3-D points (e.g. MediaPipe world landmarks, metres)."""
    pts = (a, b, c)
    if any(p is None or len(p) < 3 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in p[:3]) for p in pts):
        return math.nan
    v1 = [a[i] - b[i] for i in range(3)]
    v2 = [c[i] - b[i] for i in range(3)]
    n1, n2 = math.sqrt(sum(x * x for x in v1)), math.sqrt(sum(x * x for x in v2))
    if n1 < 1e-9 or n2 < 1e-9:
        return math.nan
    cos = max(-1.0, min(1.0, sum(x * y for x, y in zip(v1, v2)) / (n1 * n2)))
    return math.degrees(math.acos(cos))


def joint_angle(a: Point, b: Point, c: Point) -> float:
    """Angle ABC in degrees (0-180), measured at vertex ``b``.

    Example: knee angle = joint_angle(hip, knee, ankle).
    """
    if not (_valid(a) and _valid(b) and _valid(c)):
        return math.nan
    v1 = (a[0] - b[0], a[1] - b[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    n1 = math.hypot(*v1)
    n2 = math.hypot(*v2)
    if n1 < 1e-6 or n2 < 1e-6:
        return math.nan
    cos = (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)
    cos = max(-1.0, min(1.0, cos))  # guard against rounding outside [-1, 1]
    return math.degrees(math.acos(cos))


def angle_from_vertical(top: Point, bottom: Point) -> float:
    """Unsigned angle (deg) between the segment bottom->top and image vertical.

    Image coordinates: y grows downwards. 0 deg = perfectly upright segment.
    Used for trunk lean (hip->shoulder).
    """
    if not (_valid(top) and _valid(bottom)):
        return math.nan
    dx = top[0] - bottom[0]
    dy = bottom[1] - top[1]  # positive when top is above bottom
    if math.hypot(dx, dy) < 1e-6:
        return math.nan
    return abs(math.degrees(math.atan2(dx, dy)))


def signed_angle_from_vertical(top: Point, bottom: Point) -> float:
    """Signed version of :func:`angle_from_vertical` (+ = top is right of bottom)."""
    if not (_valid(top) and _valid(bottom)):
        return math.nan
    dx = top[0] - bottom[0]
    dy = bottom[1] - top[1]
    if math.hypot(dx, dy) < 1e-6:
        return math.nan
    return math.degrees(math.atan2(dx, dy))


def angle_between_segments(p1: Point, p2: Point, q1: Point, q2: Point) -> float:
    """Unsigned angle (deg) between segment p1->p2 and segment q1->q2."""
    if not all(_valid(p) for p in (p1, p2, q1, q2)):
        return math.nan
    v1 = (p2[0] - p1[0], p2[1] - p1[1])
    v2 = (q2[0] - q1[0], q2[1] - q1[1])
    n1, n2 = math.hypot(*v1), math.hypot(*v2)
    if n1 < 1e-6 or n2 < 1e-6:
        return math.nan
    cos = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    return math.degrees(math.acos(cos))


class EmaSmoother:
    """Causal exponential smoothing that tolerates missing values.

    A NaN input returns NaN (the gap stays visible). After more than
    ``reset_after`` consecutive gaps the filter restarts, so stale values are
    not blended into new data.
    """

    def __init__(self, alpha: float = 0.5, reset_after: int = 5):
        if not 0 < alpha <= 1:
            raise ValueError("alpha must be in (0, 1]")
        self.alpha = alpha
        self.reset_after = reset_after
        self._value = math.nan
        self._gap = 0

    def update(self, x: float) -> float:
        if x is None or not math.isfinite(x):
            self._gap += 1
            if self._gap > self.reset_after:
                self._value = math.nan
            return math.nan
        self._gap = 0
        if not math.isfinite(self._value):
            self._value = x
        else:
            self._value = self.alpha * x + (1 - self.alpha) * self._value
        return self._value

    def reset(self) -> None:
        self._value = math.nan
        self._gap = 0
