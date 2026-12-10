# The bot uses the box's spare cores: threads and pondering

Date: 2026-12-10. Status: design, approved approach.

## Why

The owner wants a higher Lichess rating (blitz, 2403 at the time of writing). During a game the
bot thinks on one core of the box's four and does nothing on the opponent's time:

- the engine advertises `Threads` with `max 1` and searches on one thread;
- `ponder: false` in `bot/config.template.yml`, and the engine has no `go ponder`/`ponderhit`;
- the worker (`vektr64-worker.service`, `Nice=19`) plays 2 gate or self-play games beside it.

Using more of the box during games is the cheapest gain on the table: it costs no money and no
change to the network. Typical figures for engines at this level (not measured on Vektr64) are
+80 to +120 Elo for 4 threads over 1, and +30 to +60 for pondering in blitz.

## Goals

- The engine searches on N threads (Lazy SMP) when `setoption name Threads value N`, N up to 64.
- The engine ponders: `go ponder`, `ponderhit`, and `bestmove <move> ponder <move>`.
- On the box the bot plays with 3 threads and pondering on; the worker keeps 1 core.
- The split is one setting in `.env`, so the owner can change it later without a code change.
- The gain of 3 threads over 1 is measured before the bot uses it.

## Non-goals

- No opening book, no tablebases, no online move sources. The owner ruled these out: every move
  stays the engine's own.
- No new search techniques (futility, singular extensions and so on): separate later work.
- No change to the gate: it keeps testing engine changes at 1 thread per side.
- No rented compute.

## Anti-goals (a failure even if it works)

- **The bot loses on time** because of threads or pondering (a stuck helper thread, a `stop` that
  comes late, time measured from the wrong moment after `ponderhit`).
- **The 1-thread engine changes behaviour.** With `Threads 1` the search must be exactly as today:
  `vektr bench` node count unchanged (`docs/bench.md`, last row 461,695), so the gate, tuning and
  self-play see no difference.
- **Self-play stops on the box.** Option A keeps one worker core; the worker must not be starved
  to zero by the change.
- **The bot plays with the new settings before the owner says so.** Changing what the bot plays
  needs the owner's go-ahead (CLAUDE.md).

## The decision on cores (owner's)

The box has 4 physical cores (8 hardware threads, `docs/box.md`). The owner chose **A: the bot 3
threads, the worker 1**, over all 4 for the bot with the worker paused during games, and over 2
and 2.

## Approaches considered

For multi-threaded search:

1. **Lazy SMP (chosen).** Every thread searches the same root with its own move-ordering state
   and accumulators; they share only the transposition table and the stop flag. Simple, the
   standard in nearly all modern engines, and it scales well to 4 threads.
2. Young-brothers-wait / split points (YBWC). Better in theory at high thread counts, much more
   code and harder to get right; no benefit at 3 threads.
3. Root splitting (threads take different root moves). Simple but scales badly; dropped.

For using the opponent's time:

1. **UCI pondering (chosen).** lichess-bot already supports it (`engine.ponder`), python-chess
   handles `ponderhit`. The engine guesses the reply (second move of its PV) and searches that
   position.
2. Keeping the transposition table warm only (no pondering). Already happens; gains little.

## Design

### Engine (`engine/`)

**Shared transposition table.** `TT` becomes safe to share between threads (`Arc<TT>`) without
locks: each slot is stored as atomics, and a torn read (one thread's key with another's data) must
be detected and treated as a miss, for example by storing the key XOR-ed with the data (the usual
"lockless hashing" trick) or by a check of the key bits packed in the same 64-bit word. Which
layout is the builder's call; requirements:

- the single-thread behaviour (what is stored, replaced and found) stays exactly as today, so the
  bench node count is unchanged;
- `Hash` still sets the size in MiB; `clear` (on `ucinewgame`) still empties it;
- self-play (`datagen.rs`, one `Searcher` per thread with a 4 MiB table) keeps a private table per
  thread, as now.

**Threads.** `Threads` is advertised `default 1 min 1 max 64`. With N threads, `go` starts one
main searcher and N-1 helpers on the same position and the same shared table:

- Each helper has its own `Searcher` state (history, killers, PV, accumulators, node count) built
  with the same network and parameters as the main one. Helpers persist between moves (keeping
  their history), and are rebuilt when `Threads`, `Hash`, `EvalFile` or a parameter changes.
- Helpers diversify in the usual way: odd helpers start one depth higher (or skip some depths);
  the exact scheme is the builder's call.
- The **main thread alone** decides the time (soft and hard limits), prints `info`, and chooses
  the `bestmove`. When it stops, it sets the shared stop flag and waits for the helpers before
  printing `bestmove`, so no helper is still running at the next `go`.
- `info ... nodes` and `nps` report the sum over all threads.
- `bench` and `datagen` stay single-threaded.

**Pondering.**

- `Ponder` is advertised (`option name Ponder type check default false`); its value is ignored
  (the GUI decides when to ponder).
- `bestmove` carries `ponder <move>` when the PV has a second move. If it does not, the engine may
  probe the table for a reply; when there is none it prints `bestmove <move>` alone.
