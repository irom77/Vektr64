import hashlib
import json
import multiprocessing
import sys
import subprocess
from pathlib import Path
import chess.engine
import chess.pgn

HERE = Path(__file__).resolve().parent
sys.path.insert(1, str(HERE.parent / "losses"))
import review
from loss_report import compare

CACHE = Path("state/replies")
K = (0, 1, 2, 4, 8)
CLASSES = ("unstable", "reply", "deeper", "late", "evaluation")
B = (10, 3, 30)


def classify(g, t=30):
    if g[0] >= t:
        return "unstable"
    for i, label in enumerate(("reply", "deeper", "deeper", "late"), 1):
        if min(g[i:]) >= t:
            return label
    return "evaluation"


def verdict(n, total):
    return (
        "search"
        if 5 * n >= 3 * total
        else "training"
        if 5 * (total - n) >= 3 * total
        else "mixed"
    )


def terminal(b):
    o = b.outcome()
    if o or b.is_repetition(3) or b.is_fifty_moves():
        return (
            (0, 0.5)
            if not o or o.winner is None
            else (-100000, 0)
            if o.winner
            else (100000, 1)
        )


def search(e, b, n=10):
    end = terminal(b)
    if end:
        return dict(cp=end[0], es=end[1], pv=[], nodes=0)
    info = e.analyse(b, chess.engine.Limit(nodes=n * 1000000), game=object())
    return dict(
        cp=info["score"].black().score(mate_score=100000),
        pv=[m.uci() for m in info["pv"]],
        nodes=info["nodes"],
    )


def reference(sf, b):
    if terminal(b):
        return search(sf, b)

    # Keep the complete PV before review.analyse truncates it.
    class Capture:
        def analyse(self, *args, **kwargs):
            self.info = sf.analyse(*args, **kwargs)
            return self.info

    capture = Capture()
    result = review.analyse(capture, b, 10000000)
    result["pv"] = [m.uci() for m in capture.info["pv"]]
    return result


def run(d):
    path = CACHE / (d["id"] + ".json")
    with next(
        (review.live.ROOT / "box/game_records").glob("* - " + path.stem + ".pgn")
    ).open() as f:
        game = chess.pgn.read_game(f)
    root = list(game.mainline())[d["ply"] - 1].board()
    assert root.fen() == d["fen"] and not game.errors and root.turn == chess.BLACK
    moves = dict(m=d["moves"][-1] if d["bad"][-1] else d["played"], s=d["best"])
    data = (
        json.loads(path.read_text())
        if path.exists()
        else dict(moves=moves, history=[m.uci() for m in root.move_stack], raw={})
    )
    assert data["moves"] == moves and data["history"] == [
        m.uci() for m in root.move_stack
    ]

    def get(key, fn):
        raw = data["raw"]
        if key not in raw:
            raw[key] = fn()
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data))
            tmp.replace(path)
        return raw[key]

    boards = {}
    with review.engine() as sf:
        for side, move in moves.items():
            b = root.copy()
            b.push_uci(move)
            get(side, lambda: reference(sf, b))
            boards[side] = b
        if data["raw"]["s"]["es"] - data["raw"]["m"]["es"] < 0.1 - 1e-9:
            return
        for side, b in boards.items():
            line = []
            while len(line) < 8 and not terminal(b):
                pv = (
                    data["raw"].get(side + "pv0", data["raw"][side])
                    if not line
                    else get(side + "pv" + str(len(line)), lambda: search(sf, b))
                )["pv"]
                assert pv
                for move in pv:
                    b.push_uci(move)
                    line.append(move)
                    if len(line) == 8 or terminal(b):
                        break
            assert line[:2] == data["raw"][side]["pv"][: len(line[:2])]
            get(side + "line", lambda: line)
            get(side + "end", lambda: search(sf, b))
    with review.engine(True) as bot:
        for n in B:
            for side, move in moves.items():
                b = root.copy()
                b.push_uci(move)
                line = data["raw"][side + "line"]
                for k in range(9):
                    if k in K:
                        get(f"{side}{n}/{k}", lambda: search(bot, b, n))
                    if k < len(line):
                        b.push_uci(line[k])
    print(path.stem, flush=True)


def sample():
    games = json.loads((HERE.parent / "losses/results.json").read_text())["games"]
    confirmed = [d for d in games if d["result"] == "confirmed"]
    cases = [d for d in confirmed if d["bad"][-1] and not d["labels"]["tactical"]]
    controls = [d for d in confirmed if not d["bad"][-1]]
    assert (len(cases), len(controls)) == (35, 44)
    return cases + controls


