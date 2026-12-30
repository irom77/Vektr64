"""B.5. Stable offline re-ranking within ordinary quiet slots only."""

import json
from collections import Counter
from statistics import mean
from pathlib import Path
from order_sample import OUT
from freeze_defenses import a, HERE
from order_trace import BIN


def load(name):
    return json.loads((OUT / (name + ".json")).read_text())


def examples():
    rows = list(map(json.loads, (OUT / "snapshots.jsonl").read_text().splitlines()))
    labels, confirm, features = map(load, ("labels", "confirmed", "features"))
    missed = {}
    for r in rows:
        if r["sample"] == "miss":
            prev = missed.get(r["history"])
            if prev and prev["path"][-1] != r["path"][-1]:
                raise ValueError("conflicting labels")
            if not prev or r["budget"] > prev["budget"]:
                missed[r["history"]] = r
    for r in rows:
        if "ordering" not in r:
            continue
        h = r["history"]
        f = features[h]
        assert r["static"] == f["raw"]
        r["target"] = r["path"][-1]
        if r["sample"] in ("screen", "control"):
            r["confirmed"] = r["target"] == confirm[h]["pv"][0]
            r["gap"] = labels[h][0]["cp"] - labels[h][1]["cp"]
        if r["sample"] == "miss":
            r["unique"] = missed[h] is r
        r["order"] = [m for m, _ in r["ordering"]]
        r["free"] = [m for m, s in r["ordering"] if m in f["moves"] and s < 79000]
        r["features"] = f["moves"]
        r["rank"] = r["order"].index(r["target"]) + 1
        yield r


def flags(r, m):
    f = r["features"][m]
    tests = set(f["flags"])
    if "tt" in r and abs(r["tt"]["score"] - r["static"]) >= 100 and "tactical" in tests:
        tests.add("tt_gap_tactical")
    if tests.intersection({"mate", "major", "trade_ahead"}):
        tests.add("combined")
    return tests


def rerank(r, signal):
    free = r["free"]
    if signal == "static_sort":
        chosen = sorted(free, key=lambda m: -r["features"][m]["gain"])
    else:
        chosen = sorted(free, key=lambda m: signal not in flags(r, m))
    alt = iter(chosen)
    return [next(alt) if m in free else m for m in r["order"]]


def metrics(rows, signal):
    before, after = [], []
    stats = Counter()
    for r in rows:
        target = r["target"]
        eligible = target in r["free"]
        active = [m for m in r["free"] if signal == "static_sort" or signal in flags(r, m)]
        alt = rerank(r, signal)
        old = r["rank"]
        new = alt.index(target) + 1
        before.append(old)
        after.append(new)
        if "incumbent" in r:
            other = r["incumbent"]
            stats["preferred_first_before"] += int(old <= r["order"].index(other))
            stats["preferred_first_after"] += int(new <= alt.index(other))
        stats.update(
            dict(
                reachable3=int(old > 3 and eligible and r["order"].index(r["free"][0]) < 3),
                eligible=int(eligible),
                candidates=len(r["free"]),
                activated=int(bool(active)),
                flagged=len(active),
                hits=int(target in active),
                changed=int(alt != r["order"]),
                earlier=int(new < old),
                later=int(new > old),
                entered3=int(old > 3 >= new),
                lost3=int(new > 3 >= old),
                first_quiet=int(
                    eligible and alt.index(target) == min(alt.index(m) for m in r["free"])
                ),
                first_before=int(eligible and target == r["free"][0]),
            )
        )

    def ratio(k, d):
        return round(stats[k] / stats[d], 4) if stats[d] else None

    return dict(
        stats,
        n=len(rows),
        precision=ratio("hits", "flagged"),
        recall=ratio("hits", "eligible"),
        rate=ratio("flagged", "candidates"),
        rank_gain=round(mean(x - y for x, y in zip(before, after)), 3),
        top3=sum(x <= 3 for x in after),
        original3=sum(x <= 3 for x in before),
    )


def groups(rows):
    miss = [r for r in rows if r["sample"] == "miss"]
    games = {r["game"] for r in miss}
    screen = [r for r in rows if r["sample"] == "screen"]
    fresh = [r for r in screen if r["game"] not in games]
    unique = [r for r in miss if r["unique"]]
    return dict(
        missed=unique,
        all_visits=miss,
        screen=screen,
        other=fresh,
        confirmed=[r for r in fresh if r["confirmed"]],
        clear=[r for r in fresh if r["confirmed"] and r["gap"] > 50],
        sound=[r for r in screen if r["branch"].startswith("sound")],
        pilot=[r for r in screen if r["branch"] == "pilot"],
        ordinary=[r for r in rows if r["sample"] == "control"],
        balanced=[r for r in rows if r["branch"] == "balanced"],
        material=[r for r in rows if r["branch"] == "material"],
        extra=[r for r in screen if r["branch"] in ("extra", "stress")],
        unsound=[r for r in screen if r["branch"].startswith("unsound")],
        persistent=[r for r in screen if r["branch"] == "persistent"],
    )


def include_killers(rows):
    """Second pass. Keep TT and non-quiet moves fixed, allow quiet killers to move."""
    return [
        dict(r, free=[m for m, s in r["ordering"] if m in r["features"] and s != 1000000])
        for r in rows
    ]


def analyze(rows, allow_killers=False):
    signals = sorted({s for r in rows for m in r["free"] for s in flags(r, m)} | {"static_sort"})
    report = {}
    for key, group in groups(rows).items():
        pool = include_killers(group) if allow_killers else group
        report[key] = dict(
            games=len({r["game"] for r in group}),
            tiers=Counter(
                "tt"
                if dict(r["ordering"])[r["target"]] == 1000000
                else "capture_or_promotion"
                if r["target"] not in r["features"]
                else "history"
                if r["target"] in r["free"]
                else "killer"
                for r in group
            ),
            incumbent_tt=sum(dict(r["ordering"]).get(r.get("incumbent")) == 1000000 for r in group),
            outcomes=Counter(r["outcome"] for r in group),
            signals={s: metrics(pool, s) for s in signals},
        )
    return report


if __name__ == "__main__":
    rows = list(examples())
    report = analyze(rows)
    for k, g in report.items():
        print(k, g["games"], g["tiers"], g["outcomes"])
    (OUT / "metrics.json").write_text(json.dumps(report, indent=1) + "\n")
    (OUT / "killers.json").write_text(json.dumps(analyze(rows, True), indent=1) + "\n")
    inputs = [
        HERE.parent / "screen.json",
        a.comp.DATA,
        a.NET,
        a.SF,
        a.VK,
        BIN,
        HERE / "positions.jsonl",
        HERE.parent / "traces.json",
        HERE / "tree.json",
        HERE / "branches.json",
        HERE / "traces.json",
        HERE / "more-traces.json",
    ]
    hashes = {str(p.relative_to(Path.cwd()) if p.is_absolute() else p): a.digest(p) for p in inputs}
    (OUT / "manifest.json").write_text(
        json.dumps(
            dict(
                inputs=hashes,
                evidence={
                    p.name: a.digest(p)
                    for p in sorted(OUT.glob("*.json*"))
                    if p.name != "manifest.json"
                },
            ),
            indent=1,
        )
        + "\n"
    )
