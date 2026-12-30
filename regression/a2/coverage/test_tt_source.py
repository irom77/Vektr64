"""C.3 frozen comparisons. No engine or raw log cache needed."""

import json

import pytest
from tt_source import OUT, a, decode, design


def load(name):
    return json.loads((OUT / f"{name}.json").read_text())


def test_exact_action_and_unchanged_prefix():
    for events in (
        [],
        ["bypass Futility 15 25"],
        ["bypass Reduction 15 25"] * 2,
        ["bypass Reduction 15 26"],
        ["bypass Reduction 16 25"],
    ):
        with pytest.raises(ValueError, match="wrong intervention"):
            decode(events, [], ["lmr", 12, 25], [])
    with pytest.raises(ValueError, match="diverged"):
        decode(["changed", "bypass Reduction 15 25"], [], ["lmr", 12, 25], ["base"])


def test_replay_scope_and_baseline():
    source, path, arms = design()
    manifest = load("manifest")
    assert path == manifest["path"]
    for name, digest in manifest["evidence"].items():
        assert a.digest(OUT / name) == digest
    runs = load("runs")
    assert len(runs) == 7
    assert {k: r["action"] for k, r in runs.items()} == arms
    base = runs["baseline"]
    assert {**base["iterations"][-1], "total": base["total"]} == source["baseline"]
    assert [v["start"] for v in base["defense"] if v.get("stop") == "tt"] == [
        3260682,
        4073176,
        4101967,
    ]
    for name, r in runs.items():
        end = r["iterations"][-1]
        assert end["depth"] == manifest["depth"]
        assert (
            r["depth_nodes"]
            == end["nodes"]
            <= manifest["budget"]
            <= r["total"]
            < manifest["budget"] + 2048
        )
        assert end["pv"][0] == "c6e5"
        assert [line[0]["stored"] for line in r["writers"]] == [
            {"move": "e7e5", "depth": 10, "bound": "Lower", "score": s} for s in (5, 73)
        ]
        assert any(
            v.get("singular", [0])[-1] == 1 and v["tt"]["move"] == "h4h5"
            for v in r["defense"]
        )
        assert any(
            v["ply"] == 8 and v.get("stop") == "tt" and v["score"] == 73
            for v in r["defense"]
        )
        if name == "baseline":
            continue
        writer, action = name.split("_")
        index = int(writer == "second")
        if index:
            assert base["writers"][0] == r["writers"][0]
        line = r["writers"][index]
        if action == "rfp":
            assert line[-1]["stop"] == "beta"
            assert line[-1]["start"] == r["action"][-1]
        else:
            edge = line[1 if action == "castle" else 3]["move"]
            assert edge["start"] == r["action"][-1]
            assert "lmr" not in edge
            assert edge["request"] == line[2 if action == "castle" else 4]["depth"]


def test_cutoffs_before_qb5():
    runs = load("runs")
    alt = load("alternatives")
    assert len(alt["references"]) == 3
    assert len(alt["traces"]) == 4
    for z in alt["traces"]:
        cutoff = z["cutoff"]
        line = next(
            line
            for line in runs[z["arm"]]["writers"]
            if line[-1]["start"] == cutoff["start"]
        )
        assert "e5b5" not in line[-1]["picked"]
        assert line[-1]["cutoff"] == cutoff["target"]
        (pair,) = [
            p
            for h, p in alt["references"].items()
            if h.endswith(" " + cutoff["target"])
        ]
        assert all(
            x["pv"][0] == z["reply"]["target"] and x["score"] > 250 for x in pair
        )
        assert z["reply"]["bound"] == "upper" and z["reply"]["score"] < 0
    assert {
        z["arm"]: z["continuations"][-1].get(
            "stop", z["continuations"][-1].get("outcome")
        )
        for z in alt["traces"]
    } == {
        "first_rfp": "outside_qsearch",
        "second_castle": "beta",
        "second_king": "reverse_futility",
        "second_rfp": "stand_pat",
    }
