"""Tune history-based reductions by self-play (SPSA), with the champion network.

`vektr-ops tune` plays the network built into the binary and steps linearly. The history
threshold only matters from 1 to about 2,000, so here it is tuned as tenths of its log2.
"""

import argparse
import fcntl
import json

from run import BIN, NET, NET_SHA, ROOT, STATE, digest, freeze, match

from vektr_ops import tune

LOG = "hist_threshold_log2_x10"
PARAMS = [
    tune.Param(LOG, 60, 0, 110),
    tune.Param("lmr_base", 80, 0, 200),
    tune.Param("lmr_div", 228, 100, 400),
]
PAIRS = 15  # 30 games fill ten workers three times; smaller batches leave them idle
TC = "3+0.03"


def options(values):
    out = {k: str(v) for k, v in values.items() if k != LOG}
    out["hist_threshold"] = str(round(2 ** (values[LOG] / 10)))
    return {**out, "hist_lmr": "1", "Threads": "1", "Hash": "16", "EvalFile": str(NET)}


def main(name, games, jobs):
    sha = freeze()
    if digest(NET) != NET_SHA:
        raise SystemExit("Champion network changed")
    path = STATE / f"tune-{name}.json"
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        iterations = games // (2 * PAIRS)
        if path.exists():
            state = json.loads(path.read_text())
            if (state["ref"], state["iterations"]) != (sha, iterations):
                raise SystemExit("Saved run used another binary or length")
        else:
            state = tune.new_state(PARAMS, iterations, seed=20261230)
            state.update(name=name, ref=sha)

        def play(plus, minus, seed):
            result, _ = match.run_batch(
                ROOT / "tools/fastchess",
                match.Engine("plus", BIN, options(plus)),
                match.Engine("minus", BIN, options(minus)),
                tc=TC,
                book=ROOT / "tools/8moves_v3.pgn",
                pairs=PAIRS,
                jobs=jobs,
                seed=seed % 2**31,
                workdir=STATE / f"tune-{name}-work",
                low_priority=False,
                swap=seed % 2 == 1,
            )
            return result.wins, result.draws, result.losses

        while state["k"] < state["iterations"]:
            state = tune.step(state, play)
            part = path.with_suffix(".part")
            part.write_text(json.dumps(state))
            part.replace(path)
            if state["k"] % 25 == 0 or state["k"] == state["iterations"]:
                shown = options(tune.rounded(state))
                values = " ".join(f"{k}={shown[k]}" for k in ("hist_threshold", "lmr_base", "lmr_div"))
                print(f"{state['k']}/{state['iterations']} games={state['games']} {values}", flush=True)
    print("TUNEDONE", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--games", type=int, default=12000)
    parser.add_argument("--jobs", type=int, default=10)
    args = parser.parse_args()
    main(args.name, args.games, args.jobs)
