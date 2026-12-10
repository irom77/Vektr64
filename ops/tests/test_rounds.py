import hashlib
import json

import pytest

from helpers import A, B, store_with_champion
from vektr_ops import burst, manifest, rounds, runpod, spend
from vektr_ops.builds import BuildFailed
from vektr_ops.store import read_json, write_json

NOW = "2026-12-01T04:00:00Z"
NET = "0123456789abcdef"
ENV = {"RUNPOD_API_KEY": "rk_SECRET", "HF_TOKEN": "hf_SECRET", "VEKTR_AUTO_ROUNDS": "1", "VEKTR_MONTHLY_CAP_USD": "10"}


@pytest.fixture(autouse=True)
def champion_width(monkeypatch):
    """The champion's network is 128 wide unless a test says otherwise; no store or git read."""
    monkeypatch.setattr(rounds.builds, "version_hidden", lambda store, root, version: 128)


def shard(i: int, net: str = NET) -> str:
    return f"selfplay/20261128T{i // 60:02d}{i % 60:02d}00Z-{net}-host-ab{i:03d}.vkd.gz"


def add_shards(store, n: int, net: str = NET) -> list[str]:
    paths = [shard(i, net) for i in range(n)]
    for p in paths:
        store.write_bytes("data", p, b"x")
    return paths


def champion_store(tmp_path, net: str | None = NET):
    store = store_with_champion(tmp_path / "store", A)

    def change(m):
        m.get(A[:12]).net = net

    manifest.update(store, change)
    return store


def put_round(store, **fields):
    r = {"id": "auto-20261129-1", "run": "auto-20261129-1", "status": "rejected", "parent": A[:12],
         "net_parent": NET, "newest_shard": "", "started": "2026-11-29T00:00:00Z", "attempts": 1,
         "net": None, "candidate": None, "reason": None, "ended": "2026-11-29T05:00:00Z"}
    r.update(fields)
    write_json(store, "nets", f"rounds/{r['id']}.json", r, overwrite=True)
    return r


def saved_round(store, id="auto-20261201-1"):
    return read_json(store, "nets", f"rounds/{id}.json")


def due(store, now=NOW, cap=10.0, enabled=True):
    return rounds.not_due(store, manifest.load(store), rounds.load_rounds(store), now, cap, enabled)


class Calls:
    """Fake train and register that record what they were given."""

    def __init__(self, candidate="cand1", error=None):
        self.trained, self.registered = [], []
        self.candidate, self.error = candidate, error

    def train(self, r):
        self.trained.append(dict(r))

    def register(self, r):
        self.registered.append(dict(r))
        if self.error:
            raise self.error
        return self.candidate


def step(store, tmp_path, calls, env=ENV, now=NOW, running=lambda r: False, reap=None):
    reaped = []
    reap = reap or (lambda r: reaped.append(r["run"]))
    step.reaped = reaped
    return rounds.step(store, tmp_path, env, now, train=calls.train, register=calls.register, running=running, reap=reap)


def test_not_due_reasons_in_order(store):
    assert rounds.not_due(store, manifest.Manifest(), [], NOW, 10.0, False) == "automatic rounds are off"
    assert rounds.not_due(store, manifest.Manifest(), [], NOW, None, True) == "no monthly cap is set"
    assert rounds.not_due(store, manifest.Manifest(), [], NOW, 10.0, True) == "there is no champion"
    s = champion_store(store.root.parent, net=None)
    assert due(s) == "the champion has no network"
    s = champion_store(store.root.parent / "b")
    m = manifest.load(s)
    manifest.add_candidate(m, B, NOW)
    manifest.save(s, m)
    assert due(s) == "a test is open"


def test_later_not_due_reasons(tmp_path):
    s = champion_store(tmp_path)
    put_round(s, started="2026-11-30T20:00:00Z", newest_shard="zzz")
    assert due(s) == "the last round started less than a day ago"
    s2 = champion_store(tmp_path / "two")
    add_shards(s2, 7)
    assert due(s2) == "7 of 120 new shards"
    s3 = champion_store(tmp_path / "three")
    add_shards(s3, 120)
    spend.open_entry(s3, "x", "2026-12-01T01:00:00Z", 9.8)
    assert due(s3) == "the month's spend $9.80 plus $2.00 would pass the cap of $10.00"


def test_due_when_120_new_shards_and_room_under_the_cap(tmp_path):
    s = champion_store(tmp_path)
    add_shards(s, 120)
    spend.open_entry(s, "x", "2026-12-01T01:00:00Z", 7.95)
    assert due(s) is None
    assert due(s, enabled=True, cap=10.0, now="2026-12-01T04:00:00Z") is None


def test_a_rejected_round_needs_120_shards_newer_than_its_newest(tmp_path):
    s = champion_store(tmp_path)
    paths = add_shards(s, 130)
    put_round(s, newest_shard=paths[124], net="f" * 16)
    assert due(s) == "5 of 120 new shards"
    # 120 newer ones: due again
    for i in range(130, 245):
        s.write_bytes("data", shard(i), b"x")
    assert due(s) is None


