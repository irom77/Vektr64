# A2.5 — Should selective late-move reductions advance?

**Retain the champion. Do not advance this rule to A2.6.** Restoring depth
for a known defense worked in two games at 50K nodes. The engine had to
identify useful moves during search in this test. It recovered one of the
two decisions at 50K, introduced new severe losses at 250K and 5M, and
usually searched less deeply in the same time.

See the [case tables and uncertainty estimates](measurements.md), including
[all six persistent failures](measurements.md#persistent-failures-and-changed-decisions)
and [the isolated interventions](measurements.md#what-the-isolated-replays-established).

## One diagnostic rule

The two [A2.4 recoveries](interventions.md) shared a full-window node where
the static evaluation exceeded the best score found so far. We tested one
hypothesis derived from those observations. At a non-root node entered with
a window wider than one centipawn, if static evaluation exceeds the current
alpha, search an otherwise reduced quiet move at its requested depth.
Keep the normal scout window, re-search logic and transposition table (TT).
No game ID, reference move, material threshold or depth threshold selects a
move. There was no parameter sweep. The rule is confined to the optional
search-trace build and the offline example.

This tests a possible way to identify useful replies. It also applies to
attackers, and it changes earlier iterations. Even when it picks the same
move as an isolated intervention, that alone cannot establish why.

## Pre-offer decisions

Lower Stockfish loss is better. The table shows the 24 unsound fixtures.
The interval is for the paired change in mean loss, selective minus champion.

| Budget | Offers chosen | Mean loss, cp | 95% interval for change | Losses above 150 cp |
|---|---:|---:|---:|---:|
| 50K | 4 → 3 | 46.3 → 40.6 | −24.0 to +6.9 | 5 → 4 |
| 250K | 1 → 2 | 39.0 → 46.3 | −1.7 to +22.2 | 2 → 3 |
| 1M | 2 → 2 | 33.3 → 27.3 | −29.1 to +10.8 | 3 → 2 |
| 5M | 1 → 2 | 16.3 → 30.5 | −1.3 to +40.4 | 1 → 3 |

All actual unsound offers came from the ten played cases. Both engines
avoided the 14 constructed offers at every budget. At 50K the rule found
Ne4 in KRXskvuP but retained Bxg6 in 13qKMwHi. At 250K it added ...Nxe5
in iapMXt4j. At 5M it still chose ...Nxe5 and added ...Bxh3 in ngTq7rqG.

[Deeper forced checks](confirmation.json) confirmed every crossing of the
150 cp threshold on the original 44 offer decisions. Each comparison holds
the reference move fixed and searches all moves at 5M Stockfish nodes.

| Game | Engine budget | Champion → selective loss at 5M reference |
|---|---:|---:|
| KRXskvuP | 50K | 226 → 50 |
| iapMXt4j | 250K | 54 → 219 |
| wm6UUcJJ, sound | 250K | 0 → 520 |
| G6qAuILe | 1M | 243 → 0 |
| G6qAuILe | 5M | 114 → 195 |
| ngTq7rqG | 5M | 0 → 300 |
| CA4Gb3lY, sound | 5M | 176 → 0 |

G6qAuILe illustrates why the choice of move matters even if the engine
declines the sacrifice. The 1M improvement reversed at 5M. On the 20
sound fixtures the rule chose 9 offers instead of 13 at 250K. Mean
loss rose from 4.8 to 36.0 cp, mostly due to wm6UUcJJ. At 5M mean loss
fell from 10.2 to 4.2 cp.

## Additional decisions

The small number of bad choices motivated two separate exploratory samples
at 250K and 1M. Neither is reserved for future validation.

- **48 played offers** came from Experiment A's archived shuffled game
  list. Take the first eligible case per unseen game where acceptance
  costs two or three conventional material points. Exclude pilot games
  and duplicate decision boards by pieces, turn, castling and en passant.
  One duplicate was replaced with the next eligible game. On 46 non-mate
  pairs, mean loss changed by −9.4 cp at 250K and +3.9 at 1M. No offer
  with a finite forced comparison lost over 150 cp. In 0aNEB2of both
  engines chose the reference move in a forced loss. In WJIYGXB4 both
  chose a move leading to mate against a finite alternative at both budgets.
  These two cases are excluded from cp aggregates.
- **11 additional constructed unsound offers** were available in the
  archived verified pool after exclusions. All lost over 150 cp in the
  independent forced comparison. Neither engine took any of them.
  Selective search introduced a different severe error in g3KDGGwq at 1M.

These extra cases provide limited evidence on positions where the champion
actually sacrifices incorrectly. A future investigation should collect more
such decisions before selecting another rule. Keep independent validation
games separate. The evidence does not rule out a different LMR mechanism.

## Evaluation, controls and cost

After acceptance the 5M unsound bias changed from +123.1 to +124.1 cp
and MAE from 127.0 to 133.0 cp. On quiet material deficits the count
more than 150 cp too pessimistic fell from four to three, but MAE rose
from 94.9 to 98.7. Among the 50 king-attack, quiet and equal-material
controls, one move newly exceeded 150 cp loss at 50K (MzyZNk1r).
At 5M the six persistent cases improved on average, driven by IlN7RdAL
and 0eWhFDmd. MjDoR8E4 still lost 331 cp. The paired interval for the
six-game change includes zero.

Across 200 serial, counterbalanced 100 ms pairs, median throughput changed
by +0.11%. Mean completed depth fell from 12.86 to 12.02, with 132
shallower runs. The share of nodes in quiescence rose from 46.43% to
47.55%. Throughput alone misses the cost of exploring more branches.
These timings compare the two diagnostic modes on this machine. They
cannot establish a production speed change or an Elo effect.

## Measurement and reproduction

All fixed-node searches use fresh state, the explicit champion VKNN, one
thread, 16 MiB and full histories. The 576 pairs cover 144 roots and four
budgets. The untreated runs reproduce the saved scores, PVs, nodes and
depths wherever available. For original pre-offer and persistent decisions
use Stockfish 19's last exact 2M reference PV move. Force that move and
each choice independently for 2M nodes. Loss is max(0, reference score
minus chosen score). Retain partial bounds separately. Post-acceptance
errors use Experiment A's frozen reference. Within each group and budget,
resample paired game differences 5,000 times with seed 25. The percentile
intervals are exploratory. No pooling across repeated budgets or corrections
for multiple comparisons are applied.

Use the [A2 inputs](README.md#reproduce-locally) and saved A2.3–A2.4 files.
Run these commands from the repository root on the development machine.
Run timing by itself while the machine is otherwise idle.

```sh
(cd engine && cargo build --release --features search-trace --example screen_lmr --target-dir ../state/a25/build)
uv run --project ops python regression/a2/screen.py --jobs 6
uv run --project ops python regression/a2/score_screen.py --jobs 5
uv run --project ops python regression/a2/check_controls.py
uv run --project ops python regression/a2/confirm_screen.py
uv run --project ops python regression/a2/time_screen.py
uv run --project ops python regression/a2/assess.py
uv run --project ops pytest -q regression/a2
(cd engine && cargo test --features search-trace --lib)
```

The two extra lists are frozen in [extra-offers.jsonl](extra-offers.jsonl)
and [stress.jsonl](stress.jsonl). Optional `score_screen.py --expand`
rebuilds them from the original local `state/comp` archive. Normal replay
uses the saved lists. Search caches are under `state/a25` and `state/a2`.
The raw reports include [fixed nodes](screen.json), [decisions](decisions.json),
[changed controls](controls.json) and [timing](timing.json). Run
`assess.py` alone to render the tables without running engines.
