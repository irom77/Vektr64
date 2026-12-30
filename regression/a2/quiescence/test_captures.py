"""Validate A2.6A.5 evidence without rebuilding the engine."""
import json

from captures import MODES, HERE, POSITIONS, a, expected
from check_report import summarize


def read(name):
    return json.loads((HERE/f"{name}.json").read_text())


def test_every_capture_probe_is_bounded_and_uses_the_recorded_predecessor():
    doc = read("captures")
    assert doc["dataset"] == a.digest(POSITIONS)
    for name,digest in doc["inputs"].items():
        assert a.digest(HERE/name) == digest
    data = list(map(json.loads,POSITIONS.read_text().splitlines()))
    for pos, probes, base in zip(data,doc["probes"],read("coverage")["rows"],strict=True):
        modes = expected(pos)
        assert probes["Q0"] == base["Q0"]
        for mode in MODES:
            r = probes[mode]
            assert r["hits"] == int(mode in modes)
            assert r["entries"] == 1
            assert r == probes["full" if mode in modes else "Q0"]
            assert r["raw"] == probes["Q0"]["raw"]


def test_matched_capture_evidence():
    doc = read("captures")
    assert len(doc["rows"]) == 218
    for row,old in zip(doc["rows"],read("measurements")["rows"],strict=True):
        assert all(row[k]==old[k] for k in ("index","branch","game","limit"))
        assert all(old["Q0"][k]==v for k,v in row["Q0"].items())
        for mode in MODES:
            r = row[mode]
            assert r["hits"] <= r["entries"] <= r["q"]
            if row["branch"]!="resource":
                assert r["total"] == row["Q0"]["total"]
    report = read("capture-summary")
    fork = report["horizon"]["fork"]
    assert all(v["pv"][0]=="b2g7" for v in fork["one_ply"].values())
    assert fork["depths"][2]["pv"][0]=="f5g7"
    nx = doc["probes"][report["horizon"]["resource"]["index"]]
    assert nx["Q0"]["score"]==19 and nx["cover"]["score"]==-39
    assert nx["uncover"] == nx["full"]
    assert report["metrics"]["Q0"]["tip_mae"] == 189.2
    recomputed = summarize("captures","capture",MODES)
    assert all(report[k]==v for k,v in recomputed.items())
    assert len(report["endpoints"])==20
    assert sum(x["gain"] for x in report["endpoints"] if not x["capture"])==589