def test_step_starts_a_round_and_calls_train_once(tmp_path):
    s = champion_store(tmp_path)
    paths = add_shards(s, 120)
    calls = Calls()
    line = step(s, tmp_path, calls)
    r = saved_round(s)
    assert r["status"] == "training" and r["attempts"] == 1 and r["run"] == r["id"] == "auto-20261201-1"
    assert r["parent"] == A[:12] and r["net_parent"] == NET and r["newest_shard"] == paths[-1]
    assert r["started"] == NOW and r["net"] is None and r["ended"] is None
    assert len(calls.trained) == 1 and calls.trained[0]["id"] == r["id"]
    assert "auto-20261201-1" in line


def test_no_round_line_names_the_reason(tmp_path):
    s = champion_store(tmp_path)
    assert step(s, tmp_path, Calls()) == "no round: 0 of 120 new shards"


def test_missing_credentials_start_nothing(tmp_path):
    s = champion_store(tmp_path)
    add_shards(s, 120)
    calls = Calls()
    no_key = {k: v for k, v in ENV.items() if k != "RUNPOD_API_KEY"}
    assert step(s, tmp_path, calls, env=no_key) == "no round: RUNPOD_API_KEY is not set"
    no_hf = {k: v for k, v in ENV.items() if k != "HF_TOKEN"}
    assert step(s, tmp_path, calls, env=no_hf) == "no round: HF_TOKEN is not set"
    assert s.list("nets", "rounds/") == [] and calls.trained == []
    only_burst = {**no_hf, "HF_BURST_TOKEN": "hfb_SECRET"}
    assert step(s, tmp_path, calls, env=only_burst).startswith("round ")


def test_round_ids_count_up_within_a_day(tmp_path):
    s = champion_store(tmp_path)
    put_round(s, id="auto-20261201-1", started="2026-11-29T00:00:00Z", newest_shard="")
    assert rounds.new_round_id(s, "2026-12-01T04:00:00Z") == "auto-20261201-2"
    assert rounds.new_round_id(s, "2026-12-02T04:00:00Z") == "auto-20261202-1"
    s2 = champion_store(tmp_path / "empty")
    assert rounds.new_round_id(s2, NOW) == "auto-20261201-1"


def start(tmp_path, **fields):
    s = champion_store(tmp_path)
    put_round(s, id="auto-20261201-1", run="auto-20261201-1", status="training", ended=None,
              started="2026-12-01T00:00:00Z", **fields)
    return s


def test_training_with_a_network_in_the_store_becomes_trained(tmp_path):
    s = start(tmp_path)
    data = b"network bytes"
    s.write_bytes("nets", "runs/auto-20261201-1/net.vknn", data)
    calls = Calls()
    step(s, tmp_path, calls)
    r = saved_round(s)
    assert r["status"] == "trained" and r["net"] == hashlib.sha256(data).hexdigest()[:16]
    assert calls.trained == []


def test_training_without_a_network_retries_once_then_fails(tmp_path):
    s = start(tmp_path)
    calls = Calls()
    step(s, tmp_path, calls)
    r = saved_round(s)
    assert r["attempts"] == 2 and r["status"] == "training" and len(calls.trained) == 1
    assert calls.trained[0]["attempts"] == 2
    step(s, tmp_path, calls)
    r = saved_round(s)
    assert r["status"] == "failed" and r["reason"] == "no network after 2 attempts" and r["ended"] == NOW
    assert len(calls.trained) == 1


def test_a_live_pod_blocks_every_change_while_training(tmp_path):
    # a step killed half-way left the pod alive: nothing changes, no second pod, attempts not counted
    s = start(tmp_path, launched="2026-12-01T03:30:00Z")
    before = s.read_bytes("nets", "rounds/auto-20261201-1.json")
    calls = Calls()
    line = step(s, tmp_path, calls, running=lambda r: True)
    assert line == "round auto-20261201-1: training, the pod is still running"
    assert s.read_bytes("nets", "rounds/auto-20261201-1.json") == before and calls.trained == []


def test_pod_gone_and_network_arrived_is_trained(tmp_path):
    s = start(tmp_path)
    s.write_bytes("nets", "runs/auto-20261201-1/net.vknn", b"n")
    step(s, tmp_path, Calls(), running=lambda r: True)  # the pod may still be listed while it ends
    assert saved_round(s)["status"] == "trained"


def test_pod_gone_and_no_network_is_a_second_attempt(tmp_path):
    s = start(tmp_path)
    calls = Calls()
    step(s, tmp_path, calls, running=lambda r: False)
    assert saved_round(s)["attempts"] == 2 and len(calls.trained) == 1


