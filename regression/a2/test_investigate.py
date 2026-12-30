"""Offline checks. The saved evidence can be audited without running either engine."""
import json
from collections import Counter

import chess
import pytest

import investigate as a


def score(cp, mate=None):
    return dict(score=cp, mate=mate)


@pytest.mark.parametrize("scores, status", [
    ((101, 50, 102, 52), "unresolved"),
    ((101, 50, 110, 52), "preferred"),
    ((10, 30, 5, 2), "equivalent"),
    ((10, 90, 5, 90), "unresolved"),
])
def test_recheck(scores, status):
    calls = []
    values = iter(scores)

    def sf(board, nodes, move):
        calls.append((board.fen(), nodes, move))
        return score(next(values))

    test = a.compare(sf, chess.Board(), "e2e4", "d2d4")
    assert test["status"] == status
    assert calls == [(chess.STARTING_FEN, n, m) for n in (2*a.M, 5*a.M)
                     for m in ("e2e4", "d2d4")]


def test_bound_and_mate():
    result = dict(score=99995, mate=5, partial=dict(score=700, bound="lower"))
    a.flip(result)
    assert result == dict(score=-99995, mate=-5, partial=dict(score=-700, bound="upper"))
    assert a.rating(result, score(30)) == ("mate", None)
    assert a.divergence(["a"], ["a", "b"]) is None


def test_pinned_baseline():
    baseline = json.loads((a.HERE / "baseline.json").read_text())
    for name, expected in baseline["inputs"]["sha256"].items():
        if name.startswith("regression/"):
            assert a.digest(a.Path(name)) == expected
    games = baseline["games"]
    assert len(games) == 144
    assert sum(g.get("searches", 0) for g in games.values()) == 406
    assert sum(g.get("chose_offer") is not None for g in games.values()) == 44
    saved = json.loads(a.SAVED.read_text())["results"]
    for key, row in saved.items():
        for field in ("raw", "quiet"):
            assert games[key][field] == row[field]
    for path in a.PILOT.parent.glob("74813851dc81-88dc106b*.json"):
        report = json.loads(path.read_text())
        for game, row in report["results"].items():
            assert games[game]["pilot"][str(report["nodes"])]["pv"][0] == row["move"]


def legal(board, result):
    b = board.copy()
    assert result["depth"] > 0 and result["nodes"] > 0 and result["pv"]
    for move in result["pv"]:
        b.push_uci(move)
    if "partial" in result:
        legal(board, result["partial"])


def verify_test(board, test, pov):
    assert test["ply"] == board.ply()
    assert test["san"] == board.san(board.parse_uci(test["move"]))
    assert test["side"] == ("player" if board.turn == pov else "opponent")
    assert test["move"] != test["alternative"]
    for pair in test["checks"].values():
        for k, field in (("reference", "move"), ("alternative", "alternative")):
            assert pair[k]["pv"][0] == test[field]
            legal(board, pair[k])
        if pair["gap"] is not None:
            assert pair["gap"] == (pair["reference"]["score"] - pair["alternative"]["score"]) * (
                1 if board.turn == pov else -1)
    if test["status"] == "preferred":
        assert all(p["gap"] > 50 for p in test["checks"].values())


def test_saved_histories_and_pairs():
    cases = {c["game"]: c for c in a.selected()}
    data = [json.loads(row) for row in (a.HERE / "lines.jsonl").read_text().splitlines()]
    assert len(data) == len(cases) == 30
    assert Counter(g["group"] for g in data) == {"unsound": 24, "persistent": 6}
    assert sum("quiescence" in g for g in data) == 6
    for game in data:
        case = cases.pop(game["game"])
        pov = a.replay(case).turn
        boards = a.branches(case, game["refs"])
        for name, ref in game["refs"].items():
            legal(boards["decision" if name == "forced_offer" else name], ref)
        if "acceptance_test" in game:
            verify_test(boards["offered"], game["acceptance_test"], pov)
        if "quiescence" in game:
            q = game["quiescence"]
            b = a.replay(case)
            for move in q["moves"]:
                for test in q["tests"]:
                    if test["ply"] == b.ply():
                        verify_test(b, test, pov)
                b.push_uci(move)
            assert b.fen() == q["fen"]
            legal(b, q["endpoint"])
        for key, test in game["probes"].items():
            b = boards["decision"].copy()
            for move in key.split()[:-2]:
                b.push_uci(move)
            verify_test(b, test, pov)
        for name, branch in game["comparisons"].items():
            assert set(map(int, branch)) == set(a.comp.BUDGETS) | (
                {20*a.M} if case["group"] == "persistent" else set())
            for record in branch.values():
                legal(boards[name], record["champion"])
                pv = record["champion"]["pv"]
                idx = a.divergence(pv, game["refs"][name]["pv"])
                assert record["divergence"] == idx
                assert (idx is None) == (not record["probes"])
                for key in record["probes"]:
                    prefix = a.case_prefix(boards[name], case)
                    moves = key.split()
                    offset = len(moves) - 2 - len(prefix)
                    assert offset >= 0
                    assert moves[:-2] == prefix + pv[:offset]
                    assert moves[-1] == pv[offset]


def test_decision_and_accepted_lines_stay_separate():
    games = [json.loads(row) for row in (a.HERE / "lines.jsonl").read_text().splitlines()]
    assert (a.HERE / "cases.md").read_text() == "\n".join(a.case_table(games)) + "\n"
    offers = [g for g in games if "offer" in g]
    assert [sum(g["comparisons"]["decision"][str(n)]["chose_offer"] for g in offers)
            for n in a.comp.BUDGETS] == [4, 1, 2, 1]
    deep = []
    for g in offers:
        key = g["comparisons"]["accepted"]["5000000"]["first_defense"]
        if key:
            test = g["probes"][key]
            assert test["status"] == "preferred" and "5M" in test["checks"]
            deep.append(test)
    assert len(deep) == 7
    assert sum(not (t["capture"] or t["check"] or t["evasion"]) for t in deep) == 6
    g = next(g for g in games if g["game"] == "iapMXt4j")
    for branch, move, gain in (("decision", "g5f3", 96), ("accepted", "c2b2", 74)):
        test = g["probes"][g["comparisons"][branch]["5000000"]["first_defense"]]
        assert (test["move"], test["gap"]) == (move, gain)
