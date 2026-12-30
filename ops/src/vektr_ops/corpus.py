"""A1.4. Frozen game splits and balanced quiescence endpoint sampling."""

import hashlib
import json
import random
import time
from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor

import chess.pgn

from vektr_ops import collection as base
from vektr_ops import endpoints as ep

DIRECTORY = ep.DIRECTORY / "corpus"
INTERMEDIATE = base.DIRECTORY / base.SAMPLE
SIZES = {"validation": 5000, "test": 5000, "train": 100000}
# Choose the most constrained categories before consuming games for controls.
ORDER = ("sound", "suspicious", "material", "checking", "ordinary", "defense")


def split(game):
    # Use different bits from the low-order Stockfish audit bucket.
    bucket = int(game[:8], 16) % 100
    return "validation" if bucket < 6 else "test" if bucket < 12 else "train"


def cell(row):
    ply = len(row["history"].split())
    return split(row["game"]), row["end"].split()[1], 0 if ply < 40 else 1 if ply < 60 else 2


def quotas(group):
    result = {}
    for name, size in SIZES.items():
        half = size * base.TARGETS[group] // 20000
        early, late = half // 5, half * 7 // 20
        for side in "wb":
            for phase, count in enumerate((early, half - early - late, late)):
                result[name, side, phase] = count
    return result


def features(fen):
    # NNUE sees piece placement and side, independent of rights, clocks and EP.
    return " ".join(fen.split()[:2])


def keys(row):
    return {features(row["fen"]), features(row["end"])}


def exclusions():
    games, boards = base.exclusions()
    boards = {features(b) for b in boards}
    with INTERMEDIATE.open() as file:
        for line in file:
            row = json.loads(line)
            games.add(row["game"])
            boards.update(keys(row))
    return games, boards


def match_key(row):
    # Both scores and material use the player entering qsearch.
    return cell(row), row["material"], (row["ref"] > 100) - (row["ref"] < -100)


def select_group(candidates, group, games, boards, submit, matches):
    """Round-robin across cells. Commit in stable order even on cache hits."""
    left = quotas(group)
    queues = defaultdict(deque)
    for row in candidates:
        if row["game"] not in games and not keys(row) & boards:
            queues[cell(row)].append(row)
    pending, busy = deque(), Counter()
    stats = Counter()
    start = time.monotonic()
    while left:
        while len(pending) < 512:
            added = False
            for key, need in left.items():
                if busy[key] >= need:
                    continue
                queue = queues[key]
                while queue:
                    row = queue.popleft()
                    if row["game"] in games or keys(row) & boards:
                        continue
                    pending.append((key, row, submit(row)))
                    busy[key] += 1
                    added = True
                    break
                if not queue and not busy[key]:
                    raise ValueError(f"Short {need} {group} examples in {key}")
            if not added:
                break
        key, row, future = pending.popleft()
        busy[key] -= 1
        result = future.result()
        if row["game"] in games or keys(row) & boards:
            continue
        stats["attempts"] += 1
        if isinstance(result, str):
            stats[result] += 1
            continue
        if group == "suspicious":
            matches[match_key(result)].append(row["game"])
        elif group == "material":
            available = matches[match_key(result)]
            if not available:
                stats["unmatched"] += 1
                continue
            result["matched_game"] = available.pop()
        games.add(row["game"])
        boards.update(keys(row))
        left[key] -= 1
        if left[key] == 0:
            del left[key]
        stats["accepted"] += 1
        if stats["accepted"] % 250 == 0 or not left:
            print(f"{group} {stats} in {time.monotonic()-start:.1f}s", flush=True)
        yield result, stats


def select(work, config, stockfish, jobs, reserved):
    games, boards = exclusions()
    games.update(reserved)
    chosen = {name: [] for name in SIZES}
    stats = {}
    matches = defaultdict(list)
    with base.labeler(work, stockfish, jobs) as (submit, sha):
        for group in ORDER:
            candidates = base.options(work, config, group)
            print(f"{group}: {len(candidates)} candidates", flush=True)
            for row, counts in select_group(candidates, group, games, boards, submit, matches):
                chosen[split(row["game"])].append(row)
                stats[group] = counts
            del candidates
    for rows in chosen.values():
        random.Random(64).shuffle(rows)
    return chosen, stats, sha


def histories(path):
    with path.open() as file:
        while (game := chess.pgn.read_game(file)) is not None:
            moves = " ".join(move.uci() for move in game.mainline_moves())
            yield hashlib.sha256(moves.encode()).hexdigest()[:20], game.headers["Round"], moves


