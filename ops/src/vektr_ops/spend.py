"""The spend ledger: one file per burst in `nets:spend/<month>/`, opened before the pod starts.

An entry that was opened and never closed counts at what was reserved for it, so a crash can
only make the books higher than the truth, never lower. Entries are never deleted.
"""

import math
from decimal import ROUND_CEILING, Decimal

from vektr_ops import burst
from vektr_ops.store import Store, read_json, write_json

REPO = "nets"


def month_of(now: str) -> str:
    """`2026-11-30T04:02:30Z` -> `2026-11`."""
    return now[:7]


def open_entry(store: Store, run: str, now: str, reserved: float) -> str:
    """Record that a burst is about to start, with the most it can cost; returns the entry's path."""
    compact = now.replace("-", "").replace(":", "")
    path = f"spend/{month_of(now)}/{run}-{compact}.json"
    write_json(store, REPO, path, {"run": run, "started": now, "reserved": reserved})
    return path


def cost_of(rate: float, seconds: float) -> float:
    """USD for `seconds` at `rate` USD/h, rounded up to the cent (exact decimal arithmetic)."""
    cents = Decimal(str(rate)) * Decimal(str(seconds)) * 100 / 3600
    return float(cents.to_integral_value(rounding=ROUND_CEILING) / 100)


def close_entry(
    store: Store, path: str, *, pod: str, gpu: str, rate: float, seconds: float, ended: str
) -> float:
    """Complete an entry with what the burst really cost; returns the cost."""
    entry = read_json(store, REPO, path) or {}
    cost = cost_of(rate, seconds)
    entry.update({"pod": pod, "gpu": gpu, "rate": rate, "seconds": seconds, "ended": ended, "cost": cost})
    write_json(store, REPO, path, entry, overwrite=True)
    return cost


def _amount(value) -> bool:
    """True for a plain finite number of at least zero (a bool is not a number here).

    An integer too large for a float is an amount: it counts as infinity, which no cap allows.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return value >= 0 and (isinstance(value, int) or math.isfinite(value))


def _usd(value) -> float:
    try:
        return float(value)
    except OverflowError:
        return math.inf


def month_total(store: Store, month: str) -> float:
    """What the month's bursts cost: `cost` where closed, else `reserved`.

    A closed entry with a valid `cost` counts that cost, whatever its `reserved`. Any other entry whose
    `cost` or `reserved` is not a number >= 0 is broken; it counts as the larger of an hour at the rate
    cap and its `reserved` when that is valid, so it can never lower the total.
    """
    total = 0.0
    for path in store.list(REPO, f"spend/{month}/"):
        try:
            entry = read_json(store, REPO, path)
        except ValueError:
            entry = None
        if not isinstance(entry, dict):
            total += burst.MAX_RATE
            continue
        cost, reserved = entry.get("cost"), entry.get("reserved")
        if _amount(cost):
            total += _usd(cost)
        elif "cost" not in entry and _amount(reserved):
            total += _usd(reserved)
        else:
            total += max(burst.MAX_RATE, _usd(reserved) if _amount(reserved) else 0.0)
    return total if math.isinf(total) else round(total, 2)


def parse_cap(text: str | None) -> float | None:
    """The monthly cap from the environment: a finite number above zero, else None (automatic rounds off)."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and value > 0 else None
