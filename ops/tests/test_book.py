import datetime
import io
import struct

import chess
import chess.polyglot
import pytest
import zstandard

from vektr_ops.book import (
    book_path,
    download_months,
    encode_move,
    entries,
    month_names,
    open_month,
    tally,
    write_book,
)


def game(result="1-0", white="2500", black="2500", moves="1. e4 e5 2. Nf3", extra=""):
    return (
        f'[Event "t"]\n[Result "{result}"]\n[WhiteElo "{white}"]\n[BlackElo "{black}"]\n'
        f"{extra}\n{moves} {result}\n\n"
    )


FIXTURE = "".join(
    [
        game("1-0"),
        game("1/2-1/2"),
        game("1-0", white="?"),
        game("*"),
        game("1-0", extra='[SetUp "1"]\n[FEN "8/8/8/8/8/8/4k3/4K2R w K - 0 1"]\n', moves="1. Rh2+"),
        game("1-0", white="2300"),
        game("1-0", moves="1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. O-O"),
        game("1-0", extra='[Variant "Chess960"]\n'),
    ]
)

START = chess.polyglot.zobrist_hash(chess.Board())


def run(text=FIXTURE, plies=20):
    counts = {}
    n = tally(io.StringIO(text), counts, min_elo=2400, plies=plies)
    return n, counts


def e4():
    return encode_move(chess.Board(), chess.Move.from_uci("e2e4"))


def test_tally_keeps_only_rated_finished_standard_games():
    n, _ = run()
    assert n == 3


def test_score_counts_wins_and_draws_for_the_mover():
    _, counts = run()
    # white: win, draw, win
    assert counts[(START, e4())] == [2 + 1 + 2, 3]
    b = chess.Board()
    b.push_san("e4")
    e5 = encode_move(b, chess.Move.from_uci("e7e5"))
    # black: loss, draw, loss
    assert counts[(chess.polyglot.zobrist_hash(b), e5)] == [0 + 1 + 0, 3]


def test_plies_limit():
    _, counts = run(plies=1)
    assert list(counts) == [(START, e4())]


def test_min_games_drops_rare_moves():
    _, counts = run()
    # Bc4 and later were played once; e4, e5, Nf3 three times.
    assert len(entries(counts, 1)) > len(entries(counts, 3)) == 3
    assert entries(counts, 4) == []


def test_weights_scaled_to_16_bits():
    rows = entries({(1, 1): [200000, 5], (1, 2): [3, 5], (2, 1): [100000, 5]}, 1)
    w = {(k, m): x for k, m, x in rows}
    assert w[(1, 1)] == 65535
    assert w[(1, 2)] >= 1
    assert w[(2, 1)] == round(100000 * 65535 / 200000)
    assert rows == sorted(rows)


def test_small_weights_unscaled():
    assert entries({(1, 1): [10, 5]}, 1) == [(1, 1, 10)]


def test_written_book_reads_back(tmp_path):
    _, counts = run()
    promo_board = chess.Board("8/P6k/8/8/8/8/8/K7 w - - 0 1")
    pm = chess.Move.from_uci("a7a8q")
    rows = entries(counts, 1)
    rows = sorted(rows + [(chess.polyglot.zobrist_hash(promo_board), encode_move(promo_board, pm), 7)])
    path = tmp_path / "sub" / "book.bin"
    write_book(path, rows)
    assert path.stat().st_size == 16 * len(rows)
    assert list(path.parent.iterdir()) == [path]
    with chess.polyglot.open_reader(path) as r:
        top = r.find(chess.Board())
        assert top.move.uci() == "e2e4" and top.weight == 5
        b = chess.Board()
        for san in ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"]:
            b.push_san(san)
        assert b.is_castling(r.find(b).move)
        assert r.find(promo_board).move == pm
        assert r.find(promo_board).move.promotion == chess.QUEEN
    assert struct.unpack(">QHHI", path.read_bytes()[:16])[3] == 0


def test_open_month_reads_zstd(tmp_path):
    path = tmp_path / "m.pgn.zst"
    path.write_bytes(zstandard.ZstdCompressor().compress(FIXTURE.encode()))
    counts = {}
    assert tally(open_month(path), counts, min_elo=2400, plies=20) == 3
    assert counts == run()[1]


