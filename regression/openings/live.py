import multiprocessing as mp
from collections import Counter

import chess.engine
import chess.pgn
import chess.polyglot
from play import BOOK, ROOT, key
from vektr_ops import book, regression, stats
from vektr_ops.results import POINTS

FAMILY = {
    "French Defense": "French",
    "Ruy Lopez": "Ruy",
    "Sicilian Defense": "Sicilian",
    "Caro-Kann Defense": "Caro",
}


def trace(game, reader):
    board = game.board()
    hits = []
    exit_board = board.copy()
    for move in game.mainline_moves():
        if not board.turn:
            entries = list(reader.find_all(board)) if board.ply() < 20 else []
            code = book.encode_move(board, move)
            weight = sum(e.weight for e in entries if e.raw_move == code)
            if weight:
                hits.append(
                    (board.fullmove_number, weight, sum(e.weight for e in entries))
                )
                exit_board = None
            elif exit_board is None or board.ply() == 1:
                exit_board = board.copy()
            if board.ply() >= 21:
                break
        board.push(move)
    return exit_board or board, hits


class Mainline(chess.pgn.GameBuilder):
    def begin_parse_san(self, board, san):
        if board.ply() >= 22:
            return chess.pgn.SKIP

    def begin_variation(self):
        return chess.pgn.SKIP

    def end_variation(self):
        pass


def games():
    with chess.polyglot.open_reader(BOOK) as reader:
        for path in sorted((ROOT / "box/game_records").glob("*.pgn")):
            with path.open() as stream:
                game = chess.pgn.read_game(stream, Visitor=Mainline)
            h = game.headers
            if (
                h["Black"] != "Vektr64"
                or not h["Event"].startswith("rated ")
                or h["Variant"] != "Standard"
            ):
                continue
            if h["Result"] not in POINTS:
                continue
            date = h["UTCDate"]
            period = (
                "early"
                if date < "2026.12.08"
                else "sample"
                if date <= "2026.12.20"
                else "late"
            )
            family = h.get("Opening", "?").split(":")[0]
            score = POINTS[h["Result"]][1] / 2
            expected = stats.expected_score(int(h["BlackElo"]) - int(h["WhiteElo"]))
            board, hits = trace(game, reader)
            yield (
                FAMILY.get(family, family),
                period,
                score,
                score - expected,
                board,
                hits,
                h["White"],
            )


def evaluate(batch):
    with chess.engine.SimpleEngine.popen_uci(
        "tools/stockfish-linux-x86-64-universal"
    ) as engine:
        assert engine.id["name"].startswith("Stockfish 19")
        regression.configure(engine)
        for board in batch:
            info = engine.analyse(
                board, chess.engine.Limit(nodes=1000000), game=object()
            )
            cp = info["score"].black().score(mate_score=100000)
            cache(board).write_text(str(cp))


def cache(board):
    return ROOT / "sf19-1M" / str(chess.polyglot.zobrist_hash(board))


if __name__ == "__main__":
    rows = list(games())
    (ROOT / "sf19-1M").mkdir(exist_ok=True)
    todo = list({key(b): b for *_, b, h, w in rows if not cache(b).exists()}.values())
    print(len(rows), len(todo), Counter(p for f, p, *_ in rows), flush=True)
    if not todo:
        raise SystemExit
    with mp.Pool(8) as pool:
        pool.map(evaluate, [todo[i::8] for i in range(8)])
