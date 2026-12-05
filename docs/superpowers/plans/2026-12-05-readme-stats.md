# README Rating Chart and Bot Leaderboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A daily GitHub Action publishes `rating.svg` (Vektr64's blitz rating chart with its bot
leaderboard position) and `LEADERBOARD.md` (bot blitz top 10 plus Vektr64's row) to a standalone
`stats` branch, and the README shows both.

**Architecture:** A pure module `ops/src/vektr_ops/readme.py` parses the libot-lb board and
renders the two files; a `vektr-ops readme-stats --out DIR` command fetches the sources and writes
them; `.github/workflows/stats.yml` runs it daily into a worktree of the `stats` branch and pushes
when something changed.

**Tech Stack:** Python 3.12 (`ops/`, uv, typer, pytest), standard library only (urllib, re); GitHub
Actions with `astral-sh/setup-uv`.

**Spec:** `docs/superpowers/specs/2026-12-05-readme-stats-design.md`

## Global Constraints

- Account: `Vektr64` (`page.ACCOUNT`); match board names case-insensitively.
- Board URL: `https://raw.githubusercontent.com/TheYoBots/libot-lb/master/bot_leaderboard/blitz.md`.
- Rating history: `page.LICHESS + "/rating-history"` through `page.fetch_json`, the blitz entry (matched case-insensitively),
  points `[y, m (0-based), d, rating]` (as `page.collect` reads them).
- Not-on-board wording, exactly: `not on the bot leaderboard today`.
- The workflow's only secret is `LICHESS_READ_TOKEN` (a no-scope Lichess token), sent as `Authorization: Bearer` to lichess.org only and never printed; permissions `contents: write` only.
- The workflow never touches `main`; it commits only to `stats`, and only when a file changed.
- No new dependencies in `ops/pyproject.toml`.

## Review Focus

- A board fetch that returns an HTML error page or an empty body: parses to no rows, treated as
  "board unavailable", never as an empty leaderboard written over a good one.
- Vektr64 inside the top 10: its row is marked in place (bold), no `…` row and no duplicate row.
- Bot names with `-`, `_` and digits (`@c-t-r-l`, `@styx_reckless`, `@PARTNER3615DIAGO`) parse.
- Rating history with fewer than two blitz points, or no `Blitz` entry: the command fails and
  writes nothing.
- The account written in another case on the board (`@vektr64`) is still found.

---

### Task 1: `readme.py` — parse the board, render the leaderboard and the chart

**Files:**
- Create: `ops/src/vektr_ops/readme.py`
- Test: `ops/tests/test_readme.py`

**Interfaces:**
- Consumes: `page.ticks(low, high, count=4) -> list[float]`, `page.positions(labels) -> list[float]`.
- Produces:
  - `BOARD_URL: str` (the board URL above)
  - `@dataclass(frozen=True) class BoardRow: rank: int; name: str; rating: int`
  - `parse_board(text: str) -> list[BoardRow]`: rows matching `^#(\d+)\|@?([\w-]+)\|(\d+)\s*$`,
    in file order; everything else ignored.
  - `find(rows: list[BoardRow], account: str) -> BoardRow | None` (case-insensitive name match).
  - `leaderboard_md(rows: list[BoardRow], account: str, today: str) -> str`
  - `unavailable_md(today: str) -> str`
  - `rating_svg(history: list[tuple[str, int]], row: BoardRow | None, total: int) -> str`

- [ ] **Step 1: Write the failing tests** in `ops/tests/test_readme.py`

```python
from vektr_ops import readme
from vektr_ops.readme import BoardRow

BOARD = "Rank|Bot|Rating\n---|---|---\n#1|@TesT-Z|3026\n#2|@c-t-r-l|2985\n#3|@styx_reckless|2980\n" + "".join(
    f"#{i}|@Bot{i}|{3000 - i}\n" for i in range(4, 12)
) + "#212|@Vektr64|2420\n#515|@PARTNER3615DIAGO|609\n"

def test_parse_board_reads_rows_and_names_with_dashes_underscores_digits():
    rows = readme.parse_board(BOARD)
    assert rows[0] == BoardRow(1, "TesT-Z", 3026)
    assert rows[1].name == "c-t-r-l" and rows[2].name == "styx_reckless"
    assert rows[-1] == BoardRow(515, "PARTNER3615DIAGO", 609) and len(rows) == 13

def test_parse_board_of_an_html_page_is_empty():
    assert readme.parse_board("<!DOCTYPE html><html>404</html>") == []
    assert readme.parse_board("") == []

def test_find_ignores_case():
    assert readme.find(readme.parse_board(BOARD.replace("@Vektr64", "@vektr64")), "Vektr64").rank == 212
    assert readme.find(readme.parse_board(BOARD), "Nobody") is None

def test_leaderboard_has_top_10_a_gap_and_the_bots_row():
    md = readme.leaderboard_md(readme.parse_board(BOARD), "Vektr64", "2026-12-05")
    lines = [l for l in md.splitlines() if l.startswith("|")]
    assert lines[0] == "| Rank | Bot | Blitz |"
    assert "[TesT-Z](https://lichess.org/@/TesT-Z)" in lines[2] and "3026" in lines[2]
    assert lines[12] == "| … | | |"
    assert lines[13] == "| **#212** | **[Vektr64](https://lichess.org/@/Vektr64)** | **2420** |"
    assert "Bot11" not in md
    assert "2026-12-05" in md and "of 13 bots" in md and "TheYoBots/libot-lb" in md

def test_leaderboard_marks_the_bot_in_place_when_in_top_10():
    board = BOARD.replace("#3|@styx_reckless|2980", "#3|@Vektr64|2980").replace("#212|@Vektr64|2420\n", "")
    md = readme.leaderboard_md(readme.parse_board(board), "Vektr64", "2026-12-05")
    assert "| **#3** | **[Vektr64](https://lichess.org/@/Vektr64)** | **2980** |" in md
    assert "…" not in md and md.count("Vektr64]") == 1

def test_leaderboard_when_the_bot_is_not_on_the_board():
    md = readme.leaderboard_md(readme.parse_board(BOARD.replace("#212|@Vektr64|2420\n", "")), "Vektr64", "2026-12-05")
    assert "Vektr64 is not on the bot leaderboard today" in md and "…" not in md

def test_unavailable_md_says_so_with_the_date():
    md = readme.unavailable_md("2026-12-05")
    assert "could not be read" in md and "2026-12-05" in md

HISTORY = [("2026-11-28", 2000), ("2026-12-01", 2300), ("2026-12-05", 2420)]

def test_rating_svg_is_standalone_and_titled_with_the_position():
    svg = readme.rating_svg(HISTORY, BoardRow(212, "Vektr64", 2420), 515)
    assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert "Vektr64 · Blitz 2420 · #212 of 515 bots" in svg
    assert "prefers-color-scheme:dark" in svg and "<path" in svg and svg.rstrip().endswith("</svg>")

def test_rating_svg_without_a_position():
    svg = readme.rating_svg(HISTORY, None, 0)
    assert "Vektr64 · Blitz 2420 · not on the bot leaderboard today" in svg
```

- [ ] **Step 2: Run them and see them fail**

Run: `uv run --project ops pytest ops/tests/test_readme.py -q`
Expected: FAIL, `cannot import name 'readme'`.

- [ ] **Step 3: Implement `ops/src/vektr_ops/readme.py`** with the interfaces above.

- `leaderboard_md`: heading `# Bot leaderboard: blitz`, one line with the source
  (`[libot-lb](https://github.com/TheYoBots/libot-lb)`), the date and `of {len(rows)} bots`, then
  the table: header `| Rank | Bot | Blitz |`, separator `|---|---|---:|`, the first 10 rows as
  `| #1 | [TesT-Z](https://lichess.org/@/TesT-Z) | 3026 |`, the account's row bolded cell by cell
  (as in the test) wherever it is; if it is below the top 10, `| … | | |` then its row; if it is
  absent, no gap row and the sentence `Vektr64 is not on the bot leaderboard today.` under the
  table, with one line on the board's rules (a rated blitz game this week, 50 games, deviation
  under 75).
