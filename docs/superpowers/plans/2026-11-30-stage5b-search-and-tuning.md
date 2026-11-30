# Stage 5b: Search Techniques and Parameter Tuning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The engine gains five search techniques, each behind its own switch so each can be gated alone, and a tuner that proposes better search and time constants from games played on the laptop.

**Architecture:** Every search and time constant moves into one text file, `engine/params/search.txt`, compiled into the binary and also settable as a UCI option. Each new technique is written with its switch at 0, so merging the code changes nothing about how the engine searches; a technique is turned on later by a one-line commit that goes through the normal gate. The tuner (`vektr-ops tune`) plays the same binary against itself with two slightly different parameter sets (SPSA) and writes the result back to the params file, which is again a commit that must pass the gate.

**Tech Stack:** Rust (`engine/`, only dependency `cozy-chess`); Python 3 (uv, typer, pytest) in `ops/`; `fastchess` for games. No trainer changes, no rented compute.

**Spec:** `docs/superpowers/specs/2026-11-27-vektr64-design.md` ("The engine": Search, Parameters; "The self-improvement loop": the paragraph after step 5; build order item 5; "Left to the builder").

**Scope:** Second of the three Stage 5 plans. 5a (automatic rounds) is merged and on. 5c (larger networks) gets its own plan.

**Two calls made here, both the builder's under the spec:**

- The params file lives in `engine/params/`, not the repo-root `params/` of the spec's layout table, because a version is built from `git archive <commit> engine` and nothing outside `engine/` reaches the build.
- The tuning method is SPSA, run by hand on the laptop only. It costs no money and never runs beside rated play.

## Global Constraints

- Only `cozy-chess` move generation is borrowed. Search, pruning, exchange evaluation and tuning code are written here; no code is copied from another engine.
- Nothing is promoted that has not passed the gate: a switch turned on, or a tuned parameter set, is a commit gated like any other. This plan's code tasks turn nothing on.
- **With every switch at 0 the search is unchanged.** After every engine task, `(cd engine && cargo run --release -q -- bench)` prints `28450838 nodes …` (the `docs/bench.md` value for network `d68bb16d42047a19`). If `engine/nets/default.vknn` has changed since this plan was written, the implementer records the node count before starting and that number is the invariant instead.
- Switches and their defaults in this plan: `pvs = 0`, `null_move = 0`, `lmr = 0`, `see = 0`, `aspiration = 0`.
- Single-threaded search. No new crates.
- Secrets live only in the git-ignored `.env`; never read, printed, logged or committed. No task contacts RunPod, Hugging Face or Lichess; tests use fakes.
- The tuner refuses to run on the machine that plays rated games (`match.bot_here()`).
- Engine tests: `(cd engine && cargo test --release)`. Ops tests: `(ulimit -v 6000000; timeout -s KILL 280 uv run --project ops pytest ops/tests -q -p no:cacheprovider)`. Both all passing, no warnings (`cargo build --release` prints no warnings either).
- Work on branch `stage5b-search-and-tuning`. Commit messages end with `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.

## Review Focus

1. **A switch that is off still changes the search.** Any restructuring for a technique (a re-search loop, a new argument, a different move order among equals) must leave the node count identical with the switch at 0. (Bench invariant after every task; Task 1 test pins it per parameter.)
2. **Null move where passing is not safe:** in check, straight after another null move, with only king and pawns, or near a mate score. It must be skipped there, and a null-move cutoff never returns or stores a mate score. (Task 3 tests.)
3. **A search cut off mid-iteration** inside a reduced search, a null-window re-search or an aspiration retry. The move returned is the last fully completed iteration's, never a move from a failed-low or aborted window. (Tasks 2, 4, 6 tests.)
4. **Exchange evaluation on awkward captures:** en passant, a capture that promotes, a piece that is pinned or uncovers an attacker behind it, a king capturing a defended piece. A wrong sign here silently drops winning captures from quiescence. (Task 5 tests.)
5. **The tuner is interrupted or an engine misbehaves:** Ctrl-C mid-batch, a batch with no valid games, a value at its bound. State is saved per iteration, a resumed run does not replay or double-count an iteration, values never leave `min..max`, and a batch with no games moves nothing. (Task 7 tests.)

---

### Task 1: Parameters in one file

**Files:**
- Create: `engine/params/search.txt`, `engine/src/params.rs`
- Modify: `engine/src/lib.rs`, `engine/src/search.rs`, `engine/src/ordering.rs`, `engine/src/time.rs`, `engine/src/uci.rs`
- Test: `engine/tests/params.rs` (new), `engine/tests/uci.rs`, `engine/tests/time.rs`

**Interfaces:**
- Produces the file format: one parameter per line, `name value min max`, `#` starts a comment, blank lines ignored. Contents for this task (later tasks append their lines):

