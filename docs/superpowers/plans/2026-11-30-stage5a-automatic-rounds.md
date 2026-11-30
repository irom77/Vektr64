# Stage 5a: Automatic Rounds Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The box runs a whole round by itself (burst, candidate, gate, promotion) whenever 120 new self-play shards exist, inside a monthly spend cap the owner sets.

**Architecture:** A version may now carry a network taken from the store instead of the one committed in git, so a network-only candidate needs no commit, branch or push. A small state machine (`rounds.py`), run every 30 minutes by a systemd timer on the box, starts a burst when a round is due, registers the trained network as a candidate, and lets the existing worker gate and promote it. Every burst, manual or automatic, is written to a spend ledger in the store, and an automatic burst is refused when the month's total plus its worst case would pass the cap.

**Tech Stack:** Python 3 (uv, typer, pytest) in `ops/`; systemd units in `deploy/`; no engine or trainer changes.

**Spec:** `docs/superpowers/specs/2026-11-27-vektr64-design.md` (build order item 5, "Burst instances", "The self-improvement loop", "Persistence").

**Scope:** Stage 5 in the design has three independent parts. This plan is the first. The other two get their own plans: 5b search techniques and automated parameter tuning, 5c larger networks.

## Global Constraints

- Secrets (`LICHESS_TOKEN`, `HF_TOKEN`, `HF_BURST_TOKEN`, `RUNPOD_API_KEY`) live only in the git-ignored `.env`. Never print, log, commit or upload them.
- A rented instance is never left running after its job ends or fails. The existing four delete paths in `burst.py` stay as they are.
- Nothing is promoted that has not passed the gate. The round only registers candidates; only `gate.settled` promotes.
- Bursts write only checkpoints and networks. Shards and ledger entries are append-only with unique names.
- Automatic rounds are **off** unless the box's `.env` has both `VEKTR_AUTO_ROUNDS=1` and a positive number in `VEKTR_MONTHLY_CAP_USD`. There is no default cap.
- Exact values: `ROUND_MINUTES = 45`, `NEW_SHARDS = 120` (`selfplay.PER_NET`), `MIN_GAP_S = 86400`, `MAX_ATTEMPTS = 2`, worst case of one burst = `burst.MAX_RATE * burst.hard_limit(ROUND_MINUTES) / 3600` (0.60 × 3900 / 3600 = 0.65 USD).
- Existing manifests and existing version ids (`16df60e265a9`, `5ba3789a5954`, …) keep loading and keep their ids.
- Test commands: `(ulimit -v 6000000; timeout -s KILL 280 uv run --project ops pytest ops/tests -q -p no:cacheprovider)`.
- Work on branch `stage5a-automatic-rounds`. Commit messages end with `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.

## Review Focus

1. **A round that was rejected must not re-burst on the same data.** After a `reject` the champion's network is unchanged and its shard count stays above 120; the next round needs 120 shards newer than the last round's newest shard. (Task 4 test.)
2. **The step is killed half-way** (reboot, timeout) while a pod runs. The next step must find the round in `training`, see whether the network arrived, and never start a second pod for a run whose pod may still be alive. (Task 4 test.)
3. **The cap is misconfigured:** `VEKTR_MONTHLY_CAP_USD` empty, `abc`, `0`, negative or `nan` means off, with a line saying so, never "no limit". (Task 5 test.)
4. **A ledger entry that never got its end** (launcher died) counts at its reserved worst case for the rest of the month, not at zero. (Task 3 test.)
5. **The network file in the store does not match its name** (truncated upload, wrong hash). The build is refused before anything is compiled or registered. (Task 2 test.)

---

### Task 1: A version can name a network from the store

**Files:**
- Modify: `ops/src/vektr_ops/manifest.py`
- Test: `ops/tests/test_manifest.py`

**Interfaces:**
- Produces: `Version.net_source: str | None = None` (`None` = the network committed at `engine_commit`; `"store"` = `nets:nets/<net>.vknn`).
- Produces: `version_id(engine_commit: str, net: str | None = None, net_source: str | None = None) -> str`: `engine_commit[:12]`, or `f"{engine_commit[:12]}-{net[:8]}"` when `net_source == "store"`.
- Produces: `add_candidate(m, engine_commit, now, net=None, net_source=None) -> Version`, looked up by the new id.

- [ ] **Step 1: Write the failing tests**

```python
def test_version_id_is_the_commit_for_a_committed_network():
    assert version_id("5ba3789a5954aaaa", "d68bb16d42047a19") == "5ba3789a5954"

