"""Second pass over branches exposed by the first simultaneous replays."""

import json
from concurrent.futures import ThreadPoolExecutor

from freeze_defenses import HERE, OFF, STATE, a
from map_lines import PV, HISTORY, PATHS, board
from simultaneous import extract, trial
from trace_defenses import BUDGET, DEPTH, EXTRA, PRIMARY
from trace_search import run

FORKS = {
    "castle": PV[:6] + ["c8g4", "f3e5", "e7e5"],
    "Kf2": PATHS["Nd4"] + ["f5g4"],
    "Rd8": PV[:8] + ["a8d8"],
    "h5branch": PV[:8] + ["h7h5"],
    "Re8": PV[:8] + ["a8e8"],
}
# The two prefix controls replace the evaluation before later paths diverge.
CONTROLS = {"reply": PV[:2], "Nf3": PV[:6], "Qe7": ["d8e7"]}


def verify(item):

    key, path, n, forced = item
    b = board(path[:-1] if forced else path)
    engine = a.start(a.SF)
    try:
        ref = a.Queries(engine, STATE / "sf" / a.digest(a.SF))(
            b, n * a.M, path[-1] if forced else None
        )
    finally:
        engine.quit()
    if not forced:
        path = path + [ref["pv"][0]]
    print(key, n, path[-1], ref["score"], flush=True)
    return key, dict(
        path=path,
        millions=n,
        forced=forced,
        stm="white" if b.turn else "black",
        black_cp=(-1 if b.turn else 1) * ref["score"],
        reference=ref,
    )


def main():
    with ThreadPoolExecutor(5) as pool:
        jobs = [(k, p, 5, False) for k, p in FORKS.items()]
        jobs += [(k, p, n, True) for k, p in CONTROLS.items() for n in (2, 5, 20)]
        results = list(pool.map(verify, jobs))
        edges = dict(results)
        checks = [(k, edges[k]["path"], n, True) for k in FORKS for n in (2, 5)]
        results += list(pool.map(verify, checks))
        edges = dict(results)
        (HERE / "branches.json").write_text(json.dumps(results, indent=1) + "\n")
        for k, r in edges.items():
            if k != "Qe7":
                assert not board(r["path"]).turn and not r["reference"]["mate"]
        plain = extract(run(OFF, HISTORY, BUDGET), [])
        expanded = PRIMARY + EXTRA + list(FORKS)

        def replay_config(cfg):
            keys, policy, first = cfg
            refs = {k: (v["path"], v["black_cp"]) for k, v in edges.items() if k != "Qe7"}
            return trial(
                ("B8" if policy == "reference" else "B7", policy, first), plain, keys, refs
            )

        configs = [
            (expanded, p, DEPTH)
            for p in ("restore", "cutoffs", "d2", "d4", "d6", "wide", "reference")
        ]
        configs += [
            (keys, "reference", first)
            for keys in (expanded, ["Nf3"], ["reply"])
            for first in (1, DEPTH)
            if keys != expanded or first != DEPTH
        ]
        rows = list(pool.map(replay_config, configs))
        (HERE / "followup.json").write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
