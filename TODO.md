# TODO

Completed items are moved to [TODO-archive.md](TODO-archive.md).

## State on 2026-12-04

Stages 1 to 5 of the design are built and merged. The champion is `c1051d2eabe1-c9ee099b`:
network `c9ee099b76bb0f48`, width 512, from the first automatic round (`auto-20261204-1`), accepted
after 800 games at +55 ±18 Elo over `3fad99202ea0ef13`. Its anchor rating is not measured yet.
Rented compute in December: $5.24 as booked, of which $2.00 is the round's unclosed reserve (its
step was killed before it booked the real cost; see `docs/box.md`). The box's cap is $10.00 a
month, and automatic rounds train 180 minutes (worst case $2.00 each).

## Open right now

- [ ] After merging the round-unit fix: on the box, `git pull`, `sudo cp
      deploy/vektr64-round.service /etc/systemd/system/`, `sudo systemctl daemon-reload`. Needed
      before the next round launches (it waits for 120 new shards, about 40 hours).
- [ ] Record the anchor rating of `c1051d2eabe1-c9ee099b` in `docs/bench.md` once it is measured.
- [ ] Optional: close the ledger entry `nets:spend/2026-12/auto-20261204-1-20261204T081729Z.json`
      with the real cost from RunPod's billing (runbook, "What a round costs").
- [ ] Rebase other engine branches onto `main` before gating them (none open on 2026-12-04).

## What the width experiments showed

- 256 against 128: accepted, +51 ±18 Elo (45 minutes, $0.21).
- 512 against 256 at 45 minutes: rejected after 22,500 games, +0.6 ±3.5 Elo ($0.41).
- 512 against 256 at 180 minutes: accepted after 1,900 games, +24 ±11 Elo ($2.62, RTX 4090).
  Validation loss hardly moved (0.00762 against 0.00769), so validation loss is a poor guide to
  strength at this level; only the gate tells.
- The wide network searches about 4% slower than the width-256 one (speed ratio 0.959).

## Fixes

- [ ] Test polish from stage 5c (no list of what was meant was recorded; drop it if nothing comes to mind).
- [ ] Set `HF_BURST_TOKEN` in `.env`: a fine-grained Hugging Face token limited to the two
      `vektr64-*` repos, so pods stop receiving the full `HF_TOKEN`.

## Waiting for a decision

- [ ] A second tuning run on the time-management parameters (`tm_*`); optional.

## Owner's items

- [ ] Add an auto-updating chart of the bot's ranking below the README's architecture diagram.
      (The diagram itself and its explanation in `docs/how-it-works.md` are done.)
- [ ] Integrate the Hermes personal agent running on the Ubuntu box, so I can ask it for bot
      status updates based on where the project files live. `docs/hermes.md` lists the commands
      and rules and ends with a prompt to paste into Hermes; left: paste it and try a question.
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