def test_version_id_joins_a_store_network():
    assert version_id("5ba3789a5954aaaa", "0123456789abcdef", "store") == "5ba3789a5954-01234567"

def test_store_candidate_and_commit_candidate_are_different_versions():
    m = Manifest()
    a = add_candidate(m, "5ba3789a5954aaaa", "t", "d68bb16d42047a19")
    b = add_candidate(m, "5ba3789a5954aaaa", "t", "0123456789abcdef", "store")
    assert (a.id, b.id, b.net_source) == ("5ba3789a5954", "5ba3789a5954-01234567", "store")
    assert add_candidate(m, "5ba3789a5954aaaa", "t", "0123456789abcdef", "store") is b

def test_a_manifest_saved_before_net_source_still_loads(store):
    # write a manifest body whose versions have no "net_source" key; load() gives net_source None
```

- [ ] **Step 2: Run them, expect failures** (`pytest ops/tests/test_manifest.py -q`)
- [ ] **Step 3: Implement the field and the two signatures**
- [ ] **Step 4: Run the whole ops suite, expect all passing**
- [ ] **Step 5: Commit** `feat(ops): a version can name a network from the store`

---

### Task 2: Build a version with its store network compiled in

**Files:**
- Modify: `ops/src/vektr_ops/builds.py`, `ops/src/vektr_ops/gate.py` (`step`), `ops/src/vektr_ops/anchors.py` (`anchor_step`), `ops/src/vektr_ops/sync.py` (`follow`, `sync`)
- Test: `ops/tests/test_builds.py`, `ops/tests/test_sync.py`, `ops/tests/test_gate.py`

**Interfaces:**
- Consumes: Task 1's `Version.net_source`, `version_id`.
- Produces: `ensure_build(root, commit, *, id: str | None = None, overlay: tuple[bytes, bytes] | None = None) -> Path`. `id` defaults to `version_id(commit)`; the binary, lock and `.failed` note use `id`. With `overlay=(net, check)`, `compile_into` writes them over `engine/nets/default.vknn` and `engine/nets/default.check` in the scratch export before `cargo build`.
- Produces: `build_version(store: Store, root: Path, version: Version) -> Path`. For `net_source is None` it is `ensure_build(root, version.engine_commit)`. For `"store"`: return `builds/<version.id>/vektr` at once if it exists (no store read); otherwise read `nets:nets/<net>.vknn` and `nets:nets/<net>.check`, raise `BuildFailed` if either is missing or `sha256(net).hexdigest()[:16] != version.net`, then `ensure_build(root, version.engine_commit, id=version.id, overlay=(net, check))`.
- Changes: `gate.step` and `anchors.anchor_step` call `build_version(store, root, version)`; `sync.follow`'s injected `build` is called as `build(store, root, champion)` and `sync(..., build=build_version)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_build_version_for_a_committed_network_builds_the_commit(tmp_path, monkeypatch):
    # ensure_build recorded; called with (root, commit) and no overlay

def test_build_version_fetches_and_overlays_a_store_network(tmp_path, store, monkeypatch):
    # store has nets/<hash>.vknn and .check; ensure_build gets id "<commit12>-<hash8>" and overlay bytes

def test_build_version_refuses_a_network_that_does_not_match_its_name(tmp_path, store):
    # nets/0123456789abcdef.vknn holds other bytes -> BuildFailed mentioning the hash; nothing compiled

def test_build_version_refuses_a_missing_check_file(tmp_path, store):
    # BuildFailed

def test_build_version_does_not_read_the_store_when_the_binary_exists(tmp_path):
    # builds/<id>/vektr present; a store whose read_bytes raises is never called

def test_compile_into_overlays_the_network_before_building(tmp_path, monkeypatch):
    # fake git archive/tar/cargo via subprocess.run; at cargo time scratch/engine/nets/default.vknn == overlay bytes
