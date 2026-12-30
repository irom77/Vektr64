"""Frozen champion split and validation-only drift measurements for A1.6B."""

import argparse
import time
import json
from pathlib import Path

import numpy as np
import torch

from . import endpoints, train
from .a16b_data import CORPUS, EARLIER, SPEC
from .records import RECORD
from .vknn import SCALE


def arms(phase, winner=None):
    plan = json.loads((SPEC / "batches.json").read_text())
    if (phase in ("screen", "qat") and winner is not None) or (phase == "confirm" and winner not in ("B1", "B2", "B3", "B4")):
        raise ValueError("only confirmation requires a full-data winner B1 through B4")
    for name, options in plan[phase].items():
        options = options.copy()
        if winner:
            options["lr"] = plan["screen"][winner]["lr"]
        subset = options.pop("subset", False)
        yield name, subset, train.Config(steps=2500, batch=4000, hidden=512, lr_end=1e-5, **options)


def endpoint_metrics(scores, reference, signs, groups):
    errors = scores * signs - reference

    def summary(e):
        return dict(rows=len(e), mae=float(np.abs(e).mean()), bias=float(e.mean()),
                    optimistic=int((e > 150).sum()), pessimistic=int((e < -150).sum()))

    return dict(spread=float(scores.std()), all=summary(errors),
                groups={str(k): summary(errors[groups == k]) for k in np.unique(groups)})


def drift(baseline, current):
    def change(name):
        return current["losses"][name] / baseline["losses"][name] - 1

    a, b = baseline["evaluation"], current["evaluation"]
    return dict(selfplay=change("selfplay"), independent=change("independent"),
                endpoint_mae=b["all"]["mae"] / a["all"]["mae"] - 1,
                spread=b["spread"] / a["spread"] - 1,
                suspicious_bias_cp=b["groups"]["suspicious"]["bias"] - a["groups"]["suspicious"]["bias"],
                sound_mae_cp=b["groups"]["sound"]["mae"] - a["groups"]["sound"]["mae"],
                severe_pessimism=b["all"]["pessimistic"] - a["all"]["pessimistic"])


class Monitor:
    interval = 250

    def __init__(self, out, splits, endpoint_val, rows, cfg):
        self.out = out
        self.splits = splits
        self.endpoint_val = endpoint_val
        self.cfg = cfg
        self.signs = np.array([(-1) ** len(r["line"]) for r in rows])
        self.reference = np.array([r["ref"] for r in rows])
        self.groups = np.array([r["group"] for r in rows])

    @torch.no_grad()
    def __call__(self, net, step, lr):
        losses = {name: train._validation_loss(net, data, self.cfg.score_weight, self.cfg.batch)
                  for name, data in {**self.splits, "endpoints": self.endpoint_val}.items()}
        features, stm = self.endpoint_val[:2]
        scores = torch.cat([net(f.long(), s.long()) for f, s in
                            zip(features.split(self.cfg.batch), stm.split(self.cfg.batch))])
        metrics = endpoint_metrics(scores.cpu().numpy() * SCALE, self.reference, self.signs, self.groups)
        record = dict(step=step, lr=lr, losses=losses, evaluation=metrics)
        if step:
            record["drift"] = drift(json.loads((self.out / "validation-0000.json").read_text()), record)
        path = self.out / f"validation-{step:04d}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n")
        tmp.replace(path)
        print(f"{self.out.name} step {step} validation {losses}", flush=True)
        return record


def read_data(folder, name, info, device, sample=None):
    path = folder / name
    if endpoints.digest(path) != info["sha256"] or path.stat().st_size != info["rows"] * RECORD.itemsize:
        raise ValueError(f"invalid prepared data: {name}")
    source = np.memmap(path, dtype=RECORD, mode="r")
    if sample is not None:
        source = source[sample]
    # Copy compact columns directly to the device without a second 6 GB host allocation.
    cols = [torch.empty(source[key].shape, dtype=torch.int16 if dtype == np.int16 else torch.uint8,
                        device=device) for key, dtype in train._COLUMNS]
    for start in range(0, len(source), 500_000):
        block = source[start:start + 500_000]
        for col, (key, dtype) in zip(cols, train._COLUMNS):
            col[start:start + len(block)].copy_(torch.from_numpy(block[key].astype(dtype)))
    return tuple(cols)


