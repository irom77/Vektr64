import json
from collections import Counter
from types import SimpleNamespace

import chess
import pytest
from typer.testing import CliRunner

from vektr_ops import regression as pilot
from vektr_ops.cli import app


def test_archive_and_original_severe_positions():
    cases = pilot.load_cases()
    assert Counter(c["split"] for c in cases) == {"development": 30, "held-out": 10, "control": 10}
    assert Counter(c["result"] for c in cases) == {"loss": 40, "win": 5, "draw": 5}
    original = dict(zip(
        "0eWhFDmd IlN7RdAL MjDoR8E4 2rKoZACn EKhq7AAT cFtEsB38 WI9RmWj0 DjGm7wui "
        "6RuG8xVS WZmrvI9O zSKk41us 78hy7M9P WuJmED1e QOkSxdq2 oQ58U50d".split(),
        [127, 33, 36, 69, 28, 109, 50, 131, 61, 45, 67, 45, 127, 73, 80],
        strict=True,
    ))
    assert {c["game"]: c["ply"] for c in cases if c["severe"]} == original
    for case in cases:
        if case["severe"]:
            assert case["scores"][case["played"]] <= -150
            assert case["scores"][case["alternative"]] >= -75
            assert case["split"] == "development"
        if case["split"] == "control":
            assert pilot.judge(case, case["played"], None)["solved"]


def test_bad_history_and_duplicates(tmp_path):
    case = pilot.load_cases()[0]
    with pytest.raises(ValueError, match="History mismatch"):
        pilot.replay(dict(case, ply=10))
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps(case) + "\n" + json.dumps(dict(case, game="other")))
    with pytest.raises(ValueError, match="Duplicate position"):
        pilot.load_cases(path)


def test_scoring_alternatives_and_fresh_search(monkeypatch):
    case = dict(pilot.load_cases()[0], scores={"a": 0, "b": -50, "c": -51})
    assert pilot.judge(case, "b", None)["solved"]
    assert not pilot.judge(case, "c", None)["solved"]
    monkeypatch.setattr(pilot, "evaluate", lambda engine, board, move: 22)
    assert pilot.judge(case, "new", None)["loss"] == 0


def test_run_preserves_history_and_resets_between_games(monkeypatch, tmp_path):
    calls = []

    class Engine:
        id = {"name": "test"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def configure(self, options):
            assert options == {"Threads": 1, "Hash": 16}

        def play(self, board, limit, game):
            assert limit.nodes == 100
            case = cases[len(calls)]
            assert len(board.move_stack) == case["ply"]
            calls.append(game)
            return SimpleNamespace(move=chess.Move.from_uci(case["played"]))

    cases = pilot.load_cases()[:2]
    binary = tmp_path / "engine"
    binary.touch()
    monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", lambda *a, **kw: Engine())
    report = pilot.run(cases, binary, None, 100)
    assert len(set(calls)) == 2
    assert len(report["results"]) == 2


@pytest.mark.parametrize("suffix", ["", "-1000000", "-5000000"])
def test_baseline_and_comparison(suffix):
    cases = pilot.load_cases()
    baseline = json.loads((pilot.PILOT.parent / f"74813851dc81-88dc106b{suffix}.json").read_text())
    assert baseline["dataset_sha256"] == pilot.fingerprint(cases)
    assert set(baseline["results"]) == {c["game"] for c in cases}
    for case in cases:
        row = baseline["results"][case["game"]]
        assert pilot.replay(case).parse_uci(row["move"])
        assert row["loss"] == max(0, max(case["scores"].values()) - row["score"])
        assert row["solved"] == (row["loss"] <= 50)
    report = json.loads(json.dumps(baseline))
    for row in report["results"].values():
        row["solved"] = not row["solved"]
    text = "\n".join(pilot.summary(cases, report, baseline))
    assert "fixed https://" in text and "regressed https://" in text
    with pytest.raises(ValueError, match="identical"):
        list(pilot.summary(cases, dict(report, nodes=1), baseline))


def test_cli_rejects_invalid_budget():
    result = CliRunner().invoke(app, ["regression", str(pilot.PILOT), "--nodes", "0"])
    assert result.exit_code == 2


def test_black_reference_scores_and_forced_moves():
    case = pilot.load_cases()[0]
    board = pilot.replay(case)
    assert board.turn == chess.BLACK
    choices = list(board.legal_moves)[:3]
    games = []

    class Referee:
        def analyse(self, position, limit, game, multipv=None, root_moves=None):
            assert position == board
            games.append(game)
            if multipv:
                assert multipv == 3 and limit.nodes == 1_000_000
                return [{"pv": [move]} for move in choices]
            assert limit.nodes == pilot.REFERENCE_NODES
            assert len(root_moves) == 1
            return {"score": chess.engine.PovScore(chess.engine.Cp(35), chess.WHITE)}

    scores = pilot.reference(Referee(), case)
    assert set(scores) == {m.uci() for m in choices} | {case["played"], case["alternative"]}
    assert set(scores.values()) == {-35}
    assert len(set(games)) == len(scores) + 1
