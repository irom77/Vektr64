import chess.pgn
import chess.polyglot
from live import trace
from report import estimate
from vektr_ops import book


def test_black_exit(tmp_path):
    game = chess.pgn.Game()
    game.add_line([chess.Move.from_uci(m) for m in ["e2e4", "e7e6", "d2d4", "d7d5"]])
    b = chess.Board()
    b.push_san("e4")
    path = tmp_path / "book.bin"
    book.write_book(
        path,
        [(chess.polyglot.zobrist_hash(b), book.encode_move(b, b.parse_san("e6")), 7)],
    )
    with chess.polyglot.open_reader(path) as reader:
        board, hits = trace(game, reader)
    assert hits == [(1, 7, 7)]
    assert board.ply() == 3 and board.turn == chess.BLACK


def test_cluster_repeated_exits():
    assert estimate([(1, 0), (2, 1)] * 4) == (0.5, 0.5)
