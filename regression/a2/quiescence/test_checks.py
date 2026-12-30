import json

from freeze import HERE, POSITIONS, a


def test_quiet_check_screen():
    from checks import MODES, expected
    doc = json.loads((HERE/"checks.json").read_text())
    assert doc["dataset"] == a.digest(POSITIONS)
    data = list(map(json.loads, POSITIONS.read_text().splitlines()))
    assert len(doc["probes"]) == len(data)
    for row, pos in zip(doc["probes"], data, strict=True):
        wanted = expected(pos["fen"])
        for mode in MODES:
            assert sorted(row[mode]["added"]) == sorted(wanted[mode])
            if not wanted[mode]:
                assert row[mode] == row["Q0"]
        if "mate" in pos["roles"]:
            assert row["Q2"]["score"] == 29999
            assert row["few"]["score"] == row["safe"]["score"] == 29999


def test_matched_check_decisions():
    from checks import MODES
    from check_report import summarize
    doc = json.loads((HERE/"checks.json").read_text())
    original = json.loads((HERE/"measurements.json").read_text())
    for r, baseline in zip(doc["rows"],original["rows"],strict=True):
        assert (r["game"],r["branch"],r["limit"]) == (baseline["game"],baseline["branch"],baseline["limit"])
        assert all(baseline["Q0"][k] == v for k,v in r["Q0"].items())
        for m in MODES:
            if r["branch"] != "resource":
                assert r[m]["total"] == r["Q0"]["total"]
    summary = summarize()
    assert summary == json.loads((HERE/"check-summary.json").read_text())
    for m in MODES:
        stats = summary["metrics"][m]
        assert stats["tip_n"] == 20
        assert len(stats["coverage"]) == 4
    assert summary["metrics"]["Q0"]["tip_mae"] == 189.2
    assert all(r["tried"] for r in summary["metrics"]["Q2"]["coverage"].values())
    assert all(r["tried"] for r in summary["metrics"]["safe"]["coverage"].values())
