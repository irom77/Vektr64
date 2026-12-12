# Opening book and tablebases Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Lichess bot plays book moves from a polyglot book built from Lichess broadcast
games, plays 3–5-piece endgames from local Syzygy files and 6–7-piece endgames from Lichess's
online tablebase.

**Architecture:** A new module `ops/src/vektr_ops/book.py` reads broadcast PGNs and writes a
polyglot file; a new `vektr-ops book` command downloads the months and calls it. A shell script
fetches Syzygy. `render` (botconfig) points lichess-bot at the files and switches each local
source off when its files are missing. `status` reports all three.

**Tech Stack:** Python 3.12, typer, python-chess (`chess.pgn`, `chess.polyglot`), `zstandard`
(new), bash + curl.

**Spec:** `docs/superpowers/specs/2026-12-11-book-and-tablebases-design.md`

## Global Constraints

- Tests: `uv run --project ops pytest ops/tests`. No test reaches the network (the autouse
  `no_network` fixture in `ops/tests/conftest.py` raises); downloads are monkeypatched.
- Book file: `bot/book/vektr.bin`. Downloads: `state/book/lichess_db_broadcast_YYYY-MM.pgn.zst`.
  Syzygy: `bot/syzygy/`. `bot/book/` and `bot/syzygy/` are git-ignored (`state/` already is).
- Broadcast URL: `https://database.lichess.org/broadcast/lichess_db_broadcast_YYYY-MM.pgn.zst`.
- `book` defaults: `--months 12`, `--min-elo 2400`, `--plies 20`, `--min-games 5`.
- Weight: score for the side that played the move = 2 per win + 1 per draw; if the largest score
  exceeds 65535, every weight is scaled by `65535 / max_score` (rounded, at least 1 for a nonzero
  score).
- Polyglot entry: 16 bytes big-endian `>QHHI` (key, move, weight, learn=0), sorted by key then
  move. Key: `chess.polyglot.zobrist_hash(board)`. Move: `to | from << 6 | promo << 12` with
  promo n=1 b=2 r=3 q=4; castling is encoded king-to-rook (e1h1, e1a1, e8h8, e8a8).
- Template: `polyglot` enabled, `selection: weighted_random`, `max_depth: 10`, `min_weight: 1`,
  `normalization: none`; `lichess_bot_tbs.syzygy` enabled, `max_pieces: 5`,
  `move_quality: best`; `online_moves.online_egtb` enabled, `source: lichess`, `max_pieces: 7`,
  `min_time: 20`, `move_quality: best`. `chessdb_book`, `lichess_cloud_analysis`,
  `lichess_opening_explorer`, `gaviota` stay off. Draw/resign settings unchanged.
- Syzygy is "present" only with all 290 files (145 `.rtbw` + 145 `.rtbz`) in `bot/syzygy/`.
- No HTTP request carries personal details: User-Agent is `vektr-ops`.
- Docs: `docs/runbook.md` "All commands" table, `docs/hermes.md` (commands table, status
  explanation, paste-in prompt), `docs/box.md`, `TODO.md`.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Commit on branch
  `book-and-tablebases`; never push.

## Review Focus

- A broadcast month not yet published (404) or a network failure mid-download: `book` warns,
  skips that month, keeps no partial file, and still builds from the rest. → Task 2 test.
- Games with `WhiteElo`/`BlackElo` missing or `?`, result `*`, a `FEN`/`SetUp` header or a
  non-standard `Variant`: skipped, never crash. → Task 1 test.
- Castling and promotions round-trip through `chess.polyglot.open_reader`. → Task 1 test.
- `book` that ends with zero entries must not overwrite an existing `bot/book/vektr.bin`. →
  Task 2 test.
- A machine with no book and no Syzygy renders both off and still has `online_egtb` on;
  `play --dry-run` shows absolute paths. → Task 3 test.

---

### Task 1: Book builder module

**Files:**
- Create: `ops/src/vektr_ops/book.py`
- Create: `ops/tests/test_book.py`
- Modify: `ops/pyproject.toml` (add `"zstandard>=0.22"` to dependencies; run `uv lock --project ops`)

