from review import crossing, split


def test_permanent_crossing():
    assert crossing([0.4, 0.2, 0.35, 0.34], 9) == 2
    assert crossing([0.4, 0.2, 0.35], 9) is None
    assert crossing([0.4, 0.35, 0.2], 9) is None
    assert crossing([0.3, 0.2], 9) is None


def test_search():
    assert split([False, False, False]) == "fixed already"
    assert split([False, True, False]) == "more search"
    assert split([True, False, True]) == "still wrong"


def test_shared_opponents_cancel():
    from loss_report import compare

    rows = [
        {"target": target, "opp": name, "hit": name == "a"}
        for target in (True, False)
        for name in ("a", "b")
    ]
    assert compare(rows, "hit")["ci"] == [0, 0]