def reserved_games(archive, config):
    pilot = json.loads(base.PILOT_MANIFEST.read_text())["archive"]
    games = set()
    for name, digest in pilot.items():
        if config["archive"].get(name, {}).get("sha256") != digest:
            raise ValueError(f"Missing or changed reserved batch {name}")
        games.update(game for game, _, _ in histories(archive / name / "games.pgn"))
    return games


def check_batch(job):
    path, rows = job
    sources = {(game, rnd): moves for game, rnd, moves in histories(path)}
    for game, rnd, history in rows:
        if not sources.get((game, rnd), "").startswith(history + " "):
            raise ValueError(f"Source mismatch in {game}")


def check_sources(chosen, archive, jobs):
    batches = defaultdict(list)
    for rows in chosen.values():
        for row in rows:
            batches[row["source"]].append((row["game"], row["round"], row["history"]))
    with ProcessPoolExecutor(jobs) as pool:
        list(pool.map(check_batch, ((archive / name / "games.pgn", batch)
                                    for name, batch in batches.items())))


def audit_balance(chosen):
    games, boards = exclusions()
    for name, rows in chosen.items():
        counts = Counter()
        matches = {row["game"]: match_key(row) for row in rows if row["group"] == "suspicious"}
        for row in rows:
            if split(row["game"]) != name:
                raise ValueError("Incorrect game split")
            if row["game"] in games or keys(row) & boards:
                raise ValueError(f"Repeated game or NNUE input in {row['game']}")
            games.add(row["game"])
            boards.update(keys(row))
            counts[row["group"], cell(row)] += 1
            if row["group"] == "material":
                if matches.pop(row["matched_game"], None) != match_key(row):
                    raise ValueError(f"Unmatched control in {row['game']}")
        expected = {(group, key): count for group in ORDER
                    for key, count in quotas(group).items() if key[0] == name}
        if counts != expected:
            raise ValueError(f"Incorrect category, color or phase quotas in {name}")
    if set(chosen) != set(SIZES):
        raise ValueError("Missing split")


def audit(chosen, manifest, binary=None, net=None):
    if (manifest["version"] != 2 or manifest["seed"] != 64
            or manifest["intermediate"] != ep.digest(INTERMEDIATE)
            or manifest["reference_nodes"] != ep.NODES or manifest["screen_nodes"] != 25000):
        raise ValueError("Unexpected corpus configuration")
    audit_balance(chosen)
    for rows in chosen.values():
        for i in range(0, len(rows), 2000):
            chunk = rows[i:i+2000]
            ep.audit_rows(chunk, set(), set())
            base.audit_labels(chunk, manifest)
            if binary:
                ep.verify_traces(chunk, binary, net)


def build(directory, archive, binary, net, stockfish, jobs):
    if (directory / "manifest.json").exists() or (
            any(directory.glob("*.jsonl")) and not (directory / "cache/inventory.json").exists()):
        raise ValueError("Completed dataset already exists")
    pilot = json.loads(base.PILOT_MANIFEST.read_text())
    if ep.digest(net) != pilot["network_sha256"] or ep.digest(stockfish) != pilot["stockfish_sha256"]:
        raise ValueError("Expected the pilot champion network and Stockfish binary")
    work = directory / "cache"
    config, totals, counts = base.extract(archive, binary, net, work, jobs, shuffle_plies=True)
    reserved = reserved_games(archive, config)
    chosen, stats, sha = select(work, config, stockfish, jobs, reserved)
    manifest = dict(config, screening=totals, candidates=counts, selection=stats,
                    stockfish=sha, seed=64, reference_nodes=ep.NODES, screen_nodes=25000,
                    intermediate=ep.digest(INTERMEDIATE), splits={})
    print("Checking source histories", flush=True)
    check_sources(chosen, archive, jobs)
    print("Checking labels and replaying endpoint traces", flush=True)
    audit(chosen, manifest, binary, net)
    for name, rows in chosen.items():
        path = directory / f"{name}.jsonl"
        tmp = path.with_suffix(".tmp")
        with tmp.open("w") as output:
            for row in rows:
                output.write(json.dumps(row, separators=(",", ":")) + "\n")
        tmp.replace(path)
        manifest["splits"][name] = dict(rows=len(rows), sha256=ep.digest(path))
    base.write(directory / "manifest.json", manifest)
    return chosen


def load(directory, binary=None, net=None):
    manifest = json.loads((directory / "manifest.json").read_text())
    chosen = {}
    for name, count in SIZES.items():
        path = directory / f"{name}.jsonl"
        if manifest["splits"][name] != dict(rows=count, sha256=ep.digest(path)):
            raise ValueError(f"Checksum or count mismatch for {name}")
        with path.open() as file:
            chosen[name] = [json.loads(line) for line in file]
    audit(chosen, manifest, binary, net)
    return chosen
