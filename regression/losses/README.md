# No clear French/Ruy pattern
Stockfish confirmed a deciding Black mistake in 30/56 French or Ruy losses and 60/116 others.
Across all 172, 90 had a confirmed drop and 82 were gradual by rule. Of 122 crossings, 32 failed
confirmation (12 played the best move). The other 50 games had no qualifying Black crossing.
Of 90 confirmed, 74 drew quiet replies, 67 were piece moves and 87 had over 30 seconds left.
Median move was 23 vs 28.5, with 102 vs 108 seconds left and 4.5 vs 6.5 seconds spent.
**Next experiment** — In the 35 quiet-reply cases still wrong at 10M, compare champion traces
with and without forcing Stockfish's reply. Measure how often forcing it reverses the move ranking.

|Label|All n|French/Ruy %|Other %|Difference in points [95%]|
|---|---:|---:|---:|---:|
|Crossing|122|73.2|69.8|+3.4 [-10.3, 17.1]|
|Confirmed|90|53.6|51.7|+1.8 [-12.6, 16.3]|
|Gradual|82|46.4|48.3|-1.8 [-16.3, 12.6]|
|Time|0|0.0|0.0|+0.0 [0.0, 0.0]|
|Disconnect|0|0.0|0.0|+0.0 [0.0, 0.0]|
|Early|46|53.3|50.0|+3.3 [-18.9, 25.6]|
|Middle|32|33.3|36.7|-3.3 [-24.0, 17.4]|
|End|12|13.3|13.3|+0.0 [-13.7, 13.7]|
|≤30s left|3|6.7|1.7|+5.0 [-4.0, 14.0]|
|≤1s spent|2|3.3|1.7|+1.7 [-5.4, 8.7]|
|Tactical reply|16|16.7|18.3|-1.7 [-19.5, 16.1]|
|King attack|16|13.3|20.0|-6.7 [-23.9, 10.5]|
|Pawn|23|30.0|23.3|+6.7 [-13.6, 26.9]|
|Bot saw worse|50|66.7|51.7|+14.9 [-5.4, 35.3]|
|SF saw worse|90|100.0|100.0|+0.0 [0.0, 0.0]|
|Wrong 100k|47|50.0|53.3|-3.3 [-24.5, 17.8]|
|Wrong 1M|54|50.0|65.0|-15.0 [-36.9, 6.9]|
|Fixed already|23|30.0|23.3|+6.7 [-11.6, 24.9]|
|Fixed by more search|21|23.3|23.3|+0.0 [-19.0, 19.0]|
|Still wrong 10M|46|46.7|53.3|-6.7 [-26.8, 13.5]|

First five rows use 56/116 games, then 30/60 confirmed (bot eval 30/58). Normal intervals cluster
the rate difference by opponent (113 overall, 72 confirmed). Sparse or constant labels give
unreliable bounds. Across 20 comparisons any isolated hit is a lead. Losses alone cannot show risk.

SF19, one thread, 200k nodes per position from inferred exit ≥−40 cp. Black score = win + half draw. Last ≥.35 position must precede a Black move below .35 with no recovery. Require ≥.10 between
3M best and separately forced played move (identical move counts zero). Depth noise matters. Early/middle/end use combined N/B/R/Q points (3/3/5/9) ≥50, 21–49, ≤20. Previous Black clock
plus increment minus current gives time spent. Tactical means best reply captures or checks.
King attack means check or ≥3 attacked king neighbors after reply. Worse means ≤−50 Black cp on played line. PGN eval at matching PV end or move is White-positive (PECdvShk Black mate −1, White mates +1). Champion uses full history and fresh hash. Fixed already passes all budgets, fixed by search passes 10M after any earlier miss. 17/46 wrong at 10M passed a smaller budget.

|Game|FEN|Played / best|Black scores in order|
|---|---|---|---|
|ZKPerMAd|`3r3k/4n2p/8/1p2Pq2/1n3P2/1R1pR1P1/PP1Q3P/6K1 b - - 3 39`|e7c6 / e7d5|0.0015 / 0.4985|
|aYcvbxUB|`5R2/5p1k/6p1/1p5p/1P5P/P1r2qP1/1Q3P1K/8 b - - 6 45`|f3f6 / g6g5|0.0020 / 0.5000|
|pt8lvmuT|`8/8/4Q3/3r4/8/2kp4/6K1/8 b - - 0 101`|d5h5 / c3d4|0.0000 / 0.4985|
|DFptdUYk|`3r2k1/pp2bppp/5n2/6n1/8/1P2PP1q/PB2QP1P/R3NRK1 b - - 4 19`|e7d6 / d8d2|0.0000 / 0.5000|
|a8KqKoBz|`8/8/R7/7b/ppp2P2/4B3/1k3K2/8 b - - 1 58`|a4a3 / h5e8|0.0000 / 0.5000|
|YT4UjUz0|`4r1k1/4bppp/p2p4/P1qPn3/1N3Pb1/B7/2PN2KP/R1Q1R3 b - - 2 29`|e5g6 / e7h4|0.0000 / 0.5000|

Examples show largest drop per split in table order, target first. Run from root.
```bash
py=ops/.venv/bin/python; d=regression/losses; mkdir -p state/losses
$py $d/review.py pilot
setsid nohup $py $d/review.py </dev/null >state/losses/full.log 2>&1 &
wait $! && $py $d/loss_report.py && $py -m pytest -q $d ops/tests
```
