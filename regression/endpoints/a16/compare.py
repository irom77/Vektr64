"""Check A1.6 run provenance and compare exported networks on frozen validation boards."""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

import torch

from vektr_trainer import endpoints, train, vknn
from vektr_trainer.model import Net

CORPUS = Path(__file__).resolve().parent.parent / "corpus"
ARMS = {"control": 0, "targeted": 0.01}


def verify_runs(runs, initial):
    common = None
    for name, share in ARMS.items():
        run = runs[name]
        experiment = run["experiment"].copy()
        cfg = experiment.pop("settings").copy()
        if cfg.pop("endpoint_share") != share or run["realized_share"] != share:
            raise ValueError(f"wrong endpoint share for {name}")
        if (cfg["steps"], cfg["batch"], cfg["hidden"]) != (2500, 4000, 512):
            raise ValueError("unexpected training budget or width")
        if (run["steps"] != cfg["steps"] or run["endpoint_samples"] != int(10_000_000 * share)
                or run["base_samples"] + run["endpoint_samples"] != 10_000_000
                or run["endpoint_positions"] != 100_000):
            raise ValueError(f"incomplete {name} run")
        if experiment["initial"] != initial or experiment["endpoints"] != endpoints.digest(CORPUS / "conversion.json"):
            raise ValueError("wrong starting network or corpus")
        signature = (cfg, experiment, run["positions"], run["base_excluded"])
        if common is not None and common != signature:
            raise ValueError("unmatched runs")
        common = signature


def predict(binary, path, rows, checks):
    # First field is the static NNUE evaluation, before any new search.
    fens = [fen + " 0 1" if len(fen.split()) == 4 else fen for fen, _ in checks]
    fens.extend(row["end"] for row in rows)
    output = subprocess.run([binary, "endpoints", path], input="\n".join(fens) + "\n",
                            text=True, stdout=subprocess.PIPE, check=True)
    values = [int(line.split()[0]) for line in output.stdout.splitlines()]
    if len(values) != len(fens) or values[:len(checks)] != [cp for _, cp in checks]:
        raise ValueError(f"engine evaluation mismatch for {path}")
    return np.array(values[len(checks):])


def metrics(errors):
    return dict(bias=errors, mae=np.abs(errors), optimistic=(errors > 150).astype(int),
                pessimistic=(errors < -150).astype(int))


def paired(control, targeted):
    diff = targeted.astype(float) - control
    mean = float(diff.mean())
    margin = 1.96 * float(diff.std(ddof=1)) / len(diff)**0.5
    return dict(mean=mean, ci95=[mean - margin, mean + margin])


def summarize(errors):
    series = {name: metrics(e) for name, e in errors.items()}
    report = {"rows": len(errors["control"])}
    for name, values in series.items():
        report[name] = {key: float(v.mean()) for key, v in values.items()}
    report["paired_delta"] = {key: paired(series["control"][key], values)
                              for key, values in series["targeted"].items()}
    return report


@torch.no_grad()
def validation_losses(out, initial, runs, base, converted):
    """Reconstruct both holdouts and check the recorded float losses per example."""
    cfg = runs["control"]["config"]
    experiment = runs["control"]["experiment"]
    if {p.name: endpoints.digest(p) for p in train.data_files(base)} != experiment["base"]:
        raise ValueError("wrong base shards")
    if endpoints.digest(converted / "manifest.json") != experiment["endpoints"]:
        raise ValueError("wrong conversion")
    _, val, reserved = endpoints.load(converted)
    data, excluded = train._load(base, "cpu", reserved)
    if excluded != runs["control"]["base_excluded"] or len(data[0]) != runs["control"]["positions"]:
        raise ValueError("base exclusions changed")
    _, held = train.split(len(data[0]), cfg["holdout"], cfg["seed"])
    splits = {"val_loss": tuple(d[held] for d in data), "endpoint_val_loss": train._tensors(val, "cpu")}
    losses = {key: {} for key in splits}
    for name in ("champion", *ARMS):
        net = Net(cfg["hidden"])
        train._initialise(net, initial if name == "champion" else out / name / "checkpoint.pt")
        for key, tensors in splits.items():
            parts = []
            for i in range(0, len(tensors[0]), cfg["batch"]):
                f, stm, score, result = (d[i:i + cfg["batch"]] for d in tensors)
                y = train.targets(score, result, cfg["score_weight"])
                parts.append((torch.sigmoid(net(f.long(), stm.long())) - y).square())
            values = torch.cat(parts).double().numpy()
            if name in runs and not np.isclose(values.mean(), runs[name][key], rtol=1e-6):
                raise ValueError(f"{name} {key} failed to reproduce")
            losses[key][name] = values
    return {key: dict(rows=len(v["control"]), means={n: float(x.mean()) for n, x in v.items()},
                      paired_delta=paired(v["control"], v["targeted"])) for key, v in losses.items()}


def compare(out, initial, binary, base, converted):
    runs = {name: json.loads((out / name / "run.json").read_text()) for name in ARMS}
    initial_hash = endpoints.digest(initial)
    if initial_hash != json.loads((CORPUS / "manifest.json").read_text())["network"]:
        raise ValueError("expected the A1.4 champion")
    verify_runs(runs, initial_hash)
    source = CORPUS / "validation.jsonl"
    spec = json.loads((CORPUS / "conversion.json").read_text())["splits"]["validation"]
    if endpoints.digest(source) != spec["source_sha256"]:
        raise ValueError("validation checksum mismatch")
    rows = [json.loads(line) for line in source.read_text().splitlines()]
    signs = np.array([(-1) ** len(row["line"]) for row in rows])
    reference = np.array([row["ref"] for row in rows])
    errors = {"champion": signs * predict(binary, initial, rows, []) - reference}
    if not np.array_equal(errors["champion"] + reference, [row["quiet"] for row in rows]):
        raise ValueError("champion scores disagree with saved endpoints")
    hashes = {"champion": initial_hash}
    for name in ARMS:
        path = out / name / "net.vknn"
        hashes[name] = endpoints.digest(path)
        checks = vknn.read_check(path.with_suffix(".check"))
        if vknn.net_hash(path) != runs[name]["net"] or [fen for fen, _ in checks] != vknn.check_fens():
            raise ValueError(f"wrong export for {name}")
        errors[name] = signs * predict(binary, path, rows, checks) - reference
    groups = np.array([row["group"] for row in rows])
    scores = {"all": summarize(errors)}
    for group in sorted(set(groups)):
        scores[str(group)] = summarize({name: e[groups == group] for name, e in errors.items()})
    return dict(runs=runs, networks=hashes, engine=endpoints.digest(binary),
                validation=spec["source_sha256"], scores=scores,
                losses=validation_losses(out, initial, runs, base, converted))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("state/a16"))
    parser.add_argument("--initial", type=Path, default=Path("state/pilot/champ.vknn"))
    parser.add_argument("--binary", type=Path, default=Path("engine/target/release/vektr"))
    parser.add_argument("--base", type=Path, default=Path("state/train/bootstrap-cpu/shards"))
    parser.add_argument("--converted", type=Path, default=Path("state/a15/endpoints"))
    args = parser.parse_args()
    print(json.dumps(compare(**vars(args)), indent=2))
