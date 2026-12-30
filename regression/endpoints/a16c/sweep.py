"""Local, validation-only A1.6C output precision experiment. No network writes."""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
import torch

from vektr_trainer import a16b, endpoints, model, vknn
from vektr_trainer.vknn import QA, SCALE

LEVELS = (64, 128, 256, 512, 1024, 2048, None)
PAIRS = (("B3", "B8"), ("B9-control", "B9-targeted"))
NAMES = ("B0", "B3", "B6", "B7", "B8", "B9-control", "B9-targeted")


def div(x, divisor):
    """Rust signed division truncates toward zero."""
    return np.sign(x) * (np.abs(x) // divisor)


def simulate(hidden, weights, bias, qb):
    if qb is None:
        return (hidden @ weights / QA**2 + bias) * SCALE
    w = np.rint(weights * qb).astype(np.int64)
    b = int(np.rint(bias * QA * qb))
    acc = div(hidden @ w, QA) + b
    return div(acc * SCALE, QA * qb).clip(-20000, 20000)


def activations(q, features, flipped, stm):
    # Sum one square at a time to bound peak memory. Include the empty padding row.
    table = np.vstack([q.ft_w, np.zeros_like(q.ft_b)])
    def half(indices):
        acc = np.broadcast_to(q.ft_b, (len(indices), q.hidden)).astype(np.int32)
        for column in indices.T:
            acc += table[column]
        return acc.clip(0, QA) ** 2

    us = np.where(stm[:, None], flipped, features)
    them = np.where(stm[:, None], features, flipped)
    return np.concatenate([half(us), half(them)], axis=1).astype(np.int64)


def stats(errors):
    absolute = np.abs(errors)
    return dict(mean=float(absolute.mean()), p95=float(np.percentile(absolute, 95)),
                p99=float(np.percentile(absolute, 99)), maximum=float(absolute.max()))


def check_engine(binary, path, rows, scores):
    proc = subprocess.run([binary, "endpoints", path], check=True, text=True,
                          input="".join(r["end"] + "\n" for r in rows), stdout=subprocess.PIPE)
    actual = [int(line.split()[0]) for line in proc.stdout.splitlines()]
    if not np.array_equal(actual, scores):
        raise ValueError(f"Rust mismatch for {path}")


def crossings(base, target, qb):
    # Exact decomposition of the paired output-weight rounding residual before
    # integer division, using signed mean activations for each network.
    if qb is None:
        return None
    wa, ha = base
    wb, hb = target
    a, b = np.rint(wa * qb), np.rint(wb * qb)
    impact = SCALE * ((b / qb - wb) * hb - (a / qb - wa) * ha)
    largest = np.argsort(-np.abs(impact))[:5]
    return dict(changed=int((a != b).sum()), total_bias_cp=float(impact.sum()),
                weights={str(i): dict(control=int(a[i]), targeted=int(b[i]), bias_cp=float(impact[i]))
                         for i in sorted({447, 862, *largest})})


def compare(base, target, reference, signs, suspicious):
    # Each input is ordered full float, C0, ..., C6.
    delta = np.abs(target * signs - reference) - np.abs(base * signs - reference)
    bias = ((target - base) * signs)[:, suspicious].mean(axis=1)
    return [dict(mae_delta=float(d.mean()), mae_ci95=[float(d.mean() + k * d.std(ddof=1) / len(d)**.5)
                                                      for k in (-1.96, 1.96)],
                 suspicious_delta=float(b), bias_drift=float(b - bias[0]),
                 retained_fraction=float(d.mean() / delta[0].mean()) if delta[0].mean() < 0 else None)
            for d, b in zip(delta, bias)]


@torch.no_grad()
def sweep(root, binary, arrays, screen, confirm):
    spec = json.loads((a16b.CORPUS / "conversion.json").read_text())["splits"]["validation"]
    source = a16b.CORPUS / "validation.jsonl"
    if endpoints.digest(source) != spec["source_sha256"] or endpoints.digest(arrays) != spec["sha256"]:
        raise ValueError("validation data changed")
    rows = list(map(json.loads, source.read_text().splitlines()))
    ref = np.array([r["ref"] for r in rows])
    signs = np.array([(-1)**len(r["line"]) for r in rows])
    groups = np.array([r["group"] for r in rows])
    mask = groups == "suspicious"
    with np.load(arrays) as data:
        x, stm = (torch.tensor(data[k], dtype=torch.long) for k in ("features", "stm"))
    if len(rows) != len(x) or len(rows) != 5000 or mask.sum() != 1500:
        raise ValueError("unexpected validation split")
    prior = json.loads((a16b.SPEC / "confirm.json").read_text())["arms"]
    report = dict(qa=QA, rows=len(rows), engine=endpoints.digest(binary), validation=spec,
                  networks={}, levels={})
    scores, outputs = {}, {}
    labels = ["float"] + [f"C{i}" for i in range(len(LEVELS))]
    report["score_order"] = labels
    for name in NAMES:
        folder = root / ("inputs" if name == "B0" else (screen if name == "B3" else confirm) / name)
        path, checkpoint = folder / "net.vknn", folder / "checkpoint.pt"
        net = model.Net(512)
        net.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=True)["model"])
        net.double()
        q, saved = model.quantise(net), vknn.read(path)
        if any(not np.array_equal(v, getattr(saved, k)) for k, v in vars(q).items()):
            raise ValueError(f"checkpoint/export disagreement for {name}")
        if name != "B0" and endpoints.digest(path) != prior[name]["sha256"]:
            raise ValueError(f"wrong export for {name}")
        full = net(x, stm).numpy() * SCALE
        h = activations(q, x.numpy(), net.flipped[x].numpy(), stm.numpy())
        weights = net.out.weight.numpy()[0]
        outputs[name] = weights, signs[mask] @ h[mask] / (mask.sum() * QA**2)
        values = [full] + [simulate(h, weights, net.out.bias.item(), qb) for qb in LEVELS]
        check_engine(binary, path, rows, values[1])
        scores[name] = np.stack(values)
        metrics = {key: a16b.endpoint_metrics(v, ref, signs, groups) for key, v in zip(labels, values)}
        if (metrics["C0"] != prior[name]["export"] or
                abs(metrics["float"]["all"]["mae"] - prior[name]["final"]["evaluation"]["all"]["mae"]) > .001):
            raise ValueError(f"baseline mismatch for {name}")
        report["networks"][name] = dict(checkpoint=endpoints.digest(checkpoint), export=endpoints.digest(path),
                                        rust_matches=len(rows), metrics=metrics)
    comparisons = {b: compare(scores[a], scores[b], ref, signs, mask) for a, b in PAIRS}
    report["float_pairs"] = {b: results[0] for b, results in comparisons.items()}
    for i, qb in enumerate(LEVELS, 1):
        errors = {n: v[i] - v[0] for n, v in scores.items()}
        pooled = stats(np.concatenate(list(errors.values())))
        if i == 1:
            baseline = pooled["mean"]
        reduction = 1 - pooled["mean"] / baseline
        pairs = {b: dict(**comparisons[b][i], crossings=crossings(outputs[a], outputs[b], qb))
                 for a, b in PAIRS}
        reductions = {n: 1 - np.abs(e).mean() / np.abs(scores[n][1] - scores[n][0]).mean()
                      for n, e in errors.items()}
        changes = {}
        for n, network in report["networks"].items():
            c0, current = (network["metrics"][label] for label in ("C0", labels[i]))
            changes[n] = dict(sound_mae=current["groups"]["sound"]["mae"] - c0["groups"]["sound"]["mae"],
                              optimistic=current["all"]["optimistic"] - c0["all"]["optimistic"],
                              pessimistic=current["all"]["pessimistic"] - c0["all"]["pessimistic"])
        checks = dict(error_halved=reduction >= .5,
                      sound_stable=all(c["sound_mae"] <= 0 for c in changes.values()),
                      drift=all(abs(p["bias_drift"]) <= .25 for p in pairs.values()),
                      improvement=all(p["mae_delta"] < 0 for p in pairs.values()))
        report["levels"][labels[i]] = dict(qb=qb, pooled=pooled, reduction=reduction,
                                           by_network={n: stats(e) for n, e in errors.items()},
                                           reduction_by_network=reductions, changes_vs_c0=changes,
                                           pairs=pairs, checks=checks)
    return report, scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("state/a16b"))
    parser.add_argument("--binary", type=Path, default=Path("engine/target/release/vektr"))
    parser.add_argument("--arrays", type=Path, default=Path("state/a15/endpoints/validation/positions.npz"))
    parser.add_argument("--screen", type=Path, default=Path("screen-20261222-1"))
    parser.add_argument("--confirm", type=Path, default=Path("confirm-20261222-1"))
    parser.add_argument("--scores", type=Path, help="optional per-position NPZ output")
    args = vars(parser.parse_args())
    dest = args.pop("scores")
    report, scores = sweep(**args)
    if dest:
        np.savez_compressed(dest, **scores)
    print(json.dumps(report, indent=2, allow_nan=False))
