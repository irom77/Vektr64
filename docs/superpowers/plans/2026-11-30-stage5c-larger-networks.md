# Stage 5c: Larger Networks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A network with a wider hidden layer can be trained, built into the engine and gated against the champion with the same commands as any other network, and automatic rounds keep training whatever width the champion has.

**Architecture:** The width of the hidden layer stops being a number written in three places. The network file already carries it in its header; the engine now takes it from the compiled-in network file at build time (a `build.rs` that writes the constant), so the engine's arrays stay fixed-size and the search is unchanged, and any engine commit builds with a network of any allowed width. The trainer takes the width as an argument (`--hidden`, default 128). `vektr-ops train` and `burst` pass it through; an automatic round reads the width from the champion's network and trains the same.

**Tech Stack:** Rust (`engine/`, only dependency `cozy-chess`, `build.rs` uses the standard library only); Python 3.12, `uv`, numpy, PyTorch (`trainer/`); typer, pytest (`ops/`); bash (`deploy/burst.sh`).

**Spec:** `docs/superpowers/specs/2026-11-27-vektr64-design.md` ("The engine": Evaluation, stage 2, "Size grows only when a bigger network passes the gate at equal time"; "What a version is": "A network with a new shape is therefore always promoted with the engine build that can read it"; build order item 5).

**Scope:** Third and last of the Stage 5 plans. This plan is code and documentation only: it trains nothing and spends nothing. Training a wider network is a burst the owner starts by hand afterwards, following the runbook section this plan adds.

**Calls made here, the builder's under the spec:**

- Only the width changes. The inputs (768), the two perspectives, the single output and the file format (VKNN version 1) stay. King buckets, output buckets and extra layers are not in this plan.
- Allowed widths: multiples of 16 from 16 to 1024. Sixteen because the AVX2 loop takes 16 values at a time; 1024 because the 32-bit lanes of that loop hold `2 * 255 * 255 * 127 * (width / 8)`, which stays below 2^31 up to 1024.
- The gate already plays at equal time and records the candidate's speed ratio, and the box's switch already expects that ratio, so a slower, wider network needs no change there.

## Global Constraints

- **The search and the evaluation of the current network do not change.** After every engine task, `(cd engine && cargo run --release -q -- bench)` prints `384416 nodes …` (the `docs/bench.md` value for the tuned parameters with network `d68bb16d42047a19`). If `engine/nets/default.vknn` or `engine/params/search.txt` has changed since this plan was written, the implementer records the node count before starting and that number is the invariant.
- `engine/nets/default.vknn` and `engine/nets/default.check` are not changed by any task.
- A seeded random network of width 128 is byte-for-byte what it was: `random_net(seed)` draws in the same order.
- The engine and the trainer's reference evaluation agree exactly on every check position, at every allowed width.
- Allowed widths, in the trainer and in the engine's build: multiples of 16, 16 to 1024 inclusive. Anything else is refused with a message that names the width.
- No new crates; no new Python dependencies.
- Secrets live only in the git-ignored `.env`; never read, printed, logged or committed. No task contacts RunPod, Hugging Face or Lichess; tests use fakes.
- No task starts a burst. Spending money needs the owner's go-ahead each time.
- Test commands, all passing, no warnings (`cargo build --release` prints none either):
  `(cd engine && timeout -s KILL 550 cargo test --release)`,
  `(cd trainer && ulimit -v 6000000; timeout -s KILL 280 uv run pytest -q -p no:cacheprovider)`,
  `(ulimit -v 6000000; timeout -s KILL 280 uv run --project ops pytest ops/tests -q -p no:cacheprovider)`.
- Work on branch `stage5c-larger-networks`. Commit messages end with `Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>`.

## Review Focus

