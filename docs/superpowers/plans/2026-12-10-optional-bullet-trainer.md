# Optional: Training Networks with bullet — Implementation Plan

> **Optional.** Nothing depends on this plan. It is worth doing only if the owner wants faster
> training, or input buckets, output buckets or deeper networks without writing them in PyTorch. The
> comparison behind it is in [docs/trainer-vs-bullet.md](../../trainer-vs-bullet.md).

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `vektr-ops train --trainer bullet` trains a network with [bullet](https://github.com/jw1912/bullet)
on the same pinned shards, and writes the same `net.vknn`, `net.check` and `run.json` as the
PyTorch trainer. The gate can then decide on evidence whether bullet networks are at least as strong.

**Architecture:** The seam is the trainer command that `vektr-ops train`
(`ops/src/vektr_ops/training.py`) starts. Today that is
`python -m vektr_trainer.train --shards DIR --out DIR --minutes N --hidden H`, which leaves
`checkpoint.pt`, `net.vknn`, `net.check` and `run.json` in `--out`. The new path works in three
steps, all behind the same command:
1. Convert the shards to bulletformat (Python, in `trainer/`).
2. Run a small Rust binary built on bullet (`trainer-bullet/`).
3. Convert bullet's quantised network to VKNN (Python, in `trainer/`).

The engine, the network file format, the gate, the sync and the box do not change. The PyTorch
trainer stays the default until Task 7.

**Tech Stack:** Rust with `bullet_lib` pinned to one commit (new crate `trainer-bullet/`, outside
`engine/`); Python 3.12, numpy (`trainer/`); typer, pytest (`ops/`); bash (`deploy/burst.sh`).

**Scope:** Tasks 1–5 are code and documentation only, and spend nothing. Task 6 rents pods and
needs the owner's go-ahead. Task 7 is a decision for the owner. Buckets and extra layers are **not**
in this plan: they also need engine work (a VKNN version 2, inputs that depend on the king's square,
a recompute when the king changes bucket). They come after this plan, and only if it ends in "switch".

**Calls made here, open to the owner:**

- **Positions without a result.** bulletformat has no "unknown" result, but the 30 million Lichess
  positions have none (`result = 255`). The plan's default is to leave them out of bullet runs
  (`--lichess skip`). It also offers `--lichess draw`, which stores them as draws, as an
  experiment. A per-position weight inside bullet would be exact, but it means a custom data loader,
  and is left out unless Task 6 shows the Lichess positions matter.
- **Conversion happens in Python**, reusing `prep.read_shard` and `records.read_records`. Rust
  converts only through bullet's own tools, which are used as the reference in tests.
- **The time budget** is met by timing one superbatch and setting the number of superbatches from
  it. If the run then goes over, the existing pod time limit still stops it, and the last saved
  superbatch is used.
- **Attribution.** bullet is MIT-licensed. If bullet becomes the default, the README says the
  networks are trained with bullet, and "written from scratch" refers to the engine.

## Global Constraints

- The PyTorch trainer and its tests are unchanged, and it stays the default for `vektr-ops train`
  and automatic rounds until the owner decides otherwise in Task 7.
- `engine/`, `engine/nets/default.vknn` and the VKNN format are not changed.
- A VKNN made from a bullet network passes `vknn.read`, and the engine accepts its `net.check`.
  Its scores on the check positions equal bullet's own quantised inference exactly.
- `bullet_lib` is pinned to one commit in `trainer-bullet/Cargo.toml`. No other new dependencies
  in `trainer/` or `ops/`.
- Secrets live only in the git-ignored `.env`; never read, printed, logged or committed. No task
  before Task 6 contacts RunPod, Hugging Face or Lichess; tests use fakes.
- Test commands, all passing:
  `(cd trainer && ulimit -v 6000000; timeout -s KILL 280 uv run pytest -q -p no:cacheprovider)`,
  `(ulimit -v 6000000; timeout -s KILL 280 uv run --project ops pytest ops/tests -q -p no:cacheprovider)`,
  and `(cd trainer-bullet && cargo build --release)` on a machine with the GPU toolkit (Task 3).
- Work on branch `bullet-trainer`. Commit messages end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **The point of view of the score and the result.** Vektr64 stores both from the side to move's
   point of view. bullet's text input is from White's side, while bulletformat is stored from the side
   to move's. A sign mistake here trains a network that is confidently wrong only for one colour.
   (Task 2 golden tests with Black to move.)
2. **The order of the first layer's weights.** Vektr64's index is `colour × 384 + piece × 64 + square`,
   from White's side, and Black's view is `flip()`. If bullet's `Chess768` orders the inputs
   differently, the converter must reorder the weights. Otherwise the network is wrong and still
   loads. (Task 1 checks this, and Task 4 tests the scores.)
3. **Weights outside VKNN's limits** (±505 for the first layer, ±127 for the output weights). bullet's
   clipping should prevent them. The converter refuses such a network rather than clamping it.
4. **A resumed pod.** The run restarts on the same pinned shards and continues from bullet's last
   checkpoint, never from nothing.

---

### Task 1: Pin bullet and check the facts the plan relies on

**Files:**
- Modify: `docs/trainer-vs-bullet.md` (record the findings and remove the *(unverified)* marks)

- [ ] **Step 1:** Choose a bullet commit and record its hash.
- [ ] **Step 2:** Read in its source, at that commit:
  - **(a)** the `Chess768` feature index, and how the opponent's perspective is formed. Is it the
    same as Vektr64's `flip()`: colours swapped, `square ^ 56`?
  - **(b)** the order in which `dual_perspective` joins the two halves: side to move first?
  - **(c)** the byte layout of the saved quantised network (`SavedFormat`):
    - the order of the layers
    - whether the first-layer weights are stored input by input or hidden unit by hidden unit
    - the integer type of the output bias, and whether `QA × QB` scaling can overflow i16
  - **(d)** the bulletformat `ChessBoard` layout and the encoding of the result (0/1/2 or 0/0.5/1).
  - **(e)** whether a CPU backend exists for small test runs, and what a CUDA build needs (`nvcc`
    and its version).
  - **(f)** how the time budget can be met: can training be stopped after a given superbatch,
    and does `end_superbatch` have to be known at the start?
- [ ] **Step 3: Decision point.** If (a)–(d) make a converter impractical, stop here and tell the
  owner. Otherwise write the findings into `docs/trainer-vs-bullet.md`.

### Task 2: Shards to bulletformat

**Files:**
- Create: `trainer/src/vektr_trainer/bulletformat.py`, `trainer/tests/test_bulletformat.py`

**Interfaces:**
- `to_bulletformat(features, stm, score, result) -> bytes`, numpy-vectorised.
- `convert(shards: Path, out: Path, lichess: Literal["skip", "draw"]) -> dict`, which returns the
  number of positions written and skipped.
- CLI: `python -m vektr_trainer.bulletformat --shards DIR --out FILE --lichess skip`.

- [ ] **Step 1: Failing tests.**
  - The starting position and three hand-made positions, one with Black to move and one with a
    lone king, must equal the bytes from `bullet-utils convert` on their text lines. Generate these
    once into `trainer/tests/data/` and record how in the test's docstring.
  - A record with `result = 255` is skipped with `--lichess skip` and written as a draw with
    `--lichess draw`.
  - The score is clipped to bulletformat's range.
- [ ] **Step 2:** Implement. Rebuild the board from the 32 white-view features. Put the score and
  result into bulletformat's point of view. Write the positions in large chunks so 90 million fit in
  memory on the pod.
- [ ] **Step 3:** Tests pass. Commit.

### Task 3: The bullet trainer binary

**Files:**
- Create: `trainer-bullet/Cargo.toml`, `trainer-bullet/src/main.rs`, `trainer-bullet/README.md`
- Modify: `.gitignore` (`trainer-bullet/target/`)

**Interfaces:**
- `trainer-bullet --data FILE --out DIR --minutes N --hidden H [--superbatches S]`
- The network, from bullet's `simple.rs`:
  - `Chess768`, dual perspective, SCReLU, one output
  - QA 255, QB 64, scale 400
  - result weight 0.25 (`ConstantWDL { value: 0.25 }` in bullet's terms)
  - batch size 16,384
  - AdamW with bullet's default ±1.98 clipping
  - a learning rate from 0.001 falling to about 0.00001 over the run
- Saves into `DIR/checkpoints/`. Writes the quantised network to `DIR/quantised.bin`.
- Prints one JSON line at the end: superbatches, positions seen, elapsed seconds, final loss.

- [ ] **Step 1:** Write a crate with the CUDA feature on. On a machine without the toolkit, check
  only that it builds with the CPU backend, if Task 1 (e) found one. Otherwise check it builds on
  the pod in Task 6.
- [ ] **Step 2:** Meet the time budget. Time the first superbatch, then set the end to
  `floor(minutes × 60 / seconds per superbatch)` minus a margin of one superbatch.
- [ ] **Step 3:** Resume. If `DIR/checkpoints/` holds a checkpoint, continue from the latest one.
- [ ] **Step 4:** On a machine with a GPU, if one is available without renting, train for one
  minute on a converted 1-million-position shard. Commit.

### Task 4: bullet's network to VKNN

**Files:**
- Create: `trainer/src/vektr_trainer/from_bullet.py`, `trainer/tests/test_from_bullet.py`

**Interfaces:**
- `read_bullet(path: Path, hidden: int) -> QNet`, which reorders the weights as Task 1 (a)–(c) found.
- CLI: `python -m vektr_trainer.from_bullet --in quantised.bin --out DIR --hidden H`. It writes
  `net.vknn` and `net.check` with `vknn.write` and `vknn.write_check`.

- [ ] **Step 1: Failing tests.**
  - A hand-built bullet file of width 16, with a single non-zero weight per feature, maps each
    weight to the right place in the VKNN.
  - A weight outside ±505 or ±127 is refused, with a message naming it.
  - Golden test: a small bullet network from Task 3 is evaluated on `check_fens.txt` by bullet's
    own inference (record the numbers) and by `vknn.evaluate` after conversion. The two sets of
    scores are identical.
- [ ] **Step 2:** Implement. Tests pass. Commit.

### Task 5: Wire it into `vektr-ops train` and the pod

**Files:**
- Modify: `ops/src/vektr_ops/training.py`, `ops/src/vektr_ops/cli.py`, `deploy/burst.sh`,
  `ops/tests/test_training.py`, `docs/runbook.md`,
  `docs/hermes.md` (only if `status` or `run.json` change for the owner)

- [ ] **Step 1: Failing tests.**
  - `--trainer bullet` runs three commands in order: convert, `trainer-bullet`, `from_bullet`.
  - The checkpoint is uploaded and restored as one tar file of `checkpoints/`, at
    `runs/<run>/checkpoint.tar`.
  - `run.json` has the same keys as today, with `"trainer": "bullet"`, and `val_loss` is `null`.
  - `--trainer pytorch` (the default) runs exactly the same command as today.
  - `--no-lichess` leaves the Lichess shards out for either trainer. Task 6 needs it.
- [ ] **Step 2:** Implement the option in `vektr-ops train` and `vektr-ops burst`. In `burst.sh`,
  install Rust and build `trainer-bullet` only when `VEKTR_TRAINER=bullet`, and log the build time,
  because it is paid pod time.
- [ ] **Step 3:** Document the option in the runbook's training section and in its "All commands"
  table. Commit.

### Task 6: Parity test (spends money: owner's go-ahead first)

- [ ] **Step 1:** Ask the owner. This is two rounds, about $3–4.
- [ ] **Step 2:** On the same pinned shards and the champion's width, train two networks for 180
  minutes:
  - **A:** PyTorch on the self-play shards only, so both runs see the same positions. Today
    `vektr-ops train` always includes the Lichess shards. Task 5 adds `--no-lichess` for
    this.
  - **B:** bullet on the same positions.
- [ ] **Step 3:** Gate B against A, then the better one against the champion. Record:
  - positions per second
  - superbatches against epochs
  - the gate results
  - the cost

  in `docs/bench.md` and in `docs/trainer-vs-bullet.md`.

### Task 7: The owner decides

- **Switch:** make `bullet` the default for automatic rounds, update the README's "written from
  scratch" wording and credit bullet, and add a TODO item for input buckets (engine and VKNN v2).
- **Keep PyTorch:** leave the option in place for experiments, or remove it, and note the
  result in `docs/trainer-vs-bullet.md`.
- **Either way:** add the outcome to `TODO-archive.md`.
