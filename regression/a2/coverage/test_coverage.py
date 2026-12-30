"""Validate frozen B.1–B.4 evidence without rerunning engines."""

from collections import Counter
import chess

from evidence import HERE, read, render
from freeze_defenses import LIMITS, a, json
from map_lines import DEEP, PATHS, board
from simultaneous import DEPTH, matrix
from trace_defenses import WATCH


def test_frozen_baseline():
    manifest = read("manifest")
    for name, digest in manifest["evidence"].items():
        assert a.digest(HERE / name) == digest
    data = list(map(json.loads, (HERE / "positions.jsonl").read_text().splitlines()))
    assert len({r["history"] for r in data}) == len({r["fen"] for r in data}) == len(data) == 197
    counts = Counter(role for r in data for role in r["roles"])
    assert [
        counts[k]
        for k in ("decision", "unsound", "sound", "pilot", "persistent", "extra", "stress")
    ] == [44, 24, 20, 50, 6, 48, 11]
    for row in data:
        pos = chess.Board()
        for mv in row["history"].split():
            pos.push_uci(mv)
        assert pos.fen() == row["fen"]
        assert list(map(int, row["baseline"])) == list(LIMITS)
        for n, root in row["baseline"].items():
            assert root["nodes"] <= root["total"]
            assert int(n) <= root["total"] < int(n) + 2048
            assert pos.parse_uci(root["pv"][0])


def test_reference_provenance_and_transposition():
    tree = read("tree")["rows"]
    assert set(tree) == set(PATHS)
    for key, row in tree.items():
        assert row["path"] == PATHS[key]
        assert board(row["path"]).fen() == row["fen"]
        assert set(row["sf"]) == ({"2", "5", "20"} if key in DEEP else {"2", "5"})
        for result in row["sf"].values():
            assert result["pv"][0] == row["path"][-1]
            board(row["path"][:-1] + result["pv"])
    assert tree["Qe5"]["fen"] == board(PATHS["Nxf5"][:-1]).fen()
    for key, row in read("branches"):
        ref = row["reference"]
        assert ref["pv"][0] == row["path"][-1]
        assert row["black_cp"] == (-1 if row["stm"] == "white" else 1) * ref["score"]
        board(row["path"][:-1] + ref["pv"])


def test_visit_level_evidence():
    traces = read("traces")
    assert set(traces) == set(WATCH)
    paths = dict(PATHS)
    paths.update({k: r["path"] for k, r in read("branches")})
    for group in (traces, read("more-traces")):
        for key, row in group.items():
            q = row["fresh_stm"]
            assert board(paths[key] + q["line"]).fen() == q["end"]
    for key, stop in (("c4", "reverse_futility"), ("Nd4", "tt"), ("Bg5", "tt"), ("Nxe5", "tt")):
        v = next(v for v in reversed(traces[key]["visits"]) if v.get("move"))
        assert v["move"]["result"]["nodes"] == 1
        assert v["children"][0]["stop"] == stop


def test_matrix_is_paired_and_scoped():
    rows = read("results")
    assert [(r["group"], r["policy"], r["first"]) for r in rows] == list(matrix())
    assert len(read("followup")) == 12
    refs = {k: v["sf"]["20"]["score"] for k, v in read("tree")["rows"].items() if k in DEEP}
    refs.update({k: r["black_cp"] for k, r in read("branches")})
    for r in rows + read("followup") + read("ablation"):
        f, d = r["fixed"], r["matched"]
        assert f["total"] == rows[0]["fixed"]["total"]
        assert d["root"]["depth"] == DEPTH
        if f["root"]["depth"] == DEPTH:
            assert f["root"] == d["root"]
        for result in (f, d):
            board(result["root"]["pv"])
            for e in result["events"]:
                assert e["key"] in r["targets"] and e["iteration"] >= r["first"]
                assert e["qentries"] <= e["nodes"]
            for i, key, score in result["references"]:
                assert r["policy"] == "reference" and i >= r["first"]
                assert key in r["targets"] and refs[key] == score
            for i, key, kind, _ in result["bypass"]:
                assert i >= r["first"] and key in r["targets"]
                if r["policy"] == "restore":
                    assert kind == "Reduction"
    assert (HERE / "matrix.md").read_text() == render()


def test_recoveries_against_equal_cost_champion():
    rows = read("results") + read("followup") + read("ablation")
    normal = [r for r in rows if r["policy"] != "reference"]
    assert len(normal) == 59
    assert all(r["fixed"]["root"]["pv"][0] == "c6e5" for r in normal)
    successes = [r for r in normal if r["matched"]["root"]["pv"][0] != "c6e5"]
    controls = read("equal-cost")
    assert {str(r["matched"]["root"]["nodes"]) for r in successes} == set(controls)
    assert sorted(
        (len(r["targets"]), r["policy"], r["matched"]["root"]["pv"][0]) for r in successes
    ) == [(9, "d6", "d8e7"), (13, "d4", "d8e7"), (13, "d6", "h7h6")]
    for n, root in controls.items():
        assert int(n) <= root["total"] < int(n) + 2048
        assert root["pv"][0] == "c6e5"
    assert all(r["first"] == 16 and r["fixed"]["root"]["depth"] == 15 for r in successes)
