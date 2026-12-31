# Runbook

The bot runs on `irom-sei` (Ubuntu 24.04, 4 cores / 8 threads, reached over Tailscale at
`100.114.82.19`, user `irom`) from `/home/irom/Vektr64`, as the systemd service `vektr64`.
Things about this machine that are easy to trip over are in `docs/box.md`.

## What was set up (2026-11-27)

- `deploy/install-box.sh` installed Rust (rustup, stable) and `uv`, created the bridge's
  Python environment in `bot/lichess-bot/.venv`, built and tested the engine, and installed
  `/etc/systemd/system/vektr64.service` without enabling it.
- `/home/irom/Vektr64/.env` holds `LICHESS_TOKEN` (mode 600, never in git).
- The Lichess account already carried the BOT title, so no upgrade was run.
- Smoke test: one casual 3+2 game from the box (lichess.org/g3KDGGwq, lost by checkmate to a
  2939-rated bot at move 44). No illegal moves, no engine errors, lowest clock 37 s,
  search depth 8–9 at about 2.7M positions per second.

## Everyday commands (on the box, in `/home/irom/Vektr64`)

```bash
uv run --project ops vektr-ops status      # service state, blitz rating, deviation, game count
uv run --project ops vektr-ops opponents --groups   # results per opponent engine family
sudo systemctl enable --now vektr64        # start rated play, and on every boot
sudo systemctl stop vektr64                # stop now (a game in progress is abandoned)
sudo systemctl disable --now vektr64       # stop and do not start on boot
sudo systemctl restart vektr64             # restart; rebuilds the engine first
journalctl -u vektr64 -f                   # live log
journalctl -u vektr64 --since "1 hour ago" | grep -iE "error|exception|illegal"
ls bot/game_records/                       # one PGN per finished game
```

For status questions asked through the Hermes agent on the box, see [hermes.md](hermes.md).

## All commands

Every `vektr-ops` command, run as `uv run --project ops vektr-ops <command>` in the project
directory. `vektr-ops <command> --help` shows its options. *Effect* says what a command can
change: **reads only**; **writes** files or the store; **plays the bot** (changes what plays on
Lichess); **spends money** (rents a GPU). Add a row here for every new command.

