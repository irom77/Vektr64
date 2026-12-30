"""A2.4 independent full-window probes after verified defenses."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import investigate as a
from interventions import BIN, TRACES, cached, history


def main(jobs):
    inputs = {str(p): a.digest(p) for p in (a.NET, a.SF, a.VK, BIN, TRACES, TRACES.with_name("lines.jsonl"))}
    cases = {c["game"]: c for c in a.selected()}
    games = {g["game"]: g for g in map(json.loads, (TRACES.with_name("lines.jsonl")).read_text().splitlines())}
    boards, records = [], {}
    for i, row in enumerate(json.loads(TRACES.read_text())["traces"]):
        if row["status"] not in ("preferred", "endpoint"):
            continue
        name = row["game"]
        board = a.branches(cases[name], games[name]["refs"])[row["branch"]].copy()
        for mv in row["path"][:2] if row["status"] == "endpoint" else row["path"]:
            board.push_uci(mv)
        key = tuple(history(board))
        if key not in records:
            boards.append(board)
            records[key] = dict(game=name, indices=[], fen=board.fen())
        records[key]["indices"].append(i)
    for record, (raw, quiet, line, _) in zip(records.values(), a.trace(a.VK, a.NET, boards), strict=True):
        record.update(raw=raw, quiet=quiet, line=line)

    cache = a.STATE / ("sf-v1-" + a.digest(a.SF))
    cache.mkdir(exist_ok=True, parents=True)

    def worker(offset):
        with a.start(a.SF) as engine:
            sf = a.Queries(engine, cache)
            for b in boards[offset::jobs]:
                rec = records[tuple(history(b))]
                rec["reference"] = sf(b)
                # Search one ordinary ply at the boundary with all legal moves available.
                line = cached(inputs, history(b), "depth=1").splitlines()[0].split()
                if line[:2] != ["iteration", "1"]:
                    raise ValueError("Missing one-ply result")
                rec["one"] = dict(nodes=int(line[2]), score=int(line[3]), pv=line[4:])
                end = b.copy()
                for mv in rec["line"]:
                    end.push_uci(mv)
                if rec["line"]:
                    rec["endpoint"] = sf(end)

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(worker, range(jobs)))
    for rec in records.values():
        if "endpoint" in rec:
            rec["endpoint_ref"] = (-1)**len(rec["line"]) * rec["endpoint"]["score"]
        else:
            rec["endpoint_ref"] = rec["reference"]["score"]
    (a.HERE/"leaves.json").write_text(json.dumps(dict(inputs=inputs, leaves=list(records.values())), indent=1)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    main(parser.parse_args().jobs)
