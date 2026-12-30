"""Audit experiment coverage, visit isolation and evidence without running engines."""
import json
from collections import Counter

import interventions as a


def test_independent_replays():
    doc = json.loads(a.RESULTS.read_text())
    assert doc["inputs"][str(a.TRACES)] == a.digest(a.TRACES)
    traces = json.loads(a.TRACES.read_text())["traces"]
    assert [r["index"] for r in doc["cases"]] == [
        i for i, t in enumerate(traces) if t["status"] == "preferred"]
    assert Counter(k for r in doc["cases"] for k in r["isolated"]) == {
        "lmr": 45, "tt": 32, "rfp": 2, "null": 3, "iir": 2}
    for row in doc["cases"]:
        trace = traces[row["index"]]
        base = trace["iterations"][-1]
        assert row["baseline"] == base
        assert list(row["isolated"]) == list(a.actions(trace))
        before = trace["visits"][-1]["move"]
        child = trace["replies"][-1]
        for mode, result in row["isolated"].items():
            assert result["first"] == [base["depth"], child["start"]]
            assert result["hits"] == 1
            move = result["move"]
            for key in ("rank", "start", "alpha", "request"):
                assert move[key] == before[key]
            if mode == "lmr":
                assert "lmr" not in move and result["children"][0]["depth"] == move["request"]
                assert "branch_no_lmr" in row
            else:
                assert move.get("reduction") == before.get("reduction")
                assert result["children"][0]["depth"] == child["depth"]
            if mode == "tt":
                assert result["children"][0]["tt"] == child["tt"]
                assert result["children"][0].get("stop") != "tt"
                assert set(map(int, row["fresh"])) == {child["depth"], before["request"]}
            assert result["matched"]["depth"] == base["depth"]
            assert result["total"] == trace["counts"][-1]["nodes"]
            original = row["original"][mode]
            assert original["matched"]["depth"] == row["decision"]["depth"]
            if not original["fixed_hits"]:
                assert original["fixed"] == row["decision"]
        for key in ("branch_no_lmr", "decision_no_lmr"):
            if key in row:
                assert row[key]["matched"]["depth"] == row[key]["control"]["depth"]


def test_root_recoveries_and_negative_controls():
    rows = json.loads(a.RESULTS.read_text())["cases"]
    changes = {(r["game"], k, r["budget"], v["fixed"]["pv"][0])
               for r in rows if r["branch"] == "decision"
               for k, v in r["isolated"].items() if v["fixed"]["pv"][0] != r["decision"]["pv"][0]}
    assert changes == {("13qKMwHi", "lmr", 50000, "h5f4"), ("KRXskvuP", "lmr", 50000, "c3e4")}
    for row in rows:
        if row["budget"] == 5000000 and row["game"] in ("iapMXt4j", "ua63qkWw"):
            for test in row["original"].values():
                assert test["fixed"]["pv"][0] == row["decision"]["pv"][0]
    checked = json.loads((a.RESULTS.with_name("changed.json")).read_text())
    assert checked["inputs"][str(a.RESULTS)] == a.digest(a.RESULTS)
    for case in checked["comparisons"]:
        for mv, scores in case["scores"].items():
            assert set(scores) == {"2000000", "5000000"}
            assert all(score["pv"][0] == mv for score in scores.values())


def test_leaf_coverage_and_orientation():
    doc = json.loads((a.RESULTS.with_name("leaves.json")).read_text())
    assert doc["inputs"][str(a.TRACES)] == a.digest(a.TRACES)
    traces = json.loads(a.TRACES.read_text())["traces"]
    assert sorted(i for x in doc["leaves"] for i in x["indices"]) == [
        i for i, t in enumerate(traces) if t["status"] in ("preferred", "endpoint")]
    for leaf in doc["leaves"]:
        for i in leaf["indices"]:
            t = traces[i]
            if t["status"] == "preferred":
                assert leaf["raw"] == t["replies"][-1]["static"]
        if leaf["line"]:
            assert leaf["endpoint_ref"] == (-1)**len(leaf["line"]) * leaf["endpoint"]["score"]
