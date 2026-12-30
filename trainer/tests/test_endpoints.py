import json
from dataclasses import replace

import numpy as np
import pytest
import torch

from vektr_trainer import endpoints, sampling, train, vknn
from vektr_trainer.model import Net, quantise
from vektr_trainer.prep import NO_RESULT, write_shard


def fen(rank, side="w"):
    return f"4k3/8/8/8/8/8/{rank}/4K3 {side} - - 0 1"


@pytest.fixture
def corpus(tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    manifest = {}
    for i, name in enumerate(endpoints.SPLITS):
        path = root / f"{name}.jsonl"
        board = fen(["1P6", "2P5", "3P4"][i])
        row = dict(game=name, fen=board, end=board, line=[], ref=20, target_stm=20)
        rows = [row]
        if name == "train":
            rows.append(dict(game="capture", fen=fen("4P3"), end=fen("5P2", "b"), line=["a1a2"],
                             ref=12, verification={"score": 45}, target_stm=-45))
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        manifest[name] = dict(rows=len(rows), sha256=endpoints.digest(path))
    (root / "manifest.json").write_text(json.dumps({"splits": manifest}))
    return root


@pytest.fixture
def converted(tmp_path, corpus):
    out = tmp_path / "endpoints"
    endpoints.convert(corpus, out)
    return out


def test_conversion_preserves_endpoint_features_perspective_and_splits(converted):
    (converted / "test/positions.npz").unlink()  # no test labels needed
    data, val, reserved = endpoints.load(converted)
    assert data["score"].tolist() == [20, -45]
    assert data["stm"].tolist() == [0, 1]
    assert data["features"][1].tolist() == endpoints.board(fen("5P2", "b"))[0]
    assert np.all(data["result"] == NO_RESULT)
    assert len(val["score"]) == 1 and len(reserved) == 5
    assert not endpoints.base_mask(val, reserved).any()
    (converted / "train/positions.npz").write_bytes(b"damaged")
    with pytest.raises(ValueError, match="checksum"):
        endpoints.load(converted)


@pytest.mark.parametrize("error", ["checksum", "duplicate", "label"])
def test_bad_input_never_publishes_partial_shards(tmp_path, corpus, error):
    path = corpus / "test.jsonl"
    row = json.loads(path.read_text())
    if error == "duplicate":
        row["game"] = "train"
    else:
        row["target_stm"] = -20
    path.write_text(json.dumps(row))
    if error != "checksum":
        manifest = corpus / "manifest.json"
        spec = json.loads(manifest.read_text())
        spec["splits"]["test"]["sha256"] = endpoints.digest(path)
        manifest.write_text(json.dumps(spec))
    with pytest.raises(ValueError, match=error):
        endpoints.convert(corpus, tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("share", [0, .01, .05, .10, 1])
def test_actual_source_counts_and_resume_across_epochs(share):
    cfg = train.Config(steps=100, batch=13, endpoint_share=share)
    base = (torch.arange(12),)
    extra = (torch.arange(5) + 100,)
    indices = torch.arange(11)  # row 11 is held out

    def samples(start):
        return torch.stack([x for x, in sampling.batches(base, indices, extra, cfg, start)])

    rows = samples(0)
    assert rows.shape == (100, 13)
    assert torch.equal(rows[37:], samples(37))
    assert not (rows == 11).any()
    assert (rows >= 100).sum() == round(1300 * share)
    for stream, size in [(rows[rows < 100], 11), (rows[rows >= 100], 5)]:
        for epoch in stream.split(size):
            assert len(epoch.unique()) == len(epoch)


def test_warm_start_vknn_round_trip(tmp_path):
    path = tmp_path / "initial.vknn"
    vknn.write(path, vknn.random_net(1, 32))
    net = Net(32)
    train._initialise(net, path)
    vknn.write(tmp_path / "copy", quantise(net))
    assert path.read_bytes() == (tmp_path / "copy").read_bytes()


def test_control_candidate_and_interruption(tmp_path, converted, monkeypatch):
    base = tmp_path / "base"
    boards = [endpoints.board(fen(rank))[0][::-1] for rank in ("3P4", "2P5", "4P3", "6P1", "7P")]
    write_shard(base / "base.npz", np.array(boards), np.zeros(5), np.arange(5), np.ones(5))
    cfg = train.Config(steps=8, batch=10, hidden=32, checkpoint_s=0)
    init = tmp_path / "start.pt"
    torch.save({"model": Net(32).state_dict(), "steps": 123}, init)
    kwargs = dict(device="cpu", endpoint_dir=converted, init=init)
    control = train.train(base, tmp_path / "control", cfg, **kwargs)
    assert control["base_excluded"] == 3 and control["positions"] == 2
    assert control["endpoint_samples"] == 0 and control["base_samples"] == 80
    assert control["endpoint_val_loss"] is not None and control["val_loss"] is not None
    candidate = replace(cfg, endpoint_share=.1)
    expected = train.train(base, tmp_path / "full", candidate, **kwargs)
    assert expected["endpoint_samples"] == 8 and expected["base_samples"] == 72
    out = tmp_path / "resume"
    save = train._save_checkpoint

    def interrupt(*args):
        save(*args)
        if args[3] == 3:
            raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(train, "_save_checkpoint", interrupt)
        with pytest.raises(InterruptedError):
            train.train(base, out, candidate, **kwargs)
    with pytest.raises(ValueError, match="checkpoint"):
        train.train(base, out, cfg, **kwargs)
    resumed = train.train(base, out, candidate, **kwargs)
    assert resumed["net"] == expected["net"]
    assert resumed["endpoint_val_loss"] == expected["endpoint_val_loss"]
    assert resumed["steps"] == 8
    with pytest.raises(ValueError, match="base shards"):
        train.train(converted / "test", out, cfg)


@pytest.mark.parametrize("cfg", [train.Config(steps=1, endpoint_share=-1),
                                 train.Config(steps=1, endpoint_share=1.5),
                                 train.Config(steps=1, endpoint_share=.01),
                                 train.Config(minutes=1, steps=1), train.Config(steps=0)])
def test_invalid_config_fails_before_loading(tmp_path, cfg):
    with pytest.raises(ValueError, match="share|steps"):
        train.train(tmp_path, tmp_path, cfg)
