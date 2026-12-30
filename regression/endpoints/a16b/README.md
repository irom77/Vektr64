# A1.6B — preserving the champion during fine-tuning

A1.6B.1 through A1.6B.8 are complete. See the [benchmark](benchmark.md), the [five-run screen](screen.md) and the [B3 confirmation](confirm.md).
There is no gate or promotion step.

## Reproduce the local preparation

From the repository root, use the [A1.5 converted arrays](../corpus/trainer.md).
The restore command reads the private archive using HF_TOKEN. It verifies each
download and reuses matching files. Preparation expects a fresh prepared
directory. It streams the inputs one shard at a time and publishes the compact
files together. Allow about 7 GiB of local disk.

```sh
uv run --project ops python -m vektr_ops.a16b restore
uv run --project trainer python -m vektr_trainer.a16b_data
cmp state/a16b/prepared/manifest.json regression/endpoints/a16b/prepared.json
OMP_NUM_THREADS=3 uv run --project trainer python -m vektr_trainer.a16b --baseline --out state/a16b/B0
```

The [archive lock](inputs.json) pins the two Hub revisions and 153 SHA-256
hashes. The checkpoint's recorded names, file sizes, split and step count
match automatic round `auto-20261209-1`. Requantizing its 512-wide float
network reproduces `88dc106bff3e2904` byte for byte.

The original 30 bootstrap and 120 self-play shards contain 90 million rows.
Reconstruct the original seeded 1% holdout **before** removing positions.
Reserve 217,944 distinct feature and side-to-move keys from A1.4 and earlier
evaluation sets. The filter removed 436 training and five holdout rows. The
[prepared manifest](prepared.json) pins the output bytes. Original bootstrap
and self-play rows lack full game IDs, so this is a board-level exclusion.
The original random holdout can contain repeated positions across games.

| Source | Training | Holdout | B0 holdout loss |
|---|---:|---:|---:|
| First three bootstrap shards | 2,969,946 | 29,965 | 0.00804480 |
| Other 27 bootstrap shards | 26,729,269 | 270,410 | 0.00862922 |
| Self-play | 59,400,349 | 599,620 | 0.00737083 |
| Total base | 89,099,564 | 899,995 | |
| Separate endpoints | 100,000 | 5,000 | 0.00954130 |

The [B0 report](baseline.json) uses the original float checkpoint. Endpoint
MAE is 116.07 cp and spread is 180.15 cp. The signed errors use the entry
player's perspective and uniform 250k reference. Endpoint loss uses the
deepest accepted side-to-move label. Test labels are excluded from this workflow.

## Offline previews

```sh
uv run --project ops python -m vektr_ops.a16b
uv run --project ops python -m vektr_ops.a16b plan --phase confirm --winner B3
```

The preview uses the selected B3 winner. See [batch definitions](batches.json).
Every arm starts from the same float checkpoint, with 2,500 updates of 4,000
examples. The screen runs B1–B4 on the full pool with starting rates of
0.001, 0.0001, 0.00003 and 0.00001. B5 repeats B3 on the first three bootstrap
shards. All cosine schedules end toward 0.00001, making B4 constant.
The ordinary trainer also accepts `--lr`, `--lr-end` and `--restore-adam`
with an initial trainer checkpoint for fixed-step runs.

The monitor writes step zero, every 250 updates and the final step. Record
separate holdout losses, endpoint score spread, bias, MAE, and both tails
beyond ±150 cp by category. Drift is relative to the arm's step zero.
Loss, spread and aggregate MAE changes are fractions. Category bias and
MAE changes are in cp. Pessimism changes count rows. The latest resumable
checkpoint is refreshed at each observation.

Review the screen before selecting a full-data winner. Proposed limits are
+2% self-play loss, +1% other bootstrap loss, +1% endpoint MAE and ±5%
spread. Inspect suspicious bias, sound sacrifice error and severe pessimism
before continuing. Selection is manual. Confirmation takes a separate batch.
B6 repeats the winner at seed 2. B7 restores Adam moments and optimizer step
while restarting the learning-rate schedule. B8 uses 1% endpoints paired with
the screen winner at seed 1. B9 repeats the control and 1% pair at seed 3.
All use the same holdouts. Only the two targeted arms consume training endpoints.

## Git-based launcher for future batches

The completed screen and confirmation used the separate [packaged workflow](screen.md). The
following settings apply to the original Git-based launcher.

The default operation only prints a plan. A future `launch` requires explicit
owner approval for each batch, a unique `--batch-id`, `--approve-usd 1`,
clean pushed experiment code, RUNPOD_API_KEY, HF_TOKEN and HF_BURST_TOKEN.
The pod must be able to read the pinned archives and write experiment results.
The command checks the shared monthly ledger against VEKTR_MONTHLY_CAP_USD
(default and maximum $10), then reserves $1 before creation. The reservation
stays charged conservatively even on failure. Review actual invoices separately.
A second batch needs separate approval and budget.

Only Secure Cloud A5000 or 3090 pods are requested. Above $0.60/hour the
launcher deletes the pod. The worker requires a matching pod authorization
before downloading inputs. An 80-minute watchdog and exit trap attempt
deletion. The launcher has an additional five-minute grace period. Keep it
running and check the provider console after failures. Creation, storage,
price rejection and failed termination can incur charges. The reservation
is a planning safeguard, not a provider-enforced billing limit.

The launcher stages only the conversion manifest, board exclusions, training
and validation arrays under `experiments/a16b/<batch>/` in the private nets
store. The worker verifies inputs, prepares the split once and reuses it.
Each completed arm has a separate ZIP of weights, checkpoint, check positions,
metadata and 11 observations. Inspect `status.json` for completed arms.
Only the spend reservation uses the shared ledger. The launcher does not
register candidates, edit the champion manifest or deploy anything.
