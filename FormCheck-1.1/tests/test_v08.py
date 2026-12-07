"""v0.8 fixes: visibility scale, readiness on slow computers, wording."""

import math

from formcheck.calibration import CameraReadiness
from formcheck.exercises import get_exercise
from formcheck.pose import normalize_visibility
from formcheck.synthetic import SyntheticConfig, generate


def test_probabilities_are_kept():
    assert normalize_visibility([0.0, 0.42, 1.0]) == [0.0, 0.42, 1.0]


def test_missing_values_are_not_visible():
    assert normalize_visibility([None, float("nan"), "x", 0.8]) == [0.0, 0.0, 0.0, 0.8]


def test_readiness_works_on_a_slow_computer():
    # pose model at ~3.3 FPS: one frame every 0.3 s
    frames, _ = generate(SyntheticConfig(n_reps=1, onset_rep=None))
    ready = CameraReadiness(get_exercise("squat"))
    results = [ready.update(0.3 * i, frames[0][1]) for i in range(12)]
    assert any(results), "readiness never reached at 3 FPS"
