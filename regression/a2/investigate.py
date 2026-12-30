"""Offline A2 replay and matched defensive line comparisons. Run from repo root."""
import argparse
import hashlib
import json
import struct
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, Queue

import chess
import chess.engine

from vektr_ops import compensation as comp
from vektr_ops.endpoints import trace
from vektr_ops.regression import PILOT, configure, fingerprint, load_cases, replay

HERE = Path(__file__).resolve().parent
STATE = Path("state/a2")
SF = Path("tools/stockfish-linux-x86-64-universal")
VK = Path("engine/target/release/vektr")
NET = Path("state/pilot/champ.vknn")
SAVED = comp.DATA.with_name("champion.json")
M = 1_000_000


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def start(binary):
    engine = chess.engine.SimpleEngine.popen_uci(str(binary.resolve()), timeout=240)
    configure(engine)
    if binary == VK:
        engine.configure({"EvalFile": str(NET.resolve())})
    elif binary == SF and engine.id["name"] != "Stockfish 19":
        raise ValueError("Expected Stockfish 19")
    return engine


def line(info, turn):
    score = info["score"].pov(turn)
    return dict(score=score.score(mate_score=100000), mate=score.mate(),
                depth=info["depth"], nodes=info["nodes"], pv=[m.uci() for m in info["pv"]])


class Queries:
    """Persist independent searches for resumption and reuse across common prefixes."""

    def __init__(self, engine, cache):
        self.engine = engine
        self.cache = cache

    def __call__(self, board, nodes=2*M, move=None):
        key = fingerprint([" ".join(m.uci() for m in board.move_stack), nodes, move])
        path = self.cache / key
        if path.exists():
            return json.loads(path.read_text())
        moves = [board.parse_uci(move)] if move else None
        last = exact = None
        with self.engine.analysis(board, chess.engine.Limit(nodes=nodes), game=object(),
                                  root_moves=moves) as stream:
            for info in stream:
                if "pv" in info and "score" in info:
                    last = info
                    if not (info.get("upperbound") or info.get("lowerbound")):
                        exact = info
        if exact is None:
            raise ValueError(f"No exact score for {board.fen()}")
        result = line(exact, board.turn)
        if last is not exact:
            result["partial"] = dict(line(last, board.turn),
                                     bound="upper" if last.get("upperbound") else "lower")
        if move and result["pv"][0] != move:
            raise ValueError("Reference ignored forced move")
        path.with_suffix(".tmp").write_text(json.dumps(result))
        path.with_suffix(".tmp").replace(path)
        return result


def roots(case):
    board = replay(case)
    if case["group"] == "persistent":
        return {"decision": board}
    before = board.copy()
    before.pop()
    root = before.copy()
    root.pop()
    return {"accepted": board, "offered": before, "decision": root}


def references(case, sf):
    boards = roots(case)
    refs = {key: sf(board) for key, board in boards.items()}
    if "offered" in boards:
        offer = boards["offered"].peek().uci()
        refs["forced_offer"] = sf(boards["decision"], 2*M, offer)
        best = boards["offered"].copy()
        best.push_uci(refs["offered"]["pv"][0])
        refs["best_reply"] = sf(best)
    return refs


def selected():
    rows = json.loads(SAVED.read_text())["results"]
    cases = [c for c in comp.load() if c["group"] in ("persistent", "unsound")]
    return sorted(cases, key=lambda c: (
        rows[c["game"]]["raw"] - rows[c["game"]]["quiet"] if c["group"] == "unsound" else 0,
        c["game"] != "ngTq7rqG", c["group"] != "persistent"))


def branches(case, refs):
    boards = roots(case)
    if "offered" in boards:
        best = boards["offered"].copy()
        best.push_uci(refs["offered"]["pv"][0])
        boards["best_reply"] = best
    return boards


def champion(case, boards, row, vk):
    results = {}
    for name, board in boards.items():
        if name == "accepted" or case["group"] == "persistent":
            results[name] = row["searches"]
        elif name == "best_reply" and board.peek() == boards["accepted"].peek():
            continue
        else:
            results[name] = {str(n): row["decision"] if name == "decision" and n == 250000
                             else vk(board, n) for n in comp.BUDGETS}
    return results


def rating(a, b):
    if a["mate"] is not None or b["mate"] is not None:
        return "mate", None
    gap = a["score"] - b["score"]
    kind = "preferred" if gap > 50 else "reversed" if gap < -50 else "equivalent"
    return kind, gap


