"""Offline material and attacking compensation measurements, from the mover's perspective."""

import hashlib
import json
import statistics
import subprocess
from concurrent.futures import ThreadPoolExecutor

import chess
import chess.engine

from vektr_ops.regression import PILOT, configure, fingerprint, replay

DATA = PILOT.parent / "compensation" / "positions-v1.jsonl"
BUDGETS = (50_000, 250_000, 1_000_000, 5_000_000)
REFERENCE_NODES = 2_000_000


def material(board):
    """Conventional material, in centipawns, positive for the side to move."""
    return sum(
        value * (len(board.pieces(piece, board.turn)) - len(board.pieces(piece, not board.turn)))
        for piece, value in enumerate((100, 300, 300, 500, 900), 1)
    )


def classify(before, forced):
    gap = before - forced
    if gap <= 30:
        return "sound"
    if gap > 150:
        return "unsound"
    return "uncertain"


def load(path=DATA):
    cases = [json.loads(line) for line in path.read_text().splitlines()]
    seen = set()
    games = set()
    for case in cases:
        board = replay(case)
        key = tuple(board.fen().split()[:4])
        if key in seen or case["game"] in games:
            raise ValueError(f"Repeated game or position in {case['game']}")
        seen.add(key)
        games.add(case["game"])
        if board.parse_uci(case["move"]) not in board.legal_moves:
            raise ValueError("Illegal reference move")
        if case["group"] in ("unsound", "sound"):
            after = material(board)
            reply, offer = board.pop(), board.pop()
            if (offer.to_square != reply.to_square or after >= min(0, material(board))
                    or classify(case["before"], case["forced"]) != case["group"]):
                raise ValueError(f"Invalid sacrifice in {case['game']}")
            board.parse_uci(case["best"])
    return cases


def probe(binary, net, boards):
    command = [str(binary.resolve()), "diagnose"]
    if net:
        command.append(str(net.resolve()))
    result = subprocess.run(command, input="".join(b.fen() + "\n" for b in boards),
                            text=True, capture_output=True, timeout=120)
    lines = result.stdout.splitlines()
    if result.returncode or len(lines) != len(boards):
        raise ValueError(f"diagnose failed, check binary and network: {result.stderr.strip()}")
    return [tuple(map(int, line.split())) for line in lines]


def search(engine, board, nodes, forced=None):
    moves = [board.parse_uci(forced)] if forced else None
    info = engine.analyse(board, chess.engine.Limit(nodes=nodes), game=object(), root_moves=moves)
    return {
        "score": info["score"].pov(board.turn).score(mate_score=100_000),
        "depth": info["depth"],
        "nodes": info["nodes"],
        "pv": [m.uci() for m in info["pv"]],
    }


def measure(engine, case, scores):
    board = replay(case)
    raw, quiet = scores
    row = dict(game=case["game"], material=material(board), raw=raw, quiet=quiet, searches={})
    budgets = BUDGETS + ((20_000_000,) if case["group"] == "persistent" else ())
    for n in budgets:
        row["searches"][str(n)] = search(engine, board, n)
    if "before" in case:
        board.pop()
        offer = board.pop()
        row["decision"] = search(engine, board, 250_000)
        row["chose_offer"] = row["decision"]["pv"][0] == offer.uci()
    return row


def run(cases, binary, net=None, jobs=1):
    scores = probe(binary, net, [replay(c) for c in cases])

    def batch(i):
        with chess.engine.SimpleEngine.popen_uci(str(binary.resolve()), timeout=180) as engine:
            configure(engine)
            if net:
                engine.configure({"EvalFile": str(net.resolve())})
            return [measure(engine, cases[j], scores[j]) for j in range(i, len(cases), jobs)]

    with ThreadPoolExecutor(jobs) as pool:
        rows = {r["game"]: r for batch_rows in pool.map(batch, range(jobs)) for r in batch_rows}
    return {
        "dataset_sha256": fingerprint(cases),
        "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "network_sha256": hashlib.sha256(net.read_bytes()).hexdigest() if net else "embedded",
        "results": rows,
    }


