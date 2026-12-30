"""Pre-search observations. No reference scores, visit outcomes or PV labels enter features."""

import json
import chess
from order_sample import OUT, walk
from freeze_defenses import a

VALUES = (0, 1, 3, 3, 5, 9, 0)


def contact(b, side):
    """Directed attack edges to the other side's non-pawns, including pinned attackers."""
    return {
        (src, dst)
        for dst in chess.scan_forward(b.occupied_co[not side] & ~b.pawns & ~b.kings)
        for src in b.attackers(side, dst)
    }


def ring(b, side):
    return {
        (src, dst)
        for dst in chess.SquareSet(chess.BB_KING_ATTACKS[b.king(side)])
        for src in b.attackers(not side, dst)
    }


def mate_moves(b):
    # Passing is a diagnostic threat test, never a legal reply to check.
    if b.is_check():
        return set()
    p = b.copy(stack=False)
    p.push(chess.Move.null())
    out = set()
    for m in list(p.legal_moves):
        if p.gives_check(m):
            p.push(m)
            if p.is_checkmate():
                out.add(m.uci())
            p.pop()
    return out


def inventory(b):
    return {
        m.uci(): b.copy(stack=False)
        for m in b.legal_moves
        if not b.is_capture(m) and not m.promotion
    }


def describe(b, children, scores):
    side = b.turn
    old = contact(b, side)
    pressure = ring(b, side)
    balance = sum(
        VALUES[p.piece_type] * (1 if p.color == side else -1) for p in b.piece_map().values()
    )
    flags = []
    if balance >= 2:
        flags.append("ahead")
    if len(pressure) >= 3:
        flags.append("exposed")
    for uci, child in children.items():
        m = b.parse_uci(uci)
        # Ignore unchanged contacts of the mover carried to its new square.
        old_edges = {(m.to_square if src == m.from_square else src, dst) for src, dst in old}
        new = contact(child, side) - old_edges
        majors = any(child.piece_type_at(dst) in (chess.ROOK, chess.QUEEN) for _, dst in new)
        threat = any(
            VALUES[child.piece_type_at(src)] < VALUES[child.piece_type_at(dst)]
            or not child.is_attacked_by(not side, dst)
            for src, dst in new
        )
        safe = not child.is_attacked_by(not side, m.to_square)
        disrupt = any(
            src
            in child.pieces(chess.BISHOP, not side)
            | child.pieces(chess.ROOK, not side)
            | child.pieces(chess.QUEEN, not side)
            and chess.between(src, dst) & chess.BB_SQUARES[m.to_square]
            for src, dst in pressure - ring(child, side)
        )
        ours = {dst for src, dst in new}
        counter = bool(ours & {src for src, _ in pressure})
        relief = len(pressure) - len(ring(child, side)) >= 2
        escape = b.is_attacked_by(not side, m.from_square) and safe
        # Side to move flips after making the candidate.
        gain = -scores[uci] - scores["parent"]
        equal = any(
            VALUES[child.piece_type_at(src)] == VALUES[child.piece_type_at(dst)] for src, dst in new
        )
        tests = dict(
            exchange=equal,
            trade_ahead=equal and balance >= 2,
            check=child.is_check(),
            major=majors,
            valuable=threat,
            safe_major=majors and safe,
            counter=counter,
            block=disrupt,
            relief=relief,
            escape=escape,
            mate=bool(mate_moves(child)),
            static50=gain >= 50,
            tactical=majors or counter or disrupt,
            shield=counter or disrupt or relief,
            exposed_counter=counter and "exposed" in flags,
            ahead_tactical=balance >= 2 and (majors or counter or disrupt),
        )
        yield uci, dict(flags=[k for k, v in tests.items() if v], gain=gain, context=flags)


def main():
    histories = dict.fromkeys(
        r["history"] for r in map(json.loads, (OUT / "snapshots.jsonl").read_text().splitlines())
    )
    rows = {}
    for history in histories:
        b = walk(history)
        children = inventory(b)
        for uci, child in children.items():
            child.push_uci(uci)
        boards = {"parent": b, **children}
        scores = {
            k: s[0] for k, s in zip(boards, a.comp.probe(a.VK, a.NET, boards.values()), strict=True)
        }
        rows[history] = dict(raw=scores["parent"], moves=dict(describe(b, children, scores)))
    (OUT / "features.json").write_text(json.dumps(rows, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
