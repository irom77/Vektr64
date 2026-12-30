"""Audit A1.6B.7–8 and score checkpoint and engine exports on the validation split."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import torch

from vektr_trainer import a16b, endpoints, sampling, train, vknn
from vektr_trainer.model import quantise

SPEC = a16b.SPEC
LIMITS = {"selfplay": .02, "independent": .01, "endpoint_mae": .01, "spread": .05}


def breaches(drift):
    return [key for key, limit in LIMITS.items()
            if (abs(drift[key]) if key == "spread" else drift[key]) > limit]


def paired(base, candidate):
    return interval(np.abs(candidate) - np.abs(base))


def interval(diff):
    mean = float(diff.mean())
    margin = float(1.96 * diff.std(ddof=1) / len(diff)**.5)
    return dict(delta=mean, ci95=[mean - margin, mean + margin])


def contrasts(errors, groups, pairs):
    """Average changes within a position before computing uncertainty across positions."""
    changes = {}
    for base, candidate in pairs:
        a, b = errors[base], errors[candidate]
        changes[f"{candidate}_minus_{base}"] = dict(
            mae=np.abs(b) - np.abs(a),
            suspicious_bias=(b - a)[groups == "suspicious"],
            sound_mae=(np.abs(b) - np.abs(a))[groups == "sound"],
            optimistic_rate=(b > 150).astype(float) - (a > 150),
            pessimistic_rate=(b < -150).astype(float) - (a < -150))
    if len(changes) > 1:
        changes["seed_average"] = {
            k: np.mean([row[k] for row in changes.values()], axis=0)
            for k in next(iter(changes.values()))}
    return {name: {k: interval(d) for k, d in row.items()} for name, row in changes.items()}


def engine_scores(binary, network, checks, rows):
    fens = [fen + " 0 1" if len(fen.split()) == 4 else fen for fen, _ in checks]
    fens.extend(r["end"] for r in rows)
    process = subprocess.run([binary, "endpoints", network], input="\n".join(fens) + "\n",
                             text=True, stdout=subprocess.PIPE, check=True)
    scores = [int(line.split()[0]) for line in process.stdout.splitlines()]
    if len(scores) != len(fens) or scores[:len(checks)] != [cp for _, cp in checks]:
        raise ValueError("engine check failed")
    return np.asarray(scores[len(checks):])


@torch.no_grad()
def audit(folder, binary, root=Path("state/a16b"), screen=None):
    report = json.loads((folder / "result.json").read_text())
    report["rental"].pop("pod", None)
    meta = json.loads((SPEC / "prepared.json").read_text())
    splits = {k: a16b.read_data(root / "prepared", k, spec, "cpu")
              for k, spec in meta["files"].items() if k != "train"}
    baseline = json.loads((SPEC / "baseline.json").read_text())
    conversion = a16b.CORPUS / "conversion.json"
    source = a16b.CORPUS / "validation.jsonl"
    if endpoints.digest(source) != json.loads(conversion.read_text())["splits"]["validation"]["source_sha256"]:
        raise ValueError("wrong validation split")
    rows = [json.loads(line) for line in source.read_text().splitlines()]
    _, validation, _ = endpoints.load(Path("state/a15/endpoints"))
    val = train._tensors(validation, "cpu")
    signs = np.array([(-1)**len(row["line"]) for row in rows])
    ref = np.array([row["ref"] for row in rows])
    groups = np.array([row["group"] for row in rows])
    champion = engine_scores(binary, root / "inputs/net.vknn", [], rows)
    if not np.array_equal(champion*signs, [row["quiet"] for row in rows]):
        raise ValueError("champion references differ")
    report["engine"] = endpoints.digest(binary)
    report["arms"] = {"B0": dict(final=baseline, export=a16b.endpoint_metrics(champion, ref, signs, groups))}
    errors = {"B0": champion * signs - ref}
    result = report["status"]["result"]
    phase = result.get("phase", "screen")
    winner = result.get("winner")
    qat = phase == "qat"
    if qat:
        if screen or winner:
            raise ValueError("QAT has a frozen schedule")
        # Each QAT observation, including the starting point, uses VKNN scores.
        base_net = train.Net(512)
        train._initialise(base_net, root / "inputs/checkpoint.pt")
        base_net.qat = True
        baseline = dict(evaluation=report["arms"]["B0"]["export"],
                        losses={k: train._validation_loss(base_net, data, .75, 4000)
                                for k, data in {**splits, "endpoints": val}.items()})
        report["arms"]["B0"]["integer_baseline"] = baseline
    elif phase != ("confirm" if screen else "screen"):
        raise ValueError("provide --screen only for a confirmation batch")
    configs = list(a16b.arms(phase, winner))
    if set(result["archives"]) != {item[0] for item in configs}:
        raise ValueError("unexpected batch arms")
    if screen:
        previous = json.loads((SPEC / "screen.json").read_text())
        if endpoints.digest(screen / winner / "net.vknn") != previous["arms"][winner]["sha256"]:
            raise ValueError("wrong screening control")
        configs.insert(0, next(item for item in a16b.arms("screen") if item[0] == winner))
    for name, subset, cfg in configs:
        arm = (screen if name == winner else folder) / name
        run = json.loads((arm / "run.json").read_text())
        expected = dict(arm=name, phase="screen" if name == winner else phase,
                        winner=None if name == winner else winner, subset=subset, settings=cfg.settings(),
                        prepared=endpoints.digest(SPEC / "prepared.json"),
                        initial=endpoints.digest(root / "inputs/checkpoint.pt"), device="cuda",
                        endpoints=endpoints.digest(conversion))
        if (run["experiment"] != expected or run["steps"] != cfg.steps or run["config"] != cfg.settings()
                or (run["base_samples"], run["endpoint_samples"]) !=
                sampling.counts(cfg.steps, cfg.batch, cfg.endpoint_share)):
            raise ValueError(f"{name} training mismatch")
        state = torch.load(arm / "checkpoint.pt", map_location="cpu", weights_only=True)
        if state["steps"] != cfg.steps or json.loads(state["fingerprint"]) != expected:
            raise ValueError(f"{name} checkpoint mismatch")
        adam_steps = {int(v["step"]) for v in state["optimiser"]["state"].values()}
        inherited = 0
        if cfg.restore_adam:
            inherited = torch.load(root / "inputs/checkpoint.pt", map_location="cpu", weights_only=True)["steps"]
        if adam_steps != {inherited + cfg.steps}:
            raise ValueError(f"{name} Adam step mismatch")
        net = train.Net(cfg.hidden)
        net.load_state_dict(state["model"])
        path = arm / "net.vknn"
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "net.vknn"
            vknn.write(copy, quantise(net))
            if copy.read_bytes() != path.read_bytes() or vknn.net_hash(path) != run["net"]:
                raise ValueError(f"{name} export mismatch")
        checks = vknn.read_check(arm / "net.check")
        if [fen for fen, _ in checks] != vknn.check_fens():
            raise ValueError("wrong check suite")
        scores = engine_scores(binary, path, checks, rows)
        errors[name] = scores * signs - ref
        if qat:
            full = net.double()(val[0].long(), val[1].long()).numpy() * vknn.SCALE
            net.float()
            net.qat = True
            simulated = net(val[0].long(), val[1].long()).numpy() * vknn.SCALE
            if not np.array_equal(np.rint(simulated), scores):
                raise ValueError("QAT and Rust disagree")
        history = []
        for step in range(0, 2501, 250):
            point = json.loads((arm / f"validation-{step:04d}.json").read_text())
            if point["step"] != step:
                raise ValueError(f"{name} observation mismatch")
            relative = a16b.drift(baseline, point)
            history.append(dict(step=step, lr=point["lr"], drift=relative, breaches=breaches(relative)))
        for k, data in {**splits, "endpoints": val}.items():
            loss = train._validation_loss(net, data, cfg.score_weight, cfg.batch)
            start = json.loads((arm / "validation-0000.json").read_text())["losses"][k]
            if (not math.isclose(loss, point["losses"][k], rel_tol=1e-5)
                    or not math.isclose(start, baseline["losses"][k], rel_tol=1e-5)):
                raise ValueError(f"{name} {k} validation loss mismatch")
        report["arms"][name] = dict(run=run, history=history, final=point, sha256=endpoints.digest(path),
                                   export=a16b.endpoint_metrics(scores, ref, signs, groups),
                                   paired_export_mae=paired(errors["B0"], errors[name]))
        if qat:
            report["arms"][name]["float"] = a16b.endpoint_metrics(full, ref, signs, groups)
            report["arms"][name]["mean_rounding_cp"] = float(np.abs(full - scores).mean())
            if abs(point["evaluation"]["all"]["mae"] - np.abs(errors[name]).mean()) > 1e-4:
                raise ValueError("GPU final validation disagrees with export")
    if qat:
        prior = json.loads((SPEC / "confirm.json").read_text())["arms"]
        pairs = [("Q1-control", "Q1-targeted"), ("Q3-control", "Q3-targeted")]
        report["targeting"] = contrasts(errors, groups, pairs)
        for name, old in zip(("Q1-control", "Q1-targeted", "Q3-control", "Q3-targeted"),
                             ("B3", "B8", "B9-control", "B9-targeted"), strict=True):
            path = root / ("screen-20261222-1" if old == "B3" else "confirm-20261222-1") / old / "net.vknn"
            if endpoints.digest(path) != prior[old]["sha256"]:
                raise ValueError("wrong conventional network")
            errors[old] = engine_scores(binary, path, [], rows) * signs - ref
        report["qat_vs_conventional"] = contrasts(errors, groups, [("B8", "Q1-targeted"),
                                                                    ("B9-targeted", "Q3-targeted")])
        report["vs_champion"] = contrasts(errors, groups, [("B0", name) for _, name in pairs])
    elif screen:
        report["targeting"] = contrasts(errors, groups, [(winner, "B8"), ("B9-control", "B9-targeted")])
        report["optimizer"] = contrasts(errors, groups, [(winner, "B7")])
    else:
        report["B5_minus_B3_export_mae"] = paired(errors["B3"], errors["B5"])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screen", type=Path, help="original screen directory for confirmation")
    parser.add_argument("--binary", type=Path, default=Path("engine/target/release/vektr"))
    print(json.dumps(audit(**vars(parser.parse_args())), allow_nan=False, indent=2))
