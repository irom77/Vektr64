"""C.4. Verify quiet defenses in the original search, then remove path constraints."""

import json
from concurrent.futures import ThreadPoolExecutor
from functools import cache

import chess.engine
from tt_source import OUT as SOURCE
from tt_source import STATE, a, design, parse, run
from vektr_ops import compensation as c
from vektr_ops import regression as g

OUT = SOURCE.parent / "retry"
BUILD = STATE / "retry"
BIN = BUILD / "release/examples/search_trace"
FLOORS = (3, 5, 7)
TAGS = ("quiet_retry ", "quiet_result ", "king_retry ", "retry_counts ", "bypass ")


def load(name):
    return json.loads((SOURCE / (name + ".json")).read_text())


def local():
    r, path, arms = design()
    for z in load("alternatives")["traces"]:
        arm = z["arm"]
        p = path[:-1] + [z["cutoff"]["target"], z["reply"]["target"]]
        for floor in (0, *FLOORS):
            yield (arm, p, arms[arm], "quiet", floor, str(z["reply"]["start"]))
    scope = f"12:{r['hits'][-1]['writes'][-2]['start']}"
    yield ("branch", path, [], "king", 0, scope)
    yield ("branch", path, [], "king", 3, scope)
    for mode in ("quiet", "both"):
        for floor in FLOORS:
            yield ("branch", path, [], mode, floor, scope)


digest = cache(a.digest)


def capture(job):
    root, args = job
    path = BUILD / a.fingerprint([digest(BIN), digest(a.NET), root, args])
    if not path.exists():
        path.write_text(run(BIN, root, *args))
    return path.read_text().splitlines()


def local_job(item, limit):
    r, _, _ = design()
    _arm, path, action, mode, floor, scope = item
    opts = ["verify", mode, floor, scope] if floor else ["source"]
    return r["root"], [limit, 15, 16, *path, "--", *opts, 8, *action]


def clean(lines):
    return [s for s in lines if not s.startswith(TAGS)]


def decode(lines, path):
    return parse("\n".join(clean(lines)), path)


def summarize(lines):
    counts = [
        list(map(int, s.split()[1:])) for s in lines if s.startswith("retry_counts ")
    ]
    return counts[-1][1:] if counts else [0] * 4


def cases(held=False):
    if not held:
        for x in c.load():
            if "before" in x:
                b = g.replay(x)
                b.pop()
                offer = b.pop().uci()
                for n in (250000, 5000000):
                    yield dict(
                        x,
                        history=" ".join(x["history"].split()[:-2]),
                        offer=offer,
                        scores={offer: x["forced"], x["best"]: x["before"]},
                        budget=n,
                    )
    for x in g.load_cases():
        if (x["split"] == "held-out") == held:
            yield dict(x, budget=250000)


def general(job):
    x, mode, floor = job
    b = chess.Board()
    for m in x["history"].split():
        b.push_uci(m)
    path = [next(iter(b.legal_moves)).uci()]
    opts = ["verify", mode, floor, "global"] if floor else ["source", 1]
    lines = capture((x["history"], [x["budget"], 99, 99, *path, "--", *opts]))
    it, counts, _ = decode(lines, path)
    return it[-1], counts[-1]["nodes"], summarize(lines)


def batch(pool, rows, modes):
    return list(pool.map(general, [(x, m, f) for x in rows for m, f in modes]))


base = [("off", 0)]


def modes(f):
    return [(m, f) for m in ("king", "quiet", "both")]


def referee(job):
    history, move, offer = job
    path = BUILD / ("sf-" + a.fingerprint(["Stockfish 19", history, move, offer]))
    if not path.exists():
        board = chess.Board()
        for uci in history.split():
            board.push_uci(uci)
        with chess.engine.SimpleEngine.popen_uci(
            "tools/stockfish-linux-x86-64-universal"
        ) as sf:
            assert sf.id["name"] == "Stockfish 19"
            g.configure(sf)
            value = (
                c.search(sf, board, c.REFERENCE_NODES, move)["score"]
                if offer
                else g.evaluate(sf, board, move)
            )
        path.write_text(str(value))
    return int(path.read_text())