def test_trained_registers_and_goes_to_gating(tmp_path):
    s = start(tmp_path, net="f" * 16)
    r = saved_round(s)
    r["status"] = "trained"
    write_json(s, "nets", "rounds/auto-20261201-1.json", r, overwrite=True)
    calls = Calls(candidate="cand1")
    step(s, tmp_path, calls)
    r = saved_round(s)
    assert r["status"] == "gating" and r["candidate"] == "cand1" and len(calls.registered) == 1


def test_a_network_that_fails_its_check_fails_the_round_and_registers_nothing(tmp_path):
    s = start(tmp_path, net="f" * 16)
    r = saved_round(s)
    r["status"] = "trained"
    write_json(s, "nets", "rounds/auto-20261201-1.json", r, overwrite=True)
    step(s, tmp_path, Calls(error=BuildFailed("the network check failed")))
    r = saved_round(s)
    assert r["status"] == "failed" and r["reason"] == "the network check failed" and r["ended"] == NOW
    assert manifest.load(s).candidates() == []


def test_another_error_in_register_leaves_the_round_file_alone(tmp_path):
    s = start(tmp_path, net="f" * 16)
    r = saved_round(s)
    r["status"] = "trained"
    write_json(s, "nets", "rounds/auto-20261201-1.json", r, overwrite=True)
    before = s.read_bytes("nets", "rounds/auto-20261201-1.json")
    with pytest.raises(OSError):
        step(s, tmp_path, Calls(error=OSError("disk")))
    assert s.read_bytes("nets", "rounds/auto-20261201-1.json") == before


def test_an_error_in_train_keeps_the_round_as_written_before(tmp_path):
    s = champion_store(tmp_path)
    add_shards(s, 120)

    class Boom(Calls):
        def train(self, r):
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        step(s, tmp_path, Boom())
    r = saved_round(s)
    assert r["status"] == "training" and r["attempts"] == 1


@pytest.mark.parametrize("status,expected", [("champion", "accepted"), ("rejected", "rejected"), ("retired", "accepted")])
def test_gating_follows_the_manifest_to_accepted_or_rejected(tmp_path, status, expected):
    s = start(tmp_path, net="f" * 16, candidate="cand1")
    r = saved_round(s)
    r["status"] = "gating"
    write_json(s, "nets", "rounds/auto-20261201-1.json", r, overwrite=True)

    def change(m):
        m.versions.append(manifest.Version(id="cand1", engine_commit=B, status="candidate"))

    manifest.update(s, change)
    line = step(s, tmp_path, Calls())
    assert saved_round(s)["status"] == "gating" and line == "round auto-20261201-1: gating, 0 games so far"

    def settle(m):
        m.get("cand1").status = status

    manifest.update(s, settle)
    step(s, tmp_path, Calls())
    r = saved_round(s)
    assert r["status"] == expected and r["ended"] == NOW


def test_no_second_round_while_one_is_open(tmp_path):
    s = start(tmp_path)
    add_shards(s, 300)
    calls = Calls()
    step(s, tmp_path, calls)  # advances the open round (second attempt), starts nothing
    assert [p for p in s.list("nets", "rounds/")] == ["rounds/auto-20261201-1.json"]


class PodApi:
    RunpodError = runpod.RunpodError

    def __init__(self, pods=(), creates=()):
        self.pods, self.creates, self.calls = list(pods), list(creates), []

    def list_pods(self, key):
        return self.pods

    def create_pod(self, key, body):
        self.calls.append("create")
        answer = self.creates.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def get_pod(self, key, id):
        return None

    def delete_pod(self, key, id):
        self.calls.append("delete")


def pod_root(tmp_path, monkeypatch):
    monkeypatch.setattr(rounds, "origin_main", lambda root: "c" * 40)
    return tmp_path


def test_train_with_pod_does_not_launch_while_the_runs_pod_is_listed(tmp_path, monkeypatch):
    s = start(tmp_path)
    root = pod_root(tmp_path, monkeypatch)
    api = PodApi(pods=[{"id": "p1", "name": "vektr64-auto-20261201-1"}])
    rounds.train_with_pod(s, root, ENV, saved_round(s), api=api, now=NOW)
    assert api.calls == [] and s.list("nets", "spend/") == []


def test_train_with_pod_records_the_spend_and_survives_no_capacity(tmp_path, monkeypatch):
    s = start(tmp_path)
    root = pod_root(tmp_path, monkeypatch)
    api = PodApi(creates=[runpod.RunpodError(400, "no capacity")] * len(burst.GPUS))
    rounds.train_with_pod(s, root, ENV, saved_round(s), api=api, now=NOW)
    (path,) = s.list("nets", "spend/")
    entry = json.loads(s.read_bytes("nets", path))
    assert entry["cost"] == 0.0 and entry["reserved"] == pytest.approx(2.00)
    assert "SECRET" not in json.dumps(entry)


