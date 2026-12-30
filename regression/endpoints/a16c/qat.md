# A1.6C.6 · Quantization-aware training at QB 64

## Validation results on December 22, 2026

**Keep the champion.** QAT preserved the small average accuracy gain from
1% targeting. It failed to reduce optimism consistently. Both targeted
exports were more optimistic than the champion on suspicious sacrifices.
The [audit](qat.json) includes 44 observations, all within the general
validation limits. All 20,000 simulated final scores agreed with Rust and
each checkpoint reproduced its exported bytes. The four runs took 276.6
seconds including setup and shutdown. The ledger recorded $0.05.

| QB 64 export | Endpoint MAE (cp) | Suspicious bias (cp) | Sound MAE (cp) | Errors above +150 / below −150 |
|---|---:|---:|---:|---:|
| Champion | 116.048 | +23.41 | 94.81 | 703 / 523 |
| Q1 control | 116.164 | +24.04 | 94.93 | 704 / 507 |
| Q1 targeted | 115.935 | +25.23 | 94.48 | 711 / 510 |
| Q3 control | 116.105 | +23.92 | 95.31 | 716 / 512 |
| Q3 targeted | 115.807 | +23.57 | 94.71 | 706 / 504 |

| Targeted QAT minus comparison, averaged across seeds | MAE change, 95% interval (cp) | Suspicious bias change, 95% interval (cp) |
|---|---:|---:|
| Same-seed QAT control | −0.263 [−0.454, −0.073] | +0.420 [+0.060, +0.780] |
| Same-seed conventional targeted | +0.076 [−0.157, +0.308] | +0.436 [+0.0003, +0.872] |
| Champion | −0.177 [−0.406, +0.053] | +0.987 [+0.554, +1.420] |

The targeted-minus-control bias changed by +1.193 cp on seed 1 and
−0.353 cp on seed 3. Relative to each pair's float scores this is a drift
of +1.241 and −0.077 cp. Seed 1 exceeds the 0.25 cp precision-sweep
tolerance. The conventional runs had the larger drift on seed 3.
Float parameters can move to compensate for rounding during QAT, so
closeness to float alone is a poor objective. Against the conventional
targeted exports the actual engine bias increased by 2.125 cp on seed 1
and fell by 1.252 cp on seed 3. Two seeds leave considerable uncertainty
about training variability.

## Search regression

The [QAT runs and champion](play.json) and [conventional runs](conventional.json)
used the same release binary, one thread, 16 MiB hash, full histories and
[Stockfish scoring rules](../../README.md). The champion reproduced all 50
saved decisions at 250,000 nodes and all six at five million nodes.

| Network | Solves / 50 | Original severe solves / 15 | Losses over 200 cp | Mean loss (cp) | Persistent solves / 6 at 5M |
|---|---:|---:|---:|---:|---:|
| Champion | 28 | 7 | 7 | 80.12 | 0 |
| B3 conventional control | 33 | 6 | 6 | 74.42 | 2 |
| B8 conventional targeted | 32 | 7 | 5 | 78.58 | 2 |
| Q1 control | 33 | 8 | 5 | 68.24 | 1 |
| Q1 targeted | 35 | 8 | 5 | 62.58 | 1 |
| B9 conventional control | 34 | 7 | 5 | 61.80 | 1 |
| B9 conventional targeted | 33 | 7 | 6 | 70.88 | 1 |
| Q3 control | 31 | 9 | 5 | 72.08 | 1 |
| Q3 targeted | 31 | 7 | 7 | 81.62 | 2 |

At five million nodes both targeted QAT runs found a6a7 in 0eWhFDmd.
Seed 3 also found g5h6 in IlN7RdAL. Seed 1 changed WuJmED1e to h3g2,
increasing its loss from 66 to 262 cp. The two conventional targeted
networks together solved the same number of cases. The seed 1 shallow
gain merits caution given the seed 3 results and small sample.

## Offline playing strength

