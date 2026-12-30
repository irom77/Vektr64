"""Render A2.5 evidence from completed local searches. No engines required."""
import json
import random
from statistics import mean, median

from screen import OUT, MODES, BUDGETS, a


def read(file):
    return json.loads((OUT/file).read_text())


def interval(deltas):
    """One observation per game within each group and budget."""
    rng = random.Random(25)
    samples = sorted(sum(rng.choices(deltas, k=len(deltas)))/len(deltas) for _ in range(5000))
    return f"{mean(deltas):+.1f} [{samples[125]:+.1f}, {samples[4874]:+.1f}]"


def loss(row, move):
    best, chosen = (row["forced"][m] for m in (row["best"], move))
    if best["mate"] is not None or chosen["mate"] is not None:
        return None
    return max(0, best["score"] - chosen["score"])


def pair(values, fmt=""):
    return " → ".join(format(x, fmt) for x in values)


def decision_table(rows, fixtures):
    yield "## Decisions before the offer"
    yield ""
    yield "Each cell runs from champion to selective. Loss uses independently forced 2M scores. Δ is selective minus champion with a paired 95% bootstrap interval. Negative favors selective. Severe means loss above 150 cp. Counts of offers refer to the actual move, regardless of other equally good moves. The loss columns omit pairs with a mate score."
    yield ""
    yield "| Group | Nodes | Games / cp pairs | Mean loss | Δ loss | Severe | Offers | New severe games |"
    yield "|---|---:|---:|---:|---|---:|---:|---|"
    for group in ("unsound", "played", "constructed", "sound", "persistent", "extra", "stress"):
        for budget in map(str, BUDGETS):
            pairs, offers, new = [], [0,0], []
            for row in rows:
                g = row["group"]
                if group in ("played", "constructed"):
                    if g != "unsound" or fixtures[row["game"]]["synthetic"] != (group=="constructed"):
                        continue
                elif group != g:
                    continue
                if budget not in row["moves"]:
                    continue
                moves = [row["moves"][budget][m]["pv"][0] for m in MODES]
                for i, move in enumerate(moves):
                    offers[i] += move == row["offer"]
                result = [loss(row, move) for move in moves]
                pairs.append(result)
                if None not in result and result[0] <= 150 < result[1]:
                    new.append(row["game"])
            if not pairs:
                continue
            valid = [p for p in pairs if None not in p]
            cols = list(zip(*valid))
            delta = interval([y-x for x,y in valid])
            severe = pair(sum(x>150 for x in col) for col in cols)
            count = pair(offers) if group != "persistent" else "—"
            yield (f"| {group} | {int(budget):,} | {len(pairs)} / {len(valid)} | "
                   f"{pair(map(mean,cols),'.1f')} | {delta} | {severe} | {count} | {', '.join(new) or '—'} |")


def evaluations(rows, fixtures):
    yield "## Evaluation against the frozen position reference"
    yield ""
    yield "For offers this board follows acceptance. Signed differences use the side to move. Severe pessimism means more than 150 cp below the reference. New counts include only crossings into severe pessimism."
    yield ""
    yield "| Group | Nodes | Signed cp | MAE | Δ MAE | Severe pessimism | New |"
    yield "|---|---:|---:|---:|---|---:|---:|"
    for group, members in a.comp.groups(list(fixtures.values())):
        games = {c["game"] for c in members}
        for n in BUDGETS:
            pairs = [[r[m]["score"]-fixtures[r["game"]]["ref"] for m in MODES] for r in rows
                     if r["game"] in games and r["branch"]=="position" and r["budget"]==n]
            cols = list(zip(*pairs))
            delta = interval([abs(y)-abs(x) for x,y in pairs])
            yield (f"| {group.strip()} | {n:,} | {pair(map(mean,cols),'+.1f')} | "
                   f"{pair((mean(map(abs,col)) for col in cols),'.1f')} | {delta} | "
                   f"{pair(sum(x < -150 for x in col) for col in cols)} | {sum(y < -150 <= x for x,y in pairs)} |")


def details(rows):
    yield "## Persistent failures and changed decisions"
    yield ""
    yield "All six persistent cases at every budget and each changed pre-offer move. Moves use UCI. Scores are from the player making the decision. Nodes count through the last completed iteration. A dash in the loss column marks a mate comparison."
    yield ""
    yield "| Game | Group | Nodes | Offer | Root move | Engine cp | SF loss | Depth | Completed nodes |"
    yield "|---|---|---:|---|---|---:|---:|---:|---:|"
    for row in rows:
        for n, trial in row["moves"].items():
            results = [trial[m] for m in MODES]
            moves = [r["pv"][0] for r in results]
            if moves[0]==moves[1] and row["group"]!="persistent":
                continue
            losses = [loss(row, mv) for mv in moves]
            yield (f"| {row['game']} | {row['group']} | {int(n):,} | {row['offer'] or '—'} | "
                   f"{pair(moves)} | {pair(r['score'] for r in results)} | "
                   f"{pair(losses) if None not in losses else '—'} | {pair(r['depth'] for r in results)} | "
                   f"{pair((r['nodes'] for r in results),',')} |")


