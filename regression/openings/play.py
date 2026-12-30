import random
import sys
from pathlib import Path

import chess.pgn
import chess.polyglot
from vektr_ops import match

ROOT = Path("state/openings").resolve()
BOOK = ROOT / "box/book/vektr.bin"
LINES = {
    "French": "e4 e6",
    "Ruy": "e4 e5 Nf3 Nc6 Bb5",
    "Sicilian": "e4 c5",
    "Caro": "e4 c6",
}


def key(board):
    return board.epd()


def openings(reader, prefix, count):
    rng = random.Random(prefix)
    seen = set()
    for _ in range(count):
        for trial in range(100):
            board = chess.Board()
            for san in prefix.split():
                move = board.parse_san(san)
                reader.find(
                    board,
                    exclude_moves=[
                        e.move for e in reader.find_all(board) if e.move != move
                    ],
                )
                board.push(move)
            while board.ply() < 20:
                try:
                    board.push(reader.weighted_choice(board, random=rng).move)
                except IndexError:
                    break
            if key(board) not in seen:
                break
        seen.add(key(board))
        yield board


def run(smoke):
    engines = [
        match.Engine(
            name,
            Path("state/a2-matches/vektr").resolve(),
            {"EvalFile": str(Path("state/pilot/champ.vknn").resolve())},
        )
        for name in ("Alpha", "Beta")
    ]
    with chess.polyglot.open_reader(BOOK) as reader:
        for name, prefix in LINES.items():
            size = 2 if smoke else 50
            boards = list(openings(reader, prefix, size if smoke else 200))
            for i in range(0, len(boards), size):
                folder = ROOT / ("smoke" if smoke else "full") / name / str(i)
                folder.mkdir(parents=True, exist_ok=True)
                done = folder / "done"
                if done.exists():
                    continue
                book = folder / "starts.pgn"
                with book.open("w") as out:
                    for board in boards[i : i + size]:
                        print(chess.pgn.Game.from_board(board), file=out, end="\n\n")
                result, _ = match.run_batch(
                    Path("tools/fastchess").resolve(),
                    *engines,
                    tc="5+0.05",
                    book=book,
                    pairs=size,
                    jobs=10,
                    seed=123 + i,
                    workdir=folder,
                    low_priority=False,
                )
                print(name, i, result.games, result.bad, flush=True)
                assert result.games == size * 2 and result.valid
                done.touch()


if __name__ == "__main__":
    run({"smoke": True, "full": False}[sys.argv[1]])
