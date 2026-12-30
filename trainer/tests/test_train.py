import itertools
import math

import numpy as np
import pytest
import torch

from vektr_trainer import vknn
from vektr_trainer.features import EMPTY, fen_features
from vektr_trainer.prep import NO_RESULT, read_shard, write_shard
from vektr_trainer.records import write_records
from vektr_trainer import train as train_module
from vektr_trainer.train import Config, split, train

VALUES = {"p": 100, "n": 300, "b": 300, "r": 500, "q": 900}


def material(fen):
    fields = fen.split()
    total = sum(VALUES.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in fields[0])
    return -total if fields[1] == "b" else total


def make_shards(directory, n=8192):
    fens = vknn.check_fens()
    features = np.full((n, 32), EMPTY, dtype=np.uint16)
    stm = np.zeros(n, dtype=np.uint8)
    score = np.zeros(n, dtype=np.int16)
    for i, fen in zip(range(n), itertools.cycle(fens)):
        idx, side = fen_features(fen)
        features[i, : len(idx)] = idx
        stm[i] = side
        score[i] = material(fen)
    write_shard(directory / "shard.npz", features, stm, score, np.full(n, NO_RESULT, dtype=np.uint8))
    return directory


def fake_clock():
    counter = itertools.count()
    return lambda: float(next(counter))


@pytest.fixture(scope="module")
def shards(tmp_path_factory):
    return make_shards(tmp_path_factory.mktemp("shards"))


def cfg(minutes, **kw):
    return Config(minutes=minutes, batch=512, **kw)


def test_training_lowers_the_validation_loss(shards, tmp_path):
    first = train(shards, tmp_path / "a", cfg(0.2, checkpoint_s=5), device="cpu", clock=fake_clock())
    longer = train(shards, tmp_path / "b", cfg(2.0, checkpoint_s=5), device="cpu", clock=fake_clock())
    assert longer["val_loss"] < first["val_loss"]


def test_outputs_are_a_valid_network_with_a_matching_check_file(shards, tmp_path):
    info = train(shards, tmp_path, cfg(0.1), device="cpu", clock=fake_clock())
    net = vknn.read(tmp_path / "net.vknn")
    assert info["net"] == vknn.net_hash(tmp_path / "net.vknn")
    assert all(vknn.evaluate(net, fen) == cp for fen, cp in vknn.read_check(tmp_path / "net.check"))
    assert set(info) >= {"net", "positions", "steps", "epochs", "elapsed_s", "train_loss", "val_loss", "device", "config"}


def test_a_second_run_resumes_from_the_checkpoint(shards, tmp_path):
    a = train(shards, tmp_path, cfg(0.5), device="cpu", clock=fake_clock())
    b = train(shards, tmp_path, cfg(1.0), device="cpu", clock=fake_clock())
    assert b["steps"] > a["steps"] and b["elapsed_s"] >= 60
    trained = (tmp_path / "net.vknn").read_bytes()
    state = torch.load(tmp_path / "checkpoint.pt", weights_only=True)
    expected_lr = 1e-5 + (1e-3 - 1e-5) * 0.5 * (1 + math.cos(math.pi * (state["elapsed"] - 1) / 60))
    assert state["optimiser"]["param_groups"][0]["lr"] == pytest.approx(expected_lr)
    c = train(shards, tmp_path, cfg(1.0), device="cpu", clock=fake_clock())
    assert c["steps"] == b["steps"]
    assert (tmp_path / "net.vknn").read_bytes() == trained  # weights came from the checkpoint


def test_a_damaged_checkpoint_is_an_error_not_a_silent_restart(shards, tmp_path):
    (tmp_path / "checkpoint.pt").write_bytes(b"half")
    with pytest.raises(Exception):
        train(shards, tmp_path, cfg(0.1), device="cpu", clock=fake_clock())


def test_no_temporary_checkpoint_is_left_behind(shards, tmp_path):
    train(shards, tmp_path, cfg(0.1, checkpoint_s=2), device="cpu", clock=fake_clock())
    assert sorted(p.name for p in tmp_path.iterdir()) == ["checkpoint.pt", "net.check", "net.vknn", "run.json"]


def test_no_shards_is_an_error(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError):
        train(tmp_path / "empty", tmp_path / "out", cfg(0.1), device="cpu", clock=fake_clock())


def test_resuming_with_different_data_or_holdout_is_refused(shards, tmp_path):
    train(shards, tmp_path / "out", cfg(0.1), device="cpu", clock=fake_clock())
    other = make_shards(tmp_path / "other", n=4096)
    with pytest.raises(ValueError, match="checkpoint"):
        train(other, tmp_path / "out", cfg(0.2), device="cpu", clock=fake_clock())
    with pytest.raises(ValueError, match="checkpoint"):
        train(shards, tmp_path / "out", cfg(0.2, holdout=0.05), device="cpu", clock=fake_clock())


