"""Time the actual A1.6B optimizer, data sampler, validation and export paths."""

import json
import math
import time
from dataclasses import asdict

import torch

from . import endpoints, train, vknn
from .a16b_data import SPEC


def measure(out, device, data, indices, held, splits, val, targeted, rows, init, meta, started):
    from .a16b import Monitor
    gpu = device == "cuda"
    warmup, steps = (50, 300) if gpu else (2, 10)
    cfg = train.Config(steps=steps, batch=4000, hidden=512, lr=.00003, endpoint_share=.01)
    experiment = dict(probe="gpu" if gpu else "smoke", settings=asdict(cfg), device=device,
                      initial=endpoints.digest(init), prepared=endpoints.digest(SPEC / "prepared.json"))
    times = {}
    def stamp():
        if gpu:
            torch.cuda.synchronize()
        return time.monotonic()

    def on_step(step):
        if step in (warmup, steps):
            times[step] = stamp()

    class TimedMonitor(Monitor):
        interval = steps

        def __call__(self, net, step, lr):
            before = stamp()
            record = super().__call__(net, step, lr)
            times[f"validation_{step}"] = stamp() - before
            if step == 0:
                baseline = json.loads((SPEC / "baseline.json").read_text())
                for name, loss in record["losses"].items():
                    if not math.isclose(loss, baseline["losses"][name], rel_tol=.001):
                        raise ValueError(f"champion validation mismatch: {name}")
            return record

    loaded = stamp()
    result = train._fit(cfg, out, device, data, indices, held, targeted, val, init,
                        json.dumps(experiment, sort_keys=True), experiment, meta["excluded"],
                        monitor=TimedMonitor(out, splits, val, rows, cfg), on_step=on_step)
    finished = stamp()
    if (result["steps"] != steps or result["endpoint_samples"] != steps * 40
            or not math.isfinite(result["train_loss"]) or result["net"] == "88dc106bff3e2904"):
        raise ValueError("benchmark did not complete valid updates")
    net = vknn.read(out / "net.vknn")
    checks = vknn.read_check(out / "net.check")
    if len(checks) != 256 or any(vknn.evaluate(net, fen) != cp for fen, cp in checks):
        raise ValueError("invalid benchmark export")
    seconds = times[steps] - times[warmup]
    report = dict(experiment, torch=str(torch.__version__), cuda=torch.version.cuda,
                  hardware=torch.cuda.get_device_name() if gpu else f"CPU ({torch.get_num_threads()} threads)",
                  peak_allocated_bytes=torch.cuda.max_memory_allocated() if gpu else None,
                  peak_reserved_bytes=torch.cuda.max_memory_reserved() if gpu else None,
                  pool=len(indices), warmup=warmup, measured_steps=steps-warmup,
                  measured_seconds=seconds, positions_per_second=(steps-warmup)*cfg.batch/seconds,
                  validation_seconds=times[f"validation_{steps}"], initial_validation_seconds=times["validation_0"],
                  load_seconds=loaded-started, fit_seconds=finished-loaded, export_checks=len(checks),
                  endpoint_samples=result["endpoint_samples"], base_samples=result["base_samples"],
                  network=result["net"], train_loss=result["train_loss"])
    (out / "benchmark.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps(report), flush=True)
    return report
