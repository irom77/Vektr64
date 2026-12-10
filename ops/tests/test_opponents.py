import io
import json
import urllib.error

import pytest
from typer.testing import CliRunner

from vektr_ops import opponents as opp
from vektr_ops.cli import app


def game(white, black, winner=None, status="mate"):
    g = {"status": status, "players": {"white": {"user": {"id": white.lower(), "name": white}},
                                       "black": {"user": {"id": black.lower(), "name": black}}}}
    if winner:
        g["winner"] = winner
    return g


GAMES = [
    game("Vektr64", "FishBot", winner="white"),
    game("FishBot", "Vektr64", winner="white"),
    game("Vektr64", "FishBot", status="draw"),
    game("NnueBot", "Vektr64", winner="black"),
    game("Vektr64", "NnueBot", status="aborted"),
    {"status": "mate", "winner": "white",
     "players": {"white": {"user": {"id": "vektr64", "name": "Vektr64"}}, "black": {"aiLevel": 3}}},
]


def test_tally_counts_results_from_vektr64_s_side_and_skips_aborted_and_ai_games():
    records = opp.tally(GAMES, "Vektr64")
    assert list(records) == ["fishbot", "nnuebot"]  # most games first
    assert records["fishbot"].wdl() == "1-1-1" and records["fishbot"].name == "FishBot"
    assert records["nnuebot"].wdl() == "1-0-0" and records["nnuebot"].games == 1
    assert records["fishbot"].score == 0.5


def test_describe_reads_kind_and_flattens_the_bio():
    records = opp.tally(GAMES, "Vektr64")
    users = {"fishbot": {"id": "fishbot", "title": "BOT", "profile": {"bio": "Runs\n  Stockfish 17"}},
             "nnuebot": {"id": "nnuebot", "disabled": True}}
    fish, nnue = opp.describe(records, users)
    assert (fish.kind, fish.bio) == ("BOT", "Runs Stockfish 17")
    assert (nnue.kind, nnue.bio) == ("closed", "")


def opponent(name, bio="", wdl=(1, 0, 0)):
    return opp.Opponent(name.lower(), opp.Record(name, *wdl), "BOT", bio)


GROUPS = """
groups:
  - name: Stockfish
    match:
      - names: [StockfishBot]
  - name: Fish name, no bio
    match:
      - no_bio: true
        name_regex: "fish"
  - name: Unknown
    match:
      - no_bio: true
  - name: NNUE
    match:
      - bio_regex: "\\\\bNNUE\\\\b"
        bio_not_regex: "not NNUE"
  - name: Other
    default: true
"""


def test_classify_first_matching_group_wins_and_rules_combine_conditions():
    groups = opp.load_groups(GROUPS)
    group = lambda o: opp.classify(o, groups).name
    assert group(opponent("stockfishbot")) == "Stockfish"  # names ignore case, before the regex group
    assert group(opponent("GoldFish")) == "Fish name, no bio"
    assert group(opponent("GoldFish", bio="my own engine")) == "Other"
    assert group(opponent("Quiet")) == "Unknown"
    assert group(opponent("Net", bio="Rust engine, nnue eval")) == "NNUE"
    assert group(opponent("Hce", bio="NNNUE (Not NNUE) evaluation")) == "Other"


def test_load_groups_needs_exactly_one_default_and_known_keys():
    with pytest.raises(ValueError):
        opp.load_groups("groups:\n  - name: A\n    match: [{names: [x]}]\n")
    with pytest.raises(ValueError):
        opp.load_groups("groups:\n  - name: A\n    default: true\n    match: [{colour: white}]\n")


def test_the_shipped_groups_file_loads():
    groups = opp.load_groups(opp.GROUPS_FILE.read_text())
    assert sum(g.default for g in groups) == 1
    assert opp.classify(opponent("StockfishRouletteBot", bio="x"), groups).name.startswith("Stockfish")


