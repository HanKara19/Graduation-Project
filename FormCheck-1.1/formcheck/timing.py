"""Monotonic source timestamps, with a nominal-FPS fallback for video backends."""
import math


def valid_fps(value):
    return float(value) if math.isfinite(value) and 1 < value <= 240 else 30.0


class VideoClock:
    def __init__(self, fps):
        self.step = 1 / valid_fps(fps)
        self.last = None
        self.origin = None
        self.fallback_frames = 0

    def update(self, milliseconds):
        raw = milliseconds / 1000 if math.isfinite(milliseconds) and milliseconds >= 0 else None
        if self.last is None:
            self.origin = raw if raw is not None else 0.0
            self.last = 0.0
            if raw is None:
                self.fallback_frames += 1
            return self.last
        candidate = raw - self.origin if raw is not None else -1
        if candidate <= self.last + 1e-6:
            candidate = self.last + self.step
            self.fallback_frames += 1
        self.last = candidate
        return candidate
