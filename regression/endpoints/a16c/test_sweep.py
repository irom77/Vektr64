import numpy as np
import pytest

from sweep import LEVELS, activations, compare, crossings, div, simulate
from vektr_trainer.vknn import QA, SCALE, QNet


def test_signed_division():
    assert div(np.array([-256, -254, 254, 256]), 255).tolist() == [-1, 0, 0, 1]


@pytest.mark.parametrize("qb", LEVELS[:-1])
def test_matches_unbounded_scalar_reference(qb):
    # Includes half-even ties, a sum beyond i32 and both score clamps.
    h = np.zeros((5, 1024), dtype=np.int64)
    h[0, :512] = h[1, 512:] = QA**2
    h[2, :3] = [123**2, 52**2, 95**2]
    h[3, 512:515] = h[2, :3]
    w = np.full(1024, 1.95)
    w[:2] = [2.5/qb, 3.5/qb]
    w[512:] = -w[:512]
    bias = -0.021
    def trunc(a, b):
        return abs(a) // b * (-1 if a < 0 else 1)
    expected = []
    for row in h:
        total = sum(int(v) * round(float(weight) * qb) for v, weight in zip(row, w))
        val = trunc((trunc(total, QA) + round(bias * QA * qb)) * SCALE, QA * qb)
        expected.append(max(-20000, min(20000, val)))
    assert simulate(h, w, bias, qb).tolist() == expected


def test_feature_sums_padding_clipping_and_side():
    q = QNet(np.array([[300, -5], [2, 3]]), np.array([1, 1]), np.zeros(4), 0)
    h = activations(q, np.array([[0, 2]] * 2), np.array([[1, 2]] * 2), np.array([0, 1]))
    assert h.tolist() == [[65025, 0, 9, 16], [9, 16, 65025, 0]]
    assert simulate(h, np.array([1., 0, 0, 0]), .25, None)[0] == 500


def test_paired_drift_uses_entry_perspective_and_float_control():
    base = np.full((2, 3), 10.)
    target = np.array([[8, 6, 9], [8, 5, 3]])
    result = compare(base, target, np.zeros(3), np.array([1, -1, 1]), np.array([True, True, False]))
    assert result[0]["suspicious_delta"] == 1
    assert result[1]["bias_drift"] == .5
    assert result[1]["retained_fraction"] == pytest.approx(14 / 7)


def test_rounding_boundary_and_unchanged_weight_contribution():
    a, b, h = np.zeros((3, 1024))
    a[447], b[447], h[447] = 4.51/64, 4.49/64, -.2
    b[862], h[862] = .01/64, .5
    report = crossings((a, h), (b, h), 64)
    assert report["changed"] == 1
    assert report["weights"]["447"]["control"] == 5
    assert report["weights"]["447"]["targeted"] == 4
    assert report["total_bias_cp"] == pytest.approx((.98 * .2 - .01 * .5) * 400 / 64)
    assert crossings((a, h), (b, h), None) is None
