# TODO archive

Completed items from [TODO.md](TODO.md), newest first.

## 2026-12-17

- [x] ~~Give the engine its own unique name~~: dropped. The engine keeps the name Vektr64; the
      release number and commit in its name (PR #82) are enough. Each champion gets the next
      release (`0.2.0`, `0.3.0`, …) at promotion, and `!name` answers
      `Vektr64 0.N.0 (<commit>)`.

## 2026-12-16

- [x] Second gate for `probcut` on top of the table fixes, `iir` and `singular` (branch
      `probcut2`, original values `pc_min_depth` 5, `pc_margin` 200): rejected after 6,200
      games, -2.1 ±5.4 Elo; switched back off. Its first gate was flat too (+0.9 ±3.2 over
      19,800 games).
- [x] Second gate for `singular` on top of the table fixes and `iir` (branch `todo-singular`,
      original values `se_min_depth` 8, `se_margin` 2): accepted after 2,100 games, +15.9 ±9.0
      Elo; champion `74813851dc81-88dc106b`. Its first gate, before the table fixes, was flat
      (+0.2 ±3.8 over 13,000 games).
- [x] Table replacement: pairs of slots, keep deeper and newer entries (branch `tt-pairs`).
      At the gate's 16 MiB table it was flat (stopped at 1,000 games, -4.9 ±12.4); with
      `gate --hash 4`, so the table fills as on Lichess: accepted after 8,700 games, +5.8 ±4.6
      Elo; champion `b538335b23e0-88dc106b`.
- [x] Fifth gate for `lmp` on top of the table fix and `iir` (branch `lmp5`): stopped by hand
      after 7,900 games at +1.7 ±4.8 Elo (LLR -0.68). Parked: about even after losing 37-82 Elo
      before. Its batches are stored under build `c59fee2` (lmp on).
- [x] Fourth gate for `iir` (`iir_min_depth` 4) on top of the table fix (branch `iir4`):
      accepted after 1,000 games, +33.5 ±13.8 Elo; champion `3addf141ad52-88dc106b`.

## 2026-12-15

- [x] Transposition table keeps a position's move when a failed-low search stores none (branch
      `tt-keep-move`): accepted after 1,400 games, +28.4 ±12.1 Elo; champion
      `75ad3c9f9875-88dc106b`. Found while looking for why `lmp` and `iir` keep losing: `iir`
      reduced exactly the re-searches whose table move had been erased.
- [x] Third gate for `iir` (`iir_min_depth` 4) on top of `history_malus` and `cont_hist` (branch
      `iir3`): rejected after 500 games, -55.4 ±19.6 Elo, switched back off. Worse than its first
      two tries (-26, -35), so better move order did not help it.
- [x] Second gate for `cont_hist` on top of `history_malus` (branch `cont-hist2`): accepted after
      6,500 games, +6.8 ±5.1 Elo; champion `fb3ecad73e6f-88dc106b`. Its first gate was flat
      (+0.5 ±3.5 over 13,300 games).
- [x] Fourth gate for `lmp`, original values, checks never skipped (branch `lmp-checks`):
      rejected after 700 games, -37.4 ±16.2 Elo, switched back off. Same loss as the third try,
      so pruning quiet checks was not the cause.
- [x] Third gate for `lmp`, original values (`lmp_base` 3, `lmp_max_depth` 8), on top of
      `history_malus` (branch `lmp3`): rejected after 700 games, -39.9 ±15.6 Elo, switched back
      off. Better quiet-move order halved the loss (-82 and -70 before) but did not remove it.
- [x] Quiet-move history that can fall as well as rise: switch `history_malus` (branch
      `history-gravity`). A probe refuted saturation (1 of 8,192 cells at the cap after 80
      plies at depth 12) but found ~80% of cells at 0, so failed and untried quiets tied. Now
      the quiets tried before a cutoff lose what the cutoff move gains, and every update is
      pulled towards zero, in both history tables. Gate: accepted after 1,000 games,
      +31.7 ±13.7 Elo; champion `143e4b560376-88dc106b`.
