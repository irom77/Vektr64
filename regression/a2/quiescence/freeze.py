"""Freeze A2.6A histories before comparing Q0 and Q1."""
import json
import sys
from pathlib import Path

import chess

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import investigate as a
from trace_search import targets

STATE = Path("state/a26")
BIN = STATE/"build/release/examples"
POSITIONS = HERE/"positions.jsonl"
CRITICAL = [("iapMXt4j", 5000000, 15, "c3c4"), ("ngTq7rqG", 250000, 11, "f5g7")]


def build():
    rows = {}

    def add(game, role, history, **meta):
        b = chess.Board()
        for m in history.split():
            b.push_uci(m)
        r = rows.setdefault(history, dict(game=game, history=history, fen=b.fen(), roles=[]))
        if game != r["game"]:
            raise ValueError("unexpected cross-game overlap")
        if role not in r["roles"]:
            r["roles"].append(role)
        r.update(meta)

    for c in a.comp.load():
        g, h = c["game"], c["history"]
        add(g, c["group"], h)
        if "before" in c:
            *prior, offer, _ = h.split()
            add(g, "decision", " ".join(prior), offer=offer, group=c["group"])
    for c in a.load_cases(a.PILOT):
        add(c["game"], "pilot", c["history"], split=c["split"])
    for role, name in [("extra","extra-offers"), ("stress","stress")]:
        for c in map(json.loads, (a.HERE/f"{name}.jsonl").read_text().splitlines()):
            add(c["game"], role, c["history"], offer=c["line"][0])
    for g, _, _, board, path, status, _ in targets():
        if status == "preferred":
            board = board.copy()
            for mv in path[:-1]:
                board.push_uci(mv)
            prefix = " ".join(m.uci() for m in board.move_stack)
            add(g, "before_defense", prefix)
            add(g, "after_defense", prefix+" "+path[-1])
    for g in map(json.loads, (a.HERE/"lines.jsonl").read_text().splitlines()):
        if g["group"] != "unsound":
            continue
        name = g["game"]
        h = next(h for h,r in rows.items() if r["game"] == name and "unsound" in r["roles"])
        pv = g["comparisons"]["accepted"]["5000000"]["champion"]["pv"]
        add(name, "tip", " ".join([h,*pv]))
        for game, n, i, move in CRITICAL:
            if game != name:
                continue
            pv = g["comparisons"]["decision"][str(n)]["champion"]["pv"]
            prefix = " ".join(h.split()[:-2]+pv[:i])
            add(name, "fork", prefix, alternative=move, played=pv[i])
            add(name, "incumbent", prefix+" "+pv[i])
            add(name, "resource", prefix+" "+move)
            if move == "c3c4":
                add(name, "mate", prefix+" c3c4 d8d2")
    return list(rows.values())


if __name__ == "__main__":
    data = build()
    POSITIONS.write_text("".join(json.dumps(r)+"\n" for r in data))
    paths = [a.comp.DATA, a.PILOT, a.SAVED, a.HERE/"lines.jsonl", a.HERE/"extra-offers.jsonl",
             a.HERE/"stress.jsonl", a.HERE/"screen.json", POSITIONS, a.NET]
    manifest = {str(p.relative_to(Path.cwd()) if p.is_absolute() else p): a.digest(p) for p in paths}
    (HERE/"manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print(len(data), "unique histories")
