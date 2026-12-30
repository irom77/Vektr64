"""Time-budgeted or fixed-step training with checkpoints and resume."""

import argparse
import json
import math
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch

from . import endpoints, sampling, vknn
from .features import DEFAULT_HIDDEN
from .model import Net, quantise
from .prep import NO_RESULT, read_shard
from .records import read_records
from .vknn import SCALE


@dataclass
class Config:
    minutes: float | None = None
    batch: int = 16384
    lr: float = 1e-3
    lr_end: float = 1e-5
    score_weight: float = 0.75
    holdout: float = 0.01
    checkpoint_s: float = 600
    seed: int = 1
    hidden: int = DEFAULT_HIDDEN
    steps: int | None = None
    endpoint_share: float = 0.0
    restore_adam: bool = False
    qat: bool = False

    def settings(self):
        # Keep pre-QAT checkpoint fingerprints and run reports reproducible.
        options = asdict(self)
        if not self.qat:
            del options["qat"]
        return options


def pick_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def targets(score: torch.Tensor, result: torch.Tensor, score_weight: float) -> torch.Tensor:
    """Blend of the squashed score and the game result (0, 0.5, 1); unknown results use the score alone."""
    squashed = torch.sigmoid(score.float() / SCALE)
    known = result != NO_RESULT
    outcome = result.float() / 2.0
    blended = score_weight * squashed + (1.0 - score_weight) * outcome
    return torch.where(known, blended, squashed)


def data_files(shards: Path) -> list[Path]:
    """Every training file in the directory: `.npz` shards and `.vkd` / `.vkd.gz` record files."""
    shards = Path(shards)
    return sorted(p for pattern in ("*.npz", "*.vkd", "*.vkd.gz") for p in shards.glob(pattern))


def split(total: int, holdout: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """(train indices, held-out indices): a seeded random sample, both ascending."""
    held = min(int(total * holdout), total - 1) if holdout > 0 else 0
    if holdout > 0 and held == 0 and total > 1:
        held = 1
    chosen = np.random.default_rng(seed).choice(total, size=held, replace=False)
    mask = np.zeros(total, dtype=bool)
    mask[chosen] = True
    return np.flatnonzero(~mask), np.flatnonzero(mask)


_COLUMNS = (("features", np.int16), ("stm", np.uint8), ("score", np.int16), ("result", np.uint8))


def _load(shards: Path, device: str, reserved=None):
    """All files, validated, as compact tensors on the device (features/score int16, stm/result uint8)."""
    paths = data_files(shards)
    if not paths:
        raise ValueError(f"no shards (*.npz, *.vkd, *.vkd.gz) in {shards}")
    parts = []
    excluded = 0
    for path in paths:
        data = read_shard(path) if path.suffix == ".npz" else read_records(path)
        if reserved is not None:
            keep = endpoints.base_mask(data, reserved)
            excluded += int((~keep).sum())
            if not keep.all():
                data = {name: data[name][keep] for name, _ in _COLUMNS}
        parts.append({name: data[name].astype(dtype) for name, dtype in _COLUMNS})
    total = sum(len(part["stm"]) for part in parts)
    columns = {name: np.empty((total, *parts[0][name].shape[1:]), dtype=dtype) for name, dtype in _COLUMNS}
    at = 0
    while parts:  # release each part once copied, so the peak is about one copy of the data
        part = parts.pop(0)
        n = len(part["stm"])
        for name, _ in _COLUMNS:
            columns[name][at : at + n] = part[name]
        at += n
    if not total:
        raise ValueError("no base positions left")
    return _tensors(columns, device), excluded


def _tensors(columns, device):
    return tuple(torch.from_numpy(columns[name].astype(dtype, copy=False)).to(device) for name, dtype in _COLUMNS)


def _loss(net: Net, features, stm, score, result, weight: float) -> torch.Tensor:
    out = net(features.long(), stm.long())
    return ((torch.sigmoid(out) - targets(score, result, weight)) ** 2).mean()


@torch.no_grad()
def _validation_loss(net: Net, data, weight: float, batch: int) -> float | None:
    n = len(data[0])
    if n == 0:
        return None
    total = 0.0
    for i in range(0, n, batch):
        part = [d[i : i + batch] for d in data]
        total += _loss(net, *part, weight).item() * len(part[0])
    return total / n


def _fingerprint(shards: Path, total: int, n_train: int, holdout: float, seed: int) -> str:
    """Identifies the data split, so a resume cannot train on what an earlier run held out."""
    files = [[p.name, p.stat().st_size] for p in data_files(shards)]
    return json.dumps({"shards": files, "total": total, "n_train": n_train, "holdout": holdout, "seed": seed})


def _save_checkpoint(path: Path, net, opt, steps: int, elapsed: float, train_loss, fingerprint: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    torch.save(
        {"model": net.state_dict(), "optimiser": opt.state_dict(), "steps": steps, "elapsed": elapsed, "train_loss": train_loss, "fingerprint": fingerprint},
        tmp,
    )
    os.replace(tmp, path)


def _initialise(net, path):
    """Start a new experiment with shared weights and a fresh optimiser."""
    if path.suffix == ".vknn":
        q = vknn.read(path)
        if q.hidden != len(net.ft_bias):
            raise ValueError("initial network hidden size mismatch")
        with torch.no_grad():
            net.ft.weight[:-1].copy_(torch.from_numpy(q.ft_w) / vknn.QA)
            net.ft_bias.copy_(torch.from_numpy(q.ft_b) / vknn.QA)
            net.out.weight.copy_(torch.from_numpy(q.out_w) / q.qb)
            net.out.bias.fill_(q.out_b / (vknn.QA * q.qb))
    else:
        net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True)["model"])


