"""Local preparation and isolated fixed-step A1.6B experiment batches."""

import argparse
import hashlib
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .store import checked

ROOT = Path("state/a16b")
LOCK = Path(__file__).resolve().parents[3] / "regression/endpoints/a16b/inputs.json"


def restore(token, dest=ROOT, lock=LOCK):
    """Read immutable Hub revisions without creating repositories or publishing files."""
    import urllib.request
    from huggingface_hub import HfApi

    spec = json.loads(lock.read_text())
    try:
        user = HfApi(token=token).whoami()["name"]
    except Exception:
        raise RuntimeError("cannot authenticate to the training archive") from None

    def fetch(item):
        repo, name, sha = item
        checked(repo, name)
        target = dest / "inputs" / ("shards/" + name.replace("/", "__") if repo == "data" else Path(name).name)
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == sha:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        prefix = "datasets/" if repo == "data" else ""
        url = f"https://huggingface.co/{prefix}{user}/vektr64-{repo}/resolve/{spec[repo]['revision']}/{name}"
        for attempt in range(4):
            try:
                request = urllib.request.Request(url)
                request.add_unredirected_header("Authorization", f"Bearer {token}")
                with urllib.request.urlopen(request, timeout=90) as response:
                    content = response.read()
                if hashlib.sha256(content).hexdigest() != sha:
                    raise ValueError(f"archive checksum mismatch: {name}")
                tmp = target.with_suffix(target.suffix + ".part")
                tmp.write_bytes(content)
                tmp.replace(target)
                return
            except OSError:
                if attempt == 3:
                    raise RuntimeError(f"failed to download {name}") from None
                time.sleep(2 ** attempt)

    jobs = [(repo, name, sha) for repo in spec for name, sha in spec[repo]["files"].items()]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, _ in enumerate(pool.map(fetch, jobs), 1):
            if i % 25 == 0 or i == len(jobs):
                print(f"Verified {i}/{len(jobs)} archived files", flush=True)


# The standard watcher allows five minutes after the pod watchdog. Reserve a
# further 15 minutes for creation, polling, termination and disk costs.
LIMIT_S = 80 * 60
RESERVE_USD = 1.0
# The packaged QAT batch reserves an extra ten minutes at the rate ceiling.
QAT_LIMIT = 1200
QAT_RESERVE = 0.30
MONTH_USD = 10.0
PHASES = LOCK.with_name("batches.json")
CONVERTED = Path("state/a15/endpoints")
INPUTS = ("manifest.json", "reserved.npy", "train/positions.npz", "validation/positions.npz")


def plan(phase, winner=None):
    matrix = json.loads(PHASES.read_text())
    if phase in ("screen", "qat"):
        if winner:
            raise ValueError("this phase takes no winner")
    elif phase != "confirm" or winner not in ("B1", "B2", "B3", "B4"):
        raise ValueError("confirmation requires a selected B1–B4 control")
    arms = matrix[phase]
    if winner:
        for cfg in arms.values():
            cfg["lr"] = matrix["screen"][winner]["lr"]
    return dict(phase=phase, winner=winner, arms=arms, steps=2500, batch=4000,
                max_hourly_usd=0.60, reservation_usd=QAT_RESERVE if phase == "qat" else RESERVE_USD,
                watchdog_seconds=QAT_LIMIT if phase == "qat" else LIMIT_S)


def prefix(batch):
    import re
    if not re.fullmatch("[a-z0-9][a-z0-9-]{0,39}", batch):
        raise ValueError("invalid batch name")
    return f"experiments/a16b/{batch}/"


def bodies(batch, commit, token):
    """Use the existing image and termination guards without the production run log trap."""
    import re
    from . import burst
    prefix(batch)
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("expected full commit SHA")
    script = "\n".join([
        burst.BYE, f"(sleep {LIMIT_S}; bye) &", "trap 'bye' EXIT", "set -euo pipefail",
        f"curl -fsSL {burst.REPO_RAW}/{commit}/deploy/a16b.sh -o /tmp/a16b.sh",
        "bash /tmp/a16b.sh",
    ])
    return [dict(name=f"vektr64-a16b-{batch}", image=burst.IMAGE, cloud="SECURE",
                 gpu={"id": gpu, "count": 1}, disk=30,
                 env={"HF_TOKEN": token, "VEKTR_COMMIT": commit, "A16B_BATCH": batch},
                 cmd=["bash", "-c", script])
            for gpu in ("NVIDIA RTX A5000", "NVIDIA GeForce RTX 3090")]


def converted_files(folder):
    spec = json.loads((LOCK.parent.parent / "corpus/conversion.json").read_text())
    if (folder / "manifest.json").read_bytes() != (LOCK.parent.parent / "corpus/conversion.json").read_bytes():
        raise ValueError("wrong endpoint manifest")
    for name in INPUTS[1:]:
        sha = spec["reserved"] if name == "reserved.npy" else spec["splits"][name.split("/")[0]]["sha256"]
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != sha:
            raise ValueError(f"invalid endpoint input {name}")