def test_train_with_pod_launches_with_the_burst_token_and_the_main_commit(tmp_path, monkeypatch):
    s = start(tmp_path)
    root = pod_root(tmp_path, monkeypatch)
    seen = {}

    def fake_run_pod(key, bodies, hard_s, **kw):
        seen.update(key=key, body=bodies[0], hard_s=hard_s, finished=kw["finished"])
        return {"pod": "p9", "gpu": "g", "rate": 0.25, "outcome": "gone", "seconds": 3000}

    monkeypatch.setattr(rounds.burst, "run_pod", fake_run_pod)
    env = {**ENV, "HF_BURST_TOKEN": "hfb_SECRET"}
    rounds.train_with_pod(s, root, env, saved_round(s), api=PodApi(), now=NOW)
    body = seen["body"]
    assert body["env"]["HF_TOKEN"] == "hfb_SECRET" and body["env"]["VEKTR_COMMIT"] == "c" * 40
    assert body["name"] == "vektr64-auto-20261201-1" and body["env"]["VEKTR_MINUTES"] == "180"
    assert seen["hard_s"] == burst.hard_limit(180) and callable(seen["finished"])
    (path,) = s.list("nets", "spend/")
    assert json.loads(s.read_bytes("nets", path))["cost"] == 0.21


def test_a_ledger_failure_launches_no_pod(tmp_path, monkeypatch):
    s = start(tmp_path)
    root = pod_root(tmp_path, monkeypatch)

    def broken(*a, **k):
        raise OSError("store down")

    monkeypatch.setattr(rounds.spend, "open_entry", broken)
    api = PodApi(creates=[{"id": "p"}])
    with pytest.raises(OSError):
        rounds.train_with_pod(s, root, ENV, saved_round(s), api=api, now=NOW)
    assert api.calls == []


def test_an_unexpected_error_leaves_the_entry_open_at_its_reserve(tmp_path, monkeypatch):
    s = start(tmp_path)
    root = pod_root(tmp_path, monkeypatch)

    def boom(*a, **k):
        raise KeyError("odd")

    monkeypatch.setattr(rounds.burst, "run_pod", boom)
    with pytest.raises(KeyError):
        rounds.train_with_pod(s, root, ENV, saved_round(s), api=PodApi(), now=NOW)
    (path,) = s.list("nets", "spend/")
    assert "cost" not in json.loads(s.read_bytes("nets", path))
    assert spend.month_total(s, "2026-12") == pytest.approx(2.00)


def put_run_net(s, data=b"netbytes"):
    """The pod's own upload of the trained network and its check; returns the network's hash."""
    s.write_bytes("nets", "runs/auto-20261201-1/net.vknn", data)
    s.write_bytes("nets", "runs/auto-20261201-1/net.check", b"chk")
    return hashlib.sha256(data).hexdigest()[:16]


def test_register_candidate_copies_the_check_builds_and_adds_a_candidate(tmp_path, monkeypatch):
    net = hashlib.sha256(b"netbytes").hexdigest()[:16]
    s = start(tmp_path, net=net)
    put_run_net(s)
    built = {}

    def fake_build(store, root, version):
        built["v"] = version
        return tmp_path / "vektr"

    monkeypatch.setattr(rounds.builds, "build_version", fake_build)
    monkeypatch.setattr(rounds.builds, "netcheck", lambda binary: True)
    r = {**saved_round(s), "net": net}
    cid = rounds.register_candidate(s, tmp_path, r, NOW)
    assert cid == f"{A[:12]}-{net[:8]}" and s.read_bytes("nets", f"nets/{net}.check") == b"chk"
    v = manifest.load(s).get(cid)
    assert v.net == net and v.net_source == "store" and v.engine_commit == A and v.status == "candidate"
    assert built["v"].id == cid


def test_register_candidate_with_a_failed_check_adds_nothing(tmp_path, monkeypatch):
    s = start(tmp_path, net="f" * 16)
    net = put_run_net(s)
    monkeypatch.setattr(rounds.builds, "build_version", lambda store, root, v: tmp_path / "vektr")
    monkeypatch.setattr(rounds.builds, "netcheck", lambda binary: False)
    with pytest.raises(BuildFailed):
        rounds.register_candidate(s, tmp_path, {**saved_round(s), "net": net}, NOW)
    assert manifest.load(s).candidates() == []


