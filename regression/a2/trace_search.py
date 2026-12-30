"""A2.3 offline search trace replay. Run from repository root."""
import argparse
import json
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from investigate import HERE, NET, branches, comp, digest, selected

STATE = Path("state/a23")
OFF = Path("engine/target/release/examples/search_trace")
ON = STATE / "build/release/examples/search_trace"
LINES = Path("regression/a2/lines.jsonl")


def targets():
    cases = {c["game"]: c for c in selected()}
    for line in LINES.read_text().splitlines():
        game = json.loads(line)
        name = game["game"]
        boards = branches(cases[name], game["refs"])
        for branch, searches in game["comparisons"].items():
            board = boards[branch]
            offset = board.ply() - boards["decision"].ply()
            for budget, record in searches.items():
                paths = {}
                for key in record["probes"]:
                    test = game["probes"][key]
                    if test["side"] != "opponent":
                        continue
                    if test["status"] == "preferred" or name == "ngTq7rqG":
                        paths[tuple(key.split()[offset:-1])] = test["status"]
                if name == "13qKMwHi" and branch == "accepted" and budget == "5000000":
                    paths[("c2g6", "g8h8", "g6c6")] = "endpoint"
                # Follow the same defense when the PV changes or the offer disappears.
                if branch == "decision" and name == "iapMXt4j" and budget == "1000000":
                    paths[("c6e5", "f4e5", "e8e5", "g5f3")] = "comparison"
                if branch == "decision" and name == "ngTq7rqG" and budget == "5000000":
                    paths[("g4h3", "g2h3", "f6d5", "d3f5")] = "comparison"
                for path, status in paths.items():
                    yield name, branch, int(budget), board, path, status, record["champion"]


def run(binary, history, nodes, *args):
    return subprocess.run([str(binary), str(NET), str(nodes), *map(str, args)], input=history+"\n",
                          capture_output=True, text=True, check=True, timeout=180).stdout


def replay_target(target):
    game, branch, budget, board, path, status, expected = target
    history = " ".join(m.uci() for m in board.move_stack)
    first = 1 if game in ("iapMXt4j", "13qKMwHi", "ngTq7rqG") else max(1, expected["depth"]-1)
    last = expected["depth"]+1
    label = f"{game}-{branch}-{budget}-{'-'.join(path)}"
    plain = run(OFF, history, budget)
    log = run(ON, history, budget, first, last, *path)
    if plain.splitlines() != [s for s in log.splitlines() if s.startswith(("iteration ", "total "))]:
        raise ValueError(f"Trace parity failed for {label}")
    _, depth, nodes, score, *pv = plain.splitlines()[-2].split()
    sign = -1 if branch == "offered" else 1
    if (int(depth), int(nodes), sign*int(score), pv) != tuple(expected[k] for k in ("depth", "nodes", "score", "pv")):
        raise ValueError(f"Frozen replay failed for {label}: {plain.splitlines()[-2]}")
    (STATE / (label+".log")).write_text(log)
    print(label, flush=True)
    return label


def capture(jobs):
    STATE.mkdir(exist_ok=True, parents=True)
    if digest(NET) != json.loads(comp.DATA.with_name("champion.json").read_text())["network_sha256"]:
        raise ValueError("Expected the champion VKNN")
    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(replay_target, targets()))


def bound(score, alpha, beta):
    return "upper" if score <= alpha else "lower" if score >= beta else "exact"


def parse(log, path):
    """Stack discipline matters for aspiration retries, singular verification and qsearch."""
    stack, visits, counts, iterations = [], [], [], []
    origin = None
    for line in log.splitlines():
        tag, *args = line.split()
        if tag == "origin":
            origin = dict(hash=args[0], route=args[1:])
        elif tag == "enter":
            iteration, ply, mode, depth, alpha, beta, start, static, check, excluded = args
            ply = int(ply)
            node = dict(iteration=int(iteration), ply=ply, mode=mode, depth=int(depth),
                        alpha=int(alpha), beta=int(beta), start=int(start), static=int(static),
                        check=check == "true", excluded=excluded, order=[], moves={})
            if origin is not None:
                node.update(origin)
                origin = None
            if stack:
                node["parent"] = stack[-1]["id"]
                if stack[-1]["ply"] == ply and mode == "q":
                    stack[-1]["qsearch"] = True
            node["id"] = len(visits)
            visits.append(node)
            stack.append(node)
        elif tag == "leave":
            node = stack.pop()
            node.update(nodes=int(args[0])-node["start"], bound=args[2])
            if args[2] != "aborted":
                node["score"] = int(args[1])
        elif tag == "counts":
            counts.append(dict(iteration=int(args[0]), nodes=int(args[1]), qnodes=int(args[2]),
                               max_ply=int(args[3]), aborted=args[4] == "true"))
        elif tag == "iteration":
            iterations.append(dict(depth=int(args[0]), nodes=int(args[1]), score=int(args[2]), pv=args[3:]))
        elif tag == "total":
            if stack or counts[-1]["nodes"] != int(args[0]):
                raise ValueError("Incomplete trace")
        else:
            node = stack[-1]
            if tag == "stored":
                node["end"] = int(args[0])
                node["stored"] = dict(depth=int(args[1]), bound=args[2], score=int(args[3]), move=args[4])
                node["written_move"] = args[5]
            elif tag == "rejected":
                node["rejected"] = True
            elif tag == "pick":
                rank, mv, start, alpha = args
                node["order"].append(mv)
                node["moves"][mv] = dict(rank=int(rank), start=int(start), alpha=int(alpha))
            elif tag == "ordering":
                node["ordering"] = [(mv, int(score)) for mv, score in (entry.split(":") for entry in args)]
            elif tag == "tt":
                node["tt"] = dict(depth=int(args[0]), bound=args[1], score=int(args[2]), move=args[3])
            elif tag in ("generated", "iir", "check_extension"):
                node[tag] = int(args[0])
            elif tag == "singular":
                node[tag] = list(map(int, args))
            elif tag == "stop":
                node["stop"] = args[0]
            elif tag in ("see", "omitted"):
                if node["ply"] < len(path) and args[0] == path[node["ply"]]:
                    node[tag] = True
            else:
                move = node["moves"][node["order"][-1]]
                if tag == "request":
                    move.update(request=int(args[0]), extension=int(args[1]))
                elif tag == "skip":
                    move["skip"] = args[0]
                elif tag in ("research", "restore"):
                    move[tag] = True
                elif tag in ("lmr", "scout", "result"):
                    if tag == "lmr":
                        move["reduction"] = int(args.pop(0))
                    score, end, aborted = args
                    move[tag] = dict(nodes=int(end)-move["start"])
                    if aborted == "true":
                        move[tag]["bound"] = "aborted"
                    else:
                        beta = node["beta"] if tag == "result" and (
                            "research" in move or ("scout" not in move and ("lmr" not in move or "restore" in move))
                        ) else move["alpha"]+1
                        move[tag].update(score=int(score), bound=bound(int(score), move["alpha"], beta))
                else:
                    raise ValueError(tag)
    if stack or not iterations or not log.splitlines()[-1].startswith("total "):
        raise ValueError("Truncated trace")
    for node in visits:
        moves = node.pop("moves")
        if "stored" in node:
            node["searched"] = moves
        if node["ply"] < len(path):
            mv = path[node["ply"]]
            node["target"] = mv
            if mv in moves:
                node["move"] = moves[mv]
            node["outcome"] = classify(node)
    return iterations, counts, visits