```

  In `test_sync.py` and `test_gate.py`, adapt the fakes to the new `build(store, root, version)` call and add one test each that a store-network champion or candidate is built through `build_version`.

- [ ] **Step 2: Run them, expect failures**
- [ ] **Step 3: Implement.** `sync.follow` keeps its `champion.net and not netcheck(binary)` check, which now also covers store networks because the check file is compiled in.
- [ ] **Step 4: Run the whole ops suite, expect all passing**
- [ ] **Step 5: Commit** `feat(ops): build a version with its store network compiled in`

---

### Task 3: Spend ledger, and one function that runs a burst unattended

**Files:**
- Create: `ops/src/vektr_ops/spend.py`
- Modify: `ops/src/vektr_ops/burst.py`, `ops/src/vektr_ops/cli.py` (`burst`)
- Test: `ops/tests/test_spend.py` (new), `ops/tests/test_burst.py`, `ops/tests/test_cli.py`

**Interfaces:**
- Produces in `spend.py`:
  - `month_of(now: str) -> str` (`"2026-11-30T04:02:30Z"` → `"2026-11"`).
  - `open_entry(store, run: str, now: str, reserved: float) -> str`: writes `nets:spend/<month>/<run>-<utc compact>.json` = `{"run", "started": now, "reserved": reserved}` and returns the path. No overwrite.
  - `close_entry(store, path: str, *, pod: str, gpu: str, rate: float, seconds: float, ended: str) -> float`: rewrites the entry with those fields and `"cost"` = `rate * seconds / 3600` rounded **up** to the cent; returns the cost.
  - `month_total(store, month: str) -> float`: sum over the month's entries of `cost` when present, else `reserved`. An entry that is not valid JSON counts as `burst.MAX_RATE` for one hour (0.60).
  - `parse_cap(text: str | None) -> float | None`: a finite number greater than 0, else `None`.
- Produces in `burst.py`: `run_pod(key, bodies, hard_s, *, max_rate=MAX_RATE, api=runpod, finished=None, confirm=None, clock=time.monotonic) -> dict` with keys `pod`, `gpu`, `rate`, `outcome` (what `watch` returned, or `"cancelled"`), `seconds` (creation to gone). It launches, calls `confirm(pod, rate)` if given (a falsy answer deletes the pod and returns `"cancelled"`), watches, and always deletes a pod that is not gone, exactly as the CLI does today. `BurstFailed` propagates when no pod started.
- Changes: `cli.burst` calls `run_pod`, wraps it in `open_entry` (reserved = `rate_cap * hard_s / 3600`) before the launch and `close_entry` after, and prints `spent: $<cost> (this month: $<total>)`. When no pod started the entry is closed with `seconds=0`. A ledger write that fails before the launch stops the burst with `error: could not record the spend; not starting a pod`.

- [ ] **Step 1: Write the failing tests**

```python
def test_cost_is_rounded_up_to_the_cent(store):
    p = spend.open_entry(store, "r1", "2026-11-30T04:02:30Z", 0.65)
    assert spend.close_entry(store, p, pod="p", gpu="g", rate=0.25, seconds=3090, ended="…") == 0.22

def test_month_total_counts_an_unclosed_entry_at_its_reserve(store):
    spend.open_entry(store, "r1", "2026-11-30T04:02:30Z", 0.65)   # never closed
    p = spend.open_entry(store, "r2", "2026-11-30T09:00:00Z", 0.65)
    spend.close_entry(store, p, pod="p", gpu="g", rate=0.25, seconds=3090, ended="…")
    assert spend.month_total(store, "2026-11") == pytest.approx(0.87)

def test_month_total_ignores_other_months(store): ...
def test_an_unreadable_entry_counts_as_one_hour_at_the_rate_cap(store): ...

@pytest.mark.parametrize("text", [None, "", "abc", "0", "-3", "nan", "inf"])
def test_parse_cap_off(text):
    assert spend.parse_cap(text) is None

def test_parse_cap_reads_a_number():
    assert spend.parse_cap(" 5 ") == 5.0