- `unavailable_md`: the same heading and `The bot leaderboard could not be read on {today}.`
- `rating_svg`: a self-contained 720×260 SVG (`xmlns`, a `<style>` with the status page's light
  colours and a `@media (prefers-color-scheme:dark)` block with its dark ones, transparent
  background), a title text line at the top (`Vektr64 · Blitz {last rating} · #{rank} of {total}
  bots` or `… · not on the bot leaderboard today`), the grid from `page.ticks`, the line placed
  with `page.positions`, the latest value labelled at the line's end, first and last dates under
  the axis. The `·` separators are U+00B7.

- [ ] **Step 4: Run the tests and see them pass**

Run: `uv run --project ops pytest ops/tests/test_readme.py -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add ops/src/vektr_ops/readme.py ops/tests/test_readme.py
git commit -m "feat(ops): render the README rating chart and the bot leaderboard"
```

### Task 2: `vektr-ops readme-stats --out DIR`

**Files:**
- Modify: `ops/src/vektr_ops/cli.py` (new command next to `page`)
- Modify: `ops/src/vektr_ops/readme.py` (add `fetch_text`)
- Test: `ops/tests/test_cli.py`

**Interfaces:**
- Consumes: everything Task 1 produces; `page.fetch_json`, `page.LICHESS`, `page.ACCOUNT`.
- Produces: `readme.fetch_text(url: str) -> str` (urllib, 10 s timeout, UTF-8); the command
  `readme-stats` with option `--out PATH` (required).

