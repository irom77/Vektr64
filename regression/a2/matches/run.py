"""Offline paired SPRT against the same frozen executable with one option disabled."""

import argparse
import fcntl
import hashlib
import json
import os
import random
import re
import shutil
import sys
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "ops/src"))
from vektr_ops import match, results, stats

STATE = ROOT / "state/a2-matches"
BIN = STATE / "vektr"
BOOK = ROOT / "tools/8moves_v3.pgn"
NET = ROOT / "state/pilot/champ.vknn"  # the champion's network, not the embedded default
NET_SHA = "88dc106bff3e2904a5f87cab19c3e1c06f48eba9721eb06ed4ef07dbdd6d6245"
SWITCHES = ("king_retry", "corr_hist", "capt_hist", "hist_lmr", "adapt_time")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze():
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / "freeze.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pin = STATE / "vektr.sha256"
        if not BIN.exists() and not pin.exists():
            tmp = STATE / "vektr.tmp"
            shutil.copyfile(ROOT / "engine/target/release/vektr", tmp)
            tmp.chmod(0o555)
            tmp.replace(BIN)
        sha = digest(BIN)
        if pin.exists() and pin.read_text().strip() != sha:
            raise SystemExit("Frozen binary hash changed")
        pin.write_text(sha + "\n")
        return sha


def run(switch, smoke, confirm=False):
    adaptive = switch == "adapt_time"
    if adaptive and STATE == ROOT / "state/a2-matches":
        raise SystemExit("Specify a separate --state for adaptive time")
    sha = freeze()
    if digest(NET) != NET_SHA:
        raise SystemExit("Champion network changed")
    name = switch + (".smoke" if smoke else ".confirm" if confirm else "")
    # The confirmation is a separate test: longer games, openings no earlier match used.
    tc, first, seed = ("10+0.1", 4000, 9000) if confirm else ("5+0.05", 0, 2606)
    if adaptive:
        first = 8200 if confirm else 6000
    size, limit = (4, 4) if smoke else (200, 2000)
    jobs = min(
        size,
        10 if adaptive else 16,
        match.concurrency(
            psutil.cpu_count(logical=False) or 1,
            psutil.virtual_memory().available // (1 << 20),
            False,
        ),
    )
    engines = [
        match.Engine(
            label,
            BIN,
            {switch: str(bit), "Threads": "1", "Hash": "16", "EvalFile": str(NET)},
        )
        for label, bit in [("on", 1), ("off", 0)]
    ]
    # Partition a single permutation so independent fastchess seeds cannot repeat openings.
    games = re.split(r"(?m)(?=^\[Event )", BOOK.read_text())[1:]
    random.Random(2606).shuffle(games)
    book_hash = digest(BOOK)
    total = (0, 0, 0, 0, 0)
    with (STATE / (name + ".jsonl")).open("a+") as log:
        fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
        log.seek(0)
        for i, line in enumerate(log):
            row = json.loads(line)
            if (
                row["sha256"],
                row["book"],
                row.get("net"),
                row["batch"],
                sum(row["penta"]),
            ) != (
                sha,
                book_hash,
                NET_SHA,
                i,
                size,
            ):
                raise SystemExit("Binary, book or batch history mismatch")
            if adaptive and row["bad"]:
                raise SystemExit("Bad game in history")
            total = stats.add(total, tuple(row["penta"]))
        while sum(total) < limit and stats.decide(stats.llr(total, 0, 8)) == "continue":
            if digest(BIN) != sha:
                raise SystemExit("Frozen binary hash changed")
            start = sum(total)
            batch = start // size
            work = STATE / name / str(batch)
            work.mkdir(parents=True, exist_ok=True)
            book = work / "openings.pgn"
            offset = start + ((8000 if adaptive else 2000) if smoke else first)
            selected = games[offset : offset + size]
            if len(selected) != size:
                raise SystemExit("Insufficient openings")
            book.write_text("".join(selected))
            result, pgn = match.run_batch(
                ROOT / "tools/fastchess",
                *engines,
                tc=tc,
                book=book,
                pairs=size,
                jobs=jobs,
                seed=seed + batch,
                workdir=work,
                low_priority=False,
                swap=bool(batch % 2),
                fail_fast=adaptive,
            )
            if result.games != 2 * size or (adaptive and result.bad):
                raise SystemExit(f"Incomplete batch, inspect {work}")
            endings = [g.get("Termination", "").lower() for g in results.headers(pgn)]
            times = sum("time" in e for e in endings)
            crashes = sum(
                any(w in e for w in ("crash", "disconnect", "stall", "abandon"))
                for e in endings
            )
            total = stats.add(total, result.penta)
            llr = stats.llr(total, 0, 8)
            decision = stats.decide(llr)
            if decision == "continue" and sum(total) == limit:
                decision = "smoke" if smoke else "cap"
            row = {
                "batch": batch,
                "sha256": sha,
                "book": book_hash,
                "net": NET_SHA,
                "tc": tc,
                "swap": bool(batch % 2),
                "penta": result.penta,
                "time_losses": times,
                "crashes": crashes,
                "bad": result.bad,
                "llr": llr,
                "decision": decision,
            }
            log.write(json.dumps(row) + "\n")
            log.flush()
            os.fsync(log.fileno())
            print(
                f"{name} {sum(total)} pairs LLR {llr:+.3f} {decision} time {times} crashes {crashes}",
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("switch", choices=SWITCHES)
    only = parser.add_mutually_exclusive_group()
    only.add_argument("--smoke", action="store_true")
    only.add_argument("--confirm", action="store_true")
    parser.add_argument("--state", type=Path, default=STATE, help="Experiment directory with its own frozen vektr")
    args = parser.parse_args()
    STATE = args.state.resolve()
    BIN = STATE / "vektr"
    run(args.switch, args.smoke, args.confirm)
