# More Search Techniques Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add eight search techniques to `negamax`, each behind its own switch in
`engine/params/search.txt`, all shipped off so the bot's play is unchanged.

**Architecture:** Every technique lives in `engine/src/search.rs` (continuation history also in
`engine/src/ordering.rs`), guarded by `self.params.<switch> != 0`. Per-ply state (static eval,
the move that led to each ply, the excluded move) lives in fixed arrays on `Searcher`. Tests
follow the existing per-switch pattern in `engine/tests/search.rs`.

**Tech Stack:** Rust (cozy-chess), Python ops (uv, pytest).

**Spec:** `docs/superpowers/specs/2026-12-12-search-techniques-design.md`. Read the section "The
techniques" for the task you're on; this plan copies its rules but the spec wins on conflict.

## Global Constraints

- Every new switch ships at `0`. After every task, `(cd engine && cargo run --release -q -- bench)`
  reports **461,695** nodes. Any other number is a bug in this task.
- With a switch at `0`, its code must not change a single node: nothing it adds may be computed,
  read or written in a way that changes the search.
- Lines appended to `engine/params/search.txt` (format `name default min max`), switches after
  `aspiration` in this order, each technique's numbers under its own `#` header after the
  existing ones:
  - switches: `rfp 0 0 1`, `lmp 0 0 1`, `futility 0 0 1`, `cont_hist 0 0 1`, `iir 0 0 1`,
    `razoring 0 0 1`, `singular 0 0 1`, `probcut 0 0 1`
  - `rfp_max_depth 7 1 12`, `rfp_margin 80 30 200`
  - `lmp_max_depth 8 1 12`, `lmp_base 3 1 10`
  - `fut_max_depth 6 1 10`, `fut_base 100 0 300`, `fut_margin 100 30 250`
  - `iir_min_depth 4 2 8`
  - `razor_max_depth 3 1 5`, `razor_margin 250 100 600`
  - `se_min_depth 8 6 12`, `se_margin 2 1 6`
  - `pc_min_depth 5 3 8`, `pc_margin 200 80 400`
- `MATE_BOUND = MATE - MAX_PLY as i32` (private const in `search.rs`). Node-level rules (`rfp`,
  `razoring`, `probcut`) don't apply when `alpha.abs() >= MATE_BOUND || beta.abs() >= MATE_BOUND`.
  Move-level rules (`lmp`, `futility`) apply only when `best > -MATE_BOUND`.
- "Non-PV node": `beta - alpha == 1`. Name the local `pv_node` (`self.pv` already exists).
- A test may search up to 2 plies deeper than the existing test of the same position, with a
  comment saying why. The asserted mate distance never changes.
- Test commands: `(cd engine && cargo test --release)` and, for the accumulator checks (debug
  asserts), `(cd engine && cargo test --test search accumulators)`. Ops:
  `uv run --project ops pytest ops/tests`.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Work on branch
  `search-techniques`; never commit to `main`; don't push.

## Review Focus

1. **The excluded search clobbers its parent's per-ply state** (`pv[ply]`, `evals[ply]`,
   killers): with `singular` on the PV must still be legal and start with the best move
   (Task 8 test `singular_pv_is_legal_and_starts_with_the_best_move`).
2. **An abort inside a new sub-search** (razoring's quiescence, probcut's searches, the excluded
   search) gets used as a real score: a node-limited search with all eight on must return the
   last completed iteration's move (Task 10 test `all_new_switches_cut_off_mid_search_return_the_last_completed_iteration`).
3. **The techniques together**, not just one at a time: all eight on with the five old ones must
   still solve the tactics, mate exactly, keep the accumulators consistent and complete depth 10
   (Task 10 tests).
4. **State leaking across games**: with all eight on, a searcher reused after `new_game` matches a
   fresh one (Task 10 test `all_new_switches_a_reused_searcher_matches_a_fresh_one`).
5. **Being mated with one reply**: pruning must not hide a forced mate against the side to move
   (every technique's `mates_exactly` check includes `sees_it_is_being_mated`'s position).

---

### Task 1: Parameters, test harness, and the tune switch map