**Interfaces:**
- Produces:
  - `Counts = dict[tuple[int, int], list[int]]` — `(key, move16) -> [score, games]`
  - `encode_move(board: chess.Board, move: chess.Move) -> int`
  - `tally(pgn: TextIO, counts: Counts, *, min_elo: int, plies: int) -> int` — adds every
    kept game's first `plies` moves into `counts`, returns games kept.
  - `entries(counts: Counts, min_games: int) -> list[tuple[int, int, int]]` — `(key, move, weight)`
    for moves with `games >= min_games`, weights per Global Constraints, sorted.
  - `write_book(path: Path, rows: list[tuple[int, int, int]]) -> None` — atomic (temp file in
    the same directory, then `os.replace`); creates the parent directory.
  - `open_month(path: Path) -> TextIO` — a text stream over a `.pgn.zst` file (zstandard
    `stream_reader` wrapped in `io.TextIOWrapper`, utf-8, `errors="replace"`).

- [ ] **Step 1: Write the failing tests** in `ops/tests/test_book.py`, with a tiny PGN string
  fixture (6–8 games written in the test) covering: two 2500-rated games `1. e4 e5 2. Nf3` won by
  White and drawn; one game with `WhiteElo "?"`; one with `Result "*"`; one with a `FEN` header;
  one with a 2300 player; a short game where White castles (`1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5
  4. O-O`); a game with a promotion (use a `min_games=1` build and a FEN-free line that reaches a
  promotion, or test `encode_move` directly on a board set up with `chess.Board(fen)`).
  - `test_tally_keeps_only_rated_finished_standard_games` — `tally(..., min_elo=2400, plies=20)`
    returns the number of qualifying games only.
  - `test_score_counts_wins_and_draws_for_the_mover` — e4 from the start position has
    `score == 2*wins + draws` and `games` equal to the qualifying games that played it; for
    Black's `e5` the score counts Black's results.
  - `test_plies_limit` — with `plies=1` only start-position moves are counted.
  - `test_min_games_drops_rare_moves` — `entries(counts, min_games=k)` drops moves with fewer games.
  - `test_weights_scaled_to_16_bits` — counts with a score of 200000 produce max weight 65535
    and a small nonzero score stays ≥ 1.
  - `test_written_book_reads_back` — `write_book` then `chess.polyglot.open_reader`: the start
    position yields `e4` with the expected weight; the castling position yields `O-O`
    (`board.is_castling(entry.move)`); a promotion move encoded with `encode_move` reads back
    as the same move with `promotion == chess.QUEEN`; the file length is `16 * len(rows)`.
  - `test_open_month_reads_zstd` — compress the PGN fixture with `zstandard` into `tmp_path`,
    `tally(open_month(path), ...)` gives the same count as the plain text.

- [ ] **Step 2: Run** `uv run --project ops pytest ops/tests/test_book.py -v` — expect import
  failures.

- [ ] **Step 3: Implement `book.py`.** Parse with `chess.pgn.read_game(pgn, Visitor=...)` using
  a visitor that skips variations and stops recording moves after `plies` (subclass
  `chess.pgn.GameBuilder` or `BaseVisitor`; reject on headers before replaying moves where
  possible). Skip: missing or non-integer Elo, either Elo `< min_elo`, Result not in
  `1-0`, `0-1`, `1/2-1/2`, a `FEN` or `SetUp` header, a `Variant` other than `Standard`, a game
  with parse errors (`game.errors`). A 12-month build should take minutes, not hours.

- [ ] **Step 4: Run** the tests — PASS, then the full suite `uv run --project ops pytest ops/tests`.

- [ ] **Step 5: Commit** `ops/pyproject.toml ops/uv.lock ops/src/vektr_ops/book.py ops/tests/test_book.py`
  — "Ops: build a polyglot book from PGN".

### Task 2: `vektr-ops book` command

