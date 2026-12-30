"""Apply the C.6 search tests to the archived conventional arms."""
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from play import ROOT, ENGINE, digest, pilot


def run():
    prior = json.loads((Path(__file__).parent.parent / "a16b/confirm.json").read_text())["arms"]
    tasks = []
    for name in ("B3", "B8", "B9-control", "B9-targeted"):
        folder = "screen-20261222-1" if name == "B3" else "confirm-20261222-1"
        path = ROOT / folder / name / "net.vknn"
        if digest(path) != prior[name]["sha256"]:
            raise ValueError("wrong conventional export")
        tasks.extend((name, path, nodes) for nodes in (250000, 5000000))
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(engine=digest(ENGINE), pilot=dict(pool.map(pilot, tasks)))


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
