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
    assert "fetched 2026-12-05 (13 bots listed)" in md and "TheYoBots/libot-lb" in md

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

def test_rating_svg_when_the_board_could_not_be_read():
    svg = readme.rating_svg(HISTORY, None, 0, board_read=False)
    assert "Vektr64 · Blitz 2420 · leaderboard unavailable today" in svg
    assert "not on the bot leaderboard" not in svg

def test_rating_svg_without_a_position():
    svg = readme.rating_svg(HISTORY, None, 0)
    assert "Vektr64 · Blitz 2420 · not on the bot leaderboard today" in svg

def put_run(store, run, elapsed_s):
    import json

    store.write_bytes("nets", f"runs/{run}/run.json", json.dumps({"elapsed_s": elapsed_s}).encode())

def test_training_dates_are_the_days_of_runs_of_ten_minutes_or_more(store):
    put_run(store, "smoke-20261128", 60.0)
    put_run(store, "first-20261128", 2700.0)
    put_run(store, "h512-180-20261201", 10800.0)
    put_run(store, "h512-20261201", 2700.0)
    put_run(store, "auto-20261204-1", 10800.0)
    put_run(store, "nodate", 2700.0)
    store.write_bytes("nets", "runs/auto-20261206-1/net.vknn", b"training, no run.json yet")
    assert readme.training_dates(store) == ["2026-11-28", "2026-12-01", "2026-12-04"]

def test_training_dates_skip_a_broken_run_file(store):
    store.write_bytes("nets", "runs/bad-20261129/run.json", b"not json")
    store.write_bytes("nets", "runs/list-20261130/run.json", b"[1, 2]")
    put_run(store, "gen2-20261129", 2700.0)
    assert readme.training_dates(store) == ["2026-11-29"]

def test_rating_svg_marks_training_days_inside_the_history():
    svg = readme.rating_svg(HISTORY, None, 0, trainings=["2026-11-20", "2026-11-28", "2026-12-03"])
    assert svg.count('<title>training run ') == 2
    assert "<title>training run 2026-12-03</title>" in svg and "2026-11-20" not in svg
    assert "training run</text>" in svg  # the legend
    # 12-03 is 5 of the 7 days from 11-28 to 12-05
    x = 48 + (720 - 48 - 56) * 5 / 7
    assert f'x1="{x:.1f}"' in svg
    assert svg.index('class="training"') < svg.index('class="series"')  # drawn under the series

def test_rating_svg_without_trainings_has_no_legend():
    svg = readme.rating_svg(HISTORY, None, 0)
    assert 'class="training"' not in svg and "training run" not in svg


# The next-training badge

from datetime import datetime, timezone  # noqa: E402

from helpers import A, B, store_with_champion  # noqa: E402
from vektr_ops import manifest  # noqa: E402
from vektr_ops.store import write_json  # noqa: E402

NET = "0123456789abcdef"
NOW = datetime(2026, 12, 9, 17, 30, tzinfo=timezone.utc)


def champion_store(tmp_path, net=NET):
    s = store_with_champion(tmp_path / "store", A)

    def change(m):
        m.get(A[:12]).net = net

    manifest.update(s, change)
    return s


def add_shard(store, when: str, net=NET, n=0):
    store.write_bytes("data", f"selfplay/{when}-{net}-irom-SEi-{n:04x}.vkd.gz", b"x")


def put_round(store, rid, status, started, net_parent=NET, newest_shard="", net="trained-net"):
    write_json(store, "nets", f"rounds/{rid}.json", {"id": rid, "status": status, "started": started,
               "net_parent": net_parent, "newest_shard": newest_shard, "net": net}, overwrite=True)


def hourly(store, start_hour, count, day="20261209", n0=0):
    """`count` shards, one every 20 minutes from `start_hour` on `day`."""
    for i in range(count):
        minutes = start_hour * 60 + i * 20
        add_shard(store, f"{day}T{minutes // 60:02d}{minutes % 60:02d}00Z", n=n0 + i)


