"""Compare changed A2.4 original decisions with the frozen champion and Stockfish."""
import json

import investigate as a
from interventions import RESULTS


def main():
    cases = {c["game"]: c for c in a.selected()}
    changed = {}
    for row in json.loads(RESULTS.read_text())["cases"]:
        old = row["decision"]["pv"][0]
        trials = dict(row["original"])
        if row["branch"] == "decision":
            trials.update({"single_"+k: v for k, v in row["isolated"].items()})
        for mode, trial in trials.items():
            for metric in ("fixed", "matched"):
                new = trial[metric]["pv"][0]
                if old != new:
                    changed.setdefault((row["game"], old, new), []).append([row["index"], mode, metric])
    cache = a.STATE / ("sf-v1-" + a.digest(a.SF))
    cache.mkdir(exist_ok=True, parents=True)
    results = []
    with a.start(a.SF) as engine:
        sf = a.Queries(engine, cache)
        for (game, old, new), tests in changed.items():
            board = a.roots(cases[game])["decision"]
            best = sf(board)["pv"][0]
            scores = {mv: {str(n): sf(board, n, mv) for n in (2*a.M, 5*a.M)}
                      for mv in dict.fromkeys([best, old, new])}
            results.append(dict(game=game, tests=tests, best=best, old=old, new=new, scores=scores))
    doc = dict(inputs={str(p): a.digest(p) for p in (a.SF, RESULTS)}, comparisons=results)
    (a.HERE/"changed.json").write_text(json.dumps(doc, indent=1)+"\n")


if __name__ == "__main__":
    main()
