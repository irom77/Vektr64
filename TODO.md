# TODO

Completed items are moved to [TODO-archive.md](TODO-archive.md).

## State on 2026-12-16

Stages 1 to 5 of the design are built and merged. The champion is `74813851dc81-88dc106b`:
network `88dc106bff3e2904` (automatic round `auto-20261209-1`, width 512) with the search
switches `pvs`, `null_move`, `lmr`, `see`, `aspiration`, `rfp`, `futility`, `razoring`,
`history_malus`, `cont_hist`, `iir` and `singular` on.
Lichess blitz about 2554. Automatic rounds are on (box `.env`: `VEKTR_AUTO_ROUNDS=1`, monthly cap
$10); a round does not start while a gate test is open.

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
- [ ] Once google-colab-cli 1.0 is out, test it again as a RunPod fallback for bursts
      (github.com/googlecolab/google-colab-cli). Tested so far, on 2026-12-17 with 0.8.1 on the
      laptop (WSL; installed with `uv tool install google-colab-cli --with keyrings.alt`, since
      WSL has no keyring to keep the sign-in): `colab run --gpu T4 --timeout 0` with a script
      that clones the public repo, installs `trainer` and trains 3 minutes on made-up positions
      (no secrets, nothing uploaded). The session was ready in about 5 s and setup took 17 s
      (Colab's own torch with CUDA). Speed at width 128, batch 16384: about 91 steps/s, 1.49M
      positions/s. The whole run took 3 min 51 s and the balance dropped by 0.03 compute units;
      the session was released. Found: output of commands the script starts (`nvidia-smi`,
      pytest, git) does not reach the terminal, only the script's own prints; `--env` can pass
      `HF_TOKEN`; the default `--timeout` of 30 s ends a silent run, so use 0.
      Decided: a manual fallback from the laptop only, not the box's automatic rounds, because
      nothing deletes a Colab session if the launcher dies (unlike the self-deleting pod), and
      1.0 changes sign-in (new `colab auth`, a Google Cloud quota project,
      `colab init-gcp-project`). With 1.0, check: sign-in and the quota project; that `colab run`
      still works headless; a real burst (`deploy/burst.sh` over `colab ssh -- ...`, `HF_TOKEN`
      by `--env`) with a real `run.json` compared to a past RunPod one in `steps / elapsed_s`;
      whether `HF_TOKEN` shows in `colab log`; how a session left behind is reclaimed and billed;
      whether L4/A100 get capacity (0.8 had open 503 reports). Any spend needs the owner's
      go-ahead.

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
