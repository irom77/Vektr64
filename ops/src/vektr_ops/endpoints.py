"""A1 offline feasibility study. Scores always use the player entering quiescence."""

import hashlib
import json
import random
import statistics
import subprocess
from contextlib import ExitStack
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import chess
import chess.engine
import chess.pgn

from vektr_ops.compensation import DATA, material
from vektr_ops.regression import PILOT, configure

DIRECTORY = PILOT.parent / "endpoints"
SAMPLE = DIRECTORY / "pilot-v1.jsonl"
TARGETS = {"sound": 150, "suspicious": 300, "checking": 200, "defense": 150,
           "material": 100, "ordinary": 100}
NODES = 250_000


def key(board):
    return " ".join(board.fen().split()[:4])


def excluded():
    return {" ".join(json.loads(line)["fen"].split()[:4])
            for path in (PILOT, DATA) for line in path.read_text().splitlines()}


def trace(binary, net, boards):
    command = [str(binary.resolve()), "endpoints", str(net.resolve())]
    output = subprocess.run(command, input="".join(b.fen() + "\n" for b in boards),
                            capture_output=True, text=True, timeout=180, check=True)
    for b, line in zip(boards, output.stdout.splitlines(), strict=True):
        raw, quiet, *moves = line.split()
        end = b.copy(stack=False)
        for move in moves:
            end.push_uci(move)
        yield int(raw), int(quiet), moves, end


def offer(board):
    if len(board.move_stack) < 2 or material(board) >= 0:
        return False
    start = board.copy(stack=2)
    reply = start.pop()
    if not start.is_capture(reply):
        return False
    move = start.pop()
    return move.to_square == reply.to_square and material(start) > material(board)


def candidates(job, *, require_deficit=False, shuffle_plies=False):
    path, binary, net = job
    banned = excluded()
    rows = []
    counts = Counter()
    with path.open() as file:
        while (game := chess.pgn.read_game(file)) is not None:
            if game.errors or game.headers["Result"] == "*" or game.board().fen() != chess.STARTING_FEN:
                continue
            moves = list(game.mainline_moves())
            game_id = hashlib.sha256(" ".join(m.uci() for m in moves).encode()).hexdigest()[:20]
            b = chess.Board()
            boards = []
            for ply, move in enumerate(moves[:90], 1):
                b.push(move)
                if 22 <= ply < len(moves) and not b.is_check() and len(b.piece_map()) >= 10:
                    boards.append(b.copy(stack=2))
            counts["games"] += 1
            if shuffle_plies:
                # Uniform first qualifying ply per group, independent of file order.
                random.Random(64 ^ int(game_id, 16)).shuffle(boards)
            found = set()
            for board, (raw, quiet, line, end) in zip(boards, trace(binary, net, boards), strict=True):
                if (abs(quiet) > 800 or end.is_game_over() or end.is_check()
                        or key(board) in banned or key(end) in banned):
                    continue
                counts["eligible"] += 1
                gain = quiet - raw
                counts["gain100"] += gain >= 100
                check = bool(line and board.is_capture(board.parse_uci(line[0]))
                             and board.gives_check(board.parse_uci(line[0])))
                counts["checking"] += check
                labels = []
                if line and offer(board) and abs(quiet) <= 220:
                    labels.append("sound")
                if check:
                    labels.append("checking")
                if line and len(line) % 2 and gain >= 50 and not check:
                    labels.append("defense")
                if gain >= 100 and not check:
                    labels.append("suspicious")
                if not line and -400 <= material(board) <= -100 and not any(board.generate_legal_captures()):
                    labels.append("material")
                if not line and material(board) == 0 and abs(raw) <= 150:
                    labels.append("ordinary")
                for label in labels:
                    if label in found:
                        continue
                    if require_deficit and label in ("sound", "suspicious") and (
                            material(board) >= 0 or (-1) ** len(line) * material(end) >= 0):
                        continue
                    found.add(label)
                    ply = board.ply()
                    rows.append(dict(game=game_id, source=path.parent.name, round=game.headers["Round"],
                                     group=label, history=" ".join(m.uci() for m in moves[:ply]),
                                     fen=board.fen(), raw=raw, quiet=quiet, line=line, end=end.fen()))
    return counts, rows


def extract(archive, binary, net, jobs, batches=40):
    paths = sorted(archive.glob("*/games.pgn"), reverse=True)[:batches]
    if not paths:
        raise ValueError("No match batches found")
    counts, rows = Counter(), []
    with ProcessPoolExecutor(jobs) as pool:
        for stats, batch in pool.map(candidates, [(p, binary, net) for p in paths]):
            counts.update(stats)
            rows.extend(batch)
    return counts, rows


def position(row):
    board = chess.Board()
    for move in row["history"].split():
        board.push_uci(move)
    if board.fen() != row["fen"]:
        raise ValueError(f"History mismatch in {row['game']}")
    return board


