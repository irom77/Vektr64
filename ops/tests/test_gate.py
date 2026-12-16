from datetime import datetime, timezone
from pathlib import Path

import pytest
from helpers import A, B, store_with_champion_and_candidate, store_with_champion_only

from vektr_ops import gate
from vektr_ops.gate import batch_name, pooled, step, upload_batch, verdict, work
from vektr_ops.manifest import load, save
from vektr_ops.results import BatchResult
from vektr_ops.store import LocalStore


@pytest.fixture(autouse=True)
def no_real_tools(monkeypatch):
    monkeypatch.setattr(gate, "build_version", lambda store, root, version: Path(root) / version.id)
    monkeypatch.setattr(gate, "bench_nps", lambda binary: 2_850_000)
    monkeypatch.setattr(gate.tools, "ensure", lambda tool, tools_dir: Path(tools_dir) / tool.member)
    monkeypatch.setattr(gate, "bot_here", lambda: False)


def result(penta, bad=0):
    games = 2 * sum(penta)
    return BatchResult(penta, 0, games, 0, games, bad)


def test_names():
    assert gate.test_id("aaa", "bbb") == "aaa__bbb"
    when = datetime(2026, 11, 28, 9, 5, 7, tzinfo=timezone.utc)
    assert batch_name("box", when, "1f2e") == "box-20261128T090507Z-1f2e"


def test_pooling_sums_valid_batches_from_all_machines(tmp_path):
    s = LocalStore(tmp_path)
    upload_batch(s, "a__b", "box-1", result((1, 4, 10, 6, 2)), "pgn", {})
    upload_batch(s, "a__b", "laptop-1", result((1, 4, 10, 6, 2)), "pgn", {})
    assert pooled(s, "a__b") == ((2, 8, 20, 12, 4), 92)


def test_invalid_batch_is_kept_but_not_counted(tmp_path):
    s = LocalStore(tmp_path)
    upload_batch(s, "a__b", "box-1", result((0, 0, 50, 0, 0), bad=5), "pgn", {})
    assert pooled(s, "a__b") == ((0, 0, 0, 0, 0), 0)
    assert s.list("data", "gate/a__b/discarded/") != []


def test_same_batch_name_cannot_be_uploaded_twice(tmp_path):
    s = LocalStore(tmp_path)
    upload_batch(s, "a__b", "box-1", result((0, 0, 1, 0, 0)), "pgn", {})
    with pytest.raises(FileExistsError):
        upload_batch(s, "a__b", "box-1", result((0, 0, 1, 0, 0)), "pgn", {})


def test_verdict_accepts_rejects_and_continues():
    assert verdict((100, 400, 1000, 480, 120), 4200)["decision"] == "accept"
    assert verdict((200, 600, 1000, 400, 100), 4600)["decision"] == "reject"
    assert verdict((5, 20, 50, 20, 5), 200)["decision"] == "continue"


def test_game_cap_rejects():
    v = verdict((5, 20, 50, 20, 5), 40_000)
    assert v["decision"] == "reject" and v["reason"] == "cap"


def test_undecided_test_continues_below_the_cap():
    assert verdict((5, 20, 50, 20, 5), 39_900)["decision"] == "continue"


