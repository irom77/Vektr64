# A2.6B.5 — Can move ordering expose missed defenses?

**Keep the champion's ordering.** None of 19 offline rankings increased
the number of verified defenses in the first three moves while preserving
killer moves. Allowing quiet moves to pass killers helped three rankings
on the known misses. All three then lost top-three coverage on different
games. No ranking qualified for B.6.

## What generalizes

The strongest repeatable observation is about the existing order. In
**32 of 39 distinct positions**, the engine's eventual reply was already
the transposition-table (TT) move and therefore first. In 22 of those
32 cases, the stronger reply got a reduced search without a retry. In
the other ten it received its nominal depth. This association cannot
establish that the table caused the error. The sample was selected for
missed defenses.

Of the 39 stronger replies, two were TT moves, five were other captures
or promotions, eight were killers (quiet moves that recently caused a
cutoff at that ply), and 24 were ordinary quiet moves ranked by history.
The engine searched 14 of the 39 in its first three slots. All 25 later
moves were reduced without re-search. The champion starts considering
late-move reductions at rank four. Other conditions also apply.

Only **nine of the 25** could reach the first three by reordering ordinary
quiet moves alone. The others had higher-priority moves occupying those
slots or were outside the reorderable set. Allowing quiet killers to
move raised that ceiling to 20. Keeping the TT move first means no
reordering of the remaining moves can prevent an immediate cutoff by it.

## Signals and tradeoffs

The first pass moved flagged quiet moves to the front of the existing
history slots, preserving their relative order. A hit means the signal
flagged the designated defense. Other flagged moves may also be playable.
Of 1,219 eligible moves on the known misses, 24 were designated targets.

| Signal | Hits / flagged moves | Targets earlier / later | Confirmed targets earlier / later |
|---|---:|---:|---:|
| Attack a more valuable or undefended non-pawn | 9 / 109 | 7 / 10 | 4 / 14 |
| Attack a rook or queen | 7 / 168 | 6 / 10 | 2 / 17 |
| Tactical move with a large TT / static gap | 5 / 74 | 4 / 1 | 0 / 3 |
| Counterattack with an exposed king | 2 / 31 | 2 / 2 | 1 / 1 |
| Combined case-study pattern | 7 / 207 | 6 / 10 | 2 / 17 |

A large TT gap improved the mean rank by 0.72 slots on the known misses,
but flagged zero designated replies among 242 flagged moves on the
confirmed comparison. Counterattacking an attacker near an exposed king
was selective. It activated in nine of 39 misses, four of 40 sound
cases and zero of 35 ordinary controls. It covered only two known
misses and one confirmed target. That is too little evidence to promote it.

The case-study combination fired on 36/39 known misses, 30/40 sound
cases and 17/35 ordinary controls. It advanced one sound target and
delayed eleven. On ordinary controls it advanced one and delayed eight.
A change in rank is not a measured change in playing strength.

When quiet killers could move, the only improvements on the known misses
were as follows. All three had worse results on the confirmed comparison.

| Ranking | Known misses, top three / 39 | Confirmed, top three / 124 |
|---|---:|---:|
| Champion | 14 | 99 |
| Escape an attacked square | 15 | 95 |
| Tactical move with a large TT / static gap | 15 | 98 |
| Attack a more valuable or undefended non-pawn | 16 | 96 |

[First-pass metrics](metrics.json) and [killer sensitivity](killers.json)
include precision, recall among eligible targets, activation per move
and per position, displacement, rank changes and top-three transitions.
The groups overlap and should not be summed.

## iapMXt4j

The combination flags a mate available after a hypothetical pass, a new
attack on a heavy piece, or an equal-value attack when ahead by at
least two pawns. These signals explain the appeal of a change on one
game. They do not predict enough useful replies in other games.