def reference(engine, board, nodes, forced=None):
    moves = [forced] if forced else None
    info = engine.analyse(board, chess.engine.Limit(nodes=nodes), root_moves=moves, game=object())
    score = info["score"].pov(board.turn)
    return score.score(), info["pv"][0]


def label(engine, candidate):
    row = candidate.copy()
    board = position(row)
    side = board.turn
    if row["group"] == "sound":
        start = board.copy()
        start.pop()
        sacrifice = start.pop()
        best, move = reference(engine, start, NODES)
        if best is None or abs(best) > 180:
            return None
        played = best if move == sacrifice else reference(engine, start, NODES, sacrifice)[0]
        if played is None or best - played > 30:
            return None
        row.update(before=best, forced=played, best=move.uci())
    for uci in row["line"]:
        board.push_uci(uci)
    sign = 1 if board.turn == side else -1
    score, move = reference(engine, board, 25_000)
    if score is None:
        return None
    row["screen"] = sign * score
    score, move = reference(engine, board, NODES)
    if score is None:
        return None
    if row["group"] == "defense" and (board.is_capture(move) or board.gives_check(move) or move.promotion):
        return None
    row.update(ref=sign * score, reply=move.uci(), material=sign * material(board))
    return row


def select(rows, stockfish, jobs, progress=None):
    """Commit choices in shuffled order, independent of worker scheduling."""
    games, positions = set(), excluded()
    chosen = []
    rng = random.Random(64)
    with ExitStack() as stack:
        engines = []
        for _ in range(jobs):
            e = stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(stockfish.resolve()), timeout=300))
            if e.id["name"] != "Stockfish 19":
                raise ValueError("Expected Stockfish 19")
            configure(e)
            engines.append(e)
        pool = stack.enter_context(ThreadPoolExecutor(jobs))
        for group, count in TARGETS.items():
            options = [x for x in rows if x["group"] == group]
            if group in ("sound", "suspicious"):
                options = [x for x in options if material(chess.Board(x["fen"])) < 0
                           and (-1) ** len(x["line"]) * material(chess.Board(x["end"])) < 0]
            rng.shuffle(options)
            left = count
            while left and options:
                batch = []
                while options and len(batch) < min(jobs, left):
                    row = options.pop()
                    if row["game"] not in games and not (keys(row) & positions):
                        batch.append(row)
                for row in pool.map(label, engines, batch):
                    if row and row["game"] not in games and not (keys(row) & positions):
                        games.add(row["game"])
                        positions.update(keys(row))
                        chosen.append(row)
                        left -= 1
            if left:
                raise ValueError(f"Need {left} more {group} positions. Increase --batches.")
            if progress:
                progress(group, chosen)
    return chosen


def keys(row):
    return {" ".join(row[field].split()[:4]) for field in ("fen", "end")}


def endpoint(row):
    board = position(row)
    for uci in row["line"]:
        move = board.parse_uci(uci)
        if not (board.is_check() or board.is_capture(move) or move.promotion == chess.QUEEN):
            raise ValueError(f"Non-quiescence move in {row['game']}")
        board.push(move)
    if board.fen() != row["end"] or board.is_check() or board.is_game_over():
        raise ValueError(f"Invalid endpoint in {row['game']}")
    return board


def audit(rows):
    if Counter(r["group"] for r in rows) != TARGETS:
        raise ValueError("Expected exactly the six pilot quotas")
    audit_rows(rows, excluded(), set())
    selected = {r["game"]: n for r, n in stress_cases(rows)}
    if {r["game"]: r["deep"]["nodes"] for r in rows if "deep" in r} != selected:
        raise ValueError("Missing or misplaced high-budget checks")


def audit_rows(rows, used, games):
    for row in rows:
        if keys(row) & used or row["game"] in games:
            raise ValueError(f"Overlapping positions or games: {row['game']}")
        used.update(keys(row))
        games.add(row["game"])
        end = endpoint(row)
        reply = end.parse_uci(row["reply"])
        b = chess.Board(row["fen"])
        sign = 1 if end.turn == b.turn else -1
        if row["material"] != sign * material(end) or b.is_check() or reply not in end.legal_moves:
            raise ValueError(f"Invalid side or material in {row['game']}")
        line = row["line"]
        gain = row["quiet"] - row["raw"]
        check = bool(line and b.is_capture(b.parse_uci(line[0])) and b.gives_check(b.parse_uci(line[0])))
        if gain < 0 or bool(line) != (gain > 0):
            raise ValueError(f"Inconsistent stand pat in {row['game']}")
        match row["group"]:
            case "sound":
                valid = (line and offer(position(row)) and row["material"] < 0
                         and abs(row["before"]) <= 180 and row["before"] - row["forced"] <= 30)
            case "checking":
                valid = check
            case "defense":
                valid = (not check and sign == -1 and gain >= 50 and not end.is_capture(reply)
                         and not end.gives_check(reply) and not reply.promotion)
            case "suspicious":
                valid = not check and gain >= 100 and material(b) < 0 and row["material"] < 0
            case "material":
                valid = not line and -400 <= material(b) <= -100 and not any(b.generate_legal_captures())
            case "ordinary":
                valid = not line and material(b) == 0 and abs(row["raw"]) <= 150
        if not valid:
            raise ValueError(f"Invalid category in {row['game']}")

