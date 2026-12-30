"""Test smaller path sets and compare to ordinary search at the recovered depth's cost."""

import json
from concurrent.futures import ThreadPoolExecutor

from followup import FORKS
from freeze_defenses import HERE, OFF, search
from map_lines import HISTORY
from simultaneous import extract, trial
from trace_defenses import BUDGET, DEPTH, EXTRA, PRIMARY
from trace_search import run


def main():
    edges = dict(json.loads((HERE / "branches.json").read_text()))
    refs = {k: (edges[k]["path"], edges[k]["black_cp"]) for k in FORKS}
    plain = extract(run(OFF, HISTORY, BUDGET), [])
    new = list(FORKS)
    groups = [new, PRIMARY + new, EXTRA + new, PRIMARY + EXTRA + new]
    configs = [
        (keys, mode, 1 if len(keys) == 13 else DEPTH) for keys in groups for mode in ("d4", "d6")
    ]

    def replay(cfg):
        keys, policy, first = cfg
        return trial(("B7", policy, first), plain, keys, refs)

    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(replay, configs))
        followup = json.loads((HERE / "followup.json").read_text())
        budgets = sorted(
            {
                r["matched"]["root"]["nodes"]
                for r in followup + rows
                if r["policy"] in ("d4", "d6") and r["matched"]["root"]["pv"][0] != "c6e5"
            }
        )
        controls = dict(zip(budgets, pool.map(lambda n: search(HISTORY, n), budgets), strict=True))
    (HERE / "ablation.json").write_text(json.dumps(rows, indent=1) + "\n")
    (HERE / "equal-cost.json").write_text(json.dumps(controls, indent=1) + "\n")


if __name__ == "__main__":
    main()