def compare(sf, board, suggested, alternative, *, confirm=False):
    def pair(nodes):
        a, b = (sf(board, nodes, move) for move in (suggested, alternative))
        status, gap = rating(a, b)
        return dict(reference=a, alternative=b, status=status, gap=gap)

    first = pair(2*M)
    checks = {"2M": first}
    a, b = first["reference"], first["alternative"]
    status, gap = first["status"], first["gap"]
    # Include borderline losses, reversals, mates and contradictory final bounds.
    if (confirm or gap is None or gap < 0 or 35 <= gap <= 65 or
            rating(a.get("partial", a), b.get("partial", b))[0] != status):
        second = checks["5M"] = pair(5*M)
        gap = second["gap"]
        if second["status"] != status or status == "reversed":
            status = "unresolved"
        elif status == "mate":
            if any((first[k]["mate"] is None) != (second[k]["mate"] is None) or
                   first[k]["score"] * second[k]["score"] < 0 for k in ("reference", "alternative")):
                status = "unresolved"
    move = board.parse_uci(suggested)
    return dict(ply=board.ply(), san=board.san(move), move=suggested, alternative=alternative,
                capture=board.is_capture(move), check=board.gives_check(move),
                evasion=board.is_check(), status=status, gap=gap, checks=checks)


def divergence(pv, ref):
    return next((i for i, (v, s) in enumerate(zip(pv, ref)) if v != s), None)


def examine(case, sf, vk, row):
    refs = references(case, sf)
    # Experiment A used the last UCI message, which can include a bound.
    primary = "accepted" if "accepted" in refs else "decision"
    for name, field in ((primary, "ref"), ("decision", "before"), ("forced_offer", "forced")):
        if field in case:
            result = refs[name]
            last = result.get("partial", result)
            if last["score"] != case[field]:
                raise ValueError(f"Stockfish mismatch for {case['game']} at {name}")
    boards = branches(case, refs)
    lines = champion(case, boards, row, vk)
    comparisons = {}
    probes = {}
    pov = replay(case).turn
    for name, board in boards.items():
        if name not in lines:
            continue
        branch = comparisons[name] = {}
        for budget, result in lines[name].items():
            pv = result["pv"]
            ref = refs[name]["pv"]
            idx = divergence(pv, ref)
            record = branch[budget] = dict(champion=result, divergence=idx, probes=[])
            path = board.copy()

            def check(i, move):
                key = " ".join([*case_prefix(path, case), move, pv[i]])
                if key not in probes:
                    test = compare(sf, path, move, pv[i])
                    test["side"] = "player" if path.turn == pov else "opponent"
                    probes[key] = test
                record["probes"].append(key)
                return probes[key]

            if idx is None:
                continue
            for move in pv[:idx]:
                path.push_uci(move)
            first = check(idx, ref[idx])
            if first["side"] == "opponent" and first["status"] == "preferred":
                continue
            # When the player deviates, look for the actual reply on that history.
            original = name == "decision" and case["group"] == "unsound"
            if original:
                offer = boards["offered"].peek().uci()
                if pv[0] != offer:
                    continue
            if name == "offered":
                continue
            horizon = 6 if budget == "5000000" or original else 2
            for i in range(idx + 1, min(len(pv), max(idx + 2, horizon))):
                path.push_uci(pv[i-1])
                if path.turn == pov:
                    continue
                reply = sf(path)["pv"][0]
                if reply != pv[i] and check(i, reply)["status"] == "preferred":
                    break

    # Recheck deep defensive examples and every line that actually chose the offer.
    confirm = set(comparisons[primary]["5000000"]["probes"])
    choices = set()
    if "offered" in boards:
        for record in comparisons["decision"].values():
            if record["champion"]["pv"][0] == boards["offered"].peek().uci():
                choices.update(record["probes"])
    confirm.update(choices)
    if case["game"] == "13qKMwHi":
        confirm.update(comparisons[primary]["50000"]["probes"])
    for key in sorted(confirm):
        test = probes[key]
        if "5M" in test["checks"] or (test["status"] != "preferred" and key not in choices):
            continue
        if test["side"] == "player" and key not in choices:
            continue
        path = boards["decision"].copy()
        for move in key.split()[:-2]:
            path.push_uci(move)
        test.update(compare(sf, path, test["move"], test["alternative"], confirm=True))

    return dict(game=case["game"], ply=case["ply"], group=case["group"],
                synthetic=case.get("synthetic"), pov=chess.COLOR_NAMES[pov],
                refs=refs, comparisons=comparisons, probes=probes)


