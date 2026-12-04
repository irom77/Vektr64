"""One training round, unattended: rent a pod to train a network, register it, follow its gate test.

A round is `nets:rounds/<id>.json`. Every status change is one overwrite of that file, so a step
that dies leaves the round in a state the next step understands. Times are UTC strings passed in.
"""

import hashlib
import math
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from vektr_ops import builds, burst, manifest, runpod, spend
from vektr_ops.builds import BuildFailed
from vektr_ops.gate import pooled, test_id
from vektr_ops.selfplay import PER_NET, shards_for
from vektr_ops.store import Store, read_json, write_json

ROUND_MINUTES = 180  # 45 was not enough at width 512 (docs/bench.md)
NEW_SHARDS = PER_NET
MIN_GAP_S = 86400
MAX_ATTEMPTS = 2
OPEN = ("training", "trained", "gating")
PREFIX = "rounds/"
TIME = "%Y-%m-%dT%H:%M:%SZ"


def worst_case() -> float:
    """The most one burst can cost, in USD."""
    return burst.MAX_RATE * burst.hard_limit(ROUND_MINUTES) / 3600


def load_rounds(store: Store, *, skip_broken: bool = False) -> list[dict]:
    """Every round, sorted by id.

    A file that is not a round (bad JSON, not an object, no string id) raises, unless `skip_broken`:
    then it is left out, for readers such as self-play that must not stop over one bad file.
    """
    found = []
    for p in store.list("nets", PREFIX):
        if not p.endswith(".json"):
            continue
        try:
            r = read_json(store, "nets", p)
            if not (isinstance(r, dict) and isinstance(r.get("id"), str)):
                raise ValueError(f"nets:{p} is not a round")
        except ValueError:
            if skip_broken:
                continue
            raise
        found.append(r)
    return sorted(found, key=lambda r: r["id"])


def save_round(store: Store, r: dict, *, new: bool = False) -> None:
    """Write the round file; a new round never replaces an existing file."""
    write_json(store, "nets", f"{PREFIX}{r['id']}.json", r, overwrite=not new)


def new_round_id(store: Store, now: str) -> str:
    """`auto-<YYYYMMDD>-<n>`, n counting up from 1 to the first free one."""
    day = now[:10].replace("-", "")
    taken = set(store.list("nets", f"{PREFIX}auto-{day}-"))
    n = 1
    while f"{PREFIX}auto-{day}-{n}.json" in taken:
        n += 1
    return f"auto-{day}-{n}"


def used_up_to(existing: list[dict], net: str | None) -> str:
    """The newest shard a round that trained on `net`'s data had seen, or "" when there is none."""
    if not net:
        return ""
    return max(
        (
            r.get("newest_shard") or ""
            for r in existing
            if r.get("net_parent") == net and r.get("net")  # a round that never trained used no data
        ),
        default="",
    )


def describe(r: dict) -> str:
    """`<id> <status>`, with a failed round's reason (cut to 120 characters) after it."""
    text = f"{r['id']} {r['status']}"
    if r["status"] == "failed" and r.get("reason"):
        text += f" ({' '.join(str(r['reason']).split())[:120]})"
    return text


def not_due(
    store: Store, m: manifest.Manifest, rounds: list[dict], now: str, cap: float | None, enabled: bool
) -> str | None:
    """Why no round starts now, or None when one is due."""
    if not enabled:
        return "automatic rounds are off"
    if cap is None:
        return "no monthly cap is set"
    champion = m.champion_version()
    if champion is None:
        return "there is no champion"
    if not champion.net:
        return "the champion has no network"
    if m.candidates():
        return "a test is open"
    if rounds:
        last = max(datetime.strptime(r["started"], TIME) for r in rounds)
        if (datetime.strptime(now, TIME) - last).total_seconds() < MIN_GAP_S:
            return "the last round started less than a day ago"
    seen = used_up_to(rounds, champion.net)
    new = [p for p in shards_for(store, champion.net) if p > seen]
    if len(new) < NEW_SHARDS:
        return f"{len(new)} of {NEW_SHARDS} new shards"
    return over_cap(store, now, cap)


def over_cap(store: Store, now: str, cap: float) -> str | None:
    """The sentence for a month that has no room for one more burst, or None."""
    total = spend.month_total(store, spend.month_of(now))
    if not math.isfinite(total) or total + worst_case() > cap:
        return f"the month's spend ${total:.2f} plus ${worst_case():.2f} would pass the cap of ${cap:.2f}"
    return None


