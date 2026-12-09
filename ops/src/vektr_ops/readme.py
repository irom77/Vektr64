"""The README chart, the next-training badge and the bot leaderboard: render Markdown and SVG."""

import html
import json
import re
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from vektr_ops import manifest, page, rounds, selfplay

BOARD_URL = "https://raw.githubusercontent.com/TheYoBots/libot-lb/master/bot_leaderboard/blitz.md"
SOURCE = "[libot-lb](https://github.com/TheYoBots/libot-lb)"
HEADING = "# Bot leaderboard: blitz"
ROW = re.compile(r"^#(\d+)\|@?([\w-]+)\|(\d+)\s*$")
TOP = 10
ACCOUNT = "Vektr64"
MIN_TRAINING_S = 600  # shorter runs are smoke tests
RUN_DAY = re.compile(r"-(\d{4})(\d{2})(\d{2})(?:-\d+)?$")
EASTERN = ZoneInfo("America/New_York")  # the badge's times, as the box's clock shows them
SHARD_TIME = re.compile(r"^(\d{8}T\d{6}Z)-")
STAGES = {
    "training": "training a network on a rented GPU",
    "trained": "trained, its gate test starts next",
    "gating": "in its gate test against the champion",
}


@dataclass(frozen=True)
class BoardRow:
    rank: int
    name: str
    rating: int


def fetch_text(url: str) -> str:
    with urllib.request.urlopen(url, timeout=10) as response:
        return response.read().decode("utf-8")


def parse_board(text: str) -> list[BoardRow]:
    rows = []
    for line in text.splitlines():
        match = ROW.match(line)
        if match:
            rows.append(BoardRow(int(match[1]), match[2], int(match[3])))
    return rows


def find(rows: list[BoardRow], account: str) -> BoardRow | None:
    return next((r for r in rows if r.name.lower() == account.lower()), None)


def training_dates(store) -> list[str]:
    """Days with a finished training run of ten minutes or more, from `nets:runs/<run>/run.json`.

    The day comes from the run's name (`...-YYYYMMDD` or `...-YYYYMMDD-n`); a run whose name has no
    day, or whose `run.json` cannot be read, is left out.
    """
    days = set()
    for path in store.list("nets", "runs/"):
        parts = path.split("/")
        if len(parts) != 3 or parts[2] != "run.json":
            continue
        match = RUN_DAY.search(parts[1])
        if not match:
            continue
        try:
            run = json.loads(store.read_bytes("nets", path) or b"null")
            day = date(int(match[1]), int(match[2]), int(match[3])).isoformat()
            if float(run["elapsed_s"]) >= MIN_TRAINING_S:
                days.add(day)
        except (ValueError, TypeError, KeyError):
            continue
    return sorted(days)


def _line(row: BoardRow, bold: bool) -> str:
    cells = [f"#{row.rank}", f"[{row.name}](https://lichess.org/@/{row.name})", str(row.rating)]
    if bold:
        cells = [f"**{c}**" for c in cells]
    return "| " + " | ".join(cells) + " |"


def leaderboard_md(rows: list[BoardRow], account: str, today: str) -> str:
    mine = find(rows, account)
    out = [
        HEADING,
        "",
        f"Source: {SOURCE}, fetched {today} ({len(rows)} bots listed).",
        "",
        "| Rank | Bot | Blitz |",
        "|---|---|---:|",
    ]
    top = rows[:TOP]
    out += [_line(r, r is mine) for r in top]
    if mine is not None and mine not in top:
        out += ["| … | | |", _line(mine, True)]
    if mine is None:
        out += [
            "",
            f"{account} is not on the bot leaderboard today.",
            "The board lists bots with a rated blitz game this week, at least 50 games and a rating "
            "deviation under 75.",
        ]
    return "\n".join(out) + "\n"


def unavailable_md(today: str) -> str:
    return f"{HEADING}\n\nThe bot leaderboard could not be read on {today}.\n"


def _css() -> str:
    # Colours come from the status page's tokens so the chart matches it.
    root = re.search(r":root\{[^}]*\}", page.STYLE).group(0)
    dark = re.search(r"@media \(prefers-color-scheme:dark\)\{:root\{[^}]*\}\}", page.STYLE).group(0)
    return (
        f"{root}\n{dark}\n"
        ".grid{stroke:var(--rule);stroke-width:1}.tick{fill:var(--muted);font-size:12px}\n"
        ".series{fill:none;stroke:var(--series);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}\n"
        ".training{stroke:var(--muted);stroke-width:1;stroke-dasharray:3 3}\n"
        ".value{fill:var(--text);font-size:13px;font-weight:600}.title{fill:var(--text);font-size:15px;font-weight:600}\n"
        "text{font-family:system-ui,-apple-system,'Segoe UI',sans-serif}"
    )


def _days(labels: list[str]) -> list[int] | None:
    try:
        return [date.fromisoformat(label).toordinal() for label in labels]
    except ValueError:
        return None


