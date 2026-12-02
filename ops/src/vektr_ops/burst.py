"""Burst instances: rent a GPU pod that trains a network and always ends itself.

A pod is deleted by four independent means, so a lost connection or a crashed script cannot
leave one running: the watchdog and the EXIT trap inside the pod, `watch` on the launcher, and
`kill_all` by hand.
"""

import shlex
import time

from vektr_ops import runpod
from vektr_ops.store import Store, StoreUnavailable

IMAGE = "runpod/pytorch:1.0.3-cu1281-torch291-ubuntu2404"
GPUS = ["NVIDIA RTX A4000", "NVIDIA GeForce RTX 3090", "NVIDIA RTX A5000", "NVIDIA GeForce RTX 4090"]
MAX_RATE = 0.60  # USD per hour
SETUP_S = 1200  # allowance for the image pull, clone and dependency install
NAME_PREFIX = "vektr64-"
REPO_RAW = "https://raw.githubusercontent.com/irom77/Vektr64"
DELETE = "bye"
# The pod removes itself. The image's runpodctl may be an older one that only knows `remove pod`,
# so each try goes through both spellings and then the REST API, and whatever they print lands in
# the log. A pod whose command ends without removing itself is restarted by RunPod and bills on.
BYE = (
    "bye() { n=0; while [ $n -lt 3 ]; do n=$((n+1)); "
    '{ runpodctl pod delete "$RUNPOD_POD_ID" && return 0; '
    'runpodctl remove pod "$RUNPOD_POD_ID" && return 0; '
    '[ -n "${RUNPOD_API_KEY:-}" ] && curl -fsS -m 30 -X DELETE '
    '-H "Authorization: Bearer $RUNPOD_API_KEY" '
    f'"{runpod.API}/pods/$RUNPOD_POD_ID" && return 0; '
    "} >> /tmp/burst.log 2>&1; "
    'sleep "${VEKTR_RETRY_S:-10}"; done; return 1; }'
)


class BurstFailed(Exception):
    """No pod could be started, or none within the price cap.

    `pod_may_exist` is True when a pod may be running anyway (an unanswered create call, a pod
    that could not be deleted); the spend of such a burst is not known to be zero.
    """

    pod_may_exist: bool = False
    no_capacity: bool = False  # some GPU had no capacity: trying again later may succeed


def hard_limit(minutes: float) -> int:
    """Seconds after which the pod removes itself, whatever it is doing."""
    return SETUP_S + int(minutes * 60)


LOG = "/tmp/burst.log"
SECRET_NAMES = ("HF_TOKEN", "HF_BURST_TOKEN", "RUNPOD_API_KEY", "LICHESS_TOKEN")

# On a failed exit: best effort, time-bounded, hand the tail of our own output to the store. Nothing
# here may stop the delete that follows: `set +e` comes first, or a failing step would end the trap.
_UPLOAD = (
    'c=$?; set +e; if [ "$c" -ne 0 ] && [ -n "${VEKTR_RUN:-}" ]; then ('
    f"tail -n 200 {LOG}; "
    't="/workspace/Vektr64/state/train/$VEKTR_RUN/trainer.log"; '
    '[ -f "$t" ] && { echo "--- trainer.log"; tail -n 200 "$t"; }; '
    ") > /tmp/burst-tail.log 2>/dev/null; "
    'timeout "${VEKTR_UPLOAD_TIMEOUT:-60}" vektr-ops burst-log --run "$VEKTR_RUN" /tmp/burst-tail.log '
    ">/dev/null 2>&1 || true; fi"
)


def start_cmd(commit: str, hard_s: int) -> list[str]:
    """The container command. The watchdog and the trap are armed before anything can fail.

    The trap uploads a tail of the output when the script failed, then deletes the pod whatever
    the upload did.
    """
    url = f"{REPO_RAW}/{commit}/deploy/burst.sh"
    script = "\n".join(
        [
            BYE,
            f"({'sleep ' + str(hard_s)}; {DELETE}) &",
            f"trap '{_UPLOAD}; {DELETE}' EXIT",
            "set -eu -o pipefail",
            f"{{ curl -fsSL {shlex.quote(url)} -o /tmp/burst.sh; bash /tmp/burst.sh; }} 2>&1 | tee -a {LOG}",
        ]
    )
    return ["bash", "-c", script]