def train(shards: Path, out: Path, cfg: Config, *, device: str | None = None, clock=time.monotonic,
          endpoint_dir: Path | None = None, init: Path | None = None) -> dict:
    fixed = cfg.steps is not None
    if fixed == (cfg.minutes is not None) or (fixed and cfg.steps <= 0) or cfg.batch <= 0:
        raise ValueError("choose minutes or positive steps and a positive batch")
    if not 0 <= cfg.endpoint_share <= 1 or (cfg.endpoint_share and endpoint_dir is None):
        raise ValueError("endpoint share must be in [0,1] and requires endpoint data when positive")
    if cfg.qat and not fixed:
        raise ValueError("QAT requires a fixed-step experiment")
    if (endpoint_dir or init) and not fixed:
        raise ValueError("endpoint experiments and initial weights require fixed steps")
    shards = Path(shards)
    if (shards.resolve().parent / "reserved.npy").exists():
        raise ValueError("use the converted corpus via --endpoints, never as base shards")
    if cfg.restore_adam and (not init or init.suffix == ".vknn"):
        raise ValueError("restoring Adam requires an initial trainer checkpoint")
    if not vknn.valid_hidden(cfg.hidden):
        raise ValueError(f"unsupported hidden size {cfg.hidden}")
    device = device or pick_device()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    targeted = endpoint_val = reserved = None
    if endpoint_dir:
        training, validation, reserved = endpoints.load(endpoint_dir)
        targeted = _tensors(training, device)
        endpoint_val = _tensors(validation, device)
    data, excluded = _load(shards, device, reserved)
    total = len(data[0])
    train_idx, held_idx = split(total, cfg.holdout, cfg.seed)
    n_train = len(train_idx)
    train_idx = torch.from_numpy(train_idx).to(device)
    held_idx = torch.from_numpy(held_idx).to(device)
    val_data = tuple(d[held_idx] for d in data)

    experiment = None
    if fixed:
        settings = cfg.settings()
        del settings["checkpoint_s"]
        if not cfg.restore_adam:
            del settings["restore_adam"]  # keep existing fixed-step fingerprints compatible
        experiment = dict(
            base={p.name: endpoints.digest(p) for p in data_files(shards)},
            endpoints=endpoints.digest(endpoint_dir / "manifest.json") if endpoint_dir else None,
            initial=endpoints.digest(init) if init else None,
            settings=settings,
            device=device,
        )
        fingerprint = json.dumps(experiment, sort_keys=True)
    else:
        fingerprint = _fingerprint(shards, total, n_train, cfg.holdout, cfg.seed)
    return _fit(cfg, out, device, data, train_idx, val_data, targeted, endpoint_val, init,
                fingerprint, experiment, excluded, clock=clock)


