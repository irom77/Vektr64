import torch
from vektr_trainer import a16b, model, vknn
from vektr_trainer.features import EMPTY, fen_features


def test_qat_matches_export_and_backpropagates():
    torch.manual_seed(42)
    net = model.Net(64)
    net.qat = True
    fens = vknn.check_fens()
    x, stm = zip(*(fen_features(fen) for fen in fens))
    x = torch.tensor([list(row) + [EMPTY] * (32 - len(row)) for row in x])
    scores = net(x, torch.tensor(stm))
    q = model.quantise(net)
    assert (scores * 400).round().tolist() == [vknn.evaluate(q, fen) for fen in fens]
    scores.square().mean().backward()
    for param in net.parameters():
        assert param.grad.isfinite().all() and param.grad.abs().sum() > 0
    assert not net.ft.weight.grad[EMPTY].any()


def test_matched_schedule():
    controls = dict((name, cfg) for phase, winner in [('screen', None), ('confirm', 'B3')]
                    for name, _, cfg in a16b.arms(phase, winner))
    for (name, subset, cfg), base in zip(a16b.arms('qat'), ['B3', 'B8', 'B9-control', 'B9-targeted'], strict=True):
        assert cfg.qat and not subset
        cfg.qat = False
        assert cfg == controls[base]
