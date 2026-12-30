"""Isolated A1.6B benchmark or five-arm training batch. Default to an offline inspection."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import time
import zipfile

from . import a16b
from .store import read_json, write_json

ROOT = Path(__file__).resolve().parents[3]
GPUS = ("NVIDIA RTX A5000", "NVIDIA GeForce RTX 3090", "NVIDIA A40")
LIMIT = 1800
RATE = 0.60


def bundle(root=ROOT):
    """Whitelist code, pinned manifests and required data. Never include credentials or test labels."""
    paths = [
        "regression/pilot-v1.jsonl", "regression/compensation/positions-v1.jsonl",
        "regression/endpoints/pilot-v1.jsonl", "regression/endpoints/intermediate/positions-v1.jsonl",
        "regression/endpoints/corpus/conversion.json", "regression/endpoints/corpus/validation.jsonl",
    ]
    paths += ["regression/endpoints/a16b/" + n + ".json" for n in ("baseline", "batches", "inputs", "prepared")]
    paths += ["trainer/src/vektr_trainer/" + n + ".py" for n in (
        "__init__", "a16b", "a16b_data", "benchmark", "endpoints", "features", "model",
        "prep", "records", "sampling", "train", "vknn")]
    paths += ["trainer/src/vektr_trainer/check_fens.txt"]
    paths += ["ops/src/vektr_ops/" + n + ".py" for n in ("__init__", "a16b", "a16b_probe", "store")]
    paths += [str(a16b.CONVERTED / name) for name in a16b.INPUTS]
    a16b.converted_files(root / a16b.CONVERTED)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as z:
        for name in paths:
            z.writestr(zipfile.ZipInfo(name), (root / name).read_bytes(), zipfile.ZIP_DEFLATED)
    return output.getvalue()


BOOT = """
import os, hashlib, io, urllib.request, zipfile
req = urllib.request.Request(os.environ["PROBE_URL"])
req.add_unredirected_header("Authorization", "Bearer " + os.environ["HF_TOKEN"])
with urllib.request.urlopen(req, timeout=90) as response:
    data = response.read()
if hashlib.sha256(data).hexdigest() != os.environ["PROBE_SHA"]:
    raise ValueError("bad package checksum")
