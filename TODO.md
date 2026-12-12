# TODO

Completed items are moved to [TODO-archive.md](TODO-archive.md).

## State on 2026-12-05

Stages 1 to 5 of the design are built and merged. The champion is `1c64675e7386-c9ee099b`:
network `c9ee099b76bb0f48`, width 512, from the first automatic round (`auto-20261204-1`), with
the time-management values from the tuning run `tm2` (+20 ±11 Elo over the old values after
1,500 games); anchor rating 2943 ±30. Rented compute
in December: $4.81. The first automatic round cost $1.57 (180 minutes). The box's cap is $10.00 a
month, and automatic rounds train 180 minutes (worst case $2.00 each).

## Open

- [ ] Add in-game Lichess chat command support to Vektr64 by parsing incoming `chatLine` events
      from `/api/bot/game/stream/{gameId}` (ignoring `vektr64` self-messages) and posting
      non-blocking replies to `POST /api/bot/game/{gameId}/chat` in the originating room
      (`player` or `spectator`) with a ~3-second per-game rate-limit cooldown, implementing
      `!help`/`!commands`, `!eval` (latest score, depth, NPS), `!name`/`!info` (engine, width-512
      architecture, hardware), and `!queue` (active games and challenge acceptance status), plus
      unit tests for parsing, self-filtering, room routing, and cooldowns.
      Note: lichess-bot (`bot/lichess-bot/lib/conversation.py`) already answers `!help`/`!commands`,
      `!name`, `!eval` (to spectators only; the opponent is refused), `!queue` (queued challengers)
      and `!wait`, in the room the message came from. What is new here: `!info`, the cooldown,
      hardware and the network in `!name`/`!info`, and active games in `!queue`.
- [ ] *(Optional)* Try training networks with bullet (jw1912/bullet) instead of the PyTorch
      trainer: faster training, and input buckets, output buckets and deeper networks ready to use.
      Plan: [docs/superpowers/plans/2026-12-10-optional-bullet-trainer.md](docs/superpowers/plans/2026-12-10-optional-bullet-trainer.md).
      The comparison with the current trainer is in [docs/trainer-vs-bullet.md](docs/trainer-vs-bullet.md).
      Nothing depends on it, and its parity test (two rounds, about $3–4) needs the owner's go-ahead.
- [ ] Add the missing search techniques, one at a time, each behind its own switch in
      `engine/params/search.txt` and proved by the gate, as the five switches were (`pvs`,
      `null_move`, `lmr`, `see`, `aspiration`). Candidates: reverse futility (static null move)
      pruning, futility pruning, late move pruning, razoring, check extensions, singular
      extensions, internal iterative reductions, ProbCut, continuation history. Typically +5 to +50
      Elo each; free, but slow (one gate per technique).
- [ ] Opening book and tablebases for the Lichess bot (config only, free; Lichess allows both for
      bots). A book saves clock time and avoids early mistakes; tablebases play endgames
      perfectly. The switches are in `bot/config.template.yml` (all off now): `polyglot` (a local
      book file), `online_moves` (`chessdb_book`, `lichess_opening_explorer`, `online_egtb`) and
      `lichess_bot_tbs` (`syzygy`, `gaviota`, local files). Mind the box's disk and memory
      (`docs/box.md`): 3–5-piece Syzygy is about 1 GB, 6-piece about 150 GB, so online tablebases
      or 5-piece local files. Changes what the bot plays: needs the owner's go-ahead.
- [ ] Alternate which engine fastchess lists first in the tuning matches (`vektr-ops tune`), as
      the gate does since PR #61. fastchess costs the engine it lists first about 5 Elo, and
      `tune` always lists `plus` first (`ops/src/vektr_ops/cli.py`, `play` passes no `swap`).
      Each step picks a fresh random ±1 direction per parameter (`ops/src/vektr_ops/tune.py`),
      so the handicap adds noise to every step rather than a steady drift. Fix: pass
      `swap=seed % 2 == 1` to `run_batch`, with a test. Do it before tuning the new search
      techniques' parameters.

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
- [ ] Give the engine its own unique name. The bot stays `Vektr64` on Lichess; only the engine it
  runs gets the new name, as with bots whose profiles say "running ENGINE".
  - Check that no other engine uses the name: the CCRL and CEGT lists, GitHub, Lichess bot
    bios. This matters for a public rating.
  - Consider a version that counts the training rounds, such as `NAME 1.N`, where `N` is the
    number of networks promoted by the gate or the number of rounds run; pick one.
  - Keep the internal id (such as `1c64675e7386-c9ee099b`, engine commit and network hash) for
    reproducibility, and show the readable version next to it.
  - The name and version appear in two places only: the in-game greeting
    (`bot/config.template.yml`, for example "I'm Vektr64, running NAME 1.N, …") and the
    repository docs (the README and `docs/how-it-works.md`).
  - The greeting must stay within 140 characters (lichess-bot drops longer chat messages; the
    current one is 116).
  - The version changes after every promotion but the greeting is fixed text, so fill it in
    when `bot/config.yml` is generated at each start (`render` in
    `ops/src/vektr_ops/botconfig.py`).
