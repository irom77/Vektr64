"""Offline regression checks for A2.6C.1–2, including transposition provenance."""

import json
from collections import Counter

import pytest
from order_sample import walk
from tt_compare import MARGIN, OUT, a, gap, history, rows, sources
from tt_origin import link, parse


def load(name):
    return json.loads((OUT / f"{name}.json").read_text())


def comparisons():
    return list(map(json.loads, (OUT / "comparison.jsonl").read_text().splitlines()))


def test_bounds_and_uncertain_reference():
    ref = [{"score": s, "mate": None} for s in (-140, -100)]
    assert gap({"score": -50, "bound": "lower"}, ref) == 50
    assert gap({"score": -50, "bound": "upper"}, ref) == 0
    assert gap({"score": -120, "bound": "exact"}, ref) == 0
    assert gap({"score": -200, "bound": "upper"}, ref) == -60
    assert gap({"score": -200, "bound": "lower"}, ref) == 0
    ref[0]["mate"] = 3
    assert gap({"score": 0, "bound": "exact"}, ref) is None


def test_rejected_write_cannot_supply_a_read():
    log = """origin 12 e2e4
enter 1 1 n 1 0 1 3 10 false -
rejected 5
leave 5 20 lower
origin 12 e2e4
enter 2 1 n 1 0 1 8 10 false -
tt 7 Lower 30 e7e5
stop tt
leave 9 30 lower
iteration 2 9 -30 e2e4
counts 2 9 0 1 false
total 9 2 -30"""
    _, _, vs = parse(log, [])
    assert vs[0]["rejected"]
    with pytest.raises(ValueError, match="unmatched"):
        link(vs, ["e2e4"], "ordinary", vs[1])


def test_writes_are_completed_matching_entries():
    for name, digest in load("manifest")["inputs"].items():
        assert a.digest(OUT.parent / name) == digest
    for name, digest in load("manifest")["evidence"].items():
        assert a.digest(OUT / name) == digest
    data = rows()
    assert Counter(r["group"] for r in data) == {
        "miss": 39,
        "correct": 83,
        "disagree": 41,
        "case": 1,
    }
    assert sum(len(r["hits"]) for r in data) == 45
    for r in data:
        for h in r["hits"]:
            read = h["read"]
            writes = h["writes"]
            assert read["route"] == r["path"]
            assert read["tt"] == writes[-1]["stored"]
            assert read["score"] == read["tt"]["score"]
            assert read["nodes"] == 1 and read["stop"] == "tt"
            assert [w["end"] for w in writes] == sorted(w["end"] for w in writes)
            for w in writes:
                assert w["hash"] == read["hash"]
                assert w["start"] + w["nodes"] == w["end"] <= read["start"]
                assert w["child"]["score"] == -w["score"]
                assert w["edge"]["result"]["score"] == w["score"]
                assert w["written_move"] in ("-", w["best"])
                b = walk(" ".join([r["root"], *w["route"]]))
                assert b.board_fen() == walk(history(r)).board_fen()
                b.push_uci(w["best"])


def test_source_and_response_comparisons():
    refs = load("references")
    for h, pair in refs.items():
        assert len(pair) == 2
        for ref in pair:
            walk(" ".join([h, *ref["pv"]]))
    results = comparisons()
    assert len(results) == 36
    for z, (r, hit, first, last) in zip(results, sources(rows(), refs), strict=True):
        assert z["history"] == history(r)
        assert z["source"] == last["start"]
        assert z["first"] == (first and first["start"])
        assert z["gap"] == gap(last, refs[history(r)])
        assert z["evidence"][-1]["line"][0]["start"] == last["child"]["start"]
    bad = [z for z in results if z["group"] == "miss" and z["gap"] >= MARGIN]
    assert len(bad) == 15
    assert all(z["evidence"][-1]["reply_gap"] <= -MARGIN for z in bad)
    assert Counter(z["evidence"][-1]["line"][0]["outcome"] for z in bad) == {
        "full_depth": 12,
        "reduced_only": 3,
    }


def test_iap_origin_and_castling_line():
    r = next(r for r in rows() if r["group"] == "case")
    assert [h["read"]["start"] for h in r["hits"]] == [3260682, 4073176, 4101967]
    assert {h["writes"][-1]["start"] for h in r["hits"]} == {2444869}
    z = next(z for z in comparisons() if z["group"] == "case")
    assert z["first"] == 2411154
    for e in z["evidence"]:
        assert e["best"] == "e7e5"
        assert [(v["target"], v["outcome"]) for v in e["line"]] == [
            ("e1c1", "reduced_only"),
            ("a8c8", "full_depth"),
            ("c1b2", "reduced_only"),
            ("e5b5", "reverse_futility"),
        ]
