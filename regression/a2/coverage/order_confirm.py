"""Single-PV confirmation, independent of the initial MultiPV search."""

import json
from concurrent.futures import ThreadPoolExecutor
from order_sample import CACHE, OUT, walk
from freeze_defenses import a


def confirm(history):
    directory = CACHE / a.digest(a.SF)
    directory.mkdir(exist_ok=True, parents=True)
    engine = a.start(a.SF)
    try:
        return a.Queries(engine, directory)(walk(history), a.M)
    finally:
        engine.quit()


if __name__ == "__main__":
    histories = json.loads((OUT / "labels.json").read_text())
    with ThreadPoolExecutor(6) as pool:
        rows = dict(zip(histories, pool.map(confirm, histories), strict=True))
    (OUT / "confirmed.json").write_text(json.dumps(rows, indent=1) + "\n")