```

  In `test_burst.py`: `run_pod` returns rate, outcome and seconds from a fake api and clock; a falsy `confirm` deletes the pod and returns `"cancelled"`; a `watch` that raises still deletes the pod. In `test_cli.py`: the manual burst writes one closed ledger entry; a failing ledger write starts no pod.

- [ ] **Step 2: Run them, expect failures**
- [ ] **Step 3: Implement.** Move the launch/confirm/watch/delete block out of `cli.burst` into `burst.run_pod` without changing its behaviour or its printed lines.
- [ ] **Step 4: Run the whole ops suite, expect all passing**
- [ ] **Step 5: Commit** `feat(ops): spend ledger; one function runs a burst unattended`

---

### Task 4: The round state machine

**Files:**
- Create: `ops/src/vektr_ops/rounds.py`
- Test: `ops/tests/test_rounds.py` (new)

**Interfaces:**
- Consumes: `selfplay.shards_for(store, net)`, `manifest`, `spend`, `builds.build_version`, `builds.netcheck`, `burst.MAX_RATE`, `burst.hard_limit`.
- A round is `nets:rounds/<id>.json`, id `auto-<YYYYMMDD>-<n>` (n from 1, first free): `{"id", "run" (= id), "status", "parent" (champion id at start), "net_parent" (champion's network), "newest_shard", "started", "attempts", "net", "candidate", "reason", "ended"}`. Status is one of `training`, `trained`, `gating`, `accepted`, `rejected`, `failed`. The first three are open.
- Produces:
  - `load_rounds(store) -> list[dict]` sorted by id.
  - `not_due(store, m: Manifest, rounds: list[dict], now: str, cap: float | None, enabled: bool) -> str | None`: the reason no round starts, or `None` when one is due. Checked in this order, with these exact reasons: `"automatic rounds are off"`; `"no monthly cap is set"`; `"there is no champion"`; `"the champion has no network"`; `"a test is open"` (any candidate in the manifest); `"the last round started less than a day ago"`; `"<k> of 120 new shards"` (shards for the champion's network whose path sorts after the newest `newest_shard` of any round with the same `net_parent`; all of them when there is none); `"the month's spend $<total> plus $0.65 would pass the cap of $<cap>"`.
  - `step(store, root, env: dict, now: str, *, train=None, register=None) -> str`: advances the newest open round by one stage, or starts one when `not_due` is `None`, and returns one line for the journal.
    - no open round, not due → returns `"no round: <reason>"`.
    - due → writes the round as `training` with `attempts = 1`, then calls `train(round)`.
    - `training` → if `nets:runs/<run>/net.vknn` exists: record `net` (first 16 hex of its SHA-256) and go to `trained`. Else if `attempts < MAX_ATTEMPTS`: add one to `attempts`, save, call `train(round)` (the same run resumes from its checkpoint). Else `failed`, reason `"no network after 2 attempts"`.
    - `trained` → call `register(round)`; it returns the candidate id → `gating`. `BuildFailed` or a failed network check → `failed` with the reason.
    - `gating` → manifest status of `candidate`: `champion` → `accepted`; `rejected` → `rejected`; `retired` → `accepted`; otherwise stay, returning `"round <id>: gating, <games> games so far"`.
  - `train_with_pod(store, root, env, round, *, api, now) -> None` (the default `train`): refuses to launch when a pod named `vektr64-<run>` is still listed (returns, leaving the round in `training`); otherwise `spend.open_entry`, `burst.run_pod` with `ROUND_MINUTES` and the commit of `origin/main` in the box's checkout, `spend.close_entry`. `BurstFailed` closes the entry with `seconds=0` and is not raised: the next step tries again or fails the round.
  - `register_candidate(store, root, round, now) -> str` (the default `register`): copies `nets:runs/<run>/net.check` to `nets:nets/<net>.check`, builds with `build_version`, runs `builds.netcheck`, then `manifest.update(add_candidate(m, champion.engine_commit, now, net, "store"))` and returns the id. The engine commit is the champion's at registration time.
- Every status change is one `store.write_bytes(..., overwrite=True)` of the round file; `ended` is set on the three closed states.

- [ ] **Step 1: Write the failing tests** (LocalStore from `conftest.py`; `train` and `register` are fakes)

```python
def test_not_due_reasons_in_order(store): ...          # one assertion per reason string above
def test_due_when_120_new_shards_and_room_under_the_cap(store): ...
def test_a_rejected_round_needs_120_shards_newer_than_its_newest(store):
    # 130 shards, round rejected with newest_shard = the 125th -> "5 of 120 new shards"
def test_step_starts_a_round_and_calls_train_once(store, tmp_path): ...
def test_training_with_a_network_in_the_store_becomes_trained(store, tmp_path): ...
def test_training_without_a_network_retries_once_then_fails(store, tmp_path):
    # attempts 1 -> train called, attempts 2; next step -> failed, "no network after 2 attempts"
def test_trained_registers_and_goes_to_gating(store, tmp_path): ...
def test_a_network_that_fails_its_check_fails_the_round_and_registers_nothing(store, tmp_path): ...
def test_gating_follows_the_manifest_to_accepted_or_rejected(store, tmp_path): ...
def test_no_second_round_while_one_is_open(store, tmp_path): ...
def test_train_with_pod_does_not_launch_while_the_runs_pod_is_listed(store, tmp_path):
    # fake api.list_pods returns a pod named "vektr64-auto-20261201-1" -> create_pod never called
def test_train_with_pod_records_the_spend_and_survives_no_capacity(store, tmp_path):
    # BurstFailed -> ledger entry closed with cost 0.0, no exception
def test_round_ids_count_up_within_a_day(store): ...    # auto-20261201-1, then -2
```

- [ ] **Step 2: Run them, expect failures**
- [ ] **Step 3: Implement `rounds.py`**
- [ ] **Step 4: Run the whole ops suite, expect all passing**
- [ ] **Step 5: Commit** `feat(ops): the round state machine`

---

### Task 5: The `round` command, its timer, and what `status` shows

**Files:**
- Modify: `ops/src/vektr_ops/cli.py`, `ops/src/vektr_ops/page.py`, `deploy/install-box.sh`
- Create: `deploy/vektr64-round.service`, `deploy/vektr64-round.timer`
- Test: `ops/tests/test_cli.py`, `ops/tests/test_page.py`

**Interfaces:**
- Consumes: `rounds.step`, `rounds.not_due`, `rounds.load_rounds`, `spend.month_total`, `spend.parse_cap`.
- Produces: `vektr-ops round [--dry-run]`. It takes an exclusive `flock` on `state/round.lock`; when it is held it prints `another round step is running` and exits 0. Without `--dry-run` it prints the line `rounds.step` returns. With `--dry-run` it prints `would start a round` or `no round: <reason>` or the open round's status, and writes nothing and starts nothing. `enabled` is `env.get("VEKTR_AUTO_ROUNDS") == "1"`; the cap is `spend.parse_cap(env.get("VEKTR_MONTHLY_CAP_USD"))`. Exit 0 in every one of these cases; exit 1 only on an unexpected error, printed as `round failed: <Type>: <error>`.
- Produces in `status` (after the self-play line, left out when the store fails):
  - `spend this month: $<total> of $<cap>` or `spend this month: $<total> (no cap set)`.
  - `round: <id> <status>` for the newest round, or `round: none yet`; and `automatic rounds: on` / `off`.
- Produces on the page: one row "Spend this month" and one row "Last round" in the existing summary table.
- `deploy/vektr64-round.service`: `Type=oneshot`, same `User`, `WorkingDirectory`, `EnvironmentFile` and `PATH` as `vektr64-sync.service`, `ExecStart=… vektr-ops round`, `Nice=19`, `MemoryMax=700M`, `TimeoutStartSec=2h`. `deploy/vektr64-round.timer`: `OnBootSec=10min`, `OnUnitActiveSec=30min`, `WantedBy=timers.target`. `install-box.sh` names the timer in its "Background" line.

- [ ] **Step 1: Write the failing tests**

```python
def test_round_dry_run_says_why_not_and_writes_nothing(cli, store): ...
def test_round_is_off_without_the_flag(cli, store):           # "no round: automatic rounds are off"
@pytest.mark.parametrize("cap", ["", "abc", "0", "-1", "nan"])
def test_round_is_off_with_a_bad_cap(cli, store, cap):        # "no round: no monthly cap is set"
def test_round_prints_the_step_line(cli, store, monkeypatch): ...
def test_round_exits_zero_when_another_step_holds_the_lock(cli, tmp_path): ...
def test_status_shows_spend_round_and_switch(cli, store): ...
def test_page_shows_spend_and_last_round(store, tmp_path): ...
```

- [ ] **Step 2: Run them, expect failures**
- [ ] **Step 3: Implement the command, the status lines, the page rows and the two units**
- [ ] **Step 4: Run the whole ops suite, expect all passing; `systemd-analyze verify deploy/vektr64-round.service deploy/vektr64-round.timer` prints no error**
- [ ] **Step 5: Commit** `feat(ops): vektr-ops round, its timer, spend and round in status`

---

### Task 6: `gate <ref>` tests a code change with the champion's network

After an automatic promotion the champion's network is newer than the one committed on `main`, so a code-only branch would otherwise be tested with a stale network and lose.

**Files:**
- Modify: `ops/src/vektr_ops/cli.py` (`gate`), `ops/src/vektr_ops/builds.py`
- Test: `ops/tests/test_cli.py`, `ops/tests/test_builds.py`

**Interfaces:**
- Produces: `builds.changes_net(root: Path, commit: str) -> bool`: true when `git diff --quiet origin/main...<commit> -- engine/nets/default.vknn` exits 1.
- Changes: in `cli.gate`, when the champion has `net_source == "store"` and `changes_net(root, commit)` is false, the candidate is `add_candidate(m, commit, now, champion.net, "store")` and is built with `build_version`; the command prints `testing with the champion's network <net>`. In every other case the behaviour is today's (the commit's own network). The pre-match `netcheck` runs on whichever binary will play.

- [ ] **Step 1: Write the failing tests**

```python
def test_gate_pairs_a_code_only_commit_with_the_champions_store_network(cli, store, monkeypatch):
    # champion net_source "store"; changes_net False -> candidate id "<commit12>-<net8>", net_source "store"
def test_gate_keeps_the_commits_own_network_when_the_commit_changes_it(cli, store, monkeypatch): ...
def test_gate_is_unchanged_when_the_champions_network_is_committed(cli, store, monkeypatch): ...
def test_changes_net_reads_git_diff_exit_status(tmp_path, monkeypatch): ...
```

- [ ] **Step 2: Run them, expect failures**
- [ ] **Step 3: Implement**
- [ ] **Step 4: Run the whole ops suite, expect all passing**
- [ ] **Step 5: Commit** `feat(ops): gate a code change with the champion's network`

---

### Task 7: Documents

**Files:**
- Modify: `docs/runbook.md`, `docs/box.md`, `CLAUDE.md`

- [ ] **Step 1: `docs/runbook.md`, new section "Automatic rounds"** covering: the two `.env` lines that turn it on and the one that turns it off (`VEKTR_AUTO_ROUNDS=0`, no restart needed, the timer reads `.env` each run); what starts a round (the eight conditions, in order); what one costs (worst case $0.65 reserved, about $0.21–0.40 actual); where the ledger is (`nets:spend/<month>/`); what `status` shows; what to do with a `failed` round (read `nets:runs/<run>/burst.log`, nothing else is needed, the next round starts when it is due); that a by-hand round (`burst`, `install-net`, branch, `gate`) still works and counts in the ledger; that `main`'s committed network can fall behind the champion's and how to bring it up (`install-net <run>` on a branch, pull request).
- [ ] **Step 2: `docs/box.md`:** the box now holds `RUNPOD_API_KEY`; the round timer; a network-only version's id looks like `5ba3789a5954-01234567`.
- [ ] **Step 3: `CLAUDE.md`, the spending rule** becomes: "Spending money (RunPod) and changing what the bot plays need the owner's explicit go-ahead each time. The one exception is the automatic round on the box, which spends within the monthly cap the owner set in the box's `.env`."
- [ ] **Step 4: Commit** `docs: automatic rounds`

---

## After the code is merged (by hand, with the owner)

1. **Owner decides the cap.** The box's `.env` gets `RUNPOD_API_KEY=…` and `VEKTR_MONTHLY_CAP_USD=<amount>`; `VEKTR_AUTO_ROUNDS=1` is added last (step 4). Only the box gets these lines: the lock is per machine, so two machines with the switch on could both start a round.
2. Update, in this order, with `VEKTR_AUTO_ROUNDS` still absent: `git pull` on the box and on the laptop (older code fails with a `TypeError` once a store version is in the manifest), `sudo cp deploy/vektr64-round.* /etc/systemd/system/`, `sudo systemctl daemon-reload`, `sudo systemctl enable --now vektr64-round.timer` (this may fire a step at once), restart `vektr64-worker`.
3. `vektr-ops round --dry-run` on the box: read the reason it prints and check it is the expected one (`automatic rounds are off`).
4. Only then add `VEKTR_AUTO_ROUNDS=1` to the box's `.env`.
5. Watch the first automatic round end to end in `journalctl -u vektr64-round` and `vektr-ops status`: pod gone, ledger entry closed, candidate gated, box switched on `accept`.
