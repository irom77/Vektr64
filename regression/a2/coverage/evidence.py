"""Render a compact, auditable matrix from the two passes."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from followup import FORKS
from freeze_defenses import HERE, OFF, a
from map_lines import HISTORY, board
from trace_defenses import BIN, BUDGET, trace
from trace_search import run


def read(name):
    return json.loads((HERE / f"{name}.json").read_text())


def san(pv):
    return board([]).variation_san([a.chess.Move.from_uci(m) for m in pv])


def label(root):
    return f"{san(root['pv'][:1])} {root['score']:+d}"


def render():
    lines = [
        "# A2.6B replay matrix",
        "",
        "Scores in centipawns for Black. The two result columns show the last completed iteration at 5M and the depth-16 result. Hits count distinct targets with completed move searches through depth 16. Reference rows count actual substitutions by distinct path. See the [methods](README.md) for group definitions.",
        "",
    ]
    for name, title in [
        ("results", "Initial matrix"),
        ("followup", "Expanded matrix and prefix controls"),
        ("ablation", "Smaller sets and timing controls"),
    ]:
        lines += [
            "## " + title,
            "",
            "| Group | Policy | First depth | Hits | 5M | Depth | Matched | Nodes at 16 | First continuation after 16.Nf3 |",
            "|---|---|---:|---:|---|---:|---|---:|---|",
        ]
        for r in read(name):
            fixed = r["fixed"]["root"]
            d = r["matched"]
            root = d["root"]
            seen = {e["key"] for e in d["events"] if not e["aborted"]}
            if r["policy"] == "reference":
                seen = {v[1] for v in d["references"]}
            keys = r["targets"]
            group = keys[0] if keys in (["reply"], ["Nf3"]) else r["group"]
            if name == "ablation":
                group = {5: "new", 13: "all"}.get(
                    len(keys), "primary + new" if "c4" in keys else "extra + new"
                )
            pv = root["pv"]
            continuation = (
                san(pv[:11]).split("16. Nf3 ")[-1]
                if pv[:6] == ["c6e5", "f4e5", "e8e5", "h2h4", "d8e7", "g5f3"] and len(pv) > 6
                else "—"
            )
            lines.append(
                f"| {group} | {r['policy']} | {r['first']} | {len(seen)}/{len(keys)} | {label(fixed)} | {fixed['depth']} | {label(root)} | {root['nodes']:,} | {continuation} |"
            )
        lines.append("")
    return "\n".join(lines)


def main():
    edges = dict(read("branches"))
    plain = run(OFF, HISTORY, BUDGET)
    with ThreadPoolExecutor(4) as pool:
        extra = dict(pool.map(lambda k: trace(k, plain, edges[k]["path"]), FORKS))
    (HERE / "more-traces.json").write_text(json.dumps(extra, indent=1) + "\n")
    (HERE / "matrix.md").write_text(render())
    inputs = [
        BIN,
        BIN.with_name("boundary"),
        OFF,
        a.NET,
        a.SF,
        HERE.parent / "quiescence" / "manifest.json",
    ]
    outputs = sorted(HERE.glob("*.json")) + [HERE / "positions.jsonl", HERE / "matrix.md"]
    manifest = dict(
        inputs={
            str(p.relative_to(Path.cwd()) if p.is_absolute() else p): a.digest(p) for p in inputs
        },
        evidence={p.name: a.digest(p) for p in outputs if p.name != "manifest.json"},
    )
    (HERE / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")


if __name__ == "__main__":
    main()
