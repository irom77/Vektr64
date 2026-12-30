# Experiment A — material and attacking compensation

[Experiment A1](../endpoints/README.md) follows up with 1,000 independently sampled quiescence endpoints.

The pilot asks two separate questions. How does Vektr64 evaluate a position once a
sacrifice has been accepted? Would it choose the offer in the first place?

[Experiment A2](../a2/README.md) reproduces this baseline and checks individual defensive replies.

## Champion findings

The [saved run](champion.json) uses the champion network `88dc106bff3e2904` with
the diagnostic build. Entries below are mean differences in centipawns, calculated as
Vektr64 minus Stockfish 19 from the side to move. Positive values indicate a more
favorable assessment by Vektr64. The last column gives the mean absolute difference.

| Positions | n | Raw NNUE | Quiescence | 250k | 5M | Absolute at 5M |
|---|---:|---:|---:|---:|---:|---:|
| Unsound offers, all | 24 | +174 | +219 | +168 | +123 | 127 |
| Of these, played | 10 | +174 | +240 | +205 | +146 | 146 |
| Of these, constructed | 14 | +174 | +204 | +142 | +107 | 114 |
| Sound offers | 20 | −299 | −10 | +5 | +7 | 20 |
| King attacks | 15 | +38 | +45 | +21 | +3 | 21 |
| Quiet material deficits | 20 | −93 | −93 | −74 | −84 | 95 |
| Equal material controls | 15 | +70 | +70 | +21 | +1 | 47 |
| Persistent regression positions | 6 | +5 | +15 | −34 | −44 | 71 |

The biggest remaining disagreement is in positions following unsound offers.
Quiescence substantially closes the gap after sound offers. After unsound offers
it increases optimism on average. Deeper search reduces that gap but leaves a
substantial difference at 5 million nodes.

At the decision before the capture sequence, the champion selected **1 of 24**
unsound offers and **13 of 20** sound ones at 250,000 nodes. The one unsound choice
was [17...Bxh3](https://lichess.org/ngTq7rqG#33). A different move can be equally
good. These are exact move counts, with no penalty assigned for declining an offer.

For a closer look, [13qKMwHi](https://lichess.org/13qKMwHi#40) shifts from −447
raw to +29 after quiescence and −233 at 5M, versus −363 from Stockfish. Review the
capture line and subsequent quiet defensive replies before changing evaluation weights.

### Six persistent positions

These reuse the original pre-move boards. The reference evaluates the best continuation
available. The move played can be bad even if the root score is near zero.

| Game | Stockfish | Raw | Quiet | 5M | Choice at 5M | Choice at 20M |
|---|---:|---:|---:|---:|---|---|
| [EKhq7AAT](https://lichess.org/EKhq7AAT#28) | 0 | +63 | +63 | +40 | h4 | h4 |
| [MjDoR8E4](https://lichess.org/MjDoR8E4#36) | −2 | +82 | +82 | +17 | Nd4 | Rd2 |
| [78hy7M9P](https://lichess.org/78hy7M9P#45) | −10 | −123 | −99 | −121 | Rec8 | Rec8 |
| [IlN7RdAL](https://lichess.org/IlN7RdAL#33) | −12 | −68 | −29 | 0 | Bxh4 | Bxh4 |
| [WuJmED1e](https://lichess.org/WuJmED1e#127) | −28 | +114 | +114 | −264 | Qa6 | Qa6 |
| [0eWhFDmd](https://lichess.org/0eWhFDmd#127) | −76 | −167 | −167 | −66 | h5 | Ra7 |

## Running the pilot

From the repository root, the first command prints the saved report without starting
engines. To test a checkout, compile the engine with diagnostics and run it locally.

```sh
uv run --project ops vektr-ops compensation
(cd engine && cargo build --release)
uv run --project ops vektr-ops compensation engine/target/release/vektr --jobs 4 --json > candidate.json
uv run --project ops vektr-ops compensation --report candidate.json --compare regression/compensation/champion.json
```

The binary uses its own embedded network unless you supply `--net PATH`. To reproduce
the saved network use the matching 512-wide VKNN from the project store. Use
`--verify --jobs 4` to repeat the reference searches with the pinned Stockfish 19
in `tools/`, or add `--stockfish PATH`. Each worker runs one engine at a time with
one thread and a 16 MiB hash. Leave intensive reruns off the live playing machine.

For an individual position, `engine/target/release/vektr diagnose [network.vknn]`
reads one FEN per line on stdin and prints two signed integer scores, raw NNUE and
full-window quiescence. Each probe starts from a fresh searcher. The CLI uses the
same network for these probes and UCI searches. The latter replay full move history
and reset the engine for every budget. Each search records score, depth, UCI principal
variation and nodes reported at the last completed iteration. Node counts can fall
short of the requested budget. The runner uses the first PV move as the choice.

## Sampling and limitations

[The frozen fixtures](positions-v1.jsonl) use one position per game from the local
905-record Lichess archive. Both sides' moves were eligible. The six persistent cases
are the only overlap with the earlier 50 games. Each history starts at the standard
starting position. The game ID and ply locate each board. For a constructed offer,
stop two plies earlier on Lichess and replay the last two UCI moves from the fixture.

- The 44 offers end with the opponent capturing the offered piece on its destination
  square. The offering side then has a larger material deficit than before and moves
  next. Material values are 100/300/300/500/900 for pawn, knight, bishop, rook and queen.
  This operational definition includes tactical exchanges and blunders. It cannot
  establish the player's intention.
- For each offer Stockfish 19 evaluated the original board, the offer as a forced
  first move, and the actual or constructed position after acceptance. Each search
  used 2 million nodes, one thread, a fresh game and a 16 MiB hash. When the best move
  is the offer, its score is reused. A loss of at most 30 cp before acceptance
  qualifies as sound, above 150 cp as unsound. Intermediate cases were excluded.
  Acceptance need not be the opponent's best reply. For example, in zejpEsD3 the
  forced offer loses 161 cp but the played acceptance leaves a +38 cp position.
- The 14 constructed offers are legal captures of pawns near the opposing king with
  an immediate recapture. They contribute only to the unsound group. The remaining
  86 histories are actual play. All histories were checked against the source games
  through their last real move.
- Attack cases have queens on the board and attacks on at least three squares around
  the opposing king. Quiet controls have no queens, check or immediate legal capture
  for the mover. The 20 material controls are 19 one-pawn deficits and one two-pawn
  deficit by conventional value. The 15 balanced controls have equal material.

This is a deliberately selected diagnostic sample. Screening favored near-equal
references in several groups, and the unsound positions are much worse on average.
The groups differ in material, game phase and score distribution. Scores are in the
engines' native centipawn scales. A difference may reflect scale compression, search
horizon or the evaluation itself. These figures cannot establish a universal material
bias or estimate the rate of unsound decisions in live games. Historical training
overlap is possible. Treat the full pilot as exploratory and reserve fresh games
for evaluating any change.

The most useful follow-up is to match attack and quiet positions on reference score,
material deficit and game phase. Check whether the gap survives that comparison
before changing training or material weights. Keep the existing SPRT gate for promotion.