def evidence():
    yield "## What the isolated replays established"
    yield ""
    yield "Each row is one A2.3 verified path. Divergence is the first differing ply from the branch root, starting at one, champion / Stockfish. The defense can occur later. The gap favors the verified defense in the A2.2 forced comparison. Each intervention starts at the recorded visit, independently. Scores, moves and cumulative nodes compare the branch at matched depth. A local recovery means the reply beat the previous alpha. A root change is credited only at the original decision. Other changes cannot establish the mechanism."
    yield ""
    yield "| Game | Branch | Budget | Divergence | Defense / gap | Intervention | Root move | Engine cp | Δ nodes | Evidence |"
    yield "|---|---|---:|---|---|---|---|---:|---:|---|"
    games = {g["game"]:g for g in map(json.loads,(OUT/"lines.jsonl").read_text().splitlines())}
    traces = read("traces.json")["traces"]
    for row in read("interventions.json")["cases"]:
        game, branch, n = row["game"], row["branch"], row["budget"]
        g = games[game]
        c = g["comparisons"][branch][str(n)]
        key = next(k for k in c["probes"] if k.split()[:-1]==row["decision_path"])
        probe = g["probes"][key]
        i = c["divergence"]
        base = row["baseline"]
        diff = f"{i+1} {base['pv'][i]}/{g['refs'][branch]['pv'][i]}" if i is not None else "—"
        trace = traces[row["index"]]
        for action, trial in (row["isolated"].items() or [("—", None)]):
            updated = trial["matched"] if trial else base
            label = "full depth, unresolved"
            if trial:
                label = "still failed low" if trial["move"]["result"]["bound"]=="upper" else "local recovery"
                if branch=="decision" and updated["pv"][0]!=base["pv"][0]:
                    label = "root changed"
                if action=="lmr":
                    action += f" {trace['replies'][-1]['depth']}→{trace['visits'][-1]['move']['request']}"
            yield (f"| {game} | {branch} | {n:,} | {diff} | {probe['san']} +{probe['gap']} | {action} | "
                   f"{base['pv'][0]} → {updated['pv'][0]} | {base['score']} → {updated['score']} | "
                   f"{updated['nodes']-base['nodes']:+,} | {label} |")


def controls():
    yield "## Changed moves in the 50 control positions"
    yield ""
    yield "Every changed choice, with both moves forced at 2M nodes. Unchanged moves have zero paired difference. Mate comparisons are separate."
    yield ""
    yield "| Group | Game | Nodes | Move | Loss cp | New severe |"
    yield "|---|---|---:|---|---:|---|"
    for row in read("controls.json")["rows"]:
        for n, moves in row["changes"].items():
            x,y = [loss(row, m) for m in moves]
            result = "mate" if None in (x,y) else pair([x,y])
            new = "yes" if None not in (x,y) and x <= 150 < y else "—"
            yield f"| {row['group']} | {row['game']} | {int(n):,} | {pair(moves)} | {result} | {new} |"


def costs(rows):
    yield "## Fixed-node search cost"
    yield ""
    yield "All 144 roots at each budget, including 44 separate pre-offer decisions. Total and quiescence nodes include interrupted iterations."
    yield ""
    yield "| Budget | Total per arm | Quiescence % | Mean depth | Shallower / deeper | Median restorations |"
    yield "|---:|---:|---:|---:|---:|---:|"
    for n in BUDGETS:
        sample = [r for r in rows if r["budget"] == n]
        total = sum(r["base"]["total"] for r in sample)
        q = [100*sum(r[m]["q"] for r in sample)/total for m in MODES]
        depth = [mean(r[m]["depth"] for r in sample) for m in MODES]
        diff = [r["selective"]["depth"]-r["base"]["depth"] for r in sample]
        hits = median(r["selective"]["hits"] for r in sample)
        yield (f"| {n:,} | {total:,} | {pair(q,'.2f')} | {pair(depth,'.2f')} | "
               f"{sum(d<0 for d in diff)} / {sum(d>0 for d in diff)} | {hits:,.1f} |")


def timing(timed):
    yield "## Fixed time"
    yield ""
    yield "Two alternating passes per game, one thread, 100 ms hard limit. Each offer uses the decision board. Quiescence and total nodes include the interrupted iteration. Throughput uses the elapsed search time."
    yield ""
    yield "| Metric | Champion | Selective |"
    yield "|---|---:|---:|"
    for metric, measure in [
        ("Total nodes", lambda rs:sum(r["total"] for r in rs)),
        ("Quiescence %",lambda rs:100*sum(r["q"] for r in rs)/sum(r["total"] for r in rs)),
        ("Nodes/s",lambda rs:1e6*sum(r["total"] for r in rs)/sum(r["us"] for r in rs)),
        ("Mean depth",lambda rs:mean(r["depth"] for r in rs)),
        ("Median depth",lambda rs:median(r["depth"] for r in rs)),
        ("Mean ms",lambda rs:mean(r["us"] for r in rs)/1000)]:
        numbers = [measure([r[m] for r in timed]) for m in MODES]
        yield f"| {metric} | {numbers[0]:,.2f} | {numbers[1]:,.2f} |"
    ratios = [r["selective"]["total"]*r["base"]["us"]/(r["base"]["total"]*r["selective"]["us"]) for r in timed]
    yield ""
    yield f"Median paired throughput change {100*(median(ratios)-1):+.2f}%. Selective finished shallower in {sum(r['selective']['depth']<r['base']['depth'] for r in timed)} of {len(timed)} pairs."


def main():
    fixtures = {c["game"]:c for c in a.comp.load()}
    decisions = read("decisions.json")["rows"]
    sections = [decision_table(decisions, fixtures), evaluations(read("screen.json")["rows"], fixtures),
                costs(read("screen.json")["rows"]), timing(read("timing.json")["rows"]),
                details(decisions), controls(), evidence()]
    text = "# A2.5 paired measurements\n\n[Method and decision](assessment.md)\n\n"
    (OUT/"measurements.md").write_text(text+"\n\n".join("\n".join(s) for s in sections)+"\n")


if __name__ == "__main__":
    main()
