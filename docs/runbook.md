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
sudo systemctl enable --now vektr64        # start rated play, and on every boot
sudo systemctl stop vektr64                # stop now (a game in progress is abandoned)
sudo systemctl disable --now vektr64       # stop and do not start on boot
sudo systemctl restart vektr64             # restart; rebuilds the engine first
journalctl -u vektr64 -f                   # live log
journalctl -u vektr64 --since "1 hour ago" | grep -iE "error|exception|illegal"
ls bot/game_records/                       # one PGN per finished game
```

## Training a network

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
   builds the engine and runs the network check; on failure the old network stays.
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
  in "Training a network".
- `vektr-ops train --selfplay 0` trains on the Lichess data alone.

## Automatic rounds

The box can run a training round by itself: rent a pod for 45 minutes, train a network on the
Lichess data and the newest 120 self-play shards, register it as a candidate on the champion's
engine, and follow its gate test to the end. Only the gate promotes. It is off until you turn it on.

**Turn it on** with three lines in `.env` on the box (the values are yours; only names are shown
here). The timer reads `.env` on every run, so no restart is needed.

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
5. `the last round started less than a day ago`.
6. `<n> of 120 new shards`: fewer than 120 self-play shards for the champion's network are newer
   than the ones the last round used. A round that failed without producing a network does not use
   up the shards. A round whose network was trained (accepted, rejected, or failed at
   registration) does.
7. `the month's spend $X plus $0.65 would pass the cap of $Y`.
8. `RUNPOD_API_KEY is not set`, or `HF_TOKEN is not set`.

While a pod named for the run is still listed at RunPod, an open round waits (`training, the pod is
still running`). If a pod stays listed although it has stopped, the round waits until it is
removed: `vektr-ops burst --list` shows it, and `vektr-ops burst --kill` deletes every pod this
tool started.

**What a round costs.** Before a pod starts, the round reserves its worst case, $0.65 (the rate
cap of $0.60 an hour over the 65-minute hard limit). When the pod is gone the entry is closed at
what it really cost, about $0.21 to $0.40. A launch that failed before any pod existed is closed at
zero, and a round gets at most two attempts.

**The ledger** is one JSON file per burst under `spend/<month>/` in the nets repo
(`nets:spend/2026-11/`). A closed entry has a `cost`. An entry with no `cost` is open: a launch
failed in a way that may have left a pod behind, and the entry counts at its reserve ($0.65) for
the rest of that month. First check `vektr-ops burst --list` and delete any stray pod with
`--kill`. To close the entry by hand, add the real `cost` (in dollars) to that file. Entries are
never deleted.

**`vektr-ops status`** shows three more lines:

```
spend this month: $0.31 of $5.00
round: auto-20261201-1 gating
automatic rounds: on
```

The last line reads `off` when the switch is not `1`, and `off (no monthly cap is set)` when the
switch is on but the cap is missing. `round:` reads `none yet` before the first round, and
`(no cap set)` replaces `of $5.00` when there is no cap. The status page shows two more tiles,
spend this month and the last round.

**A `failed` round.** Read the round's reason in `status`, and `nets:runs/<run>/burst.log` for what
went wrong in the pod. Nothing else is needed: the next round starts when it is due, once a day at
most and when the cap allows.

**A round by hand** (`burst`, `install-net`, branch, `gate`) still works. Its burst writes its own
ledger entry, so it counts against the month's cap too. An open test, by hand or automatic, holds
automatic rounds back.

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
- The box's worker joins the same test on its own; results from every machine are pooled.
  You can stop the laptop at any time and the test carries on, or resumes when you rerun it.
- On `accept` the candidate becomes the champion. Within ten minutes the box builds it,
  checks that it starts and is not more than 10% slower, and switches at the next game.
- `uv run --project ops vektr-ops rollback` puts the previous champion back.
- `uv run --project ops vektr-ops reject <id>` withdraws an open candidate; its test stops on every machine.
- `uv run --project ops vektr-ops anchors` measures the champion against fixed-strength
  opponents (the box does this by itself after a promotion).

Bridge or ops changes (anything outside `engine/`) do not need the gate:
`git pull && git submodule update --init && sudo systemctl restart vektr64`.
Before the `git pull` on the play machine, confirm `vektr-ops status` shows a pinned champion
(`playing: be104b19b30e` style). If `builds/current` is missing the bot would play the
working-tree engine instead of the champion.

## The status page

`http://100.114.82.19:8064/` (or the box's LAN address, port 8064), regenerated every ten
minutes. It shows the Lichess blitz rating over time, leaderboard eligibility, the strength
of each version on the anchor scale, and every gate decision.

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

## If something is wrong

| Symptom | Check |
|---|---|
| Service keeps restarting | `journalctl -u vektr64 -n 80`. A bad or revoked token shows as an authorization error: fix `.env`, restart |
| No games for hours | `vektr-ops status`; the bot only challenges after 35 idle minutes and only bots within 300 points |
| Losses on time | `grep -l "Time forfeit" bot/game_records/*.pgn`; raise the overheads above |
| `sync error:` in `vektr-ops status`, or a notice on the page | The box could not put the champion into play: the store was unreachable, the commit did not build, the build did not start, or it was too slow. The bot keeps playing the previous engine. The message says which; `journalctl -u vektr64-sync -n 40` has the detail. It clears itself on the next good sync |
| Page says the engine in play is not the champion | Normal for up to ten minutes after a promotion; otherwise see `sync error` |
| A candidate is never played on one machine | It failed to build there: the reason is in `builds/<id>.failed`, and the build is tried again an hour later (delete the file to retry now) |
| A test never finishes | `vektr-ops status` shows open tests; batches with time forfeits or crashes are discarded (`gate/<test>/discarded/` in the data repo) |
| Box unreachable from the laptop | Tailscale key expiry or the SSH browser check; the bot itself does not depend on the laptop |

## Not verified

- Recovery from a network drop was not tested: the box is on Wi-Fi only and is administered
  over the same link, so there was no safe way to cut it remotely. The bridge's own
  reconnect logic is relied on.