**Files:**
- Modify: `ops/src/vektr_ops/book.py` (download helpers)
- Modify: `ops/src/vektr_ops/cli.py` (new command `book`)
- Modify: `ops/tests/test_book.py`, `ops/tests/test_cli.py`
- Modify: `.gitignore` (add `bot/book/` and `bot/syzygy/`)
- Modify: `docs/runbook.md` (All commands table row + a short "Opening book and tablebases"
  section: how to build, how to fetch Syzygy, credit "Lichess broadcast database, CC BY-SA 4.0,
  database.lichess.org", that the book is not committed and why)

**Interfaces:**
- Consumes: Task 1 (`tally`, `entries`, `write_book`, `open_month`).
- Produces:
  - `month_names(today: datetime.date, months: int) -> list[str]` — the last `months` complete
    months before `today`'s month, newest first, as `YYYY-MM` (today 2026-12-11, months 2 →
    `["2026-11", "2026-10"]`; January wraps to the previous year).
  - `fetch(url: str, dest: Path) -> None` — urllib download with User-Agent `vektr-ops`,
    timeout 60, written to `dest.with_suffix(".part")` then renamed; raises `OSError` on
    failure (HTTP 404 included) leaving no `.part` file behind.
  - `download_months(names: list[str], directory: Path, fetch=fetch) -> list[Path]` — skips
    files already present; on `OSError` prints `warning: <name> not downloaded: <error>` and
    continues; returns the paths that exist.
  - `book_path(bot_dir: Path) -> Path` = `bot_dir / "book" / "vektr.bin"` (used by Tasks 3 and 4).

- [ ] **Step 1: Write the failing tests:**
  - `test_month_names` — the two examples above plus `date(2027, 1, 5), 2 → ["2026-12", "2026-11"]`.
  - `test_download_skips_present_and_survives_failures` — fake `fetch` that writes bytes for one
    name, raises `OSError("HTTP Error 404")` for another; a pre-existing file is not fetched again.
  - In `test_cli.py`: `test_book_builds_from_downloaded_months` — monkeypatch
    `vektr_ops.cli.repo_root` to `tmp_path` and `vektr_ops.book.fetch` to write the zstd fixture;
    `vektr-ops book --months 1 --min-games 1` exits 0, `tmp_path/bot/book/vektr.bin` exists, the
    output names the game, position and entry counts.
  - `test_book_with_no_entries_keeps_the_old_book` — a pre-existing `vektr.bin` with known bytes;
    a fetch that fails for every month → exit code 1, message `no book entries`, file unchanged.

- [ ] **Step 2: Run** them — FAIL.

- [ ] **Step 3: Implement.** `book` command options `--months/--min-elo/--plies/--min-games` with
  the defaults in Global Constraints; downloads into `root/state/book/`, tallies every file,
  writes `book_path(root / "bot")`, prints
  `games: <n>, positions: <p>, entries: <e>; wrote bot/book/vektr.bin` (positions = distinct keys).
  Help text: "Build the bot's opening book from Lichess broadcast games."

- [ ] **Step 4: Run** the full suite — PASS.

- [ ] **Step 5: Docs** — runbook table row:
  `| book | Downloads Lichess broadcast games and builds the bot's opening book bot/book/vektr.bin; restart vektr64 to use it | writes state/book/ and bot/book/ | [Opening book and tablebases](#opening-book-and-tablebases) |`
  plus the section. Commit — "Ops: vektr-ops book builds the opening book from Lichess broadcasts".

### Task 3: Template, render and the Syzygy script

**Files:**
- Modify: `bot/config.template.yml` (values in Global Constraints; `book.standard` and
  `syzygy.paths` hold `FILLED_BY_VEKTR_OPS`)
- Modify: `ops/src/vektr_ops/botconfig.py`, `ops/src/vektr_ops/cli.py` (`play` passes `bot_dir`)
- Modify: `ops/tests/test_botconfig.py`
- Create: `deploy/fetch-syzygy.sh` (executable)
- Modify: `deploy/install-box.sh` only to print a hint at the end: run `deploy/fetch-syzygy.sh`
  and `vektr-ops book` (it does not run them)

**Interfaces:**
- Consumes: `book_path(bot_dir)` from Task 2.
- Produces:
  - `SYZYGY_FILES = 290`
  - `syzygy_count(bot_dir: Path) -> int` — number of `*.rtbw` + `*.rtbz` in `bot_dir / "syzygy"`
    (0 when the directory is missing).
  - `render(template, *, engine_dir, engine_name, hash_mb, threads=1, bot_dir: Path) -> dict` —
    as today, plus: `polyglot.book.standard = [str(book_path(bot_dir))]` and
    `polyglot.enabled = template value and that file exists`; `syzygy.paths =
    [str(bot_dir / "syzygy")]` and `syzygy.enabled = template value and syzygy_count == 290`.
    `online_egtb` is left as the template has it.