def test_step_promotes_on_accept(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    runner = lambda *a, **k: (result((100, 400, 1000, 480, 120)), "pgn")
    v = step(s, tmp_path, m.get(B[:12]), runner=runner)
    after = load(s)
    assert v["decision"] == "accept" and after.champion == B[:12]
    assert after.get(B[:12]).gate["decision"] == "accept"


def test_step_rejects_and_keeps_the_champion(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    runner = lambda *a, **k: (result((200, 600, 1000, 400, 100)), "pgn")
    step(s, tmp_path, m.get(B[:12]), runner=runner)
    after = load(s)
    assert after.champion == A[:12] and after.get(B[:12]).status == "rejected"


def test_step_continues_while_undecided(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    v = step(s, tmp_path, m.get(B[:12]), runner=lambda *a, **k: (result((5, 20, 50, 20, 5)), "pgn"))
    assert v["decision"] == "continue" and load(s).get(B[:12]).status == "candidate"


def test_step_on_an_already_decided_candidate_plays_nothing(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    runner = lambda *a, **k: (result((100, 400, 1000, 480, 120)), "pgn")
    step(s, tmp_path, m.get(B[:12]), runner=runner)

    def boom(*a, **k):
        raise AssertionError("must not play")

    assert step(s, tmp_path, load(s).get(B[:12]), runner=boom)["decision"] == "accept"


def test_step_finishes_a_test_another_machine_already_decided(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    upload_batch(s, gate.test_id(A[:12], B[:12]), "laptop-1", result((100, 400, 1000, 480, 120)), "p", {})

    def boom(*a, **k):
        raise AssertionError("must not play")

    assert step(s, tmp_path, m.get(B[:12]), runner=boom)["decision"] == "accept"
    assert load(s).champion == B[:12]


def test_step_passes_scaled_time_control_and_low_priority(tmp_path, monkeypatch):
    s, m = store_with_champion_and_candidate(tmp_path)
    monkeypatch.setattr(gate, "bench_nps", lambda binary: 5_000_000)
    monkeypatch.setattr(gate, "bot_here", lambda: True)
    monkeypatch.setattr(gate, "machine", lambda: (4, 2000))
    seen = {}

    def runner(fastchess, a, b, **k):
        seen.update(k, a=a.name, b=b.name)
        return result((5, 20, 50, 20, 5)), "pgn"

    step(s, tmp_path, m.get(B[:12]), runner=runner)
    assert seen["tc"] == "4.56+0.046" and seen["jobs"] == 2 and seen["low_priority"] is True
    assert (seen["a"], seen["b"]) == ("candidate", "champion")


def test_work_with_nothing_open_plays_nothing(tmp_path, monkeypatch):
    s, m = store_with_champion_only(tmp_path)
    m.champion_version().anchor = {"elo": 1900.0, "margin": 30.0, "games": 800}
    save(s, m)
    monkeypatch.setattr(gate, "run_batch", lambda *a, **k: 1 / 0)
    work(s, tmp_path, once=True, idle_s=0)


def test_work_measures_an_unmeasured_champion(tmp_path, monkeypatch):
    s, _ = store_with_champion_only(tmp_path)
    calls = []
    monkeypatch.setattr(
        "vektr_ops.anchors.anchor_step", lambda store, root, v: calls.append(v.id) or {"games": 100}
    )
    work(s, tmp_path, once=True, idle_s=0)
    assert calls == [A[:12]]


def test_work_advances_every_open_test(tmp_path, monkeypatch):
    s, _ = store_with_champion_and_candidate(tmp_path)
    monkeypatch.setattr("vektr_ops.anchors.anchor_step", lambda store, root, v: None)
    monkeypatch.setattr(gate, "run_batch", lambda *a, **k: (result((5, 20, 50, 20, 5)), "pgn"))
    work(s, tmp_path, once=True, idle_s=0)
    assert pooled(s, gate.test_id(A[:12], B[:12]))[1] == 200


def add(s, commit):
    from vektr_ops.manifest import add_candidate

    m = load(s)
    add_candidate(m, commit, "2026-11-28T00:00:00Z")
    save(s, m)
    return load(s).get(commit[:12])


def test_accept_records_the_champion_it_was_played_against(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    step(s, tmp_path, m.get(B[:12]), runner=lambda *a, **k: (result((100, 400, 1000, 480, 120)), "p"))
    assert load(s).get(B[:12]).gate["champion"] == A[:12]


def test_verdict_against_a_replaced_champion_is_not_applied(tmp_path):
    from helpers import C, promote_accepted

    s, _ = store_with_champion_and_candidate(tmp_path)
    c = add(s, C)

    def runner(*a, **k):  # another machine promotes B while this batch is being played
        promote_accepted(s, B)
        return result((100, 400, 1000, 480, 120)), "pgn"

    v = step(s, tmp_path, c, runner=runner)
    after = load(s)
    assert v["decision"] == "continue"
    assert after.champion == B[:12] and after.get(C[:12]).status == "candidate"


def test_worker_survives_a_candidate_that_does_not_build(tmp_path, monkeypatch):
    from helpers import C

    from vektr_ops.builds import BuildFailed

    s, _ = store_with_champion_and_candidate(tmp_path)
    add(s, C)

    def build(store, root, version):
        if version.engine_commit == B:
            raise BuildFailed("error[E0425]: cannot find value")
        return Path(root) / version.id

    monkeypatch.setattr(gate, "build_version", build)
    monkeypatch.setattr("vektr_ops.anchors.anchor_step", lambda store, root, v: None)
    monkeypatch.setattr(gate, "run_batch", lambda *a, **k: (result((5, 20, 50, 20, 5)), "pgn"))
    work(s, tmp_path, once=True, idle_s=0)
    assert pooled(s, gate.test_id(A[:12], C[:12]))[1] == 200
    assert load(s).get(B[:12]).status == "candidate"  # a local build fault rejects nothing


def test_candidate_with_only_discarded_batches_is_rejected(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    runner = lambda *a, **k: (result((0, 0, 50, 0, 0), bad=10), "pgn")
    for _ in range(gate.DISCARD_LIMIT - 1):
        assert step(s, tmp_path, load(s).get(B[:12]), runner=runner)["decision"] == "continue"
    v = step(s, tmp_path, load(s).get(B[:12]), runner=runner)
    after = load(s).get(B[:12])
    assert v["decision"] == "reject" and v["reason"] == "invalid"
    assert after.status == "rejected" and load(s).champion == A[:12]


def test_discarded_batches_do_not_reject_once_some_are_counted(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    step(s, tmp_path, m.get(B[:12]), runner=lambda *a, **k: (result((5, 20, 50, 20, 5)), "pgn"))
    bad = lambda *a, **k: (result((0, 0, 50, 0, 0), bad=10), "pgn")
    for _ in range(gate.DISCARD_LIMIT + 1):
        step(s, tmp_path, load(s).get(B[:12]), runner=bad)
    assert load(s).get(B[:12]).status == "candidate"


def test_engine_order_alternates_with_the_batch_seed(tmp_path, monkeypatch):
    """fastchess handicaps whichever engine it lists first, so half the batches swap the order."""
    import zlib

    s, m = store_with_champion_and_candidate(tmp_path)
    seen = []

    def runner(fastchess, a, b, **k):
        seen.append((a.name, k["seed"], k["swap"]))
        return result((5, 20, 50, 20, 5)), "pgn"

    names = iter(["h-1", "h-2", "h-3", "h-4"])
    monkeypatch.setattr(gate, "new_batch_name", lambda: next(names))
    for _ in range(4):
        step(s, tmp_path, load(s).get(B[:12]), runner=runner)
    assert [x[0] for x in seen] == ["candidate"] * 4  # results are always the candidate's
    assert [x[2] for x in seen] == [zlib.crc32(f"h-{i}".encode()) % 2 == 1 for i in range(1, 5)]
    assert {x[2] for x in seen} == {True, False}
    records = gate.batches(s, f"gate/{gate.test_id(A[:12], B[:12])}")
    assert sorted(r["meta"]["swapped"] for r in records) == sorted(x[2] for x in seen)


def ratio_runner(*a, **k):
    return result((5, 20, 50, 20, 5)), "pgn"


def test_batches_record_the_speed_ratio(tmp_path, monkeypatch):
    s, m = store_with_champion_and_candidate(tmp_path)
    monkeypatch.setattr(gate, "bench_nps", lambda binary: 2_000_000 if binary.name == A[:12] else 1_400_000)
    step(s, tmp_path, m.get(B[:12]), runner=ratio_runner)
    (record,) = gate.batches(s, f"gate/{gate.test_id(A[:12], B[:12])}")
    assert record["meta"]["speed_ratio"] == 0.7


def put_ratios(s, ratios):
    for i, r in enumerate(ratios):
        upload_batch(s, gate.test_id(A[:12], B[:12]), f"h-{i}", result((5, 20, 50, 20, 5)), "p",
                     {"speed_ratio": r} if r is not None else {"interrupted": True})


def test_the_settled_verdict_carries_the_median_ratio(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    put_ratios(s, [0.68, 0.90, 0.70, None])
    assert gate.speed_ratio(s, gate.test_id(A[:12], B[:12])) == 0.7
    v = gate.settled(s, B[:12], A[:12], verdict((100, 400, 1000, 480, 120), 4000))
    assert v["speed_ratio"] == 0.7
    assert load(s).get(B[:12]).gate["speed_ratio"] == 0.7


def test_a_test_with_no_recorded_ratio_settles_without_one(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    put_ratios(s, [None])
    assert gate.speed_ratio(s, gate.test_id(A[:12], B[:12])) is None
    gate.settled(s, B[:12], A[:12], verdict((100, 400, 1000, 480, 120), 4000))
    assert "speed_ratio" not in load(s).get(B[:12]).gate


def test_a_failed_candidate_bench_still_plays_the_batch_without_a_ratio(tmp_path, monkeypatch):
    s, m = store_with_champion_and_candidate(tmp_path)

    def bench(binary):
        if binary.name == B[:12]:
            raise ValueError("not a bench line: ''")
        return 2_000_000

    monkeypatch.setattr(gate, "bench_nps", bench)
    step(s, tmp_path, m.get(B[:12]), runner=ratio_runner)
    (record,) = gate.batches(s, f"gate/{gate.test_id(A[:12], B[:12])}")
    assert "speed_ratio" not in record["meta"]


def test_a_nonsensical_ratio_is_not_recorded_or_used(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    put_ratios(s, [0, float("nan"), True, 0.001, -1.0])
    assert gate.speed_ratio(s, gate.test_id(A[:12], B[:12])) is None


def test_worker_generates_only_when_idle(tmp_path, monkeypatch):
    s, _ = store_with_champion_and_candidate(tmp_path)
    monkeypatch.setattr("vektr_ops.anchors.anchor_step", lambda store, root, v: None)
    monkeypatch.setattr(gate, "run_batch", lambda *a, **k: (result((5, 20, 50, 20, 5)), "pgn"))
    calls = []
    work(s, tmp_path, once=True, idle_s=0, datagen=lambda: calls.append(1))
    assert calls == []  # the open test's step did work

    s2, _ = store_with_champion_only(tmp_path / "idle")
    monkeypatch.setattr("vektr_ops.anchors.anchor_step", lambda store, root, v: None)
    work(s2, tmp_path, once=True, idle_s=0, datagen=lambda: calls.append(1))
    assert calls == [1]


def test_a_datagen_fault_does_not_stop_the_worker(tmp_path, monkeypatch, capsys):
    s, _ = store_with_champion_only(tmp_path)
    monkeypatch.setattr("vektr_ops.anchors.anchor_step", lambda store, root, v: None)

    def broken():
        raise RuntimeError("engine exploded")

    work(s, tmp_path, once=True, idle_s=0, datagen=broken)
    assert "RuntimeError: engine exploded" in capsys.readouterr().err


def test_step_builds_a_store_network_candidate_through_build_version(tmp_path, monkeypatch):
    from vektr_ops.manifest import add_candidate

    s, _ = store_with_champion_and_candidate(tmp_path)
    m = load(s)
    add_candidate(m, B, "2026-11-29T00:00:00Z", "0123456789abcdef", "store")
    save(s, m)
    built = []

    def build(store, root, version):
        built.append((version.id, version.net_source))
        return Path(root) / version.id

    monkeypatch.setattr(gate, "build_version", build)
    runner = lambda *a, **k: (result((5, 20, 50, 20, 5)), "pgn")
    step(s, tmp_path, load(s).get(f"{B[:12]}-01234567"), runner=runner)
    assert (f"{B[:12]}-01234567", "store") in built


FLAT = (950, 3800, 9500, 3800, 950)  # about 0 Elo, many pairs


def test_no_regression_accepts_a_flat_result_the_default_bounds_reject():
    assert verdict(FLAT, 38_000)["decision"] == "reject"
    v = verdict(FLAT, 38_000, gate.NO_REGRESSION)
    assert v["decision"] == "accept"
    assert (v["elo0"], v["elo1"]) == (-3.0, 1.0)
    assert (verdict(FLAT, 38_000)["elo0"], verdict(FLAT, 38_000)["elo1"]) == (0.0, 5.0)


def test_bounds_of_a_version():
    from vektr_ops.manifest import Version

    assert gate.bounds_of(Version(id="x", engine_commit="x")) == (gate.ELO0, gate.ELO1)
    assert gate.bounds_of(Version(id="x", engine_commit="x", bounds=[-3.0, 1.0])) == (-3.0, 1.0)


def test_step_judges_a_candidate_with_its_own_bounds(tmp_path):
    from vektr_ops.manifest import update

    s, m = store_with_champion_and_candidate(tmp_path)
    update(s, lambda m: setattr(m.get(B[:12]), "bounds", [-3.0, 1.0]))
    upload_batch(s, gate.test_id(A[:12], B[:12]), "laptop-1", result(FLAT), "p", {})

    def boom(*a, **k):
        raise AssertionError("must not play")

    v = step(s, tmp_path, load(s).get(B[:12]), runner=boom)
    assert v["decision"] == "accept" and (v["elo0"], v["elo1"]) == (-3.0, 1.0)
    assert load(s).champion == B[:12]


def test_step_without_bounds_rejects_the_same_flat_result(tmp_path):
    s, m = store_with_champion_and_candidate(tmp_path)
    upload_batch(s, gate.test_id(A[:12], B[:12]), "laptop-1", result(FLAT), "p", {})
    step(s, tmp_path, m.get(B[:12]), runner=None)
    assert load(s).get(B[:12]).status == "rejected"


def test_step_gives_both_engines_the_candidates_table_size(tmp_path):
    from vektr_ops.manifest import update

    s, _ = store_with_champion_and_candidate(tmp_path)
    update(s, lambda m: setattr(m.get(B[:12]), "hash_mb", 4))
    seen = {}

    def runner(fastchess, a, b, **k):
        seen.update(a=a.options, b=b.options)
        return result((5, 20, 50, 20, 5)), "pgn"

    step(s, tmp_path, load(s).get(B[:12]), runner=runner)
    assert seen["a"]["Hash"] == seen["b"]["Hash"] == "4"
    assert seen["a"]["Threads"] == "1"


def test_options_of_a_version_without_a_table_size_are_the_gates():
    from vektr_ops.manifest import Version

    assert gate.options_of(Version(id="x", engine_commit="x")) == gate.ENGINE_OPTIONS
