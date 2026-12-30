# Keep the book
Neither replacement gained ≥3 percentage points with a 95% interval above zero. No book written.
The French deficit persists in the pooled data but the newer sample is inconclusive. The Ruy
deficit mostly disappears after adjusting for stronger opponents. Neither independently replicates
with an interval below zero. Only 2 of 82 losses in these families followed bad exits.
Investigate later play in the 56 losses from exits at least −40 cp. Exit scores alone cannot identify the losing move.

## Rated standard games as Black
UTC 2026, 616 finished games (4 unfinished excluded). Lichess family before the colon.
Whole dates differ from the earlier 500-game selection. Cells give n / Black % / score minus
per-game Elo expectation in points [95%]. Normal intervals cluster by opponent within each cell.

|Family|Nov 27–Dec 7|Dec 8–20|Dec 21–30 holdout|
|---|---|---|---|
|French|58 / 50.0 / −4.1 [−13,4.8]|29 / 32.8 / −18.8 [−29.7,−7.9]|10 / 30.0 / −12.1 [−25.3,1.1]|
|Ruy Lopez|17 / 52.9 / +8.9 [−5.1,22.9]|32 / 32.8 / −11.4 [−20.2,−2.6]|36 / 38.9 / −2.7 [−10.3,4.9]|

|All dates|n|Black %|Adjusted [95%]|Mean Black cp|Bad exits|Losses bad / fair / total|
|---|---:|---:|---|---:|---:|---:|
|French|97|42.8|−9.3 [−16,−2.6]|−17.7|1|1 / 36 / 45|
|Ruy Lopez|85|39.4|−3.7 [−9.4,2.1]|−28.9|1|1 / 20 / 37|
|Sicilian|84|45.8|−0.4 [−6.4,5.6]|−25.4|2|1 / 18 / 28|
|Caro-Kann|18|22.2|−25 [−38.6,−11.3]|−27.1|0|0 / 8 / 12|
|All|616|45.9|−3.5 [−6.1,−0.9]|−19.5|14|11 / 172 / 238|

Elo expectation ignores White's first-move advantage, so some deficit as Black is normal. Read each
family against the All row (−3.5): the French is about 6 points worse, the Ruy Lopez about level.

The Caro-Kann was not part of the question but came out lowest both here (18 games) and in self-play
below. Picked after seeing the data, it is a lead to test on new games, not a finding.

[All families](live.json) use n, raw and adjusted estimates with bounds, then exit statistics
(mean, bad count, total losses, bad losses) and fair losses for pooled rows. Single clusters lack bounds.
Infer hits from positive-weight Black moves through move 10 in the snapshot. Actual historical use is
uncertain. Evaluate Black's first decision after the last hit (50 reentries, four games without hits).
Stockfish 19, 1M nodes, 500 positions. Every exit ≤−80 occurred once. Weight is last Black hit / available.
|cp|Weight|Line|
|---:|---:|---|
|-102|3/3|1. e4 c5 2. c3 d6 3. d4 Nf6 4. Bd3 Nc6 5. d5 Ne5 6. Bc2 c4 7. Nf3|
|-88|3/3|1. d4 g6 2. e4 Bg7 3. Nc3 c6 4. f4 d5 5. e5 h5 6. Be3|
|-80|17/17|1. d4 Nf6 2. c4 g6 3. Nc3 Bg7 4. e4 d6 5. Nf3 O-O 6. Be2 Nbd7 7. O-O e5 8. Qc2|
|-153|5/16|1. d4 c5 2. d5 f5 3. Nc3|
|-99|2/2|1. e4 e5 2. Nf3 Nc6 3. Bb5 f5 4. Nc3 Nf6 5. exf5|
|-82|18/18|1. e4 Nf6 2. e5 Nd5 3. d4 d6 4. Nf3 Bg4 5. Be2 e6 6. O-O Be7 7. h3 Bh5 8. c4 Nb6 9. Nc3 O-O 10. Be3 d5 11. c5|
|-83|9/9|1. e4 c5 2. Nf3 e6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 Bb4 6. e5 Nd5 7. Bd2 Nxc3 8. bxc3|
|-108|4/4|1. c4 Nf6 2. d4 g6 3. Nf3 Bg7 4. Nc3 O-O 5. e4 d6 6. Be2 Na6 7. O-O c5 8. d5 e6 9. dxe6|
|-112|3/8|1. d4 Nf6 2. c4 d6 3. Nc3 e5 4. Nf3 Nc6 5. d5 Ne7 6. e4 Ng6 7. h4|
|-85|4/4|1. e4 g6 2. d4 Bg7 3. Nc3 d6 4. Be3 a6 5. Nf3 b5 6. h4|
|-83|11/11|1. e4 d6 2. d4 Nf6 3. Nc3 c6 4. f4 Qa5 5. Bd2|
|-109|3/28|1. d4 Nf6 2. c4 d6 3. Nf3 g6 4. Nc3 Bg7 5. e4 O-O 6. Be2 e5 7. d5 Bg4 8. h3|
|-113|20/131|1. e4 e6 2. d4 d5 3. Nc3 Bb4 4. e5 b6 5. h4|
|-88|4/28|1. e4 g6 2. d4 Bg7 3. Nc3 d6 4. Be3 a6 5. Qd2 Nd7 6. h4|

## Champion self-play from first book miss or 20 plies
Both sides weighted after fixed prefix, redraw duplicates up to 99 times. This tests diverse exits,
not live frequencies. 400 games each, swapped pairs, 5+0.05, 10 jobs. Cluster by exit EPD across
pairs, combine independent arm variances for differences. No abnormal endings.

|Prefix|Exits|Black % [95%]|Gain vs French|Gain vs Ruy|
|---|---:|---|---|---|
|e4 e6|110|46.4 [42.9,49.8]|—|—|
|e4 e5 Nf3 Nc6 Bb5|182|45.9 [43.1,48.7]|—|—|
|e4 c5|200|47.9 [44.6,51.1]|+1.5 [−3.3,6.3]|+2 [−2.3,6.3]|
|e4 c6|112|42.4 [38.9,45.8]|−4 [−8.9,0.9]|−3.5 [−8,1]|

From root with local snapshot, champion and tools. Repeat detached command to skip completed batches.
```bash
py=ops/.venv/bin/python; d=regression/openings; s=state/openings
$py $d/live.py && $py $d/report.py live
$py $d/play.py smoke && $py $d/report.py smoke
nohup setsid flock $s/run.lock $py $d/play.py full </dev/null >$s/full.log 2>&1 &
wait $! && $py $d/report.py full
$py -m pytest -q ops/tests $d
```