```text
# Time management (engine/src/time.rs)
tm_divisor 30 10 60
tm_soft_pct 50 20 100
tm_hard_pct 200 100 400
# Move ordering (engine/src/ordering.rs)
history_max 70000 10000 79000
```

- Produces `pub struct Params` with one public `i32` field per parameter, `#[derive(Clone, Debug, PartialEq)]`.
- Produces `Params::default()` (parses `include_str!("../params/search.txt")`; panics with the line if the file is malformed, a field has no line, or a line names no field), `Params::set(&mut self, name: &str, value: i32) -> bool` (clamps to `min..=max`; false for an unknown name), `Params::get(&self, name: &str) -> Option<i32>`, `params::spec() -> Vec<(&'static str, i32, i32, i32)>` (name, default, min, max, in file order).
- Produces `Searcher::params(&self) -> &Params` and `Searcher::set_param(&mut self, name: &str, value: i32) -> bool`. `Searcher::new` starts from `Params::default()`.
- Changes `time::allocate(clock: &Clock, overhead_ms: i64, p: &Params) -> (u64, u64)`: divisor `tm_divisor` (still clamped `2..=tm_divisor` for `moves_to_go`), soft = `target * tm_soft_pct / 100`, hard = `target * tm_hard_pct / 100`, other clamps as now.
- UCI: `uci` prints one `option name <name> type spin default <d> min <lo> max <hi>` per parameter after the existing four; `setoption name <name> value <n>` sets it on the live searcher and is remembered when `Hash` rebuilds the searcher. Names match case-insensitively. A non-numeric value is ignored.

- [ ] **Step 1: Write the failing tests**

```rust
// engine/tests/params.rs
#[test]
fn defaults_come_from_the_file() {
    let p = Params::default();
    assert_eq!((p.tm_divisor, p.tm_soft_pct, p.tm_hard_pct, p.history_max), (30, 50, 200, 70000));
}

#[test]
fn spec_lists_every_parameter_once_with_its_range() {
    let s = vektr::params::spec();
    assert_eq!(s[0], ("tm_divisor", 30, 10, 60));
    let mut names: Vec<_> = s.iter().map(|x| x.0).collect();
    names.dedup();
    assert_eq!(names.len(), s.len());
    assert!(s.iter().all(|&(_, d, lo, hi)| lo <= d && d <= hi));
}

#[test]
fn set_clamps_and_rejects_unknown_names() {
    let mut p = Params::default();
    assert!(p.set("tm_divisor", 999));
    assert_eq!(p.tm_divisor, 60);
    assert!(p.set("TM_Divisor", -5));
    assert_eq!(p.get("tm_divisor"), Some(10));
    assert!(!p.set("no_such_thing", 1));
}

#[test]
fn every_parameter_at_its_default_leaves_the_search_unchanged() {
    // For each (name, default, ..) in spec(): a searcher with set_param(name, default) searches the
    // four bench positions to depth 5 with exactly the node counts of an untouched searcher.
}
```

`engine/tests/uci.rs`: `uci` output contains `option name tm_divisor type spin default 30 min 10 max 60`; after `setoption name tm_divisor value 20`, then `setoption name Hash value 8`, a `go wtime 60000 btime 60000` search still uses divisor 20 (assert through a `time::allocate` call with the same `Params`, or expose the limits the way the existing uci tests do); `setoption name tm_divisor value abc` changes nothing.