def verify(cases, stockfish, jobs=1):
    """Repeat the independent reference searches, including the offer before acceptance."""
    def batch(i):
        with chess.engine.SimpleEngine.popen_uci(str(stockfish.resolve()), timeout=180) as engine:
            if engine.id["name"] != "Stockfish 19":
                raise ValueError("Expected Stockfish 19")
            configure(engine)
            for case in cases[i::jobs]:
                board = replay(case)
                result = search(engine, board, REFERENCE_NODES)
                if (result["score"], result["pv"][0]) != (case["ref"], case["move"]):
                    raise ValueError(f"Reference mismatch in {case['game']}")
                if "before" in case:
                    board.pop()
                    offer = board.pop().uci()
                    best = search(engine, board, REFERENCE_NODES)
                    forced = best if best["pv"][0] == offer else search(
                        engine, board, REFERENCE_NODES, offer
                    )
                    if (best["score"], best["pv"][0], forced["score"]) != (
                        case["before"], case["best"], case["forced"]
                    ):
                        raise ValueError(f"Offer mismatch in {case['game']}")

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(batch, range(jobs)))


def groups(cases):
    for name in ("unsound", "sound", "attack", "material", "balanced", "persistent"):
        members = [c for c in cases if c["group"] == name]
        if members:
            yield name, members
        if name == "unsound":
            for synthetic, label in ((False, "  played"), (True, "  constructed")):
                subset = [c for c in members if c["synthetic"] == synthetic]
                if subset:
                    yield label, subset


def differences(cases, results, stage):
    gaps = []
    for case in cases:
        row = results[case["game"]]
        score = row[stage] if stage in ("raw", "quiet") else row["searches"][str(stage)]["score"]
        gaps.append(score - case["ref"])
    return gaps


def summary(cases, report, comparison=None):
    for data in (report, comparison):
        if data is not None and (data["dataset_sha256"] != fingerprint(cases)
                                 or set(data["results"]) != {c["game"] for c in cases}):
            raise ValueError("Report and position set do not match")
    results = report["results"]
    yield "Mean signed difference / mean absolute difference vs Stockfish 19 (cp)"
    yield f"{'group':<15} {'n':>3}" + "".join(
        f"{s:>12}" for s in ("NNUE", "quiet", "50k", "250k", "1M", "5M")
    )
    for name, members in groups(cases):
        cells = []
        for stage in ("raw", "quiet", *BUDGETS):
            gaps = differences(members, results, stage)
            cells.append(f"{round(statistics.mean(gaps)):+}/{statistics.mean(map(abs, gaps)):.0f}")
        yield f"{name:<15} {len(members):3}" + "".join(f"{s:>12}" for s in cells)
    yield "Exact offer selected at 250k nodes before acceptance"
    for name, members in groups(cases):
        if "before" in members[0]:
            count = sum(results[c["game"]]["chose_offer"] for c in members)
            yield f"{name}: {count}/{len(members)}"
    yield "Persistent positions (UCI move and score in cp)"
    for case in cases:
        if case["group"] == "persistent":
            searches = results[case["game"]]["searches"]
            cells = []
            for n in (250_000, 5_000_000, 20_000_000):
                item = searches[str(n)]
                cells.append(f"{n//1000}k {item['pv'][0]} {item['score']:+}")
            yield f"https://lichess.org/{case['game']}#{case['ply']}  " + "  ".join(cells)
    if comparison is not None:
        yield "Change in mean absolute difference at 5M nodes (negative is closer)"
        for name, members in groups(cases):
            current = differences(members, results, BUDGETS[-1])
            previous = differences(members, comparison["results"], BUDGETS[-1])
            delta = statistics.mean(map(abs, current)) - statistics.mean(map(abs, previous))
            yield f"{name}: {delta:+.1f} cp"
