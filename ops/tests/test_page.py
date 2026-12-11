from helpers import A, store_with_champion

from vektr_ops.manifest import Version
from vektr_ops.page import PageData, collect, line_chart, render


def data(**over):
    base = dict(
        generated="2026-11-28 10:00 UTC",
        blitz_rating=1850,
        blitz_rd=62,
        blitz_games=73,
        history=[("2026-11-27", 3000), ("2026-11-28", 1850)],
        versions=[],
        champion=None,
        playing_id=None,
        sync_error=None,
    )
    return PageData(**{**base, **over})


def test_page_is_self_contained():
    html = render(data())
    assert "<script" not in html and "http://" not in html and "https://" not in html
    assert "<svg" in html and "1850" in html


def test_eligibility_shows_both_thresholds():
    html = render(data(blitz_games=12, blitz_rd=140))
    assert "12 / 50" in html and "140 / 75" in html and "not yet eligible" in html.lower()
    ok = render(data()).lower()
    assert "eligible" in ok and "not yet eligible" not in ok


def test_gate_history_lists_every_decision():
    vs = [
        Version("a" * 12, "a" * 40, None, None, "champion", "t0", None,
                {"elo": 1950.0, "margin": 30.0, "games": 800}, 2850000),
        Version("b" * 12, "b" * 40, None, None, "rejected", "t1",
                {"decision": "reject", "llr": -2.97, "games": 5200, "elo": -1.2, "margin": 6.0},
                None, None),
    ]
    html = render(data(versions=vs, champion="a" * 12, playing_id="a" * 12))
    assert "bbbbbbbbbbbb" in html and "reject" in html and "5200" in html and "1950" in html
    assert "promoted anyway" not in html


def test_gate_history_marks_a_version_promoted_over_its_gate():
    v = Version("b" * 12, "b" * 40, None, None, "champion", "t1",
                {"decision": "reject", "games": 5800, "elo": -7.5, "margin": 5.8}, None, None,
                override={"reason": "3 <threads>", "date": "t2"})
    html = render(data(versions=[v], champion="b" * 12, playing_id="b" * 12))
    assert "reject, promoted anyway: 3 &lt;threads&gt;" in html


def test_mismatch_between_champion_and_playing_is_called_out():
    html = render(data(champion="a" * 12, playing_id="b" * 12))
    assert "not the champion" in html
    assert "not the champion" not in render(data(champion="a" * 12, playing_id="a" * 12))


def test_sync_error_is_shown_and_escaped():
    assert "&lt;b&gt;boom" in render(data(sync_error="<b>boom"))


def test_empty_account_renders():
    html = render(data(blitz_rating=None, blitz_rd=None, blitz_games=0, history=[]))
    assert "No data yet." in html


def test_line_chart_needs_two_points():
    assert line_chart([("a", 1.0)]) == "<p>No data yet.</p>"
    assert line_chart([("a", 1.0), ("b", 2.0)]).startswith("<svg")


def test_line_chart_survives_a_flat_series():
    assert line_chart([("2026-11-27", 1500.0), ("2026-11-28", 1500.0)]).startswith("<svg")


def test_collect_reads_lichess_and_the_manifest(tmp_path):
    s = store_with_champion(tmp_path / "store", A)

    def fetch_json(url, token=None):
        if url.endswith("/rating-history"):
            return [{"name": "Bullet", "points": []},
                    {"name": "blitz", "points": [[2026, 10, 27, 3000], [2026, 10, 28, 1900]]}]
        return {"perfs": {"blitz": {"rating": 1900, "rd": 80, "games": 40}}}

    d = collect(s, tmp_path, fetch_json)
    assert d.history == [("2026-11-27", 3000), ("2026-11-28", 1900)]  # months are zero-based
    assert (d.blitz_rating, d.blitz_rd, d.blitz_games) == (1900, 80, 40)
    assert d.champion == A[:12] and d.playing_id is None


