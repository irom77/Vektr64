import pytest

from benchmark import pooled, summarize


def sample(eps, nps, nodes=150000):
    return dict(signature="same", nodes=nodes, eps=eps, nps=nps)


def test_paired_changes_use_each_rounds_baseline():
    rounds = [{"64": sample(100, 200), "512": sample(95, 198), "1024": sample(90, 196)},
              {"64": sample(200, 100), "512": sample(190, 99), "1024": sample(180, 98)}]
    report = pooled({"B0": dict(rounds=rounds)})
    assert report["64"]["512"]["nps"]["median"] == pytest.approx(-.01)
    assert report["64"]["1024"]["eps"]["median"] == pytest.approx(-.10)
    assert summarize(rounds)["512"]["eps"]["paired_delta"] == pytest.approx(-.05)


def test_nondeterministic_search_is_rejected():
    with pytest.raises(ValueError, match="inconsistent search"):
        summarize([{"64": sample(1, 1)}, {"64": sample(1, 1, 149999)}])