def test_open_month_reads_across_frames(tmp_path):
    path = tmp_path / "m.pgn.zst"
    c = zstandard.ZstdCompressor()
    path.write_bytes(c.compress(FIXTURE.encode()) + c.compress(FIXTURE.encode()))
    counts = {}
    assert tally(open_month(path), counts, min_elo=2400, plies=20) == 6
    assert counts[(START, e4())] == [10, 6]


def test_illegal_move_after_the_ply_limit_keeps_the_game():
    text = game("1-0", moves="1. e4 e5 2. Qh8 Nf6")
    n, counts = run(text, plies=2)
    assert n == 1 and len(counts) == 2


def test_illegal_move_within_the_ply_limit_skips_the_game():
    text = game("1-0", moves="1. e4 e5 2. Qh8 Nf6")
    n, counts = run(text, plies=3)
    assert n == 0 and counts == {}


def test_month_names():
    assert month_names(datetime.date(2026, 12, 11), 2) == ["2026-11", "2026-10"]
    assert month_names(datetime.date(2027, 1, 5), 2) == ["2026-12", "2026-11"]


def test_book_path(tmp_path):
    assert book_path(tmp_path) == tmp_path / "book" / "vektr.bin"


def test_download_skips_present_and_survives_failures(tmp_path, capsys):
    (tmp_path / "lichess_db_broadcast_2026-11.pgn.zst").write_bytes(b"old")
    urls = []

    def fake(url, dest):
        urls.append(url)
        if "2026-10" in url:
            raise OSError("HTTP Error 404")
        dest.write_bytes(b"new")

    got = download_months(["2026-11", "2026-10", "2026-09"], tmp_path, fake)
    assert got == [tmp_path / "lichess_db_broadcast_2026-11.pgn.zst", tmp_path / "lichess_db_broadcast_2026-09.pgn.zst"]
    assert urls == [
        "https://database.lichess.org/broadcast/lichess_db_broadcast_2026-10.pgn.zst",
        "https://database.lichess.org/broadcast/lichess_db_broadcast_2026-09.pgn.zst",
    ]
    assert "warning: 2026-10 not downloaded: HTTP Error 404" in capsys.readouterr().out


def test_fetch_failure_mid_read_leaves_no_files(monkeypatch, tmp_path):
    from vektr_ops import book

    class Broken:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, n):
            if getattr(self, "sent", False):
                raise OSError("connection reset")
            self.sent = True
            return b"partial"

    seen = {}

    def fake_urlopen(request, timeout):
        seen["agent"], seen["timeout"] = request.get_header("User-agent"), timeout
        return Broken()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    dest = tmp_path / "m.pgn.zst"
    with pytest.raises(OSError):
        book.fetch("https://example.invalid/m", dest)
    assert list(tmp_path.iterdir()) == []
    assert seen == {"agent": "vektr-ops", "timeout": 60}


def test_fetch_http_error_leaves_no_files(monkeypatch, tmp_path):
    import urllib.error

    from vektr_ops import book

    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    with pytest.raises(OSError):
        book.fetch("https://example.invalid/m", tmp_path / "m.pgn.zst")
    assert list(tmp_path.iterdir()) == []


def test_fetch_truncated_download_is_an_error(monkeypatch, tmp_path):
    from vektr_ops import book

    class Short:
        headers = {"Content-Length": "100"}

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, n):
            if getattr(self, "sent", False):
                return b""
            self.sent = True
            return b"x" * 40

    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout: Short())
    with pytest.raises(OSError, match="40 of 100"):
        book.fetch("https://example.invalid/m", tmp_path / "m.pgn.zst")
    assert list(tmp_path.iterdir()) == []


def test_fetch_complete_download_is_kept(monkeypatch, tmp_path):
    from vektr_ops import book

    class Whole:
        headers = {"Content-Length": "5"}

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, n):
            if getattr(self, "sent", False):
                return b""
            self.sent = True
            return b"12345"

    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout: Whole())
    dest = tmp_path / "m.pgn.zst"
    book.fetch("https://example.invalid/m", dest)
    assert dest.read_bytes() == b"12345"


def test_download_skips_a_month_with_a_broken_chunked_response(tmp_path, capsys):
    import http.client

    def fake(url, dest):
        raise http.client.IncompleteRead(b"abc")

    assert download_months(["2026-11"], tmp_path, fake) == []
    assert "warning: 2026-11 not downloaded" in capsys.readouterr().out
