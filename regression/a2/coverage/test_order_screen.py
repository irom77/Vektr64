"""B.5 evidence checks. Run without either engine."""

from collections import Counter
import json

from order_features import mate_moves
from order_report import analyze, examples, groups, include_killers, load, rerank
from order_sample import OUT, walk
from freeze_defenses import a


def test_order_fixture_and_reference_alignment():
    for name, digest in load("manifest")["evidence"].items():
        assert a.digest(OUT / name) == digest
    labels = load("labels")
    single = load("confirmed")
    assert len(labels) == 232 and set(single) == set(labels)
    for h, top in labels.items():
        b = walk(h)
        assert len(top) == min(b.legal_moves.count(), 3)
        assert len({x["depth"] for x in top}) == 1
        assert len({x["move"] for x in top}) == len(top)
        assert all(b.parse_uci(x["move"]) for x in top)
        assert all(x["cp"] >= y["cp"] for x, y in zip(top, top[1:]))
        for m in single[h]["pv"]:
            b.push_uci(m)


def test_quiet_reranking_preserves_legal_inventory_and_fixed_slots():
    rows = list(examples())
    assert Counter(r["sample"] for r in rows) == dict(miss=78, screen=197, case=9, control=35)
    for r in rows:
        b = walk(r["history"])
        assert sorted(r["order"]) == sorted(m.uci() for m in b.legal_moves)
        assert set(r["features"]) == {
            m.uci() for m in b.legal_moves if not b.is_capture(m) and not m.promotion
        }
        assert all(
            score >= r["ordering"][i + 1][1] for i, (_, score) in enumerate(r["ordering"][:-1])
        )
    signals = load("metrics")["missed"]["signals"]
    for r in rows + include_killers(rows):
        for s in signals:
            alt = rerank(r, s)
            assert set(alt) == set(r["order"])
            assert all(m == alt[i] for i, m in enumerate(r["order"]) if m not in r["free"])


def test_cross_game_screen_and_rank_ceiling():
    rows = list(examples())
    split = groups(rows)
    assert len(split["missed"]) == len({r["history"] for r in split["all_visits"]}) == 39
    assert {r["game"] for r in split["missed"]}.isdisjoint(r["game"] for r in split["other"])
    assert len(split["other"]) == 155 and len(split["confirmed"]) == 124
    assert len(split["ordinary"]) == 35 and len(split["sound"]) == 40
    for allow, file in ((False, "metrics"), (True, "killers")):
        report = load(file)
        assert analyze(rows, allow) == report
        missed = report["missed"]
        assert missed["incumbent_tt"] == 32
        for k, x in missed["signals"].items():
            assert x["reachable3"] == (20 if allow else 9)
            if x["top3"] > x["original3"]:
                y = report["confirmed"]["signals"][k]
                assert allow and y["top3"] < y["original3"]


def test_iap_verification_is_separate_from_ordinary_visit():
    raw = {
        r["branch"]: r
        for r in map(json.loads, (OUT / "snapshots.jsonl").read_text().splitlines())
        if r["sample"] == "case"
    }
    v = raw["Nxe5"]
    assert v["excluded"] == "h4h5"
    parent = v["ordinary"][-1]
    assert parent["rank"] == 2 and parent["picked"] == ["h4h5"] and parent["stop"] == "beta"
    assert parent["singular"][-1] == 1
    case = {r["branch"]: r for r in examples() if r["sample"] == "case"}
    for name, before, after in [("c4", 21, 8), ("Bg5", 8, 3), ("Nd4", 5, 2)]:
        r = case[name]
        assert r["rank"] == before
        assert rerank(r, "combined").index(r["target"]) + 1 == after
    b = walk(case["c4"]["history"])
    b.push_uci("c3c4")
    assert {"b2h8", "h1h8"} <= mate_moves(b)