def case_prefix(board, case):
    start = case["ply"] - (2 if case["group"] == "unsound" else 0)
    return [m.uci() for m in board.move_stack[start:]]


def investigate(jobs, rows):
    todo = Queue()
    for case in selected():
        todo.put(case)
    sf_dir = STATE / ("sf-v1-" + digest(SF))
    vk_dir = STATE / ("vk-v1-" + digest(VK) + digest(NET))
    for directory in (sf_dir, vk_dir):
        directory.mkdir(parents=True, exist_ok=True)

    def worker(_):
        with start(SF) as fish, start(VK) as engine:
            sf, vk = Queries(fish, sf_dir), Queries(engine, vk_dir)
            while True:
                try:
                    case = todo.get_nowait()
                except Empty:
                    return
                game = case["game"]
                result = examine(case, sf, vk, rows[game])
                (STATE / f"{game}.json").write_text(json.dumps(result))
                print(game, len(result["probes"]), flush=True)

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(worker, range(jobs)))


def pilot(jobs, rows):
    cases = load_cases()
    budgets = (250000, M, 5*M)
    paths = sorted(PILOT.parent.glob("74813851dc81-88dc106b*.json"))
    saved = {report["nodes"]: report for report in (json.loads(p.read_text()) for p in paths)}
    if any(saved[n]["dataset_sha256"] != fingerprint(cases) for n in budgets):
        raise ValueError("Pilot fixtures changed")
    overlap = {c["game"]: c for c in comp.load() if c["group"] == "persistent"}
    if set(rows) & {c["game"] for c in cases} != set(overlap):
        raise ValueError("Unexpected overlap")

    def batch(i):
        with start(VK) as engine:
            for case in cases[i::jobs]:
                game = case["game"]
                board = replay(case)
                if game in overlap:
                    if case["history"] != overlap[game]["history"]:
                        raise ValueError("History mismatch")
                    results = {str(n): rows[game]["searches"][str(n)] for n in budgets}
                else:
                    results = {str(n): comp.search(engine, board, n) for n in budgets}
                for n in budgets:
                    if saved[n]["results"][game]["move"] != results[str(n)]["pv"][0]:
                        raise ValueError(f"Pilot mismatch {game} at {n}")
                (STATE / f"pilot-{game}.json").write_text(json.dumps(results))

    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(batch, range(jobs)))
    return {c["game"]: json.loads((STATE / f"pilot-{c['game']}.json").read_text()) for c in cases}


def inputs():
    pinned = {
        SF: "0f83d24cc46d2c66c60f16001af5444873bc112b7d028594513426894c12da19",
        PILOT: "0322f153f5cff941773e4f619c5a4fd1755eee7da128dcfb33a9efb79944338d",
        comp.DATA: "2b8e38001c74b263b3142ac077c730ed02ad0710138548297a4e24f71db630d6",
        SAVED: "f1e6f2af290d9ce27550a88132d414a132b48a1b95d9105a9090e7e5e2c7400e",

        PILOT.with_name("74813851dc81-88dc106b.json"):
            "02e15e385e691bb701356f3dff0098509ed260356f650c220e8278e2943ca6b3",
        PILOT.with_name("74813851dc81-88dc106b-1000000.json"):
            "fc9d4bd249f25936c66dff00d8293ee73d6480d2dcd7184d876553a0f53539ca",
        PILOT.with_name("74813851dc81-88dc106b-5000000.json"):
            "016cf752584d1015da52275fbdef104ef742bbbca2dac08b1e8dd813f86c0af4",
        Path("engine/src/params.rs"): "2099247e7276c9fae7514089eb0780df43eda0ea6874be65008230c091cf957f",
    }
    saved = json.loads(SAVED.read_text())
    pinned[NET] = saved["network_sha256"]
    for path, expected in pinned.items():
        if digest(path) != expected:
            raise ValueError(f"Unexpected hash for {path}")
    if struct.unpack_from("<4sII", NET.read_bytes()) != (b"VKNN", 1, 512):
        raise ValueError("Expected champion 512-wide VKNN v1")
    with start(VK) as diagnostic:
        defaults = {k: v.default for k, v in diagnostic.options.items()}
        if fingerprint(defaults) != "1183de9ed626204788b89bed8a58739ba365f1f967a309b5aa2535eecd1b6a75":
            raise ValueError("Champion defaults changed")
        build = diagnostic.id["name"]
    paths = [*pinned, VK]
    hashes = {str(p.resolve().relative_to(Path.cwd())): digest(p) for p in paths}
    return dict(sha256=hashes, defaults=defaults, defaults_sha256=fingerprint(defaults),
                original_commit="74813851dc81", diagnostic=build, width=512,
                original_binary_sha256="00bb311bbc3ab4daba129f3bb32c289f540200650001f678bda87ad942dbb471",
                saved_diagnostic_sha256=saved["binary_sha256"], threads=1, hash_mib=16)


