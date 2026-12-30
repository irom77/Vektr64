"""Rebuild legal tactical inventories independently of the engine's move filters."""
import json
from concurrent.futures import ThreadPoolExecutor

import chess

from measure import a, HERE, BIN, POSITIONS, positions, run


def inventory(b):
    captures, promotions, checks, mates = [], [], [], []
    for m in b.legal_moves:
        u = m.uci()
        capture = b.is_capture(m)
        if capture:
            captures.append(u)
        if m.promotion:
            promotions.append(u)
        if b.gives_check(m):
            if not capture:
                checks.append(u)
            b.push(m)
            if b.is_checkmate():
                mates.append(u)
            b.pop()
    return dict(captures=captures, promotions=promotions, quiet_checks=checks, mates=mates,
                quiet_mates=[m for m in mates if m in checks])


def parse(b, log):
    stack, visits = [], []
    for line in log:
        tag, *x = line.split()
        if tag == "enter":
            if stack:
                b.push_uci(stack[-1]["tried"][-1]["move"])
            _, ply, mode, _, alpha, beta, start, raw, check, _ = x
            assert mode == "q" and int(ply) == len(stack) and (check=="true") == b.is_check()
            v = dict(ply=int(ply), alpha=int(alpha), beta=int(beta), start=int(start),
                     raw=int(raw), check=b.is_check(), see=[], tried=[], stop="exhausted",
                     **inventory(b))
            stack.append(v)
            visits.append(v)
        elif tag == "leave":
            v = stack.pop()
            v.update(nodes=int(x[0])-v["start"], score=int(x[1]), bound=x[2])
            v["stand_pat"] = ("in_check" if v["check"] else "cut" if v["stop"]=="stand_pat"
                              else "raise" if v["raw"]>v["alpha"] else "fail_low")
            if stack:
                b.pop()
        elif tag == "stop":
            stack[-1]["stop"] = x[0]
        elif tag == "see":
            stack[-1]["see"].append(x[0])
        elif tag == "generated":
            stack[-1]["generated"] = int(x[0])
        elif tag == "pick":
            stack[-1]["tried"].append(dict(move=x[1], start=int(x[2])))
        elif tag == "result":
            m = stack[-1]["tried"][-1]
            m.update(score=int(x[0]), nodes=int(x[1])-m["start"])
        elif tag != "omitted":
            raise ValueError(line)
    if stack:
        raise ValueError("truncated audit")
    return visits


def main():
    data = positions()
    boards = [chess.Board(r["fen"]) for r in data]
    expected = list(a.trace(a.VK, a.NET, boards))

    def audit(i):
        r = data[i]
        base, log = run(r["history"], "Q0", "audit")
        plain, _ = run(r["history"], "Q0", "probe")
        mate, _ = run(r["history"], "Q1", "probe")
        visits = parse(boards[i], log)
        if (base != plain or (base["raw"],base["score"],base["pv"]) != expected[i][:3]
                or len(visits) != base["q"]):
            raise ValueError(f"trace parity failed {i}")
        legal = visits[0]["quiet_mates"]
        if legal:
            if mate["pv"][0] not in legal or mate["score"] != 29999:
                raise ValueError(f"missed mate {i}")
        elif base != mate:
            raise ValueError(f"unexpected Q1 change {i}")
        return dict(game=r["game"], index=i, Q0=base, Q1=mate, visits=visits)

    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(audit, range(len(data))))
    doc = dict(dataset=a.digest(POSITIONS), binary=a.digest(BIN/"boundary"), plain=a.digest(a.VK), rows=rows)
    (HERE/"coverage.json").write_text(json.dumps(doc,indent=1)+"\n")


if __name__ == "__main__":
    main()
