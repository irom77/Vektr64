"""Build a polyglot opening book from Lichess broadcast PGNs."""

import io
import os
import struct
import tempfile
from pathlib import Path
from typing import TextIO

import chess
import chess.pgn
import chess.polyglot
import zstandard

Counts = dict[tuple[int, int], list[int]]  # (key, move16) -> [score, games]

_PROMO = {chess.KNIGHT: 1, chess.BISHOP: 2, chess.ROOK: 3, chess.QUEEN: 4}
_SCORE = {"1-0": (2, 0), "0-1": (0, 2), "1/2-1/2": (1, 1)}  # (white, black) points
MAX_WEIGHT = 65535


def encode_move(board: chess.Board, move: chess.Move) -> int:
    """Polyglot move: to | from << 6 | promo << 12, castling as king-to-rook."""
    to = move.to_square
    if board.is_castling(move):
        rank = chess.square_rank(move.from_square)
        kingside = chess.square_file(to) > chess.square_file(move.from_square)
        to = chess.square(7 if kingside else 0, rank)
    return to | move.from_square << 6 | _PROMO.get(move.promotion, 0) << 12


class _Collector(chess.pgn.BaseVisitor):
    """Records the first `plies` (key, move) pairs of a game worth keeping."""

    def __init__(self, min_elo: int, plies: int):
        self.min_elo, self.plies = min_elo, plies
        self.headers: dict[str, str] = {}
        self.moves: list[tuple[int, int]] = []
        self.ok = True

    def begin_game(self):
        self.headers, self.moves, self.ok = {}, [], True

    def visit_header(self, tagname, tagvalue):
        self.headers[tagname] = tagvalue

    def end_headers(self):
        h = self.headers
        try:
            elos = int(h["WhiteElo"]), int(h["BlackElo"])
        except (KeyError, ValueError):
            elos = None
        if (
            elos is None
            or min(elos) < self.min_elo
            or h.get("Result") not in _SCORE
            or "FEN" in h
            or "SetUp" in h
            or h.get("Variant", "Standard") != "Standard"
        ):
            self.ok = False
            return chess.pgn.SKIP
        return None

    def begin_variation(self):
        return chess.pgn.SKIP

    def parse_san(self, board, san):
        """Past the ply limit a move is not parsed, so a bad one cannot discard the game."""
        if len(self.moves) >= self.plies:
            return chess.Move.null()
        return board.parse_san(san)

    def visit_move(self, board, move):
        if len(self.moves) < self.plies:
            self.moves.append((chess.polyglot.zobrist_hash(board), encode_move(board, move)))

    def handle_error(self, error):
        self.ok = False

    def result(self):
        return self


def tally(pgn: TextIO, counts: Counts, *, min_elo: int, plies: int) -> int:
    """Add the first `plies` moves of every kept game into counts; return games kept."""
    kept = 0
    visitor = _Collector(min_elo, plies)
    while chess.pgn.read_game(pgn, Visitor=lambda: visitor) is not None:
        if not visitor.ok or not visitor.moves:
            continue
        white, black = _SCORE[visitor.headers["Result"]]
        kept += 1
        for i, move in enumerate(visitor.moves):
            slot = counts.setdefault(move, [0, 0])
            slot[0] += black if i % 2 else white
            slot[1] += 1
    return kept


def entries(counts: Counts, min_games: int) -> list[tuple[int, int, int]]:
    """(key, move, weight) for moves with enough games, sorted by key then move."""
    kept = {k: v for k, v in counts.items() if v[1] >= min_games}
    top = max((v[0] for v in kept.values()), default=0)
    rows = []
    for (key, move), (score, _) in kept.items():
        weight = score
        if top > MAX_WEIGHT:
            weight = round(score * MAX_WEIGHT / top)
            if score > 0:
                weight = max(weight, 1)
        rows.append((key, move, weight))
    return sorted(rows)


def write_book(path: Path, rows: list[tuple[int, int, int]]) -> None:
    """Write 16-byte big-endian polyglot entries atomically."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with os.fdopen(fd, "wb") as f:
            for key, move, weight in rows:
                f.write(struct.pack(">QHHI", key, move, weight, 0))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def open_month(path: Path) -> TextIO:
    """A text stream over a .pgn.zst file."""
    reader = zstandard.ZstdDecompressor().stream_reader(open(path, "rb"), closefd=True, read_across_frames=True)
    return io.TextIOWrapper(reader, encoding="utf-8", errors="replace")
