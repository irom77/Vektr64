# A2.6A.4 — Searching quiet checks at quiescence entry

**Keep all five variants offline.** All retained the champion's 189.2 cp
mean absolute error on the 20 finite sacrifice endpoints and eight severe
optimistic errors. Every variant still played 13...Nxe5 in iapMXt4j at
5M nodes. Investigate capture horizons in A2.6A.5 next.

## Checking the four missed moves

Each variant starts from Q0. Preserve the stand-pat cutoff, capture filters,
queen promotions and all mandatory evasions. After ordinary tactical moves,
search selected legal noncapturing checks only on entry to quiescence. A
check can force evasions at later plies. No quiet checks are added there.

- Q2 admits every additional quiet check.
- Discovered admits a check from a piece other than the mover, including
  double checks. Castling is excluded from this category.
- Double requires two or more checkers.
- Few allows at most two legal replies, including zero.
- Safe requires that no legal reply captures a checker, including en passant.
  The name describes immediate capture only.

The safe filter tried all four reference moves with 59 extra checks across
354 positions. Q2 tried the same four with 287. The few-reply filter tried
the last two. Discovered and double tried none of the four.

| Game | Check | Q0 | Q2 and safe | Stockfish 19 |
|---|---|---:|---:|---:|
| WuJmED1e | d5c4 | +61 | +61 | −232 |
| HB205nke | c5b4 | −183 | −144 | −447 |
| y036vnTO | e1e8 | −73 | −15 | −533 |
| byhyqnJn | h3g4 | +307 | +625 | mate in 8 |

Scores are from the side to move. In a full window outside check, adding
moves can only maintain or raise the stand-pat result when existing lines
are unchanged. The first three probes already scored too high. In the
last, the checking move helps but the engine still misses the forced mate.

Q2, few and safe solve the immediate mate test and avoid 21...Rxd2 at
one ply. Discovered and double miss this mate. All five leave the one-ply
result after 23.Nxg7 unchanged.

## Decisions and cost

| Mode | Unsound offers at 50K / 250K / 1M / 5M | Sound offers at 250K | After-defense MAE | Probe nodes | Depth-7 nodes | Median NPS change | Filter ns |
|---|---|---:|---:|---:|---:|---:|---:|
| Q0 | 4 / 1 / 2 / 1 | 13 | 304.4 | 1,227 | 942,926 | — | — |
| Q2 | 4 / 2 / 2 / 2 | 13 | 311.1 | 2,908 | 1,138,757 | −3.2% | 132 |
| Discovered | 4 / 1 / 1 / 1 | 13 | 304.4 | 1,267 | 942,874 | −2.9% | 119 |
| Double | 4 / 1 / 1 / 1 | 13 | 304.4 | 1,227 | 943,471 | −3.0% | 120 |
| Few | 4 / 1 / 2 / 1 | 11 | 305.8 | 1,579 | 931,571 | −4.9% | 152 |
| Safe | 4 / 2 / 2 / 1 | 10 | 311.1 | 2,074 | 1,002,428 | −4.9% | 154 |

The 24 unsound decisions and 20 sound controls show why counting offers
alone is insufficient. In ngTq7rqG, Q2 recovers 300 cp at 250K and loses
the same 300 cp at 5M. Few and safe both abandon a drawing move in
wm6UUcJJ at 250K, losing 520 cp. Safe also loses 463 cp in the 78hy7M9P
persistent case at 50K. Discovered and double avoid Nxe5 at 1M (+165 cp)
but still choose it at 5M. Double adds no moves on the isolated probes
and 120 during depth-7 searches. The isolated positions do not represent
all interior nodes.

[Screen](checks.json) includes 354 full-window probes, 216 matched
fixed-node comparisons and two depth-one comparisons per mode. The Q0
runs reproduce the previous baseline. Python-chess verified each extra
move set independently. After-defense error covers 39 positions.
[Summary](check-summary.json) lists changes, lines and score deltas.
[Stockfish checks](check-references.json) cover 43 distinct positions
with changed moves. Compare forced moves at 2M, repeating all moves on
a board at 5M if the spread exceeds 150 cp. The large changes above use
the 5M results. Repeated budgets share games and cannot establish Elo.

[Serial costs](check-cost.json) use the 100 Experiment A positions,
rotated order, one thread and 50K nodes for paired throughput. Treat small
timing differences as approximate. The depth-7 searches separately measure
tree size with aspiration disabled. [Filter timing](generation.json) uses
the 352 non-check boards with legal noncaptures prepared in advance.
It includes mask construction and check selection per board, excluding
recursive search. Report the median of ten batches of 200 sweeps after
warm-up. Search can skip this cost at a stand-pat cutoff.

## Local reproduction

Use the frozen [A2.6A inputs](README.md). Run serial measurements on
an idle machine. The scripts replace the A2.6A.4 reports only.

```sh
(cd engine && cargo build --release --features search-trace --example boundary --target-dir ../state/a26/build)
D=regression/a2/quiescence
ops/.venv/bin/python "$D/checks.py"
ops/.venv/bin/python "$D/check_cost.py"
ops/.venv/bin/python "$D/references.py" --checks
ops/.venv/bin/python "$D/check_report.py"
ops/.venv/bin/python "$D/generation.py"
ops/.venv/bin/pytest -q regression/a2
(cd engine && cargo test --release --features search-trace --lib --test quiet_checks --target-dir ../state/a26/build)
```
