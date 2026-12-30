# A2.6C.3 — Independent tests at the two TT writes in iapMXt4j

**Keep the champion.** None of six single-visit changes corrected either
depth-10 lower bound after 17.Nxe5, prevented the extension of 17.h5,
or avoided 13...Nxe5. Three changes made the root evaluation 44 cp more
optimistic. This diagnostic covers one game and cannot estimate Elo.

## What changed

The [C.1–2 traces](../README.md) identified two iteration-15 searches of
17.Nxe5 Qxe5 18.O-O-O Rc8 19.Kb2. Replay each writer independently.
For each, restore the two plies lost on castling, restore the two plies
lost on Kb2, or suppress reverse futility pruning (RFP) once after Kb2.
Each run starts fresh from the original game history. The earlier search
runs normally when the second writer is targeted. No combined changes.

| Selected visit | Offset | After Kb2, Black cp | Nodes after Kb2 | Depth 16 nodes | Root cp | Main line at move 16 |
|---|---:|---:|---:|---:|---:|---|
| Baseline, first / second | — | +192 / +192 | 1 / 1 | 4,677,508 | −16 | ...Bf5 |
| First, restore O-O-O | 2,423,574 | +192 | 1 | 4,990,753 | +28 | ...Bg4 17.h5 |
| First, restore Kb2 | 2,423,683 | +192 | 1 | 4,677,508 | −16 | ...Bf5 |
| First, bypass RFP | 2,423,683 | +177 | 3 | 4,677,555 | −16 | ...Bf5 |
| Second, restore O-O-O | 2,458,556 | +79 | 81 | 4,804,992 | −11 | ...Bf5 |
| Second, restore Kb2 | 2,459,040 | +134 | 245 | 4,986,118 | +28 | ...Bg4 17.h5 |
| Second, bypass RFP | 2,459,040 | +124 | 95 | 4,976,745 | +28 | ...Bg4 17.h5 |

After Kb2 the scores are **lower bounds** from narrow searches. The
first writer needed only +5 and the second +73 for Black. Even the
lowest return, +79, cleared its cutoff. Restoring castling changed its
White upper bound from −16 to −10 in the first writer and from −108
to −78 in the second. Neither cleared White's threshold.

In every run the original writes remained +5 and +73. Iteration 16
reused +73 in the verification excluding h5, then extended h5. Three
runs also made later writes to the same position. The last of those
bounds was +30 or +29. A change in the final root score alone would
therefore be misleading. [Runs](runs.json) retains both source searches,
iteration-16 visits, completed lines and costs.

## Where the extra work stopped

The first writer still pruned after Kb2 at depth three when Kb2 alone
received full depth. In the four searches that got past RFP, Black
cut off before reaching Stockfish's 19...Qb5+. Fresh Stockfish 19
searches after each cutoff move agreed on White's reply at both budgets.

| Intervention | Black cutoff | White reply | Stockfish cp for White, 250K / 1M | Champion search of the reply |
|---|---|---|---:|---|
| First RFP | ...Bf5 | e4 | +427 / +437 | Quiet move outside quiescence |
| Second O-O-O | ...h5 | Rh3 | +383 / +401 | 19 nodes, White upper bound −92 |
| Second Kb2 | ...Rc6 | Rb1 | +270 / +310 | One node, RFP returns +214 for Black |
| Second RFP | ...Rc6 | Rb1 | +270 / +310 | One node, stand pat returns +214 for Black |

[Alternative traces](alternatives.json) follow the actual cutoff moves
and their replies with the same individual intervention. The two ...Rc6
searches demonstrate how distinct pruning decisions can yield the same
static score. For C.4, test selective verification of the competing
response, including quiet replies at the horizon. Require improvement
at both the writer and root before considering a candidate.

## Reproduction

From the repository root, use the C.1–2 evidence, network and Stockfish
recorded in the [manifest](manifest.json).

```sh
(cd engine && cargo build --release --features search-trace --example search_trace --target-dir ../state/a26c/source)
uv run --project ops python regression/a2/coverage/tt_source.py
uv run --project ops pytest -q regression/a2/coverage/test_tt_source.py
```

The diagnostic example accepts `-- source WRITER_PLY [lmr|rfp PLY START]`
after a legal trace path. The selected writer is at ply 8, the action at
ply 10 or 12. The runner verifies exactly one bypass at the requested
offset, an identical trace before it, and the resulting depth or cutoff.
It matches the two writes by path and chronological order because an
earlier intervention can shift the second offset. Every fixed-depth
replay matched the 5M replay through depth 16. The node-limit check
runs every 2,048 nodes, so each 5M run stopped at 5,001,216 including
the unfinished next iteration. Raw traces stay under `state/a26c/source`.
