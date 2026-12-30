"""A2.6B.3. Preserve visit windows, ancestry and actual searches separately from fresh probes."""

import subprocess
from map_lines import HISTORY, PATHS, board
from freeze_defenses import HERE, OFF, STATE, a, json, ThreadPoolExecutor
from trace_search import parse, run

BIN = STATE / "build/release/examples/search_trace"
PRIMARY = ["c4", "Bg5", "Nd4", "Nxe5"]
EXTRA = ["Nd4alt", "c4early", "Rc1", "Nxf5"]
WATCH = PRIMARY + EXTRA + ["Qf6", "Nd4good", "Bg4draw", "Bg4late", "Qe5"]
BUDGET = 5000000
DEPTH = 16


def replay(limit, *args):
    key = a.fingerprint([a.digest(BIN), a.digest(a.NET), HISTORY, limit, args])
    path = STATE / "logs" / key
    if not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        log = run(BIN, HISTORY, limit, *args)
        path.write_text(log)
    return path.read_text()


def probe(path):
    # A standalone full-window endpoint is distinct from the in-tree scout.
    cmd = [BIN.with_name("boundary"), a.NET, "Q0", "probe"]
    output = subprocess.run(
        cmd, input=" ".join([HISTORY, *path]) + "\n", text=True, check=True, capture_output=True
    ).stdout
    _, raw, q, *line = output.splitlines()[0].split()
    return dict(raw=int(raw), score=int(q), line=line, end=board(path + line).fen())


def trace(name, plain, path=None):
    path = path or PATHS[name]
    log = replay(BUDGET, 1, DEPTH, *path)
    if plain.splitlines() != [
        x for x in log.splitlines() if x.startswith(("iteration ", "total "))
    ]:
        raise ValueError(name)
    _, _, visits = parse(log, path)
    records = []
    for v in visits:
        if v["ply"] != len(path) - 1:
            continue
        children = [w for w in visits if w.get("parent") == v["id"] and w["ply"] == len(path)]
        chain = []
        node = v
        while "parent" in node:
            node = visits[node["parent"]]
            chain.append([node["ply"], node["bound"], node.get("score")])
        record = {k: x for k, x in v.items() if k not in ("order", "id", "parent")}
        record["ancestors"] = chain
        record["children"] = [
            {k: x for k, x in w.items() if k not in ("order", "parent", "id")} for w in children
        ]
        records.append(record)
    return name, dict(
        fresh_stm=probe(path), visits=records, deepest_prefix=max(v["ply"] for v in visits)
    )


if __name__ == "__main__":
    plain = run(OFF, HISTORY, BUDGET)
    with ThreadPoolExecutor(4) as pool:
        traces = dict(pool.map(lambda k: trace(k, plain), WATCH))
    (HERE / "traces.json").write_text(json.dumps(traces, indent=1) + "\n")
