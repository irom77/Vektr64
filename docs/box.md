# The box: things that bite

Facts about the play machine `irom-sei` that are easy to trip over. Add a line here whenever
one costs time. How to operate the bot is in `docs/runbook.md`; this file is only the traps.

## Access

- SSH over Tailscale: `ssh irom@100.114.82.19`. The repository is `/home/irom/Vektr64`.
- **No desktop runs** (since 2026-11-28): `gdm` is stopped and the boot default is
  `multi-user.target`. The idle login screen alone held 2.7 GB of the 7.8 GB of memory.
  A monitor and keyboard give a text login. `sudo systemctl start gdm` brings the desktop
  back until the next reboot; `sudo systemctl set-default graphical.target` makes that permanent.
- **Wi-Fi does not need a login.** The connection `jablko` is defined system-wide in
  `/etc/netplan/` with its key, and connects at boot. `grucha` (Wi-Fi) and the wired port
  `enp1s0` also connect by themselves. Plugging in a cable is the fallback if Wi-Fi fails.
- The box is administered over the same Wi-Fi link it plays on. Never restart networking,
  Tailscale or the firewall remotely without a second way in.
- The box's clock is US Eastern time; `journalctl` shows local time, the store uses UTC.

## It is a shared machine

- Vektr64 is a guest. Also running: the Hermes personal agent (about 460 MB), Kasm Workspaces
  in Docker (about 1.1 GB), Home Assistant and CouchDB. Do not stop, restart or reconfigure them.
- 4 physical cores, 8 threads, 7.8 GB of memory. Swap is normally in use (2 GB or more); that
  alone is not a fault. Look at `available` in `free -m` and at `/proc/pressure/`.
- Background work is held down by `vektr64-worker.service`: `Nice=19`, `MemoryMax=700M`,
  2 games at a time (fewer when `VEKTR_BOT_THREADS` is above 1, see below). Anything new that
  runs in the worker must fit in that memory limit, including engine builds.
- The cores are split by `VEKTR_BOT_THREADS`: the bot takes 3 and the worker 1 game (the worker
  plays `min(2, cores - threads)` games). 4 would pause the worker while the bot runs. The setting
  lives only in the box's `.env`, never in git; both `vektr64` and `vektr64-worker` need a restart
  to see a change (systemd loads `.env` at start).
- The engine is slower here than on the laptop: about 2.85M positions per second against
  4.4–5.5M. Timings measured on the laptop do not carry over.

## Files and commands

- **Never `source .env`** in a shell. The file has Windows line endings and a mistake prints a
  token. Read the store through the ops code:
  `uv run --project ops python -c "from pathlib import Path; from vektr_ops.cli import the_store; s = the_store(Path('.')); …"`.
- **Game record file names contain spaces** (`bot/game_records/octarine-bot vs Vektr64 - ua63qkWw.pgn`).
  A shell `for f in *.pgn` loop over SSH breaks; use Python or quote everything.
- `bot/config.yml` is generated from `bot/config.template.yml` at every start. Edit the template.
- What plays is `builds/current`, set by the ten-minute sync from the manifest, not the checked-out
  commit. Before `git pull`, check that `vektr-ops status` shows a pinned champion.
- **`vektr-ops gate` promotes by itself on `accept`**, and the box switches within ten minutes.
  Starting a gate is therefore a decision to change what plays if the candidate wins.
- `sudo systemctl restart vektr64` abandons the game in progress.

## Automatic rounds

- The box's `.env` now holds `RUNPOD_API_KEY` (and a Hugging Face token) so the box can rent a
  pod. Treat it like `LICHESS_TOKEN`. Nothing spends unless it also has `VEKTR_AUTO_ROUNDS=1`
  and a positive `VEKTR_MONTHLY_CAP_USD`.
- `vektr64-round.timer` steps the round every 30 minutes. Its log is `journalctl -u vektr64-round`.
  The unit has `Nice=19` and `MemoryMax=700M`, like the worker.
- Updating the box for it, in this order: `git pull` (the laptop must pull too: older code fails with
  a `TypeError` once a store version is in the manifest), `sudo cp deploy/vektr64-round.*
  /etc/systemd/system/`, `sudo systemctl daemon-reload`, `sudo systemctl enable --now
  vektr64-round.timer`, and `sudo systemctl restart vektr64-worker` (not the bot), all with
  `VEKTR_AUTO_ROUNDS` still absent (enabling the timer may fire a step at once). Then run
  `vektr-ops round --dry-run` and read the reason it prints. Only then add `VEKTR_AUTO_ROUNDS=1`.
- Only the box gets these `.env` lines. The round lock is per machine; two machines with the switch
  on could both start a round.
- A version made from a network alone has an id like `5ba3789a5954-01234567`: the engine commit,
  then the first 8 characters of the network's hash. Older ids are unchanged.
- The step that launches a pod waits for the whole burst, so `TimeoutStartSec` in
  `vektr64-round.service` must outlast it (4h for 180-minute rounds). At 2h, systemd killed the
  step of `auto-20261204-1` mid-burst: the round went on, but its ledger entry stayed open at the
  $2.00 reserve. After changing the unit: `sudo cp deploy/vektr64-round.service
  /etc/systemd/system/` and `sudo systemctl daemon-reload`.
- A pod that stays listed at RunPod holds the round until the step deletes it, ten minutes after its
  hard limit (75 minutes after launch); `vektr-ops burst --list`, then `--kill`, does it by hand.

## Opening book and tablebases

- Disk: the Syzygy files in `bot/syzygy/` take about 1 GB (`deploy/fetch-syzygy.sh`); the
  broadcast downloads in `state/book/` about 250 MB (months are 15 to 23 MB; 12 are kept).
  Both are git-ignored.
- The book (`bot/book/vektr.bin`) is built on the box with `vektr-ops book` and is not committed:
  the games are CC BY-SA 4.0 (Lichess broadcast database), so the repository stays free of it.
- A `git pull` alone changes nothing in play. `render` turns the book and the Syzygy tables on
  only when `vektr64` starts (the book file must exist, and all 290 Syzygy files), so the first
  install needs a restart; that abandons a game in progress, so restart between games. After
  that lichess-bot opens the book file on every book move, so a rebuilt `vektr-ops book` changes
  what the live bot plays from its next book move, with no restart, and needs the owner's
  go-ahead. `deploy/fetch-syzygy.sh` only adds missing files; the files are opened per probe.

## Checking health without changing anything

```bash
systemctl is-active vektr64 vektr64-worker vektr64-page vektr64-sync.timer vektr64-round.timer
free -m; cat /proc/pressure/cpu /proc/pressure/memory
grep -l "Time forfeit" bot/game_records/*.pgn      # should print nothing
uv run --project ops vektr-ops status
```
