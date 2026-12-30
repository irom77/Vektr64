"""Recheck changed decisions and tactical resources with independent SF19 searches."""
import json
from concurrent.futures import ThreadPoolExecutor

from measure import a, HERE, POSITIONS, positions


def main(screen="measurements", modes=("Q0","Q1"), output="references"):
    data = positions()
    cache = a.STATE/("sf-v1-"+a.digest(a.SF))
    cache.mkdir(exist_ok=True, parents=True)
    tasks = {}
    if screen == "measurements":
        for i,r in enumerate(data):
            if set(r["roles"]) & {"tip","resource","incumbent","after_defense"}:
                tasks[i] = [None]
    source = HERE/f"{screen}.json"
    doc = json.loads(source.read_text())
    if doc["dataset"] != a.digest(POSITIONS):
        raise ValueError("mismatched positions")
    for row in doc["rows"]:
        moves = [row[m]["pv"][0] for m in modes]
        if len(set(moves)) > 1:
            tasks.setdefault(row["index"], []).extend(moves)

    def worker(j):
        rows = []
        with a.start(a.SF) as engine:
            sf = a.Queries(engine, cache)
            for i in list(tasks)[j::5]:
                r = data[i]
                b = a.replay(dict(r, ply=len(r["history"].split())))
                refs = {m or "free":sf(b,2*a.M,m) for m in dict.fromkeys(tasks[i])}
                scores = [v["score"] for k,v in refs.items() if k != "free"]
                verify = {}
                if scores and max(scores)-min(scores)>150:
                    verify = {m:sf(b,5*a.M,m) for m in refs if m != "free"}
                if "resource" in r["roles"] or "incumbent" in r["roles"]:
                    move = b.pop().uci()
                    verify["parent_forced"] = sf(b,5*a.M,move)
                rows.append(dict(index=i,game=r["game"],refs=refs,verify=verify))
        return rows

    with ThreadPoolExecutor(5) as pool:
        rows = [r for batch in pool.map(worker,range(5)) for r in batch]
    doc = dict(dataset=a.digest(POSITIONS),sf=a.digest(a.SF),rows=sorted(rows,key=lambda r:r["index"]))
    if screen != "measurements":
        doc["source"] = a.digest(source)
    (HERE/f"{output}.json").write_text(json.dumps(doc,indent=1)+"\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checks",action="store_true",help="score A2.6A.4 quiet checks")
    if parser.parse_args().checks:
        from checks import MODES
        main("checks", MODES, "check-references")
    else:
        main()
