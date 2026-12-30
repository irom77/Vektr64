"""Locate the real 5M PV boundaries and two off-PV resources in the champion tree."""
import json
from concurrent.futures import ThreadPoolExecutor

from freeze import CRITICAL, BIN, HERE, POSITIONS, a
from measure import positions
from trace_search import parse, run, OFF


def main():
    data = positions()
    games = {g["game"]:g for g in map(json.loads,(a.HERE/"lines.jsonl").read_text().splitlines())}
    tasks = [(r, "accepted", 5000000, None, None) for r in data if "unsound" in r["roles"]]
    for game,n,i,m in CRITICAL:
        r = next(r for r in data if "decision" in r["roles"] and r["game"]==game)
        tasks.append((r,"decision",n,i,m))

    def trace(task):
        r, branch, n, i, m = task
        ref = games[r["game"]]["comparisons"][branch][str(n)]["champion"]
        path = ref["pv"] if i is None else ref["pv"][:i]+[m]
        depth = ref["depth"]
        text = run(BIN/"search_trace",r["history"],n,depth,depth,*path)
        plain = run(OFF,r["history"],n)
        if plain.splitlines() != [l for l in text.splitlines() if l.startswith(("iteration ","total "))]:
            raise ValueError("Trace altered search")
        iterations, _, visits = parse(text, path)
        if any(ref[k]!=v for k,v in iterations[-1].items()):
            raise ValueError("Champion mismatch")
        selected = []
        for v in visits:
            parent = visits[v["parent"]] if "parent" in v else None
            v["exact_path"] = v["excluded"]=="-" and v["bound"]=="exact" and (
                parent is None or parent["exact_path"])
            if v["ply"] != len(path):
                continue
            on_path = v["exact_path"] if i is None else parent["exact_path"]
            if on_path:
                selected.append(v)
        if not selected:
            raise ValueError(r["game"])
        tip = selected[-1]
        if tip.get("qsearch"):
            tip = next(v for v in visits if v.get("parent") == tip["id"] and v["mode"]=="q")
        return dict(game=r["game"], branch=branch, budget=n, path=path,
                    parent=visits[selected[-1]["parent"]], tip=tip)

    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(trace,tasks))
    doc = dict(dataset=a.digest(POSITIONS),binary=a.digest(BIN/"search_trace"),plain=a.digest(OFF),rows=rows)
    (HERE/"paths.json").write_text(json.dumps(doc,indent=1)+"\n")


if __name__ == "__main__":
    main()
