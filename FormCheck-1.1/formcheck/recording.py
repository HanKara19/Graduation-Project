"""Optional silent local replay. Frame timestamps map analysis to encoded video.
The video runs at a fixed playback rate; no claims about real-time playback speed.
"""
from bisect import bisect_left, bisect_right
from pathlib import Path
import cv2


class LocalReplay:
    FPS = 15.0
    MAX_FRAMES = 13500

    def __init__(self, directory: Path, requested: bool):
        self.path = directory / 'replay.webm'
        self.requested = requested
        self.writer = None
        self.times = []
        self.error = None
        self.truncated = False
        self.size = None

    def add(self, t, frame):
        if not self.requested or self.error or self.truncated:
            return
        if len(self.times) >= self.MAX_FRAMES:
            self.truncated = True
            return
        try:
            if self.writer is None:
                h,w = frame.shape[:2]
                self.size = (max(2, (min(w, 960)//2)*2), max(2, (round(h*min(w,960)/w)//2)*2))
                self.writer = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*'VP80'), self.FPS, self.size)
                if not self.writer.isOpened():
                    raise RuntimeError('Video encoder unavailable')
            self.writer.write(cv2.resize(frame, self.size))
            self.times.append(float(t))
        except Exception:
            self.error = 'encoder_unavailable'

    def finish(self):
        if self.writer is not None:
            self.writer.release()
            self.writer = None
        available = bool(self.times and not self.error and self.path.is_file() and self.path.stat().st_size > 0)
        if not available:
            self.path.unlink(missing_ok=True)
        return {'requested': self.requested, 'available': available, 'fps': self.FPS,
                'frames': len(self.times) if available else 0, 'truncated': self.truncated,
                'error': self.error or ('no_frames' if self.requested and not available else None)}

    def interval(self, start, end):
        if not self.times or end > self.times[-1] + .001 or start < self.times[0]-.001:
            return None
        a,b = bisect_left(self.times,start-.001), bisect_right(self.times,end+.001)
        return [round(a/self.FPS,3),round(b/self.FPS,3)] if b>a else None
