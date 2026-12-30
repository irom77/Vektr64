import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from vektr_ops import collection as study
from vektr_ops.cli import app


def test_inventory_reserves_pilot_and_identical_batches(tmp_path):
    for name, content in [("a", "x"), ("b", "x"), ("c", "y")]:
        path = tmp_path / name / "games.pgn"
        path.parent.mkdir()
        path.write_text(f'[Event "{content}"]\n')
    result = CliRunner().invoke(app, ["collection", "--inventory", str(tmp_path)])
    assert result.exit_code == 0
    assert "available: 2 batches, 2 game headers" in result.output
    assert "duplicate: 1 batches" in result.output
    assert CliRunner().invoke(app, ["collection", "--build", str(tmp_path)]).exit_code == 1


def test_changed_inputs_block_resume(tmp_path):
    pgn = tmp_path / "a" / "games.pgn"
    pgn.parent.mkdir()
    pgn.write_text("")
    args = (tmp_path, pgn, pgn, tmp_path / "work", 1)
    study.extract(*args)
    pgn.write_text("changed")
    with pytest.raises(ValueError, match="Inputs changed"):
        study.extract(*args)


@pytest.mark.parametrize("screen,quiet,game,nodes", [
    (0, 0, "ff", 0), (101, 0, "ff", 1000000), (0, -301, "ff", 1000000),
    (0, 601, "ff", 5000000), (0, 0, "01", 1000000), (0, 0, "00", 5000000),
])
def test_checks(screen, quiet, game, nodes):
    assert study.checks(dict(screen=screen, quiet=quiet, game=game, ref=0)) == nodes


def test_endpoint_perspective_and_rejections():
    row = json.loads(study.ep.SAMPLE.read_text().splitlines()[0])
    row.update(ref=40, quiet=400, screen=45)
    row["verification"] = dict(nodes=1000000, score=48, reply=row["reply"])
    assert study.target(row) == (-1) ** len(row["line"]) * 48
    for value in (None, -80):
        row["verification"]["score"] = value
        assert study.target(row) is None


def test_exclusions_cover_all_pilots():
    games, boards = study.exclusions()
    assert len(games) == 1000
    assert study.ep.excluded() <= boards
    for line in study.ep.SAMPLE.read_text().splitlines():
        row = json.loads(line)
        assert row["game"] in games and study.ep.keys(row) <= boards


def test_resume_and_conflicts(monkeypatch, tmp_path):
    sample = study.ep.SAMPLE
    rows = [json.loads(line) for line in sample.read_text().splitlines()[:5]]
    engine = SimpleNamespace(id={"name": "Stockfish 19"}, configure=lambda options: None)
    monkeypatch.setattr(study.chess.engine.SimpleEngine, "popen_uci", lambda *a, **kw: nullcontext(engine))
    monkeypatch.setattr(study, "exclusions", lambda: (set(), set()))
    monkeypatch.setattr(study, "TARGETS", {"sound": 2})
    monkeypatch.setattr(study, "options", lambda *args: [
        rows[0], rows[1], dict(rows[2], game=rows[1]["game"]),
        dict(rows[3], fen=rows[1]["end"]), rows[4]])
    calls = []

    def evaluate(engine, row):
        calls.append(row["game"])
        if row == rows[4] and calls.count(row["game"]) == 1:
            raise RuntimeError("interrupted")
        return "standard_reject" if row == rows[0] else row

    monkeypatch.setattr(study, "evaluate", evaluate)
    with pytest.raises(RuntimeError):
        study.select(tmp_path, {}, sample, 1)
    result = study.select(tmp_path, {}, sample, 2)
    assert result[0] == [rows[1], rows[4]]
    assert calls.count(rows[0]["game"]) == 1
    assert study.select(tmp_path, {}, sample, 1) == result


def test_saved_collection():
    manifest = json.loads((study.DIRECTORY / "manifest.json").read_text())
    sample = study.DIRECTORY / study.SAMPLE
    assert study.ep.digest(sample) == manifest["sample_sha256"]
    rows = [json.loads(line) for line in sample.read_text().splitlines()]
    assert study.Counter(r["group"] for r in rows) == study.TARGETS
    assert len({tuple(r["end"].split()[:2]) for r in rows}) == 10000
    games, boards = study.exclusions()
    for row in rows:
        assert row["game"] not in games
        assert not study.ep.keys(row) & boards
        assert manifest["archive"][row["source"]]["status"] == "available"
        assert study.target(row) == row["target_stm"] is not None
        games.add(row["game"])
        boards.update(study.ep.keys(row))
    assert not any("0/0" in line for line in study.ep.summary(rows))
