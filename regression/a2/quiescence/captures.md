# A2.6A.5 — Capture horizons

**Keep the champion.** No selective rule solved the knight-versus-bishop
choice or cut finite endpoint error by the proposed 10%. The unconditional
extra ply improved isolated scores but introduced eight confirmed losses
over 150 cp. Use it only as a diagnostic control in A2.6A.6.

## Results

| Rule | Extended probes / 354 | Endpoint MAE | After-defense MAE | Unsound offers at 50K / 250K / 1M / 5M | Confirmed losses >150 cp |
|---|---:|---:|---:|---|---:|
| Q0 | 0 | 189.2 | 304.4 | 4 / 1 / 2 / 1 | — |
| Full | 354 | 153.8 | 300.8 | 4 / 2 / 0 / 1 | 8 |
| Captures | 94 | 183.3 | 303.3 | 4 / 2 / 1 / 2 | 6 |
| Cover | 2 | 189.2 | 304.4 | 4 / 1 / 2 / 1 | 0 |
| Exchange | 59 | 188.4 | 303.8 | 3 / 3 / 2 / 1 | 7 |
| Uncover | 3 | 189.2 | 304.4 | 4 / 2 / 1 / 1 | 2 |

MAE is mean absolute error in centipawns against the same 20 finite
champion quiescence endpoints and 39 after-defense positions. Of the
708 cp total absolute error reduction with Full, 589 cp (83%) came
from the 13 endpoints reached without a capture. Three quiet predecessors
account for 649 cp of improvement before offsets elsewhere, Bd8 in
z0kqhmCq, Ra3 in v34wenPI and Bd4 in kP416wEA. This small selected
sample cannot establish a general advantage for extending quiet moves.

There are 24 pre-offer decisions at each budget. Every variant still
plays Nxe5 in iapMXt4j at 5M. Cover's mean change across the 96 unsound
decision comparisons was +2.5 cp at 2M, largely from y036vnTO at 250K.
The same game worsened at 1M. No unsound offer was recovered by Cover.

[Stockfish 19 verification](capture-references.json) covers 66 distinct
positions with changed moves. Score all alternatives independently at
2M and repeat them at 5M when their spread exceeds 150 cp. The last
column counts fixed-node comparisons where the variant move scored
over 150 cp below Q0 at 5M, including controls. Multiple budgets can
share a game. Full turned a near-draw into a −367 cp position in the
persistent case MjDoR8E4 at 50K. Captures and Exchange both dropped
571 cp on CA4Gb3lY at 50K. Uncover lost 190 cp on HB205nke at 250K.

| Rule | Depth-7 nodes | Median NPS change | Mean completed depth at 50K |
|---|---:|---:|---:|
| Q0 | 942,926 | — | 9.55 |
| Full | 4,769,489 | +12.8% | 7.05 |
| Captures | 2,049,821 | +27.0% | 8.54 |
| Cover | 949,506 | −0.7% | 9.55 |
| Exchange | 1,819,959 | +25.3% | 8.74 |
| Uncover | 999,798 | +0.7% | 9.49 |

[Serial measurements](capture-cost.json) rotate mode order after warm-up
over the 100 Experiment A positions. Throughput uses the paired 50K
runs. Full visits more nodes per second, yet requires 5.06 times the
nodes to reach depth seven with aspiration disabled. The depth column
uses equal node budgets. This screen does not measure equal-time depth
or Elo.

## Why the extra ply misses 23.Nxg7

In ngTq7rqG the bishop and knight can both capture the g7 pawn. The
knight move also clears the b2 bishop's diagonal. At the recorded 250K
champion visit, Black's +19 stand-pat score after Nxg7 ended the search
in a [−89, −88] window. Here are fresh, full-window scores for Black
after each capture. More negative is better for White.

| Search from the resulting position | Bxg7 | Nxg7 | White's preferred capture |
|---|---:|---:|---|
| Champion quiescence | −88 | +19 | Bishop |
| Extend after uncovering an attack | −88 | −39 | Bishop |
| Extend both captures by one ply | −101 | −39 | Bishop |
| Champion at depth two | +108 | −39 | Knight |
| Stockfish 19 forced from the parent, 5M | −6 | −428 | Knight |

A single additional ply changes the knight score by 58 cp. It also makes
the bishop capture look stronger. Neither correction overturns the choice.
With two ordinary plies after each move the bishop line changes sharply
after ...Qxd3 Qxd3. From the position before either capture, the champion
selects Bxg7 at depths one and two, Nxg7 at depths three through five and
Bd4 at depths six through eight. This is a local ranking reversal. It
does not establish a stable tactical solution. See the depth-by-depth
lines in [the summary](capture-summary.json) and the forced searches in
[the reference report](references.json).

## Design

Q4 changes only the first node of quiescence. At a qualifying entry,
disable stand pat and static exchange filtering, search all legal replies
with normal alpha-beta cutoffs and return to ordinary quiescence in every
child. Check and draw handling still apply. No repeated extensions inside
capture sequences. The offline feature tracks the incoming move separately
at each ply, including ProbCut probes, and clears capture context on a
null move. Standalone probes replay the complete history.

- **Full** adds one ply at every entry.
- **Captures** adds one ply after any capture.
- **Cover** requires a captured pawn beside its king. En passant uses the
  captured pawn's actual square.
- **Exchange** requires a captured non-pawn piece.
- **Uncover** requires a capture opening a new attack from a stationary
  friendly bishop, rook or queen onto the enemy king, an adjacent square,
  or an enemy rook or queen. This includes defending the capturing piece
  on a newly exposed square.

[Raw searches](captures.json) use the same 354 histories and 218 search
tasks as A2.6A.4. Python-chess independently verified all five triggers,
and the unrestricted full-window probe tried every legal move on every
board. Every selective result matched the applicable full or baseline
probe exactly. Q0 matched all archived searches. The 216 fixed-node tasks
use identical total nodes per comparison. The remaining two use depth one.

## Reproduction

On the development machine, use the [frozen A2.6A inputs](README.md)
and run from the repository root. The second script runs the timing
sample first, then verifies decisions with Stockfish and creates the
summary. Use an idle machine for the timing step. Results replace the
local capture reports. The earlier quiet-check reports remain intact.

```sh
(cd engine && cargo build --release --features search-trace --example boundary --target-dir ../state/a26/build)
ops/.venv/bin/python regression/a2/quiescence/captures.py
ops/.venv/bin/python regression/a2/quiescence/capture_report.py
ops/.venv/bin/pytest -q regression/a2
(cd engine && cargo test --release --features search-trace --lib --test capture_horizon --test quiet_checks --target-dir ../state/a26/build)
```
