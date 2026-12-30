# A1.6B.6 — local smoke test and RunPod benchmark

## Results on December 22, 2026

The [local smoke test](smoke.json) and [RunPod benchmark](gpu.json) passed.
One Secure Cloud RTX 3090 at $0.50/hour ran the isolated probe. The launcher
confirmed termination after 185.9 seconds and an independent account check
found zero pods. The ledger charged an estimated $0.03, bringing December
spending to $8.79. The GPU report omits the provider pod ID.

| Measurement | Local CPU, four threads | RTX 3090 |
|---|---:|---:|
| Base pool | 60,000 | 89,099,564 |
| Warm-up updates | 2 | 50 |
| Timed updates | 8 | 250 |
| Timed positions | 32,000 | 1,000,000 |
| Timed seconds | 0.401 | 0.771 |
| Positions per second | 79,885 | 1,297,589 |
| Final validation seconds | 5.02 | 0.18 |
| Total fit seconds | 17.24 | 2.44 |
| Export checks passed | 256 | 256 |

The observed throughput ratio was 16.2×. Different pool sizes, PyTorch
versions and timing windows limit the comparison. The CPU time covers a
small smoke sample. Neither number measures end-to-end training speed.

Peak allocated GPU memory was 10.44 GiB and peak reserved memory was
10.55 GiB. The worker spent 39.95 seconds downloading and verifying files,
89.91 seconds rebuilding the split and 10.94 seconds loading data. Sharing
one prepared pool across the five screening arms should save most of that
setup cost. At this throughput the optimizer alone would take about 7.7 seconds
per 10-million-sample arm. Validation, permutations, exports, artifact uploads,
startup and cleanup cost extra. No screening arm has been run.

The GPU consumed 1,188,000 base rows and 12,000 endpoints. Endpoint MAE
changed from 116.07 to 116.00 cp. This short run tests execution and gives
no reliable evidence about strength. The frozen test labels stayed sealed.
The private benchmark package can run without pushing the working branch.
The separate multi-arm launcher still expects a clean, pushed revision.

## Scope

Use the [prepared champion and holdouts](README.md) to check the real optimizer,
sampler, loss, validation and export path. Both probes use seed 1, 512 hidden
units, fresh Adam, a cosine schedule from 0.00003 toward 0.00001, and 40
endpoint examples in every 4,000-position batch. The shorter schedules and
single seed make these performance measurements unsuitable for model selection.

Run from the repository root. Supply a fresh output directory for each smoke
test. Previewing the package stays offline.

```sh
OMP_NUM_THREADS=4 uv run --project trainer python -m vektr_trainer.a16b \
  --probe smoke --out state/a16b/smoke
uv run --project ops python -m vektr_ops.a16b_probe preview
```

The CPU probe verifies the complete training file digest before reading
20,000 bootstrap rows and 40,000 self-play rows. The GPU probe loads the full
89,099,564-row training pool. Both use all 899,995 base holdout rows and
5,000 validation endpoints, and require each starting loss to match B0
within 0.1% relative tolerance. Each rechecks its exported network on 256
positions. The local export also passed the Rust engine check.

The measured interval excludes loading, initial permutation, warm-up, validation,
checkpointing and export. CUDA synchronization at both timing boundaries
ensures that completed work is counted. Fit time includes the complete fit
call with both observations and the trainer's final validation and export.
Peak memory refers to PyTorch's allocator on the GPU.

## Rental boundary

The benchmark has a dedicated launcher separate from the screen and confirmation
batches. A future paid run requires fresh approval, the `launch` action, a
unique `--batch-id` and `--approve-usd 1`. It reserves $1 in the shared
monthly ledger and checks the project cap. The default GPU order is Secure
Cloud A5000, RTX 3090, A40. Repeat `--gpu` to specify a subset. Maximum
accepted rate is $0.60/hour. A 30-minute watchdog starts inside the container.
The launcher monitors termination with an additional five-minute grace period.
Keep it running and verify the provider console after any failure.

The private experiment folder contains a checksum-pinned, allowlisted source
and data ZIP, authorization record, progress and results. The package omits
credentials, final test labels, weights and production configuration. The pod
receives the scoped archive token through its environment and downloads the
pinned inputs. Only metrics return from the pod. No experimental network is
registered for play. After confirmed termination the ledger replaces the
reservation with elapsed rental time at the quoted rate, rounded up to cents.
This is an estimate. Provider billing and storage may differ.