Fastchess played the same 200 openings twice per seed, switching colors.
Each side used the same engine with a different network, 20,000 nodes
per move, one thread and 16 MiB hash. Eight games ran concurrently.

| Targeted QAT vs champion | Wins | Draws | Losses | Score | Relative Elo, approximate 95% interval |
|---|---:|---:|---:|---:|---:|
| Seed 1 | 106 | 177 | 117 | 48.63% | −9.6 [−35.6, +16.4] |
| Seed 3 | 81 | 209 | 110 | 46.38% | −25.2 [−46.8, −3.8] |
| Both | 187 | 386 | 227 | 47.50% | −17.4 [−33.4, −1.4] |

The [pooled estimate](paired.json) uses the mean of four results per
opening and transforms the normal interval for the mean score to Elo.
This measures these two networks under a short fixed-node budget. It
cannot predict Lichess rating or isolate the strength effect of QAT alone.
The conventional controls were evaluated on the regression suite only.
Mean timed move durations from PGN comments were 18.43 vs 18.32 ms on
seed 1 and 15.36 vs 15.41 ms on seed 3. This is a rough speed check under
concurrent load. The engine still runs the identical QB 64 evaluation path.

## Design

The four QAT runs use the original float champion, fresh Adam, 2,500 steps
of 4,000 positions and cosine decay from 0.00003 to 0.00001. Each seed
uses 0% and 1% targeted data from the frozen split. The targeted arm
replaces 100,000 of 10 million samples. The comparison reuses the
[conventional runs](../a16b/confirm.md) B3 and B8 for seed 1 and
B9-control and B9-targeted for seed 3. Those ran on an A5000. QAT ran
on an A40 with the same Torch version. GPU arithmetic can vary across runs.

Each training forward pass rounds the feature table and bias at QA 255,
rounds output weights at QB 64 and the output bias at QA × QB, accumulates
clipped squares and truncates both divisions toward zero. The dot product
uses double precision to represent the integer sum exactly. Straight-through
gradients pass through rounding and truncation. Adam updates float parameters.
Training and monitoring use the deployed score. Float evaluation of the
saved parameters is diagnostic only. No engine changes are required.

The validation set contains 5,000 endpoints including 1,500 suspicious
positions. Signed bias uses the perspective of the player entering quiescence.
Positive values indicate optimism. The audit compares each observation to
the quantized champion and rechecks final losses locally. The original
thresholds allow increases of 2% in self-play loss, 1% in independent
Lichess loss and 1% in validation MAE, with score spread within 5%.
Paired comparisons average the seeds within a board before calculating
intervals across boards. The sealed test split remains unused.

## Reproduction

Run from the repository root with the A1.6B inputs, prepared data,
conventional checkpoints, converted corpus and release engine available.
The preview is offline. Each new paid launch requires explicit approval,
a fresh batch ID and a $0.30 reservation. The GPU price limit is $0.60/h
and the pod watchdog is 1,200 seconds. The host watcher allows five extra
minutes. The private archive stores the original package and arm checksums.

```sh
uv run --project ops python -m vektr_ops.a16b_probe preview --qat
batch=qat-20261222-2
# With the local rental receipt in state/a16b/$batch, verify the private archives.
uv run --project ops python regression/endpoints/a16b/fetch.py "$batch"
OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 uv run --project trainer python regression/endpoints/a16b/screen.py "state/a16b/$batch" > state/a16c/qat.json
uv run --project ops python regression/endpoints/a16c/play.py "state/a16b/$batch" > state/a16c/play.json
uv run --project ops python regression/endpoints/a16c/conventional.py > state/a16c/conventional.json
uv run --project ops python regression/endpoints/a16c/paired.py > state/a16c/paired.json
```

The offline match script uses the repository's Fastchess, Stockfish 19 and
8moves_v3 book under tools. It keeps PGNs and logs under state/a16c/games.
A completed match is reused only when its inputs and script match the receipt.
Use a fresh work directory for an independent rerun. No promotion gate runs.