def evaluate(pool, rows, variants):
    results = batch(pool, rows, variants)
    pending = {}
    entries = []
    for i, (it, n, counts) in enumerate(results):
        x = rows[i // len(variants)]
        move = it["pv"][0]
        key = x["history"], move, "offer" in x
        if move not in x["scores"] and key not in pending:
            pending[key] = pool.submit(referee, key)
        mode, floor = variants[i % len(variants)]
        group = str(x["budget"]) if "offer" in x else "pilot"
        entries.append(
            (
                x,
                key,
                {
                    "game": x["game"],
                    "set": group,
                    "mode": mode + str(floor),
                    "move": move,
                    "nodes": n,
                    "depth": it["depth"],
                    "counts": counts,
                    "chosen": x.get("group") if move == x.get("offer") else None,
                },
            )
        )
    for x, key, row in entries:
        value = pending[key].result() if key in pending else x["scores"][row["move"]]
        row.update(score=value, loss=max(0, max(x["scores"].values()) - value))
    return [row for _, _, row in entries]


def summary(rows):
    baseline = {(r["set"], r["game"]): r for r in rows if r["mode"] == "off0"}
    out = {}
    for name, mode in dict.fromkeys((r["set"], r["mode"]) for r in rows):
        group = [r for r in rows if (r["set"], r["mode"]) == (name, mode)]
        pairs = [(r, baseline[name, r["game"]]) for r in group]
        n = len(group)
        out.setdefault(mode, {})[name] = {
            "n": n,
            "loss": sum(r["loss"] for r in group) / n,
            "delta": sum(r["loss"] - b["loss"] for r, b in pairs) / n,
            "depth": sum(r["depth"] for r in group) / n,
            "cost": sum(b["depth"] - r["depth"] for r, b in pairs) / n,
            "unsound": sum(r["chosen"] == "unsound" for r in group),
            "sound": sum(r["chosen"] == "sound" for r in group),
            "solved": sum(r["loss"] <= 50 for r in group),
            "severe": sum(r["loss"] > 200 for r in group),
            "new": [r["game"] for r, b in pairs if r["loss"] > 200 >= b["loss"]],
        }
    return out


def improves(s):
    return all(s[k]["delta"] < 0 for k in ("250000", "5000000"))


def qualifies(s, b):
    return (
        improves(s)
        and s["pilot"]["solved"] >= b["pilot"]["solved"]
        and all(
            not x["new"] and x["cost"] <= 0.25 and x["unsound"] <= b[k]["unsound"]
            for k, x in s.items()
        )
    )


def replay_local(item):
    r, _, _ = design()
    lines = capture(local_job(item, r["budget"]))
    it, ct, vs = decode(lines, item[1])
    first = r["hits"][-1]["writes"][-2]["start"]
    writers = [
        v["stored"]
        for v in vs
        if v["iteration"] == 15 and v["start"] >= first and "stored" in v
    ]
    root = dict(it[-1], total=ct[-1]["nodes"])
    arm, _, action, mode, floor, scope = item
    if not floor and not action:
        assert root == r["baseline"]
        assert writers == [w["stored"] for w in r["hits"][-1]["writes"][-2:]]
    assert len(writers) in (1, 2)
    return {
        "arm": arm,
        "mode": mode,
        "floor": floor,
        "scope": scope,
        "writers": writers + [None] * (2 - len(writers)),
        "move": root["pv"][0],
        "nodes": root["total"],
        "depth": root["depth"],
        "counts": summarize(lines),
    }


def main():
    with ThreadPoolExecutor(16) as pool:
        replays = list(pool.map(replay_local, local()))
        rows = list(cases())
        data = evaluate(pool, rows, base + modes(3))
        stats = summary(data)
        extra = [(m, 5) for m, _ in modes(3) if improves(stats[m + "3"])]
        if extra:
            data += evaluate(pool, rows, extra)
            stats = summary(data)
        passed = [m for m, s in stats.items() if qualifies(s, stats["off0"])]
        held = []
        if passed:
            winner = min(
                passed,
                key=lambda m: sum(stats[m][k]["delta"] for k in ("250000", "5000000")),
            )
            held = evaluate(
                pool, list(cases(True)), base + [(winner[:-1], int(winner[-1]))]
            )
    OUT.mkdir(exist_ok=True)
    result = {
        "local": replays,
        "summary": stats,
        "rows": data,
        "qualified": passed,
        "held": held,
        "held_summary": summary(held),
    }
    (OUT / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    for mode, groups in stats.items():
        for name, x in groups.items():
            print(
                name,
                mode,
                *[
                    round(x[k], 3)
                    for k in (
                        "loss",
                        "delta",
                        "unsound",
                        "sound",
                        "severe",
                        "solved",
                        "depth",
                        "cost",
                    )
                ],
                len(x["new"]),
            )


if __name__ == "__main__":
    main()
