# Offline matches of four search switches

**No candidate. Champion retained.** 29–30 December 2026. Each switch played the same frozen
binary with the switch off. Both sides used the champion network `88dc106bff3e2904`, one thread
and 16 MiB hash. SPRT bounds were [0, 8] Elo, alpha = beta = 0.05, with a 4,000-game cap.
There were no time losses or crashes.

| Switch | TC | Games | Elo (95%) | LLR | Outcome |
|---|---|---:|---:|---:|---|
| `king_retry` | 5+0.05 | 2,000 | −4.5 ± 9.2 | −3.06 | reject |
| `corr_hist` | 5+0.05 | 2,400 | −4.3 ± 8.9 | −3.24 | reject |
| `capt_hist` | 5+0.05 | 3,200 | −2.6 ± 7.6 | −3.52 | reject |
| `hist_lmr` | 5+0.05 | 4,000 | +6.6 ± 6.8 | +1.75 | undecided at the cap |
| `hist_lmr` confirmation | 10+0.1 | 4,000 | +1.6 ± 6.3 | −1.86 | undecided at the cap |

The results cover these implementations at untuned constants. `capt_hist` only breaks ties between
captures with the same attacker and victim types. `hist_lmr` uses a threshold of 64, so it acts
mostly on the sign of the history score. The king retry's gain on the offer positions came from one
changed decision of 44 at 250K nodes and three at 5M; it did not carry over to games.

All switches default to 0, and `vektr bench` still gives 78,448 nodes.

## Openings as Black

Black's score by opening in the 8,400 games of the first three finished matches, both sides
being nearly the same engine: Sicilian 47.7% ± 2.5, French 46.1% ± 4.4, Ruy Lopez 46.1% ± 5.3.
Intervals are approximate. The gap seen on Lichess (French 33.9%, Ruy Lopez 31.8%) does not appear.
These games start from the 8moves_v3 book, so they say nothing about the bot's own book lines.

## Reproduce

```sh
ops/.venv/bin/python regression/a2/matches/run.py SWITCH            # 5+0.05
ops/.venv/bin/python regression/a2/matches/run.py hist_lmr --confirm # 10+0.1, fresh openings
```

Results, games and the frozen binary are in `state/a2-matches`, which is not in git.

## Tuning

`tune.py` tunes `hist_threshold`, `lmr_base` and `lmr_div` together by SPSA with `hist_lmr` on and
the champion network, 12,000 games at 3+0.03. It resumes when run again and changes no defaults.
Tuned values are a proposal: they need a fresh match against the champion.

```sh
ops/.venv/bin/python regression/a2/matches/tune.py hist1
```

**Run `hist1`, 30 December 2026: no change worth testing.** After 12,000 games every value ended
within one final step of its start, so no match was played and `hist_lmr` stays off.

| Setting | Start | Final | Final step |
|---|---:|---:|---|
| `hist_threshold` | 64 | 68 (69 at the tuner's 0.1 log2 rounding) | a factor of about 1.46 |
| `lmr_base` | 80 | 79 | 10 |
| `lmr_div` | 228 | 229 | 15 |

This says these three numbers have no better setting that 12,000 games can show from this start.
It does not rule out another design, such as reductions that scale with the history score.
