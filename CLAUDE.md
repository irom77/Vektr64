# Vektr64

A from-scratch Rust chess engine playing on Lichess as the bot Vektr64, with Python tooling that
measures and promotes new versions. Design: `docs/superpowers/specs/2026-11-27-vektr64-design.md`.
Plans: `docs/superpowers/plans/`.

- `engine/` – the engine (Rust). Test with `(cd engine && cargo test --release)`. Search
  constants and technique switches: `engine/params/search.txt`. The hidden width of the network
  is read from `engine/nets/default.vknn` at build time.
- `ops/` – gate, anchors, sync, page (Python, uv). Test with
  `uv run --project ops pytest ops/tests`.
- `deploy/` – scripts and units for the play machine.
- `docs/hermes.md` – what the Hermes agent on the box reads and runs to answer questions about
  the bot. Keep it current: a change that adds, renames or removes a command, a `status` line, a
  log, a published file or another source of facts the owner may ask about updates its commands
  table, its explanations and its paste-in prompt in the same branch.
- `docs/runbook.md` – how to operate the bot. Its "All commands" table lists every `vektr-ops`
  command; a branch that adds, renames or removes one updates the table.
- `docs/box.md` – gotchas about the play machine: read it before touching the box, and add to
  it when something there costs time.

## Executing plans

Execute plans with subagents (superpowers:subagent-driven-development), and set the model
explicitly on every dispatch:

- Implementer subagents: `model: sonnet`.
- Per-task reviewer subagents: `model: sonnet`.
- The final whole-branch review: `model: opus` (the most capable model available; Fable is
  unavailable for now).

Never leave the model out of a dispatch; an omitted model inherits the session's.

## Rules

- Secrets (`LICHESS_TOKEN`, `HF_TOKEN`, `HF_BURST_TOKEN`, `RUNPOD_API_KEY`) live only in the
  git-ignored `.env`. Never print, log, commit or upload them.
- Work on a feature branch; never commit to `main`. Commit and push only when asked. Never merge
  pull requests.
- Spending money (RunPod) and changing what the bot plays need the owner's explicit go-ahead
  each time. The one exception is the automatic round on the box, which spends within the monthly
  cap the owner set in the box's `.env`.
