"""A2.6B.2. Independent forced searches. All reported scores use Black's perspective."""

from freeze_defenses import GAME, HERE, STATE, ThreadPoolExecutor, a, json, search

HISTORY = next(
    r["history"]
    for r in map(json.loads, (HERE / "positions.jsonl").read_text().splitlines())
    if r["game"] == GAME and "decision" in r["roles"]
)
PV = next(
    g
    for g in map(json.loads, (HERE.parent / "lines.jsonl").read_text().splitlines())
    if g["game"] == GAME
)["comparisons"]["decision"]["5000000"]["champion"]["pv"]
# Named edges are also the path keys for simultaneous interventions.
EDGES = {
    "offer": (0, "c6e5"),
    "decline": (0, "h7h6"),
    "Bf5": (6, "c8f5"),
    "Bg4": (6, "c8g4"),
    "Nxe5": (6, "c8g4 f3e5"),
    "h5early": (6, "c8g4 h4h5"),
    "c4early": (6, "c8g4 c3c4"),
    "Re3": (8, "e5e3"),
    "Nd4alt": (8, "e5e3 f3d4"),
    "Re4": (8, "e5e4"),
    "Nd4": (9, "f3d4"),
    "h5": (9, "h4h5"),
    "Bg5": (13, "d2g5"),
    "g3": (13, "g2g3"),
    "Rc1": (13, "a1c1"),
    "Qc5": (14, "e7c5"),
    "Qf6": (14, "e7f6"),
    "Bg4late": (14, "f5g4"),
    "c4": (15, "c3c4"),
    "Nd4late": (15, "f3d4"),
    "c4bad": (14, "e7f6 c3c4"),
    "Nd4good": (14, "e7f6 f3d4"),
    "Qe5": (14, "e7f6 f3d4 f6e5"),
    "Bg4draw": (14, "e7f6 f3d4 f5g4"),
    "Nxf5": (17, "d4f5"),
    "Kf2": (17, "e1f2"),
}
DEEP = {
    "offer",
    "decline",
    "c4",
    "Bg5",
    "Nd4",
    "Nxe5",
    "Qf6",
    "g3",
    "Nd4alt",
    "c4early",
    "Rc1",
    "Nxf5",
}
PATHS = {k: PV[:i] + s.split() for k, (i, s) in EDGES.items()}


def board(path):
    b = a.chess.Board()
    for m in HISTORY.split() + path:
        b.push_uci(m)
    return b


def task(item):
    key, millions = item
    path = PATHS[key]
    b = board(path[:-1])
    cache = STATE / "sf" / a.digest(a.SF)
    cache.mkdir(parents=True, exist_ok=True)
    engine = a.start(a.SF)
    try:
        ref = a.Queries(engine, cache)(b, millions * a.M, path[-1])
    finally:
        engine.quit()
    sign = -1 if b.turn else 1
    for row in [ref] + ([ref["partial"]] if "partial" in ref else []):
        row["score"] *= sign
        if row.get("mate"):
            row["mate"] *= sign
        if sign < 0 and "bound" in row:
            row["bound"] = {"upper": "lower", "lower": "upper"}[row["bound"]]
    print(key, millions, ref["score"], flush=True)
    return key, millions, ref


def main():
    rows = {}
    for key, path in PATHS.items():
        b = board(path[:-1])
        rows[key] = dict(path=path, san=b.san(b.parse_uci(path[-1])), fen=board(path).fen(), sf={})
    todo = [(k, n) for n in (2, 5, 20) for k in rows if n < 20 or k in DEEP]
    with ThreadPoolExecutor(6) as pool:
        for key, n, ref in pool.map(task, todo):
            rows[key]["sf"][n] = ref

        def child(path):
            return search(" ".join([HISTORY, *path]), 250000)

        for row, v in zip(rows.values(), pool.map(child, PATHS.values()), strict=True):
            if board(row["path"]).turn:
                v["score"] *= -1
            row["champion_child"] = v
    (HERE / "tree.json").write_text(json.dumps(dict(history=HISTORY, rows=rows), indent=1) + "\n")


if __name__ == "__main__":
    main()
