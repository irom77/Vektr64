import pytest

from vektr_ops import burst, spend
from vektr_ops.store import write_json

T = "2026-11-30T04:02:30Z"


def test_month_of():
    assert spend.month_of(T) == "2026-11"


def test_open_entry_names_the_file_and_never_overwrites(store):
    path = spend.open_entry(store, "r1", T, 0.65)
    assert path == "spend/2026-11/r1-20261130T040230Z.json"
    assert store.read_bytes("nets", path) is not None
    with pytest.raises(FileExistsError):
        spend.open_entry(store, "r1", T, 0.65)


def test_cost_is_rounded_up_to_the_cent(store):
    p = spend.open_entry(store, "r1", T, 0.65)
    assert spend.close_entry(store, p, pod="p", gpu="g", rate=0.25, seconds=3090, ended="x") == 0.22


def test_an_exact_cost_is_not_pushed_up_by_floating_point(store):
    p = spend.open_entry(store, "r1", T, 0.65)
    assert spend.close_entry(store, p, pod="p", gpu="g", rate=0.25, seconds=3024, ended="x") == 0.21
    q = spend.open_entry(store, "r2", "2026-11-30T05:00:00Z", 0.65)
    assert spend.close_entry(store, q, pod="", gpu="", rate=0.0, seconds=0, ended="x") == 0.0
    r = spend.open_entry(store, "r3", "2026-11-30T06:00:00Z", 0.65)
    assert spend.close_entry(store, r, pod="p", gpu="g", rate=0.29, seconds=3600, ended="x") == 0.29


def test_close_entry_keeps_the_opening_fields_and_adds_the_rest(store):
    import json

    p = spend.open_entry(store, "r1", T, 0.65)
    spend.close_entry(store, p, pod="p9", gpu="g", rate=0.25, seconds=3090, ended="E")
    entry = json.loads(store.read_bytes("nets", p))
    assert entry == {
        "run": "r1", "started": T, "reserved": 0.65, "pod": "p9", "gpu": "g",
        "rate": 0.25, "seconds": 3090, "ended": "E", "cost": 0.22,
    }


def test_month_total_counts_an_unclosed_entry_at_its_reserve(store):
    spend.open_entry(store, "r1", T, 0.65)  # never closed
    p = spend.open_entry(store, "r2", "2026-11-30T09:00:00Z", 0.65)
    spend.close_entry(store, p, pod="p", gpu="g", rate=0.25, seconds=3090, ended="x")
    assert spend.month_total(store, "2026-11") == pytest.approx(0.87)


def test_month_total_ignores_other_months(store):
    spend.open_entry(store, "r1", T, 0.65)
    spend.open_entry(store, "r2", "2026-12-01T00:00:00Z", 0.65)
    assert spend.month_total(store, "2026-11") == pytest.approx(0.65)
    assert spend.month_total(store, "2027-01") == 0.0


def test_an_unreadable_entry_counts_as_one_hour_at_the_rate_cap(store):
    store.write_bytes("nets", "spend/2026-11/bad-20261130T000000Z.json", b"{not json")
    assert spend.month_total(store, "2026-11") == pytest.approx(burst.MAX_RATE)


@pytest.mark.parametrize("text", [None, "", "abc", "0", "-3", "nan", "inf"])
def test_parse_cap_off(text):
    assert spend.parse_cap(text) is None


def test_parse_cap_reads_a_number():
    assert spend.parse_cap(" 5 ") == 5.0


@pytest.mark.parametrize("cost", [float("nan"), -1, None, "x", True, float("inf")])
def test_a_bad_cost_counts_at_the_rate_cap(store, cost):
    write_json(store, "nets", "spend/2026-11/a.json", {"run": "a", "reserved": 0.1, "cost": cost})
    assert spend.month_total(store, "2026-11") == burst.MAX_RATE


def test_a_bad_reserve_counts_at_the_rate_cap(store):
    write_json(store, "nets", "spend/2026-11/a.json", {"run": "a", "reserved": float("nan")})
    write_json(store, "nets", "spend/2026-11/b.json", {"run": "b", "reserved": -2})
    assert spend.month_total(store, "2026-11") == round(2 * burst.MAX_RATE, 2)


def test_a_broken_entry_counts_the_larger_of_the_rate_cap_and_its_reserve(store):
    write_json(store, "nets", "spend/2026-11/a.json", {"run": "a", "reserved": 0.65, "cost": float("nan")})
    assert spend.month_total(store, "2026-11") == 0.65


def test_a_bad_cost_cannot_lower_or_hide_the_total(store):
    write_json(store, "nets", "spend/2026-11/a.json", {"run": "a", "reserved": 0.65, "cost": -5})
    write_json(store, "nets", "spend/2026-11/b.json", {"run": "b", "reserved": 0.65, "cost": 1.0})
    assert spend.month_total(store, "2026-11") == 1.65


def test_over_cap_treats_a_non_finite_total_as_over(store, monkeypatch):
    from vektr_ops import rounds

    monkeypatch.setattr(rounds.spend, "month_total", lambda s, m: float("nan"))
    assert rounds.over_cap(store, T, 10.0) is not None


def test_a_closed_entry_with_a_good_cost_counts_its_cost_whatever_its_reserve(store):
    write_json(store, "nets", "spend/2026-11/a.json", {"run": "a", "reserved": float("nan"), "cost": 0.25})
    write_json(store, "nets", "spend/2026-11/b.json", {"run": "b", "reserved": "x", "cost": 1.5})
    assert spend.month_total(store, "2026-11") == 1.75


def test_a_huge_integer_cost_makes_the_total_over_any_cap(store):
    from vektr_ops import rounds

    store.write_bytes("nets", "spend/2026-11/a.json", b'{"run": "a", "reserved": 0.1, "cost": 1' + b"0" * 400 + b"}")
    total = spend.month_total(store, "2026-11")
    assert total == float("inf")
    assert rounds.over_cap(store, "2026-11-30T00:00:00Z", 10.0) is not None
