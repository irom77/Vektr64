# A2.1 and A2.2 — Search after unsound sacrifices

Later work covers [quiescence](quiescence/README.md) and [simultaneous defensive corrections](coverage/README.md).

The champion reproduced its earlier decisions. **The only bad offer at 250K
is [ngTq7rqG](https://lichess.org/ngTq7rqG#33).** At 5M that changes to **iapMXt4j**. A defensive improvement in an artificial continuation
does not establish that the engine would have played the sacrifice.

Use the [per-game tables](cases.md) for moves and verified replies by budget,
[baseline.json](baseline.json) for provenance and replay checks and
[lines.jsonl](lines.jsonl) for full principal variations (PVs), depths, nodes,
move types and independent forced scores. The [plan](../../docs/superpowers/plans/2026-12-22-lichess-ranking.md#experiment-a2)
includes [A2.3 search traces](tracing.md), [A2.4 independent tests](interventions.md) and [A2.5 selective reductions](assessment.md). Search, weights, bot settings and promotion are unchanged.

## A2.1 — Frozen replay

- The 512-wide diagnostic build loaded the explicit champion VKNN
  `88dc106bff3e2904` (v1, QB 64). All UCI defaults matched the archived
  champion executable from `74813851dc81`. Its parameter source matched as well.
  The current diagnostic binary differs from the original Experiment A build,
  which predates the endpoint and precision work. See the hashes in the manifest.
- All 100 raw and full-window quiescence pairs, 406 searches and 44 original
  offer searches matched [Experiment A](../compensation/champion.json) exactly,
  including scores, complete reported PVs, depth and nodes. The four budgets
  were 50K, 250K, 1M and 5M with another 20M for the six persistent cases.
  The [group means](../compensation/README.md) reproduce, including +123 cp
  optimism after acceptance at 5M (+146 played, +107 constructed).
- All 150 moves matched the [50-case pilot](../README.md) at 250K, 1M and 5M
  (28, 31 and 37 solves using the original judgments). Those saved reports
  contain moves and judgments only. Six identical histories occur in both
  datasets, leaving 144 unique games. The 250K choices include 1/10 played
  and 0/14 constructed unsound offers and 13/20 sound offers.
- The 30 primary Stockfish references, 24 pre-offer scores and 24 forced-offer
  scores reproduce using the original last UCI message. It was a bound in
  9, 16 and 0 cases respectively. Taking the last exact score changes 8, 16
  and 0 scores. A2.1 preserves the frozen references. A2.2 uses exact scores
  and retains those final bounds separately.

## A2.2 — Defensive resources

| Budget | Unsound offer chosen | Verified better reply after acceptance | Verified better reply in persistent cases |
|---|---:|---:|---:|
| 50K | 4/24 | 10/24 | 4/6 |
| 250K | 1/24 | 13/24 | 5/6 |
| 1M | 2/24 | 7/24 | 4/6 |
| 5M | 1/24 | 7/24 | 5/6 |

At 5M **six of seven** verified improvements after acceptance are quiet moves
(Qb2, Qa4, Qe4, Qb6, Bb5 and h5). The seventh is Nxd5. None gives check.
These are targets for tracing quiet move ordering and reductions. The lines
cannot establish which moves were pruned or whether the search reached them.
Verification coverage varies with PV length and budget. Across all branches,
208 distinct champion comparisons yielded 73 preferred reference moves,
109 equivalents, 26 unresolved and no forced mates. This includes both sides
and multiple lines per position.

### Tracing priorities

1. **ngTq7rqG.** Black chooses 17...Bxh3 at 50K, 250K and 1M and switches
   to 17...Bd7 at 5M. Forced Stockfish comparisons favor Bd7 by 266 and
   300 cp at 2M and 5M. After 18.gxh3 Nxd5, Rfe1 beats the predicted Rae1
   by 317 cp in the 250K replay **started after acceptance**. The 250K
   original decision PV instead predicts Nf5. Rfe1 gains 44 then 60 cp
   against that move, so its status is unresolved. Trace these two histories
   separately before attributing the root error to rook choice. A fresh search
   after Nxd5 suggests Bf5, also unresolved against Nf5 (26 then 67 cp).
2. **iapMXt4j is the first A2.3 target at 5M.** At 250K Black avoids
   the offer but chooses 13...Nxe5 at 1M and 5M. Stockfish favors 13...h6
   by 213 then 219 cp. The original 5M line predicts 14.fxe5 Rxe5 15.h4.
   **15.Nf3** gains 118 then 96 cp. The 1M line already predicts Nf3 and
   still chooses the sacrifice. Starting after acceptance gives another
   comparison. After ...Rxe5 Nf3 Bf5, both 1M and 5M predict Qc1.
   **Qb2** improves White's score by 62 then 74 cp.
3. **13qKMwHi.** Quiescence moves from −447 to +29 after Qxg6+ Kh8.
   Both moves agree with fresh Stockfish searches. The endpoint scores
   −380 for White at 2M. The 50K line continues Qxc6 Qd7 Qc5, where Be7
   beats the predicted Rc7 by 416 then 436 cp. At 5M Vektr chooses Qg6
   instead of Qc5. The earlier refutation alone cannot explain the residual
   optimism at 5M. The original 50K decision line predicts Rf7 after Qxc6,
   where Qd7 gains 178 then 154 cp.
4. **MjDoR8E4** is a separate persistent regression. After Nd4, ...e5
   beats ...Rac8 by 351 then 375 cp. The champion changes to Rd2 at 20M,
   within 7 cp of Stockfish's Nd2 in the forced comparison.

### Where standalone quiescence stops

All six positive jumps among the 24 unsound cases are below. Endpoint scores
use the offering player's perspective and fresh 2M searches with full history.

| Game | Gain (cp) | Quiescence line | Endpoint (cp) | Reference continuation |
|---|---:|---|---:|---|
| 13qKMwHi | 476 | c2g6 g8h8 | −380 | g6c6 d8d7 |
| fbW1zFsD | 287 | f6g6 g8f8 | −491 | g6e6 a8a1 |
| 8jhJGXlm | 108 | c3d5 d8d5 | −638 | f3e4 e7f6 |
| nqKDO1sG | 97 | d4d5 | −265 | a8b8 h2h4 |
| iapMXt4j | 92 | e8e5 | −236 | g5f3 c8f5 |
| iEhVDcVx | 30 | a4b5 | −526 | a6b5 c1d2 |

The first two lines include checking captures and evasions. In fbW1zFsD the
alternative Qxe6+ gains only 7 cp. In 8jhJGXlm the stronger move is the
attacker's c3e4, gaining 64 cp over c3d5 on the deeper check. An endpoint
score disagreement can reflect evaluation, horizon or both.

## How to read the evidence

The 24 sacrifice histories branch at the original decision, immediately after
the offer, after Stockfish's best reply and after the played or constructed
acceptance. The best reply and acceptance coincide in 23 cases, so they share
one comparison. In zejpEsD3, Rh1 improves on accepting by 76 then 57 cp.
The six persistent positions use their original decision only.

- Each champion PV is compared with a fixed 2M Stockfish 19 PV. At the first
  differing ply both moves get independent 2M forced searches on the same
  history. Each comparison uses a fresh UCI game, one thread, 16 MiB hash and
  full move history. Static and full-window probes take FENs.
- After a player deviation, check the next opponent reply with a fresh search
  on the champion history. For the 5M lines and decisions choosing the offer,
  also check subsequent opponent turns through ply six of the PV. Stop at a
  verified improvement. For decisions avoiding the offer and searches starting
  immediately after the offer, check the first divergence only. Short PVs and
  matching prefixes do not rule out later resources.
- Use the pilot tolerance of 50 cp. Recheck negative gaps, gaps from 35 to
  65 cp, mates and final bounds that suggest a different category at 5M per
  move. Also recheck the 5M defensive improvements, lines choosing the
  sacrifice, the distinct acceptance and the 13qKMwHi shallow defense.
  Both budgets must support a preferred move when rechecked. Reversals
  beyond tolerance and category changes remain unresolved. Mates are
  classified separately. This is a screening rule, not a significance test.
- In the JSONL, scores use the original player's perspective. Gaps measure
  the choosing side's gain from the proposed move. Each probe key is the
  move prefix from the original decision followed by the suggested move and
  the champion alternative. `divergence` is zero-based within the branch.
  `root` reports the comparison at the original move. A different choice
  at a higher budget is observable. Establishing whether a specific defense
  caused that change requires A2.3 tracing and A2.4 intervention.

## Reproduce locally

From the repository root, supply the champion file at `state/pilot/champ.vknn`
and the pinned Stockfish 19 executable in `tools/` as in the [pilot](../README.md).
The script checks the hashes and UCI defaults before replay. Its development
build must accept the 512-wide network. Run on the development machine only.

```sh
(cd engine && cargo build --release --bin vektr)
uv run --project ops python regression/a2/investigate.py --jobs 4
uv run --project ops pytest -q regression/a2 ops/tests/test_compensation.py ops/tests/test_regression.py
```

The first command builds the engine. The second regenerates the reports and
caches branch searches by binary, network, history, budget and forced move
in `state/a2/`. Use an empty cache for a fully independent rerun. The test
command audits saved evidence without launching engines.
