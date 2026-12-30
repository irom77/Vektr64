"""Check the saved A2.6A.6 replay matrix without rerunning search."""
import json

from interactions import HERE, PATHS, POSITIONS, a, matrix


def evidence():
    return json.loads((HERE / "interactions.json").read_text())


def test_interaction_coverage_and_baseline():
    doc = evidence()
    for p in (POSITIONS, PATHS):
        assert doc["inputs"][p.name] == a.digest(p)
    manifest = json.loads((HERE / "manifest.json").read_text())
    assert doc["inputs"][a.NET.name] == manifest[str(a.NET)]
    games = {r["game"]: r for r in map(json.loads, (HERE.parent / "lines.jsonl").read_text().splitlines())}
    assert len(doc["rows"]) == 54
    for path in json.loads(PATHS.read_text())["rows"]:
        if path["branch"] != "decision":
            continue
        game = path["game"]
        rows = [r for r in doc["rows"] if r["game"] == game]
        assert [r["modes"] for r in rows] == list(matrix(game))
        ref = games[game]["comparisons"]["decision"][str(path["budget"])]["champion"]
        assert all(ref[k] == v for k, v in rows[0]["root"].items())
        for r in rows:
            assert r["root"]["depth"] == ref["depth"]
            assert r["total"] == rows[0]["total"]
            assert set(r["moves"]) == set(r["modes"])
            for move, trial in r["moves"].items():
                assert trial["hits"] <= trial["entries"] <= trial["nodes"]
                if "full" in r["modes"][move]:
                    assert trial["hits"] == trial["entries"]
                elif "mate" not in r["modes"][move]:
                    assert not trial["hits"]


def test_reduction_controls_access_to_quiescence():
    rows = {r["modes"]["c3c4"]:r for r in evidence()["rows"] if "c3c4" in r["moves"]}
    assert all(r["root"]["pv"][0] == "c6e5" for r in rows.values())
    assert rows["base+full"]["moves"]["c3c4"]["entries"] == 0
    assert rows["rfp+mate"]["moves"]["c3c4"]["hits"] == 1
    assert rows["lmr+rfp"]["bypass"] == ["Reduction"]
    assert rows["lmr+full"]["moves"]["c3c4"]["score"] == 15
    combined = rows["lmr+d2+full"]
    assert combined["fork"]["bound"] == "lower"
    assert combined["ancestors"][0] == [14, "e7c5", -16, "exact", -23]
    assert combined["root"]["pv"][14] == "e7f6"


def test_scout_and_incumbent_are_separable():
    rows = {(r["modes"]["b2g7"],r["modes"]["f5g7"]):r for r in evidence()["rows"]
            if "f5g7" in r["moves"]}
    for mode in ("base", "wide"):
        assert rows["base", mode]["moves"]["f5g7"]["score"] == -19
    assert rows["base","d2"]["target_children"][0]["stop"] == "reverse_futility"
    assert rows["base","d2+rfp"]["moves"]["f5g7"]["score"] == 39
    assert rows["d2","base"]["moves"]["b2g7"]["bound"] == "upper"
    assert {k for k,r in rows.items() if r["root"]["pv"][0] == "g4d7"} == {
        ("base","d10"), ("d2","d10")}
