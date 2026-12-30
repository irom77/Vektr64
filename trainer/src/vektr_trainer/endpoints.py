"""Convert the audited A1.4 splits without applying Lichess capture filters."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from .features import EMPTY, MAX_PIECES, fen_features
from .prep import NO_RESULT, SCORE_CLIP, read_shard, write_shard
from .vknn import SCALE

SPLITS = ("train", "validation", "test")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def board(fen: str) -> tuple[list[int], int]:
    if len(fen.split()) != 6:
        raise ValueError("expected full FEN")
    features, stm = fen_features(fen)
    return features + [EMPTY] * (MAX_PIECES - len(features)), stm


def _convert_split(source, dest, spec, games, reserved):
    if digest(source) != spec["sha256"]:
        raise ValueError(f"{source}: checksum mismatch")
    n = spec["rows"]
    features = np.empty((n, MAX_PIECES), dtype=np.uint16)
    stm = np.empty(n, dtype=np.uint8)
    scores = np.empty(n, dtype=np.int16)
    clipped = count = 0
    with source.open() as stream:
        for i, line in enumerate(stream):
            if i >= n:
                raise ValueError(f"{source}: extra rows")
            row = json.loads(line)
            entry, turn = board(row["fen"])
            end, side = board(row["end"])
            keys = {tuple(entry + [turn]), tuple(end + [side])}
            if row["game"] in games or not reserved.isdisjoint(keys):
                raise ValueError(f"{source}:{i+1}: duplicate game or board")
            games.add(row["game"])
            reserved.update(keys)
            cp = row["target_stm"]
            label = row["verification"]["score"] if "verification" in row else row["ref"]
            sign = (-1) ** len(row["line"])
            if type(cp) is not int or cp != sign * label or (side != turn) != (sign == -1):
                raise ValueError(f"{source}:{i+1}: inconsistent endpoint label")
            features[i], stm[i] = end, side
            scores[i] = max(-SCORE_CLIP, min(SCORE_CLIP, cp))
            clipped += int(abs(cp) > SCORE_CLIP)
            count += 1
    if not count or count != n:
        raise ValueError(f"{source}: expected {n} rows, got {count}")
    write_shard(dest, features, stm, scores, np.full(n, NO_RESULT, dtype=np.uint8))
    return dict(rows=n, clipped=clipped, source_sha256=spec["sha256"], sha256=digest(dest))


def convert(corpus: Path, out: Path) -> dict:
    """Publish all three splits together, with a label-free base-data exclusion list."""
    if out.exists():
        raise FileExistsError(out)
    specs = json.loads((corpus / "manifest.json").read_text())["splits"]
    out.parent.mkdir(parents=True, exist_ok=True)
    games, reserved = set(), set()
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp)
        splits = {}
        for name in SPLITS:
            splits[name] = _convert_split(
                corpus / f"{name}.jsonl", root / name / "positions.npz", specs[name], games, reserved
            )
        keys = root / "reserved.npy"
        np.save(keys, np.asarray(sorted(reserved), dtype=np.uint16))
        info = dict(version=1, scale=SCALE, splits=splits, reserved=digest(keys))
        (root / "manifest.json").write_text(json.dumps(info, indent=2) + "\n")
        root.rename(out)
    return info


def load(root: Path):
    """Only open training and validation labels. Test boards enter as exclusion keys."""
    info = json.loads((root / "manifest.json").read_text())
    if info["version"] != 1 or info["scale"] != SCALE:
        raise ValueError("incompatible endpoint format or scale")
    keys = root / "reserved.npy"
    if digest(keys) != info["reserved"]:
        raise ValueError("endpoint exclusion checksum mismatch")
    reserved = {row.tobytes() for row in np.load(keys)}
    parts = []
    for name in ("train", "validation"):
        path = root / name / "positions.npz"
        spec = info["splits"][name]
        if digest(path) != spec["sha256"]:
            raise ValueError(f"{path}: checksum mismatch")
        part = read_shard(path)
        if len(part["stm"]) != spec["rows"] or np.any(part["result"] != NO_RESULT):
            raise ValueError(f"{path}: invalid endpoint shard")
        parts.append(part)
    return *parts, reserved


def base_mask(data, reserved):
    # Self-play and bootstrap shards can list the same pieces in different orders.
    features = np.sort(data["features"], axis=1)
    keys = np.column_stack((features, data["stm"])).astype(np.uint16, copy=False)
    return np.fromiter((row.tobytes() not in reserved for row in keys), bool, count=len(keys))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(convert(args.corpus, args.out), indent=2))


if __name__ == "__main__":
    main()
