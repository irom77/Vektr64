"""A2.6A.5 one full-width entry ply after a qualifying last move."""
import json
from concurrent.futures import ThreadPoolExecutor

import chess

from checks import matched
from freeze import a, BIN, HERE, POSITIONS, STATE
from measure import positions, run

MODES = ("Q0","full","captures","cover","exchange","uncover")


def expected(r):
    """Reconstruct the predecessor independently. Test attacks per stationary slider."""
    b = a.replay(dict(r,ply=len(r["history"].split())))
    after = b.copy(stack=False)
    move = b.pop()
    modes = {"full"}
    if not b.is_capture(move):
        return modes
    modes.add("captures")
    victim = (chess.square(chess.square_file(move.to_square),chess.square_rank(move.from_square))
              if b.is_en_passant(move) else move.to_square)
    king = after.king(after.turn)
    if b.piece_type_at(victim) != chess.PAWN:
        modes.add("exchange")
    elif chess.square_distance(victim,king)==1:
        modes.add("cover")
    targets = chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king] | (
        (after.rooks | after.queens) & after.occupied_co[after.turn])
    sliders = (b.bishops | b.rooks | b.queens) & b.occupied_co[b.turn]
    for sq in chess.scan_forward(sliders & ~chess.BB_SQUARES[move.from_square]):
        if after.attacks_mask(sq) & ~b.attacks_mask(sq) & targets:
            modes.add("uncover")
    return modes


def main():
    data = positions()
    archive = json.loads((HERE/"measurements.json").read_text())
    baseline = json.loads((HERE/"coverage.json").read_text())
    binary = a.digest(BIN/"boundary")
    hashes = {name:a.digest(HERE/name) for name in ("positions.jsonl","measurements.json","coverage.json")}
    cache = STATE/"captures"/a.fingerprint([binary,hashes,a.digest(a.NET)])
    cache.mkdir(parents=True,exist_ok=True)

    def probe(i):
        r = data[i]
        modes = expected(r)
        row = {}
        for m in MODES:
            result,log = run(r["history"],m,"audit" if m=="full" else "probe")
            if result["entries"] != 1 or result["hits"] != int(m in modes):
                raise ValueError((i,m,modes,result))
            if m=="full":
                tried = []
                depth = 0
                for line in log:
                    if line.startswith("enter "):
                        depth += 1
                    elif line.startswith("leave "):
                        depth -= 1
                    elif depth==1 and line.startswith("pick "):
                        tried.append(line.split()[2])
                legal = [mv.uci() for mv in chess.Board(r["fen"]).legal_moves]
                if sorted(tried)!=sorted(legal):
                    raise ValueError(f"Incomplete full ply {i}")
            ref = result if m=="full" else row["full"] if m in modes else baseline["rows"][i]["Q0"]
            if result!=ref:
                raise ValueError(f"probe mismatch {i} {m}")
            row[m] = result
        return row

    with ThreadPoolExecutor(8) as pool:
        probes = list(pool.map(probe,range(len(data))))
        print("Entry predicates and full move sets verified",flush=True)
        rows = matched(data,archive,cache,MODES,pool)
    doc = dict(dataset=a.digest(POSITIONS),binary=binary,inputs=hashes,probes=probes,rows=rows)
    (HERE/"captures.json").write_text(json.dumps(doc,separators=(",",":"))+"\n")


if __name__ == "__main__":
    main()
