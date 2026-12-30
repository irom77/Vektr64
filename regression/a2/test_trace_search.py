"""Audit the saved trace and the parser without needing a local champion file."""
import json
from collections import Counter

import pytest

import trace_search as t


def test_aborted_attempt_is_not_a_score():
    log = """enter 1 0 n 1 -32000 32000 0 0 false -
generated 20
pick 1 e2e4 1 -32000
request 0 0
result 32 2 false
leave 21 32 exact
counts 1 21 20 1 false
iteration 1 21 32 e2e4
enter 2 0 n 2 10 54 21 0 false -
generated 20
pick 1 e2e4 22 10
result 0 23 true
leave 23 0 aborted
counts 2 23 20 2 true
total 23 1 32"""
    iterations, counts, visits = t.parse(log, ["e2e4"])
    assert len(iterations) == 1 and counts[-1]["aborted"]
    assert visits[-1]["outcome"] == "aborted"
    assert "score" not in visits[-1] and "score" not in visits[-1]["move"]["result"]
    with pytest.raises(ValueError):
        t.parse(log.split("total")[0], ["e2e4"])


def test_move_classification():
    move = dict(result={"bound": "upper"}, lmr={"bound": "upper"})
    node = dict(move=move, mode="n")
    assert t.classify(node) == "reduced_only"
    move["restore"] = True
    assert t.classify(node) == "full_depth"
    assert t.classify(dict(node, move={"skip": "futility"})) == "futility"
    assert t.classify(dict(mode="q", omitted=True)) == "outside_qsearch"
    assert t.classify(dict(mode="q", see=True)) == "see"
    assert t.classify(dict(mode="q", bound="lower", stop="stand_pat")) == "stand_pat"


def test_saved_traces():
    doc = json.loads((t.HERE/"traces.json").read_text())
    assert doc["inputs"][str(t.LINES)] == t.digest(t.LINES)
    data = doc["traces"]
    assert doc["outcomes"] == Counter(r["outcome"] for r in data)
    for r, target in zip(data, t.targets(), strict=True):
        game, branch, budget, board, path, status, expected = target
        assert (r["game"], r["branch"], r["budget"], r["path"], r["status"]) == (
            game, branch, budget, list(path), status)
        boards = [board.copy()]
        for mv in path:
            b = boards[-1].copy()
            b.push_uci(mv)
            boards.append(b)
        final = r["iterations"][-1]
        assert final["pv"] == expected["pv"]
        assert final["score"] == expected["score"] * (-1 if branch == "offered" else 1)
        assert final["depth"] == expected["depth"] and final["nodes"] == expected["nodes"]
        assert r["root"]["bound"] == "exact" and r["root"]["score"] == final["score"]
        for i, count in zip(r["iterations"], r["counts"]):
            assert i["nodes"] == count["nodes"] >= count["qnodes"]
            assert not count["aborted"] and count["iteration"] == i["depth"]
        assert r["counts"][-1]["aborted"] and r["counts"][-1]["nodes"] >= budget
        for v in r["visits"] + r["replies"] + r["qexamples"]:
            assert v["bound"] == t.bound(v["score"], v["alpha"], v["beta"])
            b = boards[v["ply"]]
            assert b.is_check() == v["check"]
            for mv in v["order"]:
                b.parse_uci(mv)
            if "move" in v:
                assert v["order"][v["move"]["rank"]-1] == path[v["ply"]]
            if v.get("stop") == "stand_pat":
                assert v["fresh"] >= v["static"] == v["score"] >= v["beta"]


def test_priority_example():
    data = json.loads((t.HERE/"traces.json").read_text())["traces"]
    r = next(r for r in data if r["game"] == "iapMXt4j" and
             r["branch"] == "decision" and r["budget"] == 5000000)
    move = r["visits"][-1]["move"]
    child = r["replies"][-1]
    assert move["request"] - move["reduction"] == child["depth"] == 11
    assert child["stop"] == "tt" and child["tt"]["depth"] >= move["request"]
    assert child["nodes"] == 1 and child["bound"] == "lower"


def test_verified_defenses_and_cutoffs():
    traces = json.loads((t.HERE/"traces.json").read_text())["traces"]
    rows = [r for r in traces if r["status"] == "preferred"]
    assert len(rows) == 78
    assert Counter(r["outcome"] for r in rows) == {"reduced_only": 45, "full_depth": 33}
    shallow = 0
    for r in rows:
        parent, child = r["visits"][-1], r["replies"][-1]
        assert child["parent"] == parent["id"]
        m = parent["move"]
        assert child["depth"] == m["request"] - m.get("reduction", 0)
        if child.get("stop") == "tt":
            assert child["nodes"] == 1 and child["tt"]["depth"] >= child["depth"]
            shallow += child["tt"]["depth"] < m["request"]
    assert shallow == 15
