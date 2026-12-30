"""Summarize saved probes. Labels identify follow-up tests, not proven causes."""
import json
from collections import Counter
from statistics import mean, median

from freeze import HERE, POSITIONS, a


def summarize():
    data = list(map(json.loads, POSITIONS.read_text().splitlines()))

    def read(name):
        doc = json.loads((HERE/f"{name}.json").read_text())
        if doc["dataset"] != a.digest(POSITIONS):
            raise ValueError(f"Mixed datasets in {name}")
        return doc

    probes = read("coverage")["rows"]
    refs = {r["index"]:r for r in read("references")["rows"]}
    screen = read("measurements")
    paths = {(r["game"],r["branch"]):r for r in read("paths")["rows"]}
    errors, cases, counts = [], [], Counter()
    for i,r in enumerate(data):
        roles = set(r["roles"])
        v = probes[i]["visits"][0]
        if v["quiet_mates"] and v["score"] != 29999:
            cases.append(dict(index=i,game=r["game"],flags=["missing_mate"]))
        if not roles.intersection({"tip","resource","after_defense"}):
            continue
        ref = refs[i]["refs"]["free"]
        flags = []
        if "tip" in roles or "resource" in roles:
            p = paths[r["game"],"accepted" if "tip" in roles else "decision"]
            tip = p["tip"]
            if tip["mode"] != "q":
                flags.append("earlier_pruning")
                if "tip" in roles:
                    counts["tt"] += 1
            elif "tip" in roles:
                if v["score"] != tip["score"]:
                    raise ValueError("PV score mismatch")
                if ref["mate"] is None:
                    counts["finite"] += 1
                    errors.append((-1)**len(p["path"])*(v["score"]-ref["score"]))
                else:
                    counts["mate"] += 1
            elif tip.get("stop") == "stand_pat":
                flags.append("stand_pat")
        if ref["mate"] is not None or abs(v["score"]-ref["score"])>150:
            move = ref["pv"][0]
            if move in v["quiet_checks"] and move not in [m["move"] for m in v["tried"]]:
                flags.append("missing_check")
            b = a.replay(dict(r, ply=len(r["history"].split())))
            last = b.pop()
            if b.is_capture(last) or move in v["captures"] or any(
                    m in v["captures"] for m in probes[i]["Q0"]["pv"][:1]):
                flags.append("capture_horizon")
            if not flags:
                flags.append("residual_evaluation")
        if flags:
            cases.append(dict(index=i,game=r["game"],flags=flags,quiet=v["score"],
                              reference=ref["score"],mate=ref["mate"],move=ref["pv"][0]))

    offers, changes = {}, []
    for r in screen["rows"]:
        i = r["index"]
        moves = [r[m]["pv"][0] for m in ("Q0","Q1")]
        if r["branch"] == "decision":
            pair = offers.setdefault(data[i]["group"],{}).setdefault(str(r["limit"]),[0,0])
            for j,m in enumerate(moves):
                pair[j] += int(m==data[i]["offer"])
        if moves[0] != moves[1]:
            check = refs[i]["verify"]
            changes.append(dict(game=r["game"],index=i,limit=r["limit"],branch=r["branch"],
                                moves=moves,scores=[refs[i]["refs"][m]["score"] for m in moves],
                                verify=[check[m]["score"] for m in moves] if check else None))

    sample = [r["Q1"] for r in screen["rows"] if r["branch"]=="position"]
    return dict(tip_counts=dict(counts), optimistic=sum(e>0 for e in errors),
                severe_optimism=sum(e>150 for e in errors), mae=mean(map(abs,errors)),
                median_error=median(errors), offers=offers, changes=changes,
                entries=sum(r["entries"] for r in sample), hits=sum(r["hits"] for r in sample),
                throughput_ratio=median(t["Q0"]/t["Q1"] for t in screen["timing"]),
                flags=dict(Counter(f for c in cases for f in c["flags"])), cases=cases)


if __name__ == "__main__":
    (HERE/"summary.json").write_text(json.dumps(summarize(),indent=1)+"\n")