def rating_svg(
    history: list[tuple[str, int]],
    row: BoardRow | None,
    total: int,
    *,
    board_read: bool = True,
    trainings: list[str] = (),
) -> str:
    """The README chart; each day in `trainings` within the history is a dashed vertical line."""
    width, height = 720, 260
    left, right, top, bottom = 48, 56, 44, 28
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [v for _, v in history]
    if row:
        where = f"#{row.rank} of {total} bots"
    elif board_read:
        where = "not on the bot leaderboard today"
    else:
        where = "leaderboard unavailable today"
    title = html.escape(f"{ACCOUNT} · Blitz {values[-1]} · {where}")
    grid = page.ticks(min(values), max(values))
    low, high = grid[0], grid[-1]
    fractions = page.positions([d for d, _ in history]) if len(history) > 1 else [1.0]
    xs = [left + f * plot_w for f in fractions]
    ys = [top + (high - v) / (high - low) * plot_h for v in values]

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
        f'height="{height}" role="img" aria-label="{title}">',
        f"<style>{_css()}</style>",
        f'<text class="title" x="{left}" y="24">{title}</text>',
    ]
    for value in grid:
        y = top + (high - value) / (high - low) * plot_h
        out.append(f'<line class="grid" x1="{left}" x2="{left + plot_w}" y1="{y:.1f}" y2="{y:.1f}"/>')
        out.append(f'<text class="tick" x="{left - 8}" y="{y + 4:.1f}" text-anchor="end">{value:.0f}</text>')
    days, marks = _days([d for d, _ in history]), _days(list(trainings))
    if days and marks and days[-1] > days[0]:
        shown = [(m, t) for m, t in zip(marks, trainings) if days[0] <= m <= days[-1]]
        for m, label in shown:
            x = left + (m - days[0]) / (days[-1] - days[0]) * plot_w
            out.append(
                f'<line class="training" x1="{x:.1f}" x2="{x:.1f}" y1="{top}" y2="{top + plot_h}">'
                f"<title>training run {html.escape(label)}</title></line>"
            )
        if shown:
            lx = left + plot_w
            out.append(f'<line class="training" x1="{lx - 86}" x2="{lx - 86}" y1="12" y2="26"/>')
            out.append(f'<text class="tick" x="{lx}" y="24" text-anchor="end">training run</text>')
    path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(zip(xs, ys)))
    out.append(f'<path class="series" d="{path}"/>')
    out.append(f'<text class="value" x="{xs[-1] + 8:.1f}" y="{ys[-1] + 4:.1f}">{values[-1]}</text>')
    first, last = html.escape(history[0][0]), html.escape(history[-1][0])
    out.append(f'<text class="tick" x="{left}" y="{height - 6}">{first}</text>')
    out.append(f'<text class="tick" x="{left + plot_w}" y="{height - 6}" text-anchor="end">{last}</text>')
    out.append("</svg>")
    return "".join(out)


def _shard_time(path: str) -> datetime | None:
    match = SHARD_TIME.match(path.removeprefix(selfplay.PREFIX))
    if not match:
        return None
    return datetime.strptime(match[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)


def _started(r: dict) -> datetime | None:
    try:
        return datetime.strptime(r["started"], rounds.TIME).replace(tzinfo=timezone.utc)
    except (KeyError, TypeError, ValueError):
        return None


def _minute(t: datetime) -> str:
    """`t` in US Eastern time, e.g. `2026-12-09 18:00 EST` (EDT in summer)."""
    return t.astimezone(EASTERN).strftime("%Y-%m-%d %H:%M %Z")


def _half_hour_up(t: datetime) -> datetime:
    """`t` rounded up to the next :00 or :30, the times the box checks whether a round is due."""
    floor = t.replace(minute=t.minute - t.minute % 30, second=0, microsecond=0)
    return floor if floor == t else floor + timedelta(minutes=30)


def next_round(store, now: datetime) -> tuple[str, str]:
    """The badge's two lines: when the next training round is expected, or the stage of an open one.

    The estimate is what the store shows: the new self-play shards for the champion's network, the
    rate shards arrived at over the last 24 hours, and the day that must pass after a round starts.
    The box's switch and monthly cap are not in the store, so the estimate assumes both allow a round.
    """
    as_of = f"as of {_minute(now)}"
    found = rounds.load_rounds(store, skip_broken=True)
    current = next((r for r in reversed(found) if r.get("status") in rounds.OPEN), None)
    if current is not None:
        started = _started(current)
        return (
            f"Training round {current['id']}: {STAGES[current['status']]}",
            f"started {_minute(started)} · {as_of}" if started else as_of,
        )

    m = manifest.load(store)
    champion = m.champion_version()
    if champion is None or not champion.net:
        return "Next training: waits for a champion with a network", as_of
    seen = rounds.used_up_to(found, champion.net)
    count = len([p for p in selfplay.shards_for(store, champion.net) if p > seen])
    times = [t for p in store.list("data", selfplay.PREFIX) if (t := _shard_time(p)) is not None]
    rate = sum(now - timedelta(days=1) < t <= now for t in times) / 24
    head = f"Next training: {count} / {rounds.NEW_SHARDS} self-play shards · "

    ready = now if count >= rounds.NEW_SHARDS else None
    if ready is None and rate > 0:
        ready = now + timedelta(hours=(rounds.NEW_SHARDS - count) / rate)
    if ready is None:
        head += "no estimate"
    else:
        starts = [t for r in found if (t := _started(r)) is not None]
        if starts:
            ready = max(ready, max(starts) + timedelta(seconds=rounds.MIN_GAP_S))
        head += "due now" if ready <= now else f"expected about {_minute(_half_hour_up(ready))}"

    detail = f"{rate:.1f} shards an hour over the last day" if rate > 0 else "no self-play shards in the last day"
    detail += f" · {as_of}"
    if m.candidates():
        detail += " · a gate test is open, which slows self-play"
    return head, detail


def next_round_svg(lines: tuple[str, str]) -> str:
    """A two-line badge in the chart's style, to sit above it in the README."""
    width, height, left = 720, 52, 48
    head, detail = (html.escape(line) for line in lines)
    return "".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" role="img" aria-label="{head}">',
            f"<style>{_css()}</style>",
            f'<text class="title" x="{left}" y="20">{head}</text>',
            f'<text class="tick" x="{left}" y="42">{detail}</text>',
            "</svg>",
        ]
    )