def test_groups_table_sums_each_group_and_the_total():
    groups = opp.load_groups(GROUPS)
    rows = opp.by_group([opponent("StockfishBot", "x", (1, 1, 0)), opponent("A", "NNUE", (0, 1, 3)),
                         opponent("B", "NNUE", (2, 0, 0))], groups)
    table = opp.groups_table(rows, members=True)
    assert "| Stockfish | 1 | 2 | 1-1-0 | 75% |" in table
    assert "| NNUE | 2 | 6 | 2-1-3 | 42% |" in table
    assert "| Unknown | 0 | 0 | 0-0-0 | – |" in table
    assert "| **All** | 3 | 8 | 3-2-3 | 50% |" in table
    assert "NNUE: A, B" in table and "Unknown:" not in table


def test_opponents_table_shortens_long_bios():
    out = opp.opponents_table([opponent("X", "b" * 200)], bio_width=10)
    assert out.splitlines()[1].endswith("b" * 9 + "…")


def test_open_url_waits_a_minute_on_429_then_retries():
    calls, waits = [], []

    def opener(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
        return "ok"

    assert opp.open_url("req", sleep=waits.append, opener=opener) == "ok"
    assert waits == [60] and len(calls) == 2


def test_fetch_users_asks_in_batches_of_300():
    bodies = []

    def opener(request):
        ids = request.data.decode().split(",")
        bodies.append(ids)
        return io.BytesIO(json.dumps([{"id": i} for i in ids]).encode())

    users = opp.fetch_users([f"b{i}" for i in range(301)], None, opener=opener)
    assert [len(b) for b in bodies] == [300, 1] and len(users) == 301


def test_cli_lists_opponents_and_groups(monkeypatch, tmp_path):
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)
    monkeypatch.setattr(opp, "fetch_games", lambda account, token, max_games: iter(GAMES))
    monkeypatch.setattr(opp, "fetch_users", lambda ids, token: {
        "fishbot": {"id": "fishbot", "title": "BOT", "profile": {"bio": "Stockfish clone"}},
        "nnuebot": {"id": "nnuebot", "title": "BOT", "profile": {"bio": "Rust, NNUE"}}})
    r = CliRunner().invoke(app, ["opponents"])
    assert r.exit_code == 0, r.output
    assert "FishBot" in r.output and "1-1-1" in r.output and "Stockfish clone" in r.output

    out = tmp_path / "o.csv"
    r = CliRunner().invoke(app, ["opponents", "--groups", "--csv", str(out)])
    assert "| Original engine, NNUE evaluation | 1 | 1 | 1-0-0 | 100% |" in r.output
    assert "NnueBot,BOT,\"Original engine, NNUE evaluation\",1,1,0,0,\"Rust, NNUE\"" in out.read_text()


def test_cli_reports_lichess_unreachable(monkeypatch, tmp_path):
    monkeypatch.setattr("vektr_ops.cli.repo_root", lambda: tmp_path)

    def down(*a, **k):
        raise OSError("offline")

    monkeypatch.setattr(opp, "fetch_games", down)
    r = CliRunner().invoke(app, ["opponents"])
    assert r.exit_code == 1 and "could not read from Lichess" in r.output


def test_bios_lose_control_characters_and_csv_cells_cannot_be_formulas():
    records = opp.tally(GAMES, "Vektr64")
    users = {"fishbot": {"id": "fishbot", "title": "BOT",
                         "profile": {"bio": '=HYPERLINK("http://x")\x1b[2J\x1b]0;pwned\x07 ok\u202e'}}}
    fish, _ = opp.describe(records, users)
    assert "\x1b" not in fish.bio and "\x07" not in fish.bio and "\u202e" not in fish.bio
    assert fish.bio.endswith("ok")
    rows = opp.csv_rows([fish, opponent("-minus", "+1"), opponent("Plain", "fine")], opp.load_groups(GROUPS))
    assert rows[1][-1].startswith("'=HYPERLINK")
    assert rows[2][0] == "'-minus" and rows[2][-1] == "'+1"
    assert rows[3][0] == "Plain" and rows[3][-1] == "fine"
