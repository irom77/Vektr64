# TODO

- [ ] Add a simple, high-level architecture diagram at the top of the README showing the laptop,
      the Ubuntu box, Hugging Face, RunPod and the Lichess server, with an auto-updating chart of
      the bot's ranking right below it.
- [ ] Integrate the Hermes personal agent running on the Ubuntu box, so I can ask it for bot
      status updates based on where the project files live.

## State on 2026-12-01

Stages 1 to 5 of the design are built and merged. The champion is `c1051d2eabe1`: network
`3fad99202ea0ef13`, width 512, trained for 180 minutes. Rented compute in December so far: $3.24.
The box's cap is $5.00 a month, so automatic rounds have $1.76 left this month (a round costs up to $0.65).

## Open right now

- [ ] Run `git pull` on the box once the branch `net-h512-180` is merged, so its checkout carries
      the champion's network. Until then self-play fails (see the first item under Fixes).
- [ ] Check that self-play runs on the box: `vektr-ops status` should show more than 0 of 120
      shards for network `3fad99202ea0ef13` within a few hours of the pull. It failed from the
      width-256 promotion until the box was pulled on 2026-12-01, and no shard has been seen since.
- [ ] Add the anchor rating of `c1051d2eabe1` to the new-ladder table in `docs/bench.md` once
      `vektr-ops status` shows it.
- [ ] Automatic rounds train 45 minutes, and at width 512 that was not enough: the 45-minute
      network was level with width 256, the 180-minute one beat it. Their candidates will probably
      be rejected, at up to $0.65 each. Either raise `ROUND_MINUTES` in `rounds.py` (and the cost per
      round with it) or switch rounds off with `VEKTR_AUTO_ROUNDS=0` in the box's `.env`.
- [ ] Rebase other engine branches onto `main` before gating them.

## What the width experiments showed

- 256 against 128: accepted, +51 ±18 Elo (45 minutes, $0.21).
- 512 against 256 at 45 minutes: rejected after 22,500 games, +0.6 ±3.5 Elo ($0.41).
- 512 against 256 at 180 minutes: accepted after 1,900 games, +24 ±11 Elo ($2.62, RTX 4090).
  Validation loss hardly moved (0.00762 against 0.00769), so validation loss is a poor guide to
  strength at this level; only the gate tells.
- The wide network searches about 4% slower than the width-256 one (speed ratio 0.959).

## Fixes

- [ ] A network promoted from a by-hand burst has no check file in the store, so self-play on a
      box whose checkout has another width fails every five minutes (`DatagenFailed: ... the store
      has no check file for it; pull the commit that carries it`) until the box is pulled. Upload
      the check file at `install-net` or at promotion, or at least add a line to the runbook.
- [ ] `vektr-ops burst` gives up at once when RunPod has no GPU free. Add a retry, or a runbook
      line; `--max-rate 0.90` lets the RTX 4090 qualify.
- [ ] `vektr-ops status` shows an unhelpful fragment of the error when an engine build fails.
- [ ] `builds.version_hidden` does not catch an `OSError` from git.
- [ ] Minor findings left from the stage 5a review, and test polish from stage 5c.
- [ ] Set `HF_BURST_TOKEN` in `.env`: a fine-grained Hugging Face token limited to the two
      `vektr64-*` repos, so pods stop receiving the full `HF_TOKEN`.

## Waiting for a decision

- [ ] Branch `bot-accept-humans` (local only): open a PR, then restart the bot, which abandons
      the game in progress.
- [ ] A second tuning run on the time-management parameters (`tm_*`); optional.
