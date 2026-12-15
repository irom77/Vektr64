# TODO

Completed items are moved to [TODO-archive.md](TODO-archive.md).

## State on 2026-12-15

Stages 1 to 5 of the design are built and merged. The champion is `5da9f757ae96-88dc106b`:
network `88dc106bff3e2904` (automatic round `auto-20261209-1`, width 512) with the search
switches `pvs`, `null_move`, `lmr`, `see`, `aspiration`, `rfp`, `futility` and `razoring` on.
Lichess blitz about 2518. Automatic rounds are off.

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
- [ ] Make the quiet-move history able to fall as well as rise. Today `History::on_cutoff`
      (`engine/src/ordering.rs`) only adds depth² for a quiet move that cut off, capped at
      `history_max`, never lowers the quiets that were tried and failed, and is cleared only at
      a new game, so entries likely pile up at the cap and the order of quiet moves loses its
      meaning. Likely why `lmp` lost twice (-82 and -70 Elo) and `cont_hist` gained nothing.
      Usual fix: a penalty for the quiets searched before the cutoff move, and updates that pull
      towards zero (`h += bonus - h * |bonus| / max`). Measure the saturation first; the fix
      changes play, so it needs its own gate, then fresh gates for `lmp` and `cont_hist`.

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