`engine/tests/time.rs`: existing cases pass `&Params::default()` and keep their expected numbers; one new case with `tm_divisor = 20`.

- [ ] **Step 2: Run them and see them fail**

Run: `(cd engine && cargo test --release --test params)`; expected: does not compile (`params` module missing).

- [ ] **Step 3: Implement**

`params.rs` declares the fields once through a small `macro_rules!` list so the struct, `get`, `set` and the "every field has a line" check cannot drift apart. `ordering.rs` takes `history_max` from the `Params` passed in by the searcher instead of the `HISTORY_MAX` constant; the other ordering constants stay constants. `datagen.rs` and `bench.rs` need no change (they use `Searcher::new`).

- [ ] **Step 4: Verify**

Run: `(cd engine && cargo test --release)`: all pass. Run: `(cd engine && cargo run --release -q -- bench)`: `28450838 nodes`.

- [ ] **Step 5: Commit** `feat(engine): search and time constants live in engine/params/search.txt`

---

### Task 2: Principal-variation search (switch `pvs`)

**Files:**
- Modify: `engine/params/search.txt`, `engine/src/params.rs`, `engine/src/search.rs`
- Test: `engine/tests/search.rs`

**Interfaces:**
- Consumes: `Params`, `Searcher::set_param`.
- Produces: params line `pvs 0 0 1` under a new comment `# Search techniques: 0 = off, 1 = on`.
- Produces in `engine/tests/search.rs` two helpers later tasks reuse: `fn searcher_with(settings: &[(&str, i32)]) -> Searcher` and `fn nodes_at(s: &mut Searcher, fen: &str, depth: u32) -> u64`; and the constant `TACTICS: &[(&str, u32, &str)]` (fen, depth, best move) holding the positions of the existing tests `mate_in_one`, `mate_in_two`, `wins_a_hanging_queen`, `finds_the_fine_70_key_move`.

With `pvs = 1`: in `negamax`, the first move of a node is searched with the full window; every later move with the null window `(-alpha - 1, -alpha)` and, when its score is above alpha and below beta, searched again with the full window. With `pvs = 0` the code path is today's.

- [ ] **Step 1: Write the failing tests**

```rust
#[test]
fn pvs_solves_the_tactics() {
    for &(fen, depth, mv) in TACTICS {
        let mut s = searcher_with(&[("pvs", 1)]);
        let mut p = Position::from_fen(fen).unwrap();
        let r = s.search(&mut p, &Limits::depth(depth), &mut |_, _| {});
        assert_eq!(p.move_to_uci(r.best_move.unwrap()), mv, "{fen}");
    }
}

#[test]
fn pvs_gives_the_same_score_as_plain_alpha_beta() {
    // Fresh searchers, the four bench positions, depth 6: scores equal with pvs 0 and pvs 1
    // (the transposition table can make node counts differ, not the minimax value at these depths;
    // if a position's score does differ, clear the table per iteration is NOT the fix: report it).
}

#[test]
fn pvs_changes_the_node_count() {
    // Second bench position, depth 7: nodes_at with pvs 1 != nodes_at with pvs 0.
}

#[test]
fn pvs_pv_is_legal_and_starts_with_the_best_move() { /* as pv_is_a_legal_line_starting_with_best_move, pvs 1 */ }

#[test]
fn pvs_cut_off_mid_search_returns_the_last_completed_iteration() {
    // Limits { nodes: Some(20_000), .. } from the second bench position with pvs 1: the returned
    // best_move equals the best_move reported by the last on_iter call, and is legal.
}
```

- [ ] **Step 2: Run and see them fail** (`set_param("pvs", 1)` returns false → `searcher_with` panics on an unknown name).
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify:** `cargo test --release` all pass; bench prints `28450838 nodes`.
- [ ] **Step 5: Commit** `feat(engine): principal-variation search, off by default`

If the equal-score test fails because of table interactions rather than a bug, stop and report DONE_WITH_CONCERNS with the position and both scores; do not weaken the test on your own.

