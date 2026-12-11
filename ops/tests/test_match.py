from pathlib import Path

from vektr_ops.match import Engine, concurrency, fastchess_args, scaled_tc


def test_concurrency_rules():
    assert concurrency(4, 2000, bot_here=True) == 2
    assert concurrency(2, 8000, bot_here=True) == 0
    assert concurrency(11, 15000, bot_here=False) == 10
    assert concurrency(11, 600, bot_here=False) == 2
    assert concurrency(4, 300, bot_here=True) == 1
    assert concurrency(1, 100, bot_here=False) == 1


def test_time_control_is_scaled_to_box_speed():
    assert scaled_tc(2_850_000, 2_850_000) == "8.00+0.080"
    assert scaled_tc(2_850_000, 5_000_000) == "4.56+0.046"


def test_fastchess_arguments():
    a = Engine("candidate", Path("/b/new/vektr"), {"Hash": "16", "Move Overhead": "10"})
    b = Engine("champion", Path("/b/old/vektr"), {"Hash": "16", "Move Overhead": "10"})
    args = fastchess_args(
        Path("/t/fastchess"),
        a,
        b,
        tc="8.00+0.080",
        book=Path("/t/8moves_v3.pgn"),
        pairs=50,
        jobs=2,
        seed=7,
        pgn_out=Path("/w/out.pgn"),
    )
    joined = " ".join(args)
    assert args[0] == "/t/fastchess"
    assert "cmd=/b/new/vektr name=candidate option.Hash=16" in joined
    assert "option.Move Overhead=10" in args  # one argument, space kept
    assert "-rounds 50 -games 2 -repeat" in joined
    assert "-concurrency 2" in joined and "-srand 7" in joined
    assert "file=/t/8moves_v3.pgn format=pgn order=random" in joined
    assert "tc=8.00+0.080" in joined and "-recover" in args
    assert "file=/w/out.pgn" in joined


def systemctl(monkeypatch, answers):
    class Done:
        def __init__(self, out):
            self.stdout = out

    monkeypatch.setattr(
        "vektr_ops.match.subprocess.run", lambda args, **k: Done(answers[args[1]] + "\n")
    )


def test_bot_counts_as_here_while_its_service_restarts(monkeypatch):
    from vektr_ops.match import bot_here

    systemctl(monkeypatch, {"is-active": "activating", "is-enabled": "enabled"})
    assert bot_here() is True
    systemctl(monkeypatch, {"is-active": "inactive", "is-enabled": "enabled"})
    assert bot_here() is True
    systemctl(monkeypatch, {"is-active": "active", "is-enabled": "disabled"})
    assert bot_here() is True
    systemctl(monkeypatch, {"is-active": "inactive", "is-enabled": "disabled"})
    assert bot_here() is False


def test_concurrency_leaves_the_bot_its_threads():
    assert concurrency(4, 8000, True, 1) == 2
    assert concurrency(4, 8000, True, 3) == 1
    assert concurrency(8, 8000, True, 3) == 2
    assert concurrency(22, 64000, False, 3) == 21


def test_concurrency_pauses_when_bot_takes_all_cores():
    assert concurrency(4, 8000, True, 4) == 0
    assert concurrency(4, 100, True, 4) == 0
    assert concurrency(3, 8000, True, 1) == 0


def fake_fastchess(monkeypatch, pgn):
    """Stand in for fastchess: record its command line and write `pgn` where it was asked to."""
    from vektr_ops import match

    seen = {}

    class Done:
        def __init__(self, args, **kwargs):
            seen["args"] = args
            out = args[args.index("-pgnout") + 1]
            Path(out[len("file="):]).write_text(pgn)

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(match.subprocess, "Popen", Done)
    return seen


def one_pair(white_first: str, black_first: str) -> str:
    """One opening pair that `white_first` wins as white and draws as black."""
    return (
        f'[Round "1"]\n[White "{white_first}"]\n[Black "{black_first}"]\n[Result "1-0"]\n\n1-0\n\n'
        f'[Round "1"]\n[White "{black_first}"]\n[Black "{white_first}"]\n[Result "1/2-1/2"]\n\n1/2-1/2\n\n'
    )


def test_swapped_batch_lists_the_second_engine_first_but_scores_the_first(tmp_path, monkeypatch):
    from vektr_ops.match import run_batch

    seen = fake_fastchess(monkeypatch, one_pair("candidate", "champion"))
    a = Engine("candidate", Path("/b/new/vektr"))
    b = Engine("champion", Path("/b/old/vektr"))
    common = dict(tc="1+0.01", book=Path("/t/book.pgn"), pairs=1, jobs=1, seed=1,
                  workdir=tmp_path, low_priority=False)

    result, _ = run_batch(Path("/t/fastchess"), a, b, swap=True, **common)
    names = [x for x in seen["args"] if x.startswith("name=")]
    assert names == ["name=champion", "name=candidate"]
    assert (result.wins, result.draws, result.losses) == (1, 1, 0)  # still the candidate's score

    result, _ = run_batch(Path("/t/fastchess"), a, b, **common)
    names = [x for x in seen["args"] if x.startswith("name=")]
    assert names == ["name=candidate", "name=champion"]
    assert (result.wins, result.draws, result.losses) == (1, 1, 0)