1. **A sum that no longer fits.** At width 128 the largest possible output sum is 2,114,092,800, just inside 32 bits; at 256 it is twice that. The engine must add in 64 bits where the reference does, or a saturated position scores differently in the engine and the trainer. (Task 1 test `a_saturated_network_scores_as_the_reference_does`; Task 4 runs it at width 256.)
2. **A network of the wrong width handed to a finished binary** (UCI `EvalFile`, or a file cut short). It is an error with a message, never a panic and never a wrong evaluation. (Task 1 keeps `bad_network_bytes_are_errors_not_panics` and adds the doubled-width case.)
3. **A build whose network file is missing, damaged or of a width that is not allowed.** The build fails with one line saying why, so `builds/<id>.failed` and a failed round carry the reason. (Task 1 Step 6.)
4. **A training run resumed with a different width.** The run stops with a message naming both widths; it neither restarts from nothing nor dies inside PyTorch's shape error. (Task 2 test.)
5. **An automatic round after the width has changed.** It trains the champion's width. When the champion's network cannot be read, no round starts and no pod is rented. (Task 3 tests.)

---

### Task 1: The engine takes the width from its network file

**Files:**
- Create: `engine/build.rs`
- Modify: `engine/src/nnue.rs`, `engine/tests/nnue.rs`

**Interfaces:**
- Produces: `vektr::nnue::HIDDEN: usize`, still a `pub const`, now generated. `build.rs` reads `nets/default.vknn`, checks the magic `VKNN`, version 1, the width (bytes 8..12, little-endian u32) against the allowed widths and the file length against `12 + 768*w*2 + w*2 + 2*w*2 + 4`, and writes `$OUT_DIR/net_shape.rs` holding `pub const HIDDEN: usize = <w>;`. It prints `cargo:rerun-if-changed=nets/default.vknn` and `cargo:rerun-if-changed=build.rs`.
- `Network::from_bytes` is unchanged in behaviour: a file whose width is not `HIDDEN` is an `Err`.

- [ ] **Step 1: Record the invariant.** Run `(cd engine && cargo run --release -q -- bench)`; expected `384416 nodes …`.

- [ ] **Step 2: Write the failing tests** in `engine/tests/nnue.rs`.

In `bad_network_bytes_are_errors_not_panics`, replace the two places that write 128 or 256 as literals: the "hidden 256" case becomes a header of `(2 * HIDDEN) as u32` named `"doubled width"`, and the output-weight offset becomes `12 + 768 * HIDDEN * 2 + HIDDEN * 2`.

Add:

```rust
/// Bytes of a network whose every hidden unit saturates: zero feature weights, bias 255,
/// output weights 127, output bias 0.
fn saturated_bytes() -> Vec<u8> {
    let mut b = Vec::new();
    b.extend_from_slice(b"VKNN");
    b.extend_from_slice(&1u32.to_le_bytes());
    b.extend_from_slice(&(HIDDEN as u32).to_le_bytes());
    b.extend(std::iter::repeat(0u8).take(768 * HIDDEN * 2));
    for _ in 0..HIDDEN { b.extend_from_slice(&255i16.to_le_bytes()); }
    for _ in 0..2 * HIDDEN { b.extend_from_slice(&127i16.to_le_bytes()); }
    b.extend_from_slice(&0i32.to_le_bytes());
    b
}

#[test]
fn a_saturated_network_scores_as_the_reference_does() {
    let net = Network::from_bytes(&saturated_bytes()).unwrap();
    let sum = 2 * HIDDEN as i64 * 255 * 255 * 127;
    let want = ((sum / 255) * 400 / (255 * 64)).clamp(-20000, 20000) as i32;
    let acc = Accumulator::refresh(&net, &Board::default());
    for stm in [Color::White, Color::Black] {
        assert_eq!(net.evaluate(&acc, stm), want);
        assert_eq!(net.evaluate_scalar(&acc, stm), want);
    }
}

#[test]
fn the_width_is_the_embedded_network_s() {
    let header = u32::from_le_bytes(DEFAULT_NET[8..12].try_into().unwrap()) as usize;
    assert_eq!(HIDDEN, header);
    assert_eq!(HIDDEN % 16, 0);
}
```

- [ ] **Step 3: Run** `(cd engine && timeout -s KILL 550 cargo test --release --test nnue)`. Expected: compiles and passes at width 128 (the saturated sum still fits in 32 bits there); the tests pin the behaviour for Step 5 and for Task 4, where the same test runs at width 256.