---

### Task 3: Null-move pruning (switch `null_move`)

**Files:**
- Modify: `engine/params/search.txt`, `engine/src/params.rs`, `engine/src/position.rs`, `engine/src/search.rs`
- Test: `engine/tests/search.rs`, `engine/tests/position.rs`

**Interfaces:**
- Produces params lines: `null_move 0 0 1`, and under `# Null move`: `null_min_depth 3 2 6`, `null_base 3 2 5`, `null_depth_div 4 2 8`.
- Produces `Position::play_null(&mut self) -> bool`: passes the turn (cozy-chess `Board::null_move`), pushes the new hash on the history like `play`; returns false and changes nothing when the side to move is in check. `undo_to` undoes it like any move.
- `negamax` gains a parameter saying whether a null move is allowed at this node (false at the root, false for the node directly after a null move).

With `null_move = 1`, in `negamax` after the table probe and before move generation, when all of these hold: null allowed, not in check, `ply > 0`, `depth >= null_min_depth`, `beta` is not a mate score (`beta.abs() < MATE - MAX_PLY as i32`), the static evaluation is at least `beta`, and the side to move has a piece other than king and pawns: play the null move, copy `accs[ply]` to `accs[ply + 1]`, search `-negamax(depth - 1 - R, ply + 1, -beta, -beta + 1)` with `R = null_base + depth / null_depth_div`, undo. If the score is `>= beta` return `beta` when the score is a mate score, else the score. Nothing is stored in the table for a null-move cutoff.

- [ ] **Step 1: Write the failing tests**

```rust
// engine/tests/position.rs
#[test]
fn a_null_move_passes_the_turn_and_undoes_cleanly() { /* startpos: side flips, undo_to restores board and history length */ }
#[test]
fn no_null_move_when_in_check() { /* play_null returns false, position unchanged */ }

// engine/tests/search.rs
#[test]
fn null_move_solves_the_tactics() { /* TACTICS with ("null_move", 1) */ }

#[test]
fn null_move_searches_fewer_nodes() {
    // Second and fourth bench positions, depth 7: nodes with null_move 1 < nodes with null_move 0.
}

#[test]
fn null_move_is_not_tried_with_only_king_and_pawns() {
    // "8/k7/3p4/p2P1p2/P2P1P2/8/8/K7 w - - 0 1" (the fine-70 position), depth 12:
    // node count with null_move 1 == node count with null_move 0.
}

#[test]
fn null_move_still_sees_it_is_being_mated() { /* as sees_it_is_being_mated, null_move 1: same mate score */ }

#[test]
fn null_move_mate_distance_is_exact() { /* as mate_in_two with null_move 1: score == MATE - 3 */ }

#[test]
fn null_move_accumulators_match_refresh() {
    // Debug-assert path: run the existing incremental_accumulators_match_refresh_at_every_node
    // body with null_move 1.
}
```

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify:** all tests pass; bench `28450838 nodes`.
- [ ] **Step 5: Commit** `feat(engine): null-move pruning, off by default`

---

### Task 4: Late-move reductions (switch `lmr`)

**Files:**
- Modify: `engine/params/search.txt`, `engine/src/params.rs`, `engine/src/search.rs`
- Test: `engine/tests/search.rs`

**Interfaces:**
- Produces params lines: `lmr 0 0 1`, and under `# Late-move reductions (base and div in hundredths)`: `lmr_min_depth 3 2 6`, `lmr_min_moves 3 1 8`, `lmr_base 75 0 200`, `lmr_div 225 100 400`.
- Produces a reduction table in the `Searcher`, `[[u8; 64]; 64]` indexed `[depth.min(63)][move_number.min(63)]`, value `floor(lmr_base / 100 + ln(depth) * ln(move_number) / (lmr_div / 100))` clamped to `0..=depth - 2`, rebuilt whenever `set_param` changes `lmr_base` or `lmr_div`.

