"""Synthetic side-view landmark sequences for testing without a camera.

The generator moves a 2-D stick figure through squats or biceps curls and
returns frames in exactly the format the pose estimator produces
(``{"right_knee": (x_px, y_px, visibility), ...}``). Ground truth is known,
so counting, baseline and change detection can be tested repeatably
(midterm report, 4.2.4). It is NOT a substitute for tests with real people.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

Frame = Tuple[float, Dict[str, Tuple[float, float, float]]]


@dataclass
class SyntheticConfig:
    exercise: str = "squat"
    n_reps: int = 12
    fps: float = 30.0
    onset_rep: Optional[int] = 8  # first rep (1-based) with a gradual change; None = no change
    drift_per_rep: float = 1.0  # strength multiplier of the change
    noise_px: float = 1.2
    dropout_prob: float = 0.0  # random frames where tracking fails
    partial_before_rep: Optional[int] = None  # insert an incomplete movement before this rep
    outlier_rep: Optional[int] = None  # one isolated odd rep (e.g. a glitch)
    seed: int = 7
    rep_time: float = 2.0
    pause: float = 0.6


def _rot(u, phi_deg):
    p = math.radians(phi_deg)
    return (u[0] * math.cos(p) - u[1] * math.sin(p), u[0] * math.sin(p) + u[1] * math.cos(p))


def _profile(x: float) -> float:
    """0 -> 1 -> 0 smooth movement profile for x in [0, 1]."""
    return (1 - math.cos(2 * math.pi * x)) / 2


def _squat_pose(theta_knee: float, s: float, lean_max: float) -> Dict[str, Tuple[float, float]]:
    beta = 28.0 * s  # shin tilts forward as the knees travel
    gamma = lean_max * s  # trunk leans forward
    A = (390.0, 430.0)
    Ls, Lth, Ltr = 110.0, 118.0, 140.0
    K = (A[0] + Ls * math.sin(math.radians(beta)), A[1] - Ls * math.cos(math.radians(beta)))
    u = (-math.sin(math.radians(beta)), math.cos(math.radians(beta)))
    d = _rot(u, theta_knee)
    H = (K[0] + Lth * d[0], K[1] + Lth * d[1])
    S = (H[0] + Ltr * math.sin(math.radians(gamma)), H[1] - Ltr * math.cos(math.radians(gamma)))
    E = (S[0] + 68.0, S[1] + 14.0 - 20 * s)
    W = (E[0] + 62.0, E[1] + 2.0)
    N = (S[0] + 10.0 + 8 * s, S[1] - 42.0)
    return {"shoulder": S, "elbow": E, "wrist": W, "hip": H, "knee": K, "ankle": A, "nose": N}


def _curl_pose(theta_elbow: float, drift: float, trunk: float) -> Dict[str, Tuple[float, float]]:
    A = (390.0, 430.0)
    K = (390.0, 325.0)
    H = (388.0, 220.0)
    S = (H[0] + 125.0 * math.sin(math.radians(trunk)), H[1] - 125.0 * math.cos(math.radians(trunk)))
    Lu, Lf = 82.0, 74.0
    E = (S[0] + Lu * math.sin(math.radians(drift)), S[1] + Lu * math.cos(math.radians(drift)))
    u = (-math.sin(math.radians(drift)), -math.cos(math.radians(drift)))
    d = _rot(u, theta_elbow)
    W = (E[0] + Lf * d[0], E[1] + Lf * d[1])
    N = (S[0] + 8.0, S[1] - 42.0)
    return {"shoulder": S, "elbow": E, "wrist": W, "hip": H, "knee": K, "ankle": A, "nose": N}


def _pushup_pose(theta_elbow: float, s: float, sag: float) -> Dict[str, Tuple[float, float]]:
    """Side-view push-up (1.4): feet and hands fixed on the floor, body as a line from the ankle
    to the shoulder, arms closing the triangle; the hip sags ``sag`` px below the line."""
    A, W = (560.0, 420.0), (250.0, 420.0)
    L, Lu, Lf = 330.0, 82.0, 80.0
    d = math.sqrt(Lu * Lu + Lf * Lf - 2 * Lu * Lf * math.cos(math.radians(theta_elbow)))
    # shoulder: on the circle of radius L around A and of radius d around W (upper intersection)
    dx, dy = W[0] - A[0], W[1] - A[1]
    D = math.hypot(dx, dy)
    a = (L * L - d * d + D * D) / (2 * D)
    h = math.sqrt(max(0.0, L * L - a * a))
    mx, my = A[0] + a * dx / D, A[1] + a * dy / D
    S = (mx + h * dy / D, my - h * dx / D) if (my - h * dx / D) < (my + h * dx / D) else (mx - h * dy / D, my + h * dx / D)
    # elbow: distance Lu from the shoulder and Lf from the wrist, pointing back towards the feet
    dx2, dy2 = W[0] - S[0], W[1] - S[1]
    D2 = max(1e-6, math.hypot(dx2, dy2))
    a2 = (Lu * Lu - Lf * Lf + D2 * D2) / (2 * D2)
    h2 = math.sqrt(max(0.0, Lu * Lu - a2 * a2))
    mx2, my2 = S[0] + a2 * dx2 / D2, S[1] + a2 * dy2 / D2
    c1, c2 = (mx2 - h2 * dy2 / D2, my2 + h2 * dx2 / D2), (mx2 + h2 * dy2 / D2, my2 - h2 * dx2 / D2)
    E = c1 if c1[0] > c2[0] else c2
    ux, uy = (S[0] - A[0]) / L, (S[1] - A[1]) / L
    H = (A[0] + 0.52 * L * ux, A[1] + 0.52 * L * uy + sag)
    K = ((A[0] + H[0]) / 2, (A[1] + H[1]) / 2 + sag * 0.3)
    N = (S[0] - 34.0, S[1] - 6.0)
    return {"shoulder": S, "elbow": E, "wrist": W, "hip": H, "knee": K, "ankle": A, "nose": N}


def generate(cfg: SyntheticConfig) -> Tuple[List[Frame], Dict]:
    rng = np.random.default_rng(cfg.seed)
    frames: List[Frame] = []
    t = 0.0
    dt = 1.0 / cfg.fps
    truth = {"rep_windows": [], "onset_rep": cfg.onset_rep, "partial_windows": []}

    def fatigue(rep: int) -> float:
        if cfg.onset_rep is None or rep < cfg.onset_rep:
            return 0.0
        return (rep - cfg.onset_rep + 1) * cfg.drift_per_rep

    def emit(pose2d: Dict[str, Tuple[float, float]]):
        nonlocal t
        lm: Dict[str, Tuple[float, float, float]] = {}
        dropped = rng.random() < cfg.dropout_prob
        for j, (x, y) in pose2d.items():
            if j == "nose":
                lm["nose"] = (x + rng.normal(0, cfg.noise_px), y + rng.normal(0, cfg.noise_px), 0.1 if dropped else 0.95)
                continue
            nx, ny = rng.normal(0, cfg.noise_px, 2)
            vis_near = 0.1 if dropped else float(np.clip(rng.normal(0.95, 0.02), 0, 1))
            vis_far = float(np.clip(rng.normal(0.55, 0.05), 0, 1))
            lm[f"right_{j}"] = (x + nx, y + ny, vis_near)
            lm[f"left_{j}"] = (x - 9 + rng.normal(0, cfg.noise_px), y - 3 + rng.normal(0, cfg.noise_px), vis_far)
        frames.append((round(t, 4), lm))
        t += dt

    def movement(rep_idx: Optional[int], depth: float, aux1: float, aux2: float, duration: float, partial=False):
        n = max(2, int(round(duration * cfg.fps)))
        t0 = t
        for i in range(n):
            s = _profile(i / (n - 1))
            if cfg.exercise == "squat":
                theta = 172.0 - (172.0 - depth) * s
                emit(_squat_pose(theta, s, aux1))
            elif cfg.exercise == "pushup":
                emit(_pushup_pose(165.0 - (165.0 - depth) * s, s, aux1 * s))
            else:
                theta = 165.0 - (165.0 - depth) * s
                emit(_curl_pose(theta, 6.0 + aux1 * s, -aux2 * s))
        (truth["partial_windows"] if partial else truth["rep_windows"]).append((t0, t))

    def hold(seconds: float):
        n = int(round(seconds * cfg.fps))
        for _ in range(n):
            if cfg.exercise == "squat":
                emit(_squat_pose(172.0, 0.0, 0.0))
            elif cfg.exercise == "pushup":
                emit(_pushup_pose(165.0, 0.0, 0.0))
            else:
                emit(_curl_pose(165.0, 6.0, 0.0))

    hold(1.0)
    for rep in range(1, cfg.n_reps + 1):
        if cfg.partial_before_rep == rep:
            if cfg.exercise == "squat":
                movement(None, 138.0, 10.0, 0.0, 1.0, partial=True)
            elif cfg.exercise == "pushup":
                movement(None, 128.0, 4.0, 0.0, 1.0, partial=True)
            else:
                movement(None, 105.0, 4.0, 1.0, 0.9, partial=True)
            hold(cfg.pause)
        f = fatigue(rep)
        jitter = rng.normal(0, 1.5)
        if cfg.exercise == "squat":
            depth = 88.0 + jitter + 4.0 * f
            lean = 30.0 + rng.normal(0, 1.0) + 2.5 * f
            dur = cfg.rep_time * (1 + 0.07 * f) + rng.normal(0, 0.05)
            if cfg.outlier_rep == rep:
                depth += 22.0
        elif cfg.exercise == "pushup":
            depth = 85.0 + jitter + 3.0 * f
            sag = 8.0 + abs(rng.normal(0, 1.0)) + 5.0 * f        # px the hip drops below the body line
            dur = cfg.rep_time * (1 + 0.07 * f) + rng.normal(0, 0.05)
            if cfg.outlier_rep == rep:
                depth += 25.0
        else:
            depth = 42.0 + jitter + 5.0 * f
            drift = 10.0 + rng.normal(0, 1.0) + 3.0 * f
            swing = 3.0 + abs(rng.normal(0, 0.5)) + 2.0 * f
            dur = cfg.rep_time * (1 + 0.05 * f) + rng.normal(0, 0.05)
            if cfg.outlier_rep == rep:
                depth += 25.0
        if cfg.exercise == "squat":
            movement(rep, depth, lean, 0.0, dur)
        elif cfg.exercise == "pushup":
            movement(rep, depth, sag, 0.0, dur)
        else:
            movement(rep, depth, drift, swing, dur)
        hold(cfg.pause)
    hold(0.8)
    return frames, truth
