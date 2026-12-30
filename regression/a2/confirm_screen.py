"""Sensitivity check for all severe threshold crossings on the original 44 decisions."""
import json
from concurrent.futures import ThreadPoolExecutor

from assess import loss, read
from screen import OUT, MODES, a


def main():
    cases = {c["game"]:c for c in a.comp.load()}
    cache = a.STATE / ("sf-v1-" + a.digest(a.SF))
    cache.mkdir(exist_ok=True, parents=True)

    def confirm(row):
        changes = {}
        for n, pair in row["moves"].items():
            choices = [pair[m]["pv"][0] for m in MODES]
            old, new = [loss(row,mv) for mv in choices]
            if None not in (old,new) and (old>150)!=(new>150):
                changes[n] = choices
        if not changes:
            return None
        board = a.roots(cases[row["game"]])["decision"]
        moves = [row["best"], *(m for pair in changes.values() for m in pair)]
        with a.start(a.SF) as engine:
            sf = a.Queries(engine,cache)
            forced = {m:sf(board,5*a.M,m) for m in dict.fromkeys(moves)}
        return dict(game=row["game"], best=row["best"], forced=forced, changes=changes)

    data = [r for r in read("decisions.json")["rows"] if r["group"] in ("unsound","sound")]
    with ThreadPoolExecutor(5) as pool:
        rows = list(filter(None,pool.map(confirm,data)))
    doc = dict(decisions_sha256=a.digest(OUT/"decisions.json"), sf_sha256=a.digest(a.SF), rows=rows)
    (OUT/"confirmation.json").write_text(json.dumps(doc,indent=1)+"\n")


if __name__ == "__main__":
    main()
