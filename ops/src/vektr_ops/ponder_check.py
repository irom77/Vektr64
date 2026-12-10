"""Play the engine against itself with pondering on, the way lichess-bot calls it.

Run: python -m vektr_ops.ponder_check --engine PATH --games N --tc BASE+INC --threads T
Prints "games N, forfeits F, errors E, ponderhits H" and exits 1 when F or E is not 0.
"""

import argparse
import concurrent.futures
import logging
import sys
import time
from dataclasses import dataclass

import chess
import chess.engine

MAX_PLIES = 300
GRACE_S = 5.0  # how long past the mover's clock an engine may take to answer before it is hung


@dataclass
class Counts:
    errors: int = 0
    ponderhits: int = 0


class _UnexpectedOutput(logging.Handler):
    """python-chess only logs engine lines nobody asked for (e.g. a second bestmove); count them."""

    def __init__(self, counts: Counts):
        super().__init__(logging.WARNING)
        self.counts = counts

    def emit(self, record: logging.LogRecord) -> None:
        if "Unexpected engine output" in record.getMessage():
            self.counts.errors += 1
            print(f"error: {record.getMessage()}", file=sys.stderr)


def next_clock(remaining_s: float, used_s: float, inc_s: float) -> float:
    """Clock after a move that took used_s seconds, with the increment added."""
    return remaining_s - used_s + inc_s


def forfeited(remaining_s: float) -> bool:
    return remaining_s < 0


def play_game(
    engines: list[chess.engine.SimpleEngine],
    base_s: float,
    inc_s: float,
    counts: Counts | None = None,
    grace_s: float = GRACE_S,
) -> bool:
    """Play one game; engines[0] is white. Returns True when a side lost on time.

    A move that does not arrive within the mover's clock plus `grace_s`, or arrives as None,
    is counted in `counts.errors` and ends the game. A ponder hit is counted whenever the
    position an engine is asked to move in is the one it expected after its last best move
    and ponder move.
    """
    counts = counts if counts is not None else Counts()
    board = chess.Board()
    clocks = [base_s, base_s]
    expected: list[str | None] = [None, None]
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        while not board.is_game_over(claim_draw=True) and board.ply() < MAX_PLIES:
            side = 0 if board.turn == chess.WHITE else 1
            limit = chess.engine.Limit(
                white_clock=clocks[0], black_clock=clocks[1], white_inc=inc_s, black_inc=inc_s
            )
            if expected[side] is not None and board.epd() == expected[side]:
                counts.ponderhits += 1
            start = time.monotonic()
            future = pool.submit(engines[side].play, board, limit, ponder=True)
            try:
                result = future.result(timeout=max(clocks[side], 0.0) + grace_s)
            except concurrent.futures.TimeoutError:
                counts.errors += 1
                print(f"error: no bestmove within {clocks[side] + grace_s:.1f} s", file=sys.stderr)
                return False
            used = time.monotonic() - start
            if forfeited(clocks[side] - used):  # lost before the increment is added
                return True
            clocks[side] = next_clock(clocks[side], used, inc_s)
            if result.move is None:
                counts.errors += 1
                print("error: the engine answered with no move", file=sys.stderr)
                return False
            board.push(result.move)
            ponder_move = getattr(result, "ponder", None)
            if ponder_move is not None and ponder_move in board.legal_moves:
                after = board.copy(stack=False)
                after.push(ponder_move)
                expected[side] = after.epd()
            else:
                expected[side] = None
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ponder_check")
    parser.add_argument("--engine", required=True)
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument("--tc", default="60+0.6", help="BASE+INC in seconds")
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args(argv)
    base_s, inc_s = (float(x) for x in args.tc.split("+"))

    games = forfeits = 0
    counts = Counts()
    chess_log = logging.getLogger("chess.engine")
    handler = _UnexpectedOutput(counts)
    chess_log.addHandler(handler)
    for n in range(args.games):
        engines = []
        before = counts.errors
        try:
            for _ in range(2):
                engine = chess.engine.SimpleEngine.popen_uci(args.engine)
                engine.configure({"Threads": args.threads})
                engines.append(engine)
            # Alternate colours: odd games swap which engine plays white.
            order = engines if n % 2 == 0 else engines[::-1]
            if play_game(order, base_s, inc_s, counts):
                forfeits += 1
        except Exception as exc:  # engine crash, illegal move, protocol error
            counts.errors += 1
            print(f"error: {exc!r}", file=sys.stderr)
        finally:
            for engine in engines:
                try:
                    if counts.errors > before:  # a hung or confused engine may ignore `quit`
                        engine.close()
                    else:
                        engine.quit()
                except Exception:
                    pass
        games += 1
    chess_log.removeHandler(handler)
    print(
        f"games {games}, forfeits {forfeits}, errors {counts.errors}, "
        f"ponderhits {counts.ponderhits}"
    )
    return 1 if forfeits or counts.errors else 0


if __name__ == "__main__":
    sys.exit(main())
