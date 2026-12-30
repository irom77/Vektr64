"""Independent reply labels for the A2.6B.5 frozen screen."""

import json
from concurrent.futures import ThreadPoolExecutor

import chess
import chess.engine
from freeze_defenses import HERE, STATE, a

OUT = HERE / "ordering"
CACHE = STATE / "ordering"
LIMIT = "250000"


def data():
    src = HERE / "positions.jsonl"
    if a.digest(src) != json.loads((HERE / "manifest.json").read_text())["evidence"][src.name]:
        raise ValueError("changed frozen histories")
    frozen = list(map(json.loads, src.read_text().splitlines()))
    previous = json.loads((HERE.parent / "screen.json").read_text())
    controls = {
        r["game"]: r["base"]
        for r in previous["rows"]
        if r["branch"] == "position" and str(r["budget"]) == LIMIT
    }
    for c in a.comp.load():
        if c["group"] in ("balanced", "material"):
            frozen.append(
                dict(
                    history=c["history"],
                    game=c["game"],
                    roles=[c["group"]],
                    baseline={LIMIT: controls[c["game"]]},
                )
            )
    return frozen


def walk(history):
    b = chess.Board()
    for move in history.split():
        b.push_uci(move)
    return b


def reply(row):
    return row["history"] + " " + row["baseline"][LIMIT]["pv"][0]


def label(history):
    b = walk(history)
    if b.is_game_over():
        return []
    key = a.fingerprint([history, "multipv3", int(LIMIT), a.digest(a.SF)])
    path = CACHE / key
    if not path.exists():
        engine = a.start(a.SF)
        try:
            # Keep only complete sets of exact lines at a common depth.
            depths = {}
            with engine.analysis(
                b, chess.engine.Limit(nodes=int(LIMIT)), multipv=3, game=object()
            ) as stream:
                for info in stream:
                    if (
                        not info.get("pv")
                        or "score" not in info
                        or info.get("lowerbound")
                        or info.get("upperbound")
                    ):
                        continue
                    score = info["score"].pov(b.turn)
                    depths.setdefault(info["depth"], {})[info["multipv"]] = dict(
                        depth=info["depth"],
                        move=info["pv"][0].uci(),
                        cp=score.score(mate_score=100000),
                        mate=score.mate(),
                    )
            for d in sorted(depths, reverse=True):
                rows = [v for _, v in sorted(depths[d].items())]
                if (
                    len(rows) == min(3, b.legal_moves.count())
                    and len({v["move"] for v in rows}) == len(rows)
                    and all(x["cp"] >= y["cp"] for x, y in zip(rows, rows[1:]))
                ):
                    path.write_text(json.dumps(rows))
                    break
            else:
                raise ValueError(history)
        finally:
            engine.quit()
    return json.loads(path.read_text())


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    CACHE.mkdir(exist_ok=True, parents=True)
    histories = list(dict.fromkeys(map(reply, data())))
    with ThreadPoolExecutor(6) as pool:
        refs = dict(zip(histories, pool.map(label, histories), strict=True))
    (OUT / "labels.json").write_text(json.dumps(refs, indent=1) + "\n")
