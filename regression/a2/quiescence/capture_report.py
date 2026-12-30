"""Collect A2.6A.5 costs and references, then summarize the capture horizon."""
import argparse
import json

import check_cost
import check_report
import references
from captures import MODES, HERE, positions, run


def horizon(data):
    rows = {}
    for i,r in enumerate(data):
        if r["game"]!="ngTq7rqG":
            continue
        for role in ("fork","resource","incumbent"):
            if role not in r["roles"]:
                continue
            scores = []
            for depth in range(1,9):
                result, _ = run(r["history"],"Q0",f"depth={depth}")
                del result["us"]
                scores.append(result)
            rows[role] = dict(index=i,depths=scores)
    fork = rows["fork"]
    fork["one_ply"] = {}
    for mode in MODES:
        result, _ = run(data[fork["index"]]["history"],mode,"depth=1")
        del result["us"]
        fork["one_ply"][mode] = result
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage",choices=["cost","references","report","all"],default="all")
    stage = parser.parse_args().stage
    if stage in ("cost","all"):
        check_cost.main("captures",MODES,"capture-cost")
    if stage in ("references","all"):
        references.main("captures",MODES,"capture-references")
    if stage in ("report","all"):
        report = check_report.summarize("captures","capture",MODES)
        report["horizon"] = horizon(positions())
        (HERE/"capture-summary.json").write_text(json.dumps(report,indent=1)+"\n")