def launch(store, key, token, batch, commit, phase, winner, approval, monthly_cap,
           *, api=None, converted=CONVERTED):
    from datetime import datetime, timezone
    from . import burst, runpod, spend
    from .store import write_json

    if phase == "qat":
        raise ValueError("use the packaged QAT launcher with its shorter watchdog")
    if approval != RESERVE_USD or not key or not token or not monthly_cap or not 0 < monthly_cap <= MONTH_USD:
        raise ValueError("explicit $1 approval, credentials and a valid monthly cap are required")
    spec = plan(phase, winner)
    requests = bodies(batch, commit, token)
    path = prefix(batch)
    if store.list("nets", path):
        raise FileExistsError(batch)
    converted_files(converted)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if spend.month_total(store, now[:7]) + RESERVE_USD > monthly_cap:
        raise ValueError("insufficient monthly budget")
    write_json(store, "nets", path + "plan.json", dict(spec, commit=commit))
    for name in INPUTS:
        store.write_bytes("nets", path + "inputs/" + name, (converted / name).read_bytes())
    # Charge the conservative reservation even on an ambiguous create or lost connection.
    spend.open_entry(store, f"a16b-{batch}", now, RESERVE_USD)
    if spend.month_total(store, now[:7]) > monthly_cap:
        raise ValueError("monthly budget changed during reservation")

    def authorize(pod_id, rate):
        if not 0 < rate <= spec["max_hourly_usd"]:
            return False
        write_json(store, "nets", path + "authorized.json", {"pod": pod_id, "rate": rate})
        return True

    def finished():
        return "batch ended" if store.read_bytes("nets", path + "status.json") else None

    result = burst.run_pod(key, requests, LIMIT_S, max_rate=spec["max_hourly_usd"],
                           api=api or runpod, finished=finished, confirm=authorize)
    write_json(store, "nets", path + "rental.json", result)
    status = store.read_bytes("nets", path + "status.json")
    if not status or json.loads(status).get("completed") != list(spec["arms"]):
        raise RuntimeError("batch incomplete, inspect isolated artifacts and verify pod termination")
    return result


def arm_archive(folder):
    import io
    import zipfile
    if folder.name not in {name for arms in json.loads(PHASES.read_text()).values() for name in arms}:
        raise ValueError("unexpected experiment arm")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ["checkpoint.pt", "net.vknn", "net.check", "run.json",
                     *(f"validation-{step:04d}.json" for step in range(0, 2501, 250))]:
            archive.write(folder / name, name)
    return buffer.getvalue()


def publish_arm(store, batch, folder):
    store.write_bytes("nets", prefix(batch) + folder.name + ".zip", arm_archive(folder))


def worker(env):
    """Pod entry point. No gate, manifest, production runs or promotion writes."""
    from .store import HubStore, read_json, write_json
    from vektr_trainer import a16b, a16b_data

    batch = env["A16B_BATCH"]
    path = prefix(batch)
    store = HubStore(env["HF_TOKEN"])
    if store.read_bytes("nets", path + "status.json"):
        raise RuntimeError("batch already ended")
    for _ in range(12):
        authorized = read_json(store, "nets", path + "authorized.json")
        if authorized:
            break
        time.sleep(5)
    if not authorized or authorized["pod"] != env["RUNPOD_POD_ID"]:
        raise RuntimeError("unapproved pod")
    completed = []
    try:
        import torch
        spec = read_json(store, "nets", path + "plan.json")
        if spec != dict(plan(spec["phase"], spec["winner"]), commit=env["VEKTR_COMMIT"]):
            raise ValueError("wrong experiment specification")
        if not torch.cuda.is_available() or torch.cuda.get_device_properties(0).total_memory < 22 * 2**30:
            raise RuntimeError("requires a 24 GB class CUDA GPU")
        for name in INPUTS:
            target = CONVERTED / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(store.read_bytes("nets", path + "inputs/" + name))
        converted_files(CONVERTED)
        restore(env["HF_TOKEN"])
        if not (ROOT / "prepared").exists():
            a16b_data.prepare(ROOT, CONVERTED)

        def publish(folder):
            publish_arm(store, batch, folder)
            completed.append(folder.name)

        a16b.run(ROOT, CONVERTED, ROOT / "batches" / batch, spec["phase"], spec["winner"], on_arm=publish)
    finally:
        write_json(store, "nets", path + "status.json", {"completed": completed})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", choices=("plan", "restore", "launch", "worker"), default="plan")
    parser.add_argument("--phase", choices=("screen", "confirm"), default="screen")
    parser.add_argument("--winner")
    parser.add_argument("--batch-id")
    parser.add_argument("--approve-usd", type=float)
    args = parser.parse_args(argv)
    if args.action == "plan":
        print(json.dumps(plan(args.phase, args.winner), indent=2))
        return
    from .botconfig import load_env
    env = load_env(Path("."))
    if args.action == "restore":
        return restore(env["HF_TOKEN"])
    if args.action == "worker":
        return worker(env)
    if not args.batch_id or args.approve_usd != RESERVE_USD:
        parser.error("launch requires --batch-id and --approve-usd 1")
    import subprocess
    from . import spend
    from .cli import is_pushed, resolve_commit
    from .store import HubStore
    commit = resolve_commit(Path("."), "HEAD")
    if (not is_pushed(Path("."), commit) or
            subprocess.check_output(["git", "status", "--porcelain", "--", "trainer", "ops", "deploy", "regression"])):
        raise ValueError("pod code and data must be clean and pushed before launch")
    token = env["HF_BURST_TOKEN"]
    cap = spend.parse_cap(env.get("VEKTR_MONTHLY_CAP_USD", str(MONTH_USD)))
    print(launch(HubStore(env["HF_TOKEN"]), env["RUNPOD_API_KEY"], token, args.batch_id,
                 commit, args.phase, args.winner, args.approve_usd, cap))


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except Exception as error:
        # Provider exceptions can contain credentials. Never print raw network errors.
        raise SystemExit(f"A1.6B {type(error).__name__}. Check inputs, budget and any outstanding pod.") from None
