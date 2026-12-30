"""A2.6C.2. Compare actual TT bounds to independent side-to-move references."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from order_sample import walk
from tt_origin import BIN, OUT, STATE, a, compact, parse, run

LIMITS = (250000, 1000000)
MARGIN = 50


def rows():
    return list(map(json.loads, (OUT / "writes.jsonl").read_text().splitlines()))


def history(r, extra=()):
    return " ".join([r["root"], *r["path"], *extra]).strip()


def references(histories):
    cache = STATE / a.digest(a.SF)
    cache.mkdir(exist_ok=True, parents=True)

    def query(h):
        engine = a.start(a.SF)
        try:
            search = a.Queries(engine, cache)
            return [search(walk(h), n) for n in LIMITS]
        finally:
            engine.quit()

    with ThreadPoolExecutor(6) as pool:
        return dict(zip(histories, pool.map(query, histories), strict=True))


def gap(w, refs):
    """Conservative signed gap. An upper bound cannot prove optimism."""
    if any(x["mate"] is not None for x in refs):
        return None
    s = w["score"]
    hi = max(x["score"] for x in refs)
    lo = min(x["score"] for x in refs)
    if w["bound"] in ("exact", "lower") and s > hi:
        return s - hi
    if w["bound"] in ("exact", "upper") and s < lo:
        return s - lo
    return 0


def first_conflict(r, h, refs):
    return next(
        (
            w
            for w in h["writes"]
            if w["route"] == r["path"] and (gap(w, refs) or 0) >= MARGIN
        ),
        None,
    )


def sources(data, refs):
    for r in data:
        seen = set()
        for hit in r["hits"]:
            ref = refs[history(r)]
            last = hit["writes"][-1]
            if last["route"] != r["path"]:
                raise ValueError("source history requires separate label")
            if last["start"] in seen:
                continue
            seen.add(last["start"])
            first = first_conflict(r, hit, ref)
            yield r, hit, first, last


def labels(data):
    refs = references(sorted({history(r) for r in data if r["hits"]}))
    children = sorted(
        {
            history(r, [w["best"]])
            for r, h, first, last in sources(data, refs)
            for w in (first, last)
            if w
        }
    )
    refs.update(references(children))
    # Re-root after the preferred response, so a reduced upper bound on
    # that particular move can be checked independently of sibling moves.
    further = set()
    for r, _, first, last in sources(data, refs):
        for w in (first, last):
            if not w:
                continue
            h = history(r, [w["best"]])
            pv = refs[h][-1]["pv"]
            for n in range(1, 4 if r["group"] == "case" else 2):
                b = walk(h + " " + " ".join(pv[:n]))
                if not b.is_game_over():
                    further.add(h + " " + " ".join(pv[:n]))
    refs.update(references(sorted(further)))
    (OUT / "references.json").write_text(json.dumps(refs, indent=1) + "\n")
    return refs


def follow(r, w, ref, cache):
    """Last PVS attempt for each move of the 1M reply, starting at the actual writer's child."""
    path = r["path"] + [w["best"]] + ref[-1]["pv"][:12]
    d = w["iteration"]
    args = [r["budget"], d, d, *path]
    file = cache / a.fingerprint([r["root"], args])
    if not file.exists():
        file.write_text(run(BIN, r["root"], *args))
    its, _, vs = parse(file.read_text(), path)
    if any(r["baseline"][k] != v for k, v in its[-1].items()):
        raise ValueError("changed replay")
    v = next(
        v
        for v in vs
        if v["start"] == w["child"]["start"]
        and v["ply"] == w["ply"] + 1
        and v["mode"] == "n"
    )
    if compact(v) != w["child"]:
        raise ValueError(("wrong source child", v, w))
    line = []
    while v["ply"] < len(path):
        line.append(
            {
                **compact(v),
                **{k: v[k] for k in ("mode", "target", "outcome", "move") if k in v},
            }
        )
        children = [z for z in vs if z.get("parent") == v["id"]]
        if v.get("qsearch"):
            v = next(z for z in children if z["mode"] == "q" and z["ply"] == v["ply"])
            continue
        edge = v.get("move", {})
        if "result" not in edge:
            break
        end = edge["start"] + edge["result"]["nodes"]
        attempts = [
            z
            for z in children
            if z["ply"] == v["ply"] + 1 and edge["start"] <= z["start"] < end
        ]
        if not attempts:
            break
        v = attempts[-1]
    return line


def compare(job, refs, cache):
    r, h, first, last = job
    ref = refs[history(r)]
    evidence = []
    for w in [first, last] if first and first != last else [last]:
        response = refs[history(r, [w["best"]])]
        line = follow(r, w, response, cache)
        after = refs.get(history(r, [w["best"], response[-1]["pv"][0]]))
        result = line[0].get("move", {}).get("result")
        reply_gap = (
            gap(result, [{"score": -x["score"], "mate": x["mate"]} for x in after])
            if after and result
            else None
        )
        evidence.append(
            {
                "start": w["start"],
                "best": w["best"],
                "gap": gap(w, ref),
                "child_gap": gap(w["child"], response),
                "agree": response[0]["pv"][0] == response[-1]["pv"][0],
                "line": line,
                "reply_gap": reply_gap,
            }
        )
    return {
        "group": r["group"],
        "game": r["game"],
        "branch": r["branch"],
        "budget": r["budget"],
        "history": history(r),
        "read": h["read"]["start"],
        "first": first and first["start"],
        "source": last["start"],
        "gap": gap(last, ref),
        "same_iteration": last["iteration"] == h["read"]["iteration"],
        "evidence": evidence,
    }


def report(data, refs):
    cache = STATE / a.fingerprint([a.digest(BIN), a.digest(a.NET)])
    cache.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(7) as pool:
        results = list(
            pool.map(lambda job: compare(job, refs, cache), sources(data, refs))
        )
    (OUT / "comparison.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in results)
    )
    files = ["writes.jsonl", "references.json", "comparison.jsonl"]
    summary = {}
    for group in ("miss", "correct", "disagree", "case"):
        subset = [r for r in data if r["group"] == group]
        writers = [z for z in results if z["group"] == group]
        summary[group] = {
            "positions": len(subset),
            "with_reads": sum(bool(r["hits"]) for r in subset),
            "reads": Counter(h["kind"] for r in subset for h in r["hits"]),
            "writers": len(writers),
            "optimistic": sum((z["gap"] or 0) >= MARGIN for z in writers),
        }
    manifest = {
        "summary": summary,
        "margin": MARGIN,
        "limits": LIMITS,
        "inputs": {
            name: a.digest(OUT.parent / name)
            for name in (
                "ordering/manifest.json",
                "ordering/snapshots.jsonl",
                "ordering/confirmed.json",
                "ordering/features.json",
                "ordering/labels.json",
                "positions.jsonl",
                "../traces.json",
                "tt_origin.py",
                "tt_compare.py",
                "../trace_search.py",
            )
        },
        "tools": {str(f): a.digest(f) for f in (BIN, a.NET, a.SF)},
        "evidence": {name: a.digest(OUT / name) for name in files},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    data = rows()
    report(data, labels(data))
