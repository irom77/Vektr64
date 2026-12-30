# A1.6C.5 · Engine compatibility and throughput

## Results on December 22, 2026

**Keep QB 64 as the default.** Both higher scales work and preserve the
[simulated accuracy results](README.md). Neither met the proposed maximum
2% median search slowdown on this machine. The benchmark measures speed
only. It gives no Elo estimate.

All 105,000 scores matched across the scalar evaluator, AVX2 and the
simulator. All seven QB 64 exports were byte-identical to their originals.
The current QB 64 path reproduced the prior engine's search signatures
and node counts, with a median NPS change of −0.61% against that binary.

| Scale | Evaluation rate vs current 64 | Search NPS vs current 64 | Middle 50% of NPS changes | Search NPS vs prior engine |
|---|---:|---:|---:|---:|
| 64 | — | — | — | −0.61% |
| 512 | −16.59% | −4.10% | −8.78% to +0.80% | −3.44% |
| 1024 | −15.89% | −2.86% | −7.13% to +2.11% | −3.16% |

| Checkpoint | QB 64 MNPS | QB 512 MNPS | QB 1024 MNPS | Paired change at 512 | Paired change at 1024 |
|---|---:|---:|---:|---:|---:|
| B0 | 2.697 | 2.559 | 2.622 | −4.59% | −4.52% |
| B8 | 2.634 | 2.456 | 2.679 | −3.39% | +0.29% |
| B9-targeted | 2.344 | 2.305 | 2.034 | −4.46% | −3.09% |

MNPS is the median of individual search rates in millions of nodes per
second. Paired changes compare rates within rounds before taking the median,
so dividing the displayed medians gives a different estimate. The wide
paths share the same dot product. Variation between rounds is large
relative to their difference. A speed ranking between 512 and 1024 is
inconclusive. Repeat on the intended playing hardware before considering
any change to the default.

An earlier prototype widened sums after every 256 terms. Its 20-round
median search changes were −2.67% and −2.71% against its own QB 64 path.
The final implementation checks a bound once at load time and avoids
those repeated conversions. The two runs used different binaries at
different times. They do not establish a speedup from this change.

## Measurement design

The [raw report](benchmark.json) includes all sampled timings and binary
and export hashes. Tests ran on one logical CPU (2) of an Intel Core Ultra
7 155H with AVX2. The same compiler and release profile built the reference
and experimental binaries. Each case ran once for warmup and then 20 times
with a seeded shuffle every four rounds and a rotation within each block.
Cases include the prior QB 64 binary and the three current scales. B0, B8
and B9-targeted were timed in separate groups. Each sample used a new process.

- Evaluation throughput uses the four built-in bench positions with refreshed
  accumulators held in memory, 40,000 warmup calls and two million timed calls.
  This measures the hot evaluation loop. It excludes feature updates and loading.
- Search throughput uses the same four positions, one thread, a fresh 16 MiB
  hash table per position and a 150,000-node limit per position. The harness
  records actual nodes because search polls the limit periodically. Timers
  exclude searcher creation. The evaluations affect the search tree, so NPS
  reflects both the arithmetic and changes to the positions searched.
- Relative changes use the median of within-round ratios, with each checkpoint
  contributing 20 samples to the pooled result. Quartiles describe variation
  in these samples. They are not confidence intervals. Search signatures
  (depth, score, best move) and node totals must repeat for each case. The
  prior and current QB 64 signatures and node totals must agree.
- All seven archived checkpoints were exported at each scale. The harness
  checks dispatched and scalar scores against each other and the A1.6C
  simulation on 5,000 validation positions per export. Both wider B0 networks
  also passed 256 Python reference checks each in isolated embedded builds.

## Compatibility

The engine accepts the original VKNN v1 files with implicit QB 64. VKNN v2
adds a four-byte little-endian unsigned QB after the hidden width, at offset
12. Only 512 and 1024 are valid in v2. Both versions use QA 255, a 400 cp
scale, signed 16-bit weights and a signed 32-bit output bias. The output
weight limit is twice QB minus one. At width 512 the file grows from 789,520
to 789,524 bytes. The accumulator and weight arrays retain their original
sizes. The engine aligns the output weights to 32 bytes and caches a scale
and correction per network.

The build script and runtime loader share the header parser. Runtime width
must still match the embedded network. The trainer accepts the new files as
warm starts. Use `model.quantise(net, qb=512)` or `qb=1024` and `vknn.write`
to export explicitly. The default stays at 64. Older engines reject v2.
The existing UCI EvalFile option accepts matching networks in either format.

### Arithmetic

The legacy SIMD loop multiplies a clipped activation by a small weight
before multiplying by the activation again. Wide weights exceed that first
signed 16-bit product. The new AVX2 loop first squares the activation,
which lies between 0 and 255. Flipping bit 15 represents that square minus
32,768 as a signed 16-bit value. At load time the engine sums the absolute
weights feeding each of eight SIMD lanes across both halves. Any lane above
65,535 triggers the scalar fallback for the whole network. Otherwise every
partial sum fits signed 32 bits because 32,768 × 65,535 = 2,147,450,880.
The final reduction widens to 64 bits and restores 32,768 times the sum of
the weights before division. The largest lane weight sum across the 14 wide
exports was 44,660.

The scalar path sums two products at a time in 32 bits, bounded by
2 × 65,025 × 2,047. Full dot products use 64 bits for at most 2,048 terms.
Both paths truncate signed divisions toward zero and clamp to ±20,000 cp.
The feature transformer and incremental updates are unchanged.

## Reproduce locally

Use a Linux development machine with the A1.6B checkpoints and validation
arrays. The [precision sweep](README.md) produces the per-position scores.
The benchmark verifies every export before timing it. Run from the project root.

```sh
(cd engine && cargo build --release --bin vektr --example precision)
mkdir -p state/a16c/bench
export OMP_NUM_THREADS=3 OPENBLAS_NUM_THREADS=1
uv run --project trainer python regression/endpoints/a16c/sweep.py --scores state/a16c/scores.npz > state/a16c/recheck.json
uv run --project trainer python regression/endpoints/a16c/benchmark.py --cpu 2 --rounds 20 > state/a16c/bench/results.json
```

Choose an available logical CPU. For the additional comparison to the prior
engine, pass `--before state/a16c/bench/before`. This optional binary is the
same example compiled with the pre-C.5 engine. Without it the comparison
uses the current engine's QB 64 path. The private exports stay under
`state/a16c/bench/`. No deployment, training or remote services are involved.