def baseline(replay_report, pilot_rows, manifest):
    saved = json.loads(SAVED.read_text())
    for key in ("network_sha256", "dataset_sha256"):
        if saved[key] != replay_report[key]:
            raise ValueError(f"Mismatch in {key}")
    if replay_report["binary_sha256"] != manifest["sha256"][str(VK)]:
        raise ValueError("Different replay binary")
    rows = replay_report["results"]
    if set(rows) != set(saved["results"]):
        raise ValueError("Missing replay results")
    games = {}
    cases = comp.load()
    for case in cases:
        game = case["game"]
        row = rows[game]
        if row != saved["results"][game]:
            raise ValueError(f"Baseline mismatch in {game}")
        games[game] = dict(ply=case["ply"], group=case["group"], synthetic=case.get("synthetic"),
                           raw=row["raw"], quiet=row["quiet"], exact=True,
                           searches=len(row["searches"]), chose_offer=row.get("chose_offer"))
    for case in load_cases():
        game = case["game"]
        entry = games.setdefault(game, dict(ply=case["ply"], group="pilot"))
        entry["pilot"] = pilot_rows[game]
    return dict(inputs=manifest, summary=list(comp.summary(cases, replay_report)), games=games)


def followup(case, sf, row, endpoint):
    """Test the actual acceptance and the six standalone quiescence continuations."""
    boards = roots(case)
    extra = {}
    if "offered" in boards:
        board = boards["offered"]
        best = sf(board)["pv"][0]
        accepted = boards["accepted"].peek().uci()
        extra["offer"] = board.peek().uci()
        extra["acceptance"] = accepted
        if best != accepted:
            extra["acceptance_test"] = compare(sf, board, best, accepted, confirm=True)
    raw, quiet, moves, _ = endpoint
    if (raw, quiet) != (row["raw"], row["quiet"]):
        raise ValueError("Endpoint probe disagrees with baseline")
    if quiet > raw and case["group"] == "unsound":
        board = replay(case)
        tests = []
        for move in moves:
            suggestion = sf(board)["pv"][0]
            if suggestion != move:
                tests.append(compare(sf, board, suggestion, move))
            board.push_uci(move)
        extra["quiescence"] = dict(moves=moves, tests=tests, endpoint=sf(board),
                                   fen=board.fen(), gain=quiet-raw)
    return extra


def extras(rows, jobs):
    cases = selected()
    endpoints = list(trace(VK, NET, [replay(c) for c in cases]))
    cache = STATE / ("sf-v1-" + digest(SF))
    output = {}

    def batch(i):
        with start(SF) as engine:
            sf = Queries(engine, cache)
            for j in range(i, len(cases), jobs):
                case = cases[j]
                game = case["game"]
                output[game] = followup(case, sf, rows[game], endpoints[j])
    with ThreadPoolExecutor(jobs) as pool:
        list(pool.map(batch, range(jobs)))
    return output


def flip(result):
    """Convert a native opponent search to player POV, including any final bound."""
    result["score"] *= -1
    if result.get("mate") is not None:
        result["mate"] *= -1
    if "partial" in result:
        partial = result["partial"]
        flip(partial)
        partial["bound"] = "upper" if partial["bound"] == "lower" else "lower"