def redact(text: str, env: dict[str, str]) -> str:
    """`text` with the value of every secret in `env` replaced by `***`."""
    for name in SECRET_NAMES:
        value = env.get(name, "")
        if value:
            text = text.replace(value, "***")
    return text


def pod_body(run: str, commit: str, minutes: float, hf_token: str, gpu: str, cloud: str = "SECURE", hidden: int | None = None
) -> dict:
    """The create request. The token travels only in `env`, never in the name or the command."""
    env = {
        "HF_TOKEN": hf_token,
        "VEKTR_RUN": run,
        "VEKTR_MINUTES": str(minutes),
        "VEKTR_COMMIT": commit,
    }
    if hidden is not None:
        env["VEKTR_HIDDEN"] = str(hidden)
    return {
        "name": f"{NAME_PREFIX}{run}",
        "image": IMAGE,
        "gpu": {"id": gpu, "count": 1},
        "cloud": cloud,
        "disk": 20,
        "env": env,
        "cmd": start_cmd(commit, hard_limit(minutes)),
    }


def _ambiguous(key: str, body: dict, gpu: str, error: Exception, api) -> BurstFailed:
    """A create call that may have been accepted: remove any pod named for this run, then fail."""
    removed: list[str] = []
    try:
        for pod in api.list_pods(key):
            if pod.get("name") == body["name"]:
                api.delete_pod(key, pod["id"])
                removed.append(str(pod["id"]))
    except Exception:
        pass  # the guidance below covers a cleanup that did not work
    done = f"; deleted {', '.join(removed)}" if removed else ""
    failed = BurstFailed(
        f"{gpu}: the create call failed ({type(error).__name__}: {error}) and a pod may be running{done}; "
        "run `vektr-ops burst --kill` and check the RunPod console"
    )
    failed.pod_may_exist = True
    return failed


def launch(key: str, bodies: list[dict], *, max_rate: float = MAX_RATE, api=runpod) -> dict:
    """Create the first pod that gets capacity at an acceptable price; returns it.

    No capacity or no access on one GPU (400, 403) moves on to the next; any other refusal
    (no balance, a bad request) stops at once. A pod above `max_rate` is deleted, not used.
    """
    notes: list[str] = []
    capacity = False
    for body in bodies:
        gpu = body["gpu"]["id"]
        try:
            pod = api.create_pod(key, body)
            pod_id = pod["id"]
        except runpod.RunpodError as error:
            if error.status in (400, 403):
                notes.append(f"{gpu}: {error.message}")
                capacity = True
                continue
            if isinstance(error.status, int) and 400 <= error.status < 500:
                raise BurstFailed(f"{gpu}: {error}") from error
            raise _ambiguous(key, body, gpu, error, api) from error
        except Exception as error:
            raise _ambiguous(key, body, gpu, error, api) from error
        cost = pod.get("cost")
        if isinstance(cost, (int, float)) and cost <= max_rate:
            return pod
        try:
            api.delete_pod(key, pod_id)
        except Exception as error:
            failed = BurstFailed(
                f"pod {pod_id} costs {cost} USD/h, above the cap, and could not be deleted ({error}); "
                "run `vektr-ops burst --kill`"
            )
            failed.pod_may_exist = True
            raise failed from error
        notes.append(f"{gpu}: rate {cost} USD/h is above the cap of {max_rate}")
    failed = BurstFailed("no pod started:\n" + "\n".join(notes))
    failed.no_capacity = capacity
    raise failed


def watch(
    key: str,
    pod_id: str,
    hard_s: int,
    *,
    api=runpod,
    sleep=None,
    clock=time.monotonic,
    poll_s: int = 30,
    finished=None,
) -> str:
    """Wait until the pod is gone; delete it if it stops or overstays. Returns what happened.

    `finished()` says why the pod has nothing left to do (its result or its failure log is in the
    store), or None. When it says so on two polls in a row the pod is deleted here, without relying
    on the pod to remove itself; the second poll gives its last uploads time to end.

    A poll that fails or answers nonsense says nothing (status UNKNOWN); the deadline still applies.
    "Gone" (a 404) counts only once a poll has seen the pod, since a new pod may not be listed yet.
    """
    sleep = sleep or time.sleep
    limit = clock() + hard_s + 300
    seen = False
    over = 0
    while True:
        try:
            reason = finished() if finished else None
        except Exception:
            reason = None  # a store that cannot be read says nothing
        over = over + 1 if reason else 0
        if over >= 2:
            api.delete_pod(key, pod_id)
            return f"deleted: {reason}"
        try:
            pod = api.get_pod(key, pod_id)
        except Exception:
            pod = False  # a failed poll
        if isinstance(pod, dict):
            seen = True
        elif pod is None and seen:
            return "gone"
        else:
            pod = {"status": "UNKNOWN"}
        if pod.get("status") == "TERMINATED":
            return "gone"
        status = pod.get("status")
        why = f"status {status}" if status in ("EXITED", "ERROR") else None
        if why is None and clock() >= limit:
            why = f"still there after {hard_s + 300} s"
        if why:
            api.delete_pod(key, pod_id)
            return f"deleted: {why}"
        sleep(poll_s)