def test_an_uncertain_launch_leaves_the_entry_at_its_reserve(tmp_path, monkeypatch):
    s = start(tmp_path)
    root = pod_root(tmp_path, monkeypatch)

    def maybe(*a, **k):
        error = burst.BurstFailed("a pod may be running")
        error.pod_may_exist = True
        raise error

    monkeypatch.setattr(rounds.burst, "run_pod", maybe)
    rounds.train_with_pod(s, root, ENV, saved_round(s), api=PodApi(), now=NOW)
    (path,) = s.list("nets", "spend/")
    assert "cost" not in json.loads(s.read_bytes("nets", path))
    assert spend.month_total(s, "2026-12") == pytest.approx(2.00)


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"VEKTR_AUTO_ROUNDS": "0"}, "automatic rounds are off"),
        ({"VEKTR_MONTHLY_CAP_USD": "nope"}, "no monthly cap is set"),
        ({"RUNPOD_API_KEY": ""}, "RUNPOD_API_KEY is not set"),
        ({"HF_TOKEN": ""}, "HF_TOKEN is not set"),
        ({"VEKTR_MONTHLY_CAP_USD": "0.5"}, "the month's spend $0.00 plus $2.00 would pass the cap of $0.50"),
    ],
)
def test_the_second_attempt_obeys_the_switch_the_cap_and_the_keys(tmp_path, change, reason):
    s = start(tmp_path)
    calls = Calls()
    step(s, tmp_path, calls, env={**ENV, **change})
    r = saved_round(s)
    assert r["status"] == "failed" and r["reason"] == reason and r["ended"] == NOW and r["attempts"] == 1
    assert calls.trained == []


def test_a_switched_off_round_still_follows_a_running_pod_and_a_network(tmp_path):
    off = {**ENV, "VEKTR_AUTO_ROUNDS": "0"}
    s = start(tmp_path)
    assert "still running" in step(s, tmp_path, Calls(), env=off, running=lambda r: True, now="2026-12-01T00:30:00Z")
    assert saved_round(s)["status"] == "training"
    s.write_bytes("nets", "runs/auto-20261201-1/net.vknn", b"n")
    step(s, tmp_path, Calls(), env=off)
    assert saved_round(s)["status"] == "trained"


def test_a_new_round_never_overwrites_an_existing_file(tmp_path, monkeypatch):
    s = champion_store(tmp_path)
    add_shards(s, 120)
    monkeypatch.setattr(rounds, "new_round_id", lambda store, now: "auto-20261201-1")
    put_round(s, id="auto-20261201-1", started="2026-11-01T00:00:00Z", net="f" * 16, newest_shard="")
    # the id is taken by a round that is not open (another step just made and ended it)
    with pytest.raises(FileExistsError):
        step(s, tmp_path, Calls())


def test_a_failed_round_without_a_network_leaves_the_data_available(tmp_path):
    s = champion_store(tmp_path)
    paths = add_shards(s, 130)
    put_round(s, status="failed", newest_shard=paths[-1], net=None, reason="no network after 2 attempts")
    assert due(s) is None
    put_round(s, id="auto-20261128-1", status="rejected", newest_shard=paths[-1], net="f" * 16,
              started="2026-11-28T00:00:00Z")
    assert due(s) == "0 of 120 new shards"


# --- the final review's fixes ---


def test_used_up_to_is_the_newest_shard_of_a_round_that_trained_on_this_network():
    rs = [
        {"net_parent": NET, "net": "a" * 16, "newest_shard": "selfplay/2"},
        {"net_parent": NET, "net": "b" * 16, "newest_shard": "selfplay/5"},
        {"net_parent": NET, "net": None, "newest_shard": "selfplay/9"},
        {"net_parent": "other", "net": "c" * 16, "newest_shard": "selfplay/8"},
    ]
    assert rounds.used_up_to(rs, NET) == "selfplay/5"
    assert rounds.used_up_to(rs, "nobody") == "" and rounds.used_up_to([], NET) == ""
    assert rounds.used_up_to(rs, None) == ""


def test_not_due_and_selfplay_count_the_same_shards(tmp_path, monkeypatch):
    from vektr_ops import selfplay

    s = champion_store(tmp_path)
    paths = add_shards(s, 130)
    put_round(s, newest_shard=paths[124], net="f" * 16)
    after = rounds.used_up_to(rounds.load_rounds(s), NET)
    assert len([p for p in selfplay.shards_for(s, NET) if p > after]) == 5
    assert due(s) == "5 of 120 new shards"


def test_selfplay_generates_after_a_rejected_round_with_120_old_shards(tmp_path, monkeypatch):
    from vektr_ops import selfplay

    monkeypatch.setattr(selfplay, "machine", lambda: (4, 4000))
    monkeypatch.setattr(selfplay, "bot_here", lambda: True)
    monkeypatch.setattr(selfplay, "concurrency", lambda cores, mb, bot, threads=1: 2)
    s = champion_store(tmp_path)
    paths = add_shards(s, 120)
    put_round(s, newest_shard=paths[-1], net="f" * 16)
    made = []
    gen = lambda store, root, *, commit, threads: made.append(1) or "selfplay/x"
    after = rounds.used_up_to(rounds.load_rounds(s), NET)
    assert selfplay.step(s, tmp_path, {}, commit="a" * 40, generate=gen, after=after) is True
    assert selfplay.step(s, tmp_path, {}, commit="a" * 40, generate=gen) is False  # no round: the old rule
    for i in range(120, 240):
        s.write_bytes("data", shard(i), b"x")
    assert selfplay.step(s, tmp_path, {}, commit="a" * 40, generate=gen, after=after) is False
    assert len(made) == 1


# I2: a pod that outlives its limit


