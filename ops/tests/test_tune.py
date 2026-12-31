import json
import random

import pytest

from vektr_ops import tune

PARAMS = "# c\nlmr_base 75 0 200\nlmr 1 0 1\nasp_window 25 5 100\n"


def fresh(iterations=10, seed=1, only=None):
    return tune.new_state(tune.tunable(tune.read_params(PARAMS), only), iterations, seed)


def test_read_and_write_round_trip_keeps_comments_and_other_lines():
    assert tune.write_params(PARAMS, {"lmr_base": 80}) == PARAMS.replace("lmr_base 75", "lmr_base 80")


def test_write_keeps_spacing_and_trailing_comments():
    text = "lmr_base   75\t0 200  # base\n"
    assert tune.write_params(text, {"lmr_base": 7}) == "lmr_base   7\t0 200  # base\n"


def test_read_params_values():
    assert tune.read_params(PARAMS) == [
        tune.Param("lmr_base", 75, 0, 200),
        tune.Param("lmr", 1, 0, 1),
        tune.Param("asp_window", 25, 5, 100),
    ]


def test_switches_are_not_tuned():
    names = [p.name for p in tune.tunable(tune.read_params(PARAMS), None)]
    assert names == ["lmr_base", "asp_window"]


def test_parameters_of_a_switched_off_technique_are_left_out():
    text = "lmr_base 75 0 200\nlmr 0 0 1\nnull_base 3 2 5\nnull_move 1 0 1\nasp_window 25 5 100\naspiration 0 0 1\ntm_divisor 30 10 60\n"
    params = tune.read_params(text)
    assert [p.name for p in tune.tunable(params, None)] == ["null_base", "tm_divisor"]
    assert [(p.name, sw) for p, sw in tune.switched_off(params)] == [("lmr_base", "lmr"), ("asp_window", "aspiration")]


def test_only_can_name_a_parameter_of_a_switched_off_technique():
    params = tune.read_params("lmr_base 75 0 200\nlmr 0 0 1\n")
    assert [p.name for p in tune.tunable(params, ["lmr_base"])] == ["lmr_base"]


def test_only_picks_the_named_parameters():
    assert [p.name for p in tune.tunable(tune.read_params(PARAMS), ["asp_window"])] == ["asp_window"]


def test_only_rejects_unknown_names_and_switches():
    for bad in (["nope"], ["lmr"]):
        with pytest.raises(ValueError):
            tune.tunable(tune.read_params(PARAMS), bad)


def test_plus_and_minus_stay_inside_the_range():
    seen = []

    def play(plus, minus, seed):
        seen.append((plus, minus))
        return (16, 0, 0)  # the plus side always wins: theta is pushed to the top

    state = tune.new_state(tune.tunable(tune.read_params("a 0 0 200\nb 5 5 100\n"), None), 200, 3)
    for _ in range(200):
        state = tune.step(state, play)
    for plus, minus in seen:
        for side in (plus, minus):
            assert 0 <= side["a"] <= 200 and 5 <= side["b"] <= 100
    assert len(seen) == 200


def test_plus_and_minus_stay_inside_the_range_at_the_bottom():
    seen = []

    def play(plus, minus, seed):
        seen.append((plus, minus))
        return (0, 0, 16)

    state = tune.new_state(tune.tunable(tune.read_params("a 200 0 200\n"), None), 200, 4)
    for _ in range(200):
        state = tune.step(state, play)
    assert all(0 <= s["a"] <= 200 for pair in seen for s in pair)


def test_it_moves_towards_the_better_values():
    def play(plus, minus, seed):
        rng = random.Random(seed)
        gap = abs(minus["lmr_base"] - 120) - abs(plus["lmr_base"] - 120)  # >0: plus is nearer
        p = min(0.9, max(0.1, 0.5 + gap / 40))
        wins = sum(rng.random() < p for _ in range(16))
        return (wins, 0, 16 - wins)

    state = tune.new_state(tune.tunable(tune.read_params("lmr_base 75 0 200\n"), None), 400, 7)
    for _ in range(400):
        state = tune.step(state, play)
    assert state["k"] == 400
    assert abs(state["theta"]["lmr_base"] - 120) <= 15


