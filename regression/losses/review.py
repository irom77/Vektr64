import hashlib
import json
import multiprocessing
import sys
from pathlib import Path

import chess.engine
import chess.pgn

sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "openings"))
import live

STATE = Path("state/losses")
BIN = Path("state/a2-matches/vektr")
NET = Path("state/pilot/champ.vknn")
BUDGETS = (100000, 1000000, 10000000)


def sample():
    paths = []
    for path in (live.ROOT / "box/game_records").glob("*.pgn"):
        with path.open() as stream:
            h = chess.pgn.read_headers(stream)
        if (
            h["Black"] == "Vektr64"
            and h["Event"].startswith("rated ")
            and h["Variant"] == "Standard"
            and h["Result"] in live.POINTS
        ):
            paths.append(path)
    rows = []
    for path, (family, _, score, _, board, _, opp) in zip(
        sorted(paths), live.games(), strict=True
    ):
        cp = int(live.cache(board).read_text())
        if score == 0 and cp >= -40:
            rows.append((path, board.ply(), family, opp, cp))
    assert len(rows) == 172 and sum(r[2] in ("French", "Ruy") for r in rows) == 56
    return rows


def crossing(scores, start):
    i = max((i for i, s in enumerate(scores) if s >= 0.35), default=-1)
    return i if i >= 0 and i < len(scores) - 1 and (start + i) % 2 else None


def labels(game, node, b, reply, sf):
    material = sum(
        len(b.pieces(p, c)) * v
        for c in chess.COLORS
        for p, v in zip(range(2, 6), (3, 3, 5, 9))
    )
    base, inc = map(int, game.headers["TimeControl"].split("+"))
    left = node.parent.parent.clock() if node.parent.parent else base
    spent = max(0, left + inc - node.clock()) if b.ply() > 1 else 0
    ev = next(
        (
            v.end().eval()
            for v in node.parent.variations[1:]
            if v.move == node.move and v.end().eval()
        ),
        node.eval(),
    )
    cp = ev.black().score(mate_score=100000) if ev else None
    after = node.board()
    m = chess.Move.from_uci(reply)
    tactical = after.is_capture(m) or after.gives_check(m)
    after.push(m)
    king = after.king(False)
    attack = (
        after.is_check()
        or sum(
            after.is_attacked_by(True, s)
            for s in chess.SquareSet(chess.BB_KING_ATTACKS[king])
        )
        >= 3
    )
    return {
        "phase": "early" if material >= 50 else "middle" if material > 20 else "end",
        "clock": left,
        "spent": spent,
        "low": left <= 30,
        "fast": spent <= 1,
        "tactical": tactical,
        "attack": attack,
        "pawn": b.piece_type_at(node.move.from_square) == 1,
        "bot_cp": cp,
        "sf_cp": sf,
        "aware": None if cp is None else cp <= -50,
        "sf_worse": sf <= -50,
    }


def split(bad):
    return "still wrong" if bad[-1] else "more search" if any(bad) else "fixed already"


def engine(champ=False):
    e = chess.engine.SimpleEngine.popen_uci(
        str(BIN) if champ else "tools/stockfish-linux-x86-64-universal"
    )
    if not champ:
        assert e.id["name"].startswith("Stockfish 19")
    e.configure(
        dict(
            Threads=1,
            Hash=16,
            **({"EvalFile": str(NET.resolve())} if champ else {"UCI_ShowWDL": True}),
        )
    )
    return e


def analyse(e, b, n, move=None):
    info = e.analyse(
        b,
        chess.engine.Limit(nodes=n),
        game=object(),
        root_moves=[chess.Move.from_uci(move)] if move else None,
    )
    w = info["wdl"].black()
    pv = [m.uci() for m in info["pv"][:2]]
    return {
        "wdl": list(w),
        "es": w.expectation(),
        "cp": info["score"].black().score(mate_score=100000),
        "pv": pv,
        "nodes": info["nodes"],
    }


def verify_same_move(d, game, save):
    # Keep an independent forced score even if the unrestricted PV chose the
    # historical move. Search noise between two runs of one move isn't loss.
    if "played" in d and d["played"] == d["best"] and "forced" not in d:
        b = list(game.mainline())[d["ply"] - 1].board()
        with engine() as sf:
            d["forced"] = analyse(sf, b, 3000000, d["played"])
        save()


def run(row):
    path, start, family, opp, cp = row
    with path.open() as f:
        game = chess.pgn.read_game(f)
    h = game.headers
    assert h["White"] == opp and h["Result"] == "1-0" and not game.errors
    file = STATE / (h["GameId"] + ".json")
    d = (
        json.loads(file.read_text())
        if file.exists()
        else {
            "id": h["GameId"],
            "family": family,
            "opp": opp,
            "start": start,
            "exit": cp,
            "termination": h["Termination"],
            "scan": [],
            "deep": {},
            "moves": [],
        }
    )

    def save():
        tmp = file.with_suffix(".tmp")
        tmp.write_text(json.dumps(d))
        tmp.replace(file)

    if "result" in d:
        verify_same_move(d, game, save)
        return
    nodes = [game, *game.mainline()][start:]
    scan = d["scan"]
    with engine() as sf:
        for node in nodes[len(scan) :]:
            b = node.board()
            scan.append(
                {
                    "es": b.result().startswith("0-1") * 1.0
                    if b.is_checkmate()
                    else 0.5,
                    "terminal": b.result(),
                }
                if b.is_game_over()
                else analyse(sf, b, 200000)
            )
            save()
        i = crossing([s["es"] for s in scan], start)
        result = "gradual"
        if h["Termination"] != "Normal":
            result = h["Termination"]
        elif i is not None:
            b = nodes[i].board()
            node = nodes[i + 1]
            played = node.move.uci()
            deep = d["deep"]

            def check(key):
                if key not in deep:
                    deep[key] = analyse(sf, b, 3000000, None if key == "best" else key)
                    save()
                return deep[key]

            best = check("best")
            deep[best["pv"][0]] = best
            actual = check(played)
            d.update(
                fen=b.fen(),
                ply=start + i,
                played=played,
                best=best["pv"][0],
                labels=labels(
                    game,
                    node,
                    b,
                    actual["pv"][1] if len(actual["pv"]) > 1 else scan[i + 1]["pv"][0],
                    actual["cp"],
                ),
            )
            if best["es"] - actual["es"] >= 0.1 - 1e-9:
                result = "confirmed"
    if result == "confirmed":
        with engine(True) as bot:
            for n in BUDGETS[len(d["moves"]) :]:
                d["moves"].append(
                    bot.play(b, chess.engine.Limit(nodes=n), game=object()).move.uci()
                )
                save()
        with engine() as sf:
            d["bad"] = [best["es"] - check(m)["es"] >= 0.1 - 1e-9 for m in d["moves"]]
        d["split"] = split(d["bad"])
    verify_same_move(d, game, save)
    d["result"] = result
    save()
    print(d["id"], flush=True)


if __name__ == "__main__":
    assert (
        hashlib.sha256(BIN.read_bytes()).hexdigest()
        == BIN.with_suffix(".sha256").read_text().strip()
    )
    assert (
        hashlib.sha256(NET.read_bytes()).hexdigest()
        == "88dc106bff3e2904a5f87cab19c3e1c06f48eba9721eb06ed4ef07dbdd6d6245"
    )
    STATE.mkdir(exist_ok=True)
    rows = sample()
    with multiprocessing.Pool(10) as pool:
        list(pool.imap_unordered(run, rows[:5] if "pilot" in sys.argv else rows))