def verify_traces(rows, binary, net):
    """Replay normal diagnostic scores and prove the traced endpoint accounts for the score."""
    from vektr_ops.compensation import probe

    starts = [chess.Board(row["fen"]) for row in rows]
    ends = [chess.Board(row["end"]) for row in rows]
    probes = probe(binary, net, starts + ends)
    for i, (row, result) in enumerate(zip(rows, trace(binary, net, starts), strict=True)):
        raw, quiet, moves, end = result
        if (probes[i] != (raw, quiet) or (raw, quiet, moves, end.fen()) !=
                (row["raw"], row["quiet"], row["line"], row["end"])):
            raise ValueError(f"Trace differs for {row['game']}")
        sign = 1 if starts[i].turn == end.turn else -1
        if probes[i + len(rows)][0] * sign != quiet:
            raise ValueError(f"Endpoint score differs for {row['game']}")


def load(path=SAMPLE):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    audit(rows)
    return rows


def summary(rows):
    yield "Scores in cp from the side entering quiescence. Positive bias favors that side."
    yield f"{'Group':<14} {'N':>4} {'Bias':>7} {'MAE':>7} {'Median |gap|':>13} {'Gap >150':>9}"
    for group in (*TARGETS, "all"):
        gaps = [r["quiet"] - r["ref"] for r in rows if group in (r["group"], "all")]
        absolute = list(map(abs, gaps))
        yield (f"{group:<14} {len(gaps):4} {statistics.mean(gaps):+7.1f} "
               f"{statistics.mean(absolute):7.1f} {statistics.median(absolute):13.1f} "
               f"{sum(g > 150 for g in gaps):9}")
    unstable = sum(abs(r["screen"] - r["ref"]) > 100 for r in rows)
    yield f"Reference shifted by over 100 cp between 25k and 250k nodes: {unstable}/{len(rows)}"

    deep = [r for r in rows if "deep" in r]
    if not deep:
        return
    scored = [r for r in deep if r["deep"]["score"] is not None]
    large = sum(r["quiet"] - r["deep"]["score"] > 150 for r in scored)
    yield f"High-budget checks: {large}/{len(scored)} gaps above +150 cp, {len(deep)-len(scored)} mates"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(directory, rows, counts, binary, net, stockfish, paths):
    """Keep frozen reports separate from scratch datasets. Never overwrite a run."""
    audit(rows)
    verify_traces(rows, binary, net)
    directory.mkdir(parents=True, exist_ok=False)
    sample = directory / SAMPLE.name
    sample.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
    manifest = {
        "screening": counts,
        "archive": {p.parent.name: digest(p) for p in paths},
        "sample_sha256": digest(sample),
        "binary_sha256": digest(binary),
        "network_sha256": digest(net),
        "stockfish_sha256": digest(stockfish),
        "reference_nodes": NODES,
        "seed": 64,
    }
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def stress_cases(rows):
    """Five largest positive gaps per stratum, kept separate from the uniform-budget metric."""
    for group in TARGETS:
        subset = [r for r in rows if r["group"] == group]
        for rank, row in enumerate(sorted(subset, key=lambda r: r["ref"] - r["quiet"])[:5]):
            yield row, (5_000_000 if rank == 0 else 1_000_000)


def deeper(engine, row, nodes):
    end = endpoint(row)
    score, move = reference(engine, end, nodes)
    if score is not None and len(row["line"]) % 2:
        score = -score
    return {"nodes": nodes, "score": score, "reply": move.uci()}


def check_references(rows, stockfish, jobs, *, verify):
    """During build, add high-budget checks. During verification, repeat all searches."""
    tasks = {r["game"]: n for r, n in stress_cases(rows)}
    selected = rows if verify else [r for r in rows if r["game"] in tasks]

    def worker(chunk):
        with chess.engine.SimpleEngine.popen_uci(str(stockfish.resolve()), timeout=300) as engine:
            if engine.id["name"] != "Stockfish 19":
                raise ValueError("Expected Stockfish 19")
            configure(engine)
            for row in chunk:
                if verify and label(engine, row) != row:
                    raise ValueError(f"Stockfish mismatch in {row['game']}")
                if row["game"] in tasks:
                    result = deeper(engine, row, tasks[row["game"]])
                    if verify and result != row["deep"]:
                        raise ValueError(f"Deep reference mismatch in {row['game']}")
                    if not verify:
                        row["deep"] = result

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(worker, [selected[i::jobs] for i in range(jobs)]))
