"""Visibility scale: MediaPipe pose landmarks are probabilities (sigmoid applied in the graph)."""

import math

from formcheck.pose import VISIBILITY_SCALE, VisibilityStats, normalize_visibility


def test_scale_is_fixed_per_model():
    assert VISIBILITY_SCALE == "probability"


def test_low_probability_stays_low_even_if_another_value_is_out_of_range():
    # v0.8 converted the whole frame with a sigmoid: 0.01 became 0.5025 ("visible").
    out = normalize_visibility([0.01, 4.0, 0.9])
    assert out[0] == 0.01
    assert out[1] == 0.0          # invalid value is not visible
    assert out[2] == 0.9


def test_rounding_margin_is_clamped():
    assert normalize_visibility([1.0000004, -0.0000002]) == [1.0, 0.0]


def test_nan_inf_and_garbage_are_not_visible():
    assert normalize_visibility([math.nan, math.inf, -math.inf, None, "a", object()]) == [0.0] * 6


def test_stats_count_anomalies_and_warn():
    st = VisibilityStats()
    normalize_visibility([0.2, 0.9, 3.0, -2.0, math.nan], st)
    d = st.to_dict()
    assert d["values"] == 5 and d["out_of_range"] == 2 and d["nonfinite"] == 1
    assert d["min"] == -2.0 and d["max"] == 3.0
    assert d["warning"] is True


def test_stats_quiet_for_normal_probabilities():
    st = VisibilityStats()
    for _ in range(100):
        normalize_visibility([0.1, 0.5, 0.99], st)
    assert st.to_dict()["warning"] is False and st.to_dict()["out_of_range"] == 0