With `lmr = 1`: a move is reduced when `depth >= lmr_min_depth`, it is at least the `lmr_min_moves`-th move tried at the node (counting from 0), it is quiet (no capture, no promotion), the node is not in check, and the move does not give check. It is searched at `depth - 1 - r` with the null window `(-alpha - 1, -alpha)`; if that score is above alpha it is searched again at `depth - 1` (null window when `pvs = 1` and it is not the first move, followed by the usual full-window re-search; full window when `pvs = 0`). `r` comes from the table, minus 1 (not below 0) when the move is a killer at this ply.

- [ ] **Step 1: Write the failing tests**

```rust
#[test]
fn lmr_solves_the_tactics() { /* TACTICS with ("lmr", 1), each at its listed depth + 2 */ }
#[test]
fn lmr_with_pvs_solves_the_tactics() { /* ("lmr", 1), ("pvs", 1) */ }
#[test]
fn lmr_searches_fewer_nodes() { /* bench positions 2 and 4, depth 8: fewer with lmr 1 */ }
#[test]
fn lmr_never_reduces_into_quiescence_or_below() {
    // depth 3 from startpos with lmr 1, lmr_base 200, lmr_div 100: completes, best move legal,
    // reported depth == 3.
}
#[test]
fn lmr_table_follows_its_parameters() {
    // nodes at depth 8 on bench position 2 differ between lmr_base 75 and lmr_base 150 (lmr 1),
    // and are identical between them with lmr 0.
}
#[test]
fn lmr_cut_off_mid_search_returns_the_last_completed_iteration() { /* as the pvs test */ }
```

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify:** all tests pass; bench `28450838 nodes`.
- [ ] **Step 5: Commit** `feat(engine): late-move reductions, off by default`

---

### Task 5: Static exchange evaluation (switch `see`)

**Files:**
- Create: `engine/src/see.rs`
- Modify: `engine/src/lib.rs`, `engine/params/search.txt`, `engine/src/params.rs`, `engine/src/ordering.rs`, `engine/src/search.rs`
- Test: `engine/tests/see.rs` (new), `engine/tests/search.rs`

**Interfaces:**
- Produces `pub fn see(board: &Board, mv: Move) -> i32`: the material won or lost (pawn 100, knight 300, bishop 300, rook 500, queen 900, king 10000) by `mv` followed by the best sequence of recaptures on the destination square, each side free to stop. Handles en passant (the captured pawn is not on the destination square), promotion (the pawn becomes the promoted piece; gain includes `piece - 100`), attackers uncovered behind a piece that has captured (sliders along the same line), and a king that may capture only when no enemy attacker remains.
- Produces params line `see 0 0 1`.

With `see = 1`:
- Ordering (`History::score`): a capture with `see < 0` scores `-100_000 + see` (after all quiet moves); other captures as now.
- Quiescence: when not in check, a capture with `see < 0` is skipped.

- [ ] **Step 1: Write the failing tests**

```rust
// engine/tests/see.rs — each case: (fen, move, expected)
const CASES: &[(&str, &str, i32)] = &[
    ("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5", 100),              // free pawn
    ("4k3/8/4p3/3p4/4P3/8/8/4K3 w - - 0 1", "e4d5", 0),              // pawn for pawn
    ("4k3/8/4p3/3p4/8/8/3Q4/4K3 w - - 0 1", "d2d5", -800),           // queen takes defended pawn
    ("4k3/8/4p3/3p4/8/8/3R4/3RK3 w - - 0 1", "d2d5", -300),          // rook, backed by a rook, pawn-defended
    ("3rk3/8/8/3p4/8/8/3R4/3RK3 w - - 0 1", "d2d5", 100),            // x-ray: second rook wins the exchange
    ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6", 100),              // en passant
    ("3rk3/4P3/8/8/8/8/8/4K3 w - - 0 1", "e7d8q", 400),              // capture and promote, queen then lost to the king
    ("4k3/8/8/8/8/2n5/1P6/K7 w - - 0 1", "b2c3", 300),               // free knight
    ("4k3/8/8/8/8/8/3p4/3K4 w - - 0 1", "d1d2", 100),                // king takes an undefended pawn
];
#[test]
fn exchange_values() { /* for each case: see(&board, parse(mv)) == expected */ }

// engine/tests/search.rs
#[test]
fn see_solves_the_tactics() { /* TACTICS with ("see", 1) */ }
#[test]
fn see_keeps_the_quiescence_test() { /* quiescence_does_not_grab_a_defended_pawn body with see 1 */ }
#[test]
fn see_searches_fewer_quiescence_nodes() { /* bench position 2, depth 7: fewer nodes with see 1 */ }
```

