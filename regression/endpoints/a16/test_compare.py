import numpy as np
import pytest

from compare import ARMS, CORPUS, endpoints, summarize, verify_runs


def test_paired_errors_keep_direction_and_strict_thresholds():
    result = summarize({"control": np.array([-151, 150, 151, -150]),
                        "targeted": np.array([-150, 149, 150, -149])})
    assert result["control"]["optimistic"] == result["control"]["pessimistic"] == .25
    assert result["targeted"]["optimistic"] == result["targeted"]["pessimistic"] == 0
    assert result["paired_delta"]["mae"] == {"mean": -1, "ci95": [-1, -1]}
    assert result["paired_delta"]["bias"]["mean"] == 0


def test_match_requires_same_seed_shards_and_budget():
    runs = {}
    for name, share in ARMS.items():
        settings = dict(steps=2500, seed=1, batch=4000, hidden=512, endpoint_share=share)
        experiment = dict(settings=settings, base={"shard": "hash"}, initial="champ",
                          endpoints=endpoints.digest(CORPUS / "conversion.json"))
        count = int(10_000_000 * share)
        runs[name] = dict(experiment=experiment, steps=2500, endpoint_samples=count,
                          base_samples=10_000_000-count, realized_share=share, positions=1000,
                          base_excluded=0, endpoint_positions=100_000)
    verify_runs(runs, "champ")
    with pytest.raises(ValueError, match="incomplete"):
        verify_runs({**runs, "targeted": dict(runs["targeted"], steps=2499)}, "champ")
    experiment = runs["targeted"]["experiment"]
    experiment["base"] = {}
    with pytest.raises(ValueError, match="unmatched"):
        verify_runs(runs, "champ")
    experiment["base"] = {"shard": "hash"}
    experiment["settings"]["seed"] = 2
    with pytest.raises(ValueError, match="unmatched"):
        verify_runs(runs, "champ")