def origin_main(root: Path) -> str:
    """The commit of `origin/main` in the checkout: what the pod trains with."""
    done = subprocess.run(["git", "rev-parse", "origin/main"], cwd=root, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError("cannot resolve origin/main in the checkout")
    return done.stdout.strip()


def pod_listed(key: str, run: str, api) -> bool:
    """True while a pod named for the run is listed."""
    name = f"{burst.NAME_PREFIX}{run}"
    return any(p.get("name") == name for p in api.list_pods(key))


def delete_listed(key: str, run: str, api) -> None:
    """Delete every listed pod named for the run; a failed delete raises."""
    name = f"{burst.NAME_PREFIX}{run}"
    for pod in api.list_pods(key):
        if pod.get("name") == name:
            api.delete_pod(key, pod["id"])


def train_with_pod(store: Store, root: Path, env: dict, round: dict, *, api, now: str) -> str | None:
    """Run the round's training on a pod and book what it cost.

    Does nothing while the run's pod is still listed. No pod at all (`BurstFailed`) closes the
    entry at zero and returns; the next step tries again or fails the round. The ledger entry is
    opened before the pod exists; any other error leaves it open, counted at its reserve.
    Returns None when a pod ran, else the (redacted, short) text of why none did.
    """
    key, run = env["RUNPOD_API_KEY"], round["run"]
    if pod_listed(key, run, api):
        return None
    token = env.get("HF_BURST_TOKEN") or env["HF_TOKEN"]
    commit = origin_main(root)
    hard_s = burst.hard_limit(ROUND_MINUTES)
    bodies = [burst.pod_body(run, commit, ROUND_MINUTES, token, gpu, hidden=round.get("hidden")) for gpu in burst.GPUS]
    entry = spend.open_entry(store, run, now, burst.MAX_RATE * hard_s / 3600)
    try:
        result = burst.run_pod(
            key, bodies, hard_s, max_rate=burst.MAX_RATE, api=api, finished=burst.run_state(store, run)
        )
    except burst.BurstFailed as error:
        if not error.pod_may_exist:  # else the entry stays open, at its reserve; the next step looks for the pod
            spend.close_entry(store, entry, pod="", gpu="", rate=0.0, seconds=0, ended=now)
        return burst.redact(str(error), env)[:300]
    spend.close_entry(
        store, entry, pod=result["pod"], gpu=result["gpu"], rate=result["rate"], seconds=result["seconds"], ended=now
    )
    return None


def register_candidate(store: Store, root: Path, round: dict, now: str) -> str:
    """Make the round's network a candidate on the champion's engine; returns the version id."""
    net = round["net"]
    check = store.read_bytes("nets", f"runs/{round['run']}/net.check")
    if check is None:
        raise BuildFailed(f"run {round['run']} has no check file")
    data = store.read_bytes("nets", f"runs/{round['run']}/net.vknn")
    if data is None:
        raise BuildFailed(f"run {round['run']} has no network file")
    if hashlib.sha256(data).hexdigest()[:16] != net:
        raise BuildFailed(f"run {round['run']}'s network is not {net}")
    store.write_bytes("nets", f"nets/{net}.vknn", data, overwrite=True)
    store.write_bytes("nets", f"nets/{net}.check", check, overwrite=True)
    champion = manifest.load(store).champion_version()
    if champion is None:
        raise BuildFailed("there is no champion to build on")
    version = manifest.Version(
        id=manifest.version_id(champion.engine_commit, net, "store"),
        engine_commit=champion.engine_commit,
        net=net,
        net_source="store",
    )
    if not builds.netcheck(builds.build_version(store, root, version)):
        raise BuildFailed("the network check failed")
    return manifest.update(store, lambda m: manifest.add_candidate(m, champion.engine_commit, now, net, "store").id)


def _close(store: Store, r: dict, status: str, now: str, reason: str | None = None) -> None:
    r.update(status=status, ended=now)
    if reason is not None:
        r["reason"] = reason[-500:]
    save_round(store, r)


def _start(store: Store, root: Path, m: manifest.Manifest, now: str) -> dict:
    champion = m.champion_version()
    r = {
        "id": new_round_id(store, now),
        "status": "training",
        "parent": champion.id,
        "net_parent": champion.net,
        "newest_shard": max(shards_for(store, champion.net)),
        "hidden": builds.version_hidden(store, root, champion),
        "started": now,
        "attempts": 1,
        "net": None,
        "candidate": None,
        "reason": None,
        "ended": None,
    }
    r["run"] = r["id"]
    return r


def _trained(store: Store, r: dict, failure: str | None, line: str) -> str:
    """The journal line after a `train` call; a launch that started no pod says why, in the line and the round."""
    if not failure:
        return f"round {r['id']}: {line}"
    attempt = r["attempts"]
    r["reason"] = failure[-500:]
    save_round(store, r)
    return f"round {r['id']}: no pod started (attempt {attempt}): {failure}"


def newest_open(existing: list[dict]) -> dict | None:
    """The newest round that is still open, or None."""
    open_rounds = [r for r in existing if r["status"] in OPEN]
    return open_rounds[-1] if open_rounds else None


def why_not(store: Store, root: Path, m: manifest.Manifest, existing: list[dict], env: dict, now: str) -> str | None:
    """Why no round starts now (the switch, the cap, the schedule, the keys), or None when one will."""
    enabled = env.get("VEKTR_AUTO_ROUNDS") == "1"
    reason = not_due(store, m, existing, now, spend.parse_cap(env.get("VEKTR_MONTHLY_CAP_USD")), enabled)
    if reason is None and not env.get("RUNPOD_API_KEY"):
        reason = "RUNPOD_API_KEY is not set"
    if reason is None and not (env.get("HF_BURST_TOKEN") or env.get("HF_TOKEN")):
        reason = "HF_TOKEN is not set"
    if reason is None and builds.version_hidden(store, root, m.champion_version()) is None:
        reason = "the champion's network cannot be read"  # last: it reads the store
    return reason


def retry_blocked(store: Store, env: dict, now: str) -> str | None:
    """Why a second pod may not start: the switch, the cap, the keys, or the month's room for another burst."""
    cap = spend.parse_cap(env.get("VEKTR_MONTHLY_CAP_USD"))
    if env.get("VEKTR_AUTO_ROUNDS") != "1":
        return "automatic rounds are off"
    if cap is None:
        return "no monthly cap is set"
    if not env.get("RUNPOD_API_KEY"):
        return "RUNPOD_API_KEY is not set"
    if not (env.get("HF_BURST_TOKEN") or env.get("HF_TOKEN")):
        return "HF_TOKEN is not set"
    return over_cap(store, now, cap)


def step(
    store: Store, root: Path, env: dict, now: str, *, train=None, register=None, running=None, reap=None
) -> str:
    """Advance the newest open round by one stage, or start one when due; returns a line for the journal.

    A failure of `train` or `register` other than a failed build leaves the round file as it was
    written before the call and propagates.
    """
    key = env.get("RUNPOD_API_KEY", "")
    train = train or (lambda r: train_with_pod(store, root, env, r, api=runpod, now=now))
    register = register or (lambda r: register_candidate(store, root, r, now))
    running = running or (lambda r: pod_listed(key, r["run"], runpod))
    reap = reap or (lambda r: delete_listed(key, r["run"], runpod))
    existing = load_rounds(store)
    r = newest_open(existing)
    if r is None:
        m = manifest.load(store)
        reason = why_not(store, root, m, existing, env, now)
        if reason is not None:
            return f"no round: {reason}"
        r = _start(store, root, m, now)
        if r["hidden"] is None:  # why_not read it a moment ago; never train a wide champion's successor at 128
            return "no round: the champion's network cannot be read"
        if running(r):  # nothing is written: a listing fault must not use up an attempt
            return f"round {r['id']}: a pod named {burst.NAME_PREFIX}{r['run']} is already listed; nothing started"
        r["launched"] = now
        save_round(store, r, new=True)
        return _trained(store, r, train(r), "started, training (attempt 1)")
    if r["status"] == "training":
        net = store.read_bytes("nets", f"runs/{r['run']}/net.vknn")
        if net is not None:
            r.update(net=hashlib.sha256(net).hexdigest()[:16], status="trained")
            save_round(store, r)
            return f"round {r['id']}: trained, network {r['net']}"
        if running(r):
            launched = datetime.strptime(r.get("launched") or r["started"], TIME)
            if (datetime.strptime(now, TIME) - launched).total_seconds() > burst.hard_limit(ROUND_MINUTES) + 600:
                reap(r)
                return f"round {r['id']}: deleted a pod that outlived its limit"
            return f"round {r['id']}: training, the pod is still running"
        if r["attempts"] < MAX_ATTEMPTS:
            reason = retry_blocked(store, env, now)
            if reason is not None:
                _close(store, r, "failed", now, reason)
                return f"round {r['id']}: failed, {reason}"
            r["attempts"] += 1
            r["launched"] = now
            r["reason"] = None  # the reason, if any, is now this attempt's
            save_round(store, r)
            return _trained(store, r, train(r), f"training again (attempt {r['attempts']})")
        last = f"; last: {r['reason']}" if r.get("reason") else ""  # a launch that started no pod said why
        _close(store, r, "failed", now, f"no network after {MAX_ATTEMPTS} attempts{last}")
        return f"round {r['id']}: failed, {r['reason']}"
    if r["status"] == "trained":
        try:
            candidate = register(r)
        except BuildFailed as error:
            _close(store, r, "failed", now, str(error))
            return f"round {r['id']}: failed, {r['reason']}"
        r.update(candidate=candidate, status="gating")
        save_round(store, r)
        return f"round {r['id']}: gating {candidate}"
    try:
        version = manifest.load(store).get(r["candidate"])
    except KeyError:
        _close(store, r, "failed", now, f"candidate {r['candidate']} is not in the manifest")
        return f"round {r['id']}: failed, {r['reason']}"
    if version.status in ("champion", "retired"):
        _close(store, r, "accepted", now)
        return f"round {r['id']}: accepted"
    if version.status == "rejected":
        _close(store, r, "rejected", now)
        return f"round {r['id']}: rejected"
    _, games = pooled(store, test_id(r["parent"], r["candidate"]))
    return f"round {r['id']}: gating, {games} games so far"
