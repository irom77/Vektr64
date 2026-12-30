"""A2.6C.1. Identify TT returns on the frozen B.5 replies and replay by key."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from order_report import examples, groups
from order_trace import HERE, a, parse, run, tasks

STATE = Path("state/a26c")
BIN = STATE / "build/release/examples/search_trace"
OUT = HERE / "origins"


def key(r):
    return r["game"], r["branch"], r["budget"], tuple(r["path"]), r.get("index")


def sample():
    inputs = {key(t): t for t in tasks()}
    g = groups(list(examples()))
    for r in g["missed"] + g["confirmed"]:
        t = inputs[key(r)]
        p = r["path"]
        pv = t["expected"]["pv"]
        label = (
            "miss"
            if r["sample"] == "miss"
            else ("correct" if pv[: len(p)] == p else "disagree")
        )
        yield dict(t, group=label, start=r["start"])
    t = next(
        t for t in inputs.values() if t["sample"] == "case" and t["branch"] == "Nxe5"
    )
    yield dict(t, group="case", start=4101965)


def replay(t, mode, cache):
    d = t["expected"]["depth"]
    args = [t["budget"], d, d, *t["path"], "--", mode]
    path = cache / a.fingerprint([t["root"], args])
    if not path.exists():
        log = run(BIN, t["root"], *args)
        path.write_text(log)
    else:
        log = path.read_text()
    it, counts, vs = parse(log, t["path"] if mode == "order" else [])
    if any(t["expected"][k] != v for k, v in it[-1].items()) or counts[-1][
        "nodes"
    ] != t["expected"].get("total", counts[-1]["nodes"]):
        raise ValueError(("champion parity", key(t)))
    return vs


def consumers(t, vs):
    ply = len(t["path"])
    parent = next(
        w
        for w in vs
        if w["start"] == t["start"] and w["ply"] == ply - 1 and w["mode"] == "n"
    )
    for w in vs:
        if w["ply"] != ply or w.get("stop") != "tt":
            continue
        p = vs[w["parent"]]
        if p is parent:
            yield "ordinary", w
        elif (
            p.get("parent") == parent["id"]
            and p["excluded"] != "-"
            and parent["singular"][2]
        ):
            yield "verification", w
        elif (
            t["group"] == "case"
            and p["excluded"] == "-"
            and p["start"] < parent["start"]
        ):
            yield "earlier", w


def collect(t, cache):
    vs = replay(t, "order", cache)
    hits = list(consumers(t, vs))
    row = {
        k: t[k] for k in ("game", "branch", "group", "budget", "root", "path", "start")
    }
    row["baseline"] = t["expected"]
    row["hits"] = []
    if hits:
        origins = replay(t, "origin", cache)
        for kind, w in hits:
            row["hits"].append(link(origins, t["path"], kind, w))
    return row


def main():
    cache = STATE / a.fingerprint([a.digest(BIN), a.digest(a.NET)])
    cache.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(7) as pool:
        rows = list(pool.map(lambda t: collect(t, cache), sample()))
    (OUT / "writes.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def compact(v):
    return {
        k: v[k]
        for k in (
            "iteration",
            "start",
            "ply",
            "depth",
            "check_extension",
            "alpha",
            "beta",
            "static",
            "tt",
            "singular",
            "stop",
            "nodes",
            "score",
            "bound",
            "hash",
            "route",
            "stored",
            "written_move",
            "end",
        )
        if k in v
    }


def writer(v, vs):
    row = compact(v)
    if v["score"] != v["stored"]["score"] or v["bound"] != v["stored"]["bound"].lower():
        raise ValueError("store disagrees with search")
    # Fail-low entries can carry a stale move. Recover the first maximum
    # from actual search results, independent of the packed move.
    mv = next(
        m
        for m, z in v["searched"].items()
        if z.get("result", {}).get("score") == v["score"]
    )
    if v["written_move"] not in ("-", mv):
        raise ValueError("inconsistent best move")
    edge = v["searched"][mv]
    end = edge["start"] + edge["result"]["nodes"]
    children = [
        w
        for w in vs
        if w.get("parent") == v["id"]
        and w["ply"] == v["ply"] + 1
        and edge["start"] <= w["start"] < end
    ]
    if not children or children[-1]["score"] != -v["score"]:
        raise ValueError("missing supporting child")
    return dict(row, best=mv, edge=edge, child=compact(children[-1]))


def link(vs, path, kind, w):
    read = next(
        z
        for z in vs
        if z.get("route") == path and z["mode"] == "n" and z["start"] == w["start"]
    )
    if read.get("stop") != "tt" or read["tt"] != w["tt"]:
        raise ValueError("read mismatch")
    writes = [writer(z, vs) for z in vs if "stored" in z and z["end"] <= read["start"]]
    writes.sort(key=lambda z: z["end"])
    if (
        not writes
        or writes[-1]["stored"] != read["tt"]
        or writes[-1]["hash"] != read["hash"]
    ):
        raise ValueError("unmatched TT read")
    return {"kind": kind, "read": compact(read), "writes": writes}


if __name__ == "__main__":
    main()
