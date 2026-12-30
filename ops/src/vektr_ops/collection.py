"""A1 intermediate training collection, separate from the frozen evaluation pilots."""

import json
import random
import sqlite3
import time
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from queue import Queue

import chess.engine

from vektr_ops import endpoints as ep

TARGETS = dict(suspicious=3000, sound=1500, checking=2500, defense=1000, material=1000, ordinary=1000)
PILOT_MANIFEST = ep.DIRECTORY / "manifest.json"


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    temp.replace(path)


def inventory(archive):
    reserved = json.loads(PILOT_MANIFEST.read_text())["archive"]
    seen = set(reserved.values())
    files = {}
    for path in sorted(archive.glob("*/games.pgn")):
        sha = ep.digest(path)
        name = path.parent.name
        reason = ("pilot" if name in reserved or sha in reserved.values()
                  else "duplicate" if sha in seen else "available")
        files[name] = dict(sha256=sha, games=path.read_bytes().count(b"[Event "), status=reason)
        seen.add(sha)
    if not files:
        raise ValueError("No match batches found")
    return files


def screen(job):
    path, binary, net, cache, shuffle_plies = job
    if not cache.exists():
        write(cache, ep.candidates((path, binary, net), require_deficit=True, shuffle_plies=shuffle_plies))
    counts, rows = json.loads(cache.read_text())
    return counts, Counter(r["group"] for r in rows)


def extract(archive, binary, net, work, jobs, *, shuffle_plies=False):
    files = inventory(archive)
    config = dict(version=2 if shuffle_plies else 1, binary=ep.digest(binary), network=ep.digest(net), archive=files,
                  exclusions=[ep.digest(p) for p in (ep.PILOT, ep.DATA, ep.SAMPLE)])
    work.mkdir(exist_ok=True, parents=True)
    config_path = work / "inventory.json"
    if config_path.exists() and json.loads(config_path.read_text()) != config:
        raise ValueError("Inputs changed. Use a new work directory.")
    write(config_path, config)
    tasks = [(archive / name / "games.pgn", binary, net, work / (meta["sha256"] + ".json"), shuffle_plies)
             for name, meta in files.items() if meta["status"] == "available"]
    totals, candidates = Counter(), Counter()
    start = time.monotonic()
    with ProcessPoolExecutor(jobs) as pool:
        for index, (stats, counts) in enumerate(pool.map(screen, tasks), 1):
            totals.update(stats)
            candidates.update(counts)
            if index % 10 == 0 or index == len(tasks):
                print(f"Screened {index}/{len(tasks)} in {time.monotonic()-start:.1f}s "
                      f"{totals} {candidates}", flush=True)
    return config, totals, candidates


def exclusions():
    games, boards = set(), ep.excluded()
    for line in ep.SAMPLE.read_text().splitlines():
        row = json.loads(line)
        games.add(row["game"])
        boards.update(ep.keys(row))
    return games, boards


def checks(row):
    # Game IDs are SHA-256 prefixes. Use disjoint, reproducible audit buckets.
    bucket = int(row["game"], 16) % 1000
    gap = abs(row["quiet"] - row["ref"])
    if gap > 600 or bucket == 0:
        return 5_000_000
    if gap > 300 or abs(row["screen"] - row["ref"]) > 100 or bucket < 10:
        return 1_000_000
    return 0


def target(row):
    score = row["ref"]
    nodes = checks(row)
    if nodes:
        deep = row["verification"]
        if deep["nodes"] != nodes or deep["score"] is None or abs(deep["score"] - score) > 100:
            return None
        board = chess.Board(row["end"])
        move = board.parse_uci(deep["reply"])
        if row["group"] == "defense":
            if board.is_capture(move) or board.gives_check(move) or move.promotion:
                return None
        score = deep["score"]
    return (-1) ** len(row["line"]) * score


def evaluate(engine, candidate):
    row = ep.label(engine, candidate)
    if row is None:
        return "standard_reject"
    nodes = checks(row)
    if nodes:
        row["verification"] = ep.deeper(engine, row, nodes)
    row["target_stm"] = target(row)
    return row if row["target_stm"] is not None else "verification_reject"


def options(work, config, group):
    candidates = []
    for meta in config["archive"].values():
        if meta["status"] == "available":
            _, rows = json.loads((work / (meta["sha256"] + ".json")).read_text())
            candidates.extend(r for r in rows if r["group"] == group)
    random.Random(64).shuffle(candidates)
    return candidates