- `go ponder <clock>` starts an unlimited search on the position after the guessed move. The clock
  values are kept. On `ponderhit` the search continues, and the soft and hard limits are computed
  from that clock **and measured from the moment `ponderhit` arrives**; the search may stop at once
  if the soft limit has already passed. The engine's `Move Overhead` applies exactly as for a
  normal `go`. On `stop` during a ponder search the engine prints its
  `bestmove` (the GUI throws it away) and is ready for the next `position`/`go`.
- A ponder search never prints `bestmove` on its own before `ponderhit` or `stop`, even at a
  depth limit or a mate score (UCI rule).

### Bridge and ops (`ops/`, `bot/`)

- `.env` on the box: `VEKTR_BOT_THREADS=3`. Missing means 1, so nothing changes until the owner
  sets it. The ops code reads it with `load_env` like the other settings.
- `vektr-ops play` (`botconfig.render`) writes `Threads` from that setting into
  `engine.uci_options`, and turns `engine.ponder` on when it is more than 1 (pondering with one
  thread would take the worker's core too). `--dry-run` shows both.
- The worker leaves the bot its cores: `match.concurrency` (used by gate games and self-play) gives
  `physical cores - VEKTR_BOT_THREADS` jobs when the bot is on this machine (today a fixed 2), and
  0 (pause) when that is 0 or less. With 4 cores and 3 threads that is 1. The rule for machines
  under 4 cores (0 jobs) stays.
- `concurrency` takes the bot's thread count as a parameter (`bot_threads`); the callers
  (`gate.play`, `selfplay`, the `datagen` and `tune` commands) read `VEKTR_BOT_THREADS` through
  `load_env` and pass it. The pause wins over the memory floor: when the bot is here and
  `physical cores - bot_threads` is 0 or less, the result is 0 whatever the memory; otherwise it is
  that number capped by memory as today, at least 1. *(Builder's call, settled in review.)*
- If `VEKTR_BOT_THREADS` is above the machine's physical cores, `play` uses the core count and
  prints a warning. *(Builder's call.)*
- `Hash` sizing stays as it is.
- One search at a time: lichess-bot plays one game at a time (`challenge.concurrency: 1`, its only
  game limit), and a ponder search is the only search between the bot's moves, so the bot never
  needs more than `VEKTR_BOT_THREADS` cores. Gate and self-play engines already set `Threads 1`
  (`gate.ENGINE_OPTIONS`; `datagen` is single-threaded) and stay that way.
- `vektr-ops status` adds one line, `bot threads: 3, ponder on` (or `1, ponder off`).

### Measuring before the bot uses it

The bot keeps playing on the box; nothing moves to the laptop. The checks below run once, on the
laptop, before the box changes: on the box they would take CPU from rated games, and its 4 cores
are too few for a 3-threads-against-1 match.

- **Correctness:** engine tests for the shared table (several threads writing and reading, no
  crash, torn entries rejected), for `go ponder` / `ponderhit` / `stop` sequences (exactly one
  `bestmove` per `go`, time limits counted from `ponderhit`), and for helpers stopping with the
  main thread.
- **1 thread unchanged:** `vektr bench` gives the same node count as before the change.
- **Strength:** an SPRT on the laptop between the same engine at `Threads 3` and at `Threads 1`,
  at the gate time control and at 3+2, with fastchess (`-concurrency` sized so threads do not
  exceed the physical cores). Expect a clear gain; a result near zero means something is wrong.
  A bare-bones command or script is fine; it does not have to go into the gate's store.
- **No losses on time:** the SPRT games show no time forfeits. Pondering is checked locally,
  with no Lichess game: a small python-chess script plays the engine against itself (or against
  the 1-thread engine) with `engine.play(..., ponder=True)` at 3+2 and at a fast control. That is
  the same python-chess call lichess-bot makes, so it exercises the real `go ponder` /
  `ponderhit` / `stop` path. A few dozen games with no forfeit and exactly one `bestmove` per
  `go` pass. *(Builder's call.)* Nothing in the work plays on Lichess: the first live games are
  rollout step 3, after the owner's go-ahead.
- The laptop has 11 physical cores, enough for the SPRT of 3 threads against 1 at 2 games at a
  time (4 cores a game, one left free).
- The engine change itself goes through the gate as usual (at 1 thread it should be neutral).

### Rollout

1. Engine change merged after its gate; bench row in `docs/bench.md` notes threads and ponder.
2. Ops change merged.
3. The owner gives the go-ahead, then sets `VEKTR_BOT_THREADS=3` on the box and restarts
   `vektr64`. The first games are watched for time forfeits (`vektr-ops status`, the bot's games).
4. Success: no time forfeits, and over the following weeks the blitz rating rises. The rating moves
   slowly (deviation 45), so the SPRT, not the rating, is the evidence that the change is better.

### Docs to update in the same branch

- `docs/runbook.md`: the `VEKTR_BOT_THREADS` setting, how to change it, what the worker does with
  the rest; `play`'s dry-run output.
- `docs/hermes.md`: the new `status` line.
- `docs/box.md`: the core split on the box.
- `docs/how-it-works.md`: one paragraph on threads and pondering.

## Left to the builder

- The lockless table layout and the torn-read check.
- The helper diversification scheme.
- How the ponder move is found when the PV is one move long.
- How the SPRT of 3 threads against 1 is run (a script, or a `vektr-ops` option).
- Splitting the work into engine and ops branches, or one branch.
