"""Serial paired timing with rotated mode order and fixed-depth tree sizes."""
import json

from checks import MODES, a, BIN, HERE, POSITIONS, positions, run


def main(screen_name="checks",modes=MODES,output="check-cost"):
    data = positions()
    screen = json.loads((HERE/f"{screen_name}.json").read_text())
    if screen["binary"] != a.digest(BIN/"boundary") or screen["dataset"] != a.digest(POSITIONS):
        raise ValueError("Rebuild paired runs first")
    tasks = [r for r in screen["rows"] if r["branch"]=="position"]
    for mode in modes:
        run(data[tasks[0]["index"]]["history"],mode,50000)
    rows = []
    for j, r in enumerate(tasks):
        i = r["index"]
        row = dict(index=i)
        k = j % len(modes)
        for mode in modes[k:]+modes[:k]:
            result, _ = run(data[i]["history"],mode,r["limit"])
            us = result.pop("us")
            if result != r[mode]:
                raise ValueError(f"Unstable search {i} {mode}")
            tree, _ = run(data[i]["history"],mode,"depth=7")
            if tree["depth"] != 7:
                raise ValueError(f"Short search {i} {mode}")
            row[mode] = dict(us=us, nodes=tree["total"], q=tree["q"], added=tree["hits"])
        rows.append(row)
    doc = dict(source=a.digest(HERE/f"{screen_name}.json"),rows=rows)
    (HERE/f"{output}.json").write_text(json.dumps(doc,indent=1)+"\n")


if __name__ == "__main__":
    main()
