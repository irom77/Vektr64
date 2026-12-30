"""Check archived A2.5 evidence without running engines."""
import json
from collections import Counter

import chess

from assess import evidence, interval, loss, read
from score_screen import EXTRA, board_key, examples
from screen import BUDGETS, MODES, OUT, a, tasks


def test_paired_screen():
    doc = read("screen.json")
    champ = json.loads(a.SAVED.read_text())
    fixtures = a.comp.load()
    assert doc["inputs"][str(a.NET)] == champ["network_sha256"]
    assert doc["inputs"][str(OUT/"interventions.json")] == a.digest(OUT/"interventions.json")
    assert len(doc["rows"]) == 576
    for row, (fixture, branch, n) in zip(doc["rows"],
            ((c, b, n) for c,b,_ in tasks(fixtures) for n in BUDGETS), strict=True):
        assert (row["game"], row["branch"], row["budget"]) == (fixture["game"], branch, n)
        assert row["base"]["hits"] == 0 < row["selective"]["hits"]
        for mode in MODES:
            r = row[mode]
            assert r["total"] == (n+2047)//2048*2048
            assert 0 < r["q"] <= r["total"] and r["nodes"] <= r["total"]
        baseline = champ["results"][fixture["game"]]
        if branch == "position" or n == 250000:
            ref = baseline["searches"][str(n)] if branch=="position" else baseline["decision"]
            assert all(ref[k] == row["base"][k] for k in ("nodes", "depth", "pv", "score"))


def test_forced_moves_and_expansion():
    doc = read("decisions.json")
    assert doc["inputs"][str(EXTRA)] == a.digest(EXTRA)
    assert len(doc["rows"]) == 109
    data = {g:(group,h,offer,branch,b) for g,group,h,offer,branch,b in examples()}
    keys = {board_key(h) for _,_,h in tasks(a.comp.load())}
    screen = {(r["game"],r["branch"],r["budget"]):r for r in read("screen.json")["rows"]}
    for row in doc["rows"]:
        group,h,offer,branch,budgets = data[row["game"]]
        assert row["offer"] == offer and row["group"] == group
        assert set(row["moves"]) == set(map(str,budgets))
        if branch=="extra":
            assert board_key(h) not in keys
            keys.add(board_key(h))
        for move, score in row["forced"].items():
            assert score["pv"][0] == move
        for n, pair in row["moves"].items():
            for mode in MODES:
                assert pair[mode]["pv"][0] in row["forced"]
                if branch!="extra":
                    assert pair[mode]==screen[row["game"],branch,int(n)][mode]
    extra = list(map(json.loads, EXTRA.read_text().splitlines()))
    assert len(set(x["game"] for x in extra)) == 48
    for x in extra:
        board = chess.Board()
        for m in x["history"].split():
            board.push_uci(m)
        before = a.comp.material(board)
        for m in x["line"]:
            board.push_uci(m)
        assert before-a.comp.material(board) == 100*x["delta"] in (200,300)


def test_loss_and_boundaries():
    row = dict(best="a",forced={m:dict(score=n, mate=None) for m,n in zip("abc",[10,20,-140])})
    assert loss(row,"b")==0 and loss(row,"c")==150
    row["forced"]["c"]["mate"] = -3
    assert loss(row,"c") is None
    assert interval([-1,-1]) == "-1.0 [-1.0, -1.0]"
    assert len(list(evidence())) == 111


def test_timing_and_controls():
    timed = read("timing.json")["rows"]
    assert len(timed)==200
    assert set(Counter((r["game"],r["first"]) for r in timed).values())=={1}
    controls = read("controls.json")
    assert controls["screen_sha256"]==a.digest(OUT/"screen.json")
    actual = {(r["game"],int(n)):v for r in controls["rows"] for n,v in r["changes"].items()}
    expected = {(r["game"],r["budget"]):[r[m]["pv"][0] for m in MODES]
                for r in read("screen.json")["rows"] if r["group"] in ("attack","material","balanced")
                and r["base"]["pv"][0]!=r["selective"]["pv"][0]}
    assert actual == expected


def test_severe_changes_rechecked():
    confirm = read("confirmation.json")
    assert confirm["decisions_sha256"] == a.digest(OUT/"decisions.json")
    expected = set()
    for row in read("decisions.json")["rows"]:
        if row["group"] in ("sound","unsound"):
            for n, trial in row["moves"].items():
                x,y = [loss(row, trial[m]["pv"][0]) for m in MODES]
                if (x>150)!=(y>150):
                    expected.add((row["game"],n))
    assert {(r["game"],n) for r in confirm["rows"] for n in r["changes"]}==expected
    assert all(r["pv"][0]==m for row in confirm["rows"] for m,r in row["forced"].items())
