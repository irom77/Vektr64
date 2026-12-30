"""Score pre-offer decisions and persistent failures independently with SF19."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import chess

from screen import STATE, OUT, MODES, BUDGETS, a, inputs, search, tasks

STRESS = OUT/"stress.jsonl"
EXTRA = OUT/"extra-offers.jsonl"


def board_key(history):
    board = chess.Board()
    for move in history.split():
        board.push_uci(move)
    return tuple(board.fen().split()[:4])


def expand():
    """Freeze actual offers before inspecting engine choices. Use A's archived shuffled pool."""
    pool = json.loads((STATE.parent/"comp/offer").read_text())
    seen = {c["game"] for c in a.comp.load()+a.load_cases(a.PILOT)}
    positions = set()
    for _, _, history in tasks(a.comp.load()):
        positions.add(board_key(history))
    rows = []
    for item in pool:
        if item["game"] in seen or item["delta"] not in (2, 3):
            continue
        key = board_key(item["history"])
        if key in positions:
            continue
        positions.add(key)
        seen.add(item["game"])
        rows.append(item)
        if len(rows) == 48:
            break
    assert len(rows) == 48
    stress = []
    for file in sorted((STATE.parent/"comp").glob("offer-*.verified")):
        item = json.loads(file.read_text())
        if not item.get("synthetic") or item["before"]-item["forced"]<=150:
            continue
        key = board_key(item["history"])
        if item["game"] in seen or key in positions:
            continue
        seen.add(item["game"])
        positions.add(key)
        stress.append(item)
    STRESS.write_text("".join(json.dumps(x)+"\n" for x in stress))
    EXTRA.write_text("".join(json.dumps(x)+"\n" for x in rows))


def examples():
    for c in a.comp.load():
        if "before" in c:
            *prefix, offer, _ = c["history"].split()
            yield c["game"], c["group"], " ".join(prefix), offer, "decision", BUDGETS
        elif c["group"] == "persistent":
            yield c["game"], c["group"], c["history"], None, "position", BUDGETS
    for x in map(json.loads, EXTRA.read_text().splitlines()):
        yield x["game"], "extra", x["history"], x["line"][0], "extra", (250000, 1000000)


    for x in map(json.loads, STRESS.read_text().splitlines()):
        yield x["game"], "stress", x["history"], x["line"][0], "extra", (250000, 1000000)


def score(jobs):
    hashes = inputs()
    cache = a.STATE / ("sf-v1-" + a.digest(a.SF))
    cache.mkdir(exist_ok=True, parents=True)
    directory = STATE/a.fingerprint(hashes)
    todo = list(examples())

    def worker(i):
        out = []
        with a.start(a.SF) as engine:
            sf = a.Queries(engine, cache)
            for game, group, history, offer, branch, budgets in todo[i::jobs]:
                board = chess.Board()
                for move in history.split():
                    board.push_uci(move)
                moves = {}
                for n in budgets:
                    pair = {}
                    for mode in MODES:
                        file = directory/f"{game}-{branch}-{n}-{mode}.json"
                        if branch == "extra":
                            file = directory/f"{game}-{a.fingerprint(history)}-{n}-{mode}.json"
                            if not file.exists():
                                file.write_text(json.dumps(search(history, mode, n)))
                        pair[mode] = json.loads(file.read_text())
                    moves[n] = pair
                ref = sf(board)
                best = ref["pv"][0]
                chosen = [p["pv"][0] for pair in moves.values() for p in pair.values()]
                forced = {m: sf(board, 2*a.M, m) for m in dict.fromkeys([best, *chosen, offer]) if m}
                out.append(dict(game=game, group=group, offer=offer, best=best,
                                reference=ref, forced=forced, moves=moves))
                print(game, group, flush=True)
        return out

    with ThreadPoolExecutor(jobs) as pool:
        rows = [r for chunk in pool.map(worker, range(jobs)) for r in chunk]
    hashes[str(STRESS)] = a.digest(STRESS)
    hashes[str(EXTRA)] = a.digest(EXTRA)
    (OUT/"decisions.json").write_text(json.dumps(dict(inputs=hashes, rows=sorted(rows,key=lambda r:r["game"])),indent=1)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--expand", action="store_true")
    args = parser.parse_args()
    if args.expand:
        expand()
    else:
        score(args.jobs)