def test_device_is_cuda_then_mps_then_cpu(monkeypatch):
    from vektr_trainer.train import pick_device

    def set_up(cuda, mps):
        monkeypatch.setattr(torch.cuda, "is_available", lambda: cuda)
        monkeypatch.setattr(torch.backends.mps, "is_available", lambda: mps)

    set_up(True, True)
    assert pick_device() == "cuda"
    set_up(False, True)
    assert pick_device() == "mps"
    set_up(False, False)
    assert pick_device() == "cpu"


def test_training_reads_both_kinds(tmp_path):
    make_shards(tmp_path / "d", n=4096)
    data = read_shard(tmp_path / "d" / "shard.npz")
    result = np.arange(4096, dtype=np.uint8) % 3
    write_records(tmp_path / "d" / "games.vkd.gz", data["features"], data["stm"], data["score"], result)
    info = train(tmp_path / "d", tmp_path / "out", cfg(0.1), device="cpu", clock=fake_clock())
    assert info["positions"] == 8192


def test_held_out_sample_is_spread_and_repeatable():
    train_idx, held = split(10_000, 0.01, 1)
    assert len(held) == 100 and (held >= 9_900).sum() < 50
    again_train, again_held = split(10_000, 0.01, 1)
    assert np.array_equal(held, again_held) and np.array_equal(train_idx, again_train)
    assert np.array_equal(np.sort(np.concatenate([train_idx, held])), np.arange(10_000))


def test_resume_refuses_an_added_record_file(tmp_path):
    make_shards(tmp_path / "d", n=4096)
    train(tmp_path / "d", tmp_path / "out", cfg(0.1), device="cpu", clock=fake_clock())
    data = read_shard(tmp_path / "d" / "shard.npz")
    write_records(tmp_path / "d" / "more.vkd.gz", data["features"], data["stm"], data["score"], data["stm"])
    with pytest.raises(ValueError, match="different data"):
        train(tmp_path / "d", tmp_path / "out", cfg(0.2), device="cpu", clock=fake_clock())


def test_a_corrupt_shard_stops_before_training(tmp_path):
    make_shards(tmp_path / "d", n=4096)
    (tmp_path / "d" / "b.vkd").write_bytes(bytes(100))
    with pytest.raises(ValueError, match="b.vkd"):
        train(tmp_path / "d", tmp_path / "out", cfg(0.1), device="cpu", clock=fake_clock())
    assert not (tmp_path / "out" / "checkpoint.pt").exists()


def test_training_at_another_width_writes_that_width(shards, tmp_path):
    info = train(shards, tmp_path, cfg(0.1, hidden=32), device="cpu", clock=fake_clock())
    net = vknn.read(tmp_path / "net.vknn")
    assert net.hidden == 32 and info["config"]["hidden"] == 32
    assert all(vknn.evaluate(net, fen) == cp for fen, cp in vknn.read_check(tmp_path / "net.check"))


def test_resuming_with_another_width_is_refused(shards, tmp_path):
    train(shards, tmp_path, cfg(0.1, hidden=32), device="cpu", clock=fake_clock())
    with pytest.raises(ValueError, match="has hidden size 32, this run asks for 64"):
        train(shards, tmp_path, cfg(0.2, hidden=64), device="cpu", clock=fake_clock())


def test_the_command_line_takes_the_width(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(train_module, "train", lambda shards, out, config, **kw: seen.append(config) or {})
    train_module.main(["--shards", str(tmp_path), "--out", str(tmp_path / "o"), "--minutes", "1", "--hidden", "256"])
    assert seen[0].hidden == 256
    train_module.main(["--shards", str(tmp_path), "--out", str(tmp_path / "o"), "--minutes", "1"])
    assert seen[1].hidden == 128


def test_a_width_that_is_not_allowed_is_refused_before_training(shards, tmp_path):
    with pytest.raises(ValueError, match="unsupported hidden size 100"):
        train(shards, tmp_path, cfg(0.1, hidden=100), device="cpu", clock=fake_clock())
    assert not tmp_path.exists() or not any(tmp_path.iterdir())


def test_qat_fixed_step_checkpoint_is_isolated(shards, tmp_path):
    config = Config(batch=128, steps=4, hidden=64, qat=True)
    info = train(shards, tmp_path, config, device="cpu")
    assert info["experiment"]["settings"]["qat"]
    assert vknn.read(tmp_path / "net.vknn").qb == 64
    assert train(shards, tmp_path, config, device="cpu")["net"] == info["net"]
    config.qat = False
    assert "qat" not in config.settings()
    with pytest.raises(ValueError, match="different data or settings"):
        train(shards, tmp_path, config, device="cpu")
    with pytest.raises(ValueError, match="fixed-step"):
        train(shards, tmp_path, Config(minutes=1, qat=True), device="cpu")
