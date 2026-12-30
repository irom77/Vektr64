# Experiment A1: targeted NNUE training on quiescence endpoints

**Decision on 2026-12-22 — retain the champion at QB 64 and pause further training.**
The 1% mix improved average validation accuracy relative to matched controls.
The sacrifice bias varied by seed and the targeted QAT networks lost ground in
offline games. [Experiment A2](2026-12-22-lichess-ranking.md#experiment-a2) has reproduced the
champion baseline and [checked defensive replies](../../../regression/a2/README.md).

## Objective

Improve the NNUE's evaluation of positions where quiescence search ends, in particular where
the champion overestimates attacking compensation (unsound sacrifices, checking captures) or
overlooks defensive resources. Teach accurate compensation evaluation in **both** directions;
do not teach sacrifice aversion.

Keep the network architecture and search parameters unchanged, so the effect of the training
data is isolated. Do not modify quiescence search itself before this experiment.

Motivating measurements (champion): average optimism after unsound sacrifices +174 cp, after
quiescence +219 cp, +275 cp in six affected regression positions, largest single jump +476 cp.

## Pipeline

1. Run the champion's quiescence over archived engine-match positions; record the endpoint
   position, the continuation, and the score change.
2. Screen for candidates by category (below).
3. Label each candidate with Stockfish; re-verify unstable or disagreeing labels at higher
   node budgets (up to 5M nodes); reject candidates that stay unstable.
4. Assemble a balanced corpus, split by whole game into train / validation / test.
5. Convert for the trainer, mix into the existing training data at a controlled share, train.
6. Evaluate offline, then through the existing gate.

## Categories and targets

| Category | Pilot | Intermediate | Full-corpus share |
|---|---:|---:|---:|
| Suspicious sacrifices (large quiescence gain, side down material) | 300 | 3,000 | 30% |
| Checking captures | 200 | 2,500 | 25% |
| Sound sacrifices | 150 | 1,500 | 15% |
| Quiet defensive replies | 150 | 1,000 | 10% |
| Quiet material deficits (controls) | 100 | 1,000 | 10% |
| Ordinary endpoints (controls) | 100 | 1,000 | 10% |

The full corpus (100,000 training positions plus validation and test splits) is built from
about 215,800 archived games after reserving the 40 batches used by the pilot.

## Sampling rules

- One position per game; whole games assigned to a split before selection.
- Equal White and Black endpoint counts per category and phase. (The 10,000 build picked the
  first eligible ply, giving White to move in 82.3% of ordinary controls; A1.4 shuffles
  eligible plies within each game instead.)
- Each quiet material control must have a unique suspicious example in the same split with the
  same endpoint colour, phase, material deficit and Stockfish score band. The pair looks
  alike and has the same true score; only the quiescence jump differs. This makes the network
  judge compensation from the position, not from "deficit means bad" or "tactics means good".
- Do not select only positions the champion gets wrong; keep sound sacrifices and negative
  errors so the net does not learn a blanket bias against attacking positions.
- No overlap with the pilot games, the regression suite or the compensation fixtures
  (checked by game hash and by board).

## Labels

| Stage | Nodes | Purpose |
|---|---:|---|
| Initial | 25,000 | Screening |
| Standard | 250,000 | Primary training reference |
| Verification | 1 million | Unstable or suspicious labels |
| Deep verification | 5 million | Extreme disagreements and selected audits |

Escalate when the 25K and 250K scores differ by more than 100 cp, the score changes between
winning and losing, the champion and Stockfish disagree by more than 300 cp, or the position is
picked for a random audit. Exclude unresolved unstable scores, forced mates and invalid positions.

The label is Stockfish's score of the **endpoint itself**, converted to the endpoint's side to
move before it enters the trainer.

## Findings from the 1,000-position pilot

| Category | Mean error (cp) | Severe optimism (>150 cp) |
|---|---:|---:|
| Suspicious sacrifices | +33.7 | 22.0% |
| Checking captures | +32.1 | 20.3% |
| Sound sacrifices | −27.2 | 6.0% |
| Ordinary controls | +9.9 | 1.6% |

Checking captures had the largest mean absolute error in the pilot and large errors in both
directions.

## Milestones

| | Deliverable | Status |
|---|---|---|
| A1.1 | Source archive inventory | done |
| A1.2 | Resumable extraction pipeline | done |
| A1.3 | 10,000-position intermediate dataset | done |
| A1.4 | 100,000 training positions plus validation and test splits | done |
| A1.5 | Trainer conversion and controlled sampling | done |
| A1.6 | Matched control and 1% targeted-share training | done |
| A1.6B | [Champion restoration, training controls, drift monitoring and isolated launcher](../../../regression/endpoints/a16b/README.md) | .1–.8 complete, [B3 screen](../../../regression/endpoints/a16b/screen.md) and [confirmation](../../../regression/endpoints/a16b/confirm.md) |
| A1.6C | [Output precision sweep](../../../regression/endpoints/a16c/README.md) | .1–.3 and [.5 engine benchmarks](../../../regression/endpoints/a16c/benchmark.md) complete. [.6 QAT](../../../regression/endpoints/a16c/qat.md) complete, champion retained |
| A1.6C.4 | Higher feature precision | Deferred |
| A1.7 | Optional 5% and 10% shares | Deferred pending evidence for a larger share |
| A1.8 | Regression and strength testing | Exploratory regression and fixed-node matches complete for C.6. No candidate advanced to SPRT |

## What the training runs established

The [conversion checks](../../../regression/endpoints/corpus/trainer.md) cover
100,000 training positions and two separate 5,000-position splits. All comparisons
below use validation data. The test split remains sealed. Signed endpoint errors
use the perspective of the player entering quiescence and a common 250K-node
reference. The training target uses the deepest accepted endpoint label.

| Experiment | Evidence | Decision |
|---|---|---|
| [A1.6 local](../../../regression/endpoints/a16/README.md) | Mean absolute error (MAE) was 116.05 cp for the champion, 123.89 for the control and 122.76 with targeting. | Restore the original training pool before judging the mix. |
| [A1.6B confirmation](../../../regression/endpoints/a16b/confirm.md) | With the restored pool and B3 schedule, targeting reduced exported MAE by 0.217 cp on average. Suspicious bias changed by −0.025 and +1.221 cp across seeds. | Investigate output rounding. |
| [A1.6C precision](../../../regression/endpoints/a16c/benchmark.md) | QB 512 and 1024 roughly halved the distance from float scores. Median search throughput fell 4.10% and 2.86% respectively against QB 64. | Both missed the proposed 2% slowdown limit. Keep QB 64. |
| [A1.6C.6 quantization-aware training (QAT)](../../../regression/endpoints/a16c/qat.md) | Targeting reduced MAE by 0.263 cp versus QAT controls. Suspicious bias rose 1.193 cp on seed 1 and fell 0.353 cp on seed 3. | No reproducible reduction in optimism. |

Both targeted QAT networks passed the general validation limits. They solved
35/50 and 31/50 at 250K nodes against the champion's 28/50. At 5M they solved
one and two of six persistent misses. The conventional targeted networks solved
two and one respectively. On 200 shared openings with reversed colours per seed,
targeted QAT scored 187 wins, 386 draws and 227 losses against the champion.
That gives 47.5% and an estimated −17.4 Elo (approximate 95% interval −33.4
to −1.4) at 20K nodes per move. These games compare the two candidates with
the champion. They cannot isolate the Elo effect of QAT or predict Lichess rating.

## Handoff to A2

Freeze the champion network and search defaults. Use the original Experiment A
game histories to follow promising lines past the point where quiescence stops.
A1's 1,500 suspicious validation endpoints and A's 24 unsound offers have different
selection criteria and reference positions. Keep their results separate.
If a verified defensive line is searched to adequate depth and still misjudged,
save the exact leaf and score for a future evaluation study. Reconsider training
only with a specific error pattern and an independent way to measure improvement.

## Training design (A1.5–A1.7)

- Convert the labels to the trainer's score scale; check calibration against existing targets.
- Keep the 512-wide network, features, loss and VKNN export. Write targeted data as `.npz` shards
  with the game result set to `NO_RESULT`.
- Use a dedicated endpoint converter: the existing Lichess preparation drops positions whose best
  move is a capture. Sample the two sources by probability; appending would dilute the new data.
- Start control and candidate from the same checkpoint, with the same seed, schedule and number
  of updates. The checkpoint's dataset fingerprint check needs explicit support for this.
- Matched control: same budget and settings, no targeted data. Compare the candidate against
  this control, not only against the champion.
- Targeted share of 1% first; 5% and 10% only if the 1% result justifies them.
- The four C.6 runs shared one A40 rental costing an estimated $0.05. Future
  rentals require fresh approval and must fit the monthly budget.

## Original evaluation targets

These provisional targets came from the pilot. For any future finalist, freeze
the candidate before opening the held-out test split and use paired comparisons
against its matched control with confidence intervals.

| Metric | Pilot baseline | Provisional target |
|---|---:|---:|
| Checking-capture mean absolute error | 176 cp | ≤150 cp |
| Suspicious-sacrifice mean absolute error | 113 cp | ≤100 cp |
| Suspicious-sacrifice optimism | +45 cp | ≤25 cp |
| Severe checking-capture optimism | 20% | ≤15% |
| Severe suspicious-sacrifice optimism | 19% | ≤15% |
| Ordinary-position mean absolute error | 43 cp | ≤46 cp |

- Fewer severe optimistic errors, without a meaningful rise in severe pessimism.
- No material deterioration on sound sacrifices.
- No significant rise in general validation loss.
- Regression suite (champion baseline 28/50 at 250K nodes, 31/50 at 1M, 37/50 at 5M); track
  the six persistent mistakes individually. Encouraging: at least two fixed with no comparable
  new failures.

Playing strength: only candidates passing offline checks go to local fixed-time matches, then
the SPRT promotion gate. Better evaluation accuracy alone does not establish an Elo gain.

## Compute

Extraction and labeling run locally, off the play machine. The pilot labeled 1,000 positions in
about 551 s on 8 workers; the A1.4 build runs 16 workers and takes many hours, longer than the
pilot rate predicted because unstable labels need deep re-checks. Every Stockfish decision is
cached, so a build resumes after interruption.

## Risks

| Risk | Mitigation |
|---|---|
| Excessive sacrifice avoidance | Sound sacrifices and negative errors in the data |
| Overfitting to champion weaknesses | Independent games, matched controls |
| Noisy Stockfish labels | Adaptive deeper verification |
| Score-scale mismatch | Calibrate against existing training targets |
| Dataset contamination | Game-level and position-level exclusions |
| Insufficient game volume | Hybrid sourcing, controlled multi-position sampling |
| General strength regression | Matched control and SPRT |
| Underlying search limitation | Evaluate search changes separately if training plateaus |
