"""Engine binaries built from a given commit, kept side by side in `builds/<id>/`."""

import fcntl
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from vektr_ops.manifest import Version, version_id
from vektr_ops.store import Store

RETRY_AFTER_S = 3600
HIDDEN_ERROR = "--hidden must be a multiple of 16 from 16 to 1024"
BENCH = re.compile(r"^(\d+) nodes (\d+) nps\s*$")


class BuildFailed(Exception):
    """The engine could not be built from the requested commit."""


def parse_bench(line: str) -> tuple[int, int]:
    """Nodes and nodes per second from a `vektr bench` line."""
    match = BENCH.match(line.strip().splitlines()[-1] if line.strip() else "")
    if not match:
        raise ValueError(f"not a bench line: {line!r}")
    return int(match.group(1)), int(match.group(2))


def bench_nps(binary: Path) -> int:
    """Search speed of a build on this machine, from its fixed-depth bench."""
    done = subprocess.run([str(binary), "bench", "8"], capture_output=True, text=True, timeout=600)
    return parse_bench(done.stdout)[1]


def netcheck(binary: Path) -> bool:
    """True when the build's compiled-in network matches its check file.

    The command gets no input: an engine without `netcheck` falls into its UCI loop and is
    ended by the empty stdin (or the time limit), and never prints the ok line.
    """
    try:
        done = subprocess.run(
            [str(binary), "netcheck"], input="", capture_output=True, text=True, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    ok = re.match(r"netcheck ok (\d+) positions", done.stdout)
    return done.returncode == 0 and ok is not None and int(ok.group(1)) > 0


def committed_net(root: Path, commit: str) -> bytes | None:
    """The default network committed at `commit`; None when absent or git cannot be run there."""
    try:
        shown = subprocess.run(
            ["git", "show", f"{commit}:engine/nets/default.vknn"], cwd=root, capture_output=True
        )
    except OSError:
        return None
    return shown.stdout if shown.returncode == 0 else None


def net_hash(root: Path, commit: str) -> str | None:
    """First 16 hex of the SHA-256 of the default network at `commit`; None if it has none."""
    data = committed_net(root, commit)
    return None if data is None else hashlib.sha256(data).hexdigest()[:16]


def valid_hidden(hidden: int) -> bool:
    """True for a hidden width the trainer accepts: a multiple of 16 from 16 to 1024."""
    return 16 <= hidden <= 1024 and hidden % 16 == 0


def net_hidden(data: bytes) -> int | None:
    """The hidden width in a VKNN header (bytes 8..12); None when it is not a VKNN file or the width is not allowed."""
    if len(data) < 12 or data[:4] != b"VKNN":
        return None
    hidden = int.from_bytes(data[8:12], "little")
    return hidden if valid_hidden(hidden) else None


def version_hidden(store: Store, root: Path, version: Version) -> int | None:
    """The hidden width of a version's network; None when the file is absent or unreadable."""
    if version.net_source == "store":
        data = store.read_bytes("nets", f"nets/{version.net}.vknn")
    else:
        data = committed_net(root, version.engine_commit)
    return None if data is None else net_hidden(data)


def commit_hidden(root: Path, commit: str) -> int | None:
    """The hidden width of the default network committed at `commit`; None when absent or unreadable."""
    data = committed_net(root, commit)
    return None if data is None else net_hidden(data)


def changes_net(root: Path, commit: str) -> bool:
    """True when `commit` changes the committed default network relative to origin/main."""
    done = subprocess.run(
        ["git", "diff", "--quiet", f"origin/main...{commit}", "--", "engine/nets/default.vknn"],
        cwd=root, capture_output=True, text=True,
    )
    if done.returncode not in (0, 1):
        raise RuntimeError(f"git diff failed ({done.returncode}): {done.stderr.strip()}")
    return done.returncode == 1


def cargo_errors(output: str, tail: int = 20) -> str:
    """The lines of a failed cargo build worth showing: each error with its location line.

    Without any error line, the last `tail` lines.
    """
    lines = output.splitlines()
    kept = []
    for i, line in enumerate(lines):
        if line.startswith("error"):
            kept.append(line)
            if i + 1 < len(lines) and lines[i + 1].lstrip().startswith("-->"):
                kept.append(lines[i + 1])
    return "\n".join(kept or lines[-tail:])


def ensure_build(
    root: Path, commit: str, *, id: str | None = None, overlay: tuple[bytes, bytes] | None = None
) -> Path:
    """The engine binary for `commit`, building it once from a clean export of that commit.

    `id` names the build (default: the commit's id); `overlay` is a (network, check file) pair
    compiled in place of the committed default network.

    One process builds a given commit at a time, in a scratch directory of its own, so a
    failed or interrupted build never touches a finished binary. A commit that failed to
    build is not tried again for `RETRY_AFTER_S`; the reason is kept in `builds/<id>.failed`.
    """
    builds = Path(root) / "builds"
    id = id or version_id(commit)
    home = builds / id
    binary = home / "vektr"
    if binary.exists():
        return binary
    builds.mkdir(parents=True, exist_ok=True)
    note = builds / f"{id}.failed"
    with open(builds / f"{id}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if binary.exists():  # another process built it while this one waited
            return binary
        if note.exists() and time.time() - note.stat().st_mtime < RETRY_AFTER_S:
            raise BuildFailed(f"failed earlier, not retried yet: {note.read_text()}")
        scratch = Path(tempfile.mkdtemp(dir=builds, prefix=f"{id}.build-"))
        try:
            compile_into(root, commit, scratch, overlay)
            home.mkdir(exist_ok=True)
            temp = home / "vektr.part"
            shutil.copy2(scratch / "engine" / "target" / "release" / "vektr", temp)
            temp.replace(binary)
            note.unlink(missing_ok=True)
            return binary
        except BuildFailed as error:
            note.write_text(str(error)[-2000:])
            raise
        finally:
            shutil.rmtree(scratch, ignore_errors=True)


def compile_into(
    root: Path, commit: str, scratch: Path, overlay: tuple[bytes, bytes] | None = None
) -> None:
    """Export the commit's `engine/` into `scratch` and build it there.

    With `overlay`, the network and check file replace the default ones before the build.
    """
    known = subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=root, capture_output=True)
    if known.returncode != 0:  # promoted elsewhere: this checkout has not fetched it yet
        subprocess.run(["git", "fetch", "--quiet", "origin"], cwd=root, capture_output=True)
    archive = subprocess.run(["git", "archive", commit, "engine"], cwd=root, capture_output=True)
    if archive.returncode != 0:
        raise BuildFailed(archive.stderr.decode(errors="replace").strip())
    unpacked = subprocess.run(["tar", "-x", "-C", str(scratch)], input=archive.stdout, capture_output=True)
    if unpacked.returncode != 0:
        raise BuildFailed(unpacked.stderr.decode(errors="replace").strip())
    if overlay is not None:
        nets = scratch / "engine" / "nets"
        nets.mkdir(parents=True, exist_ok=True)
        (nets / "default.vknn").write_bytes(overlay[0])
        (nets / "default.check").write_bytes(overlay[1])
    built = subprocess.run(  # the export has no repository: the commit for the engine's name comes from here
        ["cargo", "build", "--release"], cwd=scratch / "engine", capture_output=True, text=True,
        env={**os.environ, "VEKTR_COMMIT": commit},
    )
    if built.returncode != 0:
        raise BuildFailed(cargo_errors(built.stdout + built.stderr))


def build_version(store: Store, root: Path, version: Version) -> Path:
    """The engine binary for a version: its commit, with its store network compiled in if it has one.

    A network that does not hash to its name, or has no check file, is refused before any build.
    """
    if version.net_source != "store":
        return ensure_build(root, version.engine_commit)
    binary = Path(root) / "builds" / version.id / "vektr"
    if binary.exists():
        return binary
    net = store.read_bytes("nets", f"nets/{version.net}.vknn")
    check = store.read_bytes("nets", f"nets/{version.net}.check")
    if net is None:
        raise BuildFailed(f"network {version.net} is not in the store")
    if check is None:
        raise BuildFailed(f"network {version.net} has no check file in the store")
    if hashlib.sha256(net).hexdigest()[:16] != version.net:
        raise BuildFailed(f"the stored network does not match its name {version.net}")
    return ensure_build(root, version.engine_commit, id=version.id, overlay=(net, check))
