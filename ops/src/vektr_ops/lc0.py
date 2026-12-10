"""A one-off match against Leela Chess Zero, to see how Vektr64 does against a big-net engine.

Lc0 is a yardstick here, like Stockfish for the anchors: it never plays on Lichess for this
account. Nothing is written to the store; the games stay under `state/lc0/`.
"""

import shutil
from dataclasses import dataclass
from pathlib import Path

from vektr_ops.match import Engine
from vektr_ops.results import BatchResult
from vektr_ops.stats import elo_estimate

NET_SUFFIXES = (".pb.gz", ".pb", ".onnx")
MB_PER_GAME = 1024  # Lc0's evaluation cache is much larger than Vektr64's hash
DEFAULT_TC = "10+0.1"
DEFAULT_GAMES = 100
DEFAULT_THREADS = 1


class Lc0Missing(Exception):
    """No Lc0 binary or network to play with; the message says how to get one."""


def find_lc0(explicit: Path | None, which=None) -> Path:
    """The Lc0 binary: the given path, or `lc0` on PATH."""
    if explicit is not None:
        if not explicit.is_file():
            raise Lc0Missing(f"no Lc0 binary at {explicit}")
        return explicit
    found = (which or shutil.which)("lc0")
    if found is None:
        raise Lc0Missing(
            "lc0 is not on PATH; build it (see docs/runbook.md, 'Playing Lc0') "
            "and pass --lc0 /path/to/lc0"
        )
    return Path(found)


def find_net(explicit: Path | None, lc0: Path) -> Path:
    """The network: the given file, or the only one next to the Lc0 binary."""
    if explicit is not None:
        if not explicit.is_file():
            raise Lc0Missing(f"no network file at {explicit}")
        return explicit
    nets = sorted(
        p for p in lc0.resolve().parent.iterdir() if p.is_file() and p.name.endswith(NET_SUFFIXES)
    )
    if len(nets) == 1:
        return nets[0]
    if not nets:
        raise Lc0Missing(
            f"no network next to {lc0}; download one from lczero.org and pass --net FILE"
        )
    raise Lc0Missing(f"several networks next to {lc0}; choose one with --net FILE")


def jobs(cores: int, available_mb: int, bot_here: bool, lc0_threads: int) -> int:
    """Games at once: each takes a core for Vektr64 plus Lc0's threads; one beside the bot."""
    if bot_here:
        return 1
    per_game = 1 + lc0_threads
    return max(1, min((cores - 1) // per_game, available_mb // MB_PER_GAME))


def engines(vektr: Path, lc0: Path, net: Path, threads: int) -> tuple[Engine, Engine]:
    ours = Engine("Vektr64", vektr, {"Hash": "16", "Threads": "1", "Move Overhead": "10"})
    theirs = Engine("Lc0", lc0, {"WeightsFile": str(net.resolve()), "Threads": str(threads)})
    return ours, theirs


@dataclass
class Summary:
    wins: int
    draws: int
    losses: int
    bad: int
    elo: float
    margin: float

    def line(self) -> str:
        games = self.wins + self.draws + self.losses
        score = (self.wins + 0.5 * self.draws) / games * 100 if games else 0.0
        bad = f"  ({self.bad} ended badly)" if self.bad else ""
        return (
            f"Vektr64 vs Lc0: +{self.wins} ={self.draws} -{self.losses}  "
            f"score {score:.1f}%  Elo {round(self.elo):+d} ±{round(self.margin)}{bad}"
        )


def summarize(result: BatchResult) -> Summary:
    """Vektr64's record and its Elo difference to Lc0, from whole opening pairs."""
    elo, margin = elo_estimate(result.penta)
    return Summary(result.wins, result.draws, result.losses, result.bad, elo, margin)
