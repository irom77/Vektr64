# More search techniques

## Why

To make the engine stronger at the same speed. The search has five techniques (`pvs`,
`null_move`, `lmr`, `see`, `aspiration`) plus a check extension. Strong engines add several more
that skip or shorten hopeless lines and spend the time saved on the good ones. Each is typically
worth 5 to 50 Elo. Unlike a new network, they cost no money, only gate time. This is the TODO
item "Add the missing search techniques".

## Goals

- Eight new techniques, each behind its own switch in `engine/params/search.txt`, with its
  numbers on their own lines:
  1. reverse futility pruning
  2. late move pruning
  3. futility pruning
  4. continuation history
  5. internal iterative reductions
  6. razoring
  7. singular extensions
  8. ProbCut
- Every switch ships at `0`, so merging the code changes nothing about what the bot plays: the
  bench node count stays 461,695 and the speed stays the same.
- Each switch is then turned on alone and gated, in the order above, each gate starting only on
  the owner's word. An accepted switch stays on, and later switches stack on it. A rejected
  switch is reverted and stays in the code, switched off.

## Non-goals

- Check extensions. They are already in: `negamax` adds one ply when the side to move is in check
  (`engine/src/search.rs:424`).
- Tuning the new numbers. The defaults below are common starting values. Once all eight are
  decided, one `vektr-ops tune` run covers the numbers of the accepted switches. The tuning-match
  fix (PR #67) had to land first.
- Other search changes: history malus or gravity, correction history, a static eval in the table
  entry, multi-cut, double extensions, and anything that changes the five existing techniques.

## Anti-goals

- A switch at `0` that changes the search. Any node-count difference with all new switches off
  is a bug.
- A technique that hides a mate or reports a wrong mate distance. Every pruning rule stays out of
  mate-score windows.

## Approaches considered

- **One code branch with all eight switched off, then one enable branch gated a switch at a time
  (chosen).** This is the stage 5b procedure, which the runbook already describes and which worked.
  Code review happens once, and the gates, the slow part, run back to back.
- One pull request per technique, each with its own gate. That means eight review rounds, each
  waiting on a gate, and it buys nothing: a switched-off technique can't hurt play.
- All eight on in one gate. It's faster, but it can't tell which technique helps and which hurts,
  so it's not chosen.

## Design

### Shared pieces (in `engine/src/search.rs` unless noted)

- **PV node.** `let pv = beta - alpha > 1;` at the top of `negamax`. A null-window node is a non-PV
  node.
- **Static-eval stack.** A field `evals: [Option<i32>; MAX_PLY + 1]`. At each `negamax` node,
  `evals[ply]` is `None` when in check. Otherwise it holds `self.eval(ply, &board)`, but only when
  at least one of `rfp`, `lmp`, `futility`, `razoring`, `probcut` is on. With all of them off,
  `evals[ply]` stays `None` and nothing extra is computed. The null-move condition keeps its own
  `self.eval` call, using `evals[ply]` when present.
- **Improving.** `improving = ply >= 2 && evals[ply] and evals[ply - 2] are both Some and
  evals[ply] > evals[ply - 2]`, as 0 or 1 in formulas.
- **Mate guard.** `MATE_BOUND = MATE - MAX_PLY as i32`. The node-level rules (`rfp`, `razoring`,
  `probcut`) don't apply when `alpha.abs() >= MATE_BOUND` or `beta.abs() >= MATE_BOUND`. The
  move-level rules (`lmp`, `futility`) apply only when `best > -MATE_BOUND`, so at least one move
  has been searched and the node can't report a false mate.
- **Move stack.** A field `stack: [Option<(Piece, Square)>; MAX_PLY + 1]`: the piece moved and its
  destination for the move that led to each ply, set before each recursive call. It's `None` after
  a null move and at the root. Continuation history uses it.
- **Excluded move.** A field `excluded: [Option<Move>; MAX_PLY + 1]`, normally `None`. Singular
  extensions use it.

### The techniques

Parameters are `name default min max`, appended to `engine/params/search.txt` under one comment
header per technique, the switches after `aspiration` in the order of the list. All are
`Params` fields, so each is also a UCI option.

1. **`rfp` (reverse futility pruning).** At a non-PV node, not in check, `ply > 0`, with no
   excluded move: if `depth <= rfp_max_depth` and `eval - rfp_margin * (depth - improving) >=
   beta`, return `eval`. Numbers: `rfp_max_depth 7 1 12`, `rfp_margin 80 30 200`.
2. **`lmp` (late move pruning).** In the move loop at a non-PV node, not in check, `ply > 0`,
   `depth <= lmp_max_depth`, best above `-MATE_BOUND`: count the quiet moves searched (no capture,
   no promotion). Once that count reaches `(lmp_base + depth * depth) / (2 - improving)`, skip the
   remaining quiet moves without playing them. Captures and promotions are still searched.
   Numbers: `lmp_max_depth 8 1 12`, `lmp_base 3 1 10`.
3. **`futility` (futility pruning).** In the move loop at a non-PV node, not in check, `ply > 0`,
   `depth <= fut_max_depth`, best above `-MATE_BOUND`: a quiet move that doesn't give check is
   skipped when `eval + fut_base + fut_margin * depth <= alpha`. Whether it gives check is read
   after `pos.play(mv)`, before the accumulator update, and the move is undone at once. Numbers:
   `fut_max_depth 6 1 10`, `fut_base 100 0 300`, `fut_margin 100 30 250`.
4. **`cont_hist` (continuation history).** A table in `engine/src/ordering.rs`, `[12][64][12][64]`
   of `i32`: previous move's piece (by colour) and destination, then this move's piece (by colour)
   and destination. It is boxed and allocated with `History`, and `History::clear` clears it.
   With the switch on:
   - **Ordering.** A quiet move's score (non-killer) is `(history + ch1 + ch2) / 3`. `ch1` reads
     the table under the move one ply back (`stack[ply]`), `ch2` under the move two plies back
     (`stack[ply - 1]`), and either is 0 when that entry is `None`. History values are at most
     `history_max` (at most 78,999), so the average stays below the killer scores, as the plain
     history value does today.
   - **Update.** On a quiet cutoff, each of the two cells gets the same update as `history`: add
     `depth * depth` and clamp to `history_max`.

   With the switch off, nothing reads or writes the table. No numbers.
5. **`iir` (internal iterative reductions).** After the table probe, at `ply > 0` and with no
   excluded move: if `depth >= iir_min_depth` and there is no table move, `depth -= 1`. Number:
   `iir_min_depth 4 2 8`.
6. **`razoring`.** At a non-PV node, not in check, `ply > 0`, with no excluded move: if `depth <=
   razor_max_depth` and `eval + razor_margin * depth <= alpha`, let `q = quiescence(alpha, alpha +
   1)`; return `q` if `q <= alpha`. Numbers: `razor_max_depth 3 1 5`, `razor_margin 250 100 600`.
7. **`singular` (singular extensions).** At `ply > 0`, not in check, no excluded move at this
   ply, `depth >=
   se_min_depth`, when the table entry has a move, a `Lower` or `Exact` bound, `entry.depth >=
   depth - 3`, and a score inside the mate bound. Let `sb = entry.score - se_margin * depth`.
   Search this node again with `excluded[ply] = Some(tt_move)` at depth `(depth - 1) / 2` and window
   `(sb - 1, sb)`. Here `depth` is the node's depth after `iir`; the check extension can't apply,
   because the node isn't in check. If the score is below `sb`, every search of the table move in
   the loop (the null-window and full searches; LMR never touches move 0) uses `depth` instead of
   `depth - 1`.
   - **Excluded search.** The excluded move is skipped, the table cutoff and the table store are
     skipped, and null move, `rfp`, `razoring`, `iir` and `probcut` don't run. If every legal move
     is the excluded one, it returns `alpha`, not a mate or stalemate score.
   - **Extension cap.** It applies only while `ply < 2 * root_depth`. The cap is for singular
     extensions only; the check extension stays as it is, bounded by the existing `MAX_PLY`
     guard.

   Numbers: `se_min_depth 8 6 12`, `se_margin 2 1 6`.
8. **`probcut`.** At a non-PV node, not in check, `ply > 0`, with no excluded move, `depth >=
   pc_min_depth`: let `pb = beta + pc_margin`. Skip it if the table entry has `depth >= depth - 3`
   and a score below `pb` with an `Exact` or `Upper` bound (a `Lower` bound below `pb` says
   nothing). Otherwise it generates the captures and queen promotions itself, a second move
   generation at this node. For each one with `see(board, mv) >= 0`, most valuable victim first
   (`see()` is called whatever the `see` switch says; that switch governs ordering and quiescence
   only):
   1. Play it and run `quiescence(-pb, -pb + 1)`.
   2. If that reaches `pb`, search `negamax` at `depth - 4` with the same window.
   3. If that reaches `pb`, undo and return the score.

   No table store. Numbers: `pc_min_depth 5 3 8`, `pc_margin 200 80 400`.

The order of the node-level steps in `negamax`:

1. Draw check, table probe.
2. `iir`.
3. Static eval and improving.
4. `rfp`.
5. `razoring`.
6. Null move.
7. `probcut`.
8. `singular` (just before the move loop).
9. The move loop, with `lmp` and `futility` per move.

### Ops and docs

- `ops/src/vektr_ops/tune.py`: `SWITCH_OF` gains `("rfp_", "rfp")`, `("lmp_", "lmp")`, `("fut_",
  "futility")`, `("iir_", "iir")`, `("razor_", "razoring")`, `("se_", "singular")` and `("pc_",
  "probcut")`. The numbers of a switched-off technique are then not tuned, as today. A test covers
  one new prefix.
- `docs/runbook.md`: the switch table gets eight rows, and a section "Turning on the newer
  switches" gives the order and the branch `search2-enable`. The "Turning a switch on" steps stay
  as they are.
- `docs/bench.md`: a row per accepted switch, as stage 5b did.
- `README.md`: one sentence if it counts the techniques. `docs/hermes.md` and `docs/box.md` don't
  mention switches and are unchanged.
- `TODO.md`: the item is archived once the last of the eight is decided.

## Tests

In `engine/tests/search.rs`, the five-switch `SWITCHES` list grows to thirteen. The existing
helpers turn all of them off before applying the test's settings.

- **Unchanged when off.** The existing `every_parameter_at_its_default_leaves_the_search_unchanged`
  and the bench node count of 461,695 at the shipped defaults.
- **Per technique, with the five existing switches on:**
  - Solves the existing tactics set.
  - Keeps an exact mate distance on the existing mate positions.
  - Both on the existing positions. A test may search up to 2 plies deeper than the existing one
    if pruning needs it, with a comment saying why. The reported mate distance must still be the
    true one.
  - Its accumulator stays consistent (the existing debug assert, run in a debug test).
- **The pruning techniques** (`rfp`, `lmp`, `futility`, `razoring`, `probcut`) search fewer
  nodes to depth 8 on two bench positions.
- **`iir`:**
  - Different nodes from off on a bench position.
  - Searching with an empty table at depth `iir_min_depth` or more reaches the requested depth.
- **`cont_hist`:**
  - Different nodes from off on a bench position.
  - The table is zero after `new_game`.
- **`singular`:**
  - A position where every move but one is excluded returns `alpha` from the excluded search, not
    a mate score.
  - The search with the switch on completes depth 10 on the bench positions without passing
    `MAX_PLY`.
- **Ops:** the `SWITCH_OF` test as above. `vektr-ops tune` leaves out `rfp_*` while `rfp` is 0.

## Rollout

1. The code branch `search-techniques` with this spec, the plan, and the code. Review, then a pull
   request. Merging changes nothing about play.
2. After the merge, a branch `search2-enable` from `main`. For each switch in order, on the owner's
   word:
   1. Set it to 1 and run the tests and the bench.
   2. Add a `docs/bench.md` row, then commit and push.
   3. Check that `vektr-ops status` shows no open round, then run `vektr-ops gate search2-enable`.

   On accept, go on to the next switch. On reject, `git revert` the switch's commit and go on.
3. When all eight are decided, open a pull request for `search2-enable`, archive the TODO item, and
   propose a tuning run for the accepted numbers.

## Left to the builder

- How the eval and excluded-move stacks are laid out (fields or one per-ply struct).
- The exact test positions, chosen from the existing tactics and bench sets.
- Whether the futility check-detection play and undo shares code with the main loop.