- [ ] **Step 4: Write `engine/build.rs`** as described under Interfaces. Every failure is a `panic!` with one line: `nets/default.vknn: <reason>` (cannot be read; not a VKNN file; unsupported version N; width N is not a multiple of 16 between 16 and 1024; length N, expected M).

- [ ] **Step 5: Change `engine/src/nnue.rs`.**
  - Replace `pub const HIDDEN: usize = 128;` with `include!(concat!(env!("OUT_DIR"), "/net_shape.rs"));`.
  - `evaluate_scalar` adds into an `i64`; `evaluate_avx2` keeps its 32-bit lanes and adds the eight lanes as `i64`; `finish` takes `i64`. Add `const _: () = assert!(HIDDEN % 16 == 0 && HIDDEN >= 16 && HIDDEN <= 1024);` beside the constants, with a one-line comment giving the lane bound from "Calls made here".

- [ ] **Step 6: Verify.**
  - `(cd engine && timeout -s KILL 550 cargo test --release)`: all pass, no warnings.
  - `(cd engine && cargo run --release -q -- bench)`: `384416 nodes …`.
  - Damaged file gives a clear build error, in a scratch copy so the repo is untouched:
    ```bash
    t=$(mktemp -d) && mkdir "$t/engine" && cp -r engine/build.rs engine/Cargo.toml engine/Cargo.lock engine/src engine/nets engine/params "$t/engine/"
    head -c 100 engine/nets/default.vknn > "$t/engine/nets/default.vknn"
    (cd "$t/engine" && cargo build --release 2>&1 | grep "nets/default.vknn: length 100, expected 197392")
    rm -rf "$t"
    ```
    Expected: the grep prints the line.

- [ ] **Step 7: Commit** `engine/build.rs`, `engine/src/nnue.rs`, `engine/tests/nnue.rs`: "engine: hidden width comes from the compiled-in network".

---

### Task 2: The trainer trains any allowed width

**Files:**
- Modify: `trainer/src/vektr_trainer/features.py`, `vknn.py`, `model.py`, `train.py`
- Test: `trainer/tests/test_vknn.py`, `test_model.py`, `test_train.py`

**Interfaces (produced, used by Task 3 and Task 4):**
- `features.DEFAULT_HIDDEN = 128` replaces `features.HIDDEN`.
- `vknn.valid_hidden(hidden: int) -> bool`: multiple of 16, 16 to 1024.
- `vknn.file_size(hidden: int) -> int`; `vknn.FILE_SIZE` is removed.
- `QNet.hidden` (property): `len(ft_b)`. `write` takes the width from the network and raises `ValueError("unsupported hidden size N")` for a width that is not allowed or arrays whose shapes disagree (`ft_w` is `(768, h)`, `out_w` is `(2h,)`). `read` takes the width from the header, with the same error, then checks the length against `file_size`.
- `vknn.random_net(seed: int, hidden: int = DEFAULT_HIDDEN) -> QNet`; the command `python -m vektr_trainer.vknn random --seed N --out DIR [--hidden H]`.
- `vknn.evaluate(net, fen)` uses `net.hidden`.
- `model.Net(hidden: int = DEFAULT_HIDDEN)`.
- `train.Config.hidden: int = DEFAULT_HIDDEN`; `python -m vektr_trainer.train … [--hidden H]`. `run.json` carries it under `config` (it already dumps the config).
- Resuming: when `checkpoint.pt` holds a model of another width (`state["model"]["ft_bias"].shape[0]`), `train` raises `ValueError("checkpoint <path> has hidden size A, this run asks for B")` before loading it. The data fingerprint is not changed, so existing checkpoints still resume.

- [ ] **Step 1: Write the failing tests.**

`test_vknn.py`:

