"""A2.5 decision and control screen. Run from repo root."""
import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import investigate as a

STATE = Path("state/a25")
BIN = STATE / "build/release/examples/screen_lmr"
OUT = Path("regression/a2")
MODES = ("base", "selective")
BUDGETS = a.comp.BUDGETS


def inputs():
    paths = [BIN, a.NET, Path("regression/compensation/positions-v1.jsonl"),
             OUT/"lines.jsonl", OUT/"interventions.json", OUT/"traces.json", a.SF]
    return {str(p): a.digest(p) for p in paths}


def search(history, mode, limit):
    command = [str(BIN), str(a.NET), mode, str(limit)]
    log = subprocess.run(command, input=history+"\n", text=True, capture_output=True,
                         timeout=240, check=True).stdout
    tag, depth, score, nodes, total, q, hits, us, *pv = log.splitlines()[-1].split()
    if tag != "result" or not pv:
        raise ValueError(log)
    return dict(depth=int(depth), score=int(score), nodes=int(nodes), total=int(total),
                q=int(q), hits=int(hits), us=int(us), pv=pv)


def tasks(cases):
    for c in cases:
        if "before" in c:
            yield c, "decision", " ".join(c["history"].split()[:-2])
    for c in cases:
        yield c, "position", c["history"]


def run(jobs):
    fixture = json.loads(a.SAVED.read_text())
    cases = a.comp.load()
    if a.digest(a.NET) != fixture["network_sha256"] or a.fingerprint(cases) != fixture["dataset_sha256"]:
        raise ValueError("Champion inputs changed")
    lines = {g["game"]: g for g in map(json.loads, (OUT/"lines.jsonl").read_text().splitlines())}
    hashes = inputs()
    directory = STATE/a.fingerprint(hashes)
    directory.mkdir(exist_ok=True, parents=True)

    def pair(task):
        (c, branch, history), budget = task
        game = c["game"]
        row = dict(game=game, group=c["group"], branch=branch, budget=budget)
        for mode in MODES:
            path = directory/f"{game}-{branch}-{budget}-{mode}.json"
            if not path.exists():
                result = search(history, mode, budget)
                path.write_text(json.dumps(result))
            row[mode] = json.loads(path.read_text())
        saved = fixture["results"][game]
        expected = None
        if branch == "position":
            expected = saved["searches"][str(budget)]
        elif budget == 250000:
            expected = saved["decision"]
        elif game in lines:
            expected = lines[game]["comparisons"][branch][str(budget)]["champion"]
        if expected and any(row["base"][k] != expected[k] for k in ("score", "pv", "depth", "nodes")):
            raise ValueError(f"Champion mismatch {game} {branch} {budget}")
        if row["base"]["total"] != row["selective"]["total"]:
            raise ValueError("Unmatched budgets")
        print(game, branch, budget, flush=True)
        return row

    todo = [(t, b) for t in tasks(cases) for b in BUDGETS]
    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(pair, todo))
    (OUT/"screen.json").write_text(json.dumps(dict(inputs=hashes, rows=rows), indent=1)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=6)
    run(parser.parse_args().jobs)
