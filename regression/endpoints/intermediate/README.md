# Experiment A1.1–A1.3 — intermediate training data

The [10,000 examples](positions-v1.jsonl) are for future training. Keep the
[1,000 evaluation examples](../pilot-v1.jsonl) separate. The [manifest](manifest.json)
records archive membership, input hashes, screening counts, selection and rejections,
and the checksum of the final JSONL. No training or promotion is part of this step.

## Reproduce

From the repository root, audit the saved sample or count the batches in a local archive.

```sh
uv run --project ops vektr-ops collection
uv run --project ops vektr-ops collection --inventory state/work
```

To replay raw evaluations, search lines and endpoint signs, use the pilot champion
network at `$NET`. A fresh build additionally needs the pinned Stockfish 19 under
`tools/` and the original archive with one `games.pgn` per batch directory.

```sh
(cd engine && cargo build --release)
uv run --project ops vektr-ops collection --binary engine/target/release/vektr --net "$NET"
uv run --project ops vektr-ops collection state/a1-intermediate --build state/work \
    --binary engine/target/release/vektr --net "$NET" --jobs 8
```

Use a dedicated output directory on a development machine. Resume an interrupted
build by rerunning the command. The cache contains one atomic file per screened
batch and a SQLite database of individual Stockfish decisions, including rejections.
An interruption can lose in-flight work. Changing the worker count preserves
selection order. Changed inputs require a fresh directory. A completed manifest
prevents overwriting the dataset. Only the final JSONL and manifest belong in
the saved sample directory.

## Selection and labels

The [pilot criteria](../README.md) apply with the following details.

* Exclude the 40 pilot batches by name or content and skip duplicate archive files.
  Keep the first qualifying candidate per game and category. Enforce both material
  deficits before taking the first suspicious or sound candidate.
* Shuffle each group independently with seed 64 in sorted archive order. Fill
  suspicious, sound, checking, defense, material and ordinary in that order.
  Reject repeated full-game move hashes and repeated entry or endpoint positions,
  including transpositions. Exclude the earlier 50 and 100 evaluation boards,
  plus game hashes and both boards of the 1,000-position pilot.
* Evaluate with full history at 25k and 250k nodes, one thread, 16 MiB hash.
  Verify the sound offer against the best move at 250k. Reject mates and
  nonqualifying offers or defensive replies.
* Recheck at 1M nodes for a reference shift over 100 cp or an absolute champion
  error over 300 cp. Above 600 cp absolute error use 5M. A deterministic audit
  uses the game hash modulo 1,000, with 5M for zero and at least 1M for 1–9.
  Reject a mate, a change over 100 cp relative to 250k or a defense that no
  longer has a quiet best reply at the higher budget.
* Use **`end` and `target_stm`** for future conversion. The target is the deepest
  accepted score in centipawns for the side to move at the endpoint. An odd line
  reverses the sign. The other scores, including `verification.score`, retain
  the entry player's perspective. Reports compare `quiet` to the uniform
  250k `ref`. No game outcome is assigned to a hypothetical continuation.

## Inventory and results

The 353 local Fastchess batches had 35,300 games. Reserving 40 batches left
31,300 games with 31,123 distinct move lists. One move list also occurred in
the reserved batches and supplied no candidate. All 10,000 selected histories
were checked against their source games and all 4,000 reserved games. All
10,000 endpoints remain unique using just piece placement and side to move.

The read-only remote inventory listed 2,183 gate PGNs, including 1,845 batch
names absent locally, 161 anchor PGNs and 939 individual game PGNs. These
are file counts. Game completeness, duplication and suitability of additional
batches still need verification. No remote games were needed for this collection.

Screening took 361 seconds for 1,821,938 eligible occurrences. Of these,
253,168 gained at least 100 cp and 28,321 started with a checking capture.
Each group below can have candidates from the same games before selection.
Attempts exclude conflicts with reserved or previously selected games and boards.

| Group | Candidates | Attempts | Accepted | Mean error (cp) | MAE (cp) | Above +150 | Below −150 | White to move at end | Median entry ply |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Suspicious | 23,242 | 3,103 | 3,000 | +33.7 | 140.4 | 660 | 326 | 1,474 | 47 |
| Sound | 10,904 | 2,946 | 1,500 | −27.2 | 95.9 | 90 | 174 | 708 | 44 |
| Checking | 16,885 | 2,665 | 2,500 | +32.1 | 144.8 | 508 | 306 | 1,306 | 52 |
| Defense | 31,203 | 1,185 | 1,000 | +15.8 | 77.7 | 84 | 44 | 459 | 28 |
| Material | 13,718 | 1,028 | 1,000 | −9.3 | 125.7 | 144 | 151 | 473 | 64 |
| Ordinary | 29,211 | 1,000 | 1,000 | +9.9 | 43.6 | 16 | 20 | 823 | 22 |
| Total | | 11,927 | 10,000 | +15.7 | 117.4 | 1,502 | 1,021 | 5,243 | 44 |

Of the accepted positions, 351 shifted by over 100 cp between 25k and 250k.
Higher budgets verified 1,042 at 1M and 126 at 5M. Higher-budget checks
rejected another 198 candidates. All accepted traces reproduced on replay.

Collection used 14 local workers with no paid compute. Labeling took roughly
105 minutes including an interrupted first run and a restart using cached work.
Allow roughly 18–19 hours of local screening and labeling for ten times this
volume at similar throughput, plus archive retrieval and final audits. At the
observed sampling ratio, budget around 313,000 source games for 100,000
examples. This is a planning estimate based on the chosen pool size, not a
minimum. The 31,123 distinct games available here cannot supply 100,000
one-game-per-example positions on their own.

### Before scaling

The first qualifying position rule favors early positions. In ordinary controls,
823 of 1,000 endpoints have White to move and the median entry is the first
eligible ply. Material controls are much later than suspicious offers. For the
larger collection, sample across eligible plies and match control strata by
side, phase, material and reference strength. Preserve both directions of error.
These selected training examples cannot estimate Lichess error frequency or
establish playing strength. Reserve fresh validation and test games before
expanding the training pool.
