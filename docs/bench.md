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
| 0.2.0 (stage 5c) | `lmp` second try with gentler values (`lmp_base` 3→5, `lmp_max_depth` 8→5), with `rfp`, `futility` and `razoring`, same network; gate: rejected after 400 games, -70.4 ±20.1 Elo, switched back off with the old values. Likely cause: quiet-move history only grows and saturates, so late quiets are not reliably the worst | 64,377 | 1.6M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `iir` second try from depth 6 (`iir_min_depth` 4→6), with `rfp`, `futility` and `razoring`, same network; gate: rejected after 800 games, -34.9 ±15.6 Elo, switched back off with the old value | 96,107 | 2.0M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `history_malus` (quiet moves tried before a cutoff lose history; updates pulled towards zero) switched on, with `rfp`, `futility` and `razoring`, same network; gate: accepted after 1,000 games, +31.7 ±13.7 Elo; champion `143e4b560376-88dc106b`. At `bench 12`: 1,285,502 nodes against 1,413,633 with it off | 110,768 | 2.2M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `lmp` third try with its original values (`lmp_base` 3, `lmp_max_depth` 8), on top of `history_malus`, with `rfp`, `futility` and `razoring`, same network; gate: rejected after 700 games, -39.9 ±15.6 Elo, switched back off. Better quiet-move order halved the loss but did not remove it | 54,444 | 1.3M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `lmp` fourth try, original values, never skipping a quiet move that gives check (quiescence does not search quiet checks), on top of `history_malus`, with `rfp`, `futility` and `razoring`, same network; gate: rejected after 700 games, -37.4 ±16.2 Elo, switched back off. Exempting checks did not change the loss, so skipped checks were not its cause | 64,557 | 1.4M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `cont_hist` second try, on top of `history_malus` (its table now gets the malus and the pull towards zero), with `rfp`, `futility` and `razoring`, same network; gate: accepted after 6,500 games, +6.8 ±5.1 Elo; champion `fb3ecad73e6f-88dc106b`. Its first gate was flat (+0.5 ±3.5 over 13,300 games) | 128,702 | 2.4M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `iir` third try (`iir_min_depth` 4), on top of `history_malus` and `cont_hist`, with `rfp`, `futility` and `razoring`, same network; gate: rejected after 500 games, -55.4 ±19.6 Elo, switched back off. Better move order did not help it: worse than its first two tries (-26, -35) | 57,260 | 1.7M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | Transposition table keeps a position's move when a failed-low search stores none (before, the store erased it, so re-searches had no table move), same switches and network; gate: accepted after 1,400 games, +28.4 ±12.1 Elo; champion `75ad3c9f9875-88dc106b`. At `bench 12`: 1,310,983 nodes against 1,658,881 before | 96,570 | 1.9M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `iir` fourth try (`iir_min_depth` 4), on top of the table fix, same network; gate: accepted after 1,000 games, +33.5 ±13.8 Elo; champion `3addf141ad52-88dc106b`. Its three earlier tries (-26, -35, -55) lost because erased table moves made it reduce re-searches | 78,448 | 1.9M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `lmp` fifth try, original values, on top of the table fix and `iir`, same network; gate stopped by hand after 7,900 games, +1.7 ±4.8 Elo (LLR -0.68, had peaked near +2.2 around +6 Elo), switched back off and parked: about even, not worth switching on | 43,203 | 1.2M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | Transposition table in pairs of slots: a new position replaces the shallower or older entry of the pair, and a much shallower result no longer overwrites a deeper one of the same position from the same search; same switches and network. First gate at the default 16 MiB table stopped flat after 1,000 games (-4.9 ±12.4), since a gate game rarely fills it; second gate with `--hash 4`: accepted after 8,700 games, +5.8 ±4.6 Elo; champion `b538335b23e0-88dc106b`. Bench is unchanged because each bench position gets a fresh table | 78,448 | 1.7M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `singular` second try, original values (`se_min_depth` 8, `se_margin` 2), on top of the table fixes and `iir`, same network; gate: accepted after 2,100 games, +15.9 ±9.0 Elo; champion `74813851dc81-88dc106b`. Its first try, before the table fixes, was flat (+0.2 ±3.8 over 13,000 games). The bench depth is below `se_min_depth`, so the count is unchanged; at `bench 12` it is 978,448 nodes against 610,953 with `singular` off | 78,448 | 1.7M (too short a run to time well) | not measured |
| 0.2.0 (stage 5c) | `probcut` second try, original values (`pc_min_depth` 5, `pc_margin` 200), on top of the table fixes, `iir` and `singular`, same network; gate: rejected after 6,200 games, -2.1 ±5.4 Elo, switched back off. Its first try was flat (+0.9 ±3.2 over 19,800 games) | 89,229 | 1.9M (too short a run to time well) | not measured |
| 0.2.0 (after 5c) | `adapt_time` (adaptive thinking time) switched on, same network; offline matches +18.3 ±10.6 (5+0.05), +8.1 ±6.1 (10+0.1) and +10.4 ±10.2 Elo (30+0.3); gate: accepted after 1,500 games, +16.7 ±9.4 Elo, on top of the automatic round's network `6e42626a` (itself accepted after 6,900 games, +7.8 ±5.6 Elo); champion `71d1be2b30f2-6e42626a`. It only acts on clock searches, so the count is unchanged | 78,448 | 1.2M (too short a run to time well) | not measured |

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