If an expected value in `CASES` contradicts the definition above when worked by hand, the definition wins: correct the number and say so in the report. `see` is only ever called on legal moves, so a king never starts an exchange on a defended square; the king rule matters for recaptures inside the sequence.

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement** with the swap-list method: collect gains square by square, least valuable attacker first, then fold the list backwards with `gain[i - 1] = -max(-gain[i - 1], gain[i])`.
- [ ] **Step 4: Verify:** all tests pass; bench `28450838 nodes`.
- [ ] **Step 5: Commit** `feat(engine): static exchange evaluation for ordering and quiescence, off by default`

---

### Task 6: Aspiration windows (switch `aspiration`)

**Files:**
- Modify: `engine/params/search.txt`, `engine/src/params.rs`, `engine/src/search.rs`
- Test: `engine/tests/search.rs`

**Interfaces:**
- Produces params lines: `aspiration 0 0 1`, and under `# Aspiration windows`: `asp_min_depth 4 2 8`, `asp_window 25 5 100`.

With `aspiration = 1`, in `Searcher::search`: from iteration `asp_min_depth` on, when the previous score is not a mate score, the root is searched with `(prev - w, prev + w)`, `w = asp_window`. On a result `<= alpha` the lower bound drops by `w`, on `>= beta` the upper bound rises by `w`, `w` doubles, and the root is searched again; once `w > 1000` the bound becomes `-INF` / `INF`. An iteration counts as completed, and `result` and `on_iter` are updated, only when the score is strictly inside the window. A fail-low retry must not replace `result`.

- [ ] **Step 1: Write the failing tests**

```rust
#[test]
fn aspiration_solves_the_tactics() { /* TACTICS with ("aspiration", 1) */ }
#[test]
fn aspiration_gives_the_same_score_and_depth() {
    // Bench positions, depth 8, fresh searchers: score and reported depth equal with aspiration 0 and 1.
}
#[test]
fn aspiration_finds_a_mate_that_appears_late() { /* mate_in_two at depth 8, aspiration 1, asp_window 5: MATE - 3 */ }
#[test]
fn aspiration_reports_each_depth_once() { /* on_iter depths are 1, 2, 3, … with no repeats */ }
#[test]
fn aspiration_cut_off_in_a_retry_keeps_the_last_completed_move() {
    // asp_window 5, Limits { nodes: Some(30_000), .. }: best_move == the last on_iter best move.
}
```

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify:** all tests pass; bench `28450838 nodes`.
- [ ] **Step 5: Commit** `feat(engine): aspiration windows, off by default`

As in Task 2: if the equal-score test fails because of table interactions rather than a bug, report it with the position and both scores instead of weakening the test.

---

### Task 7: The tuner, `vektr-ops tune`

**Files:**
- Create: `ops/src/vektr_ops/tune.py`
- Modify: `ops/src/vektr_ops/cli.py`
- Test: `ops/tests/test_tune.py` (new), `ops/tests/test_cli.py`

**Interfaces:**
- Consumes: `match.Engine`, `match.run_batch`, `match.concurrency`, `match.scaled_tc`, `match.bot_here`, `builds.ensure_build`, `builds.bench_nps`, `tools.ensure`, `gate.machine`, `gate.ENGINE_OPTIONS`.
- Produces `tune.read_params(text: str) -> list[Param]` (`Param(name, value, lo, hi)`; same format as Task 1) and `tune.write_params(text: str, values: dict[str, int]) -> str` (replaces only the value column of the named lines; comments, order and every other character are kept).
- Produces `tune.tunable(params, only: list[str] | None) -> list[Param]`: parameters with `hi - lo > 1` (so switches are left out), or exactly the names in `only` (an unknown name, or a switch, raises `ValueError`).
- Produces `tune.new_state(params, iterations: int, seed: int) -> dict` and `tune.step(state: dict, play) -> dict`, where `play(plus: dict[str, int], minus: dict[str, int], seed: int) -> tuple[int, int, int]` returns wins, draws, losses of the plus side.
- Produces the command `vektr-ops tune <name> [--ref REF=HEAD] [--games N=10000] [--pairs P=8] [--only a,b,c] [--write]`.

