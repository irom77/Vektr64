import json
from collections import Counter, defaultdict
from concurrent.futures import Future

import pytest
from typer.testing import CliRunner

from vektr_ops import corpus
from vektr_ops.cli import app


def test_split_sizes_and_balance():
    assert [corpus.split(f"{n:08x}" + "f"*12) for n in [0, 5, 6, 11, 12, 99]] == [
        "validation", "validation", "test", "test", "train", "train"]
    sizes = Counter()
    for group in corpus.ORDER:
        counts = corpus.quotas(group)
        for (name, side, phase), n in counts.items():
            assert n == counts[name, "b" if side == "w" else "w", phase]
            assert n > 0
            sizes[name] += n
        assert sum(n for key, n in counts.items() if key[0] == "train") == corpus.base.TARGETS[group]*10
    assert sizes == {"train": 100000, "validation": 5000, "test": 5000}


def example(n, **kwargs):
    row = dict(game=f"{n+20:020x}"[::-1], end=f"board{n} w - - 0 1", fen=f"entry{n} b",
               history="a " * 40, ref=100, material=-100)
    row.update(kwargs)
    return row


def test_selection_and_pairs(monkeypatch):
    monkeypatch.setattr(corpus, "split", lambda game: "train")
    monkeypatch.setattr(corpus, "quotas", lambda group: {("train", "w", 1): 1})
    matches = defaultdict(list)
    games, boards = set(), set()

    def submit(row):
        future = Future()
        future.set_result("standard_reject" if row["game"] == example(0)["game"] else row.copy())
        return future

    def choose(group, candidates):
        return list(corpus.select_group(candidates, group, games, boards, submit, matches))

    (first, stats), = choose("suspicious", [example(0), example(1)])
    assert stats["standard_reject"] == 1
    (second, stats), = choose("material", [
        example(1), example(2, fen="board1 w K - 5 3"), example(3, ref=101),
        example(4, material=-200), example(5, ref=-100)])
    assert stats["unmatched"] == 2
    assert second["game"] == example(5)["game"]
    assert second["matched_game"] == first["game"]
    with pytest.raises(ValueError, match="Short"):
        choose("material", [example(6)])


def test_bad_inputs(tmp_path):
    cli = CliRunner()
    assert cli.invoke(app, ["corpus", "--build", str(tmp_path)]).exit_code == 1
    (tmp_path / "manifest.json").write_text('{"splits":{"validation":{}}}')
    (tmp_path / "validation.jsonl").write_text("bad sample")
    result = cli.invoke(app, ["corpus", str(tmp_path)])
    assert result.exit_code == 1 and "Checksum" in result.output
    with pytest.raises(ValueError, match="already exists"):
        corpus.build(tmp_path, tmp_path, None, None, None, 1)


def test_saved_corpus():
    manifest = json.loads((corpus.DIRECTORY / "manifest.json").read_text())
    chosen = {}
    for name, count in corpus.SIZES.items():
        path = corpus.DIRECTORY / f"{name}.jsonl"
        assert manifest["splits"][name] == dict(rows=count, sha256=corpus.ep.digest(path))
        with path.open() as file:
            rows = chosen[name] = [json.loads(line) for line in file]
        assert len(rows) == count
        for row in rows:
            assert corpus.base.target(row) == row["target_stm"] is not None
            assert manifest["archive"][row["source"]]["status"] == "available"
    corpus.audit_balance(chosen)
