# Experiment A1 — quiescence endpoints

This offline study measures the positions the champion actually evaluates when
quiescence finishes. It uses [1,000 positions](pilot-v1.jsonl) from 1,000 different
archived engine matches. They are evaluation fixtures. Keep them out of future
training runs. No network was trained or promoted.

## Findings

The screen found 32,294 gains of at least 100 cp among 239,644 eligible position
occurrences (13.5%). There were 3,650 lines beginning with a checking capture
(1.5%). A gain can reflect a correct recapture. It does not establish an error.

The table compares the network's endpoint evaluation with Stockfish 19 on the
same board at 250,000 nodes. A positive difference means Vektr64 is more favorable
to the player who entered quiescence. The last column counts only positive gaps.

| Group | n | Mean difference (cp) | Mean absolute gap (cp) | Above +150 cp |
|---|---:|---:|---:|---:|
| Sound offers | 150 | +7.3 | 98.4 | 12 (8%) |
| Large gains with a material deficit | 300 | +44.9 | 113.3 | 57 (19%) |
| Checking captures | 200 | +28.5 | 175.6 | 40 (20%) |
| Quiet defensive replies | 150 | +5.5 | 61.5 | 8 (5.3%) |
| Quiet material deficits | 100 | −20.3 | 130.1 | 14 (14%) |
| Ordinary controls | 100 | +22.4 | 42.7 | 2 (2%) |
| Selected sample | 1,000 | +21.3 | 110.4 | 133 (13.3%) |

The strongest reason to continue is the spread of errors after checking captures.
There were also 33 gaps below −150 cp in that group. A blanket penalty for attacking
positions could worsen those cases. The large-gain group shows a more directional
pattern, with 57 gaps above +150 cp and 15 below −150 cp.

For a closer comparison, restrict endpoints to a one-pawn deficit. Mean differences
are +26.6 cp across 246 large gains, +9.5 cp across 128 sound offers and −18.0 cp
across 74 quiet material controls. This leaves differences in game phase, king
safety and underlying position strength. Engine score scales can also differ.
The study tests endpoint accuracy. It cannot establish how often the engine
would play the line, whether another entry move is stronger or how much Elo
training would gain.

The higher-budget checks covered 30 positions, five per group. Of those, 27
originally exceeded +150 cp and 25 stayed above it. These are selected extremes.
All 1,000 traces reproduced the original diagnostic scores and matched the raw
network evaluation at their final boards after accounting for the side to move.

### Two failures involving non-capturing checks

The largest positive gap occurred in game `87f277ba8872c6c89957`.
After **32.Qxf7+ Rd7 33.Qxh5**, White was three pawns ahead in material. The
network scored White at +507 cp. Stockfish scored White at −630 cp and at −645 cp
with five million nodes. The continuation **33...Rg7+ 34.Qg4 Rxg4+ 35.hxg4**
shows why the extra pawns offer little comfort. White gives up the queen for a rook.


In archived batch `Zenbook-20261202T003531Z-5f6b`, round 6, game
`f15c8927fdd4cf97fcbe`, the engine evaluated White at +10 cp before **12.Bxd6**.
Quiescence stopped at +320 cp. Stockfish scored the same endpoint at −605 cp
and −599 cp at five million nodes. The continuation **12...Bh6+ 13.Kb1 Rxg3
14.Bxe7 Rxc3** shows a non-capturing check that the capture search omits.
Use the endpoint FEN below to inspect Black's reply.

```text
r1b1k1r1/pp1nqpbp/2pBp3/7p/2BPP3/2N3Q1/PPP2PP1/2KR2N1 b q - 0 12
```

### Feasibility

The first 1,000 uniform-budget labels took about 551 seconds with eight local
workers, including candidate rejection and offer checks. That is roughly 15 hours
for 100,000 at the same throughput, before screening, higher-budget checks and
validation. This is a rough extrapolation on a shared machine. The available
archive would need supplementation to keep the one-game-per-example rule at
that scale. There was no cloud spend.

For the next data collection, pair large gaps with ordinary and sound examples
matched on remaining material, phase and reference score. Include both positive
and negative errors after checks. Use a new source pool for training and keep
this sample for evaluation. The difference between 25k and 250k references
exceeded 100 cp in 32 cases, which warrant extra review before reusing labels.

