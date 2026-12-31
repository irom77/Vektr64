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
