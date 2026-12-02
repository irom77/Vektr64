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

- [x] Box pulled to `5243306` on 2026-12-01; self-play runs again for network `3fad99202ea0ef13`.
- [ ] Confirm that shards arrive: `vektr-ops status` showed 0 of 120 on 2026-12-02, a few hours
      after the pull, with the first shard still being played.
- [x] Anchor rating of `c1051d2eabe1`: 2926 ±28, in `docs/bench.md`.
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

- [x] `install-net` now stores the network and its check file under `nets/<hash>`, so a by-hand
      promotion no longer breaks self-play on a checkout of another width.
- [x] `vektr-ops burst --wait M` keeps trying every five minutes while no GPU is free.
- [x] A failed engine build now records cargo's error lines instead of the head of its output.
- [x] The network-width lookups in `builds.py` return None when git cannot be run.
- [ ] Minor findings left from the stage 5a review, and test polish from stage 5c.
- [ ] Set `HF_BURST_TOKEN` in `.env`: a fine-grained Hugging Face token limited to the two
      `vektr64-*` repos, so pods stop receiving the full `HF_TOKEN`.

## Waiting for a decision

- [ ] Branch `bot-accept-humans` (local only): open a PR, then restart the bot, which abandons
      the game in progress.
- [ ] A second tuning run on the time-management parameters (`tm_*`); optional.
