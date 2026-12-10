# Vektr64's trainer and bullet, side by side

A learning note. It compares Vektr64's own network trainer (`trainer/`, Python and PyTorch) with
[bullet](https://github.com/jw1912/bullet), the Rust library that many strong engines use to train
their NNUE networks. It explains each difference and why it matters. Moving to bullet is an
optional plan: [2026-12-10-optional-bullet-trainer.md](superpowers/plans/2026-12-10-optional-bullet-trainer.md).

**Where the bullet facts come from.** They were read on 2026-12-10 from bullet's README, its docs
(`docs/2-getting-started.md`, `docs/3-data.md`) and `examples/simple.rs`. Points marked
*(unverified)* are believed but not yet checked against bullet's source. Task 1 of the plan checks
them.

## First, what each one is

- **bullet is a trainer, not an engine.** It never plays a game. It is a machine-learning library
  for one job: turning many scored chess positions into a network file that an engine reads.
  Engines that use it do their own search and evaluation and only borrow the training.
- **Vektr64's trainer does the same job** for Vektr64 alone: about 730 lines of Python in
  `trainer/src/vektr_trainer/`. It is one stage of Vektr64's loop: play, make shards, train,
  gate, promote (see [how-it-works.md](how-it-works.md)).

So "how does Vektr64 compare to bullet" really means "how does Vektr64's trainer compare to
bullet". The engines that use bullet are a separate question.

## The network: the same design

Vektr64's network is the standard beginner design, and it matches bullet's basic example
number for number.

| | bullet `examples/simple.rs` | Vektr64 (`model.py`, `vknn.py`) |
|---|---|---|
| Inputs | 768: 2 colours × 6 pieces × 64 squares (`Chess768`) | 768, index `colour × 384 + piece × 64 + square` |
| Two perspectives | `.dual_perspective()` | The board is seen from White's side and from Black's (colours swapped, ranks mirrored) |
| Hidden layer | 128 per side | 512 per side (any multiple of 16 from 16 to 1024) |
| Activation | SCReLU | SCReLU |
| Output | 1 number | 1 number |
| Integer scaling | QA = 255, QB = 64 | QA = 255, QB = 64 |
| Evaluation scale | 400 | 400 |
| Weight limit during training | ±1.98 | ±1.98 |

What the terms mean:

- **Two perspectives.** The same weights are used twice: once on the board as the side to move
  sees it, once as the opponent sees it. The two hidden layers are joined with the side to move
  first. The network then only has to learn "my pieces" and "their pieces", never "white" and
  "black".
- **SCReLU** (squared clipped ReLU): each hidden value is clamped to 0–1 and then squared. It is a
  little stronger than plain clipping, and it is the reason the integer sum has to be added in 64 bits
  at wide layers (see the Stage 5c plan).
- **Integer scaling (quantisation).** The engine computes in whole numbers because that is much
  faster. The first layer's weights are multiplied by QA = 255 and rounded, the output weights by
  QB = 64. The ±1.98 limit is chosen so the rounded values fit the engine's integer types
  (1.98 × 255 ≈ 505, 1.98 × 64 ≈ 127).
- **Evaluation scale 400.** The network's raw output × 400 is the score in centipawns.

## Training: the same aim, different machinery

| | bullet | Vektr64 |
|---|---|---|
| Language | Rust, its own small machine-learning library | Python with PyTorch |
| Hardware | GPU: NVIDIA (CUDA), AMD (ROCm) or Apple (Metal). The docs list no CPU training backend. | The pod's GPU (CUDA PyTorch). The laptop uses the CPU, for tests and small runs. |
| Target | `wdl × result + (1 − wdl) × sigmoid(score / 400)` | The same blend, 75% score and 25% result |
| Positions without a result | Not possible: every position needs a result | Lichess positions have none. They are trained on the score alone (`targets()` in `train.py`). |
| Loss | Squared error after a sigmoid | The same |
| Optimiser | AdamW | Adam, with weights clipped after each step |
| Learning rate | Steps, in the example: 0.001, ÷10 every 18 superbatches | A cosine curve from 0.001 down to 0.00001 over the time budget |
| Length of training | A number of **superbatches** (6,104 batches each in the example) | A number of **minutes** (180 in an automatic round) |
| Batch size | 16,384 | 16,384 |
| Data in memory | Streamed from files on disk | All of it loaded into GPU memory at once (90 million positions ≈ 6 GB) |
| Held-out check | Optional test set | 1% of positions held out; the validation loss is in `run.json` |
| Resume after a restart | Its own checkpoint folders | `checkpoint.pt`, uploaded every 10 minutes and checked against the data it was made with |
| Output | bullet's saved network, quantised as each layer specifies | `net.vknn` and `net.check` |

Each difference explained:

- **The target.** Both teach the network a mix of "what did a search think of this position" and
  "who actually won the game". The score is precise but can be wrong, while the result is right
  but noisy, so a blend of the two works better than either alone. Vektr64 has a twist bullet
  lacks: its 30 million Lichess positions have Stockfish scores but no results, so for those
  positions it uses the score alone. bullet stores one result per position and blends every
  position the same way. This is the biggest obstacle to moving: see Task 2 of the plan.
- **Adam and AdamW.** Both adapt each weight's step size from its recent gradients. AdamW also
  pulls weights gently towards zero (*weight decay*). With weights already clipped to ±1.98 the
  difference is small, but it is a real one.
- **Step against cosine learning rate.** Both start at 0.001 and end low. A step schedule drops
  sharply at fixed points, while a cosine curve slides down smoothly. Vektr64 uses a cosine curve because
  it trains for a fixed **time**: the curve is fitted to whatever fraction of the budget has passed,
  so a run of any length finishes with a low learning rate. bullet counts **superbatches**, so
  using it inside a fixed time means working out how many fit (Task 3 of the plan).
- **Superbatch.** bullet's unit of progress, a fixed number of batches. Saving, schedules and the
  end of training are all counted in superbatches. It plays the role an "epoch" plays elsewhere,
  but it is not tied to the size of the data.
- **Memory.** Loading everything onto the GPU is simple and fast at 90 million positions. It stops
  working when the data outgrows the GPU's memory. Streaming, as bullet does, has no such limit,
  which is one reason engines with billions of positions use bullet.

## Data formats

| | bullet | Vektr64 |
|---|---|---|
| Native format | *bulletformat*: 32 bytes per position, stored from the side to move's point of view, without castling rights or the halfmove clock | 68 bytes per position: 32 feature numbers, score, side to move, result (see "The files themselves" in how-it-works) |
| Other formats it reads | Stockfish, Viridithas and Monty binpacks; text `FEN \| score \| result` through `bullet-utils convert` | Its own `.vkd` / `.vkd.gz` self-play files and `.npz` Lichess shards |
| Point of view of the score | Text input from White's side; stored from the side to move's | Always from the side to move |

Vektr64's format stores the network's inputs directly, which is simple but twice the size of
bulletformat. bulletformat packs the board itself (which squares are occupied, plus four bits per
piece), and the trainer works out the inputs each time it reads a position.

## What bullet can do that Vektr64's trainer cannot (yet)

- **Input buckets keyed on the king's square.** Each group of king squares gets its own copy of the
  first layer, so a knight on f3 can mean something different with the king on g1 than with the
  king on c1. This is one of the biggest known strength gains after the basic design. It needs
  engine work as well: the inputs depend on the king's square, and when the king moves to
  another bucket, that side of the hidden layer has to be recomputed from scratch.
- **Output buckets.** Several output layers, chosen by how much material is left, so an endgame is
  judged by different weights than a middlegame. This is cheaper in the engine than input buckets.
- **More layers.** Small dense layers after the first. Strong engines use them; they cost speed.
- **Ready-made data loaders** for the big public datasets.

None of these is out of reach for PyTorch. They are a few dozen lines each in `model.py` and
`features.py`. bullet's advantage is that they are already written and tuned, and that it is fast.

## What Vektr64's trainer has that bullet does not

- **Positions with no result**, as described above.
- **A time budget**: "train for 180 minutes" maps straight onto what a rented pod costs.
- **A check of the engine against the trainer.** `net.check` holds the trainer's integer
  evaluation of a fixed set of positions. The engine refuses a network whose scores differ, so a
  wrong conversion can never reach the bot.
- **Being part of the loop**: shards in, a network out, then straight into the gate.
- **Written for this project.** That is part of what "written from scratch" means in the README.

## Summary

The two are close relatives. The network is the same, the training target is nearly the same, and
so are the settings. bullet is faster, streams its data, and has buckets and deeper networks
ready to use. Vektr64's trainer is smaller, fits the project's own data (including positions with
no result), and is its own. The way to find out whether bullet makes a *stronger* network is the
gate, which is what the plan's parity test does.
