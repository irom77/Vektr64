# Bench baselines

`vektr bench` searches four fixed positions to depth 8 with a fresh 16 MiB table each.
The node count is a fingerprint of the search: it must be identical on every machine
and changes only when search or evaluation changes. Speed (nps) depends on the machine.

A row is added each time a technique switch or a parameter set is promoted, with the node count
of that commit. Rows name the hidden width when it is not 128.

| Version | Change | Nodes | Laptop nps | Box nps |
|---|---|---|---|---|
| 0.1.0 (stage 1) | alpha-beta, quiescence, table, ordering, hand-written eval | 38,791,222 | 4.4–5.5M | 2.85M |
| 0.2.0 (stage 3) | NNUE evaluation, bootstrap network f4e77e4c4ed3f87f, not gated | 34,234,013 | 3.4–3.7M | not measured |
| 0.2.0 (stage 3) | first trained network 4a10db9d9f3f084c (run first-20261128: 45 minutes, 30M positions, validation loss 0.00932) | 27,251,534 | 4.6–4.7M | not measured |
| 0.2.0 (stage 4) | network d68bb16d42047a19 (run gen2-20261129: 45 minutes, 90M positions of which 60M self-play, validation loss 0.00826, not comparable with the row above) | 28,450,838 | 5.0–5.1M | not measured |
| 0.2.0 (stage 5b) | `pvs` switched on, same network | 20,890,392 | 4.4M | not measured |
| 0.2.0 (stage 5b) | `null_move` switched on as well, same network | 3,473,106 | 4.7M | not measured |
| 0.2.0 (stage 5b) | `lmr` switched on as well, same network | 457,651 | 3.9M (too short a run to time well) | not measured |
| 0.2.0 (stage 5b) | `see` switched on as well, same network | 333,798 | 3.1M (too short a run to time well) | not measured |
| 0.2.0 (stage 5b) | `aspiration` switched on as well, same network | 357,364 | 3.2M (too short a run to time well) | not measured |
| 0.2.0 (stage 5b) | values from the tuning run `first` (10,000 games), same network | 384,416 | 2.9M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | network 22cafe2caea3c04c, width 256 (run h256-20261130: 45 minutes, 90M positions, 40 passes over the data against 57 at width 128, validation loss 0.00803); gate: accepted after 800 games, +51 ±18 Elo | 304,960 | 2.7–2.9M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | network 95827163ddccf708, width 512 (run h512-20261201: 45 minutes on a faster GPU, 90M positions, 43 passes over the data, validation loss 0.00769); gate: rejected after 22,500 games, +0.6 ±3.5 Elo against the width-256 network; branch `net-h512`, not merged | 416,609 | 2.6–2.7M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | network 3fad99202ea0ef13, width 512 (run h512-180-20261201: 180 minutes on an RTX 4090, 90M positions, 259 passes over the data, validation loss 0.00762 against 0.00769 after 45 minutes); gate: accepted after 1,900 games, +24 ±11 Elo against the width-256 network | 333,770 | 2.6M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | network c9ee099b76bb0f48, width 512, from the first automatic round (run auto-20261204-1: 180 minutes on a GPU under $0.60/h, 90M positions including the newest 120 self-play shards, 168 passes over the data, validation loss 0.00722); gate: accepted after 800 games, +55 ±18 Elo against network 3fad99202ea0ef13 | 461,695 | 2.6M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | time-management values from the tuning run `tm2` (10,000 games at the full gate time control: `tm_divisor` 26, `tm_soft_pct` 53, `tm_hard_pct` 223), same network; gate: accepted after 1,500 games, +20 ±11 Elo. Fixed-depth bench is blind to time management, so the node count is unchanged | 461,695 | 2.7M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | threads and pondering, 1-thread search unchanged (commit 564e4f8) | 461,695 | not measured | not measured |
| 0.2.0 (stage 5c) | `rfp` (reverse futility pruning) switched on, same network; gate: accepted after 600 games, +60.8 ±17.7 Elo | 157,574 | 0.7M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `lmp` (late move pruning) switched on as well, same network; gate: rejected after 400 games, -82.3 ±24.4 Elo, switched back off | 62,725 | 1.3M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `futility` (futility pruning) switched on, with `rfp`, same network; gate: accepted after 600 games, +41.3 ±16.1 Elo | 116,860 | 2.0M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `cont_hist` (continuation history) switched on, with `rfp` and `futility`, same network; gate: rejected after 13,300 games, +0.5 ±3.5 Elo (no measurable gain), switched back off | 113,080 | 1.8M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `iir` (internal iterative reduction) switched on, with `rfp` and `futility`, same network; gate: rejected after 900 games, -26.3 ±13.7 Elo, switched back off | 60,750 | 1.6M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `razoring` switched on, with `rfp` and `futility`, same network; gate: accepted after 1,800 games, +18.7 ±9.7 Elo | 115,131 | 2.0M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `singular` (singular extensions) switched on, with `rfp`, `futility` and `razoring`, same network; gate: rejected after 13,000 games, +0.2 ±3.8 Elo (no measurable gain), switched back off. The bench depth is below `se_min_depth` 8, so the count is unchanged; at `bench 12` it is 2,059,952 nodes against 1,413,633 with `singular` off | 115,131 | 2.2M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `probcut` switched on, with `rfp`, `futility` and `razoring`, same network; gate: rejected after 19,800 games, +0.9 ±3.2 Elo (no measurable gain), switched back off | 114,768 | 2.1M (too short a run to time well) | not measured |

