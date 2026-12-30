# A2.6C.4–6 · Defensive retries

**King retries passed this screen, then were [rejected in games](../../../matches/README.md). Champion unchanged.** The floor applies only
to quiet replies, so king 3 and 5 produced identical rows. King 3 alone faced the
10 held-out rows once at 250K and tied the champion. Quiet 3 and both 3 added severe
losses. Quiet 5 lost a pilot solve, added a severe loss and cost 0.41 ply at 5M.

On iapMXt4j all 24 local runs kept c6e5 at 5,001,216 nodes.
Retry-off matched the champion's completed iteration, total and both e7e5 lower bounds (+5, +73).
Quiet retries alone left both bounds intact. Branch king and combined retries at floor 3
changed the second to upper +4. Combined floors 5 and 7 produced upper +4 on the
first write and eliminated the second. The results file records absent writes as null.

## Paired results

Each offer budget covers 24 unsound and 20 sound offers. Pilot covers 40 development
and control rows. Loss and change from champion are mean cp. U and S count offers
chosen. Severe counts losses above 200 cp, with newly affected rows in parentheses.
Solved means loss ≤50 cp. Depth averages the last completed iteration.

| Set | Mode | Loss | Δ | U | S | Severe (new) | Solved | Depth |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 250K | champion | 23.55 | +0.00 | 1 | 13 | 2 (0) | 42 | 11.50 |
| 250K | king 3/5 | 17.43 | -6.11 | 0 | 13 | 1 (0) | 43 | 11.50 |
| 250K | quiet3 | 20.61 | -2.93 | 2 | 13 | 2 (1) | 40 | 11.43 |
| 250K | both3 | 31.82 | +8.27 | 2 | 12 | 3 (2) | 39 | 11.41 |
| 250K | quiet5 | 16.16 | -7.39 | 1 | 12 | 1 (0) | 42 | 11.39 |
| 5M | champion | 14.66 | +0.00 | 1 | 16 | 1 (0) | 41 | 18.36 |
| 5M | king 3/5 | 10.09 | -4.57 | 1 | 19 | 1 (0) | 42 | 18.41 |
| 5M | quiet3 | 9.55 | -5.11 | 1 | 18 | 1 (0) | 42 | 18.11 |
| 5M | both3 | 13.30 | -1.36 | 1 | 17 | 1 (0) | 41 | 18.07 |
| 5M | quiet5 | 11.39 | -3.27 | 1 | 17 | 1 (0) | 41 | 17.95 |
| Pilot | champion | 71.85 | +0.00 | – | – | 4 (0) | 24 | 11.93 |
| Pilot | king 3/5 | 71.85 | +0.00 | – | – | 4 (0) | 24 | 11.93 |
| Pilot | quiet3 | 74.92 | +3.08 | – | – | 5 (1) | 26 | 11.90 |
| Pilot | both3 | 74.92 | +3.08 | – | – | 5 (1) | 26 | 11.90 |
| Pilot | quiet5 | 79.03 | +7.17 | – | – | 5 (1) | 23 | 11.75 |
| Held | champion | 113.20 | +0.00 | – | – | 3 (0) | 4 | 11.50 |
| Held | king 3 | 113.20 | +0.00 | – | – | 3 (0) | 4 | 11.50 |

Floor 5 requires lower mean offer loss at both budgets at floor 3.
Qualification also requires no increase in unsound choices at either budget,
no drop in pilot solves, no new severe loss and ≤0.25 ply mean cost per set.
Unlisted moves use Stockfish 19 with fresh searches at 2M nodes for offers
and 1.3M for pilot. Each comparison uses equal node limits.

## Reproduce from the repository root

```sh
cargo build --manifest-path engine/Cargo.toml --release --features search-trace --example search_trace --target-dir state/a26c/retry
PYTHONPATH=ops/src ops/.venv/bin/python regression/a2/coverage/tt_retry.py
```

Use tools/stockfish-linux-x86-64-universal. Raw runs are cached in state/a26c/retry.
[Results](results.json) include paired rows and local writer bounds.