- [ ] **Step 1: Write the failing tests** (update existing `render` calls to pass `bot_dir=tmp_path`):
  - `test_template_turns_on_book_and_tablebases` — template values per Global Constraints,
    online books and gaviota off, draw/resign unchanged (`offer_draw_for_egtb_zero` false,
    `resign_enabled` false).
  - `test_render_without_files_turns_local_sources_off` — empty `tmp_path`: polyglot and syzygy
    disabled, `online_egtb.enabled` True, paths absolute under `tmp_path`.
  - `test_render_with_files_turns_them_on` — create `tmp_path/book/vektr.bin` and 145 `.rtbw` +
    145 `.rtbz` empty files: both enabled.
  - `test_partial_syzygy_stays_off` — 289 files: syzygy disabled.

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** full suite — PASS.

- [ ] **Step 5: `deploy/fetch-syzygy.sh`.** `set -euo pipefail`; runs from the repo root
  (`cd "$(dirname "$0")/.."`); for each of `3-4-5-wdl` and `3-4-5-dtz` under
  `https://tablebase.lichess.ovh/tables/standard/`, reads the directory listing with curl,
  extracts the `.rtbw`/`.rtbz` names, downloads each missing one to `bot/syzygy/<name>.part`
  with `curl -fsSL --retry 3 -A vektr-ops` and renames it; prints `syzygy: <n> of 290 files`
  at the end and exits 1 if fewer than 290. Check with `bash -n deploy/fetch-syzygy.sh` and
  `shellcheck` if installed. Do not run the download in the task (1 GB); verifying the listing
  parse with one `curl` of the WDL listing is fine.

- [ ] **Step 6: Commit** — "Bot: turn on the book, local Syzygy and the online tablebase".

### Task 4: Status line and docs

**Files:**
- Modify: `ops/src/vektr_ops/cli.py` (`status`)
- Modify: `ops/tests/test_cli.py`
- Modify: `docs/hermes.md`, `docs/runbook.md`, `docs/box.md`, `TODO.md`

**Interfaces:**
- Consumes: `book_path`, `syzygy_count`, `SYZYGY_FILES`, the template.
- Produces: one `status` line right after `bot threads:`, format exactly:
  `book: <E> entries | none, syzygy: <n> of 290 files, online tablebase: on | off`
  (`<E>` = file size // 16; "online tablebase" reads `online_moves.online_egtb.enabled` from
  `bot/config.template.yml`; if the template cannot be read, print `off`).

- [ ] **Step 1: Write the failing tests** — `test_status_shows_book_and_tablebases` (tmp root with
  a 32-byte book, no syzygy, the real template copied in → `book: 2 entries, syzygy: 0 of 290
  files, online tablebase: on`) and `test_status_without_book` (`book: none`).
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** full suite — PASS.
- [ ] **Step 5: Docs.**
  - `hermes.md`: the status example gains the line; an explanation bullet (book moves come
    first in the opening, then the engine; Syzygy up to 5 pieces, online tablebase up to 7 with
    at least 20 s on the clock; `none`/`0 of 290` means not installed yet; the line shows files
    and the template, the running service picks them up only after a `vektr64` restart); the
    paste-in prompt's sentence about `bot threads` gains this line; the commands table row for
    `status` mentions it.
  - runbook: the `status` row mentions book and tablebases.
  - `box.md`: disk use (~1 GB Syzygy, broadcast downloads ~200 MB in `state/book/`), the book
    is built on the box and git-ignored (CC BY-SA), a pull alone doesn't change play until a
    `vektr64` restart.
  - `TODO.md`: mark the book/tablebase item done, pointing at the spec and noting that the box
    still needs `vektr-ops book`, `deploy/fetch-syzygy.sh` and a restart with the owner's go-ahead.
- [ ] **Step 6: Commit** — "Ops: status shows the book and tablebases; docs".