## Anchor ratings

Each champion plays 200 games against Stockfish 19 limited to each of four `UCI_Elo`
settings, at the gate time control (8+0.08 at box speed). The rating is the single value
that best explains all four results. This scale is its own: it is not the Lichess scale,
and it is only good for comparing one version of Vektr64 with another.

| Version | Engine | Anchor rating | Games | vs 1500 (W/D/L) | vs 1800 | vs 2100 | vs 2400 |
|---|---|---|---|---|---|---|---|
| be104b19b30e | 0.1.0 (stage 1) | 2167 ±33 | 1000 | 283/1/16 | 143/6/51 | 185/21/94 | 58/18/124 |
| 16df60e265a9 | 0.2.0 (stage 3), network 4a10db9d9f3f084c | 2410 ±39 | 800 | 196/2/2 | 179/4/17 | 162/8/30 | 113/21/66 |
| 5ba3789a5954 | 0.2.0 (stage 4), network d68bb16d42047a19 | 2618 ±48 | 800 | 199/1/0 | 197/2/1 | 182/5/13 | 153/18/29 |
| 7a98fb509425 | 0.2.0 (stage 5b), all five search techniques on, same network | 2787 ±67 | 800 | 200/0/0 | 198/1/1 | 191/5/4 | 180/8/12 |

The 1500 and 2100 anchors got 300 games each because the laptop and the box both started a
batch for them at the same moment; extra games are counted, not thrown away.

### Ladder from 2026-11-30: 2100, 2400, 2700, 3000

The table above used the ladder 1500, 1800, 2100, 2400. By the five-switch champion the engine
lost 12 of 200 games to the strongest of them and none to the weakest, so the ladder could no
longer tell two versions apart. Champions from `1cffe3433e7c` on are measured against 2100, 2400,
2700 and 3000. The two ladders share 2100 and 2400, but a rating from one is not exactly
comparable with a rating from the other: Stockfish's limited strengths are not evenly spaced at
this time control.

