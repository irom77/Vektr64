import subprocess
import sys
from pathlib import Path

import pytest

from vektr_ops.ponder_check import forfeited, next_clock

REPO = Path(__file__).resolve().parents[2]
ENGINE = REPO / "engine" / "target" / "release" / "vektr"


def test_next_clock_adds_increment_after_the_move():
    assert next_clock(10.0, 2.5, 1.0) == 8.5


def test_negative_clock_is_a_forfeit():
    assert forfeited(-0.01)
    assert not forfeited(0.0)
    assert not forfeited(3.0)


@pytest.mark.slow
@pytest.mark.skipif(not ENGINE.exists(), reason="engine not built")
def test_one_game_with_pondering_has_no_forfeits():
    out = subprocess.run(
        [sys.executable, "-m", "vektr_ops.ponder_check", "--engine", str(ENGINE),
         "--games", "1", "--tc", "5+0.05", "--threads", "2"],
        capture_output=True, text=True, timeout=600,
    )
    assert "forfeits 0, errors 0" in out.stdout, out.stdout + out.stderr
    assert out.returncode == 0
