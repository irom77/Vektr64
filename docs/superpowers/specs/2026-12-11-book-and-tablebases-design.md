# Opening book and tablebases for the Lichess bot

## Why

To raise the bot's Lichess rating. A book saves clock time in the opening and avoids early
mistakes; tablebases play endgames with few pieces perfectly. Lichess allows both for bots. This
supersedes the "no opening book, no tablebases" non-goal in
`2026-12-10-threads-and-ponder-design.md`; the owner reversed it in TODO.md.

## Decisions (owner)

- Local book plus local 3–5-piece Syzygy, plus Lichess's online tablebase for 6–7 pieces.
- The book is built by us from Lichess game data, not downloaded from a third-party book site.

## Approaches considered

- Online only (opening explorer or chessdb, online tablebase): nothing on disk, but every lookup
  is a network call during the game. Not chosen.
- Local only: fast and offline, but no tablebase beyond 5 pieces (6-piece is about 150 GB). Not
  chosen.
- Local plus online tablebase for 6–7 pieces (chosen).
- For the book file: a freeware book (Perfect 2023, Cerebellum) has no clear license and no
  official download; building our own from Lichess data is reproducible (chosen).

## Design

How lichess-bot picks a move (pinned version): the polyglot book first, then the local
tablebases, then the online sources, then the engine. Each is a switch in
`bot/config.template.yml`.

1. **Book source.** The Lichess broadcast database (`database.lichess.org/broadcast/`): over-the-
   board games of titled events, about 17 MB a month, CC BY-SA 4.0. The monthly rated-games
   dumps are CC0 but around 30 GB a month, too large to scan routinely. Because of ShareAlike and
   a public repository, the built book is not committed: it is built on the box and git-ignored,
   and the docs credit the source.
2. **`vektr-ops book`.** It downloads the last `--months` (default 12) broadcast files into
   `state/book/` (kept, so reruns don't download again), and keeps games where both players
   have an Elo of at least `--min-elo` (default 2400) and the result is decisive or drawn
   (not `*`). It counts every move of the first `--plies` (default 20) half-moves and drops
   moves played fewer than `--min-games` times (default 5). Each move's weight is its score for
   the side that played it, as in polyglot books: 2 per win plus 1 per draw, scaled to fit the
   16-bit field. It writes a standard polyglot file (16-byte entries sorted by key) to
   `bot/book/vektr.bin`, atomically, and prints the game, position and entry counts.
3. **Syzygy.** `deploy/fetch-syzygy.sh` downloads the 145 WDL and 145 DTZ files of 3–5 pieces
   (about 1 GB) from `tablebase.lichess.ovh/tables/standard/` into `bot/syzygy/`
   (git-ignored). It skips files already present, so it can be rerun after a failure.
4. **Config.** The template turns on `polyglot` (selection `weighted_random`, `max_depth` 10),
   `lichess_bot_tbs.syzygy` (`max_pieces` 5, `move_quality` `best`) and
   `online_moves.online_egtb` (source `lichess`, `max_pieces` 7, `min_time` 20,
   `move_quality` `best`). The online books stay off. `render` (`ops/src/vektr_ops/botconfig.py`)
   fills in absolute paths and turns off the book or Syzygy when its files are missing, so a
   machine without them still plays and `play --dry-run` shows the effective config. Draw and
   resign settings are unchanged.
5. **Visibility.** `vektr-ops status` gets one line: whether the book is there (and its entry
   count), whether Syzygy is there (file count), and whether the online tablebase is on.
   `docs/hermes.md` and the runbook's "All commands" table gain `book`, the script and the
   status line.

## Not affected

The gate, the anchors and the tuning matches run the engine through fastchess with their own
opening positions; lichess-bot's book and tablebases are not involved, so measured strength
doesn't change.

## Rollout

Merging changes nothing on the box until the files exist there: after a pull the owner (or I,
with the owner's go-ahead) runs `vektr-ops book` and `deploy/fetch-syzygy.sh` and restarts
`vektr64` between games. Until then `render` keeps both local sources off. The online tablebase
switches on with the pull and restart, so that restart also needs the owner's go-ahead.

## Left to the builder

Parsing speed (python-chess is fine for about 200 MB of PGN), download progress output, test
fixtures (a tiny PGN; check entries with `chess.polyglot.open_reader`).