def test_a_batch_with_no_games_moves_nothing_and_is_not_counted():
    state = fresh()
    after = tune.step(state, lambda plus, minus, seed: (0, 0, 0))
    assert after["k"] == 0 and after["theta"] == state["theta"] and after["games"] == 0


def test_three_empty_batches_in_a_row_fail():
    state = fresh()
    state = tune.step(state, lambda *a: (0, 0, 0))
    state = tune.step(state, lambda *a: (0, 0, 0))
    with pytest.raises(tune.TuneFailed):
        tune.step(state, lambda *a: (0, 0, 0))


def test_a_good_batch_resets_the_empty_count():
    state = fresh()
    state = tune.step(state, lambda *a: (0, 0, 0))
    state = tune.step(state, lambda *a: (0, 0, 0))
    state = tune.step(state, lambda *a: (8, 0, 8))
    state = tune.step(state, lambda *a: (0, 0, 0))
    state = tune.step(state, lambda *a: (0, 0, 0))
    assert state["k"] == 1


def test_counts_are_added_up():
    state = tune.step(fresh(), lambda *a: (5, 7, 4))
    assert (state["wins"], state["draws"], state["losses"], state["games"]) == (5, 7, 4, 16)


def play_fn(log):
    def play(plus, minus, seed):
        log.append((dict(plus), dict(minus), seed))
        rng = random.Random(seed)
        return (rng.randint(0, 8), rng.randint(0, 8), rng.randint(0, 8))

    return play


def test_the_same_seed_and_results_give_the_same_state():
    a, b = fresh(10, 5), fresh(10, 5)
    for _ in range(10):
        a = tune.step(a, play_fn([]))
        b = tune.step(b, play_fn([]))
    assert a == b


def test_a_resumed_run_continues_from_k_and_does_not_repeat_a_perturbation():
    straight_log, resumed_log = [], []
    straight = fresh(10, 9)
    for _ in range(10):
        straight = tune.step(straight, play_fn(straight_log))
    state = fresh(10, 9)
    for _ in range(5):
        state = tune.step(state, play_fn(resumed_log))
    state = json.loads(json.dumps(state))
    for _ in range(5):
        state = tune.step(state, play_fn(resumed_log))
    assert resumed_log == straight_log
    assert state == straight
    assert len({(tuple(p.items()), tuple(m.items())) for p, m, _ in resumed_log}) > 5


def test_parameters_of_the_newer_switches_are_left_out_while_off():
    text = "rfp_margin 80 30 200\nrfp 0 0 1\nse_margin 2 1 6\nsingular 1 0 1\npc_margin 200 80 400\nprobcut 0 0 1\n"
    params = tune.read_params(text)
    assert [p.name for p in tune.tunable(params, None)] == ["se_margin"]
    assert [(p.name, sw) for p, sw in tune.switched_off(params)] == [("rfp_margin", "rfp"), ("pc_margin", "probcut")]


def test_parameters_of_the_experimental_switches_are_left_out_while_off():
    # history_max is always in use: the `hist_` prefix must not catch it.
    text = "history_max 70163 10000 78999\n" + "".join(
        f"{switch} 0 0 1\n{number} 64 1 512\n"
        for switch, number in (
            ("king_retry", "king_lead"),
            ("corr_hist", "corr_limit"),
            ("capt_hist", "capt_limit"),
            ("hist_lmr", "hist_threshold"),
            ("adapt_time", "adapt_base"),
        )
    )
    assert [p.name for p in tune.tunable(tune.read_params(text), None)] == ["history_max"]
    on = tune.read_params(text.replace("hist_lmr 0", "hist_lmr 1"))
    assert [p.name for p in tune.tunable(on, None)] == ["history_max", "hist_threshold"]
    on = tune.read_params(text.replace("adapt_time 0", "adapt_time 1"))
    assert [p.name for p in tune.tunable(on, None)] == ["history_max", "adapt_base"]