| Defense | Original rank | Combined rank | Rank by static gain alone |
|---|---:|---:|---:|
| 21.c4 | 21 | 8 | 18 |
| 20.Bg5 | 8 | 3 | 14 |
| 18.Nd4 | 5 | 2 | 12 |

The mate signal alone moves 21.c4 to fourth, the first rank eligible for
reduction. Even perfect selection within history slots cannot move it
above the TT move, capture and killer in this visit.

**17.Nxe5 needs separate treatment.** The last one-node visit recorded
in B.3 was a singular-extension verification with 17.h5 excluded. The
ordinary depth-11 parent ranked Nxe5 second, extended h5 and cut off
after h5 alone. Earlier ordinary visits did try Nxe5. Improving quiet
history order cannot move this capture ahead of the TT move. For three
other paths the final parent stopped at the TT before generating moves,
and one path never reached its parent. The [snapshot file](snapshots.jsonl)
preserves the ordinary visits separately from the last scored probes.

## Evidence and limits

- Replay all 78 previously verified preferred-reply visits, using the
  highest available node budget per full history for the primary 39
  positions from 24 games. Keep the repeated visits as a sensitivity
  check. These are preferred over a specific alternative, without an
  assumption of uniqueness.
- For each of the 197 frozen roots, take the reply position after the
  champion's 250K first move. Add 15 balanced and 20 quiet material
  controls from Experiment A. These tests measure actual replies, so
  a pre-offer root may follow a move that declined the sacrifice.
  The 40 sound rows consist of two roots per game.
- [Stockfish 19 MultiPV](labels.json) used 250K nodes and up to three
  lines at the last common exact depth. [Fresh 1M searches](confirmed.json)
  used one line, one thread and a 16 MiB table. Excluding the 24 discovery
  games leaves 155 roots from 129 games. Both searches agreed on 124
  replies from 107 games, including only 26 ordinary history targets.
  The 63 agreements with more than a 50 cp lead over the runner-up had
  only four such targets. This is an exploratory screen with limited
  evidence for rare defenses. It is not independent strength validation.
- The offline trace copies the original picker before a cutoff can truncate
  the order. Check the entire legal inventory, observed prefix, champion
  result and original visit where recorded. Preserve the TT move, captures
  and promotions in both passes. The first pass also fixes killers.
  Ranking uses only [pre-search observations](features.json).
- Signals include checks, major-piece attacks, safe major-piece attacks,
  higher-value or undefended targets, equal-value contacts, exchanges
  while ahead, escape, blocking a slider, attacking a king-ring attacker,
  reducing ring pressure, counterattacks under pressure, mate after a
  pass, static gains of at least 50 cp and sorting by raw static gain.
  Tactical combines major attacks, counterattacks and blocks. Shield
  combines counterattacks, blocks and pressure relief. Two more filters
  require a tactical move with a material lead or a TT / static difference
  of at least 100 cp. The nineteenth is the case-study combination.
  TT values can be bounds. The geometric attacks include pinned pieces.
  Static gain uses the champion's evaluation after a move with the sign
  reversed. No reference score decides which moves get priority.
- These are offline rank comparisons. They cannot reproduce changing
  alpha, later cutoffs, search costs or history updates after a reorder.
  A useful next diagnostic is to examine the first TT reply's evidence
  and verification history across missed and correct replies before
  considering changes to singular extensions or cutoffs.

## Reproduction on the development machine

Use the original B.1–4 inputs. The trace-only example takes
`-- order` after the selected path. The ordinary engine has no new UCI
option. [Manifest](manifest.json) records inputs and output hashes.

```sh
(cd engine && cargo build --release --bin vektr)
(cd engine && cargo build --release --features search-trace --example search_trace --target-dir ../state/a26b/order-build)
for step in order_sample order_confirm order_trace order_features order_report; do
    uv run --project ops python "regression/a2/coverage/$step.py" || exit 1
done
uv run --project ops pytest -q regression/a2/coverage/test_order_screen.py
```
