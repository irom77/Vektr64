import copy
from pathlib import Path

import yaml

from vektr_ops.botconfig import SYZYGY_FILES, bot_threads, load_env, render

ROOT = Path(__file__).resolve().parents[2]


def tpl():
    return yaml.safe_load((ROOT / "bot/config.template.yml").read_text())


def test_render_sets_engine_and_hash(tmp_path):
    t = tpl()
    before = copy.deepcopy(t)
    c = render(t, engine_dir="/x/engine/target/release", engine_name="vektr", hash_mb=64, bot_dir=tmp_path)
    assert c["engine"]["dir"] == "/x/engine/target/release" and c["engine"]["name"] == "vektr"
    assert c["engine"]["uci_options"]["Hash"] == 64 and c["engine"]["uci_options"]["Threads"] == 1
    assert t == before


def test_template_pins_the_spec():
    c = tpl()
    assert c["challenge"]["concurrency"] == 1
    assert c["challenge"]["variants"] == ["standard"]
    assert c["challenge"]["time_controls"] == ["blitz"]
    assert c["matchmaking"]["allow_matchmaking"] is True
    assert c["matchmaking"]["challenge_mode"] == "rated"
    assert c["matchmaking"]["challenge_initial_time"] == [180, 300]
    assert c["matchmaking"]["challenge_increment"] == [2, 3]


def test_no_token_in_template_or_render():
    text = (ROOT / "bot/config.template.yml").read_text()
    assert "lip_" not in text


def test_env_overrides_dotenv(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("LICHESS_TOKEN=from_file\nOTHER=1\n")
    monkeypatch.setenv("LICHESS_TOKEN", "from_env")
    e = load_env(tmp_path)
    assert e["LICHESS_TOKEN"] == "from_env" and e["OTHER"] == "1"


def test_bot_threads_parses_and_defaults():
    assert bot_threads({}) == 1
    assert bot_threads({"VEKTR_BOT_THREADS": "3"}) == 3
    assert bot_threads({"VEKTR_BOT_THREADS": "0"}) == 1
    assert bot_threads({"VEKTR_BOT_THREADS": "x"}) == 1
    assert bot_threads({"VEKTR_BOT_THREADS": ""}) == 1


def test_render_sets_threads_and_ponder(tmp_path):
    many = render(tpl(), engine_dir="/e", engine_name="vektr", hash_mb=64, threads=3, bot_dir=tmp_path)
    assert many["engine"]["uci_options"]["Threads"] == 3 and many["engine"]["ponder"] is True
    one = render(tpl(), engine_dir="/e", engine_name="vektr", hash_mb=64, threads=1, bot_dir=tmp_path)
    assert one["engine"]["uci_options"]["Threads"] == 1 and one["engine"]["ponder"] is False


def make_syzygy(tmp_path, wdl=145, dtz=145):
    d = tmp_path / "syzygy"
    d.mkdir(exist_ok=True)
    for i in range(wdl):
        (d / f"T{i}.rtbw").write_bytes(b"")
    for i in range(dtz):
        (d / f"T{i}.rtbz").write_bytes(b"")


def do_render(tmp_path):
    return render(tpl(), engine_dir="/e", engine_name="vektr", hash_mb=64, bot_dir=tmp_path)


def test_template_turns_on_book_and_tablebases():
    e = tpl()["engine"]
    assert e["polyglot"] == {
        "enabled": True,
        "book": {"standard": ["FILLED_BY_VEKTR_OPS"]},
        "min_weight": 1,
        "selection": "weighted_random",
        "max_depth": 10,
        "normalization": "none",
    }
    s = e["lichess_bot_tbs"]["syzygy"]
    assert s["enabled"] is True and s["paths"] == ["FILLED_BY_VEKTR_OPS"]
    assert s["max_pieces"] == 5 and s["move_quality"] == "best"
    assert e["lichess_bot_tbs"]["gaviota"]["enabled"] is False
    o = e["online_moves"]
    assert o["online_egtb"] == {
        "enabled": True,
        "source": "lichess",
        "max_pieces": 7,
        "min_time": 10,
        "move_quality": "best",
    }
    for name in ("chessdb_book", "lichess_cloud_analysis", "lichess_opening_explorer"):
        assert o[name]["enabled"] is False
    assert e["draw_or_resign"]["offer_draw_for_egtb_zero"] is False
    assert e["draw_or_resign"]["resign_enabled"] is False


def test_render_without_files_turns_local_sources_off(tmp_path):
    e = do_render(tmp_path)["engine"]
    assert e["polyglot"]["enabled"] is False and e["lichess_bot_tbs"]["syzygy"]["enabled"] is False
    assert e["online_moves"]["online_egtb"]["enabled"] is True
    assert e["polyglot"]["book"]["standard"] == [str(tmp_path / "book" / "vektr.bin")]
    assert e["lichess_bot_tbs"]["syzygy"]["paths"] == [str(tmp_path / "syzygy")]


def test_render_with_files_turns_them_on(tmp_path):
    (tmp_path / "book").mkdir()
    (tmp_path / "book" / "vektr.bin").write_bytes(b"")
    make_syzygy(tmp_path)
    assert SYZYGY_FILES == 290
    e = do_render(tmp_path)["engine"]
    assert e["polyglot"]["enabled"] is True and e["lichess_bot_tbs"]["syzygy"]["enabled"] is True


def test_more_than_the_expected_syzygy_files_is_on(tmp_path):
    (tmp_path / "book").mkdir()
    make_syzygy(tmp_path, wdl=146, dtz=145)
    assert do_render(tmp_path)["engine"]["lichess_bot_tbs"]["syzygy"]["enabled"] is True


def test_partial_syzygy_stays_off(tmp_path):
    make_syzygy(tmp_path, wdl=145, dtz=144)
    assert do_render(tmp_path)["engine"]["lichess_bot_tbs"]["syzygy"]["enabled"] is False
