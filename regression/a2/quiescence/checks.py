"""A2.6A.4 independent first-ply quiet-check filters. Run from repo root."""
import json
from concurrent.futures import ThreadPoolExecutor

import chess

from freeze import a, BIN, HERE, POSITIONS, STATE
from measure import positions, run

MODES = ("Q0", "Q2", "discovered", "double", "few", "safe")


def expected(fen):
    """Independent legal oracle for moves outside the baseline move set."""
    b = chess.Board(fen)
    wanted = {m:[] for m in MODES}
    if b.is_check():
        return wanted
    for m in list(b.legal_moves):
        if b.is_capture(m) or m.promotion == chess.QUEEN or not b.gives_check(m):
            continue
        castle = b.is_castling(m)
        b.push(m)
        checkers = b.checkers()
        replies = list(b.legal_moves)
        wanted["Q2"].append(m.uci())
        if not castle and any(s != m.to_square for s in checkers):
            wanted["discovered"].append(m.uci())
        if len(checkers)>1:
            wanted["double"].append(m.uci())
        if len(replies)<=2:
            wanted["few"].append(m.uci())
        if not any((chess.square(chess.square_file(r.to_square),chess.square_rank(r.from_square))
                    if b.is_en_passant(r) else r.to_square) in checkers for r in replies):
            wanted["safe"].append(m.uci())
        b.pop()
    return wanted


def matched(data, archive, cache, modes, pool):
    def search(task):
        r, mode = task
        i, limit = r["index"], r["limit"]
        path = cache/f"{i}-{limit}-{mode}.json"
        if not path.exists():
            result, _ = run(data[i]["history"],mode,limit)
            del result["us"]
            path.write_text(json.dumps(result))
        result = json.loads(path.read_text())
        if mode=="Q0" and any(v!=r["Q0"][k] for k,v in result.items()):
            raise ValueError(f"baseline mismatch {i} {limit}")
        if type(limit) is int and result["total"] != r["Q0"]["total"]:
            raise ValueError("node mismatch")
        return result

    rows = archive["rows"]
    jobs = [(r,m) for r in rows for m in modes]
    for (r,m), result in zip(jobs,pool.map(search,jobs),strict=True):
        r[m] = result
    for r in rows:
        del r["Q1"]
    return rows


def main():
    data = positions()
    archive = json.loads((HERE/"measurements.json").read_text())
    baseline = json.loads((HERE/"coverage.json").read_text())
    hashes = {name:a.digest(HERE/name) for name in ("positions.jsonl","measurements.json","coverage.json")}
    binary = a.digest(BIN/"boundary")
    cache = STATE/"checks"/a.fingerprint([binary,hashes,a.digest(a.NET)])
    cache.mkdir(parents=True,exist_ok=True)

    def probe(i):
        pos = data[i]
        wanted = expected(pos["fen"])
        row = {}
        for mode in MODES:
            result, log = run(pos["history"],mode,"audit")
            if mode == "Q0" and result != baseline["rows"][i]["Q0"]:
                raise ValueError(f"Q0 mismatch {i}")
            depth, tried = 0, []
            for line in log:
                if line.startswith("enter "):
                    depth += 1
                elif line.startswith("leave "):
                    depth -= 1
                elif line.startswith("pick ") and depth == 1:
                    tried.append(line.split()[2])
            if mode == "Q0":
                original = set(tried)
            added = sorted(set(tried)-original)
            if added != sorted(wanted[mode]) or result["hits"] != len(added):
                raise ValueError((i, mode, added, wanted[mode], result))
            row[mode] = dict(result,added=added)
        return row

    with ThreadPoolExecutor(8) as pool:
        probes = list(pool.map(probe,range(len(data))))
        print("All legal inventories matched",flush=True)
        rows = matched(data, archive, cache, MODES, pool)
    doc = dict(dataset=a.digest(POSITIONS),binary=binary,inputs=hashes,probes=probes,rows=rows)
    (HERE/"checks.json").write_text(json.dumps(doc,separators=(",",":"))+"\n")


if __name__ == "__main__":
    main()