## Reproduce the study

Run the saved report from the repository root. It needs no archive, engines, network
file or credentials.

```sh
uv run --project ops vektr-ops endpoints
```

For exact trace checks, use the champion network with hash prefix `88dc106bff3e2904`.
Set `NET` to its local VKNN path. The [manifest](manifest.json) has full checksums.
The pinned Stockfish 19 binary under `tools/` is needed only for reference checks
and fresh builds. Use `--stockfish PATH` to supply it elsewhere.

```sh
(cd engine && cargo build --release)
uv run --project ops vektr-ops endpoints --binary engine/target/release/vektr --net "$NET"
uv run --project ops vektr-ops endpoints --verify --jobs 8
```

For a fresh sample on a development machine, supply a new output directory. This
reads the last 40 batches by descending directory name, with one `games.pgn` per
batch. Use the archived batches listed in the manifest to reproduce this sample.
The job runs CPU-intensive local searches. Keep it off the playing machine.

```sh
uv run --project ops vektr-ops endpoints state/a1-new --build state/work \
    --binary engine/target/release/vektr --net "$NET" --jobs 8 --batches 40
uv run --project ops vektr-ops endpoints state/a1-new
```

For individual FENs, `vektr endpoints [network.vknn]` reads one FEN per line and emits
the raw and quiescence scores followed by zero or more UCI moves. Full-window
search traces only the continuation that improves the score. Normal search uses
the non-tracing instantiation. The audit replays the moves, verifies the endpoint
FEN, compares both scores with the existing `diagnose` command and verifies that
the final NNUE score, with the correct sign, equals the quiescence score.

## Sampling

The source is 4,000 local Fastchess matches. Both colors are eligible. Screening
covers plies 22 through 90 before the last move, with at least ten pieces, no
initial check, a nonterminal endpoint, and an absolute quiescence score at most
800 cp. Starting and ending boards are checked against the two earlier pilots.
The screen counts eligible occurrences, including repeated openings.

For each game the first qualifying candidate per category is retained. Candidates
are shuffled with seed 64. Quotas are filled in the order below. No game or board
appears in two selections. A board key includes placement, side to move, castling
rights and legal en passant, excluding clock counters. The sample intentionally
oversamples tactical positions and cannot estimate their frequency on Lichess.

| Group | n | Selection |
|---|---:|---|
| Sound | 150 | An offer was captured on its destination square. The resulting material deficit persists at the endpoint. Stockfish placed the offer within 30 cp of best from a starting score within ±180 cp. |
| Suspicious | 300 | Gain of at least 100 cp without a checking capture on the first ply. The mover has less material at entry and at the endpoint. |
| Checking | 200 | The first capture gives check. |
| Defense | 150 | Gain of at least 50 cp, no initial checking capture, opponent to move at the endpoint. Stockfish's preferred reply is a non-capturing, non-promoting move without check. |
| Material | 100 | Stand pat, no available capture and a deficit of one to four pawns by conventional piece value. |
| Ordinary | 100 | Stand pat, equal material and raw score within ±150 cp. |

A sound offer may be a tactical exchange. Intent is unknown. Quiet defense indicates
a possible defensive resource, without proof it is unique. The two stand-pat groups
are controls. In the other four groups quiescence actually plays moves.

## Reading a fixture

`source` and `round` identify the archived match. `game` is the first 20 hex digits
of SHA-256 over the complete space-separated UCI move list. Replay `history`
from the initial board to get `fen`, then play `line` to reach `end`.
The reference reply is in `reply`. Material uses 100/300/300/500/900 cp.

All scores use the perspective of the player entering quiescence, including when
the endpoint has the opponent to move. `raw` belongs to the entry board. `quiet`
equals the network's signed evaluation at the endpoint. Compare it with `ref`,
Stockfish's 250,000-node score at that same endpoint. `screen` is its 25,000-node
estimate. Both searches use one thread, 16 MiB hash, fresh UCI games and the
full history. Mates at either budget are excluded. The sound group also records
`before`, `best` and `forced` for the offer decision two plies before entry.

The five largest positive gaps in each group receive a separate `deep` check.
The largest per group gets 5 million nodes and the next four get 1 million.
A null deep score indicates mate. These targeted checks are kept out of the
uniform-budget averages. Their results are subject to selection bias.
