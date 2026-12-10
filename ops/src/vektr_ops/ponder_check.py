"""Play the engine against itself with pondering on, the way lichess-bot calls it.

Run: python -m vektr_ops.ponder_check --engine PATH --games N --tc BASE+INC --threads T
Prints "games N, forfeits F, errors E" and exits 1 when F or E is not 0.
"""

import argparse
import sys
import time

import chess
import chess.engine

MAX_PLIES = 300


def next_clock(remaining_s: float, used_s: float, inc_s: float) -> float:
    """Clock after a move that took used_s seconds, with the increment added."""
    return remaining_s - used_s + inc_s


def forfeited(remaining_s: float) -> bool:
    return remaining_s < 0


def play_game(engines: list[chess.engine.SimpleEngine], base_s: float, inc_s: float) -> bool:
    """Play one game; engines[0] is white. Returns True when a side lost on time."""
    board = chess.Board()
    clocks = [base_s, base_s]
    while not board.is_game_over(claim_draw=True) and board.ply() < MAX_PLIES:
        side = 0 if board.turn == chess.WHITE else 1
        limit = chess.engine.Limit(
            white_clock=clocks[0], black_clock=clocks[1], white_inc=inc_s, black_inc=inc_s
        )
        start = time.monotonic()
        result = engines[side].play(board, limit, ponder=True)
        used = time.monotonic() - start
        if forfeited(clocks[side] - used):  # lost before the increment is added
            return True
        clocks[side] = next_clock(clocks[side], used, inc_s)
        board.push(result.move)
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ponder_check")
    parser.add_argument("--engine", required=True)
    parser.add_argument("--games", type=int, default=1)
    parser.add_argument("--tc", default="60+0.6", help="BASE+INC in seconds")
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args(argv)
    base_s, inc_s = (float(x) for x in args.tc.split("+"))

    games = forfeits = errors = 0
    for n in range(args.games):
        engines = []
        try:
            for _ in range(2):
                engine = chess.engine.SimpleEngine.popen_uci(args.engine)
                engine.configure({"Threads": args.threads})
                engines.append(engine)
            # Alternate colours: odd games swap which engine plays white.
            order = engines if n % 2 == 0 else engines[::-1]
            if play_game(order, base_s, inc_s):
                forfeits += 1
        except Exception as exc:  # engine crash, illegal move, protocol error
            errors += 1
            print(f"error: {exc!r}", file=sys.stderr)
        finally:
            for engine in engines:
                try:
                    engine.quit()
                except Exception:
                    pass
        games += 1
    print(f"games {games}, forfeits {forfeits}, errors {errors}")
    return 1 if forfeits or errors else 0


if __name__ == "__main__":
    sys.exit(main())
