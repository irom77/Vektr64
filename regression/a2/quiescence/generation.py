"""Time only check filtering on precomputed legal noncaptures, after warm-up."""
import json
import os
import subprocess
from statistics import median

from freeze import a, HERE, POSITIONS, STATE


def main():
    fens = STATE/"entry.fens"
    fens.parent.mkdir(exist_ok=True,parents=True)
    rows = list(map(json.loads,POSITIONS.read_text().splitlines()))
    fens.write_text("".join(r["fen"]+"\n" for r in rows))
    cmd = ["cargo","test","--release","--lib","--features","search-trace",
           "--target-dir","../state/a26/build","check_generation_cost","--","--ignored","--nocapture"]
    log = subprocess.run(cmd,cwd="engine",env=dict(os.environ,A26_FENS=str(fens.resolve())),
                         stdout=subprocess.PIPE,text=True,check=True).stdout
    samples = {}
    summary = json.loads((HERE/"check-summary.json").read_text())
    for line in log.splitlines():
        if line.startswith("generation "):
            _,mode,n,hits,ns = line.split()
            if int(hits) != 200*summary["metrics"][mode]["added"]:
                raise ValueError("filter count mismatch")
            samples.setdefault(mode,[]).append(int(ns)/(200*int(n)))
    if len(samples)!=5 or any(len(v)!=10 for v in samples.values()):
        raise ValueError("Incomplete timing")
    doc = dict(dataset=a.digest(POSITIONS), positions=int(n), samples_ns=samples,
               median_ns={k:median(v) for k,v in samples.items()})
    (HERE/"generation.json").write_text(json.dumps(doc,indent=1)+"\n")


if __name__ == "__main__":
    main()