LIMIT = burst.hard_limit(rounds.ROUND_MINUTES) + 600


def test_a_pod_under_its_limit_is_waited_for(tmp_path):
    s = start(tmp_path, launched="2026-12-01T03:00:00Z")  # 3600 s ago
    line = step(s, tmp_path, Calls(), running=lambda r: True)
    assert line == "round auto-20261201-1: training, the pod is still running"
    assert step.reaped == []


def test_a_pod_over_its_limit_is_deleted(tmp_path):
    s = start(tmp_path, launched="2026-12-01T00:00:00Z")  # 14400 s ago, more than 13200
    assert 14400 > LIMIT
    line = step(s, tmp_path, Calls(), running=lambda r: True)
    assert line == "round auto-20261201-1: deleted a pod that outlived its limit"
    assert step.reaped == ["auto-20261201-1"] and saved_round(s)["status"] == "training"


def test_a_round_without_launched_uses_started(tmp_path):
    s = start(tmp_path)  # started 00:00, now 04:00
    assert "outlived" in step(s, tmp_path, Calls(), running=lambda r: True)


def test_a_failed_delete_propagates(tmp_path):
    s = start(tmp_path, launched="2026-12-01T00:00:00Z")

    def boom(r):
        raise RuntimeError("delete failed")

    with pytest.raises(RuntimeError, match="delete failed"):
        step(s, tmp_path, Calls(), running=lambda r: True, reap=boom)


def test_after_the_delete_the_next_step_goes_on_to_the_retry(tmp_path):
    s = start(tmp_path, launched="2026-12-01T00:00:00Z")
    step(s, tmp_path, Calls(), running=lambda r: True)
    calls = Calls()
    step(s, tmp_path, calls, running=lambda r: False)
    r = saved_round(s)
    assert r["attempts"] == 2 and len(calls.trained) == 1 and r["launched"] == NOW


def test_launched_is_saved_before_each_train(tmp_path):
    s = champion_store(tmp_path)
    add_shards(s, 120)
    seen = []

    class Look(Calls):
        def train(self, r):
            seen.append(saved_round(s, r["id"])["launched"])

    step(s, tmp_path, Look(), now=NOW)
    assert seen == [NOW]
    step(s, tmp_path, Look(), now="2026-12-01T04:30:00Z")
    assert seen == [NOW, "2026-12-01T04:30:00Z"]


def test_delete_listed_deletes_every_pod_of_the_run_and_only_those():
    deleted = []

    class Api:
        def list_pods(self, key):
            return [{"id": "p1", "name": "vektr64-r1"}, {"id": "p2", "name": "vektr64-r1"}, {"id": "p3", "name": "vektr64-r2"}]

        def delete_pod(self, key, id):
            deleted.append(id)

    rounds.delete_listed("k", "r1", Api())
    assert deleted == ["p1", "p2"]


# I3: a failed launch is not silent


def test_train_with_pod_returns_the_text_of_a_clean_failure(tmp_path, monkeypatch):
    s = start(tmp_path)
    root = pod_root(tmp_path, monkeypatch)
    api = PodApi(creates=[runpod.RunpodError(400, "no capacity")] * len(burst.GPUS))
    text = rounds.train_with_pod(s, root, ENV, saved_round(s), api=api, now=NOW)
    assert text and "no pod started" in text and len(text) <= 300


def test_train_with_pod_returns_nothing_when_a_pod_ran(tmp_path, monkeypatch):
    s = start(tmp_path)
    root = pod_root(tmp_path, monkeypatch)
    monkeypatch.setattr(rounds.burst, "run_pod", lambda *a, **k: {"pod": "p", "gpu": "g", "rate": 0.3, "seconds": 60})
    assert rounds.train_with_pod(s, root, ENV, saved_round(s), api=PodApi(), now=NOW) is None


def test_step_reports_a_failed_launch_and_keeps_the_round_training(tmp_path):
    s = champion_store(tmp_path)
    add_shards(s, 120)

    class Fail(Calls):
        def train(self, r):
            return "no pod started: A: no capacity"

    line = step(s, tmp_path, Fail())
    r = saved_round(s)
    assert line == "round auto-20261201-1: no pod started (attempt 1): no pod started: A: no capacity"
    assert r["status"] == "training" and r["reason"] == "no pod started: A: no capacity"
    line = step(s, tmp_path, Fail(), now="2026-12-01T04:30:00Z")
    assert line.startswith("round auto-20261201-1: no pod started (attempt 2): ")