- [ ] **Step 1: Write the failing tests** (monkeypatch `vektr_ops.page.fetch_json` and
  `vektr_ops.readme.fetch_text`; the Lichess payload is
  `[{"name": "Blitz", "points": [[2026, 10, 28, 2000], [2026, 11, 5, 2420]]}]`)

```python
def test_readme_stats_writes_both_files(cli, monkeypatch, tmp_path): ...
    # board = test_readme.BOARD; exit 0; out/rating.svg contains "#212 of 13 bots";
    # out/LEADERBOARD.md contains "**#212**"; output names both files
def test_readme_stats_fails_and_writes_nothing_without_rating_history(cli, monkeypatch, tmp_path): ...
    # fetch_json raises OSError -> exit 1, "rating history" in output, out/ has no files
    # same for a payload with no Blitz entry and for one with a single point
def test_readme_stats_keeps_the_old_leaderboard_when_the_board_is_unreadable(cli, monkeypatch, tmp_path): ...
    # out/LEADERBOARD.md pre-written "old"; fetch_text returns "<html>"; exit 0;
    # LEADERBOARD.md is still "old"; rating.svg says "not on the bot leaderboard today"
def test_readme_stats_writes_unavailable_when_there_is_no_old_leaderboard(cli, monkeypatch, tmp_path): ...
    # fetch_text raises OSError, empty out/: LEADERBOARD.md == readme.unavailable_md(<today>)
```

Each test asserts exactly what its comment says; `today` is UTC `date.today()` in ISO form.

- [ ] **Step 2: Run them and see them fail**

Run: `uv run --project ops pytest ops/tests/test_cli.py -q -k readme_stats`
Expected: FAIL, no such command.

- [ ] **Step 3: Implement** `readme_stats(out: Path)` in `cli.py`: read the history (any
  `OSError`/`ValueError`/`KeyError`/`TypeError`, no Blitz entry, or fewer than 2 points →
  `error: could not read the rating history` and exit 1 before writing); read the board (an
  exception or zero parsed rows → unavailable); create `out`, write `rating.svg`, then
  `LEADERBOARD.md` (`leaderboard_md` when the board was read; when not, leave an existing file,
  else write `unavailable_md`); print one line per file written or kept.

