# A1.6 — matched control and 1% endpoint training

## Results

The 1% candidate recovered a small part of the control's decline on the
5,000 validation endpoints. Keep the champion. The candidate was worse
than the champion on mean absolute error in all six categories. Before
increasing the share, investigate why continued training on these bootstrap
shards worsens endpoint evaluation despite improving base validation loss.

| Measure | Champion | Control | 1% candidate |
|---|---:|---:|---:|
| Base loss | 0.0078714 | 0.0061966 | 0.0062020 |
| Endpoint loss | 0.0095153 | 0.0109128 | 0.0107353 |
| Mean absolute error (cp) | 116.05 | 123.89 | 122.76 |
| Mean signed error (cp) | +12.76 | +33.64 | +29.94 |
| Errors above +150 cp | 703 | 903 | 872 |
| Errors below −150 cp | 523 | 437 | 434 |

Endpoint loss fell 1.63% relative to control. Base loss rose 0.087%,
with a paired 95% interval for the absolute change of −0.00000046 to
+0.00001121. Severe optimism declined 0.62 percentage points overall
(95% interval −0.95 to −0.29). Severe pessimism changed by −0.06 points
(−0.33 to +0.21).

| Mean absolute error in cp | Rows | Champion | Control | 1% | Change vs control (95% interval) |
|---|---:|---:|---:|---:|---:|
| All | 5,000 | 116.05 | 123.89 | 122.76 | −1.14 (−1.50 to −0.77) |
| Suspicious sacrifices | 1,500 | 141.52 | 154.24 | 153.94 | −0.30 (−0.93 to +0.34) |
| Checking captures | 1,250 | 127.11 | 133.42 | 131.37 | −2.06 (−2.82 to −1.29) |
| Sound sacrifices | 750 | 94.81 | 97.22 | 96.82 | −0.41 (−1.33 to +0.52) |
| Quiet defense | 500 | 106.02 | 114.03 | 113.44 | −0.59 (−1.70 to +0.53) |
| Material deficits | 500 | 100.05 | 109.90 | 107.04 | −2.86 (−4.14 to −1.58) |
| Ordinary | 500 | 69.87 | 72.89 | 71.62 | −1.28 (−2.26 to −0.29) |

For suspicious sacrifices, optimism stayed high at +64.71 cp compared
with +66.56 for the control and +23.41 for the champion. Severe optimistic
errors fell from 405 to 401 versus control, while severe pessimistic errors
rose from 130 to 134. Checking captures showed a clearer gain against
control with 17 fewer severe optimistic errors. Quiet defense had six more.

## Reproduce locally

Run from the repository root after [A1.5 conversion](../corpus/trainer.md).
The scripts use the local bootstrap shards, pilot champion and converted arrays.
The [report](results.json) records input and output hashes, exact settings,
sample counts, losses and paired comparisons.

```sh
bash regression/endpoints/a16/train.sh
(cd engine && cargo build --release)
OMP_NUM_THREADS=4 uv run --project trainer python regression/endpoints/a16/compare.py > state/a16/results.json
OMP_NUM_THREADS=2 uv run --project trainer pytest trainer/tests regression/endpoints/a16/test_compare.py
```

Each run writes a checkpoint, run metadata, an exported VKNN and its check
file in `state/a16/control` or `state/a16/targeted`. Repeat the script to resume.
Use a fresh `OUT` directory and pass it to the comparison with `--out` for a
new pair. No service, deployment or automatic training settings change.

## Design

Both runs start by dequantizing the same champion, with fresh Adam state,
512 hidden units, seed 1 and the trainer's cosine schedule from 0.001 toward
0.00001. Each gets 2,500 updates of 4,000 positions. This budget gives every
training endpoint one exposure at 1%. The control takes 10 million base samples.
The candidate takes 9.9 million samples from the same shuffled base stream
and 100,000 endpoints, 40 per batch. Base draws cycle across epochs.

The available base is three local Lichess bootstrap shards. Both arms exclude
the same 65 matching boards from three million rows and hold out 29,999 rows
from the remainder. The base holdout measures this fine-tuning run. The original
champion may have seen some of these positions during earlier training.

## Measurement

* Recompute float checkpoint losses on the common base holdout and the 5,000
  validation endpoints using A1.5 targets. Lower mean squared loss is better.
* Check the Rust engine against all 256 trainer check positions per export.
  Score each frozen endpoint with the exported network's static evaluation.
  Reverse the sign for odd-length lines, then subtract the uniform Stockfish
  250k reference from the entry player's perspective. The champion must match
  every saved quiescence score. New search paths and playing strength are
  outside this comparison.
* Report targeted minus control differences on identical rows. Approximate
  95% intervals use the paired mean plus or minus 1.96 standard errors.
  They describe variation across positions for this one pair of networks.
  They omit training-seed variability and multiple-comparison adjustments.
  Category comparisons are exploratory. The final test labels stay sealed.
