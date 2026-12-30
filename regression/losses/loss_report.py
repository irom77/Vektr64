import json
from collections import Counter
from pathlib import Path
from statistics import mean, median

from review import STATE, sample

HERE = Path(__file__).parent


def compare(rows, label):
    groups = [
        [r for r in rows if r["target"] == t and r.get(label) is not None]
        for t in (True, False)
    ]
    rates = [mean(r[label] for r in g) if g else None for g in groups]
    counts = [sum(r[label] for r in g) for g in groups]
    out = {
        "n": list(map(len, groups)),
        "hits": counts,
        "total": sum(counts),
        "rates": rates,
    }
    if None in rates:
        return out
    scores = Counter()
    for sign, group, p in zip((1, -1), groups, rates):
        for r in group:
            scores[r["opp"].lower()] += sign * (r[label] - p) / len(group)
    k = len(scores)
    diff = rates[0] - rates[1]
    radius = 1.96 * (sum(s * s for s in scores.values()) * k / (k - 1)) ** 0.5
    return dict(**out, clusters=k, diff=diff, ci=[diff - radius, diff + radius])


def summarize(d):
    scan = d.pop("scan")
    start = d["start"]
    losses = {
        str((start + i + 1) // 2): round(s["es"] - scan[i + 1]["es"], 4)
        for i, s in enumerate(scan[:-1])
        if (start + i) % 2
    }
    d.update(losses=losses, target=d["family"] in ("French", "Ruy"))
    if "played" in d:
        i = d["ply"] - start
        d["shallow"] = [scan[i]["es"], scan[i + 1]["es"]]
        d["loss"] = round(d["deep"]["best"]["es"] - d["deep"][d["played"]]["es"], 4)
    return d


def indicators(d):
    y = d["result"] == "confirmed"
    r = {
        "opp": d["opp"],
        "target": d["target"],
        "confirmed": y,
        "gradual": d["result"] == "gradual",
        "time": d["termination"] == "Time forfeit",
        "disconnect": d["termination"] == "Abandoned",
        "crossing": "played" in d,
    }
    if y:
        a = d["labels"]
        r.update(
            {
                k: a[k]
                for k in (
                    "low",
                    "fast",
                    "tactical",
                    "attack",
                    "pawn",
                    "aware",
                    "sf_worse",
                )
            }
        )
        r.update({k: a["phase"] == k for k in ("early", "middle", "end")})
        r.update(
            {
                k: d["split"] == k
                for k in ("fixed already", "more search", "still wrong")
            }
        )
        r.update(zip(("100k", "1M", "10M"), d["bad"]))
    return r


def main():
    games = [summarize(json.loads(p.read_text())) for p in sorted(STATE.glob("*.json"))]
    assert len(games) == len(sample()) and sum(d["target"] for d in games) == 56
    rows = list(map(indicators, games))
    keys = list(
        dict.fromkeys(k for r in rows for k in r if k not in ("opp", "target", "10M"))
    )
    stats = {k: compare(rows, k) for k in keys}
    (HERE / "results.json").write_text(
        json.dumps({"stats": stats, "games": games}, indent=1) + "\n"
    )
    for k, v in stats.items():
        print(
            k,
            v["total"],
            v["hits"],
            v["n"],
            [round(x * 100, 1) for x in (*v["rates"], v["diff"], *v["ci"])],
        )
    print(Counter(d["result"] for d in games))
    confirmed = [d for d in games if d["result"] == "confirmed"]
    for group in (
        confirmed,
        [d for d in confirmed if d["target"]],
        [d for d in confirmed if not d["target"]],
    ):
        print(
            len(group),
            median((d["ply"] + 1) // 2 for d in group),
            [median(d["labels"][k] for d in group) for k in ("clock", "spent")],
        )
    print(Counter(tuple(d["bad"]) for d in confirmed))


if __name__ == "__main__":
    main()
