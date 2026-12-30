"""Network file format (VKNN v1 and v2), quantised network and the reference integer evaluation."""

import argparse
import hashlib
import os
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .features import DEFAULT_HIDDEN, INPUTS, flip, fen_features

QA = 255
QB = 64
SCALE = 400

MAGIC = b"VKNN"
VERSION = 1
MIN_HIDDEN = 16
MAX_HIDDEN = 1024
MAX_FT = 505
MAX_OUT_W = 127  # Legacy v1 output bound.
OUTPUT_SCALES = (QB, 512, 1024)


def valid_hidden(hidden: int) -> bool:
    """Allowed hidden widths: multiples of 16 from 16 to 1024."""
    return MIN_HIDDEN <= hidden <= MAX_HIDDEN and hidden % 16 == 0


def file_size(hidden: int, qb: int = QB) -> int:
    """Bytes in a network file of this width (197,392 at 128)."""
    if qb not in OUTPUT_SCALES:
        raise ValueError(f"unsupported output scale {qb}")
    return (12 if qb == QB else 16) + INPUTS * hidden * 2 + hidden * 2 + 2 * hidden * 2 + 4


def _check_hidden(hidden: int) -> None:
    if not valid_hidden(hidden):
        raise ValueError(f"unsupported hidden size {hidden}")


@dataclass
class QNet:
    ft_w: np.ndarray  # int16 (768, hidden), feature-major
    ft_b: np.ndarray  # int16 (hidden,)
    out_w: np.ndarray  # int16 (2 * hidden,)
    out_b: int
    qb: int = QB

    @property
    def hidden(self) -> int:
        return len(self.ft_b)


def _validate(net: QNet) -> None:
    h = net.hidden
    _check_hidden(h)
    if net.ft_w.shape != (INPUTS, h) or net.out_w.shape != (2 * h,):
        raise ValueError(f"unsupported hidden size {h}: array shapes disagree")
    if np.abs(net.ft_w.astype(np.int32)).max() > MAX_FT or np.abs(net.ft_b.astype(np.int32)).max() > MAX_FT:
        raise ValueError(f"feature weights outside +-{MAX_FT}")
    if net.qb not in OUTPUT_SCALES:
        raise ValueError(f"unsupported output scale {net.qb}")
    limit = MAX_OUT_W if net.qb == QB else 2 * net.qb - 1
    if np.abs(net.out_w.astype(np.int32)).max() > limit:
        raise ValueError(f"output weights outside +-{limit}")


def write(path: Path, net: QNet) -> None:
    """Write atomically: a temporary file in the same directory, then rename."""
    _validate(net)
    path = Path(path)
    data = b"".join(
        [
            MAGIC,
            struct.pack("<II", VERSION, net.hidden) if net.qb == QB else struct.pack("<III", 2, net.hidden, net.qb),
            net.ft_w.astype("<i2").tobytes(),
            net.ft_b.astype("<i2").tobytes(),
            net.out_w.astype("<i2").tobytes(),
            struct.pack("<i", int(net.out_b)),
        ]
    )
    assert len(data) == file_size(net.hidden, net.qb)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def read(path: Path) -> QNet:
    data = Path(path).read_bytes()
    if len(data) < 12 or data[:4] != MAGIC:
        raise ValueError("not a VKNN file")
    version, hidden = struct.unpack("<II", data[4:12])
    qb, pos = QB, 12
    if version == 2:
        if len(data) < 16:
            raise ValueError("truncated VKNN v2 header")
        qb, pos = struct.unpack_from("<I", data, 12)[0], 16
        if qb not in (512, 1024):
            raise ValueError(f"unsupported v2 output scale {qb}")
    elif version != VERSION:
        raise ValueError(f"unsupported VKNN version {version}")
    _check_hidden(hidden)
    if len(data) != file_size(hidden, qb):
        raise ValueError(f"wrong file length {len(data)}, expected {file_size(hidden, qb)}")
    ft_w = np.frombuffer(data, "<i2", INPUTS * hidden, pos).reshape(INPUTS, hidden).astype(np.int16)
    pos += INPUTS * hidden * 2
    ft_b = np.frombuffer(data, "<i2", hidden, pos).astype(np.int16)
    pos += hidden * 2
    out_w = np.frombuffer(data, "<i2", 2 * hidden, pos).astype(np.int16)
    pos += 2 * hidden * 2
    (out_b,) = struct.unpack("<i", data[pos:])
    net = QNet(ft_w, ft_b, out_w, out_b, qb)
    _validate(net)
    return net


def random_net(seed: int, hidden: int = DEFAULT_HIDDEN) -> QNet:
    _check_hidden(hidden)
    rng = np.random.default_rng(seed)
    ft_w = rng.integers(-64, 65, (INPUTS, hidden)).astype(np.int16)
    ft_b = rng.integers(-64, 65, hidden).astype(np.int16)
    out_w = rng.integers(-127, 128, 2 * hidden).astype(np.int16)
    out_b = int(rng.integers(-20000, 20001))
    return QNet(ft_w, ft_b, out_w, out_b)


def net_hash(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def _div(a: int, b: int) -> int:
    """Integer division truncating toward zero (exact for any size)."""
    q = abs(a) // b
    return q if a >= 0 else -q


def evaluate(net: QNet, fen: str) -> int:
    """Centipawns from the side to move's point of view (not clamped, as in the file spec)."""
    indices, stm = fen_features(fen)
    white = [int(v) for v in net.ft_b]
    black = [int(v) for v in net.ft_b]
    for f in indices:
        w_row = net.ft_w[f].tolist()
        b_row = net.ft_w[flip(f)].tolist()
        white = [a + b for a, b in zip(white, w_row)]
        black = [a + b for a, b in zip(black, b_row)]
    us, them = (white, black) if stm == 0 else (black, white)
    out_w = net.out_w.tolist()
    total = 0
    hidden = net.hidden
    for j in range(hidden):
        total += min(max(us[j], 0), QA) ** 2 * out_w[j]
        total += min(max(them[j], 0), QA) ** 2 * out_w[hidden + j]
    return _div((_div(total, QA) + int(net.out_b)) * SCALE, QA * net.qb)


def check_fens() -> list[str]:
    text = (Path(__file__).parent / "check_fens.txt").read_text()
    return [line for line in text.splitlines() if line]


def write_check(path: Path, net: QNet) -> None:
    lines = [f"{fen};{evaluate(net, fen)}" for fen in check_fens()]
    Path(path).write_text("\n".join(lines) + "\n")


def read_check(path: Path) -> list[tuple[str, int]]:
    out = []
    for line in Path(path).read_text().splitlines():
        if line:
            fen, cp = line.rsplit(";", 1)
            out.append((fen, int(cp)))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(prog="vektr_trainer.vknn")
    sub = parser.add_subparsers(dest="command", required=True)
    rnd = sub.add_parser("random", help="write a seeded random network and its check file")
    rnd.add_argument("--seed", type=int, required=True)
    rnd.add_argument("--out", type=Path, required=True)
    rnd.add_argument("--hidden", type=int, default=DEFAULT_HIDDEN)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    net = random_net(args.seed, args.hidden)
    write(args.out / "default.vknn", net)
    write_check(args.out / "default.check", net)
    print(f"wrote {args.out / 'default.vknn'} ({net_hash(args.out / 'default.vknn')})")


if __name__ == "__main__":
    main()