## Tuning run `search2`

A tuning run (`vektr-ops tune`, SPSA) of the seven numbers that belong to the three search
switches accepted on 2026-12-13 to 15 (`rfp`, `futility`, `razoring`). It proposed values so
close to the current ones that they were **not written and not gated**: the file keeps its values.

Setup:

- Command: `uv run --project ops vektr-ops tune search2 --only rfp_max_depth,rfp_margin,fut_max_depth,fut_base,fut_margin,razor_max_depth,razor_margin`
- Engine: `main` at 8ba3694 (PR #69 merged), network 88dc106bff3e2904, the champion's switches
  (`rfp`, `futility`, `razoring` on; `lmp`, `cont_hist`, `iir`, `singular`, `probcut` off).
- Only the seven numbers above. The other techniques' numbers were not tuned, and neither were
  the `tm_*` values, which were tuned at the full gate time control in `tm2` while this run plays
  at half of it.
- 10,000 games: 625 iterations of 8 opening pairs (16 games), openings from `tools/8moves_v3.pgn`,
  10 games at a time on the laptop, at half the gate's time control (here 1.44 s + 0.015 s a move).
  Seed 1389590685.
- Ran 2026-12-15 from 07:03 to 09:10, 2 h 07 min, about 4,700 games an hour.
- Plus side against minus side: +2,569 =4,937 -2,494. That count says nothing about strength:
  each iteration's two sides differ by random nudges.

Values as the run went (rounded, as the engine takes them):

| Games | `rfp_max_depth` | `rfp_margin` | `fut_max_depth` | `fut_base` | `fut_margin` | `razor_max_depth` | `razor_margin` |
|---|---|---|---|---|---|---|---|
| 0 (file) | 7 | 80 | 6 | 100 | 100 | 3 | 250 |
| 2,000 | 7 | 83 | 6 | 99 | 97 | 3 | 255 |
| 4,000 | 7 | 82 | 6 | 95 | 97 | 3 | 258 |
| 6,000 | 7 | 82 | 6 | 95 | 97 | 3 | 256 |
| 8,000 | 7 | 83 | 6 | 94 | 96 | 3 | 259 |
| 10,000 | 7 | 84 | 6 | 93 | 97 | 3 | 258 |
| Unrounded at the end | 7.34 | 83.77 | 5.79 | 93.44 | 96.84 | 3.36 | 258.05 |
| Range in the file | 1–12 | 30–200 | 1–10 | 0–300 | 30–250 | 1–5 | 100–600 |
| Final nudge (step size) | 1 | 8.5 | 1 | 15 | 11 | 1 | 25 |

Why it was not gated:

- No value moved as far as the run's own final nudge, the smallest change it tries in its last
  iterations: `rfp_margin` +4 against 8.5, `fut_base` -7 against 15, `fut_margin` -3 against 11,
  `razor_margin` +8 against 25, and the three depths less than half of 1, so they round back to
  their start. The run `first` (2026-11-30) moved the `tm_*` values less than its final step
  sizes in the same way, and the runbook reads that as saying little about them either way.
- After the first 4,000 games the values only wandered by a point or two. A real slope would
  have kept pulling them the same way.
- Changes this small are worth perhaps 1 to 2 Elo. The gate tests for about +5, so it would run
  for 15,000 games or more and most likely reject, as `cont_hist` (13,300 games), `singular`
  (13,000) and `probcut` (19,800) did with gains of under 1 Elo.

The owner chose on 2026-12-15 not to gate them. To try them later:
`uv run --project ops vektr-ops tune search2 --write` on the laptop (it reads
`state/tune/search2.json`, which is git-ignored and exists only on the laptop), then commit, push
and `gate`.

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