The method (per parameter `i`, iteration `k` from 1 to `N = games / (2 * pairs)`):

```text
c_end_i = max(1, (hi_i - lo_i) / 20)          # final perturbation
r_end   = 0.002                               # final learning rate
A       = 0.1 * N
c_k,i   = c_end_i * (N / k) ** 0.101          # perturbation now
a_k,i   = r_end * c_end_i**2 * ((N + A) / (k + A)) ** 0.602
delta_i = +1 or -1, from random.Random(seed * 1_000_003 + k)
plus_i  = clamp(round(theta_i + c_k,i * delta_i)),  minus_i = clamp(round(theta_i - c_k,i * delta_i))
result  = wins - losses of the plus side over the batch's 2 * pairs games
theta_i = clamp(theta_i + a_k,i / c_k,i * delta_i * result)      # theta is kept as a float
```

`state` holds `name`, `ref`, `seed`, `iterations`, `k` (iterations completed), `theta` (floats), `start` (the file's values), `games`, `wins`, `draws`, `losses`. `step` returns a new state with `k + 1`; a batch with zero games returns the state unchanged except that it is not counted (`k` stays), and three such batches in a row raise `TuneFailed`.

The command: refuses with exit 2 when `bot_here()`; builds `REF` once with `ensure_build` and uses that one binary for both sides, with `gate.ENGINE_OPTIONS` plus the parameter values as engine options; time control `scaled_tc` of the gate's, halved (`4+0.04` at box speed); `jobs` from `concurrency`; saves the state to `state/tune/<name>.json` (write to a `.part` file, then rename) after every iteration and resumes from it when it exists (a different `--ref`, `--games` or `--only` than the saved run is an error naming the difference); prints one line every 25 iterations (`k/N games=… theta: name=value …`); on Ctrl-C saves nothing for the unfinished batch and exits 130. At the end, or at any time with `--write` on a saved state, it prints a table `name  start  tuned` and, with `--write`, rewrites `engine/params/search.txt` in the working tree with the rounded values. It commits nothing and never starts a gate.

- [ ] **Step 1: Write the failing tests**

```python
PARAMS = "# c\nlmr_base 75 0 200\nlmr 0 0 1\nasp_window 25 5 100\n"

def test_read_and_write_round_trip_keeps_comments_and_other_lines():
    assert tune.write_params(PARAMS, {"lmr_base": 80}) == PARAMS.replace("lmr_base 75", "lmr_base 80")

def test_switches_are_not_tuned():
    names = [p.name for p in tune.tunable(tune.read_params(PARAMS), None)]
    assert names == ["lmr_base", "asp_window"]

def test_only_rejects_unknown_names_and_switches():
    for bad in (["nope"], ["lmr"]):
        with pytest.raises(ValueError):
            tune.tunable(tune.read_params(PARAMS), bad)

def test_plus_and_minus_stay_inside_the_range():
    # theta at lo: the play callback never sees a value below lo or above hi over 200 iterations.

def test_it_moves_towards_the_better_values():
    # A fake `play` whose plus side wins more the nearer its lmr_base is to 120 than minus's
    # (deterministic from the seed). After 400 iterations from 75, theta["lmr_base"] is within 15 of 120.

def test_a_batch_with_no_games_moves_nothing_and_is_not_counted():
def test_three_empty_batches_in_a_row_fail():
def test_the_same_seed_and_results_give_the_same_state():
def test_a_resumed_run_continues_from_k_and_does_not_repeat_a_perturbation():
    # Run 5 steps, dump to JSON, load, run 5 more: the sequence of (plus, minus) equals a straight 10-step run.
```

`ops/tests/test_cli.py` (fakes for the build and for `run_batch`): `tune` exits 2 on the bot's machine; a second invocation resumes and prints the saved `k`; a changed `--games` against a saved state exits 2 with both values in the message; `--write` changes only the value column of `engine/params/search.txt` in a temporary repository.

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify:** the whole ops suite passes with no warnings.
- [ ] **Step 5: Commit** `feat(ops): vektr-ops tune proposes parameters from self-play (SPSA)`

---

### Task 8: A code test and an automatic round do not overlap; documents

**Files:**
- Modify: `ops/src/vektr_ops/cli.py`, `docs/runbook.md`, `docs/bench.md`, `CLAUDE.md`
- Test: `ops/tests/test_cli.py`

**Why:** a test is identified by the pair (champion, candidate). If an automatic round's network is promoted while an engine change is being tested, or the other way round, the unfinished test starts again from zero against the new champion, and the loser was built for the old one. An open test already holds a new round back; this closes the other direction.

**Interfaces:**
- Changes `vektr-ops gate <ref>`: when `rounds.newest_open(rounds.load_rounds(store))` is not None the command prints `an automatic round (<id>, <status>) is open; wait for it to end, or pass --anyway` and exits 2. `--anyway` keeps today's behaviour, including the existing note. `gate --work` is not affected. A store fault while reading the rounds is treated as "no open round" as today.

- [ ] **Step 1: Failing tests** in `ops/tests/test_cli.py`: open round → exit 2, message, no candidate added to the manifest; `--anyway` → candidate added and the note printed; no open round → unchanged behaviour; `--work` with an open round → runs.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: `docs/runbook.md`:** a new section "Search techniques and tuning" after "Changing the engine": the params file and its format; the five switches; how to turn one on (the procedure below, as commands); how to run `vektr-ops tune` on the laptop, how long it takes (about 3,000 games an hour on the laptop at 10 games at a time; measure and correct this number in the first real run), how to resume, what `--write` does, and that its result is gated like anything else; `gate` now refuses while a round is open.
- [ ] **Step 5: `docs/bench.md`:** a sentence above the table: a row is added each time a switch or a parameter set is promoted, with the node count of that commit. **`CLAUDE.md`:** `engine/` line gains "search constants and technique switches: `engine/params/search.txt`"; wrap the unwrapped sentence under Rules at 100 columns.
- [ ] **Step 6: Verify:** ops suite passes. **Commit** `feat(ops): gate waits for an open automatic round; docs for switches and tuning`

---

## After the code is merged (by hand, with the owner)

Each numbered gate below changes what the bot plays if it is accepted, so each one starts only on the owner's word.

1. Merging changes nothing: every switch is 0. The champion stays as it is.
2. **One switch at a time**, in this order: `pvs`, `null_move`, `lmr`, `see`, `aspiration`. For each:
   - On branch `stage5b-enable` (created from `main`, each switch stacked on the last accepted one): set the switch to 1 in `engine/params/search.txt`, run the engine tests, record `vektr bench`'s node count in a new `docs/bench.md` row, commit, push.
   - Check `vektr-ops status` shows no open round, then `vektr-ops gate stage5b-enable` on the laptop. The box joins by itself.
   - `accept`: the box switches within ten minutes; go on to the next switch. `reject`: `git revert` the commit (the technique stays in the code, off) and go on.
3. **Tune:** with the accepted switches on, `vektr-ops tune first` on the laptop (about three to four hours for 10,000 games), then `--write`, commit the changed `engine/params/search.txt` to `stage5b-enable`, push, gate. A second run restricted with `--only` to the time-management values is worthwhile at the full gate time control only if the first shows them moving.
4. Open a pull request for `stage5b-enable` so `main` carries what plays. The anchors run by themselves after each promotion; add the anchor rows to `docs/bench.md`.

Expected, not promised: null move and late-move reductions are usually worth the most (tens of Elo each at this level); the others less, and any of them may be rejected on this engine.
