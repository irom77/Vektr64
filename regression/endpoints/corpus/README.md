# A1.4 — balanced quiescence endpoints

Use [train.jsonl](train.jsonl) for training, [validation.jsonl](validation.jsonl)
for tuning and [test.jsonl](test.jsonl) for final evaluation. Preserve the file
boundaries. The [manifest](manifest.json) records checksums, source batches,
the engine and network, reference budgets, screening and selection counts.

| Category | Train | Validation | Test |
|---|---:|---:|---:|
| Suspicious | 30,000 | 1,500 | 1,500 |
| Sound | 15,000 | 750 | 750 |
| Checking | 25,000 | 1,250 | 1,250 |
| Defense | 10,000 | 500 | 500 |
| Material | 10,000 | 500 | 500 |
| Ordinary | 10,000 | 500 | 500 |
| Total | 100,000 | 5,000 | 5,000 |

See [A1.5 trainer conversion and sampling](trainer.md) for conversion checks and local commands.

## Reproduce on a development machine

Run from the repository root. The default audit needs only the saved data.
It replays histories, verifies category membership, score perspective, split
assignment, balance, pairings and uniqueness. With the binary and pilot
champion network it also reproduces the search traces.

```sh
uv run --project ops vektr-ops corpus
(cd engine && cargo build --release)
uv run --project ops vektr-ops corpus --binary engine/target/release/vektr --net "$NET"
uv run --project ops vektr-ops corpus state/a14 --build state/a14/archive \
    --binary engine/target/release/vektr --net "$NET" --jobs 16
```

For a rebuild, supply the original local Fastchess and archived gate batches
as `ARCHIVE/<batch>/games.pgn`, including all 40 pilot batches. The archive
is private and stays outside the saved dataset. Check batch names and SHA-256
hashes against the manifest. Use the same Stockfish 19 binary as the
[intermediate collection](../intermediate/README.md). Repeat the build command
to resume after interruption. The cache holds screened batches and individual
Stockfish decisions. Use a fresh destination for changed inputs. The manifest
is written last and prevents overwriting completed datasets.

## Sampling and labels

* Exclude the pilot batches and their complete game hashes, and all sampled
  games from the 10,000-position intermediate set. Reserve earlier evaluation
  boards, including the 1,000 pilot entries and endpoints. Across all splits
  allow one row per complete move list. Reject repeated entry or endpoint
  piece placements with the same side to move, even with different castling
  rights, en passant squares or clocks.
* Assign each game before selection. Take the first eight hex digits of the
  SHA-256 of space-separated UCI moves modulo 100. Buckets 0–5 supply validation,
  6–11 supply test, and the rest supply training. The larger relative candidate
  pools for held-out data give rare categories room for rejections.
* Shuffle eligible plies separately per game using seed 64 XOR the game hash
  prefix (20 hex digits). Retain the first qualifying candidate per category
  in that order. Shuffle each category with seed 64. Fill sound, suspicious,
  material, checking, ordinary and defense in order. Shuffle completed files
  with seed 64.
* Within every split and category require half White and half Black to move
  at the endpoint. Within each color allocate 20% to entry plies 22–39, 45%
  to 40–59 and 35% to 60–90. Round the first and last counts down and put the
  remainder in the middle. Ply is a proxy for game phase.
* Each quiet material control identifies one distinct suspicious example via
  `matched_game`. Match within split, color and phase on exact endpoint
  material deficit and Stockfish 250k evaluation band (below −100 cp,
  −100 through +100 cp, above +100 cp). Use the entry player's perspective
  for both. These pairs support comparisons within the matched subset.
  No sampling quota depends on the sign of Vektr64's error.
* Keep the intermediate Stockfish protocol and category definitions. Use
  **`end` and `target_stm`** for NNUE conversion. The target is the
  deepest accepted label for the endpoint side to move. No outcome is assigned
  to a hypothetical continuation. Use the uniform 250k `ref` against `quiet`
  for error reports. Collection alone cannot establish any playing-strength gain.

## Build results

The local and remote gate archives supplied 2,198 batches. Reserving 40
left 215,800 games with 12,832,479 eligible occurrences. Of 126,429 attempts,
14,393 failed standard checks, 2,024 failed deeper verification, and 12 had
no available control match. All 110,000 accepted histories matched their source
games. All endpoint traces reproduced. The build used 16 local workers.

Across the three splits, 10,498 accepted labels were checked at 1M nodes
and 1,322 at 5M. For training alone those counts were 9,498 and 1,194.
The table below reports the frozen champion on the training sample only.
Errors are in centipawns. The two tail columns count positions.

| Category | Mean error | Mean absolute error | Above +150 | Below −150 | Median entry ply |
|---|---:|---:|---:|---:|---:|
| Suspicious | +23.9 | 135.9 | 5,883 | 3,596 | 53 |
| Sound | −30.9 | 96.0 | 801 | 1,644 | 52 |
| Checking | +31.1 | 120.6 | 4,063 | 2,323 | 53 |
| Defense | +38.1 | 108.1 | 1,602 | 642 | 52 |
| Material | −16.5 | 109.8 | 1,061 | 1,434 | 55 |
| Ordinary | +8.5 | 66.1 | 401 | 351 | 52 |
| All training | +13.3 | 113.7 | 13,811 | 9,990 | 53 |

Ordinary controls now have 50% White endpoints and median entry ply 52,
compared with 82.3% and ply 22 in the intermediate dataset. Their absolute
error rose from 43.6 to 66.1 cp with this change in sampling. Compare future
models on identical frozen splits. In the 10,000 matched training pairs,
suspicious examples averaged +25.6 cp and quiet controls −16.5 cp. The 42.1 cp
difference is descriptive. Matching leaves other differences in tactics,
position structure and evaluation within each band.