def test_a_pod_may_exist_failure_carries_the_guidance_and_no_secret(tmp_path, monkeypatch):
    s = champion_store(tmp_path)
    add_shards(s, 120)
    root = pod_root(tmp_path, monkeypatch)
    monkeypatch.setattr(rounds, "runpod", PodApi())  # no real RunPod call, whatever the key

    def maybe(*a, **k):
        error = burst.BurstFailed("the create call failed with rk_SECRET; run `vektr-ops burst --kill` and check the RunPod console")
        error.pod_may_exist = True
        raise error

    monkeypatch.setattr(rounds.burst, "run_pod", maybe)
    line = rounds.step(s, root, ENV, NOW)
    r = saved_round(s)
    assert r["status"] == "training" and "burst --kill" in line and "burst --kill" in r["reason"]
    assert "rk_SECRET" not in line and "rk_SECRET" not in json.dumps(r) and "hf_SECRET" not in json.dumps(r)
    assert "***" in r["reason"]


def test_a_reason_is_kept_to_its_last_500_characters(tmp_path):
    s = start(tmp_path, net="f" * 16)
    r = saved_round(s)
    r["status"] = "trained"
    write_json(s, "nets", "rounds/auto-20261201-1.json", r, overwrite=True)
    step(s, tmp_path, Calls(error=BuildFailed("x" * 2000 + "THE END")))
    reason = saved_round(s)["reason"]
    assert len(reason) == 500 and reason.endswith("THE END")


# M1


def test_register_candidate_writes_the_network_from_the_run(tmp_path, monkeypatch):
    s = start(tmp_path)
    net = put_run_net(s)
    monkeypatch.setattr(rounds.builds, "build_version", lambda store, root, v: tmp_path / "vektr")
    monkeypatch.setattr(rounds.builds, "netcheck", lambda binary: True)
    rounds.register_candidate(s, tmp_path, {**saved_round(s), "net": net}, NOW)
    assert s.read_bytes("nets", f"nets/{net}.vknn") == b"netbytes"
    assert s.read_bytes("nets", f"nets/{net}.check") == b"chk"


def test_register_candidate_refuses_a_network_that_is_not_the_round_s(tmp_path, monkeypatch):
    s = start(tmp_path)
    put_run_net(s)
    monkeypatch.setattr(rounds.builds, "build_version", lambda *a: pytest.fail("built"))
    with pytest.raises(BuildFailed):
        rounds.register_candidate(s, tmp_path, {**saved_round(s), "net": "f" * 16}, NOW)
    assert s.list("nets", "nets/") == [] and manifest.load(s).candidates() == []


def test_register_candidate_without_the_run_s_network_fails_the_build(tmp_path):
    s = start(tmp_path)
    s.write_bytes("nets", "runs/auto-20261201-1/net.check", b"chk")
    with pytest.raises(BuildFailed):
        rounds.register_candidate(s, tmp_path, {**saved_round(s), "net": "f" * 16}, NOW)


# M2


def test_describe_shows_a_failed_round_s_reason_cut_to_120():
    assert rounds.describe({"id": "r", "status": "gating", "reason": "old"}) == "r gating"
    assert rounds.describe({"id": "r", "status": "failed", "reason": None}) == "r failed"
    long = rounds.describe({"id": "r", "status": "failed", "reason": "a\nb " + "x" * 300})
    assert long == "r failed (" + ("a b " + "x" * 300)[:120] + ")"


# M3


def test_a_listing_outage_at_the_start_writes_nothing(tmp_path):
    s = champion_store(tmp_path)
    add_shards(s, 120)

    def down(r):
        raise RuntimeError("runpod down")

    with pytest.raises(RuntimeError):
        step(s, tmp_path, Calls(), running=down)
    assert s.list("nets", "rounds/") == []


def test_a_listed_pod_for_a_fresh_round_starts_nothing(tmp_path):
    s = champion_store(tmp_path)
    add_shards(s, 120)
    calls = Calls()
    line = step(s, tmp_path, calls, running=lambda r: True)
    assert "already listed" in line and s.list("nets", "rounds/") == [] and calls.trained == []


def test_a_new_round_records_and_trains_the_champion_s_width(tmp_path, monkeypatch):
    monkeypatch.setattr(rounds.builds, "version_hidden", lambda store, root, version: 256)
    s = champion_store(tmp_path)
    add_shards(s, 120)
    step(s, tmp_path, Calls())
    assert saved_round(s)["hidden"] == 256
    root = pod_root(tmp_path, monkeypatch)
    seen = {}

    def fake_run_pod(key, bodies, hard_s, **kw):
        seen["bodies"] = bodies
        return {"pod": "p9", "gpu": "g", "rate": 0.25, "outcome": "gone", "seconds": 3000}

    monkeypatch.setattr(rounds.burst, "run_pod", fake_run_pod)
    rounds.train_with_pod(s, root, ENV, saved_round(s), api=PodApi(), now=NOW)
    assert all(b["env"]["VEKTR_HIDDEN"] == "256" for b in seen["bodies"])


def test_no_round_when_the_champion_s_network_cannot_be_read(tmp_path, monkeypatch):
    monkeypatch.setattr(rounds.builds, "version_hidden", lambda store, root, version: None)
    s = champion_store(tmp_path)
    add_shards(s, 120)
    calls = Calls()
    assert step(s, tmp_path, calls) == "no round: the champion's network cannot be read"
    assert s.list("nets", "rounds/") == [] and s.list("nets", "spend/") == [] and calls.trained == []


