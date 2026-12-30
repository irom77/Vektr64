# A2.6B.1–4 — Defensive resources across competing variations

**Targeting several defenses can overturn 13...Nxe5 in
[iapMXt4j](https://lichess.org/iapMXt4j#25), but none of the search
changes did so at 5M nodes.** The lowest-cost recovery at depth 16 took
9.84M nodes, 2.10 times the champion's cost. The successful runs used
prior knowledge of the lines and intervened only from iteration 16.
Keep the champion. These experiments provide no estimate of Elo.

## Results at the original decision

[All 67 configurations](matrix.md) include one baseline, 58 search
interventions and eight artificial reference-score controls. All 59
configurations using the engine's own evaluation chose the sacrifice at
5M. Three avoided it when allowed to finish depth 16.

| Targets and treatment | Paths reached | Move at 5M | Move at depth 16 | Nodes to depth 16 | Champion at that cost |
|---|---:|---|---|---:|---|
| Baseline | 8/8 observed | Nxe5 | Nxe5 | 4,677,508 | Nxe5 |
| Four primary and five new, +6 plies | 8/9 | Nxe5 | Qe7 | 11,905,583 | Nxe5, depth 18 |
| All, +4 plies | 11/13 | Nxe5 | Qe7 | 9,837,842 | Nxe5, depth 17 |
| All, +6 plies | 11/13 | Nxe5 | h6 | 16,866,100 | Nxe5, depth 19 |

Independent forced Stockfish 19 scores at 20M nodes were **−300 cp
for Nxe5, −84 for Qe7 and −39 for h6**, all for Black. That gives
improvements of 216 and 261 cp. See the [initial tree](tree.json),
[second-pass checks](branches.json) and [equal-cost searches](equal-cost.json).
The engine checks the node limit periodically, so actual totals can exceed
the requested limit by up to 2,047 nodes.

The smallest successful set tested contained nine paths. This is not a
proven minimum. The five newly identified defenses alone failed. Pairing
them with the primary four worked at +6 but pairing them with the four
other initial defenses failed. Starting the 13-path +4 and +6 policies
at iteration one lost two and three completed plies respectively at 5M.
Both still sacrificed when allowed to finish depth 16. Changes to earlier
searches affect later move ordering, cached results and which paths are
visited. Extra depth has no consistent monotonic effect here.

## B.1 — Frozen baseline

[197 unique histories and FENs](positions.jsonl) give 788 champion
searches at 50K, 250K, 1M and 5M nodes. Include 24 unsound and 20 sound
offers both before the decision and after acceptance, the 50 pilot
positions including the six persistent failures, 48 additional offers
and 11 constructed stress cases. Retain the game history, group labels,
pilot split, move, full reported line, score, depth, completed nodes and
total nodes. Scores here use the side to move. The primary and persistent
cases are checked against A2.5. The other positions are frozen for
subsequent screening. Intervention results concern one development case.

## B.2 — Competing variations

The common line is 13...Nxe5 14.fxe5 Rxe5 15.h4 Qe7 16.Nf3. The map
uses forced Stockfish searches at 2M and 5M with 20M on selected paths,
one thread, a fresh 16 MiB table and full history. Keep the last completed
exact score and record any newer bound separately. A forced score at the
parent may differ from a fresh search at its child. The tree includes
fresh 250K champion child probes. The following comparisons use the same
budget on both moves, in centipawns for Black.

| Decision | Stronger defense | Comparison | Budget |
|---|---|---|---:|
| 16...Bg4 | 17.Nxe5 −273 | 17.h5 −50 | 5M |
| 16...Bf5 17.Qb2 Re4 | 18.Nd4 −178 | 18.h5 −69 | 5M |
| 18.h5 Rd8 19.hxg6 hxg6 | 20.Bg5 −130 | 20.g3 +98 | 20M |
| 20.g3 Qc5 | 21.c4 −523 | 21.Nd4 −31 | 5M |

After 20.g3, **20...Qf6 holds** at 20M. The tempting 21.c4 opens the
diagonal to b2 and permits ...Qxb2. White can play 21.Nd4 and Black
can respond ...Bg4. Following 21.Nd4 with ...Qe5 instead reaches the
same board as ...Qc5 21.Nd4 Qe5. The two histories remain separate in
the experiment. The forced ...Qe5 search and fresh 22.Nxf5 searches
disagree, so the drawing conclusion rests on ...Bg4.

## B.3 — Why the moves were missed

[Original traces](traces.json) and [additional traces](more-traces.json)
cover 18 paths. Each reproduced the plain search through every completed
iteration and the total node count. At the last depth-16 visit where
each primary defense was searched, each child returned after one node.

| Defense | Rank | Requested → searched plies | Immediate stop |
|---|---:|---:|---|
| 21.c4 | 21 | 5 → 2 | Reverse futility |
| 20.Bg5 | 8 | 7 → 5 | Transposition table |
| 18.Nd4 | 5 | 9 → 7 | Transposition table |
| 17.Nxe5 | 2 | 4 → 4 | Transposition table |

These observations separate reductions from cutoffs. The stored depth
was already sufficient without the reduction on 20.Bg5 and 18.Nd4.
17.Nxe5 was never reduced on that visit. Earlier in the same iteration,
18.Nd4 received 144,046 nodes on one visit. Examining only the last
cutoff would hide that work. A late rank alone cannot establish a move
ordering error. The deeper runs expose horizon sensitivity and competing
variations, without isolating a standalone NNUE error.

Visit records include windows, reductions, retries, child scores, bounds,
stops, TT data and ancestor results. Child and ancestor scores use their
own side to move. The separate fresh full-window quiescence probe records
raw score, moves and endpoint FEN. The four one-node exits above never
entered quiescence. The simultaneous logs count actual quiescence entries
under each attempted correction.

## B.4 — Simultaneous corrections

- [Initial matrix](results.json) — B0 observes. B1–B4 select 21.c4,
  20.Bg5, 18.Nd4 and 17.Nxe5 respectively. B5 pairs Nd4 and Bg5.
  B6 selects all four. B7 adds 18.Nd4 after ...Re3, 17.c4 after ...Bg4,
  20.Rc1 and 22.Nxf5 on the ...Qc5 route. These extra moves are probes,
  including near-equal alternatives.
- [Expanded matrix](followup.json) — Add 18.O-O-O after 16...Bg4
  17.Nxe5 Qxe5, 19.Kf2 after 18.Nd4 Bg4, 18.Kf2 after 17...Rd8 or
  17...h5, and 18.Nxe5 after 17...Re8. Stockfish selected each at 5M,
  then independently searched the forced move at 2M and 5M.
  [Subset tests](ablation.json) vary which sets are enabled and when.
- Each intervention matches the entire root-relative move history on
  every visit from the selected iteration, including retries. It cannot
  force an ancestor to reach a particular branch. Bypass events and
  distinct completed paths are recorded separately. The default start
  of 16 preserves all earlier champion iterations. Iteration-one runs
  check sensitivity to that choice.
- Restore removes the target's late-move reduction. Cutoffs also protects
  the move from late-move and move-futility pruning and bypasses applicable
  child TT, reverse-futility, null-move and internal-reduction decisions.
  D2, D4 and D6 add ordinary plies to that policy. Wide uses the remaining
  parent window instead of a PVS scout. Pruning elsewhere remains enabled.
- B8 replaces the reached child's value with the finite forced reference
  score in side-to-move units. The original eight paths use 20M and the
  new five use 5M. The expanded reference runs reached only six paths
  each at depth 16 and still chose the sacrifice, finding ...Bg4 or
  ...Rc8 after 17.Qb2. A separate 16.Nf3 substitution led Black to
  15...Qc7. Replacing the evaluation immediately after 14.fxe5 with
  −282 cp from iteration one recovered ...h6 at both limits. This last
  control confirms that a sufficiently early correction can propagate
  to the root. It supplies the answer to the search and cannot serve as
  a playing rule. No reference scores are available through UCI.

[A2.6B.5](ordering/README.md) tested 19 ways to rank quiet replies.
No ordering rule improved top-three coverage on both samples.

## Local reproduction

Run from the repository root with the frozen champion and Stockfish 19
available. The [manifest](manifest.json) records binary and evidence
hashes. Local caches live under `state/a26b`. To read the findings on
the playing machine, use only the saved reports.

```sh
(cd engine && cargo build --release --example search_trace)
(cd engine && cargo build --release --features search-trace --example search_trace --example boundary --target-dir ../state/a26b/build)
for step in freeze_defenses map_lines trace_defenses simultaneous followup ablate evidence; do
    uv run --project ops python "regression/a2/coverage/$step.py" || exit 1
done
uv run --project ops pytest -q regression/a2/coverage
```

The trace example accepts `-- defenses FIRST POLICY SCORE:MOVE,MOVE ...`
after the ordinary path arguments. The trace path selects logging while
each score and move sequence selects an independent intervention. The
feature is disabled in ordinary builds.
