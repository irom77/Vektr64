# Threads and Pondering Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The engine searches on several threads (Lazy SMP) and ponders, and the bot on the box
uses 3 threads with pondering while the worker keeps 1 core, switched by one `.env` setting.

**Architecture:** The transposition table becomes lock-free and shared (`Arc<TT>`). A new `Pool`
(`engine/src/smp.rs`) owns one main `Searcher` and N-1 helpers on that table; the UCI loop drives a
`Pool` instead of a `Searcher`. Pondering is a shared `Ponder` flag in `Limits`: while it is set the
search ignores time, and `ponderhit` restarts the clock. On the ops side, `VEKTR_BOT_THREADS` sets
the bridge's `Threads` and `ponder`, and the worker's job count leaves the bot its cores.

**Tech Stack:** Rust (std threads and atomics, `cozy_chess`), Python 3 (typer, python-chess,
pytest), fastchess, lichess-bot.

**Spec:** `docs/superpowers/specs/2026-12-10-threads-and-ponder-design.md`

## Global Constraints

- With `Threads 1` the search is exactly as today: `engine/target/release/vektr bench 8` prints
  `461695 nodes`.
- `Threads` is advertised `default 1 min 1 max 64`. `Ponder` is advertised
  `type check default false` and its value is ignored.
- `bench` and `datagen` stay single-threaded with a private table per searcher.
- Exactly one `bestmove` per `go`. A ponder search never prints `bestmove` before `ponderhit` or
  `stop`.
- After `ponderhit` the soft and hard limits come from the `go ponder` clock with the engine's
  `Move Overhead`, measured from the moment `ponderhit` arrives.
- `VEKTR_BOT_THREADS` missing, empty, not a number or below 1 means 1, and with 1 nothing the bot
  or the worker does changes (worker keeps 2 jobs beside the bot).
- Nothing in this plan plays on Lichess or changes the box. Tests and matches run on the laptop.
  Commit and push only when the owner asks; never merge pull requests.
- Secrets live only in `.env`; never print them.
- Test commands: `(cd engine && cargo test --release)` and `uv run --project ops pytest ops/tests`.

## Review Focus

1. `stop` arriving while helpers are mid-iteration and the main thread already returned: the next
   `go` must not start while any helper still runs (Task 2: `pool_search_returns_with_no_helper_left`).
2. `ponderhit` after the search has already reached its depth limit or found a mate while
   pondering: the engine must then print `bestmove` promptly (Task 4:
   `ponderhit_after_finished_ponder_search_answers_at_once`).
3. `go ponder` followed by `stop` and a new `position`/`go` on a different move (python-chess's
   ponder miss): one `bestmove` for each `go`, the second for the new position (Task 4:
   `ponder_miss_then_new_go`).
4. `setoption name Threads` or `Hash` sent between games after a threaded search: params and
   network survive the rebuild (Task 3: `threads_change_keeps_params`).
5. `VEKTR_BOT_THREADS` larger than the machine's cores on the laptop: `play` clamps it and warns;
   the worker pauses rather than going negative (Task 6: `test_bot_threads_above_cores_is_clamped`,
   `test_concurrency_pauses_when_bot_takes_all_cores`).

---

### Task 1: Lock-free shared transposition table

**Files:**
- Modify: `engine/src/tt.rs`
- Modify: `engine/src/search.rs` (`Searcher.tt` field, `new`, `new_game`)
- Test: `engine/tests/tt.rs`

**Interfaces:**
- Produces: `TT: Send + Sync`; `TT::new(mb: usize) -> TT`, `TT::clear(&self)`,
  `TT::probe(&self, hash: u64, ply: usize) -> Option<Entry>`,
  `TT::store(&self, hash: u64, ply: usize, e: Entry)`, `TT::size_bytes(&self) -> usize`.
  `Searcher::with_table(tt: Arc<TT>) -> Searcher`, `Searcher::table(&self) -> Arc<TT>`.
  `Searcher::new(hash_mb)` still makes its own table.

- [ ] **Step 1: Write the failing tests** in `engine/tests/tt.rs`: change existing `let mut t` to
  `let t`, and add

