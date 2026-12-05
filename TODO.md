# TODO

Completed items are moved to [TODO-archive.md](TODO-archive.md).

## State on 2026-12-05

Stages 1 to 5 of the design are built and merged. The champion is `1c64675e7386-c9ee099b`:
network `c9ee099b76bb0f48`, width 512, from the first automatic round (`auto-20261204-1`), with
the time-management values from the tuning run `tm2` (+20 ±11 Elo over the old values after
1,500 games); anchor rating 2943 ±30. Rented compute
in December: $4.81. The first automatic round cost $1.57 (180 minutes). The box's cap is $10.00 a
month, and automatic rounds train 180 minutes (worst case $2.00 each).

## Owner's items

- [ ] Onboard Vektr64 to the Free Internet Chess Server (freechess.org), where the account
      `Vektrir` is registered, so it plays there too. First, ask the FICS admins to mark the
      account as a computer account: FICS requires that for engine play.
- [ ] Build a portal at chess.romaniuk.us to watch Vektr64's games live, with the position
      evaluated continuously to show who is winning.
- [ ] Join bot teams so Vektr64 enters scheduled multi-bot Swiss and Arena tournaments, and track
      its qualification for the bot leaderboards (`libot-lb` / bot boards).
- [ ] Get a public engine rating: submit Vektr64 to a rating list such as CCRL (testers play it
      against many engines) or enter engine tournaments, so its strength is comparable with other
      engines. The anchor rating in `docs/bench.md` is on a private scale against limited
      Stockfish, and the gate only compares versions with each other.
