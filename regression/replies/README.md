# Search leads at 10M, but the diagnosis is unsettled
At 30 cp, 20/31 cases (65%) meet the 60% search rule at 10M and 30M. At 3M it's mixed (17/31).
**One next step** — Stop dissecting these positions and test adaptive time management, already in the
ranking plan. Equal root budgets, the other candidate, could directly help only the 8 unstable cases, and
splitting nodes evenly slows every other move. In 1,280 rated games with 20+ moves each, both colors, the
bot never lost on time and its median lowest clock was 23–45 s, by time control and result.

Stockfish 19 at 10M after each move put 4/35 cases and 1/44 controls below 0.10 expected loss.
Of 31 retained historical quiet cases, one now has a capture or check as first reply to m.
m is the champion's 10M choice in cases and the historical loss in passing controls. s is the review's Stockfish best.
Differences are case minus control percentage points with 95% Wald intervals clustered across 60 opponents.

|10M, 30 cp|Cases /31|Controls /43|Difference [95%]|
|---|---:|---:|---:|
|Unstable|8|33|−50.9 [−70.5, −31.3]|
|Reply|5|4|+6.8 [−8.2, 21.8]|
|Deeper|7|2|+17.9 [−1.0, 36.9]|
|Late|4|3|+5.9 [−8.2, 20.0]|
|Evaluation|7|1|+20.3 [5.4, 35.1]|
|Reply + deeper|12|6|+24.8 [4.6, 44.9]|
|All search incl. unstable|20|39|−26.2 [−45.6, −6.7]|

Examples give Black cp gaps (s minus m) after 0, 1, 2, 4, 8 forced plies, fresh hash and game history.
- 78hy7M9P e8c8 / e4c3 — reply (−9, 65, 79, 73, 146)
- 2CF45NVo c7c6 / d7g4 — deeper (−40, 2, 60, 81, 108)
- GGQBTQ7y h7h6 / f5e4 — late (−30, 1, 15, 8, 66)
- 35y6hQCJ d5e3 / d5f6 — evaluation (−50, 56, 111, 178, 14)

Unstable means already correct at zero, expected in passing controls. Otherwise the threshold must hold thereafter.
At 15/30/60 cp, search counts are 20/17/11 (3M), 21/20/13 (10M), 21/20/17 (30M). The 60 cp cutoff
makes the verdict mixed at 10M and 30M and evaluation at 3M, so the answer depends on the cutoff too.
Full splits in results.json.
From zero to eight, absolute error vs contemporaneous Stockfish fell most on m in 12 cases, s in 11, neither in 8.
Two s lines repeated positions twice. None reached threefold or ended early.

Across 11 late/evaluation cases, median absolute endpoint errors (static → 10M) were 177 → 35 cp on m and 50 → 129 on s.
In 35y6hQCJ the s endpoint scored +92 static, −256 searched, −9 Stockfish. Continued search can still mislead.
Of 22 endpoints, 19 had equal nonpawn material, 13 equal pawns, 9 middle phase and 6 had at least three attacked Black king neighbors.
These paired counts establish no distinctive motif. Selected losses and unmatched controls can show sensitivity to forcing,
but cannot isolate network errors, establish causality or predict Elo. Static scores can include unsettled tactics.

Run from repository root.
```bash
py=ops/.venv/bin/python; p=regression/replies/reply_probe.py; mkdir -p state/replies
setsid nohup bash -c '"$1" "$2" pilot && "$1" "$2" && "$1" "$2" report' _ "$py" "$p" </dev/null >state/replies/run.log 2>&1 &
$py -m pytest -q ops/tests regression/openings regression/losses regression/replies
```
