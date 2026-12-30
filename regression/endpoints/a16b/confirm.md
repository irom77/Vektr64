# A1.6B.8 confirmation

## December 22, 2026 results

**Retain the champion.** The B3 schedule remained stable across seeds.
Targeted training improved overall validation accuracy slightly in both
pairs. It did not reliably reduce optimism on suspicious sacrifices, the
original objective. These static evaluations cannot establish an Elo gain.
The frozen test set remains sealed.

| Export | MAE (cp) | Suspicious bias (cp) | Sound MAE (cp) | Above +150 | Below −150 |
|---|---:|---:|---:|---:|---:|
| Champion | 116.048 | +23.41 | 94.81 | 703 | 523 |
| B3 | 115.945 | +23.13 | 94.95 | 696 | 518 |
| B6 | 116.086 | +23.64 | 95.07 | 699 | 522 |
| B7 | 115.984 | +23.29 | 94.99 | 697 | 516 |
| B8 | 115.768 | +23.10 | 94.71 | 695 | 515 |
| B9-control | 116.079 | +23.60 | 94.94 | 706 | 527 |
| B9-targeted | 115.823 | +24.82 | 94.27 | 703 | 526 |

| Targeted minus matched control | MAE change (95% interval, cp) | Suspicious bias change (cp) | Sound MAE change (cp) |
|---|---:|---:|---:|
| Seed 1 | −0.177 (−0.262 to −0.092) | −0.025 | −0.240 |
| Seed 3 | −0.256 (−0.371 to −0.141) | +1.221 | −0.675 |
| Seed average | −0.217 (−0.291 to −0.142) | +0.598 | −0.457 |

Both pairs had four fewer severe errors total after targeting. The paired
intervals for each tail include zero. On the 1,500 suspicious boards, the
seed 3 bias change was only +0.011 cp in float and +1.221 cp in the engine.
Check how quantization changes those scores before increasing the endpoint
share. Restoring Adam in B7 changed exported MAE by +0.039 cp versus B3
(95% interval −0.050 to +0.127). Fresh Adam remains a reasonable default.

All five runs passed every quantitative limit at all 55 observations.
Final float checkpoint changes relative to B0 follow.

| Run | Self-play loss | Other Lichess loss | MAE (cp) | Spread change |
|---|---:|---:|---:|---:|
| B6 | −0.018% | +0.136% | 116.078 | +0.163% |
| B7 | −0.003% | +0.164% | 116.094 | +0.213% |
| B8 | −0.001% | +0.116% | 115.802 | −0.032% |
| B9-control | +0.026% | +0.063% | 116.161 | +0.053% |
| B9-targeted | +0.030% | +0.057% | 115.867 | −0.161% |

The [audit report](confirm.json) includes the rental receipt, archive hashes,
trajectories and paired intervals. All five archives verified, including
1,280 Rust export checks. B7 finished at Adam step 921,551. The other four
finished at 2,500. The Secure Cloud RTX A5000 cost $0.27/hour. Restoration
took 27.1 seconds, preparation 71.6 seconds and training with uploads 129.0
seconds. Total rental through termination took 829.6 seconds including image
startup. The ledger estimated $0.07 and reached $8.89 for December. RunPod
listed zero pods after termination.

## Design

All five runs use the [B3 schedule](screen.md) from 0.00003 toward 0.00001.
Each starts from the archived float champion and consumes ten million samples
in 2,500 updates. The [frozen split](README.md) and holdouts are unchanged.

| Arm | Seed | Adam | Base rows sampled | Endpoints sampled | Comparison |
|---|---:|---|---:|---:|---|
| B6 | 2 | Fresh | 10,000,000 | 0 | Repeat B3 |
| B7 | 1 | Restored | 10,000,000 | 0 | Optimizer history vs B3 |
| B8 | 1 | Fresh | 9,900,000 | 100,000 | Targeting vs B3 |
| B9-control | 3 | Fresh | 10,000,000 | 0 | Repeat B3 |
| B9-targeted | 3 | Fresh | 9,900,000 | 100,000 | Targeting vs B9-control |

The targeted arms replace 40 of 4,000 samples per update. Each consumes the
full endpoint pool once. The matched arms share a shuffled base stream, with
different batch boundaries. B3 comes from the earlier screen. The seed 3
pair runs together on the same pod. B7 retains the champion's Adam moments
and step count while restarting the schedule.

The audit checks checkpoint fingerprints, optimizer steps, starting and
final holdout losses, sample counts, export bytes and Rust check scores.
It uses the original [screen limits](screen.md) at every observation.
Paired changes use candidate minus control on the same 5,000 validation
boards. The average across seeds first averages differences for each board.
Approximate 95% intervals use 1.96 standard errors across boards. These
intervals omit seed variation and multiple-comparison adjustment. Positive
signed error means optimism from the perspective of the player entering
quiescence. The two severe tails count errors above +150 and below −150 cp.

## Reproduction

The preview runs offline. Fetch checks the five private ZIPs against the
local rental receipt. The audit also needs the original B3 folder, the
prepared base holdouts, converted arrays, archived champion and release engine.

```sh
uv run --project ops python -m vektr_ops.a16b_probe preview --confirm B3
uv run --project ops python regression/endpoints/a16b/fetch.py confirm-20261222-1
OMP_NUM_THREADS=4 uv run --project trainer python regression/endpoints/a16b/screen.py state/a16b/confirm-20261222-1 --screen state/a16b/screen-20261222-1
```

A fresh paid launch requires separate owner approval, a new batch ID and
the same [rental safeguards](benchmark.md). The packaged launcher accepts
`launch --confirm B3 --batch-id <fresh-id> --approve-usd 1`. It has no
promotion or deployment step.