```rust
#[test]
fn shared_table_survives_concurrent_writers() {
    let t = std::sync::Arc::new(TT::new(1));
    let workers: Vec<_> = (0..4u64).map(|w| {
        let t = t.clone();
        std::thread::spawn(move || {
            for i in 0..200_000u64 {
                let key = (i * 4 + w).wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1;
                let score = (key % 2000) as i32 - 1000;
                t.store(key, 0, Entry { mv: None, score, depth: (key % 50) as u8, bound: Bound::Lower });
                if let Some(e) = t.probe(key, 0) {
                    // A hit always carries the data stored with that same key.
                    assert_eq!((e.score, e.depth), (score, (key % 50) as u8));
                }
            }
        })
    }).collect();
    for w in workers { w.join().unwrap(); }
}

#[test]
fn clear_empties_a_shared_table() {
    let t = TT::new(1);
    t.store(42, 0, Entry { mv: None, score: 1, depth: 1, bound: Bound::Exact });
    t.clear();
    assert!(t.probe(42, 0).is_none());
}
```

- [ ] **Step 2: Run them to see them fail**

Run: `(cd engine && cargo test --release --test tt)`
Expected: compile error (`store` needs `&mut`).

- [ ] **Step 3: Implement** each slot as two `AtomicU64` (`check`, `data`): `data` packs
  score (16 bits), move (16), depth (8), bound (8); `check = key ^ data`. `probe` loads both
  (Relaxed) and treats `check ^ data != key` or bound 0 as a miss. Same index (`hash & mask`), same
  always-replace policy, same mate-score rebasing, 16 bytes per slot so `Hash` gives the same
  entry count. `Searcher.tt: Arc<TT>`; `new_game` still clears it.

- [ ] **Step 4: Run tests and the fingerprint**

Run: `(cd engine && cargo test --release) && engine/target/release/vektr bench 8 | tail -1`
Expected: all pass; `461695 nodes ...`.

- [ ] **Step 5: Commit**

```bash
git add engine/src/tt.rs engine/src/search.rs engine/tests/tt.rs
git commit -m "Engine: lock-free transposition table that threads can share"
```

### Task 2: The thread pool (Lazy SMP)

**Files:**
- Create: `engine/src/smp.rs` (add `pub mod smp;` in `engine/src/lib.rs`)
- Modify: `engine/src/search.rs` (helper id, published node count)
- Test: `engine/tests/smp.rs`

**Interfaces:**
- Consumes: `Searcher::with_table`, `Searcher::table` (Task 1).
- Produces, in `vektr::smp`:
  - `Pool::new(hash_mb: usize) -> Pool` (1 thread)
  - `set_threads(&mut self, n: usize)` (clamped to 1..=64), `threads(&self) -> usize`
  - `set_hash(&mut self, mb: usize)`, `set_param(&mut self, name: &str, value: i32) -> bool`,
    `params(&self) -> &Params`, `set_network(&mut self, net: Arc<Network>)`, `new_game(&mut self)`,
    `stop_flag(&self) -> Arc<AtomicBool>` — each applies to every member, and a rebuild (threads or
    hash) keeps params and network.
  - `search(&mut self, pos: &Position, limits: &Limits, on_iter: &mut dyn FnMut(&SearchResult, u64)) -> SearchResult`
- In `search.rs`: `Searcher::set_helper(&mut self, id: usize)` (0 = main) and
  `Searcher::node_counter(&self) -> Arc<AtomicU64>` (the searcher's node count, published at least
  every 2048 nodes and at the end of `search`).

