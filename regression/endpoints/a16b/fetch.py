"""Download only verified experiment artifacts from the private experiment directory."""
import argparse
import hashlib
import io
import json
import logging
from pathlib import Path
import tempfile
import zipfile

from vektr_ops import a16b
from vektr_ops.botconfig import load_env
from vektr_ops.store import HubStore


def fetch(store, batch, root=a16b.ROOT):
    prefix = a16b.prefix(batch)
    dest = root / batch
    status = json.loads(store.read_bytes("nets", prefix + "status.json"))
    result = status.get("result", {})
    plan = a16b.plan(result.get("phase", "screen"), result.get("winner"))
    if not status["ok"] or set(result.get("archives", {})) != set(plan["arms"]):
        raise ValueError("incomplete batch")
    if json.loads((dest / "result.json").read_text())["status"] != status:
        raise ValueError("local rental report and archive disagree")
    for name, sha in status["result"]["archives"].items():
        raw = store.read_bytes("nets", prefix + name + ".zip")
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"damaged archive for {name}")
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            folder = Path(tmp)
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                for member in archive.namelist():
                    if Path(member).name != member or member == "..":
                        raise ValueError("invalid archive member")
                    (folder / member).write_bytes(archive.read(member))
            if not (dest / name).exists():
                folder.rename(dest / name)
            else:
                for part in folder.iterdir():
                    if (dest / name / part.name).read_bytes() != part.read_bytes():
                        raise ValueError(f"existing files differ for {name}")
        print(f"Verified {name}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        fetch(HubStore(load_env(Path("."))["HF_TOKEN"]), args.batch)
    except Exception as exc:
        raise SystemExit(f"{type(exc).__name__}: could not verify batch artifacts") from None
