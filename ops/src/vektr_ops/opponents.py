"""Who Vektr64 has played: each opponent's record and Lichess profile bio, and totals per engine family.

Everything comes from Lichess's public API: the game export for the opponents and results, the
bulk user endpoint for the bios. Opponents say which engine they run only in their bio, so the
families come from `opponent_groups.yaml`, kept by hand; see that file.
"""

import json
import re
import time
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import yaml

API = "https://lichess.org"
GROUPS_FILE = Path(__file__).with_name("opponent_groups.yaml")
BULK = 300  # the most ids /api/users takes in one request
RATE_LIMIT_WAIT_S = 60  # Lichess asks for a full minute's pause after a 429
ATTEMPTS = 5
NOT_PLAYED = {"created", "started", "aborted", "noStart"}
FORMULA_START = ("=", "+", "-", "@")  # a spreadsheet reads a cell starting so as a formula


@dataclass
class Record:
    name: str
    wins: int = 0
    draws: int = 0
    losses: int = 0

    @property
    def games(self) -> int:
        return self.wins + self.draws + self.losses

    @property
    def score(self) -> float:
        """Points per game for Vektr64: a win 1, a draw 0.5."""
        return (self.wins + self.draws / 2) / self.games if self.games else 0.0

    def wdl(self) -> str:
        return f"{self.wins}-{self.draws}-{self.losses}"


@dataclass
class Opponent:
    id: str
    record: Record
    kind: str = ""  # "BOT", another Lichess title, "closed", or "" for an untitled account
    bio: str = ""


