import json
import sys
from collections import Counter, defaultdict
from math import sqrt
from pathlib import Path
from statistics import mean

import chess.pgn
from live import Mainline, cache, games
from play import LINES, ROOT, key
from vektr_ops.results import POINTS


def estimate(pairs):
    groups = defaultdict(float)
    avg = mean(x for _, x in pairs)
    for cluster, x in pairs:
        groups[cluster] += x - avg
    k = len(groups)
    se = (
        sqrt(sum(v * v for v in groups.values()) * k / (k - 1)) / len(pairs)
        if k > 1
        else None
    )
    return avg, se


def interval(avg, se):
    return [
        round(x * 100, 1)
        for x in ([avg, avg - 1.96 * se, avg + 1.96 * se] if se is not None else [avg])
    ]


def live():
    data = defaultdict(list)
    bad = Counter()
    families = Counter()
    rows = list(games())
    for f, p, s, d, b, h, w in rows:
        families[f] += 1
    for f, p, s, d, b, h, w in rows:
        cp = int(cache(b).read_text())
        if cp <= -80:
            bad[
                f, cp, chess.Board().variation_san(b.move_stack), h[-1] if h else ()
            ] += 1
        for family in [f, "All"] + (["Other"] if families[f] < 15 else []):
            for period in (p, "all"):
                data[family, period].append((w, s, d, cp))
    out = {}
    for (f, p), group in sorted(data.items()):
        n = len(group)
        scores = [interval(*estimate([(r[0], r[i]) for r in group])) for i in (1, 2)]
        stats = [n, *scores]
        if p == "all":
            stats += [
                round(mean(r[3] for r in group), 1),
                sum(r[3] <= -80 for r in group),
                sum(s == 0 for _, s, d, c in group),
                sum(s == 0 and c <= -80 for _, s, d, c in group),
                sum(s == 0 and c >= -40 for _, s, d, c in group),
            ]
        out.setdefault(f, {})[p] = stats
        if (families[f] >= 15 or f in ("All", "Other")) and (p == "all" or f in LINES):
            print(f, p, *stats)
    lines = [[f, cp, line, weight, n] for (f, cp, line, weight), n in bad.most_common()]
    for line in lines:
        print(*line)
    print(
        "reentries",
        sum(any(i != j for i, (j, *_) in enumerate(h, 1)) for *_, h, w in rows),
    )
    return {"families": out, "bad": lines}


def read(path):
    with path.open() as stream:
        while game := chess.pgn.read_game(stream, Visitor=Mainline):
            assert not game.errors
            yield game


def offline(smoke):
    results = {}
    estimates = {}
    for family in LINES:
        pairs = []
        for i in [0] if smoke else range(0, 200, 50):
            folder = ROOT / ("smoke" if smoke else "full") / family / str(i)
            assert (folder / "done").exists()
            starts = Counter(
                tuple(g.mainline_moves()) for g in read(folder / "starts.pgn")
            )
            actual = Counter()
            for g in read(folder / "games.pgn"):
                moves = tuple(g.mainline_moves())
                (start,) = [m for m in starts if moves[: len(m)] == m]
                actual[start, g.headers["White"]] += 1
                b = chess.Board()
                for move in start:
                    b.push(move)
                pairs.append((key(b), POINTS[g.headers["Result"]][1] / 2))
            assert actual == Counter(
                {(m, e): n for m, n in starts.items() for e in ("Alpha", "Beta")}
            )
        estimates[family] = estimate(pairs)
        results[family] = [
            len(pairs),
            len({k for k, s in pairs}),
            *interval(*estimates[family]),
        ]
        print(family, *results[family])
    for base in ("French", "Ruy"):
        for alt in ("Sicilian", "Caro"):
            a, x = estimates[alt]
            b, y = estimates[base]
            results[alt + "-" + base] = interval(a - b, sqrt(x * x + y * y))
            print(alt, base, *results[alt + "-" + base])
    return results


if __name__ == "__main__":
    mode = sys.argv[1]
    result = live() if mode == "live" else offline(mode == "smoke")
    if mode in ("live", "full"):
        Path(__file__).with_name(mode + ".json").write_text(
            json.dumps(result, sort_keys=True) + "\n"
        )
