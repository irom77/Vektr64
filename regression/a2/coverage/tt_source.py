"""A2.6C.3 — single-visit ablations at the two 17.Nxe5 TT writers."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tt_origin import OUT as INPUT
from tt_origin import STATE, a, compact, parse, run

BIN = STATE / "source/release/examples/search_trace"
OUT = INPUT / "source"


def case(name):
    records = (INPUT / (name + ".jsonl")).read_text().splitlines()
    (r,) = [z for z in map(json.loads, records) if z["group"] == "case"]
    return r


def design():
    r = case("writes")
    z = case("comparison")
    if r["game"] != z["game"] or z["history"] != " ".join([r["root"], *r["path"]]):
        raise ValueError("case mismatch")
    path = r["path"] + ["e7e5", "e1c1", "a8c8", "c1b2", "e5b5"]
    arms = {"baseline": []}
    for name, e in zip(("first", "second"), z["evidence"], strict=True):
        castle, _, king, rfp = e["line"]
        if [v["target"] for v in e["line"]] != path[-4:] or e["best"] != "e7e5":
            raise ValueError("unexpected supporting line")
        for label, v in (("castle", castle), ("king", king)):
            if v["outcome"] != "reduced_only" or v["move"]["reduction"] != 2:
                raise ValueError("expected a two-ply reduction")
            arms[f"{name}_{label}"] = ["lmr", v["ply"] + 1, v["move"]["start"]]
        if (
            rfp["outcome"] != "reverse_futility"
            or rfp["start"] != king["move"]["start"]
        ):
            raise ValueError("expected reverse futility immediately after Kb2")
        arms[f"{name}_rfp"] = ["rfp", rfp["ply"], rfp["start"]]
    return r, path, arms


def capture(job):
    r, path, limit, action = job
    args = [limit, 15, 16, *path, "--", "source", len(r["path"]), *action]
    cache = (
        STATE
        / "source"
        / a.fingerprint([a.digest(BIN), a.digest(a.NET), r["root"], args])
    )
    if not cache.exists():
        cache.write_text(run(BIN, r["root"], *args))
    return cache.read_text().splitlines()


def decode(lines, path, action, base):
    events = [(i, s) for i, s in enumerate(lines) if s.startswith("bypass ")]
    if action:
        kind, _, start = action
        expected = "Reduction" if kind == "lmr" else "Futility"
        if len(events) != 1 or events[0][1] != f"bypass {expected} 15 {start}":
            raise ValueError(("wrong intervention", events))
        i = events[0][0]
        if lines[:i] != base[:i]:
            raise ValueError("search diverged before intervention")
        lines = lines[:i] + lines[i + 1 :]
    elif events:
        raise ValueError("baseline changed")
    return parse("\n".join(lines), path)


def visit(v):
    return {
        **compact(v),
        **{k: v[k] for k in ("target", "move", "outcome", "excluded") if k in v},
    }


def chain(v, vs, n):
    # Excluded searches share a ply. Stay inside the actual move's node interval.
    line = [visit(v)]
    for _ in range(n):
        edge = v["move"]
        end = edge["start"] + edge["result"]["nodes"]
        candidates = [
            w
            for w in vs
            if w.get("parent") == v["id"]
            and w["ply"] == v["ply"] + 1
            and edge["start"] <= w["start"] < end
        ]
        v = candidates[-1]
        if v["score"] != -edge["result"]["score"]:
            raise ValueError("reply score mismatch")
        line.append(visit(v))
    if v.get("stop") == "beta":
        line[-1]["cutoff"] = v["order"][-1]
        line[-1]["picked"] = v["order"]
    return line


def summarize(decoded, action, first):
    it, counts, vs = decoded
    writes = [
        v for v in vs if v["iteration"] == 15 and v["start"] >= first and "stored" in v
    ]
    if len(writes) != 2:
        raise ValueError("expected two originating searches")
    lines = [chain(w, vs, 4) for w in writes]
    if action:
        kind, ply, start = action
        sites = [
            v for line in lines for v in line if v["ply"] == ply and v["start"] == start
        ]
        if len(sites) != 1 or (
            kind == "rfp" and sites[0].get("stop") == "reverse_futility"
        ):
            raise ValueError("intervention missed its source")
        if kind == "lmr":
            parent = next(
                v
                for line in lines
                for v in line
                if v.get("move", {}).get("start") == start and v["ply"] == ply - 1
            )
            if (
                "lmr" in parent["move"]
                or parent["move"]["request"] != sites[0]["depth"]
            ):
                raise ValueError("failed to restore requested depth")
    defense = [visit(v) for v in vs if v["iteration"] == 16 and v["ply"] in (7, 8)]
    return {
        "action": action,
        "writers": lines,
        "defense": defense,
        "iterations": it[-2:],
        "total": counts[-1]["nodes"],
    }


def experiment(r, path, arms):
    limits = [r["budget"], "depth=16"]
    jobs = [(r, path, limit, m) for limit in limits for m in arms.values()]
    with ThreadPoolExecutor(7) as pool:
        logs = list(pool.map(capture, jobs))
    results = {}
    for (row, p, limit, action), log in zip(jobs, logs, strict=True):
        if not action:
            base = log
        results[limit, tuple(action)] = summarize(
            decode(log, p, action, base), action, row["hits"][-1]["writes"][-2]["start"]
        )
    runs = {}
    for label, action in arms.items():
        fixed, depth = [results[limit, tuple(action)] for limit in limits]
        if fixed["iterations"][-1]["depth"] != 16 or any(
            fixed[k] != depth[k] for k in ("writers", "defense", "iterations")
        ):
            raise ValueError(("unmatched fixed-depth search", label))
        if depth["total"] != fixed["iterations"][-1]["nodes"]:
            raise ValueError("wrong depth cost")
        runs[label] = {**fixed, "depth_nodes": depth["total"]}
    control = runs["baseline"]
    if {**control["iterations"][-1], "total": control["total"]} != r["baseline"]:
        raise ValueError("champion mismatch")
    source = r["hits"][-1]["writes"][-2:]
    for w, line in zip(source, control["writers"], strict=True):
        if any(
            w[k] != line[0][k]
            for k in ("start", "stored", "end", "alpha", "beta", "nodes")
        ):
            raise ValueError("original write mismatch")
    return runs


def alternatives(r, path, runs):
    from tt_compare import history, references

    cases = [
        (label, line)
        for label, result in runs.items()
        for line in result["writers"]
        if "cutoff" in line[-1]
    ]
    prefix = path[:-1]
    refs = references(
        sorted(
            {
                history(r, [*prefix[len(r["path"]) :], line[-1]["cutoff"]])
                for _, line in cases
            }
        )
    )

    def replay(item):
        label, line = item
        move = line[-1]["cutoff"]
        ref = refs[history(r, [*prefix[len(r["path"]) :], move])]
        if ref[0]["pv"][0] != ref[1]["pv"][0]:
            raise ValueError("no agreed response")
        alt = [*prefix, move, ref[1]["pv"][0]]
        action = runs[label]["action"]
        raw = capture((r, alt, r["budget"], action))
        base = capture((r, alt, r["budget"], []))
        it, _, vs = decode(raw, alt, action, base)
        if it[-2:] != runs[label]["iterations"]:
            raise ValueError("alternate path changed search")
        start = line[-1]["start"]
        v = next(w for w in vs if w["ply"] == len(prefix) and w["start"] == start)
        if v["score"] != line[-1]["score"] or v["order"][-1] != move:
            raise ValueError("wrong cutoff")
        branch = chain(v, vs, 1)
        reply = branch[1]
        edge = reply.get("move", {})
        if "result" in edge:
            lo = edge["start"]
            hi = lo + edge["result"]["nodes"]
        else:
            lo = reply["start"]
            hi = lo + reply["nodes"]
        continuations = [
            {**visit(z), "mode": z["mode"]}
            for z in vs
            if lo <= z["start"] < hi
            and z["ply"] >= reply["ply"]
            and (z["mode"] == "q" or z["ply"] > reply["ply"])
        ]
        return {
            "arm": label,
            "cutoff": branch[0],
            "reply": reply,
            "continuations": continuations,
        }

    # The two Rc6 probes share a path. Keep their baseline cache writes serial.
    return {"references": refs, "traces": [replay(item) for item in cases]}


def main():
    manifest = json.loads((INPUT / "manifest.json").read_text())
    for name, digest in manifest["evidence"].items():
        if a.digest(INPUT / name) != digest:
            raise ValueError("changed C.1–2 evidence")
    for tool in (a.SF, a.NET):
        if a.digest(tool) != manifest["tools"][str(tool)]:
            raise ValueError("changed reference or network")
    r, path, arms = design()
    runs = experiment(r, path, arms)
    alt = alternatives(r, path, runs)
    OUT.mkdir(exist_ok=True)
    for name, obj in (("runs", runs), ("alternatives", alt)):
        (OUT / (name + ".json")).write_text(json.dumps(obj, indent=1) + "\n")
    record = {
        "history": r["root"],
        "path": path,
        "budget": r["budget"],
        "depth": 16,
        "inputs": {
            str(f.resolve().relative_to(Path.cwd())): a.digest(f)
            for f in (BIN, a.NET, a.SF, INPUT / "manifest.json", Path(__file__))
        },
        "evidence": {f: a.digest(OUT / f) for f in ("runs.json", "alternatives.json")},
    }
    (OUT / "manifest.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
