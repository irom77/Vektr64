# Lichess regression pilot

[Experiment A](compensation/README.md) follows up on the six persistent misses with a separate 100-position study.

Run from the repository root with an existing release binary. The runner starts local UCI
processes and writes to stdout. It leaves the bot, training, store and promotion gate alone.
Use a development machine for these CPU-intensive runs.

```sh
# Once, if the pinned Linux x86-64 Stockfish 19 tool is missing
uv run --project ops python -c 'from vektr_ops import tools; print(tools.ensure(tools.STOCKFISH, "tools"))'

# Test the working tree with its embedded network
(cd engine && cargo build --release)
uv run --project ops vektr-ops regression engine/target/release/vektr --development

# Compare all 50 positions against the saved champion
uv run --project ops vektr-ops regression engine/target/release/vektr \
  --compare regression/74813851dc81-88dc106b.json
```

Use `--stockfish PATH` for an existing Stockfish 19 executable elsewhere.
Use `--json > report.json` to save a baseline and `--compare report.json` on a later
run with the same dataset and node budget. The default report lists misses. Comparison
lists positions that cross the pass threshold in either direction. A successful run exits
zero even if the candidate regresses. Use SPRT for promotion.

Use `--nodes 1000000` or `--nodes 5000000` to investigate search depth. Use
`--verify` to repeat every reference search before testing the binary. This is much
slower and exact scores may vary across Stockfish builds. Every search uses one thread,
16 MiB hash, a fresh UCI game and full move history. No opening book, tablebases,
pondering, clock pressure or network latency are simulated.

## Sample and scoring

[pilot-v1.jsonl](pilot-v1.jsonl) contains 50 unique positions from separate games in
the Dec 8–20, 2026 sample. Each row records the Lichess game ID, number of plies
already played, UCI history, FEN, opening, result, historical move and reference scores.
The side to move is Vektr64. Append `#PLY` to the Lichess game URL to inspect the position.

- Development has the 15 previously identified severe errors and 15 other loss positions.
- Held-out has 10 other losses. Reserve these for checking changes after development.
  Earlier self-play training may already have used games in any split.
- Controls have five wins and five draws. The historical move passed in all ten.

For the 25 additional losses, we looked for drops in Vektr64's recorded scores,
screened nearby positions with Stockfish and favored larger verified drops in positions
still within 150 centipawns of equality or better. Nine of these historical moves
passed the tolerance and serve as defensive tests. The sample is intentionally difficult.
A solve rate here cannot predict Elo or the frequency of errors in live play.

Stockfish 19 shortlisted three moves at one million nodes with MultiPV. Each shortlisted
move, the historical move and the previously identified alternative where present got
an independent forced search of 1.3 million nodes. The runner uses the same search for
an unlisted candidate move. Scores are centipawns from Vektr64's perspective. Loss is
the gap to the highest frozen score, floored at zero. A loss of at most 50 passes.
Losses above 200 are counted separately. The severe label identifies the original 15
cases, independent of this cutoff. The current fixtures contain no forced mate scores.
For a new forced mate the runner uses signed 100,000 minus distance in moves as a
ranking convention, so inspect extreme losses before interpreting mean centipawn loss.

## Champion baseline

The saved binary was built locally from commit `74813851dc81805c5e12c3ee86419ae1cad58a14`
with the store network `88dc106bff3e2904` embedded. The UCI name alone does not identify
that network. Each report includes the executable and dataset SHA-256 hashes.
The default 250,000-node report reproduced byte for byte on two runs.

| Nodes per position | Solved | Severe subset | Controls | Over 200 cp |
|---|---:|---:|---:|---:|
| [250,000](74813851dc81-88dc106b.json) | 28/50 | 7/15 | 10/10 | 7 |
| [1,000,000](74813851dc81-88dc106b-1000000.json) | 31/50 | 5/15 | 10/10 | 7 |
| [5,000,000](74813851dc81-88dc106b-5000000.json) | 37/50 | 8/15 | 10/10 | 4 |

### Original severe mistakes

Each budget column shows the champion's centipawn loss. A dash is a pass (50 or less).
The reference column shows one of the best moves found in the frozen analysis.

| Game | Historical move | Reference | 250k | 1M | 5M |
|---|---|---|---:|---:|---:|
| [0eWhFDmd](https://lichess.org/0eWhFDmd#127) | h5 | Kg7 | 138 | 138 | 138 |
| [2rKoZACn](https://lichess.org/2rKoZACn#69) | Qa4 | Rb8 | 138 | – | – |
| [6RuG8xVS](https://lichess.org/6RuG8xVS#61) | Qa5 | cxb5 | – | 270 | – |
| [78hy7M9P](https://lichess.org/78hy7M9P#45) | Rec8 | Nxc3 | 219 | 219 | 219 |
| [DjGm7wui](https://lichess.org/DjGm7wui#131) | Rxf5 | Re5 | – | – | – |
| [EKhq7AAT](https://lichess.org/EKhq7AAT#28) | b4 | Qb5 | 55 | 55 | 55 |
| [IlN7RdAL](https://lichess.org/IlN7RdAL#33) | Bxh4 | Be7 | 199 | 199 | 199 |
| [MjDoR8E4](https://lichess.org/MjDoR8E4#36) | Nd4 | Kg1 | 298 | 298 | 298 |
| [QOkSxdq2](https://lichess.org/QOkSxdq2#73) | Rc6 | Qd1 | – | 214 | – |
| [WI9RmWj0](https://lichess.org/WI9RmWj0#50) | Bh5 | dxe6 | – | – | – |
| [WZmrvI9O](https://lichess.org/WZmrvI9O#45) | b6 | c6 | – | 95 | 204 |
| [WuJmED1e](https://lichess.org/WuJmED1e#127) | Qc5+ | e3 | 180 | 66 | 66 |
| [cFtEsB38](https://lichess.org/cFtEsB38#109) | Nxa6 | h6 | 411 | 508 | – |
| [oQ58U50d](https://lichess.org/oQ58U50d#80) | Kg3 | Rf1 | – | – | – |
| [zSKk41us](https://lichess.org/zSKk41us#67) | Bd4 | Nd7 | – | – | – |

Six of the 15 miss at every budget. Investigate MjDoR8E4 and 78hy7M9P first.
Both stay above 200 cp throughout. Compare forced searches of the historical and
reference moves before attributing either failure to pruning or evaluation.
WZmrvI9O also warrants inspection because additional search makes its score worse.
In MjDoR8E4 and cFtEsB38 the new shortlist found a higher-scoring reference than
the earlier alternative. Both alternatives remain in the fixtures.