def _fit(cfg, out, device, data, train_idx, val_data, targeted, endpoint_val, init,
         fingerprint, experiment, excluded, *, clock=time.monotonic, monitor=None, on_step=None):
    """Shared optimizer loop for ordinary shards and the frozen champion split."""
    if not all(math.isfinite(rate) and rate > 0 for rate in (cfg.lr, cfg.lr_end)):
        raise ValueError("learning rates must be positive and finite")
    fixed = cfg.steps is not None
    n_train = len(train_idx)
    total = n_train + len(val_data[0])
    out.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(cfg.seed)
    net = Net(cfg.hidden).to(device)
    net.qat = cfg.qat
    checkpoint = out / "checkpoint.pt"
    if init and init.resolve() == checkpoint.resolve():
        raise ValueError("use a separate output directory for a warm start")
    if init and not checkpoint.exists():
        _initialise(net, init)
    net.clip_()
    opt = torch.optim.Adam(net.parameters(), lr=cfg.lr)
    if cfg.restore_adam and not checkpoint.exists():
        warm = torch.load(init, map_location="cpu", weights_only=True)
        if not warm["optimiser"]["state"]:
            raise ValueError("initial checkpoint has no Adam moments")
        opt.load_state_dict(warm["optimiser"])
        # Keep Adam moments and bias correction, restart the experiment schedule.
        for group in opt.param_groups:
            group["lr"] = cfg.lr
    steps, elapsed, train_loss = 0, 0.0, None
    if checkpoint.exists():
        state = torch.load(checkpoint, map_location=device, weights_only=True)
        if state["fingerprint"] != fingerprint:
            raise ValueError(
                f"checkpoint {checkpoint} was made with different data or settings: "
                f"{state['fingerprint']} != {fingerprint}"
            )
        saved = state["model"]["ft_bias"].shape[0]
        if saved != cfg.hidden:
            raise ValueError(f"checkpoint {checkpoint} has hidden size {saved}, this run asks for {cfg.hidden}")
        net.load_state_dict(state["model"])
        opt.load_state_dict(state["optimiser"])
        steps, elapsed, train_loss = int(state["steps"]), float(state["elapsed"]), state["train_loss"]

    if fixed:
        batches = sampling.batches(data, train_idx, targeted, cfg, steps)
    else:
        budget = cfg.minutes * 60.0
        generator = torch.Generator(device=device)
        generator.manual_seed(cfg.seed + steps)
        perm, pos = None, 0
    recent: list[torch.Tensor] = []
    if monitor and steps == 0:
        monitor(net, steps, cfg.lr)
    start = clock()
    last_checkpoint = start
    while (steps < cfg.steps if fixed else elapsed < budget):
        if fixed:
            batch = next(batches)
            frac = steps / cfg.steps
        else:
            if perm is None or pos >= n_train:
                perm, pos = torch.randperm(n_train, device=device, generator=generator), 0
            idx = train_idx[perm[pos : pos + cfg.batch]]
            pos += cfg.batch
            batch = tuple(d[idx] for d in data)
            frac = min(elapsed / budget, 1.0)
        lr = cfg.lr_end + (cfg.lr - cfg.lr_end) * 0.5 * (1.0 + math.cos(math.pi * frac))
        for group in opt.param_groups:
            group["lr"] = lr
        loss = _loss(net, *batch, cfg.score_weight)
        opt.zero_grad()
        loss.backward()
        opt.step()
        net.clip_()
        steps += 1
        if on_step:
            on_step(steps)
        recent = (recent + [loss.detach()])[-100:]
        now = clock()
        elapsed += now - start
        start = now
        observed = monitor and (steps % monitor.interval == 0 or steps == cfg.steps)
        if observed:
            monitor(net, steps, lr)
        if observed or now - last_checkpoint >= cfg.checkpoint_s:
            train_loss = torch.stack(recent).mean().item()
            _save_checkpoint(checkpoint, net, opt, steps, elapsed, train_loss, fingerprint)
            last_checkpoint = now
    if recent:
        train_loss = torch.stack(recent).mean().item()
    _save_checkpoint(checkpoint, net, opt, steps, elapsed, train_loss, fingerprint)

    qnet = quantise(net)
    vknn.write(out / "net.vknn", qnet)
    vknn.write_check(out / "net.check", qnet)
    info = {
        "net": vknn.net_hash(out / "net.vknn"),
        "positions": total,
        "steps": steps,
        "epochs": steps * cfg.batch / n_train,
        "elapsed_s": elapsed,
        "train_loss": train_loss,
        "val_loss": _validation_loss(net, val_data, cfg.score_weight, cfg.batch),
        "device": device,
        "config": cfg.settings(),
    }
    if fixed:
        base_count, target_count = sampling.counts(steps, cfg.batch, cfg.endpoint_share)
        info.update(
            experiment=experiment, base_excluded=excluded, base_samples=base_count,
            endpoint_samples=target_count, epochs=base_count / n_train,
            realized_share=target_count / (steps * cfg.batch),
        )
        if endpoint_val is not None:
            info["endpoint_val_loss"] = _validation_loss(net, endpoint_val, cfg.score_weight, cfg.batch)
            info["endpoint_positions"] = len(targeted[0])
    (out / "run.json").write_text(json.dumps(info, indent=2) + "\n")
    return info


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="vektr_trainer.train")
    parser.add_argument("--shards", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    budget = parser.add_mutually_exclusive_group(required=True)
    budget.add_argument("--minutes", type=float)
    budget.add_argument("--steps", type=int)
    parser.add_argument("--endpoints", type=Path, help="converted corpus root, including for the matched control")
    parser.add_argument("--endpoint-share", type=float, default=0.0)
    parser.add_argument("--init", type=Path, help="initial .pt or .vknn weights for a fresh run")
    parser.add_argument("--lr", type=float, default=Config.lr)
    parser.add_argument("--lr-end", type=float, default=Config.lr_end)
    parser.add_argument("--restore-adam", action="store_true", help="start with Adam moments from --init")
    parser.add_argument("--batch", type=int, default=Config.batch)
    parser.add_argument("--seed", type=int, default=Config.seed)
    parser.add_argument("--checkpoint-s", type=float, default=600)
    parser.add_argument("--hidden", type=int, default=DEFAULT_HIDDEN)
    args = parser.parse_args(argv)
    cfg = Config(minutes=args.minutes, steps=args.steps, checkpoint_s=args.checkpoint_s, hidden=args.hidden,
                 batch=args.batch, seed=args.seed, endpoint_share=args.endpoint_share,
                 lr=args.lr, lr_end=args.lr_end, restore_adam=args.restore_adam)
    info = train(args.shards, args.out, cfg, endpoint_dir=args.endpoints, init=args.init)
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
