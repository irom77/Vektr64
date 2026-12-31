# Improving Vektr64's Lichess ranking

The overall plan. It was agreed in chat around 2026-12-20 and written down on 2026-12-22 from the
saved transcript. It has three layers, kept apart here because the later ones changed the order
of the first:

1. the initial plan;
2. the priorities as revised after analysing 500 Lichess games;
3. the experiments that followed from the regression pilot.

**[Offline matches](../../../regression/a2/matches/README.md) — retain the champion.** King retry, correction history and capture history were rejected. History-based reductions scored +6.6 ± 6.8 Elo, then +1.6 ± 6.3 in a separate confirmation. Tuning them over 12,000 games moved nothing by a full step, so they stay off.

**[A2.6C.3 source replays](../../../regression/a2/coverage/origins/source/README.md) — retain the champion.** All six independent changes preserved both optimistic lower bounds and 13...Nxe5.

**[A2.6C.1–2 TT score origins](../../../regression/a2/coverage/origins/README.md) — retain the champion.** Traced all 45 selected returns.

**[A2.6B.5 move ordering](../../../regression/a2/coverage/ordering/README.md) — retain the champion.** None of 19 rankings improved top-three coverage on both the missed defenses and the separate confirmation sample.

**[A2.6B.1–4 results](../../../regression/a2/coverage/README.md) — retain the champion.** Three targeted configurations avoided the sacrifice at depth 16, all above the 5M budget.

**[A2.6A.5 results](../../../regression/a2/quiescence/captures.md) — retain the champion.** No capture extension advances.

**[A2.6A.4 results](../../../regression/a2/quiescence/checks.md) — no quiet-check variant advances.**

**[A2.6A.1–3 results](../../../regression/a2/quiescence/README.md) — keep immediate mate detection offline.** A sound sacrifice regressed by 520 cp and throughput fell 32.8%.

