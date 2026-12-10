from pathlib import Path

import pytest
from typer.testing import CliRunner

from vektr_ops import cli, lc0, match
from vektr_ops.cli import app
from vektr_ops.results import BatchResult


def test_explicit_binary_is_used(tmp_path):
    binary = tmp_path / "lc0"
    binary.write_text("")
    assert lc0.find_lc0(binary, which=lambda name: None) == binary


def test_binary_found_on_path(tmp_path):
    assert lc0.find_lc0(None, which=lambda name: "/opt/lc0/lc0") == Path("/opt/lc0/lc0")


def test_missing_binary_says_what_to_do(tmp_path):
    with pytest.raises(lc0.Lc0Missing, match="--lc0"):
        lc0.find_lc0(None, which=lambda name: None)
    with pytest.raises(lc0.Lc0Missing):
        lc0.find_lc0(tmp_path / "nope", which=lambda name: None)


def test_only_net_next_to_binary_is_found(tmp_path):
    (tmp_path / "lc0").write_text("")
    (tmp_path / "notes.txt").write_text("")
    (tmp_path / "t79.pb.gz").write_text("")
    assert lc0.find_net(None, tmp_path / "lc0") == tmp_path / "t79.pb.gz"


def test_no_net_or_several_nets_need_net_option(tmp_path):
    (tmp_path / "lc0").write_text("")
    with pytest.raises(lc0.Lc0Missing, match="--net"):
        lc0.find_net(None, tmp_path / "lc0")
    (tmp_path / "a.pb.gz").write_text("")
    (tmp_path / "b.onnx").write_text("")
    with pytest.raises(lc0.Lc0Missing, match="several"):
        lc0.find_net(None, tmp_path / "lc0")
    assert lc0.find_net(tmp_path / "b.onnx", tmp_path / "lc0") == tmp_path / "b.onnx"


def test_jobs_leave_a_core_and_count_lc0_threads():
    assert lc0.jobs(22, 64_000, False, 1) == 10
    assert lc0.jobs(22, 64_000, False, 2) == 7
    assert lc0.jobs(22, 3_000, False, 1) == 2  # memory-bound
    assert lc0.jobs(2, 64_000, False, 4) == 1
    assert lc0.jobs(22, 64_000, True, 1) == 1  # beside the bot: one game at a time


def test_engines_pass_net_and_threads(tmp_path):
    ours, theirs = lc0.engines(Path("vektr"), Path("lc0"), tmp_path / "n.pb.gz", 3)
    assert ours.options["Threads"] == "1"
    assert theirs.options == {"WeightsFile": str((tmp_path / "n.pb.gz").resolve()), "Threads": "3"}


def test_summary_line():
    result = BatchResult((0, 0, 50, 0, 0), 30, 40, 30, 100, 0)
    line = lc0.summarize(result).line()
    assert line.startswith("Vektr64 vs Lc0: +30 =40 -30  score 50.0%  Elo +0 ±0")


def test_command_plays_and_prints(tmp_path, monkeypatch):
    (tmp_path / "lc0").write_text("")
    (tmp_path / "net.pb.gz").write_text("")
    seen = {}

    def fake_batch(fastchess, a, b, **kwargs):
        seen.update(kwargs, a=a, b=b)
        return BatchResult((0, 5, 10, 5, 0), 10, 20, 10, 40, 0), "pgn"

    monkeypatch.setattr(cli, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(cli, "build_engine", lambda root: None)
    monkeypatch.setattr(cli.gate_mod, "machine", lambda: (8, 64_000))
    monkeypatch.setattr(match, "bot_here", lambda: False)
    monkeypatch.setattr(match, "run_batch", fake_batch)
    monkeypatch.setattr(cli.gate_mod.tools, "ensure", lambda tool, d: Path(d) / tool.member)

    r = CliRunner().invoke(app, ["lc0", "--lc0", str(tmp_path / "lc0"), "--games", "41"])
    assert r.exit_code == 0, r.output
    assert seen["pairs"] == 21 and seen["tc"] == "10+0.1" and seen["jobs"] == 3
    assert seen["b"].name == "Lc0" and seen["b"].cmd == tmp_path / "lc0"
    assert "Vektr64 vs Lc0: +10 =20 -10" in r.output


def test_command_without_lc0_explains(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(lc0.shutil, "which", lambda name: None)
    r = CliRunner().invoke(app, ["lc0"])
    assert r.exit_code == 2 and "lc0 is not on PATH" in r.output