def test_the_unreadable_network_reason_comes_after_the_cap_and_the_keys(tmp_path, monkeypatch):
    def unread(store, root, version):
        pytest.fail("the store was read although a round was not due")

    monkeypatch.setattr(rounds.builds, "version_hidden", unread)
    s = champion_store(tmp_path)
    assert step(s, tmp_path, Calls()) == "no round: 0 of 120 new shards"
    add_shards(s, 120)
    no_key = {k: v for k, v in ENV.items() if k != "RUNPOD_API_KEY"}
    assert step(s, tmp_path, Calls(), env=no_key) == "no round: RUNPOD_API_KEY is not set"
    spend.open_entry(s, "x", "2026-12-01T01:00:00Z", 9.8)
    assert step(s, tmp_path, Calls()).startswith("no round: the month's spend")


def test_a_width_that_turns_unreadable_between_the_two_reads_starts_nothing(tmp_path, monkeypatch):
    answers = iter([128, None])
    monkeypatch.setattr(rounds.builds, "version_hidden", lambda store, root, version: next(answers))
    s = champion_store(tmp_path)
    add_shards(s, 120)
    calls = Calls()
    assert step(s, tmp_path, calls) == "no round: the champion's network cannot be read"
    assert s.list("nets", "rounds/") == [] and s.list("nets", "spend/") == [] and calls.trained == []


def test_a_round_written_before_this_change_still_trains(tmp_path, monkeypatch):
    s = start(tmp_path, launched="2026-12-01T00:00:00Z")
    assert "hidden" not in saved_round(s)
    root = pod_root(tmp_path, monkeypatch)
    seen = {}

    def fake_run_pod(key, bodies, hard_s, **kw):
        seen["bodies"] = bodies
        return {"pod": "p9", "gpu": "g", "rate": 0.25, "outcome": "gone", "seconds": 3000}

    monkeypatch.setattr(rounds.burst, "run_pod", fake_run_pod)
    monkeypatch.setattr(rounds, "origin_main", lambda r: "c" * 40)
    line = rounds.step(s, root, ENV, NOW, running=lambda r: False, register=None,
                       train=lambda r: rounds.train_with_pod(s, root, ENV, r, api=PodApi(), now=NOW))
    assert "attempt 2" in line
    assert seen["bodies"] and all("VEKTR_HIDDEN" not in b["env"] for b in seen["bodies"])


def test_the_final_failure_keeps_the_last_launch_error(tmp_path):
    s = champion_store(tmp_path)
    add_shards(s, 120)

    class Fail(Calls):
        def train(self, r):
            return "no pod started: A: no capacity"

    step(s, tmp_path, Fail())
    step(s, tmp_path, Fail(), now="2026-12-01T04:30:00Z")
    line = step(s, tmp_path, Fail(), now="2026-12-01T05:00:00Z")
    r = saved_round(s)
    assert r["status"] == "failed"
    assert r["reason"] == "no network after 2 attempts; last: no pod started: A: no capacity"
    assert line == f"round auto-20261201-1: failed, {r['reason']}"


def test_load_rounds_can_skip_broken_files(store):
    put_round(store)
    store.write_bytes("nets", "rounds/a.json", b"{not json")
    store.write_bytes("nets", "rounds/b.json", b"[1, 2]")
    store.write_bytes("nets", "rounds/c.json", b'{"status": "failed"}')
    with pytest.raises(Exception):
        rounds.load_rounds(store)
    assert [r["id"] for r in rounds.load_rounds(store, skip_broken=True)] == ["auto-20261129-1"]


def test_a_second_attempt_whose_pod_ran_does_not_report_the_first_launch_error(tmp_path):
    s = champion_store(tmp_path)
    add_shards(s, 120)
    outcomes = iter(["no pod started: A: no capacity", None])

    class Once(Calls):
        def train(self, r):
            return next(outcomes)

    step(s, tmp_path, Once())
    step(s, tmp_path, Once(), now="2026-12-01T04:30:00Z")
    assert saved_round(s)["reason"] is None
    step(s, tmp_path, Once(), now="2026-12-01T08:00:00Z")
    assert saved_round(s)["reason"] == "no network after 2 attempts"


def test_the_round_unit_outlasts_a_whole_burst():
    # the step that launches a pod waits for it; a unit timeout shorter than that kills the step
    # before it books the cost (auto-20261204-1 was killed at 2h and left its entry at the reserve)
    from pathlib import Path

    unit = (Path(__file__).parents[2] / "deploy" / "vektr64-round.service").read_text()
    value = next(line.split("=", 1)[1].strip() for line in unit.splitlines() if line.startswith("TimeoutStartSec="))
    assert value.endswith("h"), "state the timeout in whole hours"
    assert int(value[:-1]) * 3600 >= burst.hard_limit(rounds.ROUND_MINUTES) + 1800