def test_collect_survives_lichess_and_store_being_down(tmp_path):
    def fetch_json(url, token=None):
        raise OSError("offline")

    d = collect(None, tmp_path, fetch_json)
    assert d.history == [] and d.blitz_rating is None and d.versions == []


def test_the_version_table_shows_the_network_hash():
    vs = [Version("a" * 12, "a" * 40, "0123456789abcdef", None, "champion", "t0",
                  {"decision": "accept", "games": 10}, {"elo": 1950.0, "margin": 30.0, "games": 800}, None)]
    html = render(data(versions=vs, champion="a" * 12, playing_id="a" * 12))
    assert html.count("0123456789abcdef") == 2


def test_page_shows_spend_and_last_round(store, tmp_path):
    from helpers import store_with_champion
    from test_rounds import put_round
    from vektr_ops import spend

    s = store_with_champion(tmp_path / "s2")
    entry = spend.open_entry(s, "r1", "2026-12-01T01:00:00Z", 0.65)
    spend.close_entry(s, entry, pod="p", gpu="g", rate=0.42, seconds=1800, ended="2026-12-01T01:30:00Z")
    put_round(s, status="rejected")
    d = collect(s, tmp_path, fetch_json=lambda url, token=None: {}, now="2026-12-01T04:00:00Z")
    assert d.spend == "$0.21" and d.last_round == "auto-20261129-1 rejected"
    html = render(d)
    assert "Spend this month" in html and "$0.21" in html and "Last round" in html and "auto-20261129-1 rejected" in html
    empty = render(data())
    assert "Spend this month" not in empty and "Last round" not in empty


def test_page_survives_a_store_failure_in_spend(tmp_path):
    from vektr_ops.store import StoreUnavailable

    from vektr_ops.store import LocalStore

    class Down(LocalStore):
        def list(self, repo, prefix=""):
            if prefix.startswith(("spend/", "rounds/")):
                raise StoreUnavailable("down")
            return super().list(repo, prefix)

    d = collect(Down(tmp_path / "s"), tmp_path, fetch_json=lambda url, token=None: {})
    assert d.spend is None and d.last_round is None
    render(d)


def test_page_leaves_the_tiles_out_when_a_round_file_is_broken(tmp_path):
    from helpers import store_with_champion

    s = store_with_champion(tmp_path / "s")
    s.write_bytes("nets", "rounds/broken.json", b"{not json")
    d = collect(s, tmp_path, fetch_json=lambda url, token=None: {}, now="2026-12-01T04:00:00Z")
    assert d.spend is None and d.last_round is None
    render(d)


def test_page_tile_shows_a_failed_round_s_reason(tmp_path):
    from helpers import store_with_champion
    from test_rounds import put_round

    s = store_with_champion(tmp_path / "s")
    put_round(s, status="failed", reason="no network after 2 attempts")
    d = collect(s, tmp_path, fetch_json=lambda url, token=None: {}, now="2026-12-01T04:00:00Z")
    assert d.last_round == "auto-20261129-1 failed (no network after 2 attempts)"


def test_fetch_json_sends_the_token_only_when_given(monkeypatch):
    import io
    from vektr_ops import page

    seen = []

    def urlopen(request, timeout):
        seen.append(request)
        return io.StringIO("[]")

    monkeypatch.setattr("vektr_ops.page.urllib.request.urlopen", urlopen)
    page.fetch_json("https://x", "sekret")
    page.fetch_json("https://x")
    assert seen[0].get_header("Authorization") == "Bearer sekret"
    assert seen[1].get_header("Authorization") is None


def test_collect_matches_the_perf_name_case_insensitively_and_passes_the_token(tmp_path):
    seen = []

    def fetch_json(url, token=None):
        seen.append((url, token))
        if url.endswith("/rating-history"):
            return [{"name": "Blitz", "points": [[2026, 10, 27, 3000], [2026, 10, 28, 1900]]}]
        return {}

    d = collect(None, tmp_path, fetch_json, token="t")
    assert d.history == [("2026-11-27", 3000), ("2026-11-28", 1900)]
    assert ("https://lichess.org/api/user/Vektr64/rating-history", "t") in seen
