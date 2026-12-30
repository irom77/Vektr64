"""Serial, counterbalanced A2.5 timing on one root per game."""
import json
import random

from screen import MODES, OUT, a, inputs, search, tasks


def run():
    cases = [t for t in tasks(a.comp.load()) if t[1] == "decision" or "before" not in t[0]]
    random.Random(25).shuffle(cases)
    rows = []
    for mode in MODES:
        search(cases[0][2], mode, "100ms")
    for repeat in range(2):
        for i, (case, branch, history) in enumerate(cases):
            order = MODES if (repeat+i)%2 == 0 else MODES[::-1]
            row = dict(game=case["game"], branch=branch, repeat=repeat, first=order[0])
            for mode in order:
                row[mode] = search(history, mode, "100ms")
            rows.append(row)
    (OUT/"timing.json").write_text(json.dumps(dict(inputs=inputs(), ms=100, rows=rows), indent=1)+"\n")


if __name__ == "__main__":
    run()
