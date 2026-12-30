"""Verify the archived champion and stream its original split into compact local arrays."""

import argparse
import json
import tempfile
from contextlib import ExitStack
from pathlib import Path

import numpy as np
import torch

from . import endpoints, train, vknn
from .features import EMPTY
from .model import Net, quantise
from .prep import NO_RESULT, read_shard
from .records import RECORD, read_records

REGRESSION = Path(__file__).resolve().parents[3] / "regression"
SPEC = REGRESSION / "endpoints/a16b"
CORPUS = SPEC.parent / "corpus"
EARLIER = [REGRESSION / "pilot-v1.jsonl", REGRESSION / "compensation/positions-v1.jsonl",
           SPEC.parent / "pilot-v1.jsonl", SPEC.parent / "intermediate/positions-v1.jsonl"]


def verify(root):
    lock = json.loads((SPEC / "inputs.json").read_text())
    for name, sha in lock["nets"]["files"].items():
        if endpoints.digest(root / Path(name).name) != sha:
            raise ValueError(f"wrong champion file: {name}")
    meta = json.loads((root / "run.json").read_text())
    paths = train.data_files(root / "shards")
    hashes = {name.replace("/", "__"): sha for name, sha in lock["data"]["files"].items()}
    if (set(meta["shards"]) != set(lock["data"]["files"]) or len(paths) != 150
            or [p.name for p in paths] != sorted(hashes) or meta["positions"] != 90_000_000):
        raise ValueError("wrong champion shard list")
    state = torch.load(root / "checkpoint.pt", map_location="cpu", weights_only=True)
    cfg = meta["config"]
    original = train._fingerprint(root / "shards", 90_000_000, 89_100_000, cfg["holdout"], cfg["seed"])
    if (json.loads(state["fingerprint"]) != json.loads(original) or state["steps"] != meta["steps"]
            or cfg["seed"] != 1 or cfg["holdout"] != .01):
        raise ValueError("champion checkpoint split mismatch")
    net = Net(512)
    net.load_state_dict(state["model"])
    torch.optim.Adam(net.parameters()).load_state_dict(state["optimiser"])
    with tempfile.TemporaryDirectory() as tmp:
        export = Path(tmp) / "check.vknn"
        vknn.write(export, quantise(net))
        if export.read_bytes() != (root / "net.vknn").read_bytes():
            raise ValueError("checkpoint does not reproduce champion")
    return paths, hashes


def exclusions(converted):
    if endpoints.digest(converted / "manifest.json") != endpoints.digest(CORPUS / "conversion.json"):
        raise ValueError("unexpected A1.5 conversion")
    _, _, keys = endpoints.load(converted)
    for path in EARLIER:
        with path.open() as stream:
            for line in stream:
                row = json.loads(line)
                for fen in {row["fen"], row.get("end", row["fen"])}:
                    features, stm = endpoints.board(fen)
                    keys.add(np.asarray(features + [stm], dtype=np.uint16).tobytes())
    return keys


def partition(part, held, reserved, bootstrap):
    n = len(part["stm"])
    expected = 1_000_000 if bootstrap else 500_000
    if (n != expected or part["features"].shape != (n, 32) or part["features"].max() > EMPTY
            or part["stm"].max() > 1 or any(part[k].shape != (n,) for k in ("stm", "score", "result"))
            or (np.any(part["result"] != NO_RESULT) if bootstrap else np.any(part["result"] > 2))):
        raise ValueError("invalid champion shard")
    keep = endpoints.base_mask(part, reserved)
    val = np.zeros(n, dtype=bool)
    val[held] = True
    rows = np.empty(n, dtype=RECORD)
    for k in RECORD.names:
        rows[k] = part[k]
    return rows[keep & ~val], rows[keep & val], int((~keep & val).sum())


def prepare(root, converted):
    paths, hashes = verify(root / "inputs")
    reserved = exclusions(converted)
    # Reproduce split(90M, .01, 1) without allocating a second 89M-element index.
    held = np.sort(np.random.default_rng(1).choice(90_000_000, size=900_000, replace=False))
    result = dict(archive=endpoints.digest(SPEC / "inputs.json"), reserved=len(reserved),
                  earlier=[endpoints.digest(p) for p in EARLIER], excluded_validation=0)
    offset = count = 0
    dest = root / "prepared"
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)
        with ExitStack() as stack:
            files = {k: stack.enter_context((folder / k).open("wb"))
                     for k in ("train", "bootstrap", "independent", "selfplay")}
            for i, path in enumerate(paths):
                if endpoints.digest(path) != hashes[path.name]:
                    raise ValueError(f"damaged shard: {path.name}")
                boot = i < 30
                part = read_shard(path) if boot else read_records(path)
                end = offset + len(part["stm"])
                lo, hi = held.searchsorted([offset, end])
                rows, validation, removed = partition(part, held[lo:hi] - offset, reserved, boot)
                rows.tofile(files["train"])
                group = "bootstrap" if i < 3 else "independent" if boot else "selfplay"
                validation.tofile(files[group])
                result["excluded_validation"] += removed
                count += len(rows)
                offset = end
                if i == 2:
                    result["subset"] = count
                if i == 29:
                    result["bootstrap_train"] = count
                if (i+1) % 25 == 0:
                    print(f"Verified and filtered {i+1} shards", flush=True)
        result["files"] = {k: dict(rows=(folder/k).stat().st_size // RECORD.itemsize,
                                   sha256=endpoints.digest(folder/k)) for k in files}
        result["excluded"] = offset - sum(v["rows"] for v in result["files"].values())
        (folder / "manifest.json").write_text(json.dumps(result, indent=2) + "\n")
        folder.rename(dest)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("state/a16b"))
    parser.add_argument("--converted", type=Path, default=Path("state/a15/endpoints"))
    args = parser.parse_args()
    print(json.dumps(prepare(args.root, args.converted), indent=2))