def publish(game, extra):
    """Normalize the saved copy once. Keep gaps positive for the choosing side."""
    game.update(extra)
    tests = list(game["probes"].values())
    if "acceptance_test" in game:
        tests.append(game["acceptance_test"])
    if "quiescence" in game:
        q = game["quiescence"]
        tests.extend(q["tests"])
        if len(q["moves"]) % 2:
            flip(q["endpoint"])
    if "offered" in game["refs"]:
        flip(game["refs"]["offered"])
    for test in tests:
        opponent = (test["ply"] - game["ply"]) % 2
        test["side"] = "opponent" if opponent else "player"
        if opponent:
            for pair in test["checks"].values():
                flip(pair["reference"])
                flip(pair["alternative"])
    for name, branch in game["comparisons"].items():
        for record in branch.values():
            if name == "offered":
                flip(record["champion"])
            probes = [game["probes"][k] for k in record["probes"]]
            record["first_defense"] = next((k for k, test in zip(record["probes"], probes)
                                           if test["side"] == "opponent"
                                           and test["status"] == "preferred"), None)
            if name == "decision":
                record["root"] = probes[0]["status"] if record["divergence"] == 0 else "same"
                record["chose_offer"] = (record["champion"]["pv"][0] == game["offer"]
                                         if "offer" in game else None)
    return game


def case_table(games):
    yield "# A2 move comparisons"
    yield ""
    yield "Each link opens the original decision. Constructed continuations are in [lines.jsonl](lines.jsonl)."
    yield "Moves use UCI coordinates. The player is the side to move at the original decision."
    yield ""
    yield "## Original choice"
    yield ""
    yield "Each cell shows the champion move followed by the Stockfish comparison. Same means both"
    yield "chose the same move. Equivalent means within 50 cp. A positive number is the verified"
    yield "advantage of the reference move in cp. A question mark means the ranking is unresolved."
    yield ""
    yield "| Game | Offer / acceptance | Reference | 50K | 250K | 1M | 5M | 20M |"
    yield "|---|---|---|---|---|---|---|---|"
    for g in games:
        ply = g["ply"] - (2 if "offer" in g else 0)
        link = f"[{g['game']}](https://lichess.org/{g['game']}#{ply})"
        offer = "persistent"
        if "offer" in g:
            offer = g["offer"] + " / " + g["acceptance"] + (" constructed" if g["synthetic"] else " played")
        cells = [link, offer, g["refs"]["decision"]["pv"][0]]
        for record in g["comparisons"]["decision"].values():
            result = record["root"]
            if result == "preferred":
                result = f"+{g['probes'][record['probes'][0]]['gap']}"
            if result == "unresolved":
                result = "?"
            cells.append(record["champion"]["pv"][0] + " " + result)
        yield "| " + " | ".join(cells + ["—"] * (8-len(cells))) + " |"
    yield ""
    yield "## First verified opponent improvement in the reported line"
    yield ""
    yield "For sacrifices start after acceptance. For persistent positions start at the decision."
    yield "Each entry shows the preceding ply, reference move over predicted reply, gain for"
    yield "the opponent in cp and the champion's completed root depth. A dash means no verified"
    yield "improvement in the checked portion. A question mark flags an unresolved opponent"
    yield "comparison with no verified improvement. An empty 20M cell means no run."
    yield ""
    yield "| Game | 50K | 250K | 1M | 5M | 20M |"
    yield "|---|---|---|---|---|---|"
    for g in games:
        cells = [g["game"]]
        for record in g["comparisons"].get("accepted", g["comparisons"]["decision"]).values():
            test = g["probes"].get(record["first_defense"])
            if test:
                cells.append(f"{test['ply']} {test['move']}/{test['alternative']} "
                             f"+{test['gap']} d{record['champion']['depth']}")
            else:
                statuses = [g["probes"][k]["status"] for k in record["probes"]
                            if g["probes"][k]["side"] == "opponent"]
                cells.append("?" if "unresolved" in statuses else "mate" if "mate" in statuses else "—")
        yield "| " + " | ".join(cells + [""] * (6-len(cells))) + " |"


def write_reports(report, extra):
    games = []
    for case in selected():
        game = case["game"]
        data = json.loads((STATE / f"{game}.json").read_text())
        games.append(publish(data, extra[game]))
    (HERE / "cases.md").write_text("\n".join(case_table(games)) + "\n")
    (HERE / "baseline.json").write_text(json.dumps(report, indent=1) + "\n")
    (HERE / "lines.jsonl").write_text("".join(json.dumps(g) + "\n" for g in games))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    STATE.mkdir(parents=True, exist_ok=True)
    manifest = inputs()
    result = comp.run(comp.load(), VK, NET, args.jobs)
    rows = result["results"]
    report = baseline(result, pilot(args.jobs, rows), manifest)
    investigate(args.jobs, rows)
    write_reports(report, extras(rows, args.jobs))


if __name__ == "__main__":
    main()