**[A2.5 decision](../../../regression/a2/assessment.md) — retain the champion at QB 64.** The selective reduction rule does not advance to A2.6.
The [A1 training results](2026-12-22-experiment-a1-targeted-nnue.md#what-the-training-runs-established)
support a return to middlegame search diagnostics.

## Goal

Improve actual playing strength, with the Lichess blitz ranking as the main measure. First
meaningful target: a sustained 2,700 blitz rating. Then 2,800 and the top 100 bots.

| Starting point (leaderboard snapshot, 2026-12-16) | |
|---|---:|
| Blitz rating | 2,560 |
| Bot ranking | 195 of 531 |
| Top 10 threshold | 2,991 |
| Network hidden width | 512 |
| Monthly training budget | $10 |

The later game analysis (8–20 December) saw a latest blitz rating of 2,653.

## Where things stand (2026-12-22)

| Work | Status |
|---|---|
| Analysis of the last 500 games | done |
| Regression suite, 50-position pilot | done; expansion to 350 not started |
| Investigation of the six persistent mistakes | done |
| Experiment A, 100-position pilot | done; expansion to 500 not started |
| Investigation of quiescence optimism | done |
| Experiment A1 | Corpus, matched training, precision tests and QAT matches complete. Larger shares and feature precision deferred |
| Experiment A2 | [A2.1–A2.2](../../../regression/a2/README.md) and [A2.3 tracing](../../../regression/a2/tracing.md) complete. [A2.4 independent replays](../../../regression/a2/interventions.md) complete. [A2.5 assessment](../../../regression/a2/assessment.md) complete. [A2.6A.1–3](../../../regression/a2/quiescence/README.md) and [A2.6A.4](../../../regression/a2/quiescence/checks.md) complete. [A2.6A.5](../../../regression/a2/quiescence/captures.md), [A2.6A.6](../../../regression/a2/quiescence/interactions.md), [A2.6B.1–4](../../../regression/a2/coverage/README.md) and [A2.6B.5](../../../regression/a2/coverage/ordering/README.md) complete. [A2.6C.1–2](../../../regression/a2/coverage/origins/README.md) and [A2.6C.3](../../../regression/a2/coverage/origins/source/README.md) complete. No candidate |
| Experiment C | First correction-history version [rejected in games](../../../regression/a2/matches/README.md) |
| Experiments A3, B, D | Not started. A2 covers the sacrifice-specific part of B |
| Search improvements | Capture history and history-based reductions [tested, neither adopted](../../../regression/a2/matches/README.md) |
| Black's repertoire | [Keep the book](../../../regression/openings/README.md). Only 2 of 82 French and Ruy losses followed bad exits. Sicilian gains of 1.5 and 2.0 points both include zero in their intervals. |
| Time management | [Adaptive clock candidate](../../../regression/time/README.md), default off, both SPRTs accepted, 30+0.3 and 180+2 clock checks clean, pondering untested |

## 1. Initial plan

### 1.1 Identify why we lose (highest priority, free)

Analyse the last 300–500 rated games with Stockfish. Classify losses by opening problems,
tactical blunders, positional misjudgement, won positions not converted, endgame mistakes, time
pressure and opponent strength. The result decides what comes first.

### 1.2 Search (very high priority, free)

Search work has already paid off in internal matches: internal iterative reductions +33.5 Elo,
transposition-table move preservation +28.4, singular extensions +15.9, continuation history
+6.8, transposition-table replacement +5.8. The effect on Lichess may differ.

| Next feature | Expected benefit |
|---|---|
| Correction history | Better static evaluation from previous search errors |
| Capture history | Better tactical move ordering |
| History-based late-move reductions | More effort on promising moves |
| Dynamic null-move reductions | Less unnecessary search |
| Principal variation improvements | More stable search |
| Search parameter retuning | Better interaction between recent features |

ProbCut and late-move pruning stay parked, given their earlier test results.

### 1.3 Time management (high priority, free)

- Allocate time by best-move stability, sudden evaluation changes, position complexity, number of
  similar moves, clock and increment, and measured network latency.
- Benchmark thread counts, hash sizes and pondering under realistic conditions, including
  concurrent self-play.

### 1.4 Neural network (high priority, low to moderate cost)

| Option | Potential | Effort |
|---|---|---|
| Better selection of training positions | High | Low |
| More sampling of difficult positions | High | Low |
| Stockfish-labelled corrections for recurring mistakes | High | Medium |
| Tune evaluation versus game-result weights | Medium | Low |
| King-relative input features | High | High |
| Material-dependent output buckets | High | Medium |
| Widen from 512 to 1,024 | Uncertain | Medium |
| Try the Bullet training framework | Medium–high | Medium |

Improve data and architecture before size: a larger network may lose more in speed than it gains.

### 1.5 Openings and endgames (medium priority, free to low cost)

- Openings: measure by opening, variation and colour; check how often the book is used; find
  recurring bad positions after moves 10–15; build a curated repertoire with enough variety.
- Endgames: check Syzygy coverage and use; measure missed wins and draws; look into probing
  inside search; improve fortress, pawn and simplified endings.

### 1.6 Competition and measurement (medium priority, free)

- Track 3+2, 3+3, 5+2 and 5+3 separately, and rolling 100-game and 500-game performance.
- Keep a representative mix of similar and stronger opponents; enter eligible bot tournaments.
- Record results per engine version; track rating and leaderboard position separately.

### 1.7 Roadmap

Aspirational milestones, not predictions.

| Stage | Timeline | Focus | Rating |
|---|---|---|---:|
| 1 | Week 1 | Loss analysis, hardware and configuration audit | 2,600 |
| 2 | Weeks 2–3 | Search and adaptive time management | 2,650 |
| 3 | Weeks 4–6 | Training data, openings and endgames | 2,700 |
| 4 | Weeks 7–10 | Network architecture experiments | 2,800 |
| 5 | Longer term | Continued optimisation | 2,900+ |

### 1.8 Budget

Options considered per month: $10 (conservative), $20–30 (recommended), $50–100 (accelerated).
Start with the existing $10 and raise it only once experiments show a worthwhile return.

### 1.9 Validating every improvement

1. Test one improvement at a time.
2. Run correctness and regression tests.
3. Benchmark search speed and depth.
4. Run SPRT matches against the champion.
5. Confirm at longer time controls representative of Lichess.
6. Promote what passes and monitor live results.
7. Document failed experiments so they are not repeated.

## 2. Revised priorities after the game analysis

500 games, 8–20 December: 195 wins, 162 draws, 143 losses, 55.2%.

| Finding | Evidence |
|---|---|
| Losses start in the middlegame | 66% deteriorate between moves 16 and 45 |
| Black is much weaker | 47.8% as Black against 61.4% as White |
| Two Black openings stand out | French 33.9% and Ruy Lopez 31.8%; 35 of 86 Black losses |
| Time is not the main problem | No losses on time; median 70 s left when the game turned |
| Many losses are to stronger bots | 72% against opponents rated at least 100 higher |

The sample spans several engine versions, so some weaknesses may already be fixed.

| Priority | Improvement |
|---:|---|
| 1 | Middlegame search |
| 2 | Black opening repertoire |
| 3 | Tactical regression suite |
| 4 | Targeted network training |
| 5 | Endgame search |
| 6 | Adaptive time management |
| 7 | Hardware upgrades (no evidence yet that this is the bottleneck) |

The work was then ordered in four phases. These are separate from the roadmap stages in 1.7.

### Phase 1: regression suite

Extract critical positions from the losses, record Stockfish references, and find out which
mistakes come from search and which from evaluation.

- Full target: 350 positions, made of 200 development, 50 held-out and 100 controls, split by game.
- Use: a short run during development, the full suite before a gate. Results are advisory; SPRT
  stays the authority for promotion.
- Pilot baseline: 28/50 solved at 250K nodes, 31/50 at 1M, 37/50 at 5M. Six severe mistakes
  persist at all three budgets. See `regression/README.md`.

### Phase 2: search

Test independently: correction history, capture history, history-based late-move reductions,
better ordering of defensive moves, and less aggressive pruning in tactically unstable positions.

### Phase 3: Black's repertoire

- Test playing the Sicilian (55.9%) more often against 1.e4.
- Analyse the weakest French and Ruy Lopez variations. Only two of those 35 losses were severely
  worse within 15 moves, so the resulting middlegames may be the problem, not the openings.
- Compare books in paired matches; measure positions after moves 10, 15 and 20.

### Phase 4: training

Prioritise positions just before large evaluation drops, missed defensive resources, difficult
French and Ruy Lopez middlegames, and strong disagreements with Stockfish.

## 3. Experiments that followed

The six persistent mistakes pointed to misjudged compensation for sacrificed material and missed
defensive resources. At 20M nodes only two of the six were solved, so more hardware alone would
not fix them. No single search feature explained all six, and the champion defaults remain in force. This
moved evaluation work ahead of parts of Phase 2.

| Experiment | Purpose |
|---|---|
| **A** Compensation evaluation | Find out whether the bias comes from the network, quiescence or search |
| **A1** Targeted training on quiescence endpoints | Fix misleading evaluations where quiescence stops |
| **A2** Search behavior in unsound sacrifices | Locate missed defenses and test one mechanism at a time, including limited quiet checks if supported |
| **A3** Defensive resource recognition | Extend selectively after checking captures when the attacker is behind in material |
| **B** General search diagnostics | Reuse A2 traces to examine reductions, re-searches and lost refutations beyond sacrifices |
| **C** Correction history | Implement as an independently gated change |
| **D** Larger regression set | Grow to 350: unsound sacrifices, defensive exchanges, forks, king safety, perpetuals, promotion races |

**A, findings from 100 positions.** After unsound sacrifices the champion is too optimistic by
174 cp in the raw network, 219 cp after quiescence and 123 cp at 5M nodes. Quiescence raised the
error in six of 24 positions, and two checking captures account for 70% of the increase. Removing
SEE filtering changed none of the 24 scores, so SEE stays. The full design has 500 positions. See
`regression/compensation/README.md`.

**A1 outcome.** The two targeted QAT networks improved the 250K regression
solve count, yet scored just 47.5% against the champion in [800 offline games](../../../regression/endpoints/a16c/qat.md).
The effect on suspicious-sacrifice bias changed direction between seeds.
Keep the network fixed while investigating search. These results leave both
evaluation and search as possible causes.

## Experiment A2

**Question.** When Vektr64 overvalues an attack after giving up material, which
defensive reply would change its assessment, where does search lose that reply,
and does recovering it improve the original move choice?

The [compensation pilot](../../../regression/compensation/README.md) measured
+123 cp mean optimism **after acceptance** at 5M nodes. At 250K nodes **before
the offer**, the champion chose only 1/24 unsound offers (17...Bxh3 in
ngTq7rqG) and 13/20 sound offers. An opponent can also decline an offer.
Measure these decisions separately. The six persistent regression cases are
pre-move boards with several possible causes. Keep them in their own group.

[Baseline and defensive resources](../../../regression/a2/README.md) documents the
completed A2.1 and A2.2 runs. The investigation has not changed search behavior.

### A2.1 — Reproduce the baseline

- Freeze the [100 fixtures](../../../regression/compensation/positions-v1.jsonl),
  the [saved report](../../../regression/compensation/champion.json), the
  [50 regression cases](../../../regression/README.md), Stockfish 19 and champion
  VKNN `88dc106bff3e2904`. Record binary, network, parameter and fixture hashes.
  Supply the network explicitly. Verify the 512-wide build and champion defaults.
- Replay full histories for search, one thread, 16 MiB hash and fresh state
  per budget. Reproduce the standalone raw and full-window quiescence probes,
  then 50K, 250K, 1M and 5M search results. Replay 20M for the six persistent
  cases. Check all 44 original offer decisions at 250K. Explain discrepancies
  in scores, moves and completed iterations before attributing effects.
- Separate the 10 played and 14 constructed unsound offers. Retain 20 sound
  offers, 15 king attacks, 20 quiet deficits and 15 material-equal controls.
  Count the six overlapping regression games once in any combined analysis.
  Deliver a reproducible baseline report and a per-game comparison.

### A2.2 — Find and verify defensive resources

Start with the six unsound positions where quiescence raised optimism,
especially the two checking captures and the +476 cp jump in 13qKMwHi.
Include ngTq7rqG and the six persistent cases, then cover all 24 unsound
offers. Identify overlaps by game and ply.

1. Replay the original decision, the offer, the opponent's best response
   and the actual or constructed acceptance as separate branches. Compare
   the champion's principal variation with Stockfish's at each budget.
2. At the first consequential divergence, verify the suspected defense and
   the engine's alternative with independent forced Stockfish searches from
   the same history at 2M nodes each. Recheck unstable rankings at 5M.
   Preserve equivalent replies, forced mates and unresolved cases separately.
3. Record the earliest verified defense, its move type, score swing, search
   depth and whether it changes the best root move. Use a common perspective
   for each line. A different principal variation alone proves little.

### A2.3 — Trace where search loses the line

[Completed locally](../../../regression/a2/tracing.md) with parity across 87 traced paths.

Add opt-in local tracing around `negamax` and `qsearch` in
[search.rs](../../../engine/src/search.rs). Restrict detailed logs to selected
paths and iterations. Record root move rank, nodes, completed depth, score,
principal variation, alpha/beta bounds, transposition-table hits and cutoffs,
static evaluation, check state, move order, pruning reason, requested and
searched depth, extensions, reductions and re-search outcomes. Count
quiescence nodes and maximum ply. Distinguish aborted iterations and
bound scores from completed exact scores.

Compare the in-search quiescence window and stand-pat cutoff with a fresh
full-window probe of the same board. Mark whether a reply was legal,
generated, skipped, reduced without re-search, searched fully or never
reached. Confirm trace-on and trace-off parity for moves, scores and node
counts at fixed budgets. Benchmark only with tracing disabled.

### A2.4 — Test competing explanations

[Completed locally](../../../regression/a2/interventions.md). Restoring depth
for one defense prevented two 50K sacrifices. No isolated TT bypass changed
the starting move. The 5M sacrifice in iapMXt4j persists. Disabling LMR
globally lost a median two plies at equal nodes.

Use one change per replay. Start with the specific node implicated by the
trace, then rerun from the original root. Compare at equal completed depth
to diagnose the mechanism and equal nodes to measure its practical cost.

| Evidence | Diagnostic replay | Interpretation |
|---|---|---|
| A quiet defense falls just beyond quiescence | Force that reply in a diagnostic branch and search one additional full ply at the boundary | Check whether the horizon hides the defense |
| A non-capturing check is the verified resource | Try quiet checks only on the first quiescence ply, then separately up to two plies if warranted | Measure both sides' checking opportunities and node growth |
| A late quiet reply fails low after reduction | Restore full depth for that move, then compare with LMR disabled | Check whether move order or a missed re-search explains the loss |
| A line disappears before move search | Bypass the observed cutoff alone, testing razoring, reverse futility, null move or move futility separately | Locate premature cutoffs |
| The node lacks a table move or returns a bound | Test internal iterative reduction separately from a fresh full-window replay without the suspect table cutoff | Separate reduced depth from bound reuse |
| The defense is searched and still scores poorly | Follow the verified continuation and compare leaf NNUE, quiescence and deeper reference scores | Flag a possible evaluation error or unresolved horizon |

Outside check, stand pat gives the mover a lower bound in full-window
quiescence. Adding attacking options can increase optimism. In check the
engine already searches legal evasions. Preserve those evasions, mate and
draw handling, repetition safety and ply limits. SEE removal previously
changed none of the 24 standalone scores. Revisit it only with direct trace
evidence. Leave disabled ProbCut and late-move pruning off. Keep A3's
selective extension separate.

### A2.5 — Decide whether to build a candidate

[Completed locally](../../../regression/a2/assessment.md). The full-window
static-evaluation rule recovered one 50K decision but added unsound offers
at 250K and 5M and lost search depth. The [paired evidence](../../../regression/a2/measurements.md)
includes 59 extra decisions. Keep A2.6 on hold. The following criteria
remain applicable to future hypotheses.

Publish a case table with the first divergence, verified reply, intervention,
before/after scores, root moves, node cost and evidence for each attribution.
Label local recoveries separately from root improvements. If a broad switch
changes a move without explaining the lost line, leave causality unresolved.

- **Primary outcome** — paired Stockfish move loss at the pre-offer decision,
  using best score minus the score of the engine's chosen move, floored at
  zero. Score previously unlisted moves at the same reference budget. Track
  losses over 150 cp and the actual unsound-offer count. A sound alternative
  to a sacrifice earns full credit when equally good.
- **Secondary outcomes** — after acceptance, measure signed error and MAE
  against the frozen reference at each budget. Report the six persistent
  cases individually, new regressions, sound-offer quality, severe pessimism,
  and paired uncertainty by game. Report quiescence share, total nodes,
  throughput and completed depth at fixed time.
- **Advance only with repeatable evidence.** Require the same mechanism in
  multiple independent games and at least one recovered root decision.
  If only static scores improve, retain the champion and report the limitation.
  If the pilot has too few bad decisions, expand the decision sample before
  choosing a fix. Avoid tuning to the one selected unsound offer.

### A2.6A — Selective tactical coverage at the quiescence boundary

This diagnostic branch precedes independent validation. Use the unchanged
QB 64 champion (Q0) and isolate each variant in the offline trace build.
[Results, commands and case data](../../../regression/a2/quiescence/README.md)
cover the first three steps.

1. **Complete** — freeze 354 histories, including the 24 accepted PV tips,
   39 defense pairs, the two critical forks and the sound and quiet controls.
2. **Complete** — audit legal tactics, windows, pruning and continuation
   costs. Verify parity with uninstrumented search and classify discrepancies.
3. **Complete** — check immediate legal noncapturing mates at entry before
   stand pat (Q1). It catches both mating possibilities in the independent
   inventory. Search selects Rh8# first. Reject exhaustive Q1 as a candidate.
4. **Complete** — [Q2 and four selective Q3 filters](../../../regression/a2/quiescence/checks.md).
   Safe checks covered all four flagged moves. No variant improved the
   20 finite endpoints. Few and safe lost 520 cp on a sound sacrifice.
   Keep these diagnostics offline.
5. **Complete** — [Q4 capture horizons](../../../regression/a2/quiescence/captures.md).
   One extra ply still prefers Bxg7. Extending every entry lowered endpoint
   MAE from 189.2 to 153.8 cp but used 5.06 times the nodes at depth seven.
   No selective variant met the accuracy screen.
6. **Complete** — [pruning and quiescence interactions](../../../regression/a2/quiescence/interactions.md).
   Across 54 replays, resolving 21.c4 diverted Black to ...Qf6 and left
   ...Nxe5 unchanged. Only ten extra plies on Nxg7 recovered ...Bd7.
   No general Q5 candidate emerged. A2.6B confirms that ...Qf6 holds
   after 20.g3 and tests earlier defenses.
7. **On hold pending a candidate.** Benchmark surviving variants at 50K, 250K, 1M and 5M nodes and 100 ms.
   Measure paired Stockfish move loss, optimism, MAE, missed mates, severe
   errors, control regressions, activation rates, depth and throughput.
8. Assess eligibility before any independent testing. Proposed screens
   require at least 10% lower endpoint MAE, 20% fewer severe optimistic
   errors, the immediate mate solved, better original decisions, no net
   regression-suite decline and no new confirmed severe failure. Allow at
   most 3% sound-sacrifice MAE degradation, 3% throughput loss and 0.25 ply
   mean fixed-time depth loss. Keep the stricter review in A2.6.

### A2.6B — Defensive resources across competing variations

[Report and reproduction](../../../regression/a2/coverage/README.md) ·
[67 configurations](../../../regression/a2/coverage/matrix.md)

1. **Complete** — Freeze 197 unique positions with 788 champion searches.
2. **Complete** — Map competing lines in iapMXt4j. Stockfish 19 at
   20M gives Black −300 cp for 13...Nxe5 and −39 cp for 13...h6.
3. **Complete** — Trace 18 paths, separating late reductions, table
   cutoffs, reverse futility and repeated searches.
4. **Complete** — Correct multiple paths simultaneously. Three depth-16
   recoveries needed 9.84M–16.87M nodes. The champion retained ...Nxe5
   at each corresponding budget. No search policy avoided it at 5M.
   Keep all path-specific interventions and score substitution offline.
5. **Complete** — [Defensive ordering](../../../regression/a2/coverage/ordering/README.md).
   Across 39 verified forks, the incumbent was the TT move in 32.
   Only nine late replies could enter the first three through history
   ordering alone. Allowing killer displacement produced three apparent
   improvements, all worse on 124 confirmed replies from separate games.
6. **On hold pending a candidate.** Isolating TT priority and singular
   extensions gave insufficient support for a general change.
   Test reduction and verification changes separately before combining.
7. Compare fixed nodes, time, decision loss, depth and regressions. Require
   improvements within the original budget and no new severe failures.
8. Advance a qualifying candidate through independent A2.6 validation.

### A2.6C — Defensive search verification

1. **Complete** — [Trace TT score origins](../../../regression/a2/coverage/origins/README.md).
   Linked 45 selected returns to 36 source writes across the B.5
   discovery sample, independent replies and the 17.Nxe5 case.
2. **Complete** — Compare the first disagreement and the consumed write
   against Stockfish 19 at 250K and 1M nodes. Fifteen of 16 discovery
   sources exceeded both references by at least 50 cp. Twelve of those
   15 searched the preferred response at nominal depth. In iapMXt4j
   both optimistic writes reduced 18.O-O-O and 19.Kb2, then stopped
   at reverse futility pruning after Kb2.
3. **Complete** — [Independent source replays](../../../regression/a2/coverage/origins/source/README.md).
   Tested both reductions and reverse futility separately at each of two
   originating searches. All six retained +5 and +73 and the sacrifice.
   Four reached alternative beta cutoffs before 19...Qb5+.
4. **Complete** — [Local retries](../../../regression/a2/coverage/origins/retry/README.md) changed writer bounds but kept c6e5 in all 24 runs.
5. **Complete** — King retries cut mean offer loss by 6.11 cp at 250K and 4.57 cp at 5M with 24/40 pilot solves and no new severe losses.
6. **Complete** — King alone qualified. The single held-out comparison tied at 4/10. It was then [rejected in 2,000 games](../../../regression/a2/matches/README.md). A2.6C is closed with no candidate.

### A2.6 — Validate a single change independently

Freeze one narrowly scoped candidate and its acceptance criteria before
testing on fresh games. Use the planned 500-position expansion of A, reserving
new games by game ID and board, with sound attacks and quiet controls matched
on reference score, material and phase. Keep A1's sealed test split untouched.
Run correctness tests, the full regression pilot and paired fixed-node and
fixed-time comparisons. Require lower decision loss on fresh cases without
a material decline on controls or new severe failures. Review any median
throughput loss above 2% and any depth loss at equal time before proceeding.

If those checks pass, run colour-reversed offline matches against the same
champion and confirm at longer Lichess-like controls. Report uncertainty by
opening. Promotion still requires the existing SPRT process and explicit
approval for a live change. A2 diagnostics run locally with no GPU rental.

## Next steps

1. Keep the champion in play. No search switch [earned a gate run](../../../regression/a2/matches/README.md).
2. Investigate the persistent evaluation and horizon disagreements on the
   verified lines. Prioritize decisions where the champion actually sacrificed.
3. Pursue A3 only if the traces support selective extensions. Keep broader
   search diagnostics and Black's repertoire independent.
4. [Reply diagnosis](../../../regression/replies/README.md) favors search at 10M (20/31), mixed at 3M.
   The verdict changes with the cutoff, so it is unsettled. Evaluate the adaptive clock candidate at live controls offline before promotion (1.3).

## Constraints

- One change at a time, promoted only through the SPRT gate. Better evaluation accuracy or a
  better regression score never justifies promotion alone.
- Spending and changes to what the bot plays need the owner's explicit go-ahead each time, apart
  from the automatic round within its monthly cap.
- Regression, compensation and endpoint pilot positions stay out of training.
- Heavy analysis runs on the laptop, away from the play machine.
