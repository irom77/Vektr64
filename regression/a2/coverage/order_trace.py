"""Collect actual picker snapshots at champion PV replies and verified tactical forks."""

import json
from concurrent.futures import ThreadPoolExecutor

from order_sample import CACHE, LIMIT, OUT, data, reply, walk
from freeze_defenses import GAME, HERE, STATE, a
from map_lines import HISTORY, PATHS
from trace_defenses import EXTRA, PRIMARY
from trace_search import parse, run, targets

BIN = STATE / "order-build/release/examples/search_trace"


def tasks():
    saved = json.loads((HERE.parent / "traces.json").read_text())["traces"]
    for t, old in zip(targets(), saved, strict=True):
        game, branch, budget, b, path, status, _ = t
        if status != "preferred":
            continue
        assert (game, branch, budget, list(path)) == (
            old["game"],
            old["branch"],
            old["budget"],
            old["path"],
        )
        h = " ".join(m.uci() for m in b.move_stack)
        yield dict(
            sample="miss",
            game=game,
            branch=branch,
            budget=budget,
            path=list(path),
            root=h,
            expected=old["iterations"][-1],
            visit=old["visits"][-1],
        )
    branches = dict(json.loads((HERE / "branches.json").read_text()))
    more = json.loads((HERE / "more-traces.json").read_text())
    initial = json.loads((HERE / "traces.json").read_text())
    champion = next(r for r in data() if r["game"] == GAME and "decision" in r["roles"])
    for name in PRIMARY + EXTRA + list(more):
        path = branches[name]["path"] if name in more else PATHS[name]
        vs = (more if name in more else initial)[name]["visits"]
        v = next(
            (
                v
                for v in reversed(vs)
                if "move" in v and "result" in v["move"] and v["iteration"] == 16
            ),
            None,
        )
        yield dict(
            sample="case",
            game=GAME,
            branch=name,
            budget=5000000,
            path=path,
            root=HISTORY,
            expected=champion["baseline"]["5000000"],
            visit=v,
        )
    labels = json.loads((OUT / "labels.json").read_text())
    for idx, r in enumerate(data()):
        ref = r["baseline"][LIMIT]
        target = labels[reply(r)]
        if not target:
            continue
        group = next(
            k
            for k in (
                "persistent",
                "decision",
                "sound",
                "unsound",
                "extra",
                "stress",
                "pilot",
                "balanced",
                "material",
            )
            if k in r["roles"]
        )
        if group == "decision":
            group = r["group"] + "_decision"
        yield dict(
            sample="control" if group in ("balanced", "material") else "screen",
            game=r["game"],
            branch=group,
            index=idx,
            budget=int(LIMIT),
            path=[ref["pv"][0], target[0]["move"]],
            root=r["history"],
            expected=ref,
            visit=None,
        )


def snapshot(task):
    r = task.copy()
    ref = r.pop("expected")
    old = r.pop("visit")
    depth = ref["depth"]
    path = r["path"]
    if r["sample"] == "miss":
        if ref["pv"][: len(path) - 1] != path[:-1]:
            raise ValueError("wrong fork")
        r["incumbent"] = ref["pv"][len(path) - 1]
    h = r.pop("root")
    r["history"] = " ".join([h, *path[:-1]])
    b = walk(r["history"])
    args = [r["budget"], depth, depth, *path, "--", "order"]
    file = CACHE / a.fingerprint([a.digest(BIN), a.digest(a.NET), h, args])
    if not file.exists():
        file.write_text(run(BIN, h, *args))
    iterations, counts, visits = parse(file.read_text(), path)
    if any(ref[k] != v for k, v in iterations[-1].items()) or counts[-1]["nodes"] != ref.get(
        "total", counts[-1]["nodes"]
    ):
        raise ValueError(("champion", r["game"], path))
    choices = [
        v
        for v in visits
        if v["ply"] == len(path) - 1
        and "ordering" in v
        and v["excluded"] == (old["excluded"] if old else "-")
    ]
    if r["sample"] == "case":
        r["ordinary"] = [
            dict(
                start=v["start"],
                depth=v["depth"],
                stop=v.get("stop"),
                picked=v["order"],
                singular=v.get("singular"),
                move=v.get("move"),
                tt=v.get("tt"),
                rank=[m for m, _ in v["ordering"]].index(path[-1]) + 1 if "ordering" in v else None,
            )
            for v in visits
            if v["ply"] == len(path) - 1 and v["mode"] == "n" and v["excluded"] == "-"
        ]
    if old:
        choices = [v for v in choices if v["start"] == old["start"]]
    elif r["sample"] in ("screen", "control"):
        choices = [
            v for v in choices if v["bound"] == "exact" and visits[v["parent"]]["bound"] == "exact"
        ]
    if not choices:
        if old:
            raise ValueError(("missing visit", r))
        return r
    v = choices[-1]
    if old and v.get("move") != old.get("move"):
        raise ValueError(("move changed", r))
    order = [mv for mv, _ in v["ordering"]]
    if order[: len(v["order"])] != v["order"] or sorted(order) != sorted(
        m.uci() for m in b.legal_moves
    ):
        raise ValueError("Picker or inventory mismatch")
    r.update(
        {
            k: v[k]
            for k in (
                "start",
                "excluded",
                "static",
                "alpha",
                "beta",
                "depth",
                "tt",
                "move",
                "ordering",
                "outcome",
                "bound",
            )
            if k in v
        }
    )
    return r


if __name__ == "__main__":
    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(snapshot, tasks()))
    (OUT / "snapshots.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
