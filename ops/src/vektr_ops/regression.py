"""Offline Lichess regression pilot. All scores are from the side to move."""
import hashlib
import json
import statistics
from pathlib import Path

import chess
import chess.engine

PILOT = Path(__file__).resolve().parents[3] / "regression" / "pilot-v1.jsonl"
REFERENCE_NODES = 1_300_000


def replay(case):
    board = chess.Board()
    for move in case["history"].split():
        board.push_uci(move)
    if board.fen() != case["fen"] or board.ply() != case["ply"]:
        raise ValueError(f"History mismatch in {case['game']}")
    return board


def configure(engine):
    engine.configure({"Threads": 1, "Hash": 16})


def evaluate(engine, board, move):
    info = engine.analyse(board, chess.engine.Limit(nodes=REFERENCE_NODES),
                          root_moves=[board.parse_uci(move)], game=object())
    return info["score"].pov(board.turn).score(mate_score=100000)


def reference(engine, case):
    """Find alternatives, then give each move an independent search with equal budget."""
    board = replay(case)
    lines = engine.analyse(board, chess.engine.Limit(nodes=1_000_000), multipv=3, game=object())
    moves = [line["pv"][0].uci() for line in lines] + [case["played"]]
    if case["alternative"]:
        moves.append(case["alternative"])
    return {move: evaluate(engine, board, move) for move in dict.fromkeys(moves)}


def load_cases(path=PILOT):
    cases = [json.loads(line) for line in path.read_text().splitlines()]
    if not cases or len({c["game"] for c in cases}) != len(cases):
        raise ValueError("Empty pilot or duplicate game")
    seen = set()
    for case in cases:
        board = replay(case)
        position = tuple(board.fen().split()[:4])
        if position in seen:
            raise ValueError(f"Duplicate position in {case['game']}")
        seen.add(position)
        for move in case["scores"]:
            if board.parse_uci(move) not in board.legal_moves:
                raise ValueError(f"Illegal reference move in {case['game']}")
        if case["played"] not in case["scores"] or (
            case["severe"] and case["alternative"] not in case["scores"]
        ):
            raise ValueError(f"Missing reference in {case['game']}")
    return cases


def judge(case, move, referee):
    scores = case["scores"]
    value = scores.get(move)
    if value is None:
        value = evaluate(referee, replay(case), move)
    loss = max(0, max(scores.values()) - value)
    return {"move": move, "score": value, "loss": loss, "solved": loss <= 50}


def fingerprint(cases):
    return hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()


def run(cases, binary, referee, nodes):
    with chess.engine.SimpleEngine.popen_uci(str(binary.resolve()), timeout=120) as engine:
        configure(engine)
        results = {}
        for case in cases:
            board = replay(case)
            reply = engine.play(board, chess.engine.Limit(nodes=nodes), game=object())
            if reply.move not in board.legal_moves:
                raise ValueError(f"No legal move for {case['game']}")
            results[case["game"]] = judge(case, reply.move.uci(), referee)
        return {
            "engine": engine.id["name"],
            "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
            "dataset_sha256": fingerprint(cases),
            "nodes": nodes,
            "results": results,
        }


def summary(cases, report, baseline=None):
    results = report["results"]
    if baseline is not None and (
        baseline["nodes"] != report["nodes"]
        or baseline["dataset_sha256"] != report["dataset_sha256"]
        or baseline["results"].keys() != results.keys()
    ):
        raise ValueError("Comparison needs identical games and node budgets")
    yield f"{report['engine']} at {report['nodes']} nodes, 1 thread, 16 MiB hash"
    for group in ("all", "development", "held-out", "control", "severe"):
        rows = [results[c["game"]] for c in cases if group in ("all", c["split"])
                or (group == "severe" and c["severe"])]
        if rows:
            solved = sum(r["solved"] for r in rows)
            blunders = sum(r["loss"] > 200 for r in rows)
            yield f"{group}: {solved}/{len(rows)} solved, {blunders} over 200 cp"
    losses = [r["loss"] for r in results.values()]
    yield f"Loss in cp: mean {statistics.mean(losses):.1f}, median {statistics.median(losses):g}"
    if baseline:
        previous = baseline["results"]
        fixed = sum(row["solved"] and not previous[k]["solved"] for k, row in results.items())
        lost = sum(not row["solved"] and previous[k]["solved"] for k, row in results.items())
        yield f"vs {baseline['engine']}: {fixed} fixed, {lost} regressed"
    for case in cases:
        game = case["game"]
        row = results[game]
        label = "miss"
        if baseline:
            old = baseline["results"][game]
            if old["solved"] == row["solved"]:
                continue
            label = "fixed" if row["solved"] else "regressed"
        elif row["solved"]:
            continue
        best = max(case["scores"], key=case["scores"].get)
        yield (f"{label} https://lichess.org/{game}#{case['ply']} "
               f"{row['move']} vs {best} ({row['loss']} cp loss)")
