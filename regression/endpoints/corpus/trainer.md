# A1.5 — trainer conversion and sampling

Run on a development machine from the repository root. The [source corpus](README.md)
and [conversion manifest](conversion.json) are saved in the repository. Generated arrays
stay in local state. Use a fresh output directory for each conversion.

```sh
uv run --project trainer python -m vektr_trainer.endpoints \
  --corpus regression/endpoints/corpus --out state/a15/endpoints
```

The converter checks input hashes, counts, game and board uniqueness, and score
perspective. It keeps row order, including positions with tactical replies. The
three directories each contain a separate `positions.npz` in the trainer's usual
format. Row numbers correspond to the source JSONL for category analysis.
`reserved.npy` contains only board features and side to move for all entries and
endpoints. The trainer checks hashes before using the arrays. It opens only the
training and validation shards.

For the full control and 1% runs see [A1.6 matched training](../a16/README.md).

## Local smoke test

Supply a directory of ordinary training shards and a 512-wide starting network.
This short run exercises the pipeline. It cannot establish a change in strength.

```sh
uv run --project trainer python -m vektr_trainer.train \
  --shards state/train/bootstrap-cpu/shards --endpoints state/a15/endpoints \
  --init state/pilot/champ.vknn --hidden 512 --steps 4 --batch 512 --seed 1 \
  --endpoint-share 0.01 --out state/a15/smoke
```

For matched runs keep the same base files, endpoint directory, initial weights,
width, seed, batch size, step count and device. Use separate output directories.
Set `--endpoint-share 0` for the control and `0.01` for the first candidate.
The sampler also accepts `0.05` and `0.10`. Pass the corpus root to **both**
runs so the exclusions and validation sets agree.

* Remove all base rows matching a reserved board before the seeded base holdout.
  Matching ignores piece order, clocks, en passant and castling rights, as the
  network does. This cannot detect a shared game without a matching board.
* Each source has its own seeded shuffle without replacement. Reshuffle at
  exhaustion. After each update the cumulative endpoint count is the nearest
  integer to steps × batch size × share. This keeps the total batch size fixed
  and limits rounding error to half a position across the run.
* The cosine learning rate follows update count. `--init` reads model weights
  from a trainer checkpoint or dequantizes a VKNN. Both start a fresh Adam
  optimizer at step zero. Repeat the same command to resume an interrupted run.
  Resume restores optimizer and step, reconstructs both streams and checks
  content hashes and settings. The existing time-based mode remains available
  for ordinary training.
* `run.json` records hashes, excluded rows, sample counts, realized share,
  base epochs and separate `val_loss` and `endpoint_val_loss`. The latter uses
  the fixed 5,000 validation rows. Reserve the test shard for final evaluation.

## Checks on the saved corpus

All 100,000 training, 5,000 validation and 5,000 test rows matched the ordinary
trainer's feature and centipawn encoding when given the equivalent White-view
score. Use `end` and `target_stm` directly, with `NO_RESULT = 255`. Targets use
sigmoid(cp / 400) without an outcome blend. No score needed clipping at ±3,000 cp.

The 198,000 unique reserved boards matched 65 of the three million local
bootstrap rows. Of these, 47 matched training endpoints. On those pairs the
median absolute score difference was 9 cp and the mean signed difference
(endpoint minus bootstrap) was +2.2 cp. Median absolute scores were 21 cp and
16 cp respectively. This small near-equal sample supports checking the sign and
units but gives little evidence about large sacrifices. We retained the existing
scale. The smoke test used 2,028 base rows and 20 endpoint rows over four updates.
