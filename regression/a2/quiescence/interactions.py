"""A2.6A.6. Scope every intervention to one recorded parent visit."""
import json
from concurrent.futures import ThreadPoolExecutor

from freeze import HERE, BIN, POSITIONS, a
from measure import positions
from trace_search import OFF, parse, run

ON = BIN / "search_trace"
PATHS = HERE / "paths.json"


def matrix(game):
    if game == "iapMXt4j":
        for pruning in ("base", "rfp", "lmr", "lmr+rfp"):
            for q in ("", "+mate", "+full"):
                yield {"c3c4": pruning + q}
        for control in ("wide", "lmr+wide", "lmr+d1", "lmr+d2",
                        "lmr+d2+full", "lmr+d4", "lmr+d6", "lmr+d8"):
            yield {"c3c4": control}
    elif game == "ngTq7rqG":
        for bishop in ("base", "full", "d1", "d2"):
            for knight in ("base", "full", "d1", "d2"):
                yield {"b2g7": bishop, "f5g7": knight}
        for knight in ("wide", "wide+full", "wide+d2", "mate"):
            yield {"b2g7": "base", "f5g7": knight}
        for bishop in ("base", "d2"):
            for knight in ("d1+rfp", "d2+rfp", "d2+rfp+full", "d4", "d6", "d8", "d10"):
                yield {"b2g7": bishop, "f5g7": knight}
    else:
        raise ValueError(game)


def replay(task):
    row, history, plain, modes = task
    parent = row["parent"]
    start, depth = parent["start"], parent["iteration"]
    path = row["path"]
    log = run(ON, history, row["budget"], depth, depth, *path, "--", "replay", start,
              *(f"{m}={v}" for m, v in modes.items()))
    lines = log.splitlines()
    baseline = all(v == "base" for v in modes.values())
    if baseline and [x for x in lines if x.startswith(("iteration ", "total "))] != plain.splitlines():
        raise ValueError("Trace changed baseline")
    clean = "\n".join(x for x in lines if not x.startswith(("trial ", "bypass ")))
    iterations, counts, visits = parse(clean, path)
    fork, = [v for v in visits if v["ply"] == parent["ply"] and v["start"] == start
             and v["mode"] == "n"]
    keys = ("alpha", "beta", "depth", "static", "iteration")
    if any(fork[k] != parent[k] for k in keys) or (baseline and fork["move"] != parent["move"]):
        raise ValueError("Frozen visit mismatch")
    trials = {}
    for line in lines:
        if line.startswith("trial "):
            _, move, first, nodes, entries, hits, score = line.split()
            if move in trials or move not in modes:
                raise ValueError("Unexpected activation")
            trials[move] = dict(start=int(first), nodes=int(nodes), entries=int(entries),
                                hits=int(hits), score=int(score))
    if set(trials) != set(modes):
        raise ValueError(("Missing activation", modes, trials))
    for move, trial in trials.items():
        alt = visits if move == path[-1] else parse(clean, path[:-1]+[move])[2]
        info = alt[fork["id"]]["move"]
        if info["result"]["bound"] == "aborted" or trial["score"] != info["result"]["score"]:
            raise ValueError("Incomplete move")
        trial.update(bound=info["result"]["bound"], alpha=info["alpha"])
    children = [{k: v[k] for k in ("depth", "alpha", "beta", "score", "bound", "nodes", "stop") if k in v}
                for v in visits if v.get("parent") == fork["id"]]
    ancestors = []
    node = fork
    while "parent" in node:
        node = visits[node["parent"]]
        ancestors.append([node["ply"], node["target"], node.get("score"), node["bound"],
                          node.get("move", {}).get("result", {}).get("score")])
    return dict(ancestors=ancestors, game=row["game"], modes=modes, moves=trials, target_children=children,
                bypass=[x.split()[1] for x in lines if x.startswith("bypass ")],
                fork={k:fork[k] for k in ("bound", "score", "nodes")},
                root=iterations[-1], total=counts[-1]["nodes"])


def main():
    data = positions()
    tasks = []
    for row in json.loads(PATHS.read_text())["rows"]:
        if row["branch"] != "decision":
            continue
        history, = [r["history"] for r in data if r["game"] == row["game"] and "decision" in r["roles"]]
        plain = run(OFF, history, row["budget"])
        for modes in matrix(row["game"]):
            tasks.append((row, history, plain, modes))
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(replay, tasks))
    doc = dict(inputs={p.name:a.digest(p) for p in (POSITIONS, PATHS, a.NET)},
               trace=a.digest(ON), plain=a.digest(OFF), rows=rows)
    (HERE/"interactions.json").write_text(json.dumps(doc, indent=1)+"\n")


if __name__ == "__main__":
    main()