def classify(node):
    move = node.get("move")
    if move:
        if "skip" in move:
            return move["skip"]
        if move["result"]["bound"] == "aborted":
            return "aborted"
        if "lmr" in move and not move.get("restore"):
            return "reduced_only"
        return "q_searched" if node["mode"] == "q" else "full_depth"
    if node.get("omitted"):
        return "outside_qsearch"
    if node.get("see"):
        return "see"
    if node.get("qsearch") and "generated" not in node:
        return node.get("stop", "qsearch")
    if node["bound"] == "aborted":
        return "aborted"
    return node.get("stop", "outside_qsearch" if node["mode"] == "q" else "unvisited")


def report(target, probes):
    game, branch, budget, board, path, status, expected = target
    label = f"{game}-{branch}-{budget}-{'-'.join(path)}"
    logfile = STATE / (label+".log")
    iterations, counts, visits = parse(logfile.read_text(), path)
    # Keep the exact root attempt, excluding speculative aspiration and singular alternatives.
    final = []
    for v in visits:
        if "parent" in v:
            parent = visits[v["parent"]]
            v["main"] = parent["main"] and v["excluded"] == "-"
        else:
            v["main"] = v["bound"] == "exact"
        if v["main"] and v["iteration"] == expected["depth"]:
            final.append(v)
    targets_seen = [v for v in final if v["ply"] == len(path)-1 and v.get("outcome") != "qsearch"]
    replies = [v for v in final if v["ply"] == len(path)]
    qsample = []
    positions = [board.copy()]
    for mv in path:
        pos = positions[-1].copy()
        pos.push_uci(mv)
        positions.append(pos)
    for v in visits:
        if v["mode"] == "q":
            fen = positions[v["ply"]].fen()
            raw, full = probes[fen]
            if raw != v["static"]:
                raise ValueError(f"Static mismatch in {label}")
            v["fresh"] = full
            qsample.append(v)
    # Retain representative qsearch windows, including cutoffs, even for shallow iterations.
    examples = {}
    for v in qsample:
        if v["bound"] != "aborted" and not counts[v["iteration"]-1]["aborted"]:
            examples[(v["ply"], v.get("stop"))] = v
    timeline = []
    for v in visits:
        if v["main"] and v["ply"] == len(path)-1 and v.get("outcome") != "qsearch":
            timeline.append({k: v[k] for k in ("iteration", "depth", "outcome", "move", "tt", "bound") if k in v})
    return dict(game=game, branch=branch, budget=budget, path=path, status=status,
                timeline=timeline,
                log_sha256=digest(logfile), iterations=iterations, counts=counts,
                outcome=targets_seen[-1]["outcome"] if targets_seen else "never_reached",
                root=final[0], visits=targets_seen, replies=replies,
                qvisits=len(qsample), qexamples=list(examples.values()))


def summarize():
    runs = list(targets())
    boards = {}
    for _, _, _, board, path, _, _ in runs:
        b = board.copy()
        boards[b.fen()] = b.copy()
        for mv in path:
            b.push_uci(mv)
            boards[b.fen()] = b.copy()
    probes = dict(zip(boards, comp.probe(Path("engine/target/release/vektr"), NET, boards.values()), strict=True))
    data = [report(t, probes) for t in runs]
    doc = dict(inputs={str(p): digest(p) for p in [ON, OFF, NET, LINES, Path("engine/target/release/vektr")]},
               outcomes=Counter(r["outcome"] for r in data), traces=data)
    (HERE/"traces.json").write_text(json.dumps(doc, indent=1)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    capture(parser.parse_args().jobs)
    summarize()
