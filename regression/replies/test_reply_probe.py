import chess
from reply_probe import classify, terminal, verdict


def test_persistence_and_thresholds():
    assert classify([30, 0, 0, 0, 0]) == "unstable"
    assert classify([0, 30, 31, 40, 50]) == "reply"
    assert classify([0, 40, 10, 30, 30]) == "deeper"
    assert classify([0, 40, 40, 29, 30]) == "late"
    assert classify([0, 40, 40, 29, 30], 60) == "evaluation"
    assert verdict(21, 35) == "search"
    assert verdict(14, 35) == "training"
    assert verdict(15, 35) == "mixed"


def test_repetition_and_mate():
    b = chess.Board()
    for i in range(2):
        for move in "Nf3 Nf6 Ng1 Ng8".split():
            b.push_san(move)
        assert terminal(b) == ((0, 0.5) if i else None)
    b.reset()
    for move in "f3 e5 g4 Qh4#".split():
        b.push_san(move)
    assert terminal(b) == (100000, 1)
