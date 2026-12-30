import json
from dataclasses import replace

import numpy as np
import pytest
import torch

from vektr_trainer import a16b, train
from vektr_trainer.a16b_data import RECORD
from vektr_trainer.endpoints import digest
from vektr_trainer.model import Net


def test_matrix():
    screen = list(a16b.arms("screen"))
    assert [c.lr for _, _, c in screen] == [.001, .0001, .00003, .00001, .00003]
    assert [name for name, subset, _ in screen if subset] == ["B5"]
    confirm = {name: cfg for name, _, cfg in a16b.arms("confirm", "B3")}
    assert all(cfg.lr == .00003 for cfg in confirm.values())
    assert confirm["B7"].restore_adam
    assert replace(confirm["B9-control"], endpoint_share=.01) == confirm["B9-targeted"]
    with pytest.raises(ValueError):
        list(a16b.arms("confirm", "B5"))


def test_compact_data_reader_validates_before_use(tmp_path):
    path = tmp_path / "train"
    a = np.zeros(5, dtype=RECORD)
    a["score"] = [-123, 0, 56, 0, 0]
    a["result"] = 255
    a.tofile(path)
    info = dict(rows=5, sha256=digest(path))
    cols = a16b.read_data(tmp_path, "train", info, "cpu")
    assert cols[2].tolist() == a["score"].tolist() and cols[3].tolist() == [255]*5
    path.write_bytes(b"bad")
    with pytest.raises(ValueError, match="invalid prepared"):
        a16b.read_data(tmp_path, "train", info, "cpu")


def test_endpoint_sign_and_tails():
    values = a16b.endpoint_metrics(np.array([180, 180]), np.array([10, -10]),
                                   np.array([1, -1]), np.array(["sound", "suspicious"]))
    assert values["all"] == dict(rows=2, mae=170, bias=0, optimistic=1, pessimistic=1)


def test_monitor_and_restore_adam_keep_new_schedule(tmp_path):
    torch.manual_seed(8)
    net = Net(32)
    opt = torch.optim.Adam(net.parameters())
    data = (torch.randint(0, 760, (12, 32)), torch.arange(12) % 2,
            torch.arange(12)*10, torch.arange(12) % 3)
    train._loss(net, *data, .75).backward()
    opt.step()
    init = tmp_path / "initial.pt"
    train._save_checkpoint(init, net, opt, 100, 12., 0., "old")
    rows = [dict(line=[], ref=50, group=g) for g in ("sound", "suspicious") for _ in range(6)]
    for restore in (True, False):
        cfg = train.Config(steps=3, batch=4, lr=.00003, lr_end=.00001, hidden=32, restore_adam=restore)
        out = tmp_path / str(restore)
        monitor = a16b.Monitor(out, dict(independent=data, selfplay=data), data, rows, cfg)
        monitor.interval = 2
        info = train._fit(cfg, out, "cpu", data, torch.arange(12), data, data, data, init,
                          "new", {}, 0, monitor=monitor)
        assert info["steps"] == 3
        assert sorted(p.stem for p in out.glob("validation-*")) == [
            "validation-0000", "validation-0002", "validation-0003"]
        obs = json.loads((out / "validation-0003.json").read_text())
        assert obs["lr"] == pytest.approx(.000015)
        assert "suspicious_bias_cp" in obs["drift"]
        state = torch.load(out / "checkpoint.pt", weights_only=True)
        assert int(state["optimiser"]["state"][0]["step"]) == (4 if restore else 3)


def test_reserved_rows_do_not_shift_original_holdout(monkeypatch):
    from vektr_trainer import a16b_data
    rows = np.zeros(500_000, dtype=RECORD)
    rows["score"][:5] = np.arange(5)
    keep = np.ones(len(rows), dtype=bool)
    keep[[0, 2]] = False
    monkeypatch.setattr(a16b_data.endpoints, "base_mask", lambda *args: keep)
    training, validation, n = a16b_data.partition(
        {k: rows[k] for k in RECORD.names}, np.array([2, 4]), set(), False)
    assert n == 1 and validation["score"].tolist() == [4]
    assert training["score"][:2].tolist() == [1, 3]
    assert len(training) == 499997


def test_smoke_sample_preserves_requested_order(tmp_path):
    path = tmp_path / "train"
    a = np.zeros(10, dtype=RECORD)
    a["score"] = np.arange(10)
    a.tofile(path)
    info = dict(rows=10, sha256=digest(path))
    cols = a16b.read_data(tmp_path, "train", info, "cpu", np.array([5, 0, 2]))
    assert cols[2].tolist() == [5, 0, 2]


def test_probe_cannot_fall_back_to_cpu_or_reuse_a_checkpoint(monkeypatch, tmp_path):
    monkeypatch.setattr(train, "pick_device", lambda: "cpu")
    with pytest.raises(RuntimeError, match="CUDA"):
        a16b.run(tmp_path, tmp_path, tmp_path / "new", "screen", probe="gpu")
    with pytest.raises(ValueError, match="fresh"):
        a16b.run(tmp_path, tmp_path, tmp_path, "screen", probe="smoke")
