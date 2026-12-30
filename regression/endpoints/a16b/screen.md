# A1.6B.7 — learning-rate screen

## Results on December 22, 2026

**Select B3 for confirmation.** B2, B3 and B4 met all four quantitative limits
at all ten post-start observations. B3 had the lowest final float and exported
endpoint MAE of those three, and the fewest severe optimistic and pessimistic
errors after export. B4 had slightly better self-play and independent Lichess
losses. This is a close choice for a training control. There is no evidence yet
to replace the champion.

| Run | Start rate | Self-play loss change | Other Lichess loss change | Endpoint MAE (cp) | Spread change | Suspicious bias (cp) | Decision |
|---|---:|---:|---:|---:|---:|---:|---|
| Champion | — | — | — | 116.069 | — | +24.56 | Reference |
| B1 | 0.001 | +1.495% | +1.544% | 116.888 | +0.66% | +23.24 | Fail |
| B2 | 0.0001 | +0.075% | +0.245% | 116.107 | +0.26% | +24.11 | Pass |
| B3 | 0.00003 | −0.020% | +0.148% | 116.090 | +0.19% | +24.19 | Pass |
| B4 | 0.00001 | −0.039% | +0.125% | 116.099 | +0.16% | +24.21 | Pass |
| B5, subset | 0.00003 | +22.486% | −6.313% | 116.211 | −16.41% | +61.72 | Fail |

The table uses final float checkpoints relative to the CPU champion baseline.
B1 exceeded the independent Lichess limit of +1% at every observation. Its
self-play loss and endpoint MAE initially breached their limits too. B5
exceeded the self-play and spread limits by step 250 and never recovered.
Its nearly unchanged endpoint MAE hides an increase from 703 to 816 severe
optimistic errors and a drop from 516 to 414 severe pessimistic errors. The
B3–B5 comparison shows that lowering the learning rate alone does not prevent
the loss of self-play accuracy. It cannot distinguish self-play removal from
reducing Lichess diversity or repeating the smaller pool.

| Export | MAE (cp) | Change vs champion (95% interval, cp) | Above +150 | Below −150 | Sound MAE (cp) |
|---|---:|---:|---:|---:|---:|
| Champion | 116.048 | — | 703 | 523 | 94.81 |
| B1 | 116.916 | +0.868 (+0.195 to +1.541) | 707 | 528 | 96.95 |
| B2 | 116.052 | +0.004 (−0.252 to +0.260) | 701 | 523 | 95.12 |
| B3 | 115.945 | −0.102 (−0.270 to +0.066) | 696 | 518 | 94.95 |
| B4 | 116.050 | +0.002 (−0.133 to +0.138) | 702 | 519 | 94.95 |
| B5 | 116.883 | +0.836 (−0.433 to +2.104) | 826 | 425 | 89.66 |

One Secure Cloud RTX A5000 at $0.27/hour ran the five arms. Restoration took
15.0 seconds, split preparation 79.2 seconds and the training stage including
uploads 91.8 seconds. Total elapsed rental time through termination was
367 seconds including startup and monitoring. The project ledger recorded
an estimated $0.03, bringing December spending to $8.82. RunPod listed zero
pods after termination. All 55 observations and all 1,280 export check
positions were verified. No confirmation arms, promotion or live play changes
were included.

## Method

The [experiment matrix](batches.json) fixes the four full-data starting rates
and repeats B3 on the original three Lichess shards for B5. B5 is a diagnostic
control and cannot win the full-data screen. Each run independently restores
the same 512-wide float champion, starts fresh Adam at seed 1 and uses cosine
decay toward 0.00001. B4 uses that rate throughout. Each run consumes ten
million base samples over 2,500 updates. No endpoint positions are sampled
for training. B1–B4 share an identical shuffled stream. B5 cycles through
2,969,946 eligible rows, so its comparison with B3 changes diversity and
repetition as well as the proportion of self-play.

Use the [original holdout and exclusions](README.md) for all arms and score
the same 5,000 frozen validation endpoints. Inspect float loss, MAE, spread,
suspicious optimism, sound sacrifice MAE and severe pessimism at step zero
and every 250 updates. Apply the proposed quantitative limits to the final
checkpoint relative to B0, and report earlier excursions separately. The
screen compares fixed training budgets. It does not select a different step
after inspecting the trajectories.

The independent audit checks the archive hashes, checkpoint fingerprints,
network exports, all four final holdout losses on CPU, starting losses,
and 256 Rust check positions per export. Score the integer networks on
exactly the same endpoint boards with the engine. Positive bias means
optimism for the player entering quiescence. Intervals on paired changes in
absolute error use the mean difference ±1.96 standard errors across rows.
They omit training-seed variation and multiple-comparison corrections.
This screen measures static evaluation. It establishes no change in Elo.

## Reproduction

From the project root, the following commands preview the package offline,
fetch and check the existing private ZIPs against the local rental receipt,
then recompute the [results](screen.json). The audit requires the prepared
files, A1.5 arrays, archived champion and a release engine with the endpoints
command. The receipt is in the local batch folder.

```sh
uv run --project ops python -m vektr_ops.a16b_probe preview --screen
uv run --project ops python regression/endpoints/a16b/fetch.py screen-20261222-1
OMP_NUM_THREADS=4 uv run --project trainer python regression/endpoints/a16b/screen.py state/a16b/screen-20261222-1
```

A new paid screen requires separate authorization. The packaged launcher
uses the [benchmark safeguards](benchmark.md) with the explicit `--screen`
flag, a fresh batch ID and the $1 ledger reservation. The worker runs only
the five screening configurations, uploads one ZIP per completed arm under
the private experiment prefix and returns their hashes. No public Git push,
promotion or gate is part of this path.
