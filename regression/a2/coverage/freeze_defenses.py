"""A2.6B.1. Freeze both offer decisions and accepted boards, with complete histories."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import investigate as a
from trace_search import OFF, run

STATE = Path("state/a26b")
Q = HERE.parent / "quiescence"
GAME = "iapMXt4j"
LIMITS = (50000, 250000, 1000000, 5000000)


def positions():
    for name, sha in json.loads((Q / "manifest.json").read_text()).items():
        if a.digest(Path(name)) != sha:
            raise ValueError(name)
    roles = {"unsound", "sound", "decision", "persistent", "pilot", "extra", "stress"}
    return [
        r
        for r in map(json.loads, (Q / "positions.jsonl").read_text().splitlines())
        if roles.intersection(r["roles"])
    ]


def search(history, budget):
    lines = run(OFF, history, budget).splitlines()
    _, depth, nodes, score, *pv = lines[-2].split()
    return dict(
        depth=int(depth), nodes=int(nodes), score=int(score), pv=pv, total=int(lines[-1].split()[1])
    )


def main():
    data = positions()
    expected = {
        (r["game"], r["branch"], r["budget"]): r["base"]
        for r in json.loads((HERE.parent / "screen.json").read_text())["rows"]
    }
    cache = STATE / a.fingerprint([a.digest(OFF), a.digest(a.NET)])
    cache.mkdir(exist_ok=True, parents=True)

    def task(pair):
        r, n = pair
        path = cache / a.fingerprint([r["history"], n])
        if not path.exists():
            path.write_text(json.dumps(search(r["history"], n)))
        result = json.loads(path.read_text())
        branch = "decision" if "decision" in r["roles"] else "position"
        if set(r["roles"]) & {"unsound", "sound", "persistent", "decision"}:
            saved = expected[r["game"], branch, n]
            if any(saved[k] != v for k, v in result.items()):
                raise ValueError((r["game"], n))
        return result

    tasks = [(r, n) for r in data for n in LIMITS]
    with ThreadPoolExecutor(9) as pool:
        for (r, n), result in zip(tasks, pool.map(task, tasks), strict=True):
            r.setdefault("baseline", {})[n] = result
    (HERE / "positions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in data))
    print(len(data), len({r["fen"] for r in data}))


if __name__ == "__main__":
    main()
