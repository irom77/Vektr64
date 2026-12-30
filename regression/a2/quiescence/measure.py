"""Offline Q0 vs Q1 at identical node limits, plus shallow tactical probes."""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from freeze import a, HERE, POSITIONS, BIN


def positions():
    for p, expected in json.loads((HERE/"manifest.json").read_text()).items():
        if a.digest(Path(p)) != expected:
            raise ValueError(f"Changed input {p}")
    return list(map(json.loads, POSITIONS.read_text().splitlines()))


def run(h, mode, limit):
    log = subprocess.run([BIN/"boundary", a.NET, mode, str(limit)], input=h+"\n", text=True,
                         capture_output=True, check=True, timeout=240).stdout.splitlines()
    tag, *stats = log.pop().split()
    if tag != "stats":
        raise ValueError("missing counters")
    result = dict(zip(("q", "entries", "hits"), map(int, stats), strict=True))
    tag, *data = log.pop().split()
    keys = ("depth","score","nodes","total","us") if tag == "search" else ("raw","score")
    result.update(zip(keys, map(int, data[:len(keys)]), strict=True))
    result["pv"] = data[len(keys):]
    return result, log


def main():
    frozen = positions()
    refs = {(r["game"], r["branch"], r["budget"]):r["base"]
            for r in json.loads((a.HERE/"screen.json").read_text())["rows"]}
    tasks = []
    for i, r in enumerate(frozen):
        roles = r["roles"]
        if "decision" in roles:
            for n in a.comp.BUDGETS if r["group"] == "unsound" else [250000]:
                tasks.append((i,"decision",n))
        if "resource" in roles:
            tasks.append((i,"resource","depth=1"))
        if (r["game"],"position",50000) in refs and set(roles) & {
                "unsound","sound","attack","balanced","material","persistent"}:
            tasks.append((i,"position",50000))

    def pair(task):
        i, branch, limit = task
        r = frozen[i]
        row = dict(index=i,game=r["game"],branch=branch,limit=limit)
        for mode in ("Q0","Q1"):
            row[mode], _ = run(r["history"],mode,limit)
        if branch != "resource":
            ref = refs[r["game"],branch,limit]
            if any(ref[k] != row["Q0"][k] for k in ("pv","nodes","score","total","depth","q")):
                raise ValueError(f"baseline mismatch {row}")
            if row["Q0"]["total"] != row["Q1"]["total"]:
                raise ValueError("limits differ")
        return row

    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(pair, tasks))
    # Sequential paired timings with alternating order and warm-up.
    timing = []
    sample = [t for t in tasks if t[1]=="position"]
    for mode in ("Q0","Q1"):
        run(frozen[sample[0][0]]["history"],mode,50000)
    for j,(i,_,n) in enumerate(sample):
        modes = ("Q0","Q1")[::1 if j%2 else -1]
        timing.append(dict(index=i, **{m:run(frozen[i]["history"],m,n)[0]["us"] for m in modes}))
    doc = dict(dataset=a.digest(POSITIONS), binary=a.digest(BIN/"boundary"), rows=rows,timing=timing)
    (HERE/"measurements.json").write_text(json.dumps(doc,indent=1)+"\n")


if __name__ == "__main__":
    main()
