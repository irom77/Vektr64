import json
from collections import Counter
from types import SimpleNamespace

import chess
import pytest
from typer.testing import CliRunner

from vektr_ops import compensation as pilot
from vektr_ops.cli import app


@pytest.fixture(scope="module")
def cases():
    return pilot.load()


@pytest.fixture(scope="module")
def baseline():
    return json.loads((pilot.DATA.parent / "champion.json").read_text())


def test_frozen_sample(cases):
    assert Counter(c["group"] for c in cases) == {
        "unsound": 24, "sound": 20, "persistent": 6,
        "attack": 15, "material": 20, "balanced": 15,
    }
    assert sum(c.get("synthetic", False) for c in cases) == 14
    original = {json.loads(line)["game"]: json.loads(line)
                for line in pilot.PILOT.read_text().splitlines()}
    overlap = {c["game"] for c in cases} & original.keys()
    assert overlap == set("0eWhFDmd 78hy7M9P EKhq7AAT IlN7RdAL MjDoR8E4 WuJmED1e".split())
    for case in cases:
        board = pilot.replay(case)
        if case["group"] == "persistent":
            assert case["history"] == original[case["game"]]["history"]
        elif case["group"] in ("material", "balanced"):
            assert not board.queens and not board.is_check()
            assert not any(board.generate_legal_captures())
            assert (pilot.material(board) == 0) == (case["group"] == "balanced")
        elif case["group"] == "attack":
            king = board.king(not board.turn)
            assert sum(board.is_attacked_by(board.turn, sq) for sq in
                       chess.SquareSet(chess.BB_KING_ATTACKS[king])) >= 3


def test_saved_searches_and_decisions(cases, baseline):
    assert baseline["dataset_sha256"] == pilot.fingerprint(cases)
    assert baseline["network_sha256"].startswith("88dc106bff3e2904")
    for case in cases:
        row = baseline["results"][case["game"]]
        board = pilot.replay(case)
        assert row["material"] == pilot.material(board)
        budgets = set(pilot.BUDGETS)
        if case["group"] == "persistent":
            budgets.add(20_000_000)
        assert set(map(int, row["searches"])) == budgets
        for search in row["searches"].values():
            line = board.copy()
            assert search["depth"] > 0 and search["nodes"] > 0 and search["pv"]
            for move in search["pv"]:
                line.push_uci(move)
        if "before" in case:
            board.pop()
            offer = board.pop()
            chosen = board.parse_uci(row["decision"]["pv"][0])
            assert row["chose_offer"] == (chosen == offer)


def test_signed_material_and_cutoffs():
    board = chess.Board("4k3/8/8/8/8/8/8/R3K3 b - - 0 1")
    assert pilot.material(board) == -500
    assert pilot.classify(-50, -80) == "sound"
    assert pilot.classify(0, -150) == "uncertain"
    assert pilot.classify(0, -151) == "unsound"


def test_black_search_with_forced_move():
    board = chess.Board()
    board.push_uci("e2e4")

    def analyse(position, limit, game, root_moves):
        assert position == board and root_moves == [board.parse_uci("e7e5")]
        assert limit.nodes == 50000
        score = chess.engine.PovScore(chess.engine.Cp(123), chess.WHITE)
        return dict(score=score, pv=root_moves, depth=5, nodes=45000)

    result = pilot.search(SimpleNamespace(analyse=analyse), board, 50000, "e7e5")
    assert result["score"] == -123 and result["pv"] == ["e7e5"]


def test_comparison_and_mismatch(cases, baseline):
    lines = list(pilot.summary(cases, baseline, baseline))
    assert "unsound: +0.0 cp" in lines
    with pytest.raises(ValueError, match="do not match"):
        list(pilot.summary(cases, dict(baseline, dataset_sha256="wrong")))


def test_default_command_never_starts_engines(monkeypatch):
    monkeypatch.setattr(pilot, "run", lambda *args: pytest.fail("unexpected engine run"))
    monkeypatch.setattr(pilot, "verify", lambda *args: pytest.fail("unexpected reference run"))
    result = CliRunner().invoke(app, ["compensation"])
    assert result.exit_code == 0
    assert "unsound: 1/24" in result.output and "sound: 13/20" in result.output