def main():
    assert (
        hashlib.sha256(review.BIN.read_bytes()).hexdigest()
        == review.BIN.with_suffix(".sha256").read_text().strip()
    )
    assert (
        hashlib.sha256(review.NET.read_bytes()).hexdigest()
        == "88dc106bff3e2904a5f87cab19c3e1c06f48eba9721eb06ed4ef07dbdd6d6245"
    )
    CACHE.mkdir(exist_ok=True)
    rows = sample()
    if "report" in sys.argv:
        return report(rows)
    with multiprocessing.Pool(10) as pool:
        list(pool.imap_unordered(run, rows[:3] if "pilot" in sys.argv else rows))


def features(b):
    king = b.king(False)
    ring = chess.SquareSet(chess.BB_KING_ATTACKS[king])
    material = [
        sum(len(b.pieces(p, c)) * v for p, v in zip(range(2, 6), (3, 3, 5, 9)))
        for c in (False, True)
    ]
    return dict(
        phase="early"
        if sum(material) >= 50
        else "middle"
        if sum(material) > 20
        else "end",
        material=material[0] - material[1],
        pawns=len(b.pieces(1, False)) - len(b.pieces(1, True)),
        king=sum(b.is_attacked_by(True, s) for s in ring),
        check=b.is_check(),
    )


def summarize(d):
    data = json.loads((CACHE / (d["id"] + ".json")).read_text())
    raw = data["raw"]
    root = chess.Board()
    for move in data["history"]:
        root.push_uci(move)
    assert root.fen() == d["fen"]
    loss = round(raw["s"]["es"] - raw["m"]["es"], 4)
    row = dict(id=d["id"], opp=d["opp"], target=d["bad"][-1], fen=d["fen"], loss=loss)
    for side, move in data["moves"].items():
        b = root.copy()
        b.push_uci(move)
        r = row[side] = dict(move=move, sf=raw[side]["cp"], es=raw[side]["es"])
        pv = raw[side]["pv"]
        if side == "m":
            reply = b.parse_uci(pv[0]) if pv else None
            row["tactical"] = bool(
                reply and (b.is_capture(reply) or b.gives_check(reply))
            )
        if loss < 0.1:
            continue
        line = raw[side + "line"]
        repeats = []
        for i in range(len(line) + 1):
            if b.is_repetition(2):
                repeats.append(i)
            if i < len(line):
                assert not terminal(b)
                b.push_uci(line[i])
        assert len(line) == 8 or terminal(b)
        static = int(
            subprocess.check_output(
                [review.BIN, "diagnose", review.NET], input=b.fen() + "\n", text=True
            ).split()[0]
        )
        r.update(
            line=line,
            repeats=repeats,
            terminal=bool(terminal(b)),
            end=features(b),
            static=-static if b.turn else static,
            sf8=raw[side + "end"]["cp"],
            scores={n: [raw[f"{side}{n}/{k}"]["cp"] for k in K] for n in B},
        )
        r["error8"] = dict(
            static=r["static"] - r["sf8"], searched=r["scores"][10][-1] - r["sf8"]
        )
    if loss < 0.1:
        return row
    row["runs"] = {}
    for n in B:
        m, s = (row[x]["scores"][n] for x in "ms")
        gaps = [a - b for a, b in zip(s, m)]
        gains = {
            x: abs(row[x]["sf"] - scores[0]) - abs(row[x]["sf8"] - scores[-1])
            for x, scores in zip("ms", (m, s))
        }
        side = max(gains, key=gains.get)
        if gains[side] <= 0:
            side = "neither"
        elif gains["m"] == gains["s"]:
            side = "tie"
        row["runs"][n] = dict(
            gaps=gaps,
            gains=gains,
            side=side,
            classes={t: classify(gaps, t) for t in (15, 30, 60)},
        )
    return row


def report(rows):
    games = list(map(summarize, rows))
    kept = [g for g in games if g["loss"] >= 0.1]
    stats = {}
    for n in B:
        stats[n] = {}
        for t in (15, 30, 60):
            items = []
            for g in kept:
                label = g["runs"][n]["classes"][t]
                items.append(
                    dict(
                        target=g["target"],
                        opp=g["opp"],
                        search=label in CLASSES[:3],
                        forced=label in ("reply", "deeper"),
                        residual=label in CLASSES[3:],
                        **{c: c == label for c in CLASSES},
                    )
                )
            rates = {
                c: compare(items, c) for c in (*CLASSES, "search", "residual", "forced")
            }
            rates["decision"] = verdict(
                rates["search"]["hits"][0], rates["search"]["n"][0]
            )
            stats[n][t] = rates
    (HERE / "results.json").write_text(
        json.dumps(dict(plies=K, stats=stats, games=games), indent=1) + "\n"
    )


if __name__ == "__main__":
    main()
