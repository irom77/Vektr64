"""Fixed paired clock checks. Resume from completed batch directories."""

import argparse
import collections
import fcntl
import json
import random
import re
import statistics as s
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
state = root / "state/time-matches"
sys.path.insert(0, str(root / "regression/a2/matches"))
from run import BOOK, NET, NET_SHA, digest, match, stats

binary = state / "vektr"
sha = "979a81d8ff4e6fd02787da4cce1bd793fc7b9d3c1e223bcbff8f7b0f59ab8432"


def report(stage, inc, paths):
    data = {x: ([], []) for x in ["on", "off"]}
    endings = collections.Counter()
    for path in paths:
        for game in path.read_text().split("[Event ")[1:]:
            endings[re.search(r'\[Termination "(.*?)"', game)[1]] += 1
            comments = re.findall(r"\{([^}]*)\}", game)
            assert len(comments) == int(re.search(r'PlyCount "(\d+)', game)[1])
            for i, color in enumerate(["White", "Black"]):
                t, c = data[re.search(color + ' "(.*?)"', game)[1]]
                clocks = []
                for comment in comments[i::2]:
                    if comment == "book":
                        continue
                    m = re.search(r"([\d.]+)s, tl=([\d.]+)s", comment)
                    if not m:
                        raise ValueError(comment)
                    t.append(float(m[1]))
                    clocks.append(float(m[2]) - inc)
                c.append(min(clocks))
    print(stage, endings, "mean move / median low / minimum low (seconds)")
    for k, (t, c) in data.items():
        print(k, len(c), s.mean(t), s.median(c), min(c))

    return data


def play(label, first, count, size, tc, jobs, threads, mb, overhead, games):
    folder = state / label
    folder.mkdir(exist_ok=True)
    engines = [
        match.Engine(
            name,
            binary,
            {
                "adapt_time": str(bit),
                "Threads": str(threads),
                "Hash": str(mb),
                "Move Overhead": str(overhead),
                "EvalFile": str(NET),
            },
        )
        for name, bit in [("on", 1), ("off", 0)]
    ]
    paths = []
    total = (0,) * 5
    for i, start in enumerate(range(first, first + count, size)):
        if digest(binary) != sha or digest(NET) != NET_SHA:
            raise ValueError("hash")
        work = folder / str(i)
        config = [
            sha,
            NET_SHA,
            digest(BOOK),
            start,
            size,
            tc,
            jobs,
            threads,
            mb,
            overhead,
        ]
        if not work.exists():
            tmp = Path(tempfile.mkdtemp(dir=folder))
            book = tmp / "openings.pgn"
            assert len(games) >= start + size
            book.write_text("".join(games[start : start + size]))
            r, pgn = match.run_batch(
                root / "tools/fastchess",
                *engines,
                tc=tc,
                book=book,
                pairs=size,
                jobs=jobs,
                seed=2606 + i,
                workdir=tmp,
                low_priority=False,
                swap=bool(i % 2),
                fail_fast=True,
            )
            if r.bad or r.games != 2 * size:
                raise ValueError(r)
            (tmp / "done").write_text(json.dumps([config, r.penta]))
            tmp.rename(work)
        saved, penta = json.loads((work / "done").read_text())
        paths.append(work / "games.pgn")
        if saved != config or sum(penta) != size:
            raise ValueError("history")
        total = stats.add(total, tuple(penta))
        print(label, 2 * sum(total), total, flush=True)

    data = report(label, float(tc.split("+")[1]), paths)
    if label == "live-A":
        elo, width = stats.elo_estimate(total)
        print("Elo and 95% interval", elo, elo - width, elo + width)
        return elo + width >= 0
    on, off = data["on"][1], data["off"][1]
    return min(on) >= 3 and s.median(on) >= 0.75 * s.median(off)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["test", "run"])
    args = parser.parse_args()
    lock = open(state / "run.lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    orig = match.fastchess_args
    match.fastchess_args = lambda *a, **kw: orig(*a, **kw) + ["timeleft=true"]
    games = re.split(r"(?m)(?=^\[Event )", BOOK.read_text())[1:]
    random.Random(2606).shuffle(games)

    if args.mode == "test":
        play(
            tempfile.mkdtemp(dir=state, prefix="scratch-"),
            12700,
            2,
            2,
            "1+0.01",
            2,
            1,
            16,
            100,
            games,
        )
        return
    a = play("live-A", 12000, 500, 50, "30+0.3", 10, 1, 16, 100, games)
    mb, ms = map(int, (state / "live-settings").read_text().split())
    b = play("live-B", 12600, 20, 5, "180+2", 3, 3, mb, ms, games)
    print("A clean", a, "B clean", b)
    if not (a and b):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