def run(root, converted, out, phase, winner=None, *, baseline=False, on_arm=None, probe=None):
    started = time.monotonic()
    if probe and (baseline or winner or phase != "screen" or out.exists()):
        raise ValueError("use a fresh output directory for an isolated benchmark")
    device = "cpu" if baseline else train.pick_device()
    if probe == "smoke":
        device = "cpu"
    elif probe == "gpu":
        if device != "cuda":
            raise RuntimeError("GPU benchmark requires CUDA")
        torch.cuda.reset_peak_memory_stats()
    if not baseline and not probe and device == "cpu":
        import os
        # The host needs space for the full resident training tensors and permutations.
        available = os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        if available < 9 * 2**30:
            raise MemoryError("insufficient free RAM for a full batch, use --baseline for B0")
    folder = root / "prepared"
    manifest = folder / "manifest.json"
    meta = json.loads(manifest.read_text())
    init = root / "inputs/checkpoint.pt"
    archive = json.loads((SPEC / "inputs.json").read_text())
    initial = endpoints.digest(init)
    if (meta["archive"] != endpoints.digest(SPEC / "inputs.json")
            or meta["earlier"] != [endpoints.digest(p) for p in EARLIER]
            or initial != archive["nets"]["files"]["runs/auto-20261209-1/checkpoint.pt"]
            or endpoints.digest(manifest) != endpoints.digest(SPEC / "prepared.json")
            or endpoints.digest(converted / "manifest.json") != endpoints.digest(CORPUS / "conversion.json")):
        raise ValueError("experiment inputs changed")
    training, validation, _ = endpoints.load(converted)
    targeted = train._tensors(training, device)
    val = train._tensors(validation, device)
    path = CORPUS / "validation.jsonl"
    if endpoints.digest(path) != json.loads((CORPUS / "conversion.json").read_text())["splits"]["validation"]["source_sha256"]:
        raise ValueError("validation reference mismatch")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    splits = {k: read_data(folder, k, spec, device) for k, spec in meta["files"].items() if k != "train"}
    if baseline:
        net = train.Net(512)
        train._initialise(net, init)
        out.mkdir(parents=True, exist_ok=True)
        return Monitor(out, splits, val, rows, train.Config(batch=4000))(net, 0, 0)
    configs = list(arms(phase, winner))
    sample = None
    if probe == "smoke":
        # Read both sources on a small host without materializing the entire pool.
        sample = np.r_[0:20000, meta["bootstrap_train"]:meta["bootstrap_train"]+40000]
    data = read_data(folder, "train", meta["files"]["train"], device, sample)
    held = tuple(torch.cat(parts) for parts in zip(*splits.values()))
    indices = torch.arange(len(data[0]), device=device)
    if probe:
        from .benchmark import measure
        return measure(out, device, data, indices, held, splits, val, targeted, rows, init, meta, started)
    for name, subset, cfg in configs:
        experiment = dict(arm=name, phase=phase, winner=winner, subset=subset, settings=cfg.settings(),
                          prepared=endpoints.digest(manifest), initial=initial, device=device,
                          endpoints=endpoints.digest(converted / "manifest.json"))
        monitor = Monitor(out / name, splits, val, rows, cfg)
        idx = indices[:meta["subset"]] if subset else indices
        train._fit(cfg, out / name, device, data, idx, held, targeted, val, init,
                   json.dumps(experiment, sort_keys=True), experiment, meta["excluded"], monitor=monitor)
        if on_arm:
            on_arm(out / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("state/a16b"))
    parser.add_argument("--converted", type=Path, default=Path("state/a15/endpoints"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--phase", choices=("screen", "confirm", "qat"), default="screen")
    parser.add_argument("--winner")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--probe", choices=("smoke", "gpu"))
    run(**vars(parser.parse_args()))