- [x] Eight more search techniques, each behind its own switch in `engine/params/search.txt`
      (PR #68), gated one at a time on `search2-enable` against the champion of the moment, same
      network 88dc106bff3e2904. Accepted: `rfp` +60.8 ±17.7 Elo (600 games), `futility`
      +41.3 ±16.1 (600), `razoring` +18.7 ±9.7 (1,800); champion `5da9f757ae96-88dc106b`.
      Rejected and switched back off: `lmp` -82.3 ±24.4 (400), `iir` -26.3 ±13.7 (900), and
      three with no measurable gain, `cont_hist` +0.5 ±3.5 (13,300), `singular` +0.2 ±3.8
      (13,000), `probcut` +0.9 ±3.2 (19,800). The code stays in for later tries. Bench rows in
      `docs/bench.md`.
- [x] Tuning run `search2`: the seven numbers of `rfp`, `futility` and `razoring`, 10,000 games
      on the laptop from `main` at 8ba3694. Proposed `rfp_margin` 80→84, `fut_base` 100→93,
      `fut_margin` 100→97, `razor_margin` 250→258, depths unchanged: every move smaller than the
      run's own final step, so the owner chose not to write or gate them. Details in
      `docs/bench.md`, "Tuning run `search2`".
- [x] Second gates for `lmp` and `iir`, gentler values, on branch `search3`: `lmp` with
      `lmp_base` 5 and `lmp_max_depth` 5 rejected after 400 games, -70.4 ±20.1 Elo; `iir` from
      depth 6 rejected after 800 games, -34.9 ±15.6. Both switched back off with their old
      values. Check extensions were not missing: the search has extended by one ply in check
      since its first commit (2026-11-27). What remains is the quiet-move history, in `TODO.md`.

## 2026-12-12

- [x] Alternate which engine fastchess lists first in the tuning matches (`vektr-ops tune`), as
      the gate does since PR #61: odd seeds list `minus` first, so the ~5 Elo first-listed
      handicap no longer adds noise to every SPSA step.
- [x] Opening book and tablebases for the Lichess bot: polyglot book from Lichess broadcast games,
      local Syzygy (up to 5 pieces) and the online tablebase (up to 7); design in
      `docs/superpowers/specs/2026-12-11-book-and-tablebases-design.md` (PR #63). On the box:
      `vektr-ops book` built `bot/book/vektr.bin` (12,444 entries), `deploy/fetch-syzygy.sh`
      fetched 290 files (939 MB), and `vektr64` was restarted between games. The online
      tablebase never fired in the first 14 games (the bot had 6–18 s left at 7 pieces), so its
      `min_time` went from 20 s to 10 s (PR #64). In the 8 games after that: 33 book moves,
      50 local Syzygy moves and 23 online tablebase moves in 5 games; every tablebase verdict
      matched the final result.

## 2026-12-05

- [x] `HF_BURST_TOKEN` set in the laptop's and the box's `.env`: the fine-grained token
      `vektr64-burst`, read and write on `vektr64-nets` and `vektr64-data` only, no user-wide
      permissions. Pods (by hand and automatic rounds) now get it instead of the full `HF_TOKEN`.
- [x] Box pulled to `bc52c63` (README stats, tm2 values, Hermes docs); the status page's rating
      chart reads the history with the token from the next sync on. The owner pastes the updated
      Hermes prompt.
- [x] README rating chart and `LEADERBOARD.md` (bot blitz top 10 plus Vektr64's row), published
      daily by `.github/workflows/stats.yml` to the `stats` branch (PR #38); first run
      2026-12-05: Vektr64 #212 of 515 bots. This also covers the old item "Maintain the bot
      leaderboard's Top 100 in the repository" (the owner chose a top 10). The status page's
      rating chart reads the history with `LICHESS_TOKEN` again.
- [x] Dropped: "Test polish from stage 5c" (nothing was recorded about what it meant).
- [x] Second tuning run, `tm2`: the three `tm_*` values only, at the full gate time control (new
      `tune --full-tc`), 10,000 games on the laptop. `tm_divisor` 29→26, `tm_soft_pct` 52→53,
      `tm_hard_pct` 213→223; gate accepted after 1,500 games, +20 ±11 Elo (PR #36). Champion
      `1c64675e7386-c9ee099b`, anchor rating 2943 ±30, in `docs/bench.md`.

## 2026-12-04

- [x] Anchor rating of `c1051d2eabe1-c9ee099b`: 2925 ±30, in `docs/bench.md`.
- [x] The round unit's timeout is 4h, installed on the box (PR #33).
- [x] The ledger entry of `auto-20261204-1` closed by hand at $1.57, from RunPod's billing.
- [x] The first automatic round, `auto-20261204-1`, was accepted: network `c9ee099b76bb0f48`,
      +55 ±18 Elo after 800 games. The bot switched to it by itself; `main` now carries it.
- [x] The Hermes personal agent on the box can answer bot status questions: `docs/hermes.md`
      lists its read-only commands and rules and ends with the prompt to paste into it (PR #31).
- [x] `vektr-ops status` shows each open gate's games, Elo and LLR against its bounds (PR #31).
- [x] The bot accepts challenges from humans as well as bots (`only_bot: false`, PR #29); the
      box was pulled and the bot restarted between games.
- [x] Self-play shards arrived for network `3fad99202ea0ef13`: the first automatic round
      (`auto-20261204-1`) started at 08:17 UTC on 120 of them.
- [x] No engine branch needed a rebase: `net-h512` is the rejected 45-minute network, and
      `bot-accept-humans` changes only the bot's configuration.
- [x] Stage 5a review leftovers: self-play skips an unreadable round file; a round that fails
      after two launches keeps the last launch error in its reason; a closed ledger entry with a
      valid `cost` counts that cost whatever its `reserved`, and a huge integer `cost` no longer
      stops the step; tests refuse network connections; `CLAUDE.md` wrapped.

## 2026-12-03

- [x] Architecture diagram at the top of the README, explained in `docs/how-it-works.md`.

## 2026-12-02

- [x] Automatic rounds train 180 minutes instead of 45 (PR #22); the box's cap was raised to
      $10.00 a month.
- [x] Anchor rating of `c1051d2eabe1`: 2926 ±28, in `docs/bench.md` (PR #21).
- [x] `install-net` stores the network and its check file under `nets/<hash>`, so a by-hand
      promotion no longer breaks self-play on a checkout of another width (PR #21).
- [x] `vektr-ops burst --wait M` keeps trying every five minutes while no GPU is free (PR #21).
- [x] A failed engine build records cargo's error lines instead of the head of its output (PR #21).
- [x] The network-width lookups in `builds.py` return None when git cannot be run (PR #21).

## 2026-12-01

- [x] Box pulled to `5243306`; self-play runs again for network `3fad99202ea0ef13`.
