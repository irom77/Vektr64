import json
from collections import Counter
from types import SimpleNamespace

import chess
import pytest
from typer.testing import CliRunner

from vektr_ops import endpoints as study
from vektr_ops.cli import app


@pytest.fixture(scope="module")
def rows():
    return study.load()


def test_frozen_sample(rows):
    manifest = json.loads((study.DIRECTORY / "manifest.json").read_text())
    assert study.digest(study.SAMPLE) == manifest["sample_sha256"]
    assert manifest["network_sha256"].startswith("88dc106bff3e2904")
    assert manifest["screening"]["games"] == 4000
    assert len(rows) == len({r["game"] for r in rows}) == 1000
    assert Counter(r["group"] for r in rows) == {
        "sound": 150, "suspicious": 300, "defense": 150,
        "checking": 200, "ordinary": 100, "material": 100,
    }
    for row in rows:
        assert row["source"] in manifest["archive"]
        assert isinstance(row["ref"], int) and isinstance(row["screen"], int)
        if row["group"] == "sound":
            b = study.position(row)
            b.pop()
            b.pop()
            assert b.parse_uci(row["best"]) in b.legal_moves


def test_odd_length_line_flips_stockfish_score(monkeypatch, rows):
    for parity in (0, 1):
        row = next(r for r in rows if r["group"] == "checking" and len(r["line"]) % 2 == parity)
        def reference(engine, board, nodes):
            assert board.fen() == row["end"]
            return 75, next(iter(board.legal_moves))

        monkeypatch.setattr(study, "reference", reference)
        result = study.label(None, row)
        assert result["screen"] == result["ref"] == (75 if parity == 0 else -75)


def test_mate_and_nonquiet_defenses_excluded(monkeypatch, rows):
    row = next(r for r in rows if r["group"] == "defense" and
               any(chess.Board(r["end"]).generate_legal_captures()))
    capture = next(chess.Board(row["end"]).generate_legal_captures())
    for score in (None, 40):
        monkeypatch.setattr(study, "reference", lambda *args: (score, capture))
        assert study.label(None, row) is None


def test_audit_rejects_overlap_and_bad_history(rows):
    with pytest.raises(ValueError, match="Overlapping"):
        study.audit([rows[0], rows[0], *rows[2:]])
    with pytest.raises(ValueError, match="History mismatch"):
        study.position(dict(rows[0], history=""))
    with pytest.raises(ValueError, match="Invalid endpoint"):
        study.endpoint(dict(rows[0], end=rows[0]["fen"]))


def test_trace_requires_one_line_per_fen(monkeypatch, tmp_path):
    monkeypatch.setattr(study.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=""))
    with pytest.raises(ValueError):
        list(study.trace(tmp_path, tmp_path, [chess.Board()]))


def test_read_only_report(monkeypatch):
    monkeypatch.setattr(study, "select", lambda *args: pytest.fail("unexpected rebuild"))
    monkeypatch.setattr(study, "check_references", lambda *args: pytest.fail("unexpected engine"))
    result = CliRunner().invoke(app, ["endpoints"])
    assert result.exit_code == 0, result.output
    assert "239644 eligible positions" in result.output
    assert "suspicious" in result.output and "1000" in result.output


def test_build_requires_new_destination(tmp_path):
    result = CliRunner().invoke(app, ["endpoints", str(tmp_path), "--build", str(tmp_path)])
    assert result.exit_code == 1 and "new destination" in result.output
