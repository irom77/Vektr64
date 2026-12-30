"""Recompute A2.6A.4–5 evidence from the offline reports."""
import json
from statistics import mean, median

from checks import MODES, a, HERE, POSITIONS


def summarize(screen_name="checks", prefix="check", modes=MODES):
    data = list(map(json.loads,POSITIONS.read_text().splitlines()))
    source = a.digest(HERE/f"{screen_name}.json")

    def load(name):
        doc = json.loads((HERE/f"{name}.json").read_text())
        if doc.get("dataset",a.digest(POSITIONS)) != a.digest(POSITIONS) or doc.get("source",source)!=source:
            raise ValueError(f"Mismatched evidence {name}")
        return doc

    screen = load(screen_name)
    probes = screen["probes"]
    cost = load(f"{prefix}-cost")["rows"]
    forced = {r["index"]:r for r in load(f"{prefix}-references")["rows"]}
    tips = {r["game"]:r for r in load("paths")["rows"] if r["branch"]=="accepted"}
    refs = {r["index"]:r["refs"]["free"] for r in load("references")["rows"] if "free" in r["refs"]}
    flagged = []
    if screen_name == "checks":
        flagged = [c for c in load("summary")["cases"] if "missing_check" in c["flags"]]
    metrics = {}
    changes = []
    for m in modes:
        errors, defense, decisions, sound = [], [], [], []
        for i, pos in enumerate(data):
            if i not in refs or refs[i]["mate"] is not None:
                continue
            diff = probes[i][m]["score"]-refs[i]["score"]
            if "tip" in pos["roles"] and tips[pos["game"]]["tip"]["mode"]=="q":
                errors.append(diff*(-1)**len(tips[pos["game"]]["path"]))
            if "after_defense" in pos["roles"]:
                defense.append(diff)
        offers = {}
        for row in screen["rows"]:
            i = row["index"]
            before, after = [row[k]["pv"][0] for k in ("Q0",m)]
            delta = 0
            if before!=after:
                ref = forced[i]
                def pair_scores(key):
                    return [ref[key][mv]["score"] for mv in (before,after)]
                scores = pair_scores("refs")
                verify = pair_scores("verify") if before in ref["verify"] else None
                delta = scores[1]-scores[0]
                changes.append(dict(index=i,game=row["game"],mode=m,branch=row["branch"],
                                    limit=row["limit"],moves=[before,after],scores=scores,verify=verify))
            if row["branch"]=="decision":
                key = data[i]["group"]+"_"+str(row["limit"])
                offers[key] = offers.get(key,0)+int(data[i]["offer"]==after)
                (decisions if data[i]["group"]=="unsound" else sound).append(delta)
        coverage = {c["game"]:dict(tried=c["move"] in probes[c["index"]][m]["added"],
                                  score=probes[c["index"]][m]["score"],
                                  pv=probes[c["index"]][m]["pv"]) for c in flagged}
        metrics[m] = dict(added=sum(r[m]["hits"] for r in probes),
                          probe_nodes=sum(r[m]["q"] for r in probes),
                          coverage=coverage, tip_mae=mean(map(abs,errors)), tip_n=len(errors),
                          optimistic=sum(e>0 for e in errors),severe=sum(e>150 for e in errors),
                          defense_mae=mean(map(abs,defense)),defense_n=len(defense),
                          offers=offers,unsound_mean_delta=mean(decisions),sound_mean_delta=mean(sound),
                          depth7_nodes=sum(r[m]["nodes"] for r in cost),
                          depth7_q=sum(r[m]["q"] for r in cost),
                          depth7_added=sum(r[m]["added"] for r in cost),
                          throughput=median(r["Q0"]["us"]/r[m]["us"] for r in cost))
        if screen_name == "captures":
            sample = [r[m] for r in screen["rows"] if r["branch"]=="position"]
            metrics[m].update(mean_depth=mean(r["depth"] for r in sample),
                              entries=sum(r["entries"] for r in sample),
                              extensions=sum(r["hits"] for r in sample))
    report = dict(source=source,metrics=metrics,changes=changes)
    if screen_name == "captures":
        report["endpoints"] = []
        for i,pos in enumerate(data):
            if "tip" not in pos["roles"] or tips[pos["game"]]["tip"]["mode"]!="q":
                continue
            if refs[i]["mate"] is not None:
                continue
            scores = {m:probes[i][m]["score"] for m in modes}
            ref = refs[i]["score"]
            report["endpoints"].append(dict(index=i,game=pos["game"],reference=ref,
                capture=bool(probes[i]["captures"]["hits"]),scores=scores,
                gain=abs(scores["Q0"]-ref)-abs(scores["full"]-ref)))
    return report


if __name__ == "__main__":
    (HERE/"check-summary.json").write_text(json.dumps(summarize(),indent=1)+"\n")
