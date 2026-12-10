import logging
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import chess

from vektr_ops import ponder_check
from vektr_ops.ponder_check import Counts, _UnexpectedOutput, forfeited, next_clock, play_game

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


class HangingEngine:
    def __init__(self):
        self.release = threading.Event()

    def play(self, board, limit, ponder):
        self.release.wait(30)
        return type("R", (), {"move": None, "ponder": None})()


def test_an_engine_that_never_answers_is_an_error():
    hung = HangingEngine()
    counts = Counts()
    try:
        assert not play_game([hung, FakeEngine([0.0], 0.0)], 0.1, 0.0, counts, grace_s=0.2)
    finally:
        hung.release.set()
    assert counts.errors == 1


def test_a_missing_move_is_an_error():
    class NoMove:
        def play(self, board, limit, ponder):
            return type("R", (), {"move": None, "ponder": None})()

    counts = Counts()
    assert not play_game([NoMove(), NoMove()], 5.0, 0.0, counts)
    assert counts.errors == 1


def test_unexpected_engine_output_warning_is_an_error():
    counts = Counts()
    log = logging.getLogger("chess.engine")
    handler = _UnexpectedOutput(counts)
    log.addHandler(handler)
    try:
        log.warning("%s: Unexpected engine output: %r", "engine", "bestmove e2e4")
        log.warning("some other warning")
    finally:
        log.removeHandler(handler)
    assert counts.errors == 1


class ScriptedEngine:
    """Plays the given UCI moves in turn, each with the given ponder move."""

    def __init__(self, script):
        self.script = list(script)

    def play(self, board, limit, ponder):
        move, reply = self.script.pop(0)
        return type(
            "R", (), {"move": chess.Move.from_uci(move), "ponder": chess.Move.from_uci(reply)}
        )()


def test_a_ponder_hit_is_counted_when_the_opponent_plays_the_pondered_move():
    # White plays e2e4 expecting e7e5; black plays e7e5 (a hit for white) expecting g1f3 (a hit).
    white = ScriptedEngine([("e2e4", "e7e5"), ("g1f3", "b8c6")])
    black = ScriptedEngine([("e7e5", "g1f3"), ("b8c6", "f1b5")])
    counts = Counts()
    # Stop after four plies by running out of scripted moves.
    with pytest.raises(IndexError):
        play_game([white, black], 5.0, 0.0, counts)
    assert counts.ponderhits == 3  # white after e7e5, black after g1f3, white after b8c6


def test_a_ponder_miss_is_not_counted():
    white = ScriptedEngine([("e2e4", "e7e5"), ("g1f3", "b8c6")])
    black = ScriptedEngine([("d7d5", "e4d5"), ("c7c6", "d2d4")])
    counts = Counts()
    with pytest.raises(IndexError):
        play_game([white, black], 5.0, 0.0, counts)
    assert counts.ponderhits == 0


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
