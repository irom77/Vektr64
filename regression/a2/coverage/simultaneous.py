"""A2.6B.4. Exact histories and finite side-to-move references, offline only."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from freeze_defenses import HERE, OFF
from map_lines import HISTORY, PATHS, board
from trace_defenses import BUDGET, DEPTH, EXTRA, PRIMARY, replay
from trace_search import run

GROUPS = {f"B{i + 1}": [k] for i, k in enumerate(PRIMARY)}
GROUPS.update(B5=["Nd4", "Bg5"], B6=PRIMARY, B7=PRIMARY + EXTRA, B8=PRIMARY + EXTRA)
POLICIES = ["restore", "cutoffs", "d2", "d4", "d6", "wide"]


def matrix():
    yield "B0", "observe", DEPTH
    for group in GROUPS:
        if group != "B8":
            for policy in POLICIES:
                yield group, policy, DEPTH
    for group in ["B6", "B7"]:
        yield group, "d6", 1
    for first in (DEPTH, 1):
        yield "B8", "reference", first


def extract(log, keys):
    iterations, events, protected, refs = [], [], [], []
    for line in log.splitlines():
        tag, *args = line.split()
        if tag == "iteration":
            depth, n, score, *pv = args
            iterations.append(dict(depth=int(depth), nodes=int(n), score=int(score), pv=pv))
        elif tag == "defense":
            i, k, start, rank, d, alpha, beta, score, n, q, aborted = args
            events.append(
                dict(
                    iteration=int(i),
                    key=keys[int(k)],
                    start=int(start),
                    rank=int(rank),
                    depth=int(d),
                    alpha=int(alpha),
                    beta=int(beta),
                    score=int(score),
                    nodes=int(n),
                    qentries=int(q),
                    aborted=aborted == "true",
                )
            )
        elif tag == "protected":
            i, k, kind, n = args
            protected.append([int(i), keys[int(k)], kind, int(n)])
        elif tag == "reference":
            i, k, s = map(int, args)
            refs.append([i, keys[k], s])
    return dict(
        iterations=iterations,
        events=events,
        bypass=protected,
        references=refs,
        total=int(log.splitlines()[-1].split()[1]),
    )


def trial(config, plain, keys=None, extra=None):
    group, policy, first = config
    keys = keys or GROUPS.get(group, PRIMARY + EXTRA)
    specs = []
    for key in keys:
        score = 0
        if extra and key in extra:
            path, ref = extra[key]
            specs.append(f"{ref if policy == 'reference' else 0}:" + ",".join(path))
            continue
        if policy == "reference":
            row = json.loads((HERE / "tree.json").read_text())["rows"][key]
            if (
                row["path"] != PATHS[key]
                or board(PATHS[key]).turn
                or row["sf"]["20"]["mate"] is not None
            ):
                raise ValueError(key)
            score = row["sf"]["20"]["score"]
        specs.append(f"{score}:" + ",".join(PATHS[key]))
    # Trace the original line for context. Interventions match independently of the log path.
    args = [DEPTH, DEPTH, *PATHS["c4"], "--", "defenses", first, policy, *specs]
    fixed = extract(replay(BUDGET, *args), keys)
    it = fixed.pop("iterations")
    if group == "B0" and (it != plain["iterations"] or fixed["total"] != plain["total"]):
        raise ValueError("Observer changed search")
    if fixed["total"] != plain["total"] or it[: first - 1] != plain["iterations"][: first - 1]:
        raise ValueError("Unmatched prefix or budget")
    fixed["root"] = it[-1]
    if it[-1]["depth"] >= DEPTH:
        # A completed iteration is identical to stopping at that depth.
        depth = dict(
            root=it[DEPTH - 1],
            events=[e for e in fixed["events"] if e["iteration"] <= DEPTH],
            bypass=[e for e in fixed["bypass"] if e[0] <= DEPTH],
            references=[e for e in fixed["references"] if e[0] <= DEPTH],
        )
    else:
        depth = extract(replay(f"depth={DEPTH}", *args), keys)
        iterations = depth.pop("iterations")
        if iterations[: len(it)] != it or iterations[-1]["depth"] != DEPTH:
            raise ValueError("Depth replay diverged")
        depth["root"] = iterations[-1]
        depth.pop("total")
    print(
        group,
        policy,
        first,
        fixed["root"]["depth"],
        depth["root"]["score"],
        depth["root"]["nodes"],
        Counter(e["key"] for e in depth["events"]),
        flush=True,
    )
    return dict(group=group, policy=policy, first=first, targets=keys, fixed=fixed, matched=depth)


def main():
    plain = extract(run(OFF, HISTORY, BUDGET), [])
    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(lambda cfg: trial(cfg, plain), matrix()))
    (HERE / "results.json").write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