def test_next_round_counts_new_shards_and_estimates_from_the_last_day(tmp_path):
    s = champion_store(tmp_path)
    put_round(s, "auto-20261206-1", "rejected", "2026-12-06T10:00:00Z",
              newest_shard=f"selfplay/20261207T004000Z-{NET}-irom-SEi-0002.vkd.gz")
    hourly(s, 0, 3, day="20261207")  # the round trained on these: not new
    hourly(s, 12, 36, day="20261208", n0=100)  # new; 19 of them (17:40 on) inside the last day
    hourly(s, 0, 52, n0=200)  # today 00:00 to 17:00
    head, detail = readme.next_round(s, NOW)
    # 88 new; 71 in the last day is 2.96 an hour (3.0 shown); 32 more take 10.8 hours: 04:19 UTC, up to the half hour, in Eastern time
    assert head == "Next training: 88 / 120 self-play shards · expected about 2026-12-09 23:30 EST"
    assert detail == "3.0 shards an hour over the last day · as of 2026-12-09 12:30 EST"


def test_next_round_waits_a_day_after_the_last_round_started(tmp_path):
    s = champion_store(tmp_path)
    put_round(s, "auto-20261209-1", "failed", "2026-12-09T12:00:00Z", net=None)
    hourly(s, 0, 52)
    hourly(s, 0, 72, day="20261208", n0=100)
    head, _ = readme.next_round(s, NOW)
    assert head == "Next training: 124 / 120 self-play shards · expected about 2026-12-10 07:00 EST"


def test_next_round_is_due_now_with_enough_shards(tmp_path):
    s = champion_store(tmp_path)
    hourly(s, 0, 52)
    hourly(s, 0, 72, day="20261208", n0=100)
    head, _ = readme.next_round(s, NOW)
    assert head == "Next training: 124 / 120 self-play shards · due now"


def test_next_round_has_no_estimate_without_recent_shards(tmp_path):
    s = champion_store(tmp_path)
    hourly(s, 0, 5, day="20261201")
    head, detail = readme.next_round(s, NOW)
    assert head == "Next training: 5 / 120 self-play shards · no estimate"
    assert detail == "no self-play shards in the last day · as of 2026-12-09 12:30 EST"


def test_next_round_notes_an_open_gate_test(tmp_path):
    s = champion_store(tmp_path)
    hourly(s, 0, 52)
    m = manifest.load(s)
    manifest.add_candidate(m, B, "2026-12-09T00:00:00Z")
    manifest.save(s, m)
    _, detail = readme.next_round(s, NOW)
    assert detail.endswith(" · a gate test is open, which slows self-play")


def test_next_round_shows_the_stage_of_an_open_round(tmp_path):
    s = champion_store(tmp_path)
    for status, words in [
        ("training", "training a network on a rented GPU"),
        ("trained", "trained, its gate test starts next"),
        ("gating", "in its gate test against the champion"),
    ]:
        put_round(s, "auto-20261209-1", status, "2026-12-09T12:00:00Z")
        head, detail = readme.next_round(s, NOW)
        assert head == f"Training round auto-20261209-1: {words}"
        assert detail == "started 2026-12-09 07:00 EST · as of 2026-12-09 12:30 EST"


def test_next_round_without_a_champion_network(tmp_path):
    s = champion_store(tmp_path, net=None)
    head, _ = readme.next_round(s, NOW)
    assert head == "Next training: waits for a champion with a network"


def test_next_round_svg_is_standalone_with_both_lines():
    svg = readme.next_round_svg(("Next training: 5 / 120 self-play shards · a<b", "as of now"))
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert "a&lt;b" in svg and "as of now" in svg
    assert 'aria-label="Next training: 5 / 120 self-play shards · a&lt;b"' in svg


def test_next_round_survives_a_round_with_a_bad_start_time(tmp_path):
    s = champion_store(tmp_path)
    put_round(s, "auto-20261209-1", "gating", "yesterday")
    assert readme.next_round(s, NOW) == ("Training round auto-20261209-1: in its gate test against the champion",
                                         "as of 2026-12-09 12:30 EST")
    put_round(s, "auto-20261209-1", "rejected", "yesterday")
    hourly(s, 0, 52)
    # the bad start time is skipped, not a crash: 68 more at 2.17 an hour is 31.4 hours
    assert readme.next_round(s, NOW)[0].endswith("expected about 2026-12-10 20:00 EST")


def test_next_round_times_are_eastern_daylight_time_in_summer(tmp_path):
    s = champion_store(tmp_path)
    _, detail = readme.next_round(s, datetime(2026, 7, 1, 16, 0, tzinfo=timezone.utc))
    assert detail == "no self-play shards in the last day · as of 2026-07-01 12:00 EDT"
