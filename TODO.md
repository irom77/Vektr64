# TODO

Completed items are moved to [TODO-archive.md](TODO-archive.md).

## State on 2026-12-02

Stages 1 to 5 of the design are built and merged. The champion is `c1051d2eabe1`: network
`3fad99202ea0ef13`, width 512, trained for 180 minutes, anchor rating 2926 ±28. Rented compute in
December so far: $3.24. The box's cap is $10.00 a month (raised from $5.00 on 2026-12-02), and
automatic rounds train 180 minutes (worst case $2.00 each).

## Open right now

- [ ] Confirm that shards arrive: `vektr-ops status` should count them for network
      `3fad99202ea0ef13`. The first shard was nearly written at 06:38 box time on 2026-12-02; one
      takes about 20 minutes, so 120 take about 40 hours.
- [ ] Watch the first automatic rounds (due around 2026-12-04): they run on GPUs under $0.60/h,
      slower than the RTX 4090 that trained the champion, so they see the data fewer times.
- [ ] Rebase other engine branches onto `main` before gating them.

## What the width experiments showed

- 256 against 128: accepted, +51 ±18 Elo (45 minutes, $0.21).
- 512 against 256 at 45 minutes: rejected after 22,500 games, +0.6 ±3.5 Elo ($0.41).
- 512 against 256 at 180 minutes: accepted after 1,900 games, +24 ±11 Elo ($2.62, RTX 4090).
  Validation loss hardly moved (0.00762 against 0.00769), so validation loss is a poor guide to
  strength at this level; only the gate tells.
- The wide network searches about 4% slower than the width-256 one (speed ratio 0.959).

## Fixes

- [ ] Minor findings left from the stage 5a review, and test polish from stage 5c.
- [ ] Set `HF_BURST_TOKEN` in `.env`: a fine-grained Hugging Face token limited to the two
      `vektr64-*` repos, so pods stop receiving the full `HF_TOKEN`.

## Waiting for a decision

- [ ] Branch `bot-accept-humans` (local only): open a PR, then restart the bot, which abandons
      the game in progress.
- [ ] A second tuning run on the time-management parameters (`tm_*`); optional.

## Owner's items

- [ ] Add a simple, high-level architecture diagram at the top of the README showing the laptop,
      the Ubuntu box, Hugging Face, RunPod and the Lichess server, with an auto-updating chart of
      the bot's ranking right below it.
- [ ] Integrate the Hermes personal agent running on the Ubuntu box, so I can ask it for bot
      status updates based on where the project files live.
- [ ] Onboard Vektr64 to the Free Internet Chess Server (freechess.org), where the account
      `Vektrir` is registered, so it plays there too. First, ask the FICS admins to mark the
      account as a computer account: FICS requires that for engine play.
- [ ] Build a portal at chess.romaniuk.us to watch Vektr64's games live, with the position
      evaluated continuously to show who is winning.
- [ ] Join bot teams so Vektr64 enters scheduled multi-bot Swiss and Arena tournaments, and track
      its qualification for the bot leaderboards (`libot-lb` / bot boards).
- [ ] Maintain the bot leaderboard's Top 100 in the repository.
- [ ] Get a public engine rating: submit Vektr64 to a rating list such as CCRL (testers play it
      against many engines) or enter engine tournaments, so its strength is comparable with other
      engines. The anchor rating in `docs/bench.md` is on a private scale against limited
      Stockfish, and the gate only compares versions with each other.
