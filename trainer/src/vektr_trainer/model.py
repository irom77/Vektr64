"""The PyTorch model and its quantisation to the integer network (see context.md)."""

import numpy as np
import torch
from torch import nn

from .features import DEFAULT_HIDDEN, EMPTY, INPUTS, flip
from .vknn import OUTPUT_SCALES, QA, QB, SCALE, QNet

LIMIT = 1.98  # 1.98 * 255 = 504.9 <= 505 and 1.98 * 64 = 126.7 <= 127


class Net(nn.Module):
    def __init__(self, hidden: int = DEFAULT_HIDDEN) -> None:
        super().__init__()
        self.qat = False
        self.ft = nn.EmbeddingBag(INPUTS + 1, hidden, mode="sum", padding_idx=EMPTY)
        self.ft_bias = nn.Parameter(torch.zeros(hidden))
        self.out = nn.Linear(2 * hidden, 1)
        with torch.no_grad():
            self.ft.weight.normal_(0.0, 0.05)
            self.ft.weight[EMPTY].zero_()
        self.register_buffer("flipped", torch.tensor([flip(i) for i in range(INPUTS + 1)], dtype=torch.long))

    def forward(self, features: torch.Tensor, stm: torch.Tensor) -> torch.Tensor:
        """Score for the side to move, in units of 400 centipawns."""
        if self.qat:
            return self._quantized_forward(features, stm)
        white = self.ft(features) + self.ft_bias
        black = self.ft(self.flipped[features]) + self.ft_bias
        black_to_move = (stm.reshape(-1, 1) != 0)
        us = torch.where(black_to_move, black, white)
        them = torch.where(black_to_move, white, black)
        hidden = torch.cat([us.clamp(0.0, 1.0) ** 2, them.clamp(0.0, 1.0) ** 2], dim=1)
        return self.out(hidden).squeeze(1)

    def _quantized_forward(self, features, stm):
        """VKNN v1 arithmetic with straight-through gradients."""
        def scaled(param, scale):
            # Export multiplies in double precision before rounding.
            x = param.double() * scale
            return (x + (x.round() - x).detach()).to(param.dtype)

        def trunc(x):
            return x + (x.trunc() - x).detach()

        table = scaled(self.ft.weight, QA)
        bias = scaled(self.ft_bias, QA)

        def accumulate(indices):
            return nn.functional.embedding_bag(indices, table, mode="sum", padding_idx=EMPTY) + bias

        white, black = accumulate(features), accumulate(self.flipped[features])
        turn = stm.reshape(-1, 1) != 0
        hidden = torch.cat([torch.where(turn, black, white), torch.where(turn, white, black)], dim=1)
        # The squared dot product can exceed float32's exact integer range.
        total = nn.functional.linear(hidden.clamp(0, QA).square().double(),
                                     scaled(self.out.weight, QB).double()).squeeze(1)
        acc = trunc(total / QA) + scaled(self.out.bias, QA * QB).double()
        cp = trunc(acc * SCALE / (QA * QB)).clamp(-20000, 20000)
        return (cp / SCALE).to(table.dtype)

    @torch.no_grad()
    def clip_(self) -> None:
        for p in (self.ft.weight, self.ft_bias, self.out.weight):
            p.clamp_(-LIMIT, LIMIT)


def _round(values: torch.Tensor, scale: float) -> np.ndarray:
    return np.rint(values.detach().cpu().double().numpy() * scale)


def quantise(net: Net, qb: int = QB) -> QNet:
    """Float weights to the integer network: features by QA, output weights by QB, output bias by QA * QB."""
    if qb not in OUTPUT_SCALES:
        raise ValueError(f"unsupported output scale {qb}")
    ft_w = _round(net.ft.weight[:INPUTS], QA).astype(np.int16)
    ft_b = _round(net.ft_bias, QA).astype(np.int16)
    out_w = _round(net.out.weight[0], qb).astype(np.int16)
    out_b = int(_round(net.out.bias[0], QA * qb))
    return QNet(ft_w, ft_b, out_w, out_b, qb)