**Files:**
- Modify: `engine/params/search.txt`, `engine/src/params.rs` (the `params!(...)` list)
- Modify: `engine/tests/search.rs` (`SHIPPED`, `SWITCHES`, new `ON5` and helpers)
- Modify: `ops/src/vektr_ops/tune.py:59`, `ops/tests/test_tune.py`

**Interfaces:**
- Produces: `Params` fields `rfp, rfp_max_depth, rfp_margin, lmp, lmp_max_depth, lmp_base,
  futility, fut_max_depth, fut_base, fut_margin, cont_hist, iir, iir_min_depth, razoring,
  razor_max_depth, razor_margin, singular, se_min_depth, se_margin, probcut, pc_min_depth,
  pc_margin` (all `i32`).
- Produces, in `engine/tests/search.rs`: `ON5: [(&str, i32); 5]` (the five old switches at 1),
  and helpers every later task calls:
  - `fn solves_tactics(extra: &[(&str, i32)], plies_deeper: u32)` — asserts each `TACTICS`
    position's best move with `ON5` + `extra`, at `depth + plies_deeper`.
  - `fn mates_exactly(extra: &[(&str, i32)], plies_deeper: u32)` — with `ON5` + `extra`:
    mate-in-two FEN (`d2h6`, `MATE - 3`, depth 5), being-mated FEN (`a1b1`, `-(MATE - 2)`,
    depth 3), and the warm-table mate-in-one (`MATE - 1`, depth 6, searched twice), each at the
    given depth + `plies_deeper`.
  - `fn accumulators_match(extra: &[(&str, i32)])` — `run(&mut searcher_with(ON5 + extra), fen, 6)`
    for every `TACTICAL` and `BENCH` fen.
  - `fn fewer_nodes(extra: &[(&str, i32)])` — for `BENCH[1]` and `BENCH[3]` at depth 8,
    nodes with `ON5 + extra` < nodes with `ON5`, message `"{fen}: {on} >= {off}"`.

- [ ] **Step 1: Write the failing ops test** in `ops/tests/test_tune.py`:

```python
def test_parameters_of_the_newer_switches_are_left_out_while_off():
    text = "rfp_margin 80 30 200\nrfp 0 0 1\nse_margin 2 1 6\nsingular 1 0 1\npc_margin 200 80 400\nprobcut 0 0 1\n"
    params = tune.read_params(text)
    assert [p.name for p in tune.tunable(params, None)] == ["se_margin"]
    assert [(p.name, sw) for p, sw in tune.switched_off(params)] == [("rfp_margin", "rfp"), ("pc_margin", "probcut")]
```

- [ ] **Step 2:** `uv run --project ops pytest ops/tests/test_tune.py -q` → FAIL.
- [ ] **Step 3:** Extend `SWITCH_OF` with `("rfp_", "rfp"), ("lmp_", "lmp"), ("fut_", "futility"),
  ("iir_", "iir"), ("razor_", "razoring"), ("se_", "singular"), ("pc_", "probcut")`. Re-run → PASS.
- [ ] **Step 4:** Append the lines from Global Constraints to `search.txt`, add the 22 names to
  `params!(...)`. In `engine/tests/search.rs`: `SWITCHES` gains the eight switches (13 total);
  `SHIPPED` gains the 14 numbers with the defaults above (27 entries); add `ON5` and the four
  helpers. Helpers unused until Task 2 may carry `#[allow(dead_code)]`, removed in Task 2.
- [ ] **Step 5:** `(cd engine && cargo test --release)` → all green (incl. `params.rs`'s
  `every_parameter_at_its_default_leaves_the_search_unchanged`); bench → 461,695;
  `uv run --project ops pytest ops/tests` → green.
- [ ] **Step 6:** Commit: `git add -A engine ops && git commit -m "Parameters for eight new search techniques, all off"`.

### Task 2: Shared per-node state and reverse futility pruning (`rfp`)

**Files:** Modify `engine/src/search.rs`; test `engine/tests/search.rs`.

**Interfaces:**
- Consumes: Task 1's params and helpers.
- Produces on `Searcher`: `evals: [Option<i32>; MAX_PLY + 1]`; in `negamax` the locals
  `pv_node: bool`, `improving: i32` (0 or 1), and a kept copy of the probed `Option<Entry>`
  (later tasks read it); private `const MATE_BOUND`.