def _request(url: str, token: str | None, accept: str, data: bytes | None = None):
    headers = {"Accept": accept, "User-Agent": "vektr-ops"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None:
        headers["Content-Type"] = "text/plain"
    return urllib.request.Request(url, data=data, headers=headers)


def open_url(request, sleep: Callable[[float], None] = time.sleep, opener=urllib.request.urlopen):
    """Opens `request`, waiting a minute and retrying when Lichess answers 429."""
    for attempt in range(ATTEMPTS):
        try:
            return opener(request, timeout=300)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == ATTEMPTS - 1:
                raise
            sleep(RATE_LIMIT_WAIT_S)
    raise AssertionError("unreachable")


def fetch_games(account: str, token: str | None, max_games: int = 0, opener=open_url) -> Iterator[dict]:
    """The account's finished games, newest first, as Lichess's JSON game objects."""
    url = f"{API}/api/games/user/{account}?moves=false&opening=false&clocks=false&evals=false"
    if max_games:
        url += f"&max={max_games}"
    with opener(_request(url, token, "application/x-ndjson")) as response:
        for line in response:
            if line.strip():
                yield json.loads(line)


def fetch_users(ids: Iterable[str], token: str | None, opener=open_url) -> dict[str, dict]:
    """Lichess user objects by id. Closed accounts come back with `disabled`; unknown ids are left out."""
    ids = list(ids)
    users: dict[str, dict] = {}
    for start in range(0, len(ids), BULK):
        body = ",".join(ids[start:start + BULK]).encode()
        with opener(_request(f"{API}/api/users", token, "application/json", body)) as response:
            for user in json.load(response):
                users[user["id"]] = user
    return users


def tally(games: Iterable[dict], account: str) -> dict[str, Record]:
    """Vektr64's record against each opponent, by Lichess id, most games first.

    Games that never really started (aborted) and games against the computer or an anonymous
    player are left out.
    """
    me = account.lower()
    records: dict[str, Record] = {}
    for game in games:
        if game.get("status") in NOT_PLAYED:
            continue
        players = game.get("players", {})
        white = players.get("white", {}).get("user", {})
        side = "white" if white.get("id") == me else "black"
        opponent = players.get("black" if side == "white" else "white", {}).get("user")
        if not opponent:
            continue
        record = records.setdefault(opponent["id"], Record(opponent.get("name", opponent["id"])))
        winner = game.get("winner")
        if winner is None:
            record.draws += 1
        elif winner == side:
            record.wins += 1
        else:
            record.losses += 1
    return dict(sorted(records.items(), key=lambda kv: (-kv[1].games, kv[0])))


def clean(text: str) -> str:
    """Free text from Lichess on one line, without control characters (terminal escapes, bidi marks).

    Bios are written by strangers: nothing in them may move the cursor, recolour or hide output.
    """
    text = "".join(ch if unicodedata.category(ch)[0] != "C" else " " for ch in text)
    return " ".join(text.split())


def describe(records: dict[str, Record], users: dict[str, dict]) -> list[Opponent]:
    """Joins the records with the profiles: account kind and the bio on one line."""
    opponents = []
    for oid, record in records.items():
        user = users.get(oid, {})
        if user.get("disabled"):
            kind = "closed"
        else:
            kind = user.get("title", "")
        bio = clean(user.get("profile", {}).get("bio") or "")
        record.name = clean(record.name)
        opponents.append(Opponent(oid, record, clean(kind), bio))
    return opponents


# --- Engine families -------------------------------------------------------------------------


@dataclass
class Rule:
    """Holds when every condition it sets holds."""

    names: frozenset[str] | None = None  # Lichess ids, lower case
    no_bio: bool | None = None
    name_regex: re.Pattern | None = None
    bio_regex: re.Pattern | None = None
    bio_not_regex: re.Pattern | None = None

    def matches(self, opponent: Opponent) -> bool:
        if self.names is not None and opponent.id not in self.names:
            return False
        if self.no_bio is not None and (not opponent.bio) != self.no_bio:
            return False
        if self.name_regex and not self.name_regex.search(opponent.record.name):
            return False
        if self.bio_regex and not self.bio_regex.search(opponent.bio):
            return False
        if self.bio_not_regex and self.bio_not_regex.search(opponent.bio):
            return False
        return True


@dataclass
class Group:
    name: str
    rules: list[Rule] = field(default_factory=list)  # any one is enough
    default: bool = False


RULE_KEYS = {"names", "no_bio", "name_regex", "bio_regex", "bio_not_regex"}


def _rule(raw: dict) -> Rule:
    unknown = set(raw) - RULE_KEYS
    if unknown or not raw:
        raise ValueError(f"a rule needs some of {sorted(RULE_KEYS)}, got {sorted(raw)}")

    def regex(key):
        return re.compile(raw[key], re.IGNORECASE) if key in raw else None

    names = raw.get("names")
    return Rule(
        names=frozenset(str(n).lower() for n in names) if names is not None else None,
        no_bio=raw.get("no_bio"),
        name_regex=regex("name_regex"),
        bio_regex=regex("bio_regex"),
        bio_not_regex=regex("bio_not_regex"),
    )


def load_groups(text: str) -> list[Group]:
    """The ordered groups of `opponent_groups.yaml`; exactly one must be the default."""
    groups = []
    for raw in yaml.safe_load(text)["groups"]:
        groups.append(Group(raw["name"], [_rule(r) for r in raw.get("match", [])], bool(raw.get("default"))))
    if sum(g.default for g in groups) != 1:
        raise ValueError("exactly one group must have default: true")
    return groups


def classify(opponent: Opponent, groups: list[Group]) -> Group:
    """The first group with a rule that matches; the default group when none does."""
    for group in groups:
        if any(rule.matches(opponent) for rule in group.rules):
            return group
    return next(g for g in groups if g.default)


def by_group(opponents: list[Opponent], groups: list[Group]) -> list[tuple[Group, Record, list[Opponent]]]:
    """Per group, in the file's order: the summed record and its opponents."""
    members: dict[str, list[Opponent]] = {g.name: [] for g in groups}
    for opponent in opponents:
        members[classify(opponent, groups).name].append(opponent)
    out = []
    for group in groups:
        total = Record(group.name)
        for o in members[group.name]:
            total.wins += o.record.wins
            total.draws += o.record.draws
            total.losses += o.record.losses
        out.append((group, total, members[group.name]))
    return out


# --- Output -----------------------------------------------------------------------------------


def opponents_table(opponents: list[Opponent], bio_width: int = 120) -> str:
    lines = [f"{'opponent':<24} {'type':<6} {'games':>5}  {'W-D-L':<10} bio"]
    for o in opponents:
        bio = o.bio if len(o.bio) <= bio_width else o.bio[:bio_width - 1] + "…"
        lines.append(f"{o.record.name:<24} {o.kind:<6} {o.record.games:>5}  {o.record.wdl():<10} {bio}".rstrip())
    return "\n".join(lines)


def groups_table(rows: list[tuple[Group, Record, list[Opponent]]], members: bool = False) -> str:
    lines = ["| Group | Opponents | Games | W-D-L | Score |", "|---|---:|---:|---|---:|"]
    total = Record("All")
    count = 0
    for group, record, opps in rows:
        score = f"{100 * record.score:.0f}%" if record.games else "–"
        lines.append(f"| {group.name} | {len(opps)} | {record.games} | {record.wdl()} | {score} |")
        total.wins += record.wins
        total.draws += record.draws
        total.losses += record.losses
        count += len(opps)
    score = f"{100 * total.score:.0f}%" if total.games else "–"
    lines.append(f"| **All** | {count} | {total.games} | {total.wdl()} | {score} |")
    if members:
        for group, _, opps in rows:
            if opps:
                lines += ["", f"{group.name}: {', '.join(o.record.name for o in opps)}"]
    return "\n".join(lines)


def _cell(text: str) -> str:
    """A text cell a spreadsheet shows as text, never runs as a formula."""
    return "'" + text if text.startswith(FORMULA_START) else text


def csv_rows(opponents: list[Opponent], groups: list[Group]) -> list[list]:
    rows: list[list] = [["opponent", "type", "group", "games", "wins", "draws", "losses", "bio"]]
    for o in opponents:
        r = o.record
        rows.append([_cell(r.name), _cell(o.kind), classify(o, groups).name, r.games, r.wins, r.draws,
                     r.losses, _cell(o.bio)])
    return rows
