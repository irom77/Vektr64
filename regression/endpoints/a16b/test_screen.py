import numpy as np
import pytest

from screen import LIMITS, breaches, paired


def test_limits_are_inclusive_and_spread_is_two_sided():
    assert breaches(LIMITS) == []
    assert breaches({k: -1 for k in LIMITS}) == ["spread"]
    for key in LIMITS:
        assert breaches({**LIMITS, key: LIMITS[key] + .0001}) == [key]


def test_paired_export_mae_preserves_direction():
    result = paired(np.array([-12, 23, 8]), np.array([-11, 22, 7]))
    assert result["delta"] == pytest.approx(-1)
    assert result["ci95"] == [-1, -1]


def test_two_seeds_share_validation_positions():
    from screen import contrasts
    groups = np.array(["sound", "sound", "suspicious", "suspicious"])
    errors = dict(a=np.zeros(4), b=np.array([1, 3, -2, 4]), c=np.array([3, 1, -2, 0]))
    result = contrasts(errors, groups, [("a", "b"), ("a", "c")])
    assert result["seed_average"]["mae"]["ci95"] == [2, 2]
    assert result["seed_average"]["suspicious_bias"]["delta"] == 0
    assert result["b_minus_a"]["sound_mae"]["delta"] == 2
