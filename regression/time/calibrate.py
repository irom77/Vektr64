"""Paired clock measurements. No game results enter the calibration."""
import concurrent.futures
import io
import json
import os
import random
import re
import statistics
import sys
import time
from pathlib import Path

import chess.engine
import chess.pgn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "a2/matches"))
import run

run.STATE = run.ROOT / "state/time-matches"
run.BIN = run.STATE / "vektr"


def play(index):
    path = folder / f"{index}.json"
    if path.exists():
        return json.loads(path.read_text())
    game = chess.pgn.read_game(io.StringIO(book[index // 2]))
    board = game.end().board()
    clocks = [5., 5.]
    rows = []
    with chess.engine.SimpleEngine.popen_uci(str(run.BIN), env=dict(os.environ, VEKTR_CALIBRATE="1")) as engine:
        engine.configure({"Threads": 1, "Hash": 16, "EvalFile": str(run.NET), "adapt_time": index % 2})
        while not board.is_game_over() and not board.is_repetition(3) and not board.is_fifty_moves():
            side = board.turn
            limit = chess.engine.Limit(white_clock=clocks[1], black_clock=clocks[0], white_inc=.05, black_inc=.05)
            start = time.monotonic()
            result = engine.play(board, limit, info=chess.engine.INFO_ALL)
            elapsed = time.monotonic() - start
            clocks[side] -= elapsed
            if clocks[side] <= 0 or result.move not in board.legal_moves:
                raise RuntimeError((index, board.fen(), result.move, clocks))
            scale = float(result.info["string"].split()[1]) if index % 2 else 1.
            rows.append([board.fullmove_number, elapsed * 1000, clocks[side], scale])
            clocks[side] += .05
            board.push(result.move)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows))
    tmp.replace(path)
    print(index, len(rows), flush=True)
    return rows


if __name__ == "__main__":
    if run.digest(run.NET) != run.NET_SHA:
        sys.exit("Champion changed")
    folder = run.STATE / ("cal-" + run.freeze())
    folder.mkdir(exist_ok=True)
    book = re.split(r"(?m)(?=^\[Event )", run.BOOK.read_text())[1:]
    random.Random(2606).shuffle(book)
    book = book[10600:10700]
    with concurrent.futures.ThreadPoolExecutor(10) as pool:
        games = list(pool.map(play, range(200)))
    means = []
    for bit in range(2):
        rows = [r for g in games[bit::2] for r in g]
        means.append(statistics.mean(r[1] for r in rows))
        phases = [statistics.mean(r[1] for r in rows if lo <= r[0] <= hi)
                  for lo, hi in [(1, 20), (21, 40), (41, 999)]]
        print(bit, means[-1], phases, min(r[2] for r in rows),
              statistics.quantiles([r[3] for r in rows], n=10)[::4])
    if abs(means[1] / means[0] - 1) > .05:
        sys.exit("Recalibrate")
