"""Deterministic fixed-size batches with a cumulative endpoint quota."""

import torch


class Stream:
    """Shuffle without replacement, reconstructing the current epoch on resume."""

    def __init__(self, indices, seed, consumed):
        self.indices = indices
        self.seed = seed
        self.epoch, self.offset = divmod(consumed, len(indices))
        self.perm = None

    def take(self, count):
        if not count:
            return self.indices[:0]
        chunks = []
        while count:
            if self.perm is None:
                device = self.indices.device
                generator = torch.Generator(device=device).manual_seed(self.seed + 2 * self.epoch)
                self.perm = torch.randperm(len(self.indices), device=device, generator=generator)
            n = min(count, len(self.indices) - self.offset)
            chunks.append(self.indices[self.perm[self.offset : self.offset + n]])
            self.offset += n
            count -= n
            if self.offset == len(self.indices):
                self.epoch += 1
                self.offset, self.perm = 0, None
        return torch.cat(chunks) if len(chunks) > 1 else chunks[0]


def counts(steps, batch, share):
    total = steps * batch
    targeted = round(total * share)
    return total - targeted, targeted


def batches(data, train_idx, targeted, cfg, start):
    n_base, n_target = counts(start, cfg.batch, cfg.endpoint_share)
    base = Stream(train_idx, cfg.seed, n_base)
    if targeted is not None:
        extra = Stream(torch.arange(len(targeted[0]), device=train_idx.device), cfg.seed + 1, n_target)
    for step in range(start, cfg.steps):
        _, cumulative = counts(step + 1, cfg.batch, cfg.endpoint_share)
        take = cumulative - n_target
        n_target = cumulative
        idx = base.take(cfg.batch - take)
        if take:
            other = extra.take(take)
            yield tuple(torch.cat((d[idx], t[other])) for d, t in zip(data, targeted))
        else:
            yield tuple(d[idx] for d in data)
