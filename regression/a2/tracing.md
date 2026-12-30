# A2.3 — Where the champion loses defensive replies

**First A2.4 test:** follow Bb5 in ua63qkWw. Move 19 in search order gets
nine plies instead of thirteen. A depth-nine transposition table (TT) entry
then ends the search after one node. Compare restoring depth with bypassing
that specific TT cutoff in separate runs. Use Qb2 in iapMXt4j for a reduced
search that actually explores the child, and Nf3 there for a deeper TT hit.

## What we measured

The [saved traces](traces.json) cover 87 paths across 86 distinct game,
branch and budget combinations in 24 games. The 78 paths marked `preferred`
cover the opponent improvements in the [A2.2 comparisons](lines.jsonl).
They include recurring defenses at different budgets. The other nine cover
six alternative comparisons in ngTq7rqG, two additional paths following
the same moves across budgets, and the 13qKMwHi quiescence endpoint.

Every traced run matched the ordinary executable on every completed iteration
(depth, PV, score and cumulative nodes), as well as final total nodes including
an interrupted iteration. The last completed iteration also matched A2.2.
Each search used a fresh searcher, one thread, 16 MiB and the explicit champion
network. No engine parameters changed.

The ordinary `vektr bench 12` workload, using the default embedded network
and tracing disabled, gave 978,448 nodes on every run. In eight alternating
pairs the median was 2,831,678 nodes/s before A2.3 and 2,780,503 after
(−1.8%). Individual timings overlapped. This short local comparison cannot
establish a repeatable slowdown.

### Last visit in the final successful root search

All 78 verified replies were legal, generated and tried. In **45** the engine
reduced depth and never retried at the requested depth. The other **33** got
the requested depth at entry. A cutoff can still end either search immediately.

| Child exit | Reduced only | Requested depth |
|---|---:|---:|
| Beta cutoff after searching moves | 20 | 21 |
| TT cutoff | 20 | 12 |
| Null move | 3 | 0 |
| Reverse futility | 2 | 0 |

In **15 of the 20** reduced TT cutoffs, the stored depth was sufficient only
after reduction. Five entries were deep enough even without the reduction.
These observations identify intervention points. They do not establish a cause,
the frequency in ordinary games, or the benefit of changing search.

### Seven verified post-acceptance defenses at 5M

| Game | Defense | Rank | Requested → entered | Child exit | Nodes |
|---|---|---:|---:|---|---:|
| iapMXt4j | Qb2 | 4 | 13 → 12 | Beta | 91,629 |
| G6qAuILe | Qa4 | 2 | 13 → 13 | TT depth 13 | 1 |
| HB205nke | Qe4 | 2 | 15 → 15 | Beta | 88,215 |
| p5dXqueT | Nxd5 | 2 | 16 → 16 | Beta | 56,795 |
| IB9Uflnr | Qb6 | 17 | 15 → 11 | Beta | 1,013 |
| ua63qkWw | Bb5 | 19 | 13 → 9 | TT depth 9 | 1 |
| v34wenPI | h5 | 14 | 14 → 11 | Beta | 2,419 |

All seven returned upper bounds for the defender. Four of the six quiet
defenses were reduced. The seven lines start **after acceptance**. The
original decision can follow a different continuation.

### Original decisions and the quiescence boundary

- **iapMXt4j.** At 1M the completed depth-13 PV predicts 15.Nf3. At 5M
  depth 16 predicts 15.h4. Black plays 13...Nxe5 both times. In the latter
  search Nf3 comes fifth with alpha +16 for White. The child gets 11 plies
  instead of 13 and a window of [−17, −16] for Black. A depth-14 TT lower
  bound of +23 from ...Bf5 returns immediately. White gets an upper bound
  of −23. This entry would also qualify at depth 13. Depth 17 aborts at
  5,001,216 total nodes, including 2,403,499 quiescence nodes, with maximum
  ply 37. The completed result comes from 4,677,508 nodes.
- **ngTq7rqG.** At 250K after acceptance Rfe1 comes fifth and gets a reduced
  search without a retry. From the original root the alternative Bf5 versus
  Nf5 was unresolved in A2.2. At 5M the engine avoids the offer and the last
  visit to that branch cuts off before Bf5. These are different comparisons.
- **13qKMwHi.** At iteration one after Qxg6+ Kh8 the window is [−32000, 257].
  Raw NNUE, the in-search result and fresh full-window quiescence all give
  +29 for White. There is no stand-pat cutoff there. After Qxc6 the window
  is [−257, −29] for Black. Stand pat cuts at +96, which also matches the
  fresh score. The deeper Stockfish evaluation of the earlier endpoint is
  −380 for White. A narrow window alone does not explain that disagreement.

## Reproduce on the development machine

Use the [A2 inputs](README.md#reproduce-locally) from the repository root.
The ordinary build compiles out tracing. The separate Cargo target directory
keeps the feature build away from the default binary.

```sh
(cd engine && cargo build --release --bin vektr --example search_trace)
(cd engine && cargo build --release --features search-trace --example search_trace --target-dir ../state/a23/build)
uv run --project ops python regression/a2/trace_search.py --jobs 4
uv run --project ops pytest -q regression/a2
(cd engine && cargo test --features search-trace --lib)
```

The example reads one line of UCI history from startpos. Arguments are the
VKNN path, node limit, first and last iterations inclusive and a legal UCI
path ending with the target move. Omitting the range and path disables
tracing. No UCI option or remote command is added.

The runner writes detailed logs under `state/a23/` and replaces `traces.json`.
Only matching history prefixes log events. The three priority games start
at iteration one. Other traces start one iteration before the last completed
depth. All include the next attempted depth. Counts are cumulative across
the whole search. In the saved file, `root`, `visits` and `replies` refer to the
final exact root attempt, excluding singular verification subtrees. `timeline`
tracks visits at each selected completed depth. The last visit determines
`outcome`. A `full_depth` label describes the depth requested of the child.
Scores use the mover at each node, including the defender for the move result.
Ranks are one-based search order. The raw log also retains aspiration failures,
singular searches and interruptions. The parser checks static evaluations
against fresh probes at every traced quiescence visit and saves representative
windows by ply and cutoff reason in `qexamples`. Bounds and aborted searches
must not be interpreted as exact values.
