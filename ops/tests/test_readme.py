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