| Command | What it does | Effect | More |
|---|---|---|---|
| `status` | Service state, book and tablebases, champion, open gate, self-play count, spend, round, Lichess rating | reads only | [Everyday commands](#everyday-commands-on-the-box-in-homeiromvektr64) |
| `corpus [DIRECTORY]` | Audit A1.4 train, validation and test splits on a development machine. Add `--binary` and `--net` for trace replay or include `--build ARCHIVE` and a destination to collect or resume | reads by default, build writes caches and dataset | [A1.4 corpus](../regression/endpoints/corpus/README.md) |
| `collection [DIRECTORY]` | Audit 10,000 A1 training examples. Use `--inventory ARCHIVE` for batch counts or `--build ARCHIVE` with a destination, `--binary` and `--net` to build or resume on a development machine | reads by default, build writes caches and dataset | [A1 collection](../regression/endpoints/intermediate/README.md) |
| `endpoints [DIRECTORY]` | Show the saved Experiment A1 results. Use `--binary` with `--net` to replay traces or `--verify` to repeat Stockfish labels. `--build ARCHIVE` creates a fresh sample from match PGNs | reads only by default, build writes a new directory | [Quiescence endpoints](../regression/endpoints/README.md) |
| `compensation [BINARY]` | Show the saved 100-position Experiment A report. Pass a local diagnostic binary for a new run, `--verify` to recheck Stockfish references, or `--compare FILE` to compare reports | reads only, intensive with a binary or verification | [Compensation pilot](../regression/compensation/README.md) |
| `regression BINARY` | Run the 50-position Lichess pilot locally. Use `--compare REPORT` for changes or `--json` to save results via stdout | reads only, CPU intensive | [Regression pilot](../regression/README.md) |
| `opponents` | Past opponents with Vektr64's record and their bio; `--groups` totals per engine family | reads only (`--csv` writes a file) | [Opponents](#opponents-and-engine-families) |
| `round` | One step of the automatic training round, or starts one when due; run by a timer every 30 minutes. `--dry-run` says what it would do | **spends money** (within the monthly cap), **plays the bot** after a passed gate; `--dry-run` reads only | [Automatic rounds](#automatic-rounds) |
| `play` | Builds the engine and plays on Lichess through lichess-bot; the `vektr64` service runs it. `--dry-run` prints the bridge settings | **plays the bot** | [Everyday commands](#everyday-commands-on-the-box-in-homeiromvektr64), [Changing how it plays](#changing-how-it-plays) |
| `sync` | On the box: switches the bot to the manifest's champion, uploads finished game records; run by a timer every 10 minutes | **plays the bot**, writes the store | [Background units](#background-units-on-the-box) |
| `gate <ref>` | Tests a candidate against the champion until the SPRT decides; an accepted candidate becomes champion. `--no-regression` accepts a change that is not worse (bounds -3, +1); `--hash N` gives both engines an N MiB table instead of 16 | **plays the bot** on accept, writes the store | [Changing the engine](#changing-the-engine-every-change-goes-through-the-gate) |
| `reject <id>` | Withdraws an open candidate; its test stops on every machine | writes the store | [Changing the engine](#changing-the-engine-every-change-goes-through-the-gate) |
| `rollback` | Puts the previous champion back; the box switches at its next sync | **plays the bot** | [Changing the engine](#changing-the-engine-every-change-goes-through-the-gate) |
| `promote <id>` | Makes a version champion by hand; needs a passed gate. `--override "<reason>"` promotes a version its gate rejected and keeps the reason in the manifest. `--bootstrap <git-ref>` registers the very first champion | **plays the bot** | [Changing the engine](#changing-the-engine-every-change-goes-through-the-gate) |
| `anchors [id]` | Plays the champion (or a version) against Stockfish at fixed strengths for the anchor rating | writes the store | [Changing the engine](#changing-the-engine-every-change-goes-through-the-gate) |
| `lc0` | Plays the engine in this checkout against Leela Chess Zero here and prints W/D/L and the Elo difference | writes `state/lc0/` | [Playing Lc0](#playing-lc0) |
| `tune <name>` | Proposes search parameters by self-play (SPSA); commits nothing, starts no gate | writes `state/tune/` | [Tuning the numbers](#tuning-the-numbers) |
| `datagen` | Self-play games with the champion's network, uploaded as training shards; the worker runs it | writes the store | [The loop](#the-loop) |
| `prep` | Turns the Lichess evaluation database into training shards (done once) | writes the store | [Training a network](#training-a-network) |
| `train` | Trains a network on this machine | writes the store | [Training a network](#training-a-network) |
| `burst` | Rents a GPU pod that trains a network, uploads it and deletes itself. `--list` and `--kill` manage pods; `--local` runs the pod's script here without RunPod | **spends money** (`--list` reads only) | [Training a network](#training-a-network) |
| `burst-log <file>` | Uploads a failed burst's output with every token masked; the pod's script runs it, not you | writes the store | [Training a network](#training-a-network) |
| `install-net <run>` | Makes a trained network the engine's default, builds and checks it (a commit and a gate follow) | writes `engine/nets/` and the store | [Training a network](#training-a-network), [Larger networks](#larger-networks) |
| `book` | Downloads Lichess broadcast games and builds the bot's opening book bot/book/vektr.bin; the running bot uses a rebuilt book from its next book move | writes state/book/ and bot/book/; **plays the bot** once a book is installed | [Opening book and tablebases](#opening-book-and-tablebases) |
| `page` | Writes the status page to `site/` (or `--out`); the sync timer runs it | writes files | [The status page](#the-status-page) |
| `readme-stats --out DIR` | Writes the README rating chart, next-training badge and bot leaderboard; a daily GitHub workflow runs it | writes files | [README chart and leaderboard](#readme-chart-and-leaderboard) |

Spending money and changing what the bot plays need the owner's go-ahead each time (see
`CLAUDE.md`); the box's automatic rounds are the one exception, within the monthly cap.

## Training a network

For A1.5 on a development machine use the [endpoint trainer guide](../regression/endpoints/corpus/trainer.md).
It covers `vektr_trainer.endpoints` and the fixed-step `vektr_trainer.train` options.
The automated round continues to use its existing time budget.
See [A1.6 matched training](../regression/endpoints/a16/README.md) for the local two-run script and validation comparison.

For [A1.6B](../regression/endpoints/a16b/README.md), the local archive restore,
split preparation and B0 report are separate from paid training. Preview with
`uv run --project ops python -m vektr_ops.a16b plan`. Its explicit launch action
spends money and requires a separately approved reservation for each batch.

For the [A1.6B.6 benchmark](../regression/endpoints/a16b/benchmark.md) use
`uv run --project ops python -m vektr_ops.a16b_probe preview` on a development
machine. Preview is offline. The separate launch action spends money, stages
a private allowlisted package and requires fresh approval.

Use `uv run --project ops python -m vektr_ops.a16b_probe preview --screen` for
the offline [A1.6B.7 screen preview and audit instructions](../regression/endpoints/a16b/screen.md).
The paid screen uses one private package for five arms and requires separate approval.

Use `uv run --project ops python -m vektr_ops.a16b_probe preview --confirm B3`
for the offline [A1.6B.8 confirmation preview](../regression/endpoints/a16b/confirm.md).
The audit reuses the saved B3 control and checks both matched pairs.
Each new paid batch requires separate approval.

The [A1.6C precision sweep](../regression/endpoints/a16c/README.md) runs locally
with the seven saved checkpoints. Use the reproduction commands there on the
development machine. The [A1.6C.5 benchmark](../regression/endpoints/a16c/benchmark.md)
builds the local precision example and compares QB 64, 512 and 1024. It
writes isolated exports under state/a16c. Older engines require VKNN v1.

Read the saved [A2 champion replay and defensive resources](../regression/a2/README.md)
with `cat regression/a2/README.md`. On the development machine only,
`uv run --project ops python regression/a2/investigate.py --jobs 4` repeats
the CPU searches with the pinned inputs listed there. It rewrites the local
reports and caches analysis in `state/a2/`.

Read [A2.3 search traces](../regression/a2/tracing.md) with
`cat regression/a2/tracing.md`. On a development machine build both examples
as documented there, then run
`uv run --project ops python regression/a2/trace_search.py --jobs 4`.
The feature build and raw logs stay in `state/a23/`. Benchmark the ordinary
release binary with tracing disabled.

Read [A2.4 independent replays](../regression/a2/interventions.md) with
`cat regression/a2/interventions.md`. On the development machine use the
build commands there, then run `uv run --project ops python regression/a2/interventions.py --jobs 6`,
followed by `check_moves.py` and `leaves.py` in the same directory.
These replace the local reports and cache diagnostics under `state/a24/`.

Read [A2.5 decision and reproduction](../regression/a2/assessment.md) with
`cat regression/a2/assessment.md`. On the development machine follow the
linked commands to build the offline example, run paired searches and score
moves. To regenerate the case tables from saved reports alone, run
`uv run --project ops python regression/a2/assess.py`.

Read [A2.6A quiescence diagnostics](../regression/a2/quiescence/README.md)
with `cat regression/a2/quiescence/README.md`. Follow the linked development
commands to rebuild the feature-only examples, replay the frozen dataset
and check changed moves. Recompute the summary alone with
`uv run --project ops python regression/a2/quiescence/classify.py`.
For A2.6A.4 follow the [quiet-check commands](../regression/a2/quiescence/checks.md).
Read the saved results with `cat regression/a2/quiescence/checks.md`.
Read `cat regression/a2/quiescence/captures.md` for A2.6A.5. The
[capture replay instructions](../regression/a2/quiescence/captures.md)
cover the offline boundary example, the matched search and scoring scripts.
Read `cat regression/a2/quiescence/interactions.md` for A2.6A.6.
The [interaction report](../regression/a2/quiescence/interactions.md)
includes local replay commands and the frozen comparison matrix.
Read `cat regression/a2/coverage/README.md` for A2.6B.1–4 and
`cat regression/a2/coverage/matrix.md` for all comparisons.
The [defensive coverage report](../regression/a2/coverage/README.md)
lists the local replay sequence and trace-only options.
For A2.6B.5, read `cat regression/a2/coverage/ordering/README.md`.
The [ordering report](../regression/a2/coverage/ordering/README.md)
includes the offline picker trace and reproduction steps.
Keep these searches off the playing machine.

Preview [A1.6C.6 QAT](../regression/endpoints/a16c/qat.md) offline with
`uv run --project ops python -m vektr_ops.a16b_probe preview --qat`.
The paid launch needs separate approval for a $0.30 reservation. Audit the
saved artifacts and run fixed-node games locally using the linked instructions.

Training uses rented GPU pods ("bursts"). Needs `HF_TOKEN` and `RUNPOD_API_KEY` in `.env` on the
laptop, and some credit in the RunPod account.

1. **Prepare data** (once; about 4 GB streamed from Lichess): `vektr-ops prep --positions 30000000`
   uploads the shards to the private data repo.
2. **Push the commit** you are on: the pod clones it from GitHub.
3. **Smoke burst first.** Before the first real run, spend a minute to prove the whole path:
   `vektr-ops burst --minutes 1 --run smoke-<date>`. Check afterwards that `vektr-ops burst --list`
   shows no pods and the run has a network in the store. Only then start the real one.
   The launcher deletes the pod itself as soon as the run's record (or its failure log) appears in
   the store, so `pod deleted: the network is in the store` is the normal ending. The pod's own
   delete is a backup; the first smoke burst (2026-11-28) showed the image's `runpodctl` did not
   accept `pod delete`, and RunPod restarted the finished container until the launcher's deadline.
   **Start a burst:** `vektr-ops burst --minutes 45 --run first-<date>`. It uses RunPod's secure
   cloud; `--cloud community` is cheaper but runs on third-party hosts. It tries four GPU types
   in turn, rejects any pod quoted above `--max-rate` (default $0.60 an hour), then prints the GPU,
   the cloud, the hourly rate and `worst case $...` (the rate over the pod's hard limit: 20 minutes
   of setup plus the training time, 65 minutes for `--minutes 45`) and asks to continue; `--yes`
   skips the question and answering no deletes the pod. The launcher then waits until the pod is
   gone and checks that the network is in the store.
   When none of the four has a GPU free, the launcher stops with `no pod started`. `--wait 60`
   keeps trying every five minutes for up to an hour; a price above `--max-rate` is not waited
   out. `--max-rate 0.90` lets the RTX 4090 qualify.
   The "worst case" figure excludes the time RunPod spends pulling the image and the shutdown
   grace, so the real bill can be a little higher. **The launcher is the only guard until the
   container starts** (the in-pod watchdog does not exist yet): keep it running and never close
   the terminal until it reports the pod gone.
   The pod receives `HF_BURST_TOKEN` as its `HF_TOKEN` when that is set, otherwise your full
   `HF_TOKEN` (the launcher says so). Prefer a fine-grained Hugging Face token limited to the two
   `vektr64-*` repos, put in `.env` as `HF_BURST_TOKEN`.
4. **Cleanup is layered.** Inside the pod a watchdog deletes it after the hard limit (65 minutes for a 45-minute run) and an exit
   trap deletes it however the script ends; the launcher deletes it if it stops or overstays,
   and on Ctrl-C or any error. Afterwards `vektr-ops burst --list` should show no pods. If it
   shows one, `vektr-ops burst --kill` deletes every pod this tool started (by the `vektr64-`
   name prefix; other pods are untouched). Also check the RunPod console after the first burst.
   The launcher's last line says how the pod ended: `pod gone` means the pod deleted itself
   (the normal end); `pod deleted: ...` means the launcher deleted it (it stopped, overstayed,
   or was interrupted), and the reason follows.
5. **Install the network:** `vektr-ops install-net first-<date>` writes it into `engine/nets/`,
   builds the engine and runs the network check; on failure the old network stays. On success it
   also copies the network and its check file to `nets/<hash>` in the store, so self-play on a
   checkout of another width can build the champion once this network is promoted.
6. **Commit it on a branch** (for example `net-first`) with the two network files and a
   `docs/bench.md` row, push, and run the gate as in the next section.
7. **A burst that dies half-way** (pod lost, launcher interrupted, no network in the store):
   start it again with the same `--run`; the checkpoint in the store is picked up and training
   resumes. When a run fails inside the pod, it uploads the tail of its output to
   `nets:runs/<run>/burst.log` (secrets redacted); the launcher prints it before the "start again"
   message when no network was stored.

`vektr-ops burst --local --minutes M --run ID` runs the same script on this machine against the
configured store, with no RunPod call: use it to try the whole path on a small dataset.

## The loop

The worker plays gate and anchor games first. Only when none is waiting does it generate self-play
data: one shard (500,000 positions, about 34 MB before compression) at a time, with at most 2
engine threads at the lowest priority. Shards go to the data repo under `selfplay/`. It stops at
120 shards per champion network and starts a new count after a promotion to a version with a
different network. Every standard game the bot lost on the board (not on time), casual ones
included, becomes a starting position for the self-play games during the ten-minute sync. While a
shard is being generated, a newly opened gate test or anchor job on that machine waits until the
shard is finished.

- `vektr-ops status` shows `self-play: <n> of 120 shards for network <hash>, lost games: <m>`.
- To turn self-play off, put `VEKTR_DATAGEN=0` in `.env` on the box and run
  `sudo systemctl restart vektr64-worker`.
- `vektr-ops datagen --shards N` adds shards from the laptop. The 120 limit applies only to the
  worker, so `status` can show more than 120.
- One round by hand (or let the box do it: see "Automatic rounds"): `vektr-ops burst` (trains on the Lichess data and the newest 120 self-play
  shards), `vektr-ops install-net`, then branch, commit and push, then `vektr-ops gate`, exactly as
  in "Training a network". Once the champion's network is wider than 128, the burst needs
  `--hidden` with the champion's width (see "Larger networks").
- `vektr-ops train --selfplay 0` trains on the Lichess data alone.

## Automatic rounds

The box can run a training round by itself: rent a pod for 180 minutes, train a network on the
Lichess data and the newest 120 self-play shards, register it as a candidate on the champion's
engine, and follow its gate test to the end. Only the gate promotes. It is off until you turn it on.

**Turn it on** with three lines in `.env` on the box only (the values are yours; only names are
shown here). The timer reads `.env` on every run, so no restart is needed. Do not put them on the
laptop or on a second machine: the lock that keeps two steps apart is per machine, so two machines
with the switch on could both start a round. Add `VEKTR_AUTO_ROUNDS=1` last, after the update steps
in `docs/box.md` (enabling the timer may fire a step at once).

```
RUNPOD_API_KEY=...
VEKTR_MONTHLY_CAP_USD=5
VEKTR_AUTO_ROUNDS=1
```

A Hugging Face token must be there too: `HF_BURST_TOKEN`, else `HF_TOKEN`. Without both the key and
the token, no round starts. There is no default cap: with no positive number in
`VEKTR_MONTHLY_CAP_USD`, nothing spends, even with the switch on.

**Turn it off** with `VEKTR_AUTO_ROUNDS=0` (or by removing the line). An open round still follows
its running pod and its gate test to the end; it only never launches a pod. A round that waits for
its second attempt while the switch is off, no cap is set, or the cap has no room is closed as
`failed` with that reason.

**The timer** `vektr64-round.timer` runs `vektr-ops round` ten minutes after boot and then every
30 minutes. Each run moves the newest open round by one step (training, trained, gating, then
accepted, rejected or failed), or starts a round when one is due. Watch it with
`journalctl -u vektr64-round`. `uv run --project ops vektr-ops round --dry-run` says what the next
step would do, and starts and writes nothing.

**What holds a round back**, checked in this order. The step prints the first one that applies as
`no round: <reason>`:

1. `automatic rounds are off`: `VEKTR_AUTO_ROUNDS` is not `1`.
2. `no monthly cap is set`.
3. `there is no champion`, or `the champion has no network`.
4. `a test is open`: a candidate is being gated, from a round or by hand.
5. `the last round started less than a day ago`: every round counts, failed ones too.
6. `<n> of 120 new shards`: fewer than 120 self-play shards for the champion's network are newer
   than the ones the last round used. A round that failed without producing a network does not use
   up the shards. A round whose network was trained (accepted, rejected, or failed at
   registration) does. The worker's self-play counts the same way (only shards newer than the
   last such round), so it makes the 120 newer shards by itself; after a rejected round `status`
   reads e.g. `self-play: 5 of 120 shards for network <net>` and the count climbs to 120.
7. `the month's spend $X plus $2.00 would pass the cap of $Y`.
8. `RUNPOD_API_KEY is not set`, or `HF_TOKEN is not set`.

While a pod named for the run is still listed at RunPod, an open round waits (`training, the pod is
still running`). A pod that is still listed ten minutes after its hard limit (65 minutes after
launch, so 75 in all) is deleted by the next step (`deleted a pod that outlived its limit`); if
that delete fails the step prints `round failed: ...` and exits 1 every 30 minutes. To do it by
hand, `vektr-ops burst --list` shows the pods and `vektr-ops burst --kill` deletes every pod this
tool started. A launch that started no pod prints `no pod started (attempt n): <why>` and keeps
the text as the round's reason; the round then tries again once.

**What a round costs.** Before a pod starts, the round reserves its worst case, $2.00 (the rate
cap of $0.60 an hour over the 200-minute hard limit). When the pod is gone the entry is closed at
what it really cost, about $0.90 to $1.50 on the GPUs under the rate cap (estimated; the 4090 is
above it). The reserve is not a hard ceiling: the watcher allows
five minutes past the hard limit, so the real bill can pass $2.00 by a few cents (about $2.05 at
the rate cap), as in "Training a network" above. A launch that failed before any pod existed is
closed at zero, and a round gets at most two attempts.

**The ledger** is one JSON file per burst under `spend/<month>/` in the nets repo
(`nets:spend/2026-11/`). A closed entry has a `cost`. An entry with no `cost` is open: a burst is
running, a step was killed, a close failed, a manual burst was stopped with Ctrl-C, or a launch
may have left a pod behind. An open entry counts at its reserve for the rest of that month: $2.00
for an automatic burst; a manual one reserves its own rate cap times its hard limit. First check
`vektr-ops burst --list` and delete any stray pod with `--kill`. To close the entry by hand, add
the real `cost` to that file: a plain number of dollars, 0 or more. Anything else (`NaN`, a
negative number, text, null) makes it a broken entry, which counts as an hour at the rate cap
($0.60) or its reserve if that is larger, and a total that is not a finite number counts as over
the cap. Entries are never deleted.

**`vektr-ops status`** shows three more lines:

```
spend this month: $0.31 of $5.00
round: auto-20261201-1 gating
automatic rounds: on
```

The switch and the cap are read from the local `.env`, so these two lines mean something only on
the box; on the laptop they read `off`.

The last line reads `off` when the switch is not `1`, and `off (no monthly cap is set)` when the
switch is on but the cap is missing. `round:` reads `none yet` before the first round, and
`(no cap set)` replaces `of $5.00` when there is no cap. A failed round shows its reason, cut to
120 characters: `round: auto-20261201-1 failed (no network after 2 attempts)`. The status page
shows two more tiles, spend this month and the last round (with the same reason).

**A `failed` round.** `status` shows the round's reason (cut to 120 characters); the whole reason
(the last 500 characters) is in `nets:rounds/<id>.json`, and the journal (`journalctl -u
vektr64-round`) has every step's line. `nets:runs/<run>/burst.log` tells what went wrong in the
pod, but it exists only when a pod started; for a launch that failed, the text is in the round's
reason and the journal (after the last attempt as `no network after 2 attempts; last: <text>`).
Nothing else is needed. A round file that cannot be read stops the round step (`round failed:
...` every 30 minutes) and `status` shows `rounds: unavailable`; self-play leaves it out and goes
on. Repair or delete the file in the store. The next round starts when it is due: once a
day after the last round started (failed rounds count), when 120 self-play shards newer than the
last trained round's exist (a round that failed before a network came out does not use the
shards up, so the next one may start on the same data), no test is open, and the cap allows.

**A round by hand** (`burst`, `install-net`, branch, `gate`) still works. Its burst writes its own
ledger entry, so it counts against the month's cap too. An open test, by hand or automatic, holds
automatic rounds back. A by-hand `gate` while an automatic round is open refuses (exit 2) unless
you pass `--anyway`; see "Gate and automatic rounds do not overlap" under "Search techniques and
tuning". Under `--anyway` it prints `note: automatic round <id> is open; ...`: the round's
candidate keeps the engine the champion had when it registered, and everything is still gated.

**`main`'s committed network can fall behind the champion's.** An accepted automatic round
promotes a network that lives only in the store; no commit carries it. A code-only branch is then
gated with the champion's network (`gate <ref>` prints `testing with the champion's network
<net>`). To bring the committed files up to date, run `vektr-ops install-net <run>` on a branch
and open a pull request.

## Changing the engine: every change goes through the gate

The engine that plays is the **champion** named in the manifest in the external store, not
whatever is checked out. To change it:

```bash
git push origin my-branch                      # the commit must be on GitHub
uv run --project ops vektr-ops gate my-branch  # on the laptop; plays until decided
```

- The candidate plays the champion in batches of 100 games. Each batch prints
  `games=… llr=… elo=… ±…`. The test ends at `accept` (better by about 5 Elo) or `reject`
  (not better, or 40,000 games without a decision).
- fastchess handicaps the engine it lists first by about 5 Elo, so about half the batches list
  the champion first (`"swapped": true` in the batch's record) and the handicap cancels out.
- The box's worker joins the same test on its own; results from every machine are pooled.
  You can stop the laptop at any time and the test carries on, or resumes when you rerun it.
- On `accept` the candidate becomes the champion. Within ten minutes the box builds it,
  checks that it starts and is not more than 10% slower, and switches at the next game.
- Each new champion gets the next release number in the manifest (`"release": "0.2.0"`, then
  `0.3.0`, and so on). The first champion, from before the numbering, counts as `0.1.0`. Sync
  writes the number to `builds/<id>/release`, and the engine shows it in its name together with
  the commit it was built from: `!name` in a game's chat answers `Vektr64 0.2.0 (c1051d2eabe1)
  (lichess-bot v…)`. Without a `release` file, for example in a local build, the name falls back
  to the version in `engine/Cargo.toml`. A local build shows the checkout's commit, ending in
  `-dirty` when `engine/` has uncommitted changes. A rollback keeps each version's number.
- `uv run --project ops vektr-ops rollback` puts the previous champion back.
- `uv run --project ops vektr-ops reject <id>` withdraws an open candidate; its test stops on every machine.
- `uv run --project ops vektr-ops promote <id>` does by hand what an accepted gate does by itself,
  and refuses a version without a passed gate. Its one other use is registering the very first
  champion: `promote --bootstrap <git-ref>`.
- `uv run --project ops vektr-ops promote <id> --override "<reason>"` is the owner overruling the
  gate: it promotes a version whose gate rejected it (only a rejected one; an open test is
  finished or withdrawn first). The reason and date are stored with the version, `status` shows
  `champion: <id> (promoted over a rejected gate: <reason>)` and the page marks the decision
  "promoted anyway". Use it only when the gate cannot see the gain, as with threads: the gate
  plays 1 thread, where the threads engine is about 1.4% slower, while 3 threads gain far more.
  `rollback` undoes it.
- `uv run --project ops vektr-ops anchors` measures the champion against fixed-strength
  opponents (the box does this by itself after a promotion).

**A change that cannot gain at 1 thread** (more threads, pondering: the gate plays 1 thread per
side, so such an engine plays exactly like the champion there and the default test, which needs a
gain of about 5 Elo, would reject it) goes through `gate <ref> --no-regression`. First check that
the change really is neutral at 1 thread (an unchanged `bench`). The test then accepts a change
that is not worse: SPRT bounds -3 and +1 Elo instead of 0 and 5. The bounds are stored with the
candidate in the manifest, so every machine judges the same test with the same bounds; running
`gate` again on that candidate with the other setting exits 2 until you `reject` it. `status`
marks the open test `no-regression`. The box's worker settles tests too, so before such a test
starts, `git pull` on the box and restart `vektr64-worker` so it runs this ops code.

**A change that only shows when the table fills** (table replacement): a gate game gives a move a
fraction of a second, so the 16 MiB table rarely fills, while the bot's 128 MiB table fills over
seconds of thought on Lichess. `gate <ref> --hash 4` gives both engines a 4 MiB table, which fills
about as much. Like the bounds, the size is stored with the candidate, `gate` with another size
exits 2 until you `reject` it, and the box's worker must run ops code that knows the option before
the test starts, or it plays its batches at 16 MiB.

Bridge or ops changes (anything outside `engine/`) do not need the gate:
`git pull && git submodule update --init && sudo systemctl restart vektr64`.
Before the `git pull` on the play machine, confirm `vektr-ops status` shows a pinned champion
(`playing: be104b19b30e` style). If `builds/current` is missing the bot would play the
working-tree engine instead of the champion.

## Search techniques and tuning

The engine's search constants (how it spends its clock, how it orders moves) and technique
switches live in one text file, `engine/params/search.txt`. Each line is
`name value min max` (the default and the range of each parameter are in that file itself);
`#` starts a comment. The file is compiled into the engine, and every
line is also a UCI option, so a test can set it with `setoption name <name> value <n>`.
Changing a line changes what the engine plays, so it goes through the gate like any other
engine change.

Switches are 0 (off) or 1 (on). The offline experiments default to 0.

| Switch | What it does, in plain words | Its numbers |
|---|---|---|
| `pvs` | Looks at the best-looking move in full and checks the others only roughly, re-checking one in full if it turns out better than expected. Saves time when the first move is usually best. | none |
| `null_move` | Lets the opponent move twice in a row; if the position is still good for the side to move, it skips looking deeper there. A big saver of time. | `null_min_depth`, `null_base`, `null_depth_div` |
| `lmr` | Late moves in a list are rarely best, so it looks at them less deeply, and looks again properly only if one turns out to be good. | `lmr_min_depth`, `lmr_min_moves`, `lmr_base`, `lmr_div` |
| `see` | Works out who wins a sequence of captures on one square, so obviously losing captures are tried last and ignored in the final tactical check. | none |
| `aspiration` | Starts each deeper search by guessing the score will be near the last one, which narrows the search; widens and retries if the guess was wrong. | `asp_min_depth`, `asp_window` |
| `rfp` | Reverse futility pruning: if the position is already so far above the bar that even a loss of a margin's worth would not matter, it stops looking and takes the score. Only near the leaves, never when a mate is in sight. | `rfp_max_depth`, `rfp_margin` |
| `lmp` | Late-move pruning: close to the leaves, once enough moves have been tried in a quiet position, it skips the remaining quiet moves. | `lmp_max_depth`, `lmp_base` |
| `futility` | Close to the leaves, a quiet move in a position that is far below the bar is skipped, because it is very unlikely to bring the score back up. | `fut_max_depth`, `fut_base`, `fut_margin` |
| `cont_hist` | Remembers which replies worked well after the previous move or two, and tries those earlier. Only changes the order moves are tried in. | none |
| `iir` | Internal iterative reductions: when there is no stored best move for a position, it looks at it a little less deeply, because the order of moves there is a guess. | `iir_min_depth` |
| `razoring` | In a position far below the bar at low depth, it checks only captures and, if they do not rescue it, gives up on that position. | `razor_max_depth`, `razor_margin` |
| `singular` | Singular extensions: when the stored best move is much better than every other, it looks one ply deeper on that move. Costs extra searches to find out. | `se_min_depth`, `se_margin` |
| `probcut` | If a shallow search of the captures already beats the bar by a wide margin, it trusts that a full search would too, and stops. | `pc_min_depth`, `pc_margin` |
| `history_malus` | When a quiet move causes a cutoff, the quiet moves tried before it there are marked down as well, and every mark is pulled back towards zero. Without it, a quiet move that failed ranks the same as one never tried. Only changes the order moves are tried in. | none (uses `history_max`) |
| `king_retry` | Retry reduced king moves. | `king_lead`, `king_window` |
| `corr_hist` | Correct static evaluations using history. | `corr_limit` |
| `capt_hist` | Break capture ordering ties. | `capt_limit` |
| `hist_lmr` | Adjust reductions using history. | `hist_threshold` |
| `adapt_time` | Scale the soft clock budget using best move effort, stability and score drops. | `adapt_depth`, `adapt_base`, `adapt_share`, `adapt_hold`, `adapt_drop`, `adapt_min`, `adapt_max` |

### Turning a switch on

One switch at a time, in this order: `pvs`, `null_move`, `lmr`, `see`, `aspiration`. Each is
a separate gate, and each changes what the bot plays if accepted, so each starts only on the
owner's word.

Once, to start (later switches stack on the accepted ones):

```bash
git switch -c stage5b-enable main
```

For each switch, in turn:

```bash
$EDITOR engine/params/search.txt             # set <switch> to 1
(cd engine && cargo test --release)             # must be green
(cd engine && cargo run --release -q -- bench)   # note the node count
# add a row with that count to docs/bench.md, then
git commit -am "enable <switch>" && git push origin stage5b-enable
uv run --project ops vektr-ops status        # must show no open round
uv run --project ops vektr-ops gate stage5b-enable
```

The tests do not depend on the values in the file, so they pass with any switch on. If
`cargo test --release` is red after you turn a switch on, that is a real fault in the engine:
do not wave it through, and do not gate it.

On `accept` the box switches within ten minutes; go on to the next switch. On `reject`,
`git revert` the commit (the technique stays in the code, switched off) and go on. When all
five are decided, open a pull request for `stage5b-enable` so `main` carries what plays. The
anchors run by themselves after each promotion; add their rows to `docs/bench.md`.

### Turning on the newer switches

The eight newer switches are turned on the same way, one at a time, on their own branch,
`search2-enable`, cut from `main` (which by then carries the first five as decided). The order:
`rfp`, `lmp`, `futility`, `cont_hist`, `iir`, `razoring`, `singular`, `probcut`. Each is a
separate gate, and each starts only on the owner's word.

Once, to start (later switches stack on the accepted ones):

```bash
git switch -c search2-enable main
```

For each switch, in turn:

```bash
$EDITOR engine/params/search.txt             # set <switch> to 1
(cd engine && cargo test --release)             # must be green
(cd engine && cargo run --release -q -- bench)   # note the node count
# add a row with that count to docs/bench.md, then
git commit -am "enable <switch>" && git push origin search2-enable
uv run --project ops vektr-ops status        # must show no open round
uv run --project ops vektr-ops gate search2-enable
```

If `cargo test --release` is red after you turn a switch on, that is a real fault in the
engine: do not wave it through, and do not gate it. On `accept` the box switches within ten
minutes; go on to the next switch. On `reject`, `git revert` the commit (the technique stays in
the code, switched off) and go on.

When all eight are decided, open a pull request for `search2-enable` so `main` carries what
plays, archive the matching item in the TODO, and propose a tuning run (`vektr-ops tune`, see
below) for the numbers of the switches that were accepted.

### Tuning the numbers

`vektr-ops tune <name>` looks for better values of the numbers in the file. It plays the
engine against itself with two slightly different sets of values, moves the values towards
the set that won more, and repeats (the method is called SPSA). It only proposes: it commits
nothing and starts no gate. Switches are not tuned, only numbers with a range wider than 0 to 1.

```bash
uv run --project ops vektr-ops tune first                    # 10,000 games, all tunable numbers
uv run --project ops vektr-ops tune first --write            # put the tuned values in the file
```

- Run it on the laptop. It refuses (exit 2) on the machine that plays rated games.
- Turn the switches you want on first (and have them accepted). `tune` builds the engine from
  the commit given by `--ref` (default `HEAD`) and takes the parameters, their start values and
  their ranges from that same commit, not from edits you have not committed.
- Numbers that belong to a technique that is switched off (`null_*`, `lmr_*`, `asp_*`, `rfp_*`,
  `lmp_*`, `fut_*`, `iir_*`, `razor_*`, `se_*`, `pc_*`, `king_*`, `corr_*`, `capt_*`, `hist_*` while the switch they belong to is 0) are not tuned, because they would only drift at
  random. The command prints one line saying what it left out. To tune one anyway, name it
  with `--only`.
- It reads the champion's speed on the box from the store, so the `.env` must be on the laptop,
  to scale the time per game. If it cannot, it prints `note: could not read the box's speed
  from the store; using this machine's` and goes on with the laptop's own speed.
- Flags: `--games` (default 10000), `--pairs` (opening pairs per iteration, default 8; an
  iteration plays `2 * pairs` games), `--only a,b` (tune just those numbers), `--ref`,
  `--full-tc` (play at the gate's time control instead of half of it, for the `tm_*` values,
  whose best setting depends on the clock; games take twice as long).
- Time: about 4,100 games an hour on the laptop at 10 games at a time, so 10,000 games is
  about two and a half hours (measured on the run `first`, 2026-11-30).
- It prints a line every 25 iterations and, at the end, a table of `name  start  tuned`.
- State is saved after every iteration in `state/tune/<name>.json`. Ctrl-C (exit 130) drops
  the unfinished batch; run the same command again to resume (`resuming from k/N`). Changing
  `--ref`, `--games`, `--pairs`, `--only` or `--full-tc` against a saved run is an error that names the
  difference; use a new name for a new run.
- `--write` rewrites only the value column of `engine/params/search.txt` in the working tree.
  On a saved run it never plays: it prints the table and writes the values as they stand,
  finished or not (an unfinished run prints `note: this run is unfinished (<k>/<N>
  iterations); these are intermediate values`). To carry on playing, run the same command
  without `--write`. If the working-tree file no longer has the same parameter names or
  ranges as the saved run, `--write` refuses (exit 2) and names the lines. `--write` changes
  the file, not the bot: commit it, push, and `gate` it
  like any other change.
- Exit codes: 0 done, 1 three batches in a row played no games, 2 refused or bad arguments,
  130 interrupted.

The time-management values (`tm_*`) get a run of their own at the full gate time control:

```bash
uv run --project ops vektr-ops tune tm2 --only tm_divisor,tm_soft_pct,tm_hard_pct --full-tc
```

The run `first` moved them less than its own final step sizes (30→29, 50→52, 200→213) while
playing at half the gate's time control, so it said little about them either way.

The run `search2` (2026-12-15) tuned the seven numbers of `rfp`, `futility` and `razoring`
after their gates. Every value moved less than its final step size, so nothing was written or
gated; the numbers and the reasoning are in `docs/bench.md`, "Tuning run `search2`". Read a run
the same way: a value that ends within one final step of where it started has not been shown to
be better, and a gate on it will most likely run long and reject.

What to expect: in the final review's measurements, aspiration windows at window 25 did not
save any nodes on top of the other four techniques, so the `aspiration` gate may well reject.
That is fine; it is what the gate is for.

After `lmr` is promoted, the engine's built-in `bench` searches about fifty times fewer
nodes and takes about a tenth of a second. The speed figure that `sync` compares comes from
that bench and may get noisier. After that promotion, check `vektr-ops status` on the box.

### Gate and automatic rounds do not overlap

A test is identified by the champion and the candidate. If an automatic round's network is
promoted while an engine change is being tested (or the other way round), the unfinished test
starts again from zero against the new champion. So `vektr-ops gate <ref>` now refuses while
an automatic round is open: it prints `an automatic round (<id>, <status>) is open; wait for
it to end, or pass --anyway` and exits 2. An open test already holds a new round back.
`--anyway` starts the gate regardless (with a note). `gate --work` is not affected.

## Larger networks

The network's hidden width is 128 by default. A wider network has more to learn from and more to
compute: the engine evaluates each position more slowly, so it searches less deep in the same
time. It plays better only if it is better per position by more than it loses in depth. The gate
plays at equal time and settles that; it also records how much slower the candidate is, and the
box's switch expects that slowdown instead of refusing it as a regression.

Allowed widths are the multiples of 16 from 16 to 1024. Try 256 first, and 512 only after 256 has
been promoted.

The procedure is "Training a network" steps 2 to 6 with one extra word, `--hidden`:

1. Push the commit, as in step 2 of "Training a network".
2. `vektr-ops burst --minutes 45 --hidden 256 --run h256-<date>`. This is a spend: it needs the
   owner's go-ahead each time. At the default price cap the worst case is $0.65 for 45 minutes
   and $1.10 for 90. Repeat `--hidden 256` on every by-hand burst for a champion whose width is
   not 128, and on every resume of a run (the same `--run`): without it the burst trains 128 (up
   to $0.65 for nothing), and a resume with another width than the run began with is refused only
   inside the pod, after it has been paid for.
3. `vektr-ops install-net h256-<date>`, then a branch, the two network files and a
   `docs/bench.md` row, push, and `vektr-ops gate <branch>`.

A wider network has more to learn. If 256 is rejected after 45 minutes, the next try is
`--minutes 90` on the same data before giving up on the width. Record every try in
`docs/bench.md`, rejected ones too.

Validation loss is a poor guide to strength at this level: the 180-minute width-512 network
improved it only from 0.00769 to 0.00762 over the 45-minute one, yet the gate accepted it at
+24 ±11 Elo, where the 45-minute one had been rejected. Only the gate tells. The width-512 network
searches about 4% slower than the width-256 one (speed ratio 0.959).

Before gating the first wide network, run `git pull` on the box and on any other worker, so that
their ops code and engine checkout have this change. Once the champion's network is wide, rebase
other engine branches onto `main` before gating them: an engine commit without `engine/build.rs`
cannot hold a wide network, and the gate reports "engine and trainer disagree on the network".

After a promotion, automatic rounds train the champion's width by themselves. They always train 180
minutes (`ROUND_MINUTES` in `rounds.py`; 45 until 2026-12-02, which was not enough at width 512).
If the promoted network needed longer, watch the
first automatic rounds after the promotion, and if their candidates keep being rejected, switch
automatic rounds off with `VEKTR_AUTO_ROUNDS=0` in `.env` on the box. The self-play count starts
again for the new network, as for any new network.

Self-play works at any width, with nothing to do by hand. When the champion's network is not the
width of the network committed in the worker's checkout (a wide network promoted from its branch
while the worker is on `main`, or a rollback across widths), the worker builds the engine once
more for that commit with the champion's network compiled in, and keeps it for later shards. The
first shard after the change waits for that build. If the store has no check file for the network,
self-play stops with an error that names both widths. `install-net` and automatic rounds both
store it; a network installed by an older version of the tool may lack it, and then `git pull` on
the box fixes it.

To go back, `vektr-ops rollback` returns to the previous champion and its width. Self-play
follows it as described above.

After any change to `engine/src/nnue.rs` or `engine/build.rs`, run the check that builds the
engine with random networks of width 256 and 512 (four release builds, about three minutes in all):

```bash
uv run --project ops pytest ops/tests/test_wide_build.py -m slow
```

## The status page

`http://100.114.82.19:8064/` (or the box's LAN address, port 8064), regenerated every ten
minutes. It shows the Lichess blitz rating over time, leaderboard eligibility, the strength
of each version on the anchor scale, and every gate decision.

## README chart and leaderboard

The workflow `.github/workflows/stats.yml` runs daily at 17:30 UTC. It runs
`vektr-ops readme-stats`, which writes `rating.svg` (the README's rating chart),
`next-round.svg` (the badge above it: when the next training round is expected) and
`LEADERBOARD.md` (the top 10 of the Lichess bot leaderboard), and commits them to the `stats`
branch, only when they changed. It writes nothing to any other branch.

Run it by hand: GitHub, Actions, stats, Run workflow. Or locally:
`uv run --project ops vektr-ops readme-stats --out DIR`.

The rating history needs a Lichess token. It is a token with no scopes, kept as the Actions
secret `LICHESS_READ_TOKEN`. Locally the command uses `LICHESS_READ_TOKEN` from the
environment, else `LICHESS_TOKEN` from `.env`. If the secret is missing or revoked, the run
fails on the rating history and commits nothing. The status page reads the rating history with
`LICHESS_TOKEN` from `.env` for the same reason.

The chart's dashed vertical lines mark the days of training runs: every `nets:runs/<run>/run.json`
with `elapsed_s` of 600 or more (shorter runs are smoke tests), dated by the `YYYYMMDD` in the
run's name. The workflow reads them from the store with the Actions secret `HF_READ_TOKEN`, a
Hugging Face token that can only read (Hugging Face, Settings, Access Tokens, a
fine-grained token with "Read contents of your repos" ticked, so it reads `vektr64-nets` and
`vektr64-data`). Locally the command uses `HF_TOKEN` from
`.env`. Without the secret, or with the store down, the chart is drawn without the lines and the
log says `no training runs on the chart`.

The next-training badge counts the new self-play shards for the champion's network, as
`round --dry-run` does, and estimates when the 120th arrives from how many shards arrived in the
24 hours before the run. The time is rounded up to the box's half-hourly round check and is
never earlier than a day after the last round started. While a round is open the badge shows its
stage instead. Its times are US Eastern (`EST`, or `EDT` in summer), the box's clock. The switch `VEKTR_AUTO_ROUNDS` and the monthly cap live only in the box's `.env`,
so the badge assumes both allow a round. The shards are in `vektr64-data`, which
`HF_READ_TOKEN` reads too. When the store cannot be read, the badge is not redrawn: the old
one stays and the log says `no next-training badge` (or `no training runs on the chart` when the
store could not be opened at all).

The board comes from libot-lb, the public bot leaderboard, and follows its rules for who is
listed.

## Opponents and engine families

`vektr-ops opponents` reads every finished game of Vektr64 from Lichess and lists each opponent
with Vektr64's record against it (wins-draws-losses, from Vektr64's side) and the opponent's
profile bio, where bot owners usually say which engine they run. Aborted games and games against
the Lichess computer are left out; casual games count. It only reads, and is safe on the box.

```bash
uv run --project ops vektr-ops opponents                    # every opponent, most games first
uv run --project ops vektr-ops opponents --groups           # totals per engine family
uv run --project ops vektr-ops opponents --groups --members # ... and who is in each family
uv run --project ops vektr-ops opponents --max 100          # only the newest 100 games
uv run --project ops vektr-ops opponents --csv FILE         # also every opponent, with its family, as CSV
```

The families come from `ops/src/vektr_ops/opponent_groups.yaml`, made by reading the bios by
hand: Lichess does not record which engine a bot runs. A new opponent that the file does not
name lands in a family by its bio alone (no bio, NNUE mentioned, or the catch-all "original
engine" family), so a new Stockfish or Lc0 bot shows up as an original engine until it is added
to the file. Run with `--members` now and then, and move bots whose bio says otherwise.

It reads public data only; it uses `LICHESS_READ_TOKEN` or `LICHESS_TOKEN` when set, which lets
Lichess send the games faster. Reading about 500 games takes under a minute; if Lichess
rate-limits it, the command waits a minute and tries again.

## Playing Lc0

`vektr-ops lc0` is a one-off match against Leela Chess Zero (Lc0), to see how Vektr64 does
against a big-net engine. It builds the engine in this checkout, plays Lc0 with fastchess on this
machine, and prints the result:

```
Vektr64 vs Lc0: +31 =42 -27  score 52.0%  Elo +14 ±41
```

The games and fastchess's log stay in `state/lc0/<date-time>/`. Nothing goes to the store or the
status page, and Lc0 never plays on Lichess for this account. Run it on your own PC; on the box it
plays one game at a time at the lowest priority beside the bot.

Lc0 has no official Linux binary, so build it once (CPU backend, no GPU needed):

```
sudo apt install meson ninja-build libopenblas-dev g++ git
git clone --recurse-submodules https://github.com/LeelaChessZero/lc0.git ~/lc0
cd ~/lc0 && git checkout <latest release tag> && ./build.sh
```

Then download a network from the "Best Nets" page on lczero.org into `~/lc0/build/release/`
(next to the binary). On a CPU a small or medium net plays far better than a huge one.

```
uv run --project ops vektr-ops lc0 --lc0 ~/lc0/build/release/lc0
```

- `--net FILE` picks the network when there is none or more than one next to the binary.
- `--games 100` (default) is played in pairs with colours swapped, from the gate's opening book.
- `--tc 10+0.1` (default) is the time control in seconds plus increment. It is not scaled to the
  box's speed: both engines run on this machine.
- `--threads 1` (default) is Lc0's threads per game. More threads make Lc0 stronger; games run
  in parallel so that each uses one core for Vektr64 plus Lc0's threads, leaving one core free.

The result says how Vektr64 does against *this* Lc0 net on *this* hardware. On a GPU, Lc0 is far
stronger.

## Background units on the box

| Unit | What it does |
|---|---|
| `vektr64-sync.timer` | Every 10 minutes: follow the champion, upload finished game records, rebuild the page |
| `vektr64-worker.service` | Gate and anchor games, 2 at a time at the lowest priority; self-play data when it has nothing else to do |
| `vektr64-page.service` | Serves the page |
| `vektr64-round.timer` | Every 30 minutes: one step of the automatic training round (off unless `.env` turns it on; see "Automatic rounds") |

To stop background games (for example if rated games start losing on time):
`sudo systemctl stop vektr64-worker`.

## Changing how it plays

Edit `bot/config.template.yml` (time controls, opponents, matchmaking pace) and restart.
`bot/config.yml` is generated from it on every start; do not edit that file.

- `matchmaking.challenge_timeout`: minutes idle before the bot challenges someone.
- `matchmaking.opponent_rating_difference`: how far from its own rating it looks for opponents.
- `move_overhead` and `engine.uci_options.Move Overhead`: raise these if games are lost on time.
- Threads and pondering are not set here but in `.env`; see
  [Threads and pondering](#threads-and-pondering).

## Opening book and tablebases

`uv run --project ops vektr-ops book` downloads the last 12 complete months of the Lichess
broadcast database (`state/book/lichess_db_broadcast_YYYY-MM.pgn.zst`, files already there are
kept; a month that fails to download is skipped with a `warning:`) and writes a polyglot book,
`bot/book/vektr.bin`. It keeps games where both players are rated 2400 or more, takes each game's
first 20 half-moves, and keeps a move once at least 5 games played it. Options: `--months`,
`--min-elo`, `--plies`, `--min-games`. With no entries it exits 1 and leaves the old book alone.
The bot opens the book file on every book move, so a rebuilt book changes the live bot from its
next book move, with no restart. That changes what the bot plays, so rebuilding it needs the
owner's go-ahead. Only the first install needs a `vektr64` restart: `play` turns the book on
only when the file exists as the bot starts. Each run also deletes cached months older than the
window from `state/book/` and says so.

`deploy/fetch-syzygy.sh` downloads the 290 Syzygy files for 3 to 5 pieces (about 1 GB) from
tablebase.lichess.ovh into `bot/syzygy/` (git-ignored); rerun it after an interruption, it only
adds files that are missing. Until all 290 are there when the bot starts, it leaves the local
tablebase off; once on, the files are opened on each probe. Beyond 5
pieces, up to 7, the bot asks the online Lichess tablebase when at least 10 s are left on the
clock. `vektr-ops status` shows the book size, the Syzygy file count and the online setting.

Turning these on changes what the bot plays, so it needs the owner's go-ahead. On the box: pull,
run `vektr-ops book` and `deploy/fetch-syzygy.sh`, then `sudo systemctl restart vektr64` between
games (a restart abandons a game in progress; `bot/config.yml` is rebuilt on every start). The
restart is needed only for the first install; later book rebuilds apply without one.

The games are from the Lichess broadcast database (database.lichess.org), licensed CC BY-SA 4.0.
The built book is a derived work, so it is not committed: the repository is public and the
licence is ShareAlike. Build it on each machine that plays.

## Threads and pondering

`VEKTR_BOT_THREADS` in `.env` says how many threads the bot's engine uses. Missing, empty or
below 1 means 1, which is how the bot played before. Above 1 the bridge also turns pondering on
(the engine thinks on the opponent's time).

- On the box (4 physical cores): `VEKTR_BOT_THREADS=3`, then `sudo systemctl restart vektr64`.
  That abandons a game in progress, so restart between games. `bot/config.yml` is rebuilt on
  every start.
- A value above the machine's cores is cut to the cores, and `vektr-ops play` prints a
  `warning:` line.
- The worker (gate games, anchors, self-play) leaves the bot its cores: it plays
  `min(2, cores - threads)` games at a time. With 3 threads on the box that is 1 game; with 4 it
  pauses while the bot is running. The worker's unit loads `.env` when it starts, so run
  `sudo systemctl restart vektr64-worker` after changing the setting.
- `vektr-ops status` shows the setting as `bot threads: 3, ponder on` (or `bot threads: 1,
  ponder off`).
- `vektr-ops play --dry-run` prints the bridge config, including `Threads` and `ponder`.

## If something is wrong

| Symptom | Check |
|---|---|
| Service keeps restarting | `journalctl -u vektr64 -n 80`. A bad or revoked token shows as an authorization error: fix `.env`, restart |
| No games for hours | `vektr-ops status`; the bot only challenges after 35 idle minutes and only bots within 300 points |
| Losses on time | `grep -l "Time forfeit" bot/game_records/*.pgn`; raise the overheads above, or lower `VEKTR_BOT_THREADS` to 1, which also turns pondering off |
| `sync error:` in `vektr-ops status`, or a notice on the page | The box could not put the champion into play: the store was unreachable, the commit did not build, the build did not start, or it was too slow. The bot keeps playing the previous engine. The message says which; `journalctl -u vektr64-sync -n 40` has the detail. It clears itself on the next good sync |
| Page says the engine in play is not the champion | Normal for up to ten minutes after a promotion; otherwise see `sync error` |
| A candidate is never played on one machine | It failed to build there: the reason is in `builds/<id>.failed`, and the build is tried again an hour later (delete the file to retry now) |
| A test never finishes | `vektr-ops status` shows each open test as `gate: <candidate> <games> games, <elo> ±<margin> Elo, LLR <x> (accept at +2.94, reject at -2.94)`; batches with time forfeits or crashes are discarded (`gate/<test>/discarded/` in the data repo) |
| Box unreachable from the laptop | Tailscale key expiry or the SSH browser check; the bot itself does not depend on the laptop |

## Not verified

- Recovery from a network drop was not tested: the box is on Wi-Fi only and is administered
  over the same link, so there was no safe way to cut it remotely. The bridge's own
  reconnect logic is relied on.
