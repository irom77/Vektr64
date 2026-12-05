# README rating chart and bot leaderboard: design

Approved by the owner on 2026-12-05.

## Intent

Show anyone opening the repository how strong Vektr64 is and how it is trending, without anyone
touching it: the Lichess blitz rating over time with the bot's current position among all bots,
and the top of the bot blitz leaderboard with Vektr64's own row next to it.

## Goals

- A rating chart in the README, under the architecture diagram, refreshed daily.
- Vektr64's position on the bot leaderboard shown with the chart (inside the image, e.g.
  `Blitz 2420 · #212 of 515 bots`).
- A dedicated Markdown file, `LEADERBOARD.md`, linked from the README: the top 10 of the bot
  blitz leaderboard, a `…` row, then Vektr64's row (unless it is in the top 10 already, in which
  case its row is marked in place).

## Non-goals

- No history of the leaderboard position over time (only today's position).
- No other time controls than blitz (the only one the bot plays rated).
- No change to the status page on the box.

## Anti-goals

- A daily bot commit on `main`.
- Any secret with power in the workflow: its one secret is a Lichess token with no scopes
  (amended 2026-12-05, see below), and the bot's play token never leaves the box.
- A failed fetch wiping yesterday's good files.

## Amendment (2026-12-05, approved by the owner)

Lichess stopped serving rating history to anonymous requests (an empty list, for any account) and
renamed the perf in it from `Blitz` to `blitz`. The workflow therefore sends a Lichess token
with **no scopes** (it can only read public data), stored as the GitHub Actions secret
`LICHESS_READ_TOKEN`, as `Authorization: Bearer` to lichess.org only. Locally the command uses
`LICHESS_READ_TOKEN` from the environment, else `LICHESS_TOKEN` from `.env`. The status page
(`page.collect`), which reads the same history anonymously and looks for `Blitz`, gets the same
fix (it runs on the box, with `LICHESS_TOKEN` from `.env`). Perf names are matched
case-insensitively. libot-lb's default branch is `master`, so the board URL uses `master`.

## Constraints

- Lichess's own leaderboards exclude bots. The bot board comes from the community project
  [libot-lb](https://github.com/TheYoBots/libot-lb), which refreshes about once a day and
  publishes each board as Markdown at
  `https://raw.githubusercontent.com/TheYoBots/libot-lb/master/bot_leaderboard/blitz.md`
  (rows `#212|@Vektr64|2420` under a `Rank|Bot|Rating` header). Its rules drop a bot with no
  rated game that week, a provisional rating, fewer than 50 games, or a deviation of 75 or more.
- The rating history comes from `https://lichess.org/api/user/Vektr64/rating-history` (the same
  call `ops/src/vektr_ops/page.py` already makes).
- GitHub runs scheduled workflows only from the default branch, so the workflow lives on `main`.
- The image is shown through `<img>` on GitHub, so it must carry its own styles and read well in
  both GitHub themes (a `prefers-color-scheme` media query inside the SVG).

## Approaches

1. **A daily GitHub Action that writes to a standalone `stats` branch** (chosen). `main` stays
   free of bot commits; the README links to the files on `stats` by URL, so nothing is merged.
2. A daily GitHub Action that commits to `main`: the file sits next to the README, but `main`
   gets a bot commit every day, against the repository's rule.
3. The box's 10-minute sync timer generates and pushes: the box would need push rights to
   GitHub, and a box outage would stop the updates.

## Decided

- A new `ops` command, `vektr-ops readme-stats --out DIR`, writes `rating.svg` and
  `LEADERBOARD.md` into `DIR`. It reuses the chart code of `page.py` (`ticks`, `positions`), with
  a title line carrying the rating and the leaderboard position.
- If the rating history cannot be fetched, the command fails (non-zero) and writes nothing, so the
  workflow commits nothing and yesterday's files stay.
- The chart's title reads `not on the bot leaderboard today` when Vektr64 is not on the board and
  `leaderboard unavailable today` when the board cannot be read; `LEADERBOARD.md` says so too. If
  the board cannot be fetched at all, the command keeps the previous `LEADERBOARD.md` when one is
  in `DIR` (changed after the final review).
- `.github/workflows/stats.yml`: daily schedule plus a manual start. It checks out `stats`
  (creating it as an orphan branch on the first run), runs the command into that checkout,
  commits only when a file changed, and pushes. Permissions: `contents: write`.
- README: the chart (`https://raw.githubusercontent.com/irom77/Vektr64/stats/rating.svg`) under
  the diagram, linked to the bot's Lichess profile, and below it a link to
  `https://github.com/irom77/Vektr64/blob/stats/LEADERBOARD.md`.
- TODO: the "Top 100" item becomes this top 10; both items are archived once the first run has
  published the files.

## Left to the builder

- The exact schedule time (after libot-lb's usual refresh, which has landed between 03:00 and
  16:00 UTC; a daily run is enough).
- Chart size and colours, within the status page's palette.
- The commit message of the daily update.
