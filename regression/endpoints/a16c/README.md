# A1.6C.1–3 · Local output precision sweep

See the [engine benchmarks](benchmark.md) and the subsequent [QB 64 QAT experiment](qat.md).
The default remains QB 64.

**Sweep recommendation.** Benchmark QB 512 first and QB 1024 alongside it. At fixed QA 255, QB 512
is the lowest tested output scale that halves pooled mean absolute quantization
error, limits drift to 0.25 cp per matched pair, preserves both targeted MAE
improvements and keeps sound sacrifice MAE at or below C0 on all seven networks.
QB 1024 preserves about 97% of the float improvement on both seeds.
[Full results](results.json) include the checkpoint hashes and category metrics.

## Baseline and sweep

The CPU simulation covers 245,000 scores on the same 5,000 validation boards
across seven [A1.6B checkpoints](../a16b/confirm.md) and seven configurations.
The separate full float reference uses the archived weights evaluated in float64.
All 35,000 C0 scores matched the Rust engine exactly and reproduced the saved
export metrics. The simulator checks both input hashes, the original exports,
and agreement with the previous float MAE within 0.001 cp. Test labels stay sealed.

| Level | QB | Mean absolute error | P95 | P99 | Max | Mean reduction |
|---|---:|---:|---:|---:|---:|---:|
| C0 | 64 | 5.771 | 14.48 | 19.89 | 42.01 | — |
| C1 | 128 | 3.956 | 9.89 | 13.80 | 27.44 | 31.4% |
| C2 | 256 | 3.399 | 8.60 | 11.80 | 22.83 | 41.1% |
| C3 | 512 | 2.845 | 7.28 | 10.28 | 20.23 | 50.7% |
| C4 | 1024 | 2.802 | 7.17 | 10.21 | 19.70 | 51.4% |
| C5 | 2048 | 2.781 | 7.14 | 10.16 | 20.70 | 51.8% |
| C6 | Float | 2.734 | 7.05 | 10.01 | 19.60 | 52.6% |

Errors here measure distance in cp from each network's own float score.
The 50% criterion uses all 35,000 network/board pairs weighted equally.
No level halves the error separately on every network. C3 reduces it by
44.4% to 54.3% across networks, including 47.7% for B9-control and 44.4%
for B9-targeted. C6 retains quantized features and uses float output weights
and bias without integer division. Its remaining error indicates how much
feature rounding contributes.

## Matched comparisons

Each pair uses targeted minus control. Seed 1 compares B8 with B3, seed 3
compares B9-targeted with B9-control. MAE is against the uniform 250k-node
reference. Bias drift subtracts the corresponding float pair's signed change
on 1,500 suspicious positions. A negative MAE change favors targeting.

| Level | Seed 1 MAE change | Seed 3 MAE change | Seed 1 bias drift | Seed 3 bias drift |
|---|---:|---:|---:|---:|
| Full float | −0.288 | −0.294 | — | — |
| C0 | −0.177 | −0.256 | +0.180 | +1.210 |
| C1 | −0.169 | −0.238 | +0.436 | +0.058 |
| C2 | −0.215 | −0.229 | +0.261 | −0.050 |
| C3 | −0.259 | −0.239 | −0.090 | −0.103 |
| C4 | −0.280 | −0.286 | −0.142 | −0.204 |
| C5 | −0.236 | −0.245 | +0.238 | +0.037 |
| C6 | −0.240 | −0.260 | +0.125 | −0.015 |

Absolute suspicious bias remains about +24 cp at C3. Improved agreement
with float alone does not resolve sacrifice optimism or establish Elo gains.
The paired 95% intervals in the JSON use 1.96 standard errors over boards,
excluding training-seed uncertainty and multiple comparisons.

### Severity and accuracy at C3

| Checkpoint | C0 MAE | C3 MAE | C3 above +150 | C3 below −150 | Change in total severe errors vs C0 |
|---|---:|---:|---:|---:|---:|
| Champion | 116.048 | 115.840 | 700 | 517 | −9 |
| B3 | 115.945 | 115.897 | 700 | 514 | 0 |
| B6 | 116.086 | 115.846 | 696 | 514 | −11 |
| B7 | 115.984 | 115.957 | 700 | 516 | +3 |
| B8 | 115.768 | 115.638 | 699 | 511 | 0 |
| B9-control | 116.079 | 115.853 | 706 | 519 | −8 |
| B9-targeted | 115.823 | 115.614 | 699 | 516 | −14 |

Severe optimism rose by up to four boards per network. The plan specified
no numerical threshold for meaningful tail changes, so review counts directly.
The JSON gives both tails, bias and MAE by group. Positive error favors the
player entering quiescence, accounting for the number of moves to the endpoint.

### Rounding sensitivity

The simulator measures the paired difference in output rounding error for all
1,024 weights using each network's signed mean squared activations before
integer division. It records the five largest absolute contributors plus
indices 447 and 862. In seed 3, index 447 contributed +1.083 cp at C0
and −0.020 cp at C3. Index 862 moved from +0.163 to −0.003 cp. The number
of differing rounded weights rose from 7 to 59 but their combined rounding
contribution across the entire layer fell from +1.258 to −0.099 cp.

C0–C5 round ties to even and apply both Rust divisions toward zero using
64-bit integer arithmetic. The original sweep ran only C0 in Rust.
[Follow-up engine benchmarks](benchmark.md) cover C0, C3 and C4, including
arithmetic safety and scalar/SIMD parity. Playing strength remains untested. No training,
model export, remote rental or deployment is part of this sweep.

## Reproduce locally

From the repository root with the saved checkpoint folders, release engine
and converted validation arrays present, run the following.

```sh
mkdir -p state/a16c
OMP_NUM_THREADS=3 OPENBLAS_NUM_THREADS=1 uv run --project trainer python regression/endpoints/a16c/sweep.py --scores state/a16c/scores.npz > state/a16c/results.json
uv run --project trainer pytest -q regression/endpoints/a16c/test_sweep.py
```

The optional NPZ contains one matrix per network in validation file order.
Rows follow the JSON score_order field, starting with full float and then
C0 through C6. Scores are in endpoint side-to-move cp. The JSON records
entry-player errors. The script reads only local files and runs the engine
as a subprocess.
