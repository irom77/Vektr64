"""A1.6C.5 local export, parity and single-thread benchmark."""
import argparse
import json
import os
from pathlib import Path
import platform
import random
import subprocess

import numpy as np
import torch

from vektr_trainer import a16b, endpoints, model, vknn

ROOT = Path("state/a16b")
SPEC = Path(__file__).parent
LEVELS = {64: "C0", 512: "C3", 1024: "C4"}


def verify(binary, dest, scores):
    prior = json.loads((SPEC / "results.json").read_text())
    source = a16b.CORPUS / "validation.jsonl"
    if endpoints.digest(source) != prior["validation"]["source_sha256"]:
        raise ValueError("wrong validation data")
    rows = list(map(json.loads, source.read_text().splitlines()))
    fens = "".join(r["end"] + "\n" for r in rows)
    ref = np.array([r["ref"] for r in rows])
    signs = np.array([(-1)**len(r["line"]) for r in rows])
    groups = np.array([r["group"] for r in rows])
    checks = {}
    for name, meta in prior["networks"].items():
        folder = "screen-20261222-1" if name == "B3" else "confirm-20261222-1"
        checkpoint = (ROOT / "inputs" if name == "B0" else ROOT / folder / name) / "checkpoint.pt"
        if endpoints.digest(checkpoint) != meta["checkpoint"]:
            raise ValueError(f"wrong checkpoint {name}")
        net = model.Net(512)
        net.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=True)["model"])
        for qb, level in LEVELS.items():
            path = dest / f"{name}-{qb}.vknn"
            vknn.write(path, model.quantise(net, qb))
            if qb == 64 and endpoints.digest(path) != meta["export"]:
                raise ValueError("legacy export changed")
            expected = scores[name][prior["score_order"].index(level)]
            proc = subprocess.run([binary, "check", path], input=fens, text=True,
                                  stdout=subprocess.PIPE, check=True)
            actual = np.array(list(map(int, proc.stdout.splitlines())))
            if (not np.array_equal(actual, expected) or
                    a16b.endpoint_metrics(actual, ref, signs, groups) != meta["metrics"][level]):
                raise ValueError(f"engine mismatch {name} {level}")
            weights = vknn.read(path).out_w.astype(np.int64)
            lane_bound = int(np.abs(weights).reshape(-1, 8, 2).sum(axis=(0, 2)).max())
            if qb != 64 and lane_bound > 65535:
                raise ValueError(f"wide SIMD would fall back to scalar for {name}")
            checks[path.name] = dict(matches=len(actual), bytes=path.stat().st_size,
                                     max_lane_weight_sum=lane_bound,
                                     sha256=endpoints.digest(path))
    return checks


def measure(binary, path):
    values = subprocess.check_output([binary, "bench", path], text=True).split()
    count, eval_ns, nodes, search_ns = map(int, values[:4])
    return dict(evals=count, eval_ns=eval_ns, nodes=nodes, search_ns=search_ns,
                signature=values[4], eps=count * 1e9 / eval_ns, nps=nodes * 1e9 / search_ns)


def summarize(rounds):
    result = {}
    for key in rounds[0]:
        samples = [r[key] for r in rounds]
        if len({(s["signature"], s["nodes"]) for s in samples}) != 1:
            raise ValueError(f"inconsistent search {key}")
        entry = {}
        for metric in ("eps", "nps"):
            ratios = np.array([r[key][metric] / r["64"][metric] - 1 for r in rounds])
            entry[metric] = dict(median=float(np.median([s[metric] for s in samples])),
                                 paired_delta=float(np.median(ratios)),
                                 quartiles=np.percentile(ratios, [25, 75]).tolist())
        result[key] = entry
    return result


def pooled(benchmarks):
    """Median of within-round relative changes across checkpoints."""
    rounds = [r for batch in benchmarks.values() for r in batch["rounds"]]
    result = {}
    for base in ("64", "before"):
        if base not in rounds[0]:
            continue
        comparisons = {}
        for key in ("64", "512", "1024"):
            changes = {}
            for metric in ("eps", "nps"):
                ratios = [r[key][metric] / r[base][metric] - 1 for r in rounds]
                changes[metric] = dict(median=float(np.median(ratios)),
                                       quartiles=np.percentile(ratios, [25, 75]).tolist())
            comparisons[key] = changes
        result[base] = comparisons
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=Path("engine/target/release/examples/precision"))
    parser.add_argument("--before", type=Path)
    parser.add_argument("--dest", type=Path, default=Path("state/a16c/bench"))
    parser.add_argument("--scores", type=Path, default=Path("state/a16c/scores.npz"))
    parser.add_argument("--rounds", type=int, default=12)
    parser.add_argument("--cpu", type=int, default=2)
    args = parser.parse_args()
    if args.rounds < 4:
        parser.error("at least four rounds required")
    args.dest.mkdir(parents=True, exist_ok=True)
    with np.load(args.scores) as scores:
        checks = verify(args.binary, args.dest, scores)
    os.sched_setaffinity(0, {args.cpu})
    cpuinfo = Path("/proc/cpuinfo").read_text().split("\n\n")[args.cpu]
    report = dict(checks=checks, binary=endpoints.digest(args.binary), cpu=args.cpu,
                  model=next(l.split(":")[1].strip() for l in cpuinfo.splitlines() if l.startswith("model name")),
                  avx2=platform.machine() == "x86_64" and "avx2" in cpuinfo.split(),
                  before=endpoints.digest(args.before) if args.before else None, benchmarks={})
    rng = random.Random(16)
    for name in ("B0", "B8", "B9-targeted"):
        cases = {str(q): (args.binary, args.dest / f"{name}-{q}.vknn") for q in LEVELS}
        if args.before:
            cases["before"] = (args.before, cases["64"][1])
        for case in cases.values():
            measure(*case)
        rounds = []
        order = list(cases)
        for i in range(args.rounds):
            if i % len(order) == 0:
                rng.shuffle(order)
            rounds.append({key: measure(*cases[key]) for key in order})
            order = order[1:] + order[:1]
        for r in rounds:
            if args.before and any(r["before"][k] != r["64"][k] for k in ("signature", "nodes")):
                raise ValueError("QB 64 search changed")
        report["benchmarks"][name] = dict(summary=summarize(rounds), rounds=rounds)
    report["pooled"] = pooled(report["benchmarks"])
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