```python
@pytest.mark.parametrize("hidden", [16, 128, 256, 1024])
def test_round_trip_at_each_width(tmp_path, hidden):
    net = random_net(3, hidden)
    write(tmp_path / "n.vknn", net)
    assert (tmp_path / "n.vknn").stat().st_size == file_size(hidden) == 12 + 768 * hidden * 2 + hidden * 6 + 4
    back = read(tmp_path / "n.vknn")
    assert back.hidden == hidden and (back.ft_w == net.ft_w).all() and (back.out_w == net.out_w).all()


def test_default_width_file_is_what_it_was(tmp_path):
    write(tmp_path / "n.vknn", random_net(3))
    assert file_size(128) == 197_392
    assert net_hash(tmp_path / "n.vknn") == "<hash printed by the same two lines before this task's changes>"


@pytest.mark.parametrize("hidden", [0, 8, 100, 1040])
def test_widths_that_are_not_allowed_are_refused(tmp_path, hidden):
    assert not valid_hidden(hidden)
    with pytest.raises(ValueError, match=f"unsupported hidden size {hidden}"):
        random_net(1, hidden)


def test_saturated_network_matches_the_engine_formula():
    h = 256
    net = QNet(np.zeros((768, h), np.int16), np.full(h, 255, np.int16), np.full(2 * h, 127, np.int16), 0)
    start = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert evaluate(net, start) == (2 * h * 255 * 127) * 400 // (255 * 64)
```

The implementer fills the hash in `test_default_width_file_is_what_it_was` by running `random_net(3)` + `write` + `net_hash` on the unchanged code first. In `test_read_rejects_bad_files`, the `"hidden"` damage writes 100 (not allowed) and a new damage `"other width"` writes 256 into the header of a 128 file (allowed width, wrong length); both raise `ValueError`.

`test_model.py`:

```python
def test_a_wider_model_quantises_to_a_wider_network():
    torch.manual_seed(0)
    net = Net(256)
    net.clip_()
    q = quantise(net)
    assert q.hidden == 256 and q.ft_w.shape == (768, 256) and q.out_w.shape == (512,)
    fen = check_fens()[0]
    idx, stm = fen_features(fen)
    x = torch.tensor([idx + [EMPTY] * (32 - len(idx))])
    assert abs(net(x, torch.tensor([stm])).item() * 400 - evaluate(q, fen)) <= 8
```