- [ ] **Step 1: Write the failing tests** in `engine/tests/smp.rs`:
  - `one_thread_pool_matches_searcher`: for the four bench positions at depth 8, `Pool::new(16)`
    gives the same `nodes` and `best_move` as `Searcher::new(16)`.
  - `three_threads_find_mate_in_one`: FEN `6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1`, `Threads 3`,
    `Limits::depth(6)`: `best_move` is `a1a8`.
  - `three_threads_respect_the_clock`: startpos, `Threads 3`, `soft_ms 100, hard_ms 200`: returns
    within 400 ms with a legal move, and `result.nodes` is at least the `nodes` of the last
    `on_iter` call (the final count adds the helpers' nodes).
  - `pool_search_returns_with_no_helper_left`: start `search` with `Limits::infinite()` on a thread,
    set `stop_flag()` after 50 ms; `search` returns within 500 ms, then a second `search` at depth 4
    returns normally (helpers are joined; no deadlock).

- [ ] **Step 2: Run them to see them fail**

Run: `(cd engine && cargo test --release --test smp)`
Expected: compile error (`vektr::smp` missing).

- [ ] **Step 3: Implement `Pool`.** Members share one `Arc<TT>` and one stop flag. `search` runs
  helpers inside `std::thread::scope`, each on its own clone of `pos` with
  `Limits::infinite()` (keeping `limits.ponder`, Task 4) and a no-op `on_iter`; the main member
  runs with the real limits. When the main returns, it sets the stop flag and the scope joins the
  helpers before `search` returns. `on_iter` and the final result report the summed node counters.
  Helpers diversify: odd helper ids skip every other depth in iterative deepening (builder may
  pick another standard scheme). With 1 thread no helper thread is spawned.

- [ ] **Step 4: Run the tests and the fingerprint**

Run: `(cd engine && cargo test --release) && engine/target/release/vektr bench 8 | tail -1`
Expected: all pass; `461695 nodes ...`.

- [ ] **Step 5: Commit**

```bash
git add engine/src/smp.rs engine/src/lib.rs engine/src/search.rs engine/tests/smp.rs
git commit -m "Engine: Lazy SMP thread pool over the shared table"
```

### Task 3: UCI drives the pool; `Threads` up to 64

**Files:**
- Modify: `engine/src/uci.rs`
- Test: `engine/src/uci.rs` (unit tests), `engine/tests/uci.rs`

**Interfaces:**
- Consumes: `Pool` (Task 2).
- Produces: `Engine.searcher: Option<Box<Pool>>`, `Msg::Done(Box<Pool>)`; `setoption name Threads
  value N` calls `Pool::set_threads`; `Hash` calls `Pool::set_hash`.

- [ ] **Step 1: Write the failing tests**
  - unit `threads_change_keeps_params`: set `tm_divisor 20`, then `Threads 3`, then `Hash 8`;
    `params().tm_divisor == 20` and `threads() == 3`.
  - integration `threads_option_is_advertised_to_64`: `uci` output contains
    `option name Threads type spin default 1 min 1 max 64`.
  - integration `three_threads_answer_once`: `setoption name Threads value 3`,
    `position startpos`, `go movetime 300`, wait 1000 ms: exactly one `bestmove` line, legal move.

- [ ] **Step 2: Run them to see them fail**

Run: `(cd engine && cargo test --release uci)`
Expected: FAIL (`max 1`, no `threads()`).

- [ ] **Step 3: Implement**: replace `Searcher` with `Pool` in `Engine`; `set_option` gets a
  `"threads"` arm; the `"hash"` arm becomes `pool.set_hash(mb.clamp(1, 4096))` (the pool keeps
  params and network, so the reapply loop goes away); the stop flag is refreshed from the pool after
  any rebuild.

- [ ] **Step 4: Run tests and fingerprint**

Run: `(cd engine && cargo test --release) && engine/target/release/vektr bench 8 | tail -1`
Expected: all pass; `461695 nodes ...`.

- [ ] **Step 5: Commit**

```bash
git add engine/src/uci.rs engine/tests/uci.rs
git commit -m "Engine: Threads option up to 64, driven by the pool"
```

### Task 4: Pondering

**Files:**
- Modify: `engine/src/search.rs` (`Ponder`, `Limits.ponder`, time checks)
- Modify: `engine/src/smp.rs` (`Pool::ponder_move`)
- Modify: `engine/src/uci.rs` (`go ponder`, `ponderhit`, `bestmove ... ponder`, `Ponder` option)
- Modify: `docs/how-it-works.md` (one paragraph on threads and pondering)
- Test: `engine/tests/uci.rs`

**Interfaces:**
- Consumes: `Pool` (Tasks 2–3).
- Produces in `search.rs`:
  - `pub struct Ponder` (Debug) with `Ponder::new() -> Ponder` (pondering), `hit(&self)` (records
    the time since `new` and clears pondering), `is_pondering(&self) -> bool`,
    `hit_ms(&self) -> u64`.
  - `Limits.ponder: Option<Arc<Ponder>>` (default `None`).
  - In `Pool`: `ponder_move(&self, pos: &Position, result: &SearchResult) -> Option<Move>` —
    `result.pv[1]` when present, else the table's move for the position after `best_move` if it is
    legal there, else `None`.

- [ ] **Step 1: Write the failing integration tests** in `engine/tests/uci.rs`, with a helper
  `staged(steps: &[(&str, u64)]) -> String` that writes each line, then sleeps its milliseconds,
  and returns all output with the time each line arrived (relative to the last write before it):
  - `bestmove_names_a_ponder_move`: `position startpos`, `go depth 6` → the `bestmove` line matches
    `bestmove \S+ ponder \S+`.
  - `ponder_ignores_the_clock_until_ponderhit`: `position startpos moves e2e4`,
    `go ponder wtime 1000 btime 1000` then 1500 ms → no `bestmove` yet; `ponderhit` then 1000 ms →
    exactly one `bestmove`, arriving after `ponderhit`.
  - `ponderhit_limits_count_from_the_hit`: `go ponder wtime 2000 btime 2000 winc 0 binc 0`, wait
    1000 ms, `ponderhit` → `bestmove` within 500 ms of `ponderhit`.
  - `ponderhit_after_finished_ponder_search_answers_at_once`: `go ponder depth 2`, wait 500 ms (no
    `bestmove`), `ponderhit` → `bestmove` within 200 ms.
  - `ponder_stop_prints_one_bestmove`: `go ponder wtime 60000 btime 60000`, 300 ms, `stop` → exactly
    one `bestmove`.
  - `ponder_miss_then_new_go`: `position startpos moves e2e4`, `go ponder wtime 60000 btime 60000`,
    300 ms, `stop`, `position startpos moves d2d4`, `go movetime 200`, 600 ms → exactly two
    `bestmove` lines, the second legal for the `d2d4` position.
  - handshake asserts `option name Ponder type check default false`.

- [ ] **Step 2: Run them to see them fail**

Run: `(cd engine && cargo test --release --test uci)`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement**
  - `limits()` recognises `ponder` and sets `limits.ponder = Some(Arc::new(Ponder::new()))`; the
    engine keeps that `Arc` for `ponderhit`.
  - `ponderhit` calls `hit()` without stopping the search; with no ponder search running it is
    ignored. `setoption name Ponder` is accepted and ignored.
  - The searcher checks `soft_ms` and `hard_ms` only when not pondering, against
    `elapsed - hit_ms` — both the in-search hard check and the between-iterations soft check.
  - In the `go` thread: after `search` returns, while the ponder flag is still set and stop is not,
    wait (sleep 1 ms steps) before printing `bestmove`.
  - `bestmove <m> ponder <p>` when `ponder_move` gives one, else `bestmove <m>`.

- [ ] **Step 4: Run all engine tests and the fingerprint**

Run: `(cd engine && cargo test --release) && engine/target/release/vektr bench 8 | tail -1`
Expected: all pass; `461695 nodes ...`.

- [ ] **Step 5: Commit**

```bash
git add engine/src/search.rs engine/src/smp.rs engine/src/uci.rs engine/tests/uci.rs docs/how-it-works.md
git commit -m "Engine: pondering (go ponder, ponderhit, bestmove ponder)"
```

### Task 5: Prove it on the laptop: 3 threads against 1, and pondering without forfeits

**Files:**
- Create: `ops/src/vektr_ops/ponder_check.py`
- Test: `ops/tests/test_ponder_check.py`
- Modify: `docs/bench.md` (a "Threads and pondering" section with both results)

**Interfaces:**
- Produces: `python -m vektr_ops.ponder_check --engine PATH --games N --tc BASE+INC --threads T`
  prints `games N, forfeits F, errors E` and exits 1 when F or E is not 0. Pure helper
  `next_clock(remaining_s: float, used_s: float, inc_s: float) -> float`.

- [ ] **Step 1: Write the failing tests**: `test_next_clock_adds_increment_after_the_move`
  (`next_clock(10.0, 2.5, 1.0) == 8.5`), `test_negative_clock_is_a_forfeit` via a pure
  `forfeited(remaining_s) -> bool`, and a `@pytest.mark.slow` test that plays 1 game at `5+0.05`
  with the real binary (skipped when `engine/target/release/vektr` is missing) and expects
  `forfeits 0, errors 0`.

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project ops pytest ops/tests/test_ponder_check.py`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement** with python-chess, the same call lichess-bot makes: two
  `SimpleEngine.popen_uci` instances of the engine, each `configure({"Threads": T})`, games from
  startpos with colours alternating, each move `engine.play(board, Limit(white_clock=…,
  black_clock=…, white_inc=…, black_inc=…), ponder=True)`, wall time measured around the call and
  charged with `next_clock`. A game ends at game over, a forfeit, or 300 plies (draw).

- [ ] **Step 4: Run tests**

Run: `uv run --project ops pytest ops/tests`
Expected: all pass.

- [ ] **Step 5: Measure on the laptop** (wait until no other match uses the CPU):

```bash
(cd engine && cargo build --release)
uv run --project ops python -m vektr_ops.ponder_check --engine engine/target/release/vektr --games 30 --tc 180+2 --threads 3
cp engine/target/release/vektr state/vektr-smp
tools/fastchess -engine cmd=state/vektr-smp name=t3 option.Threads=3 option.Hash=64 \
  -engine cmd=state/vektr-smp name=t1 option.Threads=1 option.Hash=64 \
  -each tc=8+0.08 proto=uci -openings file=tools/8moves_v3.pgn format=pgn order=random \
  -rounds 2000 -games 2 -repeat -concurrency 2 -recover \
  -sprt elo0=0 elo1=10 alpha=0.05 beta=0.05 -pgnout file=state/smp-sprt.pgn
```

Expected: `ponder_check` prints `forfeits 0, errors 0`; fastchess reports the SPRT accepting H1
(3 threads stronger); no game in `state/smp-sprt.pgn` ends on time (`Termination` is never
`time forfeit`). If the SPRT accepts H0 or runs past 4,000 games, stop and report: 3 threads
should be clearly stronger, so that result means a bug.

- [ ] **Step 6: Record** both results (games, Elo ± margin, forfeits) in `docs/bench.md`, then commit:

```bash
git add ops/src/vektr_ops/ponder_check.py ops/tests/test_ponder_check.py docs/bench.md
git commit -m "Ops: ponder check; bench: 3 threads against 1 and pondering results"
```

### Task 6: The `VEKTR_BOT_THREADS` setting: bridge, worker, status, docs

**Files:**
- Modify: `ops/src/vektr_ops/botconfig.py` (`bot_threads`, `render`)
- Modify: `ops/src/vektr_ops/match.py` (`concurrency`)
- Modify: `ops/src/vektr_ops/gate.py` (`play`), `ops/src/vektr_ops/selfplay.py` (worker sizing),
  `ops/src/vektr_ops/cli.py` (`play`, `datagen`, `status`)
- Modify: `docs/runbook.md`, `docs/hermes.md`, `docs/box.md`
- Test: `ops/tests/test_botconfig.py`, `ops/tests/test_match.py`, `ops/tests/test_cli.py`

**Interfaces:**
- Produces:
  - `botconfig.bot_threads(env: dict[str, str]) -> int` — `VEKTR_BOT_THREADS` as an int ≥ 1;
    missing, empty, non-numeric or < 1 gives 1.
  - `botconfig.render(template, *, engine_dir, engine_name, hash_mb, threads: int = 1) -> dict` —
    sets `engine.uci_options.Threads = threads` and `engine.ponder = threads > 1`.
  - `match.concurrency(physical_cores, available_mb, bot_here, bot_threads: int = 1) -> int` — when
    the bot is here: 0 under 4 cores; else `jobs = min(2, physical_cores - bot_threads)`, 0 when
    `jobs <= 0` (the pause wins over memory), otherwise `max(1, min(jobs, available_mb //
    MB_PER_GAME))`. Not here: unchanged. (`min(2, …)` keeps today's 2 jobs when the setting is 1.)

- [ ] **Step 1: Write the failing tests**
  - `test_bot_threads_parses_and_defaults`: `{}`→1, `{"VEKTR_BOT_THREADS": "3"}`→3, `"0"`→1,
    `"x"`→1, `""`→1.
  - `test_render_sets_threads_and_ponder`: threads 3 → `Threads == 3`, `ponder is True`; threads 1
    → `Threads == 1`, `ponder is False`.
  - `test_concurrency_leaves_the_bot_its_threads`: `(4, 8000, True, 1) == 2`,
    `(4, 8000, True, 3) == 1`, `(8, 8000, True, 3) == 2`, `(22, 64000, False, 3) == 21`.
  - `test_concurrency_pauses_when_bot_takes_all_cores`: `(4, 8000, True, 4) == 0`,
    `(4, 100, True, 4) == 0`, `(3, 8000, True, 1) == 0`.
  - `test_bot_threads_above_cores_is_clamped`: `play --dry-run` with `VEKTR_BOT_THREADS=99` and
    `gate_mod.machine` patched to `(4, 8000)` prints `Threads: 4` and a line starting `warning:`.
  - `test_dry_run_shows_threads_and_ponder`: with `VEKTR_BOT_THREADS=3`, output contains
    `Threads: 3` and `ponder: true`.
  - `test_status_shows_bot_threads`: `status` with `VEKTR_BOT_THREADS=3` prints
    `bot threads: 3, ponder on`; without it `bot threads: 1, ponder off`.

- [ ] **Step 2: Run them to see them fail**

Run: `uv run --project ops pytest ops/tests/test_botconfig.py ops/tests/test_match.py ops/tests/test_cli.py`
Expected: FAIL.

- [ ] **Step 3: Implement**; callers pass `bot_threads(load_env(root))`: `gate.play` (it has
  `root`), the worker's self-play sizing in `selfplay.py`, and the `datagen` command. `play` uses
  `min(bot_threads(env), physical cores)` and echoes `warning: VEKTR_BOT_THREADS=<n> is above this
  machine's <c> cores; using <c>` when clamped. `status` prints the `bot threads:` line right after
  `service:`.

- [ ] **Step 4: Docs in the same branch**
  - `docs/runbook.md`: a "Threads and pondering" section (the setting, `VEKTR_BOT_THREADS=3` on
    the box, restart `vektr64` to apply, the worker keeps `min(2, cores - threads)` games, 4 pauses
    it during games, the `status` line); mention it under "Changing how it plays".
  - `docs/hermes.md`: the `bot threads:` status line in the commands table, the explanations and
    the paste-in prompt.
  - `docs/box.md`: the core split (bot 3, worker 1) and that the setting lives only in the box's
    `.env`.

- [ ] **Step 5: Run all tests**

Run: `uv run --project ops pytest ops/tests`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add ops/src/vektr_ops ops/tests docs/runbook.md docs/hermes.md docs/box.md
git commit -m "Ops: VEKTR_BOT_THREADS sets the bot's threads and pondering; the worker leaves it the cores"
```

### Task 7: Hand-over to the owner (no code)

- [ ] **Step 1:** Add a row to `docs/bench.md`'s bench table for the final commit (node count
  `461695`, "threads and pondering, 1-thread search unchanged").
- [ ] **Step 2:** Report to the owner: test results, the SPRT, the ponder check, and the steps that
  need their go-ahead, in order: push and open a pull request; after merge, `vektr-ops gate <ref>`
  for the engine change; then on the box `VEKTR_BOT_THREADS=3` in `.env`, `sudo systemctl restart
  vektr64`, and watch the first games for time forfeits.