def _quiet(text: str, err: bool = False) -> None:
    """The default `say`: nothing."""


def run_pod(
    key: str,
    bodies: list[dict],
    hard_s: int,
    *,
    max_rate: float = MAX_RATE,
    api=runpod,
    finished=None,
    confirm=None,
    clock=time.monotonic,
    say=_quiet,
    wait_s: float = 0,
    retry_s: float = 300,
) -> dict:
    """Launch a pod, wait for it, and make sure it is gone; returns what happened.

    The result has `pod`, `gpu`, `rate`, `outcome` (what `watch` returned, or "cancelled" when
    `confirm(pod, rate)` said no) and `seconds` (creation until the pod was gone). `say(text, err=False)`
    gets the progress lines. `BurstFailed` propagates when no pod started. Whatever goes wrong after
    the pod exists, a pod that is not known to be gone is deleted before the error leaves.

    While no GPU has capacity, the launch is tried again every `retry_s` seconds for up to `wait_s`.
    """
    waited_from = clock()
    while True:
        try:
            pod = launch(key, bodies, max_rate=max_rate, api=api)
            break
        except BurstFailed as error:
            if not error.no_capacity or clock() - waited_from + retry_s > wait_s:
                raise
            say(f"no GPU free; trying again in {retry_s / 60:g} minutes")
            time.sleep(retry_s)
    started = clock()
    pod_id = pod["id"]
    gone = False
    try:
        rate = float(pod["cost"])
        gpu = pod.get("gpu", {}).get("id") or bodies[0]["gpu"]["id"]
        say(f"pod {pod_id}: {gpu}, ${rate:.2f}/h, {bodies[0].get('cloud', '')} cloud")
        say(f"worst case ${rate * hard_s / 3600:.2f} (the pod removes itself after {hard_s // 60} minutes)")
        if confirm is not None and not confirm(pod_id, rate):
            say("cancelled; deleting the pod")
            outcome = "cancelled"
        else:
            outcome = watch(key, pod_id, hard_s, api=api, finished=finished, clock=clock)
            gone = outcome == "gone" or outcome.startswith("deleted")
            say(f"pod {outcome}")
    finally:
        if not gone:
            try:
                api.delete_pod(key, pod_id)
            except Exception as error:
                say(f"WARNING: could not delete pod {pod_id} ({error}); run `vektr-ops burst --kill`", True)
    return {"pod": pod_id, "gpu": gpu, "rate": rate, "outcome": outcome, "seconds": clock() - started}


def run_state(store: Store, run: str):
    """A check for `watch`: has the run's record or its failure log changed in the store since now?

    None when the store cannot be read now.
    """
    paths = {f"runs/{run}/run.json": "the network is in the store", f"runs/{run}/burst.log": "the pod's script failed"}
    try:
        before = {path: store.read_bytes("nets", path) for path in paths}
    except StoreUnavailable:
        return None

    def finished() -> str | None:
        for path, reason in paths.items():
            now = store.read_bytes("nets", path)
            if now is not None and now != before[path]:
                return reason
        return None

    return finished


def kill_all(key: str, *, api=runpod) -> tuple[list[str], list[str]]:
    """Delete every pod this tool created (by name prefix); returns (deleted ids, failures).

    A failed delete does not stop the rest; each failure reads `<id> (<error>)`.
    """
    killed, failed = [], []
    for pod in api.list_pods(key):
        if str(pod.get("name", "")).startswith(NAME_PREFIX):
            try:
                api.delete_pod(key, pod["id"])
            except Exception as error:
                failed.append(f"{pod['id']} ({error})")
            else:
                killed.append(pod["id"])
    return killed, failed
