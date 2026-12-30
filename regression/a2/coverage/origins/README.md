# A2.6C.1–2 — Where did the TT scores come from?

The engine wrote optimistic lower bounds before it reused them. In 15 of
16 discovery positions with a selected TT return, the stored value exceeded
both Stockfish estimates by at least 50 cp. All 15 searches also undervalued
the preferred reply to the move that produced the bound. Twelve of those
replies received their nominal depth. A blanket change to TT priority or
late-move reductions has weak support here.

## C.1 — Follow the write

The fresh single-worker champion search reproduced the final iteration's
depth, nodes, score and PV for the 39 distinct B.5 misses, 124 confirmed
replies from separate games, and one additional path in iapMXt4j. The
screen split uses whether the champion chose the agreed Stockfish reply.
The case study is separate because it revisits a discovery game.

| Group | Positions | Positions with a return | Ordinary reads | Singular verification reads | Earlier reads | Distinct source writes | Optimistic writes |
|---|---:|---:|---:|---:|---:|---:|---:|
| Verified miss | 39 | 16 | 13 | 9 | 0 | 16 | 15 |
| Screen disagreement | 41 | 14 | 8 | 7 | 0 | 14 | 7 |
| Screen agreement | 83 | 5 | 5 | 0 | 0 | 5 | 2 |
| 17.Nxe5 case | 1 | 1 | 0 | 1 | 2 | 1 | 1 |

The ordinary read is a TT return immediately after the target defense at
the frozen parent visit. Verification reads come from that parent's
excluded search when it awarded an extension. Only the case study adds
earlier visits in the same iteration. Some reads use the same entry.
These categories exclude TT hits that merely supply a move.

[Writes and reads](writes.jsonl) records the consumer, preceding successful
writes to the key, original move route, search window, iteration, node
offsets, stored depth and bound, best searched move and supporting child.
The trace follows the board key across every iteration, including null
moves and transpositions. It probes immediately after a store to exclude
rejected replacements. A fail-low can inherit a move, so reconstruct the
first maximum from actual move results. Match the last completed write to
the observed read by key, depth, bound, score and move. All 45 matched.
Every consumed writer used the consumer's route. One earlier upper bound
came through a null move and was excluded from same-history comparisons.

## C.2 — Locate the first disagreement

[References](references.json) contains 122 histories searched independently
at 250K and 1M nodes by Stockfish 19, one thread, 16 MiB, fresh game per
search. Use the last non-bound score and preserve partial bounds separately.
Scores are side-to-move cp. Use a 50 cp exploratory margin against **both**
estimates. A lower bound can demonstrate optimism, an upper bound can
demonstrate pessimism, and an exact value can do either. Skip mate scores.
A zero gap means insufficient evidence of a conflict. The engines' score
scales and search budgets differ, so these are diagnostic disagreements.

[Comparisons](comparison.jsonl) identifies the first qualifying optimistic
write on the same history and the write actually read. For each, replay
the original search through its supporting move, then follow up to 12 plies
of the 1M Stockfish continuation, taking the last search attempt at each
move. Re-root Stockfish after the supporting move and again after its
preferred reply. Negate the latter score to compare with the reply's
search result. The child gap and reply gap are distinct from the TT gap.

Of the 15 optimistic discovery writers, nine came from an earlier iteration
and six from the same iteration as the read. In 13 the disagreement was
already present at an earlier write. Both references chose the same
response in 14. All 15 responses were undervalued by at least 50 cp against
both re-rooted scores. Three received only a reduced search, 12 received
nominal depth. Deeper cutoffs remain possible even at nominal depth.
The screen differs in depth and composition. Two of five TT returns on
correct replies also met the score threshold. Neither score disagreement
nor TT reuse alone proves a wrong root decision.

## iapMXt4j — 17.Nxe5

After 16...Bg4 17.Nxe5, Stockfish scores Black at −151 and −146 cp.
The first four writes were upper bounds compatible with those estimates.
In iteration 15 the following two searches both tried 17...Qxe5 first.

| Writer start | Stored depth | Black lower bound | White 18.O-O-O | Nodes on castling |
|---:|---:|---:|---:|---:|
| 2,411,154 | 10 | +5 | ≤ −16 | 119 |
| 2,444,869 | 10 | +73 | ≤ −108 | 494 |

Iteration 16 reused +73 at offsets 3,260,682 and 4,073,176 and during
singular verification at 4,101,967. The second writer extended ...Qxe5.
Both writers ranked castling fifth and reduced it two plies without a
retry. After 18.O-O-O Rc8, 19.Kb2 ranked nineteenth and also lost two
plies. Its entire search was one node. Reverse futility returned +192 for
Black before ...Qb5+ was searched. Stockfish gave Black −108 and −218
after Kb2. This locates a concrete disagreement inside both source
searches. A controlled replay is needed to establish its effect on the root.

## Reproduce from repository root

Use the B.5 frozen inputs, archived champion network and local Stockfish.
Raw logs and query caches stay under `state/a26c`. The diagnostic example
accepts `-- origin` after a legal path. This mode follows the final board
key across all iterations, including its immediate children.

```sh
(cd engine && cargo build --release --features search-trace --example search_trace --target-dir ../state/a26c/build)
uv run --project ops python regression/a2/coverage/tt_origin.py
uv run --project ops python regression/a2/coverage/tt_compare.py
uv run --project ops pytest -q regression/a2/coverage/test_tt_origin.py
```

[Manifest](manifest.json) records the builds, evidence hashes and counts.
[C.3 independent replays](source/README.md) retained both lower bounds
and the original sacrifice in all six tests.
