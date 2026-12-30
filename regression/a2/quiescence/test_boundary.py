import json
from collections import Counter

import chess
from freeze import HERE, build


def test_frozen_histories():
    rows = list(map(json.loads, (HERE/"positions.jsonl").read_text().splitlines()))
    assert rows == build()
    assert len({r["history"] for r in rows}) == len(rows)
    roles = Counter(role for r in rows for role in r["roles"])
    assert [roles[k] for k in ("pilot", "extra", "stress", "tip", "decision")] == [50, 48, 11, 24, 44]
    assert roles["unsound"] == 24 and roles["sound"] == 20
    mate = next(r for r in rows if "mate" in r["roles"])
    board = chess.Board(mate["fen"])
    assert sorted(board.san(m) for m in board.legal_moves if board.san(m).endswith("#")) == ["Qh8#", "Rh8#"]


def test_probe_evidence():
    from freeze import POSITIONS
    data = list(map(json.loads, POSITIONS.read_text().splitlines()))
    rows = json.loads((HERE/"coverage.json").read_text())["rows"]
    assert len(rows) == len(data)
    for row, r in zip(rows, data, strict=True):
        assert row["game"] == r["game"]
        assert row["Q0"]["q"] == len(row["visits"])
        v = row["visits"][0]
        assert v["nodes"] == row["Q0"]["q"] and v["score"] == row["Q0"]["score"]
        assert row["Q1"]["hits"] == int(bool(v["quiet_mates"]))
        if v["quiet_mates"]:
            assert row["Q1"]["score"] == 29999 and row["Q1"]["pv"][0] in v["quiet_mates"]
        else:
            assert row["Q0"] == row["Q1"]


def test_classification_and_screen():
    from classify import summarize
    report = summarize()
    assert report == json.loads((HERE/"summary.json").read_text())
    assert report["tip_counts"] == {"tt":3, "finite":20, "mate":1}
    assert report["offers"]["unsound"]["5000000"] == [1,1]
    changes = {(r["game"],r["limit"]):r for r in report["changes"]}
    assert changes["wm6UUcJJ",250000]["verify"] == [0,-520]
    assert changes["ngTq7rqG",1000000]["verify"] == [-379,-79]


def test_matched_search_and_real_cutoffs():
    from freeze import POSITIONS, a
    data = list(map(json.loads, POSITIONS.read_text().splitlines()))
    results = json.loads((HERE/"measurements.json").read_text())
    baseline = {(r["game"],r["branch"],r["budget"]):r["base"]
                for r in json.loads((a.HERE/"screen.json").read_text())["rows"]}
    assert len(results["timing"]) == 100
    assert len(results["rows"]) == 218
    for r in results["rows"]:
        base, variant = r["Q0"], r["Q1"]
        assert data[r["index"]]["game"] == r["game"]
        assert base["hits"] == 0
        assert 0 <= variant["hits"] <= variant["entries"] <= variant["q"]
        if r["branch"] == "resource":
            if r["game"] == "iapMXt4j":
                assert base["pv"][0] == "d8d2" and variant["pv"][0] == "a5d2"
            continue
        ref = baseline[r["game"],r["branch"],r["limit"]]
        assert all(base[k] == ref[k] for k in ("score","pv","depth","nodes","total","q"))
        assert base["total"] == variant["total"]
    paths = json.loads((HERE/"paths.json").read_text())["rows"]
    assert len(paths) == 26
    cutoffs = {r["game"]:r["tip"]["stop"] for r in paths if r["branch"] == "decision"}
    assert cutoffs == {"iapMXt4j":"reverse_futility","ngTq7rqG":"stand_pat"}