- [ ] **Step 1: Failing tests:**

```rust
#[test]
fn rfp_solves_the_tactics() { solves_tactics(&[("rfp", 1)], 0); }
#[test]
fn rfp_mates_exactly() { mates_exactly(&[("rfp", 1)], 0); }
#[test]
fn rfp_accumulators_match_refresh() { accumulators_match(&[("rfp", 1)]); }
#[test]
fn rfp_searches_fewer_nodes() { fewer_nodes(&[("rfp", 1)]); }
```

- [ ] **Step 2:** `cargo test --release --test search rfp` → `rfp_searches_fewer_nodes` FAILS
  (equal counts).
- [ ] **Step 3: Implement.** Step 3 of the spec's node order, after the table probe:
  `self.evals[ply]` = `None` if in check or none of `rfp, lmp, futility, razoring, probcut` is
  on, else `Some(self.eval(ply, &board))` — set at every node, never left stale.
  `improving = ply >= 2 && both Some && evals[ply] > evals[ply - 2]`. The null-move condition
  uses `self.evals[ply].unwrap_or_else(|| self.eval(ply, &board))`. Then `rfp`: non-PV, not in
  check, `ply > 0`, mate guard, `depth <= rfp_max_depth`, `eval - rfp_margin * (depth -
  improving) >= beta` → `return eval`. (The "no excluded move" condition arrives in Task 8.)
- [ ] **Step 4:** Tests above PASS; full `cargo test --release` green; debug accumulator test
  green; bench 461,695.
- [ ] **Step 5:** Commit `"Reverse futility pruning behind the rfp switch"`.

### Task 3: Late move pruning (`lmp`)

**Files:** `engine/src/search.rs`, `engine/tests/search.rs`.

**Interfaces:** Consumes `evals`, `pv_node`, `improving`, `MATE_BOUND` from Task 2.

- [ ] **Step 1: Failing tests:** `lmp_solves_the_tactics`, `lmp_mates_exactly`,
  `lmp_accumulators_match_refresh`, `lmp_searches_fewer_nodes`, each the Task 2 one-liner with
  `("lmp", 1)`.
