import subprocess
import sys
from pathlib import Path

import pytest

import chess

from vektr_ops import ponder_check
from vektr_ops.ponder_check import forfeited, next_clock, play_game

REPO = Path(__file__).resolve().parents[2]
ENGINE = REPO / "engine" / "target" / "release" / "vektr"


def test_next_clock_adds_increment_after_the_move():
    assert next_clock(10.0, 2.5, 1.0) == 8.5


def test_negative_clock_is_a_forfeit():
    assert forfeited(-0.01)
    assert not forfeited(0.0)
    assert not forfeited(3.0)


class FakeEngine:
    """Answers with the first legal move after the fake clock advances by `think` seconds."""

    def __init__(self, now, think):
        self.now, self.think = now, think

    def play(self, board, limit, ponder):
        self.now[0] += self.think
        return type("R", (), {"move": next(iter(board.legal_moves))})()


def _play(monkeypatch, think, base, inc):
    now = [0.0]
    monkeypatch.setattr(ponder_check.time, "monotonic", lambda: now[0])
    engines = [FakeEngine(now, think), FakeEngine(now, 0.0)]
    return play_game(engines, base, inc)


def test_move_slower_than_the_clock_is_a_forfeit(monkeypatch):
    assert _play(monkeypatch, think=2.0, base=1.0, inc=0.5)


def test_move_between_clock_and_clock_plus_increment_is_a_forfeit(monkeypatch):
    assert _play(monkeypatch, think=1.2, base=1.0, inc=0.5)


def test_moves_within_the_clock_do_not_forfeit(monkeypatch):
    assert not _play(monkeypatch, think=0.5, base=1.0, inc=0.5)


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