`test_train.py` (reuse the file's existing small-shard helper and fake clock):

```python
def test_training_at_another_width_writes_that_width(tmp_path):
    # train for a few steps with Config(minutes=..., hidden=32) on the helper's tiny shard
    info = train(shards, out, Config(minutes=..., hidden=32), device="cpu", clock=...)
    assert vknn.read(out / "net.vknn").hidden == 32 and info["config"]["hidden"] == 32
    assert all(vknn.evaluate(vknn.read(out / "net.vknn"), fen) == cp for fen, cp in vknn.read_check(out / "net.check"))


def test_resuming_with_another_width_is_refused(tmp_path):
    # one run with hidden=32 leaves checkpoint.pt; a second with hidden=64 in the same out directory
    with pytest.raises(ValueError, match="has hidden size 32, this run asks for 64"):
        train(shards, out, Config(minutes=..., hidden=64), device="cpu", clock=...)


def test_the_command_line_takes_the_width(tmp_path, monkeypatch):
    # monkeypatch train.train to capture its Config; main(["--shards", s, "--out", o, "--minutes", "1", "--hidden", "256"])
    assert seen.hidden == 256
```

- [ ] **Step 2: Run** the trainer tests. Expected: the new tests fail on the missing names and arguments.

- [ ] **Step 3: Implement** the interfaces above. `random_net` validates the width first, then draws `ft_w`, `ft_b`, `out_w`, `out_b` in the order it does now. Update the two size comments on `QNet`.

- [ ] **Step 4: Run** the trainer tests: all pass. Then confirm the committed default network is still what the trainer would write: `uv run --project trainer python -c "from vektr_trainer import vknn; n = vknn.read('engine/nets/default.vknn'); print(n.hidden, all(vknn.evaluate(n, f) == cp for f, cp in vknn.read_check('engine/nets/default.check')))"` prints `128 True`.

- [ ] **Step 5: Commit**: "trainer: hidden width is an argument".

---

### Task 3: Ops passes the width through, and rounds keep the champion's

**Files:**
- Modify: `ops/src/vektr_ops/training.py`, `burst.py`, `builds.py`, `rounds.py`, `cli.py`, `deploy/burst.sh`
- Test: `ops/tests/test_training.py`, `test_burst.py`, `test_builds.py`, `test_rounds.py`, `test_cli.py`

**Interfaces:**
- Consumes (Task 2): the trainer's `--hidden H`.
- `builds.net_hidden(data: bytes) -> int | None`: the width in a VKNN header (magic checked, at least 12 bytes), else `None`. Ops does not import the trainer.
- `builds.version_hidden(store: Store, root: Path, version: Version) -> int | None`: for `net_source == "store"`, from `nets:nets/<net>.vknn`; otherwise from `git show <engine_commit>:engine/nets/default.vknn`. `None` when the file is absent or unreadable.
- `training.run_training(..., hidden: int | None = None)`: adds `"--hidden", str(hidden)` to the trainer command when given.
- `burst.pod_body(run, commit, minutes, hf_token, gpu, cloud="SECURE", hidden: int | None = None)`: adds `"VEKTR_HIDDEN": str(hidden)` to `env` when given; absent otherwise.
- `deploy/burst.sh`: both `vektr-ops train` lines gain `${VEKTR_HIDDEN:+--hidden "$VEKTR_HIDDEN"}`.
- CLI: `vektr-ops train --hidden H` and `vektr-ops burst --hidden H` (the local form passes `VEKTR_HIDDEN` in the environment). A width that is not a multiple of 16 from 16 to 1024 exits 2 with `error: --hidden must be a multiple of 16 from 16 to 1024` before anything is rented.
- Rounds: a new round records `"hidden": <champion's width>`; `train_with_pod` passes `round.get("hidden")` to `pod_body`. `not_due`'s caller gains one reason, checked last (after the cap, so it costs a store read only when a round would otherwise start): `"the champion's network cannot be read"`. `rounds._start` and `rounds.why_not` take `root`.

- [ ] **Step 1: Write the failing tests.**

```python
# test_builds.py
def test_net_hidden_reads_the_header():
    assert net_hidden(b"VKNN" + (1).to_bytes(4, "little") + (256).to_bytes(4, "little") + b"\0" * 8) == 256
    assert net_hidden(b"XXXX" + b"\0" * 20) is None and net_hidden(b"VKNN") is None

def test_version_hidden_for_a_store_network_and_a_committed_one(tmp_path):
    # store version: fake store holding nets/<net>.vknn with a 256 header -> 256; missing file -> None
    # committed version: a git repo in tmp_path with engine/nets/default.vknn (128 header) -> 128;
    # a commit without that file -> None

# test_training.py
def test_the_width_reaches_the_trainer_command(...):
    # run_training(..., hidden=256) with the file's fake `start`: the captured command ends
    # with "--hidden", "256"; without hidden the command has no "--hidden"

# test_burst.py
def test_pod_body_carries_the_width_only_when_given():
    assert pod_body("r1", "abc", 45, "t", GPUS[0], hidden=256)["env"]["VEKTR_HIDDEN"] == "256"
    assert "VEKTR_HIDDEN" not in pod_body("r1", "abc", 45, "t", GPUS[0])["env"]

def test_burst_script_passes_the_width():
    text = (REPO / "deploy" / "burst.sh").read_text()
    assert text.count('${VEKTR_HIDDEN:+--hidden "$VEKTR_HIDDEN"}') == 2

# test_rounds.py (with the file's existing fakes; version_hidden monkeypatched)
def test_a_new_round_records_and_trains_the_champion_s_width(...):
    # version_hidden -> 256: the saved round has hidden == 256 and the pod body env has VEKTR_HIDDEN == "256"

def test_no_round_when_the_champion_s_network_cannot_be_read(...):
    # version_hidden -> None, everything else due: step returns
    # "no round: the champion's network cannot be read", no round file, no create_pod call, no ledger entry

def test_a_round_written_before_this_change_still_trains(...):
    # an open round dict without "hidden", attempts 1, no pod listed: the retry's pod body has no VEKTR_HIDDEN

# test_cli.py
def test_burst_refuses_a_width_that_is_not_allowed(...):
    # `burst --minutes 1 --hidden 100` exits 2 with the message; the fake api saw no call
def test_train_passes_the_width(...):
    # `train --run r --minutes 1 --hidden 256` calls run_training with hidden=256
```

- [ ] **Step 2: Run** the ops tests. Expected: the new tests fail on missing names and arguments.

- [ ] **Step 3: Implement** the interfaces above.

- [ ] **Step 4: Run** the ops tests: all pass. `bash -n deploy/burst.sh` prints nothing.

- [ ] **Step 5: Commit**: "ops: train and burst take --hidden; rounds train the champion's width".

---

### Task 4: End-to-end proof at width 256, and the runbook

**Files:**
- Create: `ops/tests/test_wide_build.py`
- Modify: `docs/runbook.md`, `docs/bench.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: `builds.compile_into(root, commit, scratch, overlay)`, `builds.netcheck(binary)`, `builds.bench_nps(binary)` (existing); the trainer's `random` command with `--hidden` (Task 2); the engine's `build.rs` (Task 1).

- [ ] **Step 1: Write the slow test** `ops/tests/test_wide_build.py`, marked `@pytest.mark.slow` (the marker exists; slow tests are deselected by default):

```python
@pytest.mark.slow
@pytest.mark.parametrize("hidden", [256, 512])
def test_the_engine_builds_and_agrees_with_the_trainer_at_a_wider_network(tmp_path, hidden):
    # 1. write a seeded random network and its check file of this width with
    #    `uv run --project trainer python -m vektr_trainer.vknn random --seed 9 --hidden <hidden> --out <tmp>/net`
    # 2. compile_into(REPO, "HEAD", tmp_path / "scratch", overlay=(net bytes, check bytes))
    # 3. the binary at scratch/engine/target/release/vektr: netcheck(binary) is True,
    #    and `vektr bench 6` exits 0 and its last line matches builds.BENCH
    # 4. in scratch/engine: `cargo test --release --test nnue` exits 0
    #    (simd equals scalar, the saturated network, bad bytes: all at this width)
```

Step 4 inside the test is what makes Review Focus item 1 bite: at width 256 the saturated sum does not fit in 32 bits.

- [ ] **Step 2: Run** `(uv run --project ops pytest ops/tests/test_wide_build.py -m slow -q -p no:cacheprovider)` with this branch's commits in `HEAD`. Expected: 2 passed (a few minutes: two engine builds and two test builds). Record in the task report the bench speed of the 256 and 512 builds beside the current build's (`vektr bench 6` on each), as a first idea of the speed cost; random weights, so the node counts mean nothing.

- [ ] **Step 3: Runbook.** Add a section "Larger networks" after "Tuning the numbers" in `docs/runbook.md`, in the document's plain style, covering:
  - What a wider network is and what it costs: the engine evaluates more slowly, so it must be better per position by more than it loses in depth; the gate plays at equal time and settles it.
  - Allowed widths; try 256 first, 512 only after 256 has been promoted.
  - The procedure, which is "Training a network" steps 2 to 6 with one extra word: `vektr-ops burst --minutes 45 --hidden 256 --run h256-<date>`, then `install-net`, branch, commit the two network files with a `docs/bench.md` row, push, `vektr-ops gate <branch>`. The burst is a spend: the owner's go-ahead each time; worst case at the default price cap is $0.65 for 45 minutes and $1.10 for 90.
  - A wider network has more to learn: if 256 is rejected after 45 minutes, the next try is `--minutes 90` on the same data before giving up on the width. Record every try in `docs/bench.md`, rejected ones too.
  - After a promotion: automatic rounds train the champion's width by themselves; the self-play count starts again for the new network; the box's switch expects the slowdown the gate measured.
  - Going back: `vektr-ops rollback` returns to the previous champion and its width, with no other step.
  - `uv run --project ops pytest ops/tests/test_wide_build.py -m slow` as the check to run after any change to `engine/src/nnue.rs` or `engine/build.rs`.

- [ ] **Step 4: Other documents.**
  - `docs/bench.md`: one sentence under the bench table's introduction: rows name the hidden width when it is not 128.
  - `CLAUDE.md`: in the `engine/` line, add "The hidden width of the network is read from `engine/nets/default.vknn` at build time."

- [ ] **Step 5: Run all three test commands** from Global Constraints, and the bench: `384416 nodes …`.

- [ ] **Step 6: Commit**: "stage 5c: wide-network build test and runbook".