- [ ] **Step 4: Run the whole ops suite**

Run: `uv run --project ops pytest ops/tests -q`
Expected: all pass.

- [ ] **Step 5: Try it against the real sources**

Run: `uv run --project ops vektr-ops readme-stats --out /tmp/claude-1000/-home-irom-Vektr64/4e3f138c-b085-4478-b588-5adbc0466652/scratchpad/stats`
Expected: both files written; `LEADERBOARD.md` shows today's top 10 and Vektr64's row; open
`rating.svg` and check the chart and title look right.

- [ ] **Step 6: Commit**

```bash
git add ops/src/vektr_ops/cli.py ops/src/vektr_ops/readme.py ops/tests/test_cli.py
git commit -m "feat(ops): readme-stats writes the chart and the leaderboard"
```

### Task 3: Daily workflow, README, runbook, TODO

**Files:**
- Create: `.github/workflows/stats.yml`
- Modify: `README.md` (under the mermaid diagram, before "How the loop works")
- Modify: `docs/runbook.md` (new section after "The status page")
- Modify: `TODO.md`

**Interfaces:**
- Consumes: `uv run --project ops vektr-ops readme-stats --out out`.

- [ ] **Step 1: Write `.github/workflows/stats.yml`**: `on: schedule: cron "30 17 * * *"` and
  `workflow_dispatch`; `permissions: contents: write`; one job on `ubuntu-latest`:
  `actions/checkout@v4`, `astral-sh/setup-uv@v6`; then a step that sets the git identity to
  `github-actions[bot]` (`41898283+github-actions[bot]@users.noreply.github.com`) and adds a
  worktree `out` on `stats` (`git fetch origin stats` and `git worktree add -B stats out
  origin/stats` when the branch exists, else `git worktree add --orphan -b stats out`); then
  `uv run --project ops vektr-ops readme-stats --out out`; then in `out`: `git add -A`, and only
  if `git diff --cached --quiet` fails, commit `stats: <UTC date>` and `git push origin stats`.

- [ ] **Step 2: Check the workflow parses**

Run: `uv run --project ops python -c "import yaml,sys; d=yaml.safe_load(open('.github/workflows/stats.yml')); print(sorted(d[True] if True in d else d['on']))"`
Expected: `['schedule', 'workflow_dispatch']`.

- [ ] **Step 3: README**: insert

```markdown
[![Vektr64's blitz rating on Lichess](https://raw.githubusercontent.com/irom77/Vektr64/stats/rating.svg)](https://lichess.org/@/Vektr64)

Where it stands among bots: [bot leaderboard, top 10](https://github.com/irom77/Vektr64/blob/stats/LEADERBOARD.md) (updated daily).
```

- [ ] **Step 4: Runbook**: a section `## README chart and leaderboard`: what the workflow does and
  when (17:30 UTC daily), that it writes only to the `stats` branch, how to run it by hand (Actions
  → stats → Run workflow, or `vektr-ops readme-stats --out DIR` locally), that a failed rating
  fetch commits nothing, and where the board comes from (libot-lb and its rules).

- [ ] **Step 5: TODO**: replace the two owner's items "Add an auto-updating chart…" and
  "Maintain the bot leaderboard's Top 100…" with one open item: `README chart and LEADERBOARD.md
  (daily workflow to the stats branch): after merging, run the workflow once by hand (Actions →
  stats → Run workflow); archive this item when the README shows the chart.` Also drop the
  "Test polish from stage 5c" item (nothing was recorded for it) and add it to the archive under
  2026-12-05 as dropped.

- [ ] **Step 6: Commit**

```bash
git add .github/workflows/stats.yml README.md docs/runbook.md TODO.md TODO-archive.md
git commit -m "stats: daily workflow to the stats branch; README chart and leaderboard link"
```
