import numpy as np
import pytest

from vektr_trainer.features import feature, fen_features
from vektr_trainer.vknn import (
    QNet,
    check_fens,
    evaluate,
    file_size,
    net_hash,
    random_net,
    read,
    read_check,
    write,
    valid_hidden,
    write_check,
)

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def zero_net(out_b=0):
    return QNet(np.zeros((768, 128), np.int16), np.zeros(128, np.int16), np.zeros(256, np.int16), out_b)


def mirror(fen):  # swap colours and flip ranks; the side to move swaps too
    board, stm = fen.split()[:2]
    return "/".join(r.swapcase() for r in reversed(board.split("/"))) + (" b" if stm == "w" else " w") + " - -"


def test_output_bias_alone_gives_the_scale():
    assert evaluate(zero_net(255 * 64), START) == 400


def test_division_truncates_toward_zero():
    assert evaluate(zero_net(-1), START) == 0 and evaluate(zero_net(-41), START) == -1


def test_one_feature_by_hand():
    net = zero_net()
    net.ft_w[feature(0, 5, 4), 0] = 100  # white king e1, first hidden unit
    net.out_w[0] = 64  # "us" half
    net.out_w[128] = -64  # "them" half
    # Only the white king is on the board (Black's own king would put the same feature in the "them" view). White to move: us sees it (100² · 64), them does not.
    assert evaluate(net, "8/8/8/8/8/8/8/4K3 w - -") == (100 * 100 * 64 // 255) * 400 // (255 * 64)
    assert evaluate(net, "8/8/8/8/8/8/8/4K3 b - -") == -((100 * 100 * 64 // 255) * 400 // (255 * 64))


def test_mirrored_positions_score_the_same():
    net = random_net(7)
    for fen in check_fens():
        assert evaluate(net, fen) == evaluate(net, mirror(fen))


def test_write_read_round_trip(tmp_path):
    net = random_net(3)
    write(tmp_path / "n.vknn", net)
    back = read(tmp_path / "n.vknn")
    assert (tmp_path / "n.vknn").stat().st_size == 197_392
    assert (back.ft_w == net.ft_w).all() and (back.out_w == net.out_w).all() and back.out_b == net.out_b
    assert (back.ft_b == net.ft_b).all()


@pytest.mark.parametrize("damage", ["truncate", "magic", "version", "hidden", "other width", "range"])
def test_read_rejects_bad_files(tmp_path, damage):
    path = tmp_path / "n.vknn"
    write(path, random_net(3))
    data = bytearray(path.read_bytes())
    if damage == "truncate":
        data = data[:-1]
    elif damage == "magic":
        data[0:4] = b"XXXX"
    elif damage == "version":
        data[4:8] = (2).to_bytes(4, "little")
    elif damage == "hidden":
        data[8:12] = (100).to_bytes(4, "little")
    elif damage == "other width":  # an allowed width, but the file is a 128 file
        data[8:12] = (256).to_bytes(4, "little")
    else:  # first ft_w entry beyond 505
        data[12:14] = (506).to_bytes(2, "little", signed=True)
    path.write_bytes(bytes(data))
    with pytest.raises(ValueError):
        read(path)


def test_check_fens_are_256_valid_positions_with_both_sides_to_move():
    fens = check_fens()
    assert len(fens) == 256 and {fen_features(f)[1] for f in fens} == {0, 1}


def test_check_file_round_trip(tmp_path):
    net = random_net(5)
    write_check(tmp_path / "c", net)
    assert read_check(tmp_path / "c") == [(f, evaluate(net, f)) for f in check_fens()]


@pytest.mark.parametrize("hidden", [16, 128, 256, 1024])
def test_round_trip_at_each_width(tmp_path, hidden):
    net = random_net(3, hidden)
    write(tmp_path / "n.vknn", net)
    assert (tmp_path / "n.vknn").stat().st_size == file_size(hidden) == 12 + 768 * hidden * 2 + hidden * 6 + 4
    back = read(tmp_path / "n.vknn")
    assert back.hidden == hidden and (back.ft_w == net.ft_w).all() and (back.out_w == net.out_w).all()


def test_default_width_file_is_what_it_was(tmp_path):
    write(tmp_path / "n.vknn", random_net(3))
    assert file_size(128) == 197_392
    assert net_hash(tmp_path / "n.vknn") == "5f226d411913ab25"


@pytest.mark.parametrize("hidden", [0, 8, 100, 1040])
def test_widths_that_are_not_allowed_are_refused(tmp_path, hidden):
    assert not valid_hidden(hidden)
    with pytest.raises(ValueError, match=f"unsupported hidden size {hidden}"):
        random_net(1, hidden)
    net = QNet(np.zeros((768, 128), np.int16), np.zeros(128, np.int16), np.zeros(256, np.int16), 0)
    net.ft_b = np.zeros(hidden, np.int16)
    with pytest.raises(ValueError, match=f"unsupported hidden size {hidden}"):
        write(tmp_path / "n.vknn", net)


def test_write_refuses_arrays_whose_shapes_disagree(tmp_path):
    net = QNet(np.zeros((768, 32), np.int16), np.zeros(32, np.int16), np.zeros(32, np.int16), 0)
    with pytest.raises(ValueError, match="unsupported hidden size 32"):
        write(tmp_path / "n.vknn", net)


def test_saturated_network_matches_the_engine_formula():
    h = 256
    net = QNet(np.zeros((768, h), np.int16), np.full(h, 255, np.int16), np.full(2 * h, 127, np.int16), 0)
    assert evaluate(net, START) == (2 * h * 255 * 127) * 400 // (255 * 64)


@pytest.mark.parametrize("qb", [512, 1024])
def test_wide_export_and_warm_start(tmp_path, qb):
    from vektr_trainer import model, train
    import torch
    net = model.Net(128)
    with torch.no_grad():
        net.out.weight.fill_(-1.5)
        net.out.bias.fill_(.25)
    q = model.quantise(net, qb)
    path = tmp_path / "wide.vknn"
    write(path, q)
    assert path.stat().st_size == file_size(128) + 4
    back = read(path)
    assert back.qb == qb and back.out_w[0] == -1.5 * qb
    restored = model.Net(128)
    train._initialise(restored, path)
    assert torch.equal(restored.out.weight, net.out.weight)
    assert torch.equal(restored.out.bias, net.out.bias)
    back.out_w.fill(0)
    assert evaluate(back, START) == 100
    back.out_w[0] = 2 * qb
    with pytest.raises(ValueError):
        write(path, back)
    data = bytearray(path.read_bytes())
    data[12:16] = (64).to_bytes(4, "little")
    path.write_bytes(data)
    with pytest.raises(ValueError):
        read(path)


def test_unsupported_scale_and_truncated_wide_header(tmp_path):
    from vektr_trainer import model
    with pytest.raises(ValueError, match="unsupported output scale"):
        model.quantise(model.Net(128), 256)
    net = zero_net()
    net.qb = 512
    path = tmp_path / "wide.vknn"
    write(path, net)
    path.write_bytes(path.read_bytes()[:15])
    with pytest.raises(ValueError, match="truncated"):
        read(path)
