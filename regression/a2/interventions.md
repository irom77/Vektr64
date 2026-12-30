# A2.4 — Which search decisions hid the defense?

**Restoring depth for one quiet defense prevented two unsound offers at
50K nodes.** Skipping one transposition table (TT) cutoff never changed
the starting move in the isolated runs. The champion already avoids both
offers at 250K. Neither intervention explains the persistent 5M sacrifice
in iapMXt4j. Keep the champion while A2.5 assesses the evidence.

## Two decisions recovered

Each row changes one visit in the final completed iteration of the original
decision. Both new moves survive the same node limit and the same completed
depth. The last two columns show the improvement in Stockfish's forced
score for the new move over the old one, in centipawns from the player's side.

| Game | Defense | Child depth | Decision | Depth 9 nodes before → after | SF 2M | SF 5M |
|---|---|---:|---|---:|---:|---:|
| [13qKMwHi](https://lichess.org/13qKMwHi#38) | 22...Qd7 | 3 → 5 | Bxg6 → Nf4 | 20,410 → 39,909 | +221 | +267 |
| [KRXskvuP](https://lichess.org/KRXskvuP#20) | 12...g6 | 2 → 5 | Nxd4 → Ne4 | 48,821 → 50,099 | +192 | +176 |

- After 20.Bxg6 fxg6 21.Qxg6+ Kh8 22.Qxc6, Qd7 came sixth. Its reduced
  search returned at most +49 for Black against +56 needed to improve.
  Full depth gave at least +86 after a retry. White's root score fell
  from −56 to −83 and Nf4 was Stockfish's first choice.
- After 11.Nxd4 Nxd4 12.Qg4, g6 came 34th. A depth-two TT entry returned
  an upper bound of −31 for Black against −12. Bypassing that cutoff
  searched two nodes and gave the same bound. Restoring depth gave at
  least +60. White's root score fell from +12 to −43. Ne4 trails Stockfish's
  Ne2 by 7 cp at 2M and 50 cp at 5M. Both 50K runs stopped at 51,200
  nodes because the engine checks the budget periodically. Applying the
  exception on *every* visit only reached depth eight at equal nodes,
  choosing Ne4 there but reverting to Nxd4 at depth nine.

## Independent tests

The [78 verified paths](tracing.md) cover 24 games and include repeated
budgets. Of these, 57 paths in 22 games had at least one applicable
intervention. The other 21 received a full-depth move search without
any of the listed events at the selected child. All 84 isolated changes
fired exactly once at the recorded node. Twenty paths had both a late-move
reduction (LMR) and a TT cutoff. Each was tested separately.

| Intervention | Tests | Defense beat prior alpha | Changed starting move at matched depth | Fired from original decision at fixed nodes |
|---|---:|---:|---:|---:|
| Restore requested depth | 45 | 6 | 2 | 21 |
| Bypass TT return | 32 | 2 | 0 | 13 |
| Skip null move | 3 | 0 | 0 | 0 |
| Skip reverse futility | 2 | 0 | 0 | 0 |
| Skip internal iterative reduction | 2 | 0 | 0 | 0 |

At matched depth the verified line appeared in three local PVs after
restoring depth and two after bypassing the table. A successful refutation
can remove the entire sacrifice from the PV. Across all isolated tests the
median change in cumulative nodes was +394 for restoring depth and +52.5
for bypassing TT. **Turning off LMR throughout search** cost a median
4.82× the nodes at the deepest common iteration and lost a median two
plies at equal nodes across the 45 branch comparisons. This broad switch
also changes earlier iterations and move order.

### Priority comparisons

| Game and branch | Baseline → restored depth → TT bypass, nodes spent on defense | Finding |
|---|---|---|
| ua63qkWw, accepted, 5M, Bb5 | 1 → 8,505 → 380 | All three leave the defender at or below +276. Fresh full-window scores at depths 9 and 13 are +271 and +273. Neither switch fired from the original decision, which chose b4. |
| iapMXt4j, decision, 5M, Nf3 | 1 → 1 → 189 | The depth-14 table entry still qualifies at depth 13. Bypassing it returns the same −23 upper bound for White. Both keep ...Nxe5. |
| iapMXt4j, accepted, 5M, Qb2 | 91,629 → 317,628 → inapplicable | The full-depth scout improved by 1 cp but the retry returned the original −61 upper bound for White. Black's depth-16 score fell from +61 to +10 and the PV switched from Qc1 to Qb3. |
| ngTq7rqG, accepted, 250K, Rfe1 | 1,465 → 6,165 → inapplicable | The defense failed low again. Replaying from the decision retained ...Bxh3. |

From the original decision, applying an exception on every visit can
change earlier table and history contents. For example, restoring Nf3
throughout the path brought it onto the 5M PV while Black still sacrificed.
In MjDoR8E4 this broader intervention improved the 250K choice by 353 cp
at the 5M reference. In EKhq7AAT it worsened the matched-depth choice by
178 cp and lost a ply at equal nodes. Neither single-visit test changed
the choice. [Forced comparisons](changed.json) cover all changed original
moves from the targeted tests. These path-specific experiments use advance
knowledge of the defense and cannot estimate Elo.

## Remaining evaluation and horizon disagreement

[Fresh probes](leaves.json) cover 39 distinct histories immediately after
the 78 verified defenses plus the earlier Qxg6+ Kh8 boundary. These probes
start quiescence on the chosen board, independently of the internal search.
For the 39 defenses, mean absolute error against a fresh 2M Stockfish
search was 270 cp raw, 304 cp after quiescence and 301 cp after one regular
ply. All 39 quiescence scores favored the attacker relative to Stockfish.
The sample was selected for missed defenses. It cannot distinguish
evaluation error from longer tactical horizons by itself.

After Bb5 the three engine scores were −116, −116 and −130 against −484.
After Nf3 they were +12, +12 and +60 against −246. At Qxg6+ Kh8 the
extra ply changed +29 to −2 against −380. No traced preferred reply
was omitted at the quiescence boundary. There was no evidence here for
enabling quiet checks, changing SEE or adding extensions.

## Reproduce locally

Use the [A2 inputs](README.md#reproduce-locally) and saved A2.3 traces.
Run from the repository root on the development machine.

```sh
(cd engine && cargo build --release --bin vektr)
(cd engine && cargo build --release --features search-trace --example search_trace --target-dir ../state/a24/build)
uv run --project ops python regression/a2/interventions.py --jobs 6
uv run --project ops python regression/a2/check_moves.py
uv run --project ops python regression/a2/leaves.py --jobs 6
uv run --project ops pytest -q regression/a2
(cd engine && cargo test --features search-trace --lib)
```

[Replay records](interventions.json) use zero-based indices into
[traces.json](traces.json). The runner checks the champion network and
frozen lines and verifies untreated branch and decision results. The
diagnostic example accepts a single action after the legal path, e.g.
`-- lmr 2619748` or `-- tt all`. An integer selects the cumulative node
count immediately before entering the child. Each action requires the
entire move history within the iteration range. TT bypass preserves the
entry for ordering and singular verification. The ordinary binary has
no intervention switches. Raw logs are cached under `state/a24/` and
Stockfish searches under `state/a2/`.

- `isolated` uses the exact recorded visit. `original` repeats the action
  whenever the complete path occurs from the pre-offer decision, including
  the offer and acceptance where applicable. Zero hits mean no exposure.
- `fixed` is the last completed result at the node limit. `total` and
  `fixed_hits` include the interrupted iteration. `matched`, `hits`,
  `on_pv` and `qnodes` describe the matched completed depth. If a targeted
  run falls short, a separate depth run must reproduce its completed prefix.
- Scores are relative to each search root. Move bounds and fresh TT
  comparisons use the defender's perspective. The latter start a new
  search after the defense with aspiration disabled. They also reset
  history heuristics and move ordering, so only the isolated comparison
  measures the specific TT return. Leaf scores use the player to move
  after the defense. Check mate fields before interpreting endpoint scores.
