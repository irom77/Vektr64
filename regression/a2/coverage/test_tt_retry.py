from pathlib import Path


def test_paired_gate(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent))
    from tt_retry import qualifies, summary

    rows = [
        {
            "game": str(i),
            "set": group,
            "mode": mode,
            "loss": loss,
            "depth": 12,
            "chosen": None,
        }
        for group in ("250000", "5000000", "pilot")
        for mode, losses in [("off0", [201, 200]), ("king3", [50, 199])]
        for i, loss in enumerate(losses)
    ]
    stats = summary(rows)
    assert qualifies(stats["king3"], stats["off0"])
    # Same severe count and lower mean, but the severe miss moved to another game.
    rows[3]["loss"] = 201
    stats = summary(rows)
    assert not qualifies(stats["king3"], stats["off0"])
