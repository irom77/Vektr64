# A2.6A.6 — Main search and quiescence interactions

**Decision** — Keep the champion. No general Q5 candidate emerged. Pruning
can prevent a quiescence change from running at all. Removing that cutoff
still left a tactical horizon in both games. Only a move-specific depth
probe changed an original sacrifice decision.

## Method

[54 paired replays against two frozen baselines](interactions.json) include
the two unchanged runs. Each starts with the champion network, full game
history, fresh 16 MiB table, one thread and the original node limit.
Both baselines matched the plain example through every completed iteration
and total nodes. All variants completed the same depth as their baseline.
The [frozen paths](paths.json) identify one parent visit by full path,
iteration and starting node. Child moves are keyed by move so shifting
the cost of the first child cannot silently move the second intervention.

LMR and reverse futility (RFP) bypasses affect only the selected child.
Wide skips its PVS scout and uses the remaining parent window. An earlier
LMR scout still runs unless separately bypassed. Q1 looks for immediate
quiet mates. Q4 full searches all legal moves one ply at each quiescence
entry under that move. Both include any re-searches and end before the
next sibling. Ordinary extra depth changes the requested main-search
depth, retaining normal pruning. Later visits use ordinary search with
the resulting table and history updates. The saved ancestor arrays give
ply, path move, node score, bound and path move score, nearest parent first.

All local move scores below are White centipawns. Bounds describe the
search window, not exact evaluations. Root scores are Black centipawns.
The deeper controls are exploratory and use knowledge of the missed move.

## iapMXt4j · 5M nodes · depth 16

21.c4 ranked 21st. White already had +16 from Nd4. The nominal five-ply
child was reduced to two and immediately cut by RFP.

| Intervention on c4 | White result | Child nodes | Q entries | Q hits |
|---|---:|---:|---:|---:|
| Baseline, Q1 alone or Q4 alone | ≤−140 | 1 | 0 | 0 |
| Bypass RFP | ≤−91 | 16 | 1 | 0 |
| Bypass RFP and use Q1 | ≤−91 | 6 | 1 | 1 |
| Restore LMR depth | ≤+9 | 149 | 59 | 0 |
| Restore depth and use Q1 | ≤+9 | 149 | 59 | 2 |
| Restore depth and use Q4 | ≤+15 | 937 | 59 | 59 |
| Restore depth and add two main plies | ≤+16 | 286 | 83 | 0 |
| Restore depth, add two main plies and use Q4 | ≥+23 | 10,971 | 498 | 498 |
| Restore depth and add six main plies | ≥+26 | 6,661 | 1,830 | 0 |

Restoring depth removed the RFP condition, so also disabling RFP had
no incremental effect. Q1 found mates without improving the bound.
The combination of two extra main plies and Q4 beat the incumbent and
forced a re-search. White reached beta at +23. One ply earlier Black
switched from 20...Qc5 to 20...Qf6, keeping −16 and 13...Nxe5 in all
20 runs. The local recovery did not establish that the alternative queen
move is sound. Evaluate that branch before spending more nodes on c4.

## ngTq7rqG · 250K nodes · depth 11

The fork window was [+70,+139]. Bxg7 set alpha to +88. Nxg7 reached
quiescence without a reduction. Widening its scout still returned ≤−19
by stand pat. Q4 on the knight returned ≤+39 with either window. On the
bishop Q4 actually increased the incumbent to +101.

| Bxg7 treatment | Nxg7 treatment | Bxg7 | Nxg7 | Root |
|---|---|---:|---:|---|
| Baseline | Baseline | +88 | ≤−19 | Bxh3 −88 |
| Baseline | Two main plies | +88 | ≤−19 | Bxh3 −88 |
| Baseline | Two plies, bypass RFP | +88 | ≤+39 | Bxh3 −88 |
| Baseline | Two plies, bypass RFP, Q4 | +88 | ≤+39 | Bxh3 −88 |
| Two main plies | Baseline | ≤+48 | ≤−19 | Bxh3 −63 |
| Two main plies | Q4 | ≤+48 | ≤+39 | Bxh3 −63 |
| Baseline | Eight main plies | +88 | ≤+87 | Bxh3 −88 |
| Baseline | Ten main plies | +88 | ≥+140 | Bd7 −103 |
| Two main plies | Ten main plies | ≤+48 | ≥+140 | Bd7 −103 |

Adding one or two ordinary plies to Nxg7 introduced an RFP cutoff at
one node. Bypassing it opened the subtree, but the knight still failed
low. Deepening Bxg7 alone lowered its bound below the incoming alpha
of +70. Other moves and later searches then mattered. The ten-ply
knight probes cost 8,466 and 8,584 nodes and were the only two of 34
runs to avoid the sacrifice. Ten was the first successful depth tested,
with nine untested. The [A2.2 forced comparisons](../lines.jsonl) give
Bd7 −79 versus Bxh3 −379 at 5M Stockfish nodes.

## Disposition and reproduction

These two selected visits establish mechanisms only. No position-independent
rule survived for A2.6A.7 timing or independent validation. Retain the
[prior screens](captures.md) and keep the production engine unchanged.

From the repository root with the frozen champion available locally, run

```sh
(cd engine && cargo build --release --example search_trace)
(cd engine && cargo build --release --features search-trace --example search_trace --target-dir ../state/a26/build)
uv run --project ops python regression/a2/quiescence/interactions.py
uv run --project ops pytest -q regression/a2/quiescence/test_interactions.py
```

The feature example accepts `-- replay PARENT_START MOVE=FLAGS ...`
after the single-iteration path. [The matrix](interactions.py) specifies
each move, flag combination and reference check. No UCI setting is added.