@contextmanager
def labeler(work, stockfish, jobs):
    """Share the resumable Stockfish label cache across collection formats."""
    engines = Queue()
    sha = ep.digest(stockfish)

    def worker(candidate, key):
        # Persist each completed search immediately. A 5M search near the head
        # of the queue must not block checkpoints for the cheaper searches.
        with closing(sqlite3.connect(database, timeout=60)) as db:
            cached = db.execute("SELECT result FROM labels WHERE candidate=?", (key,)).fetchone()
            if cached:
                return json.loads(cached[0])
            engine = engines.get()
            try:
                result = evaluate(engine, candidate)
            finally:
                engines.put(engine)
            db.execute("INSERT OR IGNORE INTO labels VALUES (?, ?)", (key, json.dumps(result)))
            db.commit()
            return result

    with ExitStack() as stack:
        database = work / f"labels-{sha}.db"
        db = stack.enter_context(closing(sqlite3.connect(database)))
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS labels (candidate TEXT PRIMARY KEY, result TEXT)")
        for _ in range(jobs):
            engine = stack.enter_context(chess.engine.SimpleEngine.popen_uci(str(stockfish.resolve()), timeout=300))
            if engine.id["name"] != "Stockfish 19":
                raise ValueError("Expected Stockfish 19")
            ep.configure(engine)
            engines.put(engine)
        pool = stack.enter_context(ThreadPoolExecutor(jobs))

        def submit(candidate):
            return pool.submit(worker, candidate, json.dumps(candidate, sort_keys=True))

        yield submit, sha


def select(work, config, stockfish, jobs):
    """Bound in-flight work and commit results in seeded order, even after restart."""
    games, boards = exclusions()
    chosen, stats = [], {}
    start = time.monotonic()
    with labeler(work, stockfish, jobs) as (submit, sha):
        for group, quota in TARGETS.items():
            candidates = iter(options(work, config, group))
            stats[group] = counts = Counter()
            pending = deque()
            while counts["accepted"] < quota:
                while len(pending) < min(jobs * 32, quota - counts["accepted"]):
                    candidate = next(candidates, None)
                    if candidate is None:
                        break
                    if candidate["game"] in games or ep.keys(candidate) & boards:
                        continue
                    pending.append((candidate, submit(candidate)))
                if not pending:
                    raise ValueError(f"Insufficient {group} candidates, accepted {counts['accepted']}/{quota}")
                candidate, future = pending.popleft()
                result = future.result()
                if candidate["game"] in games or ep.keys(candidate) & boards:
                    continue
                counts["attempts"] += 1
                if isinstance(result, str):
                    counts[result] += 1
                    continue
                games.add(result["game"])
                boards.update(ep.keys(result))
                chosen.append(result)
                counts["accepted"] += 1
                if len(chosen) % 100 == 0:
                    elapsed = time.monotonic() - start
                    print(f"{len(chosen)} accepted in {elapsed:.1f}s. {group} {counts}", flush=True)
    return chosen, stats, sha


DIRECTORY = ep.DIRECTORY / "intermediate"
SAMPLE = "positions-v1.jsonl"


def audit(rows, manifest):
    if Counter(r["group"] for r in rows) != TARGETS:
        raise ValueError("Incorrect intermediate quotas")
    games, boards = exclusions()
    ep.audit_rows(rows, boards, games)
    audit_labels(rows, manifest)


def audit_labels(rows, manifest):
    pilot = json.loads(PILOT_MANIFEST.read_text())
    if (manifest["network"] != pilot["network_sha256"]
            or manifest["stockfish"] != pilot["stockfish_sha256"]
            or manifest["exclusions"] != [ep.digest(p) for p in (ep.PILOT, ep.DATA, ep.SAMPLE)]):
        raise ValueError("Reference inputs changed")
    for row in rows:
        source = row["source"]
        meta = manifest["archive"][source]
        if (source in pilot["archive"] or meta["sha256"] in pilot["archive"].values()
                or meta["status"] != "available"):
            raise ValueError("Reserved source batch")
        if (not 22 <= len(row["history"].split()) <= 90 or abs(row["quiet"]) > 800
                or chess.Board(row["fen"]).occupied.bit_count() < 10):
            raise ValueError("Ineligible entry")
        if (not isinstance(row["screen"], int) or not isinstance(row["ref"], int)
                or bool(checks(row)) != ("verification" in row)
                or row["target_stm"] is None or target(row) != row["target_stm"]):
            raise ValueError(f"Invalid training label in {row['game']}")


def build(directory, archive, binary, net, stockfish, jobs):
    if (directory / "manifest.json").exists() or (
            (directory / SAMPLE).exists() and not (directory / "cache" / "inventory.json").exists()):
        raise ValueError("Completed dataset already exists")
    pilot = json.loads(PILOT_MANIFEST.read_text())
    if ep.digest(net) != pilot["network_sha256"] or ep.digest(stockfish) != pilot["stockfish_sha256"]:
        raise ValueError("Expected the pilot champion network and Stockfish binary")
    work = directory / "cache"
    config, totals, counts = extract(archive, binary, net, work, jobs)
    rows, stats, sha = select(work, config, stockfish, jobs)
    manifest = dict(config, screening=totals, candidates=counts, selection=stats,
                    stockfish=sha, seed=64, reference_nodes=ep.NODES, screen_nodes=25000)
    audit(rows, manifest)
    ep.verify_traces(rows, binary, net)
    sample = directory / SAMPLE
    temp = sample.with_suffix(".tmp")
    temp.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
    temp.replace(sample)
    manifest["sample_sha256"] = ep.digest(sample)
    write(directory / "manifest.json", manifest)
    return rows


def load(directory):
    manifest = json.loads((directory / "manifest.json").read_text())
    path = directory / SAMPLE
    if ep.digest(path) != manifest["sample_sha256"]:
        raise ValueError("Sample checksum mismatch")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    audit(rows, manifest)
    return rows
