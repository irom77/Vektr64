"""SPSA tuning of the engine's search parameters by self-play.

Each iteration nudges every tunable parameter up and down at once (the sign of each nudge is
random), plays the two settings against each other, and moves the parameters towards the side
that won more.
"""

import random
import re
from dataclasses import dataclass

C_END_DIV = 20  # final perturbation: a twentieth of the range, at least 1
R_END = 0.002  # final learning rate
A_SHARE = 0.1  # stability constant, as a share of the iterations
ALPHA = 0.602
GAMMA = 0.101
EMPTY_LIMIT = 3  # this many batches with no games in a row stop the run


class TuneFailed(Exception):
    """The tuner cannot make progress."""


@dataclass(frozen=True)
class Param:
    name: str
    value: int
    lo: int
    hi: int


LINE = re.compile(r"^(\s*)(\w+)(\s+)(-?\d+)(?=\s|$)")


def read_params(text: str) -> list[Param]:
    """The parameters in a file of `name value min max` lines; `#` starts a comment."""
    params = []
    for line in text.splitlines():
        fields = line.split("#", 1)[0].split()
        if not fields:
            continue
        if len(fields) != 4:
            raise ValueError(f"bad parameter line: {line!r}")
        params.append(Param(fields[0], int(fields[1]), int(fields[2]), int(fields[3])))
    return params


def write_params(text: str, values: dict[str, int]) -> str:
    """The text with the value column of the named lines replaced; all else is kept."""
    out = []
    for line in text.splitlines(keepends=True):
        match = LINE.match(line)
        if match and match.group(2) in values:
            line = line[: match.start(4)] + str(values[match.group(2)]) + line[match.end(4) :]
        out.append(line)
    return "".join(out)


SWITCH_OF = (
    ("null_", "null_move"),
    ("lmr_", "lmr"),
    ("asp_", "aspiration"),
    ("rfp_", "rfp"),
    ("lmp_", "lmp"),
    ("fut_", "futility"),
    ("iir_", "iir"),
    ("razor_", "razoring"),
    ("se_", "singular"),
    ("pc_", "probcut"),
    ("king_", "king_retry"),
    ("corr_", "corr_hist"),
    ("capt_", "capt_hist"),
    ("hist_", "hist_lmr"),
    ("adapt_", "adapt_time"),
)


def switched_off(params: list[Param]) -> list[tuple[Param, str]]:
    """The parameters of a technique whose switch is 0, each with the name of that switch."""
    value = {p.name: p.value for p in params}
    return [
        (p, switch)
        for p in params
        for prefix, switch in SWITCH_OF
        if p.name.startswith(prefix) and p.hi - p.lo > 1 and value.get(switch) == 0
    ]


def tunable(params: list[Param], only: list[str] | None) -> list[Param]:
    """Parameters with a range wider than a switch's and whose technique is on, or exactly
    the ones named in `only`."""
    if only is None:
        off = {p.name for p, _ in switched_off(params)}
        return [p for p in params if p.hi - p.lo > 1 and p.name not in off]
    by_name = {p.name: p for p in params}
    chosen = []
    for name in only:
        if name not in by_name:
            raise ValueError(f"unknown parameter: {name}")
        if by_name[name].hi - by_name[name].lo <= 1:
            raise ValueError(f"{name} is a switch, not a tunable value")
        chosen.append(by_name[name])
    return chosen


def new_state(params: list[Param], iterations: int, seed: int) -> dict:
    """A fresh run over `params`, starting from their file values."""
    return {
        "name": None,
        "ref": None,
        "only": None,
        "seed": seed,
        "iterations": iterations,
        "k": 0,
        "empty": 0,
        "theta": {p.name: float(p.value) for p in params},
        "start": {p.name: p.value for p in params},
        "lo": {p.name: p.lo for p in params},
        "hi": {p.name: p.hi for p in params},
        "games": 0,
        "wins": 0,
        "draws": 0,
        "losses": 0,
    }


def rounded(state: dict) -> dict[str, int]:
    """The current values as the integers the engine takes."""
    return {name: round(value) for name, value in state["theta"].items()}


def step(state: dict, play) -> dict:
    """One SPSA iteration; `play(plus, minus, seed)` returns the plus side's (wins, draws, losses)."""
    k = state["k"] + 1
    n = state["iterations"]
    a_const = A_SHARE * n
    rng = random.Random(state["seed"] * 1_000_003 + k)
    plus, minus, rate, delta = {}, {}, {}, {}
    for name, theta in state["theta"].items():
        lo, hi = state["lo"][name], state["hi"][name]
        c_end = max(1.0, (hi - lo) / C_END_DIV)
        c = c_end * (n / k) ** GAMMA
        a = R_END * c_end**2 * ((n + a_const) / (k + a_const)) ** ALPHA
        delta[name] = rng.choice((1, -1))
        plus[name] = min(hi, max(lo, round(theta + c * delta[name])))
        minus[name] = min(hi, max(lo, round(theta - c * delta[name])))
        rate[name] = a / c
    wins, draws, losses = play(plus, minus, state["seed"] * 1_000_003 + k)
    if wins + draws + losses == 0:
        if state["empty"] + 1 >= EMPTY_LIMIT:
            raise TuneFailed(f"{EMPTY_LIMIT} batches in a row played no games")
        return {**state, "empty": state["empty"] + 1}
    result = wins - losses
    theta = {
        name: min(state["hi"][name], max(state["lo"][name], value + rate[name] * delta[name] * result))
        for name, value in state["theta"].items()
    }
    return {
        **state,
        "k": k,
        "empty": 0,
        "theta": theta,
        "games": state["games"] + wins + draws + losses,
        "wins": state["wins"] + wins,
        "draws": state["draws"] + draws,
        "losses": state["losses"] + losses,
    }
