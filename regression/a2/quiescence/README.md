# A2.6A.1–3 — Immediate mates at the quiescence boundary

Follow-up results cover [A2.6A.4 quiet checks](checks.md), [A2.6A.5 capture horizons](captures.md) and [A2.6A.6 search interactions](interactions.md).

**Keep the champion.** The exhaustive detector (Q1) catches the missed
mate, but it costs 32.8% of median throughput in the local screen and
introduces a confirmed 520 cp loss on a sound sacrifice. This is an
offline diagnostic. The default engine and network stay unchanged.

## What changed in the games

- **iapMXt4j** — After 21.c4! Rxd2, both 22.Qh8# and 22.Rh8# are legal.
  Q0 returns −298 cp for White, Q1 finds Rh8# first and returns mate in one.
  With one ply from 21.c4, Black changes from Rxd2 (+298) to Bxd2+ (+91).
  Stockfish still evaluates Bxd2+ at −536 for Black at 5M nodes. From the
  original position both versions choose 13...Nxe5 at 1M and 5M. In the
  champion's depth-16 iteration, 21.c4 falls from five plies to two and
  reverse futility pruning returns +140 for Black before quiescence.
- **ngTq7rqG** — After 23.Nxg7, the champion stops at +19 for Black in
  a [−89, −88] window. Stockfish gives Black −428 for Nxg7 versus −6
  for Bxg7 in separate 5M forced searches. Q1 leaves the one-ply search
  unchanged. At the original 1M root Q1 chooses Bd7 over Bxh3, worth
  +300 cp at 5M verification. The root change alone cannot establish
  that Q1 understood Nxg7.
- **wm6UUcJJ** — At 250K Q1 abandons Bh2+ for Qe7. Stockfish 19
  forced scores fall from −3 to −495 at 2M and from 0 to −520 at 5M.
  The other large change, y036vnTO, gains 386 cp at 250K but loses
  104 cp at 1M when checked at 5M.

| Original decision | Q0 offers | Q1 offers |
|---|---:|---:|
| 24 unsound, 50K | 4 | 4 |
| 24 unsound, 250K | 1 | 1 |
| 24 unsound, 1M | 2 | 1 |
| 24 unsound, 5M | 1 | 1 |
| 20 sound, 250K | 13 | 11 |

[Summary and changed moves](summary.json) uses side-to-move scores.
[Independent references](references.json) use fresh 2M searches with
one thread, 16 MiB hash and the last exact result. Recheck all changed
moves on a board at 5M when the spread exceeds 150 cp. A parent-forced
score belongs to the player making the resource move. Mate scores use
a 100000 sentinel in Stockfish and 30000 minus ply in the engine.

## Frozen sample and parity

[Positions](positions.jsonl) contains 354 unique full histories and FENs.
Roles overlap. It covers Experiment A's 100, the 50 pilot cases (six shared),
44 pre-offer decisions, 48 extra played offers and 11 constructed stress
cases. The extra played offers have no blanket unsound label. There are
39 distinct before/after pairs from the 78 preferred defense paths,
24 accepted-position 5M PV tips, two off-PV forks with both alternatives
and the mate position. All indices are zero-based. [Input hashes](manifest.json)
pin the champion network and archived sources. The independent 500 cases
and sealed training test set remain untouched.

[Coverage](coverage.json) compares all 354 full-window Q0 probes with the
default engine and checks audit-on/off parity. All match in raw score,
quiescence score and line. Python-chess reconstructs the legal inventory
at every visit, even before stand-pat cutoffs. The trace records windows,
static scores, check status, captures, promotions, quiet checks, mates,
SEE exclusions, tried moves, subtree nodes and exit reason. Of 1,227
visits, 299 ended at stand pat, 197 at beta, two in mate and 729 exhausted
the move list. Five visits had a quiet mate, four below entry. Only the
deliberately included iapMXt4j mate probe changed under Q1. Standalone
probes isolate quiescence. Full search performs the usual draw tests first.

[Path replays](paths.json) match every completed iteration and final node
total with tracing disabled on 26 searches. Three of the 24 accepted PVs
end at a transposition cutoff. Of 21 quiescence endpoints, byhyqnJn has
a Stockfish mate in eight beginning with a quiet check. On the other 20,
both variants have 189.2 cp mean absolute error, 16 optimistic scores,
median signed error +112.5 cp and eight errors above +150 for the attacker.
These are selected endpoints, so they cannot estimate general playing strength.

The [classification](classify.py) flags opportunities for later tests.
It identifies one missed immediate mate, four earlier cutoffs (including
three TT hits) and the Nxg7 stand-pat exit. For errors over 150 cp or
a forced mate at tips, resources and after-defense positions, four have
an unsearched reference quiet check and 17 have a capture immediately
before or at the boundary. The other 25 unflagged large discrepancies
are residual evaluation cases. Flags may overlap. A cutoff, nearby
capture or residual score gap alone cannot establish causality.

## How Q1 was tested

The optional search-trace build checks legal noncaptures before stand pat
at the first quiescence ply only. It plays each on a cloned board, verifies
check and stops on the first mate with no legal evasion. This includes
noncapturing promotions. It adds no recursive quiet-check search. Mate
verification work is outside the engine's node count.

[Measurements](measurements.json) covers 216 fixed-node pairs plus two
one-ply pairs. All fixed-node Q0 results match A2.5 in score, PV, depth,
completed nodes, total nodes and quiescence nodes. On the 100 Experiment A
positions at 50K nodes, Q1 detected mates on 7,369 of 1,942,683 entries
(0.38%, including repeated visits). The timing sample repeats these
100 pairs serially after warm-up with alternating order. Median paired
Q1/Q0 nodes per second was 0.672. Use the timing array for speed,
since the main searches ran concurrently. This short timing screen
does not measure fixed-time depth or Elo.

## Local reproduction

Run from the repository root with the archived champion network and
Stockfish 19 available. Regenerating replaces the local reports.
The freeze step recreates the manifest and is only needed to rebuild
the dataset. Run the timing step without competing workloads.

```sh
(cd engine && cargo build --release --bin vektr --example search_trace)
(cd engine && cargo build --release --features search-trace --example boundary --example search_trace --target-dir ../state/a26/build)
for step in freeze audit paths measure references classify
do
  ops/.venv/bin/python regression/a2/quiescence/"$step".py || exit 1
done
ops/.venv/bin/pytest -q regression/a2
(cd engine && cargo test --release --lib --features search-trace --target-dir ../state/a26/build)
```

The boundary example takes NET, Q0 or Q1, and audit, probe, depth=D or a
node limit. Supply one complete UCI move history from startpos on stdin.
The [ranking plan](../../../docs/superpowers/plans/2026-12-22-lichess-ranking.md)
tracks the remaining experiments.
