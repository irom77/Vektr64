"""Pool C.6 scores by opening, preserving correlation across colors and seeds."""
from collections import defaultdict
import json
import math
import statistics

import chess.pgn

from play import WORK, digest


def pool(report):
    by_opening = defaultdict(list)
    speeds = {}
    for name, match in report["games"].items():
        path = WORK / name / "games.pgn"
        if digest(path) != match["pgn"]:
            raise ValueError("match file changed")
        times = defaultdict(list)
        with path.open() as file:
            while (game := chess.pgn.read_game(file)) is not None:
                moves = list(game.mainline())
                opening = tuple(node.move.uci() for node in moves[:16])
                score = {"1-0": 1, "1/2-1/2": .5, "0-1": 0}[game.headers["Result"]]
                sides = (game.headers["White"], game.headers["Black"])
                by_opening[opening].append(score if sides[0] == name else 1-score)
                for ply, node in enumerate(moves[16:]):
                    # Fastchess stores elapsed time in seconds, rounded to milliseconds.
                    seconds = node.comment.split()[-1]
                    if seconds.endswith("s") and seconds[0].isdigit():
                        times[sides[ply % 2]].append(float(seconds[:-1]))
        speeds[name] = {k: dict(moves=len(t), mean_ms=statistics.mean(t) * 1000)
                        for k, t in times.items()}
    if len(by_opening) != 200 or any(len(row) != 4 for row in by_opening.values()):
        raise ValueError("expected the same 200 paired openings across both seeds")
    scores = [statistics.mean(row) for row in by_opening.values()]
    avg = statistics.mean(scores)
    margin = 1.96 * statistics.stdev(scores) / len(scores)**.5

    def elo(p):
        return 400 * math.log10(p / (1-p))

    return dict(score=avg, elo=elo(avg), ci95=[elo(avg-margin), elo(avg+margin)], timings=speeds)


if __name__ == "__main__":
    print(json.dumps(pool(json.loads((WORK.parent / "play.json").read_text())), indent=2))