| Version | Engine | Anchor rating | Games | vs 2100 (W/D/L) | vs 2400 | vs 2700 | vs 3000 |
|---|---|---|---|---|---|---|---|
| 1cffe3433e7c | 0.2.0 (stage 5b), tuned values, network d68bb16d42047a19 | 2838 ±34 | 700 | 191/3/6 | 170/14/16 | 129/39/32 | 13/35/52 |
| 7fe7c6ad5bf2 | 0.2.0 (stage 5c), network 22cafe2caea3c04c (width 256) | 2893 ±30 | 800 | 199/1/0 | 176/12/12 | 137/31/32 | 34/79/87 |
| c1051d2eabe1 | 0.2.0 (stage 5c), network 3fad99202ea0ef13 (width 512, 180 minutes) | 2926 ±28 | 800 | 195/3/2 | 188/7/5 | 144/36/20 | 35/80/85 |
| c1051d2eabe1-c9ee099b | 0.2.0 (stage 5c), network c9ee099b76bb0f48 (width 512, first automatic round) | 2925 ±30 | 800 | 195/2/3 | 187/10/3 | 141/28/31 | 41/81/78 |
| 1c64675e7386-c9ee099b | 0.2.0 (stage 5c), time-management values from `tm2`, same network | 2943 ±30 | 800 | 197/1/2 | 186/6/8 | 141/34/25 | 47/85/68 |

`c1051d2eabe1-c9ee099b` beat `c1051d2eabe1` by +55 ±18 Elo in the gate but rates the same here
(2925 ±30 against 2926 ±28). The two measure different things: the gate plays the versions against
each other, while this ladder plays each against limited Stockfish, which scores more wins and
fewer losses against the 3000 setting but more losses against 2700. With 800 games the margin is
about ±30, so a gain smaller than that cannot show on this scale.

`1cffe3433e7c` has 100 games against 3000 instead of 200: it was replaced as champion before its
measurement finished.

## Self-play speed

`vektr datagen` plays games against itself at 5000 nodes per move and writes one 68-byte record per
quiet position. Laptop (Intel Core Ultra 7 155H, 11 physical cores), embedded network, no starts file,
10 threads (physical cores minus one), seed 1:

| Positions | Games | Time | Positions per second | Result (+W =D -B) | Decisive games |
|---|---|---|---|---|---|
| 100,000 | 1,261 | 34 s | 2,940 | +566 =174 -521 | 86% |

## Threads and pondering

Measured on 2026-12-10 on the laptop (Intel Core Ultra 7 155H, 22 logical CPUs), with the engine
built from the `threads-and-ponder` branch (bench 8 = 461,695 nodes, the same as before: a search
with one thread is unchanged).

The ponder check (`uv run --project ops python -m vektr_ops.ponder_check`) plays the engine against
itself with Threads 3 and pondering on, and counts forfeits on time, errors and ponder hits:

| Time control | Games | Forfeits | Errors | Ponder hits |
|---|---|---|---|---|
| 180+2 | 10 | 0 | 0 | 1,003 |
| 10+0.1 | 20 | 0 | 0 | 1,830 |

SPRT of Threads 3 against Threads 1 (fastchess, Hash 64 MiB each, time control 8+0.08, concurrency 2,
`8moves_v3.pgn`, `elo0=0 elo1=10 alpha=beta=0.05`):

| Games | Result (+W =D -B) | Score | Elo | nElo | Pentanomial | LLR | Outcome |
|---|---|---|---|---|---|---|---|
| 256 | +112 =119 -25 | 66.99% | +122.96 ±30.46 | 187.18 ±42.56 | [0, 13, 39, 52, 24] | 2.95 | H1 accepted |

All 256 games ended normally, with no time forfeits. A self-play gain overstates the gain against
other opponents, and this is the laptop, not the box.

## Leela Chess Zero

A `vektr-ops lc0` match, measured on 2026-12-10 on the laptop (Intel Core Ultra 7 155H, 22 logical
CPUs). Vektr64 from `main` at `96c7167` (one thread, Hash 16 MiB) played Lc0 v0.32.1, built with
the Eigen CPU backend and the small LD2 network, on 4 threads. Time control 60+0.6, `8moves_v3.pgn`:

| Games | Result (+W =D -L) | Score | Elo | Pentanomial | Terminations |
|---|---|---|---|---|---|
| 100 | +71 =24 -5 | 83.0% | +275 ±76 | [0, 3, 4, 17, 26] | 74 adjudicated, 26 normal |

No game was lost on time. LD2 is a small network, and Lc0 searches it on the CPU at roughly 500 to
800 nodes per second here, so this measures Vektr64 against a weak Lc0 setup. With a large network
on a GPU, Lc0 is far stronger.