zipfile.ZipFile(io.BytesIO(data)).extractall()
"""


def bodies(batch, url, sha, token, gpus=GPUS, *, limit=LIMIT):
    from . import burst
    a16b.prefix(batch)
    if not gpus or any(g not in GPUS for g in gpus):
        raise ValueError("unsupported GPU")
    script = "\n".join([
        burst.BYE, f"(sleep {limit}; bye) &", "trap 'bye' EXIT", "set -euo pipefail",
        "mkdir -p /workspace/probe && cd /workspace/probe",
        "export PIP_BREAK_SYSTEM_PACKAGES=1 PIP_DISABLE_PIP_VERSION_CHECK=1",
        "python3 - <<'PYTHON'\n" + BOOT + "\nPYTHON",
        "python3 -m pip install -q 'huggingface_hub>=0.26' 'numpy>=2'",
        "export PYTHONPATH=$PWD/trainer/src:$PWD/ops/src OMP_NUM_THREADS=4",
        "python3 -m vektr_ops.a16b_probe worker",
    ])
    return [dict(name="vektr64-a16b-" + batch, cloud="SECURE", image=burst.IMAGE,
                 gpu={"id": gpu, "count": 1}, disk=30, cmd=["bash", "-c", script],
                 env=dict(HF_TOKEN=token, PROBE_URL=url, PROBE_SHA=sha, A16B_BATCH=batch))
            for gpu in gpus]


def run_batch(runner, out, upload, winner=None, *, qat=False):
    phase = "qat" if qat else ("confirm" if winner else "screen")
    plan = a16b.plan(phase, winner)
    names = iter(plan["arms"])
    arms = {}
    def save(folder):
        name = folder.name
        info = json.loads((folder / "run.json").read_text())
        if next(names, None) != name:
            raise ValueError("unexpected arm")
        total = plan["steps"] * plan["batch"]
        targeted = round(total * plan["arms"][name].get("endpoint_share", 0))
        if (info["steps"] != plan["steps"] or info["base_samples"] != total - targeted
                or info["endpoint_samples"] != targeted):
            raise ValueError(f"incomplete {name}")
        blob = a16b.arm_archive(folder)
        upload(name, blob)
        arms[name] = hashlib.sha256(blob).hexdigest()

    runner.run(a16b.ROOT, a16b.CONVERTED, out, phase, winner=winner, on_arm=save)
    if list(arms) != list(plan["arms"]):
        raise ValueError("incomplete batch")
    return arms


def worker():
    from huggingface_hub import HfApi
    from vektr_trainer import a16b_data, a16b as runner
    import torch
    token = os.environ["HF_TOKEN"]
    api = HfApi(token=token)
    repo = api.whoami()["name"] + "/vektr64-nets"
    path = a16b.prefix(os.environ["A16B_BATCH"])

    def publish(name, obj):
        api.upload_file(repo_id=repo, path_in_repo=path + name + ".json",
                        path_or_fileobj=json.dumps(obj, allow_nan=False).encode())

    def read(name):
        import urllib.request
        url = f"https://huggingface.co/{repo}/resolve/main/{path}{name}.json"
        req = urllib.request.Request(url)
        req.add_unredirected_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
            return None

    for _ in range(12):
        auth = read("authorized")
        if auth:
            break
        time.sleep(5)
    if not auth or auth["pod"] != os.environ["RUNPOD_POD_ID"] or auth["sha"] != os.environ["PROBE_SHA"]:
        raise RuntimeError("wrong rental")
    if read("status"):
        return
    stage = "device"
    try:
        if not torch.cuda.is_available() or torch.cuda.get_device_properties(0).total_memory < 22 * 2**30:
            raise RuntimeError("CUDA device unavailable or too small")
        start = time.monotonic()
        publish("device", {"name": torch.cuda.get_device_name(), "torch": str(torch.__version__)})
        stage = "restore"
        a16b.restore(token)
        loaded = time.monotonic()
        publish("restored", {"seconds": loaded-start})
        stage = "prepare"
        a16b_data.prepare(a16b.ROOT, a16b.CONVERTED)
        prepared = time.monotonic()
        publish("prepared", {"seconds": prepared-loaded})
        winner = auth.get("winner")
        qat = auth.get("qat", False)
        if auth.get("screen") or winner or qat:
            stage = "qat" if qat else ("confirm" if winner else "screen")
            def upload(name, blob):
                for attempt in range(3):
                    try:
                        api.upload_file(repo_id=repo, path_in_repo=path + name + ".zip", path_or_fileobj=blob)
                        return
                    except Exception:
                        if attempt == 2:
                            raise
                        time.sleep(5)
            archives = run_batch(runner, a16b.ROOT / stage, upload, winner, qat=qat)
            publish("status", dict(ok=True, result=dict(archives=archives, hardware=torch.cuda.get_device_name(),
                    torch=str(torch.__version__), peak_allocated_bytes=torch.cuda.max_memory_allocated(),
                    restore_seconds=loaded-start, prepare_seconds=prepared-loaded,
                    phase=stage, winner=winner, batch_seconds=time.monotonic()-prepared)))
            return
        stage = "benchmark"
        out = a16b.ROOT / "gpu"
        result = runner.run(a16b.ROOT, a16b.CONVERTED, out, "screen", probe="gpu")
        result.update(restore_seconds=loaded-start, prepare_seconds=prepared-loaded,
                      validation=json.loads((out / "validation-0300.json").read_text()))
        publish("status", dict(ok=True, result=result))
    except Exception as error:
        import traceback
        frames = [f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(error.__traceback__)]
        publish("status", dict(ok=False, stage=stage, error=type(error).__name__, frames=frames))
        raise


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rent(store, key, token, batch, url, package, cap, approval, gpus, *, api=None, sweep=False, winner=None, qat=False):
    if qat and (sweep or winner is not None):
        raise ValueError("QAT is a separate batch")
    if winner is not None:
        a16b.plan("screen" if sweep else "confirm", winner)
    from . import burst, runpod, spend
    api = api or runpod
    if not key or not token or approval != (a16b.QAT_RESERVE if qat else a16b.RESERVE_USD) or not cap or not 0 < cap <= a16b.MONTH_USD:
        raise ValueError("invalid credentials, approval or cap")
    path = a16b.prefix(batch)
    sha = hashlib.sha256(package).hexdigest()
    limit = a16b.QAT_LIMIT if qat else LIMIT
    requests = bodies(batch, url, sha, token, gpus, limit=limit)
    if store.list("nets", path):
        raise FileExistsError(batch)
    month = now()[:7]
    if spend.month_total(store, month) + approval > cap:
        raise ValueError("monthly budget exhausted")
    store.write_bytes("nets", path + "probe.zip", package)
    entry = spend.open_entry(store, "a16b-" + batch, now(), approval)
    if spend.month_total(store, month) > cap:
        raise ValueError("monthly budget changed")

    def confirm(pod_id, rate):
        if not 0 < rate <= RATE:
            return False
        write_json(store, "nets", path + "authorized.json", dict(sha=sha, pod=pod_id, rate=rate, screen=sweep, winner=winner, qat=qat))
        print(f"Authorized {pod_id} at ${rate}/h", flush=True)
        return True

    def finished():
        return "experiment ended" if store.read_bytes("nets", path + "status.json") else None

    start = time.monotonic()
    try:
        rental = burst.run_pod(key, requests, limit, max_rate=RATE, api=api,
                               finished=finished, confirm=confirm)
    except burst.BurstFailed as error:
        if not error.pod_may_exist and error.no_capacity and "above the cap" not in str(error):
            spend.close_entry(store, entry, pod="", gpu="", rate=0, seconds=0, ended=now())
        raise
    pod = rental["pod"]
    for _ in range(6):
        state = api.get_pod(key, pod)
        if state is None or state.get("status") == "TERMINATED":
            break
        api.delete_pod(key, pod)
        time.sleep(5)
    else:
        raise RuntimeError("termination unconfirmed")
    rental["elapsed_s"] = time.monotonic() - start
    rental["estimated_usd"] = spend.close_entry(store, entry, pod=pod, gpu=rental["gpu"],
                                               rate=rental["rate"], seconds=rental["elapsed_s"], ended=now())
    write_json(store, "nets", path + "rental.json", rental)
    status = read_json(store, "nets", path + "status.json")
    return dict(package_sha256=sha, rental=rental, status=status)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", nargs="?", default="preview", choices=["preview", "launch", "worker"])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--confirm", choices=["B1", "B2", "B3", "B4"], help="confirm selected control")
    mode.add_argument("--qat", action="store_true", help="run the four QB64 QAT arms")
    mode.add_argument("--screen", action="store_true", help="run B1–B5 instead of the benchmark")
    parser.add_argument("--batch-id")
    parser.add_argument("--approve-usd", type=float)
    parser.add_argument("--gpu", choices=GPUS, action="append")
    args = parser.parse_args()
    if args.action == "worker":
        return worker()
    package = bundle()
    reserve = a16b.QAT_RESERVE if args.qat else a16b.RESERVE_USD
    if args.action == "preview":
        print(json.dumps(dict(qat=args.qat, screen=args.screen, winner=args.confirm, bytes=len(package), sha256=hashlib.sha256(package).hexdigest(),
                              watchdog=a16b.QAT_LIMIT if args.qat else LIMIT, rate=RATE,
                              reservation_usd=reserve, devices=args.gpu or GPUS)))
        return
    if not args.batch_id or args.approve_usd != reserve:
        parser.error(f"requires a new batch ID and explicit ${reserve} approval")
    from .botconfig import load_env
    from .store import HubStore
    from .spend import parse_cap
    from huggingface_hub import HfApi
    env = load_env(Path("."))
    token = env["HF_BURST_TOKEN"]
    api = HfApi(token=token)
    repo = api.whoami()["name"] + "/vektr64-nets"
    if not api.repo_info(repo).private or HfApi(token=env["HF_TOKEN"]).whoami()["name"] != repo.split("/")[0]:
        raise ValueError("private archive required")
    url = f"https://huggingface.co/{repo}/resolve/main/{a16b.prefix(args.batch_id)}probe.zip"
    cap = parse_cap(env.get("VEKTR_MONTHLY_CAP_USD", "10"))
    dest = a16b.ROOT / args.batch_id
    dest.mkdir(exist_ok=False)
    result = rent(HubStore(env["HF_TOKEN"]), env["RUNPOD_API_KEY"], token, args.batch_id,
                  url, package, cap, args.approve_usd, args.gpu or GPUS, sweep=args.screen, winner=args.confirm, qat=args.qat)
    (dest / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
    if not (result["status"] or {}).get("ok"):
        raise SystemExit(1)


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except Exception as error:
        raise SystemExit(f"{type(error).__name__}: check the experiment store and pod status") from None
