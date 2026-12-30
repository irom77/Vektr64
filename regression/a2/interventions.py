"""A2.4 independent search interventions. Run from the repository root."""
import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from investigate import NET, branches, digest, selected
from trace_search import LINES, parse, run

STATE = Path("state/a24")
BIN = STATE / "build/release/examples/search_trace"
TRACES = LINES.with_name("traces.json")
RESULTS = LINES.with_name("interventions.json")


def actions(row):
    child = row["replies"][-1]
    if row["outcome"] == "reduced_only":
        yield "lmr"
    if child.get("stop") in ("tt", "null", "reverse_futility"):
        yield "rfp" if child["stop"] == "reverse_futility" else child["stop"]
    if "iir" in child:
        yield "iir"


def history(board):
    return [m.uci() for m in board.move_stack]


def cached(inputs, moves, limit, *args):
    key = hashlib.sha256(json.dumps([inputs, moves, limit, args], sort_keys=True).encode()).hexdigest()
    file = STATE / (key + ".log")
    if not file.exists():
        log = run(BIN, " ".join(moves), limit, *args)
        file.write_text(log)
    return file.read_text()


def replay(inputs, moves, path, budget, expected, mode, visit="all"):
    depth = expected["depth"]
    switch = [] if mode == "base" else ["--", mode]
    if mode not in ("base", "no-lmr"):
        switch.append(visit)
    args = [1 if visit == "all" else depth, depth+1, *path, *switch]

    def measure(limit):
        log = cached(inputs, moves, limit, *args)
        events = [s.split() for s in log.splitlines() if s.startswith("bypass ")]
        it, counts, visits = parse("\n".join(s for s in log.splitlines()
                                              if not s.startswith("bypass ")), path)
        return it, counts, visits, [(int(d), int(n)) for _, _, d, n in events]

    it, counts, visits, hits = measure(budget)
    fixed = it[-1]
    total = counts[-1]["nodes"]
    if fixed["depth"] > depth+1:
        raise ValueError("Increase intervention range")
    fixed_hits = len(hits)
    if fixed["depth"] < depth and mode != "no-lmr":
        longer, counts, visits, hits = measure(f"depth={depth}")
        if longer[:len(it)] != it:
            raise ValueError("Iteration mismatch between node and depth limits")
        it = longer
    common = min(depth, it[-1]["depth"])
    result = it[common-1]
    if mode == "base" and fixed != expected:
        raise ValueError(f"Champion mismatch {fixed} vs {expected}")
    events = [(d, n) for d, n in hits if d <= common]
    if visit != "all" and events != [(depth, visit)]:
        raise ValueError(f"Expected one {mode} at {visit}, got {events}")
    data = dict(fixed=fixed, total=total, matched=result, qnodes=counts[common-1]["qnodes"],
                fixed_hits=fixed_hits, hits=len(events), first=events[0] if events else None,
                on_pv=result["pv"][:len(path)] == path)
    if visit != "all":
        parent = next(v for v in visits if v["ply"] == len(path)-1
                      and v.get("move", {}).get("start") == visit)
        children = [v for v in visits if v.get("parent") == parent["id"]
                    and v["ply"] == len(path) and v["mode"] == "n"]
        data["move"] = parent["move"]
        data["children"] = [{k: c[k] for k in ("depth", "start", "alpha", "beta", "nodes",
                                                "score", "stop", "bound", "tt") if k in c}
                            for c in children]
    return data


def experiment(inputs, task):
    index, row, game, boards = task
    path, budget = row["path"], row["budget"]
    moves = history(boards[row["branch"]])
    root = history(boards["decision"])
    full = moves[len(root):] + path
    expected = row["iterations"][-1]
    decision = game["comparisons"]["decision"][str(budget)]["champion"]
    reference = {k: decision[k] for k in expected}
    child = row["replies"][-1]
    start = child["start"]
    record = dict(index=index, game=row["game"], branch=row["branch"], budget=budget,
                  path=path, decision_path=full, baseline=expected, decision=reference,
                  isolated={}, original={})
    if list(actions(row)):
        control = replay(inputs, moves, path, budget, expected, "base")
        if control["total"] != row["counts"][-1]["nodes"]:
            raise ValueError("Champion total mismatch")
    for mode in actions(row):
        test = replay(inputs, moves, path, budget, expected, mode, start)
        first = test["children"][0]
        if (first["start"], first["alpha"], first["beta"], first["depth"]) != (
            start, child["alpha"], child["beta"],
            row["visits"][-1]["move"]["request"] if mode == "lmr" else child["depth"]
        ):
            raise ValueError("Wrong visit or window")
        record["isolated"][mode] = test
    if record["isolated"]:
        for mode in ["base", *record["isolated"]]:
            record["original"][mode] = replay(inputs, root, full, budget, reference, mode)
    if "tt" in record["isolated"]:
        depths = {child["depth"], row["visits"][-1]["move"]["request"]}
        log = cached(inputs, moves+path, f"depth={max(depths)}")
        record["fresh"] = {}
        for line in log.splitlines():
            tag, d, n, score, *pv = line.split()
            if tag == "iteration" and int(d) in depths:
                record["fresh"][d] = dict(nodes=int(n), score=-int(score), pv=pv)
    if "lmr" in record["isolated"]:
        for key, board, line, base in [("branch", moves, path, expected),
                                       ("decision", root, full, reference)]:
            if key == "decision" and root == moves:
                continue
            broad = replay(inputs, board, line, budget, base, "no-lmr")
            d = broad["matched"]["depth"]
            if moves == board:
                broad["control"] = row["iterations"][d-1]
            else:
                log = cached(inputs, board, budget, 1, base["depth"]+1, *line)
                broad["control"] = parse(log, line)[0][d-1]
            record[key+"_no_lmr"] = broad
    print(index, row["game"], row["branch"], budget, list(record["isolated"]), flush=True)
    return record


def main(jobs):
    traces = json.loads(TRACES.read_text())
    inputs = {str(p): digest(p) for p in (BIN, NET, LINES, TRACES)}
    for p in (NET, LINES):
        if inputs[str(p)] != traces["inputs"][str(p)]:
            raise ValueError(f"Changed input {p}")
    cases = {c["game"]: c for c in selected()}
    games = {g["game"]: g for g in map(json.loads, LINES.read_text().splitlines())}
    tasks = []
    for i, row in enumerate(traces["traces"]):
        if row["status"] == "preferred":
            game = games[row["game"]]
            tasks.append((i, row, game, branches(cases[row["game"]], game["refs"])))
    tasks.sort(key=lambda t: -t[1]["budget"])
    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(lambda task: experiment(inputs, task), tasks))
    RESULTS.write_text(json.dumps(dict(inputs=inputs, cases=sorted(rows, key=lambda r: r["index"])),
                                  indent=1)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    main(parser.parse_args().jobs)