- [ ] **Step 2:** Run → `lmp_searches_fewer_nodes` FAILS.
- [ ] **Step 3: Implement** in the move loop, before `pos.play(mv)`: a local count of quiet moves
  searched (no capture, no promotion; a move skipped by pruning doesn't count). At a non-PV node,
  not in check, `ply > 0`, `depth <= lmp_max_depth`, `best > -MATE_BOUND`: once the count reaches
  `(lmp_base + depth * depth) / (2 - improving)`, `continue` past further quiet moves without
  playing them. Captures and promotions are still searched.
- [ ] **Step 4:** Tests PASS; full suite, debug accumulators, bench 461,695.
- [ ] **Step 5:** Commit `"Late move pruning behind the lmp switch"`.

### Task 4: Futility pruning (`futility`)

**Files:** `engine/src/search.rs`, `engine/tests/search.rs`.

- [ ] **Step 1: Failing tests:** the four one-liners with `("futility", 1)` (`futility_solves_the_tactics`, …).
- [ ] **Step 2:** Run → `futility_searches_fewer_nodes` FAILS.
- [ ] **Step 3: Implement.** Non-PV, not in check, `ply > 0`, `depth <= fut_max_depth`,
  `best > -MATE_BOUND`, quiet move (no capture, no promotion): after `pos.play(mv)` and before
  the prefetch and accumulator `push`, if `pos.board.checkers().is_empty()` and
  `eval + fut_base + fut_margin * depth <= alpha`, then `pos.undo_to(board.clone())` and
  `continue`. With the switch off the order of play/prefetch/push is unchanged.
- [ ] **Step 4:** Tests PASS; full suite, debug accumulators, bench 461,695.
- [ ] **Step 5:** Commit `"Futility pruning behind the futility switch"`.

### Task 5: Continuation history (`cont_hist`)

**Files:** `engine/src/ordering.rs`, `engine/src/search.rs`, `engine/tests/search.rs`.

**Interfaces:**
- Produces in `ordering.rs`:
  - `pub type PieceTo = Option<(usize, Square)>;` — piece index `0..12` (`piece as usize + 6`
    for Black) and destination. (Ruling on the spec's "left to the builder" layout: an index
    instead of `(Piece, Square)` so it indexes the table directly.)
  - `pub fn piece_to(board: &Board, mv: Move) -> (usize, Square)` — the mover before the move.
  - `History::score(&self, board, mv, tt_move, ply, use_see, cont: Option<[PieceTo; 2]>) -> i32`
    and `History::on_cutoff(&mut self, board, mv, ply, depth, p, cont: Option<[PieceTo; 2]>)`.
    `cont` is `None` when the switch is off (exactly today's behaviour) and
    `Some([stack[ply], stack[ply - 1] or None at ply 0])` when on.
  - The table `[12][64][12][64]` of `i32`, heap-allocated without building it on the stack
    (e.g. a zeroed `Vec` of 12·64·12·64 turned into a boxed slice, indexed by a helper).
- Produces on `Searcher`: `stack: [PieceTo; MAX_PLY + 1]`. `stack[0] = None` at the start of
  `search`; `stack[ply + 1]` is set before every recursive `negamax` call on a move (including
  probcut's, Task 9) and set to `None` before the null-move call.

- [ ] **Step 1: Failing tests.** In `engine/tests/search.rs`:

```rust
#[test]
fn cont_hist_solves_the_tactics() { solves_tactics(&[("cont_hist", 1)], 0); }
#[test]
fn cont_hist_mates_exactly() { mates_exactly(&[("cont_hist", 1)], 0); }
#[test]
fn cont_hist_accumulators_match_refresh() { accumulators_match(&[("cont_hist", 1)]); }
#[test]
fn cont_hist_changes_the_node_count() {
    let mut on5 = ON5.to_vec();
    let off = nodes_at(&mut searcher_with(&on5), BENCH[1], 8);
    on5.push(("cont_hist", 1));
    assert_ne!(nodes_at(&mut searcher_with(&on5), BENCH[1], 8), off);
}
#[test]
fn cont_hist_a_reused_searcher_matches_a_fresh_one_after_new_game() {
    // same shape as a_reused_searcher_matches_a_fresh_one, with ON5 + cont_hist
}
```

  In `engine/src/ordering.rs`, a `#[cfg(test)] mod tests` with
  `clear_zeroes_the_continuation_table`: record a quiet cutoff with `cont = Some([Some((0, Square::E4)), None])`,
  assert the cell is non-zero, `clear()`, assert every cell is 0.
- [ ] **Step 2:** Run → `cont_hist_changes_the_node_count` FAILS (or doesn't compile).
- [ ] **Step 3: Implement.** Quiet non-killer score with `cont` = `(history + ch1 + ch2) / 3`,
  `ch1` under `cont[0]`, `ch2` under `cont[1]`, 0 for a `None` key. On a quiet cutoff both cells
  get `+ depth * depth`, clamped to `history_max`, like `history`. `History::clear` zeroes it.
- [ ] **Step 4:** Tests PASS; full suite, debug accumulators, bench 461,695.
- [ ] **Step 5:** Commit `"Continuation history behind the cont_hist switch"`.

### Task 6: Internal iterative reductions (`iir`)

**Files:** `engine/src/search.rs`, `engine/tests/search.rs`.

- [ ] **Step 1: Failing tests:** `iir_solves_the_tactics`, `iir_mates_exactly`,
  `iir_accumulators_match_refresh` (one-liners), plus:

```rust
#[test]
fn iir_changes_the_node_count() { /* as cont_hist_changes_the_node_count, with ("iir", 1) */ }
#[test]
fn iir_reaches_the_requested_depth_with_an_empty_table() {
    let mut s = searcher_with(&[ON5.as_slice(), &[("iir", 1)]].concat());
    let mut p = Position::from_fen(BENCH[1]).unwrap();
    let r = s.search(&mut p, &Limits::depth(6), &mut |_, _| {});
    assert_eq!(r.depth, 6);
    assert!(p.legal_moves().contains(&r.best_move.unwrap()));
}
```

- [ ] **Step 2:** Run → `iir_changes_the_node_count` FAILS.
- [ ] **Step 3: Implement** right after the table probe (step 2 of the node order): `ply > 0`,
  no table move, `depth >= iir_min_depth` → `depth -= 1`. (The "no excluded move" condition
  arrives in Task 8.)
- [ ] **Step 4:** Tests PASS; full suite, debug accumulators, bench 461,695.
- [ ] **Step 5:** Commit `"Internal iterative reductions behind the iir switch"`.

### Task 7: Razoring (`razoring`)

**Files:** `engine/src/search.rs`, `engine/tests/search.rs`.

- [ ] **Step 1: Failing tests:** the four one-liners with `("razoring", 1)`.
- [ ] **Step 2:** Run → `razoring_searches_fewer_nodes` FAILS.
- [ ] **Step 3: Implement** after `rfp`, before null move: non-PV, not in check, `ply > 0`, mate
  guard, `depth <= razor_max_depth`, `eval + razor_margin * depth <= alpha` →
  `q = self.quiescence(pos, ply, alpha, alpha + 1)`; `if self.aborted { return 0 }`; return `q`
  if `q <= alpha`.
- [ ] **Step 4:** Tests PASS; full suite, debug accumulators, bench 461,695.
- [ ] **Step 5:** Commit `"Razoring behind the razoring switch"`.

### Task 8: Singular extensions (`singular`)

**Files:** `engine/src/search.rs` (incl. a new `#[cfg(test)] mod tests`), `engine/tests/search.rs`.

**Interfaces:**
- Produces on `Searcher`: `excluded: [Option<Move>; MAX_PLY + 1]`, all `None` outside an
  excluded search. Adds "no excluded move at this ply" to `rfp` (Task 2), `iir` (Task 6),
  `razoring` (Task 7), null move, and the table cutoff and table store.

- [ ] **Step 1: Failing tests.** In `engine/tests/search.rs`: `singular_solves_the_tactics`,
  `singular_mates_exactly`, `singular_accumulators_match_refresh` (one-liners), plus

```rust
#[test]
fn singular_completes_depth_10_on_the_bench_positions() {
    for fen in BENCH {
        let mut p = Position::from_fen(fen).unwrap();
        let r = searcher_with(&[ON5.as_slice(), &[("singular", 1), ("se_min_depth", 6)]].concat())
            .search(&mut p, &Limits::depth(10), &mut |_, _| {});
        assert_eq!(r.depth, 10, "{fen}");
    }
}
#[test]
fn singular_pv_is_legal_and_starts_with_the_best_move() {
    // as pvs_pv_is_legal_and_starts_with_the_best_move, ON5 + singular + se_min_depth 6, depth 10, BENCH[1]
}
#[test]
fn singular_changes_the_node_count() { /* ON5 vs ON5 + singular (se_min_depth 6), BENCH[1], depth 10 */ }
```

  In `search.rs`'s unit tests, `an_excluded_search_with_no_other_move_returns_alpha`: position
  `k7/p1K4p/P7/7P/8/8/8/8 b - - 0 1` (assert it has exactly one legal move, `h7h6`, and no
  checkers); a `Searcher` with `singular` on; refresh `accs[0]` and `accs[1]` for the board, set
  `excluded[1] = Some(h7h6)`, call `negamax(pos, 4, 1, -50, -49, false)`, assert it returns `-50`.
- [ ] **Step 2:** Run → FAIL (no `excluded` field / node count equal).
- [ ] **Step 3: Implement** per spec item 7, just before move generation (step 8 of the node
  order). Conditions: `ply > 0`, not in check, `excluded[ply]` is `None`,
  `depth >= se_min_depth`, `ply < 2 * root_depth`, and the kept table entry has a move, bound
  `Lower` or `Exact`, `entry.depth as i32 >= depth - 3`, `entry.score.abs() < MATE_BOUND`.
  `sb = entry.score - se_margin * depth`; set `excluded[ply] = tt_move`, `s = negamax(pos,
  (depth - 1) / 2, ply, sb - 1, sb, false)`, reset `excluded[ply] = None`, return 0 if aborted.
  `ext = (s < sb) as i32`. In the loop every search of the table move uses `depth - 1 + ext`
  (use one `new_depth` for all three searches; with `ext = 0` that is today's `depth - 1`).
  In an excluded search: skip the excluded move in the loop; skip the table cutoff, the store,
  null move, `rfp`, `razoring`, `iir`, `probcut`; if no move was searched, return `alpha`.
- [ ] **Step 4:** Tests PASS; full suite, debug accumulators, bench 461,695.
- [ ] **Step 5:** Commit `"Singular extensions behind the singular switch"`.

### Task 9: ProbCut (`probcut`)

**Files:** `engine/src/search.rs`, `engine/tests/search.rs`.

- [ ] **Step 1: Failing tests:** the four one-liners with `("probcut", 1)`.
- [ ] **Step 2:** Run → `probcut_searches_fewer_nodes` FAILS.
- [ ] **Step 3: Implement** after null move, before singular: non-PV, not in check, `ply > 0`,
  no excluded move, mate guard, `depth >= pc_min_depth`. `pb = beta + pc_margin`. Skip if the
  kept entry has `depth >= depth - 3`, `score < pb`, bound `Exact` or `Upper`. Generate legal
  moves, keep captures and queen promotions with `see(&board, mv) >= 0` (called regardless of
  the `see` switch), pick in `capture_score` order (MVV, then least valuable attacker). For each:
  play, prefetch, `push`, set `stack[ply + 1]`; `s = -quiescence(ply + 1, -pb, -pb + 1)`; if
  `s >= pb`, `s = -negamax(depth - 4, ply + 1, -pb, -pb + 1, true)`; undo; return 0 if aborted;
  if `s >= pb` return `s`. No table store.
- [ ] **Step 4:** Tests PASS; full suite, debug accumulators, bench 461,695.
- [ ] **Step 5:** Commit `"ProbCut behind the probcut switch"`.

### Task 10: All eight together, and the docs

**Files:** `engine/tests/search.rs`, `docs/runbook.md`, `README.md` (only if it counts the
techniques; it doesn't today, so expect no change).

- [ ] **Step 1: Tests** (`ALL13` = `ON5` + the eight new switches at 1):
  - `all_new_switches_solve_the_tactics` → `solves_tactics(&EIGHT, 2)` where `EIGHT` is the eight
    new switches at 1; the `+2` is allowed by the spec for stacked pruning, comment why.
  - `all_new_switches_mate_exactly` → `mates_exactly(&EIGHT, 2)`, same comment.
  - `all_new_switches_accumulators_match_refresh` → `accumulators_match(&EIGHT)`.
  - `all_new_switches_complete_depth_10` → every `BENCH` fen reaches `r.depth == 10`.
  - `all_new_switches_cut_off_mid_search_return_the_last_completed_iteration` → the
    `pvs_cut_off_mid_search_…` body with `ALL13`.
  - `all_new_switches_a_reused_searcher_matches_a_fresh_one` → the
    `a_reused_searcher_matches_a_fresh_one` body with `ALL13`.
- [ ] **Step 2:** Run them. A failure here is a real fault in an earlier task: report it with
  the failing switch combination; don't loosen the assertion.
- [ ] **Step 3: Docs.** In `docs/runbook.md` "Search techniques and tuning": the intro says
  thirteen switches; the switch table gains eight rows in plain words, each with its numbers;
  the tuning bullet about switched-off numbers lists the new prefixes. Add a section
  "Turning on the newer switches" after "Turning a switch on": order `rfp`, `lmp`, `futility`,
  `cont_hist`, `iir`, `razoring`, `singular`, `probcut`; branch `search2-enable` from `main`;
  the same per-switch steps with that branch name; each gate only on the owner's word; on
  reject `git revert`; when all eight are decided, a pull request, the TODO item archived, and a
  tuning run proposed.
- [ ] **Step 4:** Full `cargo test --release`, the debug accumulator tests, `uv run --project
  ops pytest ops/tests`, bench 461,695. Record bench nodes per second before (on `main`'s
  build) and after in the report; a drop over 2% is a finding.
- [ ] **Step 5:** Commit `"Tests with all eight techniques on; runbook for the newer switches"`.
