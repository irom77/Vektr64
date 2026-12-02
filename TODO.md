# TODO

- [ ] Add a simple, high-level architecture diagram at the top of the README showing the laptop,
      the Ubuntu box, Hugging Face, RunPod and the Lichess server, with an auto-updating chart of
      the bot's ranking right below it.
- [ ] Integrate the Hermes personal agent running on the Ubuntu box, so I can ask it for bot
      status updates based on where the project files live.

## State on 2026-12-01

Stages 1 to 5 of the design are built and merged. The champion is `7fe7c6ad5bf2`: network
`22cafe2caea3c04c`, width 256, anchor rating 2893 ±30. Rented compute in December so far: $3.24.
The box's cap is $5.00 a month, so automatic rounds have $1.76 left this month (a round costs up to $0.65).

## Open right now

- [ ] **The gate of `net-h512-180` is running** (candidate `c1051d2eabe1`, network
      `3fad99202ea0ef13`, width 512, 180 minutes of training, $2.62). The box finishes it by itself;
      no laptop session is needed. Read the result with `vektr-ops status` (`last gate`).
  - On accept, the bot switches by itself within ten minutes. Then: replace "not gated yet" in the
    branch's `docs/bench.md` row with the result, open a PR for `net-h512-180`, and after the merge
    run `git pull` on the box (see the self-play item below). Rebase other engine branches onto `main`.
  - On reject, add the row with the result to `docs/bench.md` on a new branch off `main` (docs
    only), and leave `net-h512-180` unmerged, like `net-h512`.
- [ ] After the gate, check that self-play runs again on the box: `vektr-ops status` should show
      more than 0 of 120 shards for network `22cafe2caea3c04c` within a few hours. It failed from the
      width-256 promotion until the box was pulled on 2026-12-01, and no shard has been seen since.

## What the width experiments showed

- 256 against 128: accepted, +51 ±18 Elo (45 minutes, $0.21).
- 512 against 256 at 45 minutes: rejected after 22,500 games, +0.6 ±3.5 Elo ($0.41).
- 512 at 180 minutes: validation loss 0.00762 against 0.00769 at 45 minutes. Four times the
  training changed almost nothing, so the 90M positions are the limit, not the training time.
- Next gain is more likely from more and fresher self-play data at the champion's width (what
  automatic rounds do) than from a wider network or a longer burst.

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
