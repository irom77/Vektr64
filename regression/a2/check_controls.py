"""Score changed control moves with independent 2M forced searches."""
import json
from concurrent.futures import ThreadPoolExecutor

from screen import OUT, MODES, a


def main():
    screen = json.loads((OUT/"screen.json").read_text())
    cases = {c["game"]: c for c in a.comp.load()}
    changes = {}
    for row in screen["rows"]:
        if row["group"] not in ("attack", "balanced", "material"):
            continue
        choices = [row[m]["pv"][0] for m in MODES]
        if choices[0] != choices[1]:
            changes.setdefault(row["game"], {})[row["budget"]] = choices
    cache = a.STATE / ("sf-v1-" + a.digest(a.SF))
    cache.mkdir(exist_ok=True, parents=True)

    def worker(i):
        rows = []
        with a.start(a.SF) as engine:
            sf = a.Queries(engine, cache)
            for game in list(changes)[i::4]:
                board = a.replay(cases[game])
                ref = sf(board)
                best = ref["pv"][0]
                moves = [m for pair in changes[game].values() for m in pair]
                forced = {m:sf(board, 2*a.M, m) for m in dict.fromkeys([best,*moves])}
                rows.append(dict(game=game, group=cases[game]["group"], best=best,
                                 reference=ref, forced=forced, changes=changes[game]))
        return rows

    with ThreadPoolExecutor(4) as pool:
        rows = [r for chunk in pool.map(worker,range(4)) for r in chunk]
    doc = dict(screen_sha256=a.digest(OUT/"screen.json"), sf_sha256=a.digest(a.SF), rows=rows)
    (OUT/"controls.json").write_text(json.dumps(doc, indent=1)+"\n")


if __name__ == "__main__":
    main()
