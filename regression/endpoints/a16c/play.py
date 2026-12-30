"""Offline C.6 fixed-node regression and paired games. No gate or deployment."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess

import chess.engine
import chess.pgn

from vektr_ops import regression

ENGINE = Path("engine/target/release/vektr").resolve()
ROOT = Path("state/a16b")
BASE = ROOT / "inputs/net.vknn"
WORK = Path("state/a16c/games")
PERSISTENT = {"0eWhFDmd", "78hy7M9P", "EKhq7AAT", "IlN7RdAL", "MjDoR8E4", "WuJmED1e"}
BOOK = Path("tools/8moves_v3.pgn").resolve()
FAST = Path("tools/fastchess").resolve()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pilot(task):
    name, path, nodes = task
    cases = regression.load_cases()
    if nodes == 5000000:
        cases = [c for c in cases if c["game"] in PERSISTENT]
        assert len(cases) == 6
    with chess.engine.SimpleEngine.popen_uci(str(ENGINE), timeout=120) as engine, \
            chess.engine.SimpleEngine.popen_uci("tools/stockfish-linux-x86-64-universal") as referee:
        regression.configure(engine)
        regression.configure(referee)
        engine.configure({"EvalFile": str(path.resolve())})
        results = {}
        for case in cases:
            reply = engine.play(regression.replay(case), chess.engine.Limit(nodes=nodes), game=object())
            results[case["game"]] = regression.judge(case, reply.move.uci(), referee)
    return f"{name}-{nodes}", dict(net=digest(path), dataset=regression.fingerprint(cases),
                                  solved=sum(r["solved"] for r in results.values()), results=results)


def summarize(pgn, name, pairs):
    scores = {}
    with pgn.open() as file:
        while (game := chess.pgn.read_game(file)) is not None:
            h = game.headers
            if game.errors or {h["White"], h["Black"]} != {"champion", name}:
                raise ValueError("invalid game")
            if any(word in h.get("Termination", "").lower() for word in ("time", "illegal", "crash")):
                raise ValueError("technical loss")
            score = {"1-0": 1, "1/2-1/2": .5, "0-1": 0}[h["Result"]]
            moves = list(game.mainline_moves())
            opening = tuple(m.uci() for m in moves[:16])
            scores.setdefault(opening, []).append((h["White"], score if h["White"] == name else 1-score))
    if len(scores) != pairs or any(len(rows) != 2 or rows[0][0] == rows[1][0] for rows in scores.values()):
        raise ValueError("unpaired openings")
    means = [statistics.mean(v for _, v in rows) for rows in scores.values()]
    avg = statistics.mean(means)
    margin = 1.96 * statistics.stdev(means) / math.sqrt(len(means))
    def elo(p):
        return 400 * math.log10(p / (1-p)) if 0 < p < 1 else None
    counts = Counter(v for rows in scores.values() for _, v in rows)
    return dict(wdl=[counts[k] for k in (1, .5, 0)], pairs=pairs, score=avg,
                elo=elo(avg), ci95=[elo(avg-margin), elo(avg+margin)], pgn=digest(pgn))


def match(name, path, pairs):
    dest = WORK / name
    spec = dict(net=digest(path), champion=digest(BASE), engine=digest(ENGINE), pairs=pairs,
                book=digest(BOOK), fastchess=digest(FAST), script=digest(Path(__file__)))
    receipt = dest / "complete.json"
    if receipt.exists() and json.loads(receipt.read_text()) == spec:
        return summarize(dest / "games.pgn", name, pairs)
    dest.mkdir(parents=True, exist_ok=False)
    args = [str(FAST)]
    for label, net in [(name, path), ("champion", BASE)]:
        args += ["-engine", f"cmd={ENGINE}", f"name={label}", f"option.EvalFile={net.resolve()}"]
    args += ["-each", "proto=uci", "tc=inf", "nodes=20000", "option.Threads=1", "option.Hash=16",
             "-openings", f"file={BOOK}", "format=pgn", "order=random", "-srand", "1626",
             "-rounds", str(pairs), "-games", "2", "-repeat", "-concurrency", "8",
             "-draw", "movenumber=40", "movecount=8", "score=10", "-resign", "movecount=3",
             "score=600", "-pgnout", "file=games.pgn"]
    with (dest / "log").open("w") as log:
        subprocess.run(args, cwd=dest, stdout=log, stderr=subprocess.STDOUT, check=True)
    result = summarize(dest / "games.pgn", name, pairs)
    receipt.write_text(json.dumps(spec))
    return result


def run(batch):
    nets = {"champion": BASE, **{name: batch / name / "net.vknn"
                                for name in ("Q1-targeted", "Q3-targeted", "Q1-control", "Q3-control")}}
    for path in nets.values():
        subprocess.run([ENGINE, "endpoints", path], input=b"", check=True)
    tasks = [(n, p, nodes) for n, p in nets.items() for nodes in (250000, 5000000)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = dict(pool.map(pilot, tasks))
    WORK.mkdir(exist_ok=True, parents=True)
    (WORK / "pilot.json").write_text(json.dumps(results, indent=2))
    games = {n: match(n, p, 200) for n, p in nets.items() if n.endswith("targeted")}
    return dict(engine=digest(ENGINE), book=digest(BOOK), fastchess=digest(FAST), pilot=results, games=games)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    print(json.dumps(run(parser.parse_args().batch), indent=2))
