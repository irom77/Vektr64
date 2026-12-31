# Adaptive time
**Candidate, off by default.** Both SPRTs accepted. No time losses, crashes or illegal moves.
From depth 5, multiply the original soft limit by 1.15 and three factors, clamped together to 0.5–2× and capped at hard.
For best move node share s, consecutive depths h and positive drop d in cp from the better of two previous scores,
the factors are 1 + 0.60(0.5 − s), 1 + 0.06(3 − min(h,6)) and 1 + d/100.
Count main-thread root subtrees across retries within each depth. Ignore mate scores and use the floor for a forced move.
Only clock searches qualify. Ponder time starts at the hit. Hard limits and allocation are unchanged.

## Calibration at 5+0.05

100 openings (10600–10699), one self-play game per setting per opening. Compare pooled wall ms per move,
minimum seconds before increment and final completed-depth scale percentiles. Require mean within 5%, ignoring results.

| Setting | Mean | Through 20 | 21–40 | 41+ | Min s | Scale p10/50/90 |
|---|---:|---:|---:|---:|---:|---|
| Off | 108.39 | 243.81 | 135.21 | 60.76 | 0.057 | 1/1/1 |
| On | 108.14 | 243.77 | 134.29 | 60.15 | 0.075 | 0.69/0.93/1.23 |

At base 1.00, 200 earlier games (10500–10599) missed by 0.11 percentage points (−5.11%). Base 1.15 gave −0.22%.

## Paired matches

| Stage | Games | Elo ± 95% | LLR | Time losses | Decision |
|---|---:|---:|---:|---:|---|
| Smoke | 8 | +43.7 ± 76.1 | +0.223 | 0 | clean |
| Main | 1600 | +18.3 ± 10.6 | +3.901 | 0 | accept |
| Confirm | 4000 | +8.1 ± 6.1 | +3.403 | 0 | accept |

Frozen executable 979a81d8ff4e6fd0, champion 88dc106bff3e2904, Threads 1, Hash 16. Shuffle seed 2606, zero-based
smoke 8000–8003 and main 6000–6799 at 5+0.05, confirmation 8200–10199 at 10+0.1.
SPRT [0,8], α = β = 5%, 400-game batches, 4000-game cap (undecided if no crossing). Candidate requires main acceptance
and non-rejected confirmation above 0 Elo. Short controls cannot establish performance at 180+2 or 300+3.

From repository root, with no other heavy jobs, build once and launch or resume (10 games maximum).
Inspect any abnormal termination before restarting. Calibration resumes per game, matches per batch.

```sh
(cd engine && cargo build --release && target/release/vektr bench)
mkdir -p state/time-matches
setsid nohup bash regression/time/run.sh >>state/time-matches/run.log 2>&1 </dev/null &
```

## Near-live check (2026-12-30–31)

Both fixed-length stages were clean. Same frozen binary, champion and shuffle as above, on vs off with colors
reversed per pair. A used 12000–12499, 10 parallel, Threads 1, Hash 16, Move Overhead 100 ms.
B used 12600–12619, 3 parallel, Threads 3, Hash 128, Move Overhead 300 ms. Pondering was untested.
The bridge’s separate 500 ms reserve was not simulated (see docs/runbook.md:403 and bot/config.template.yml:58,67).

Times are seconds, on / off. Pool non-book move times and take each side’s lowest pre-increment clock per game.

| Stage | Games | Mean per move | Median low | Minimum low | Time losses / crashes / illegal moves |
|---|---:|---:|---:|---:|---:|
| A 30+0.3 | 1000 | 0.632 / 0.648 | 8.425 / 7.429 | 1.073 / 0.846 | 0 / 0 / 0 |
| B 180+2 | 40 | 3.813 / 3.898 | 45.599 / 34.053 | 18.490 / 10.570 | 0 / 0 / 0 |

A had a planned margin of roughly ±12 Elo. The paired estimate was +10.4 Elo (95% CI +0.2 to +20.6),
so the interval was not wholly below zero. B cleared the 3 s floor and its median low was 134% of off
(75% required). B’s score says nothing about strength.
Run or resume from the root with frozen files in place (use `test` for four scratch games).
```sh
printf '128 300\n' >state/time-matches/live-settings
setsid nohup ops/.venv/bin/python regression/time/live.py run >>state/time-matches/live.log 2>&1 </dev/null &
```
