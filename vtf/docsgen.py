"""Generate the results tables in README.md / docs/TECHNICAL.md straight from the data.

Sections live between markers such as `<!-- BEGIN:results-families -->` and `<!-- END:results-families -->`,
so the numbers in the docs can never drift from the results files.
"""
from __future__ import annotations

import json
import re
from itertools import combinations
from pathlib import Path

from vtf.report import BASELINES
from vtf.stats import FAMILIES, family, mcnemar_exact, wilson
from vtf.util import read_jsonl


def pretty(model_id: str) -> str:
    """claude-opus-5-5 -> Claude Opus 5.5"""
    m = re.match(r"claude-([a-z]+)-(\d+)-(\d+)", model_id or "")
    return f"Claude {m.group(1).capitalize()} {m.group(2)}.{m.group(3)}" if m else (model_id or "?")


def acc_cell(k: int, n: int, bold: bool = False) -> str:
    if not n:
        return "–"
    lo, hi = wilson(k, n)
    s = f"{k / n:.0%} [{lo * 100:.0f}–{hi * 100:.0f}] (n={n})"
    return f"**{s}**" if bold else s


def _model_name(rows: list[dict], key: str) -> str:
    for r in rows:
        ms = (r.get("meta") or {}).get("models")
        if ms:
            return pretty(ms[0])
    return key


def load_results(data: Path) -> dict[str, list[dict]]:
    return {p.stem: read_jsonl(p) for p in sorted((data / "results").glob("*.jsonl"))
            if p.stem.split("-")[0] not in BASELINES and not p.stem.endswith("-reason")}


def families_table(data: Path) -> str:
    tasks = {t["id"]: t for t in read_jsonl(data / "tasks.jsonl")}
    res = load_results(data)
    order = sorted(res, key=lambda k: -sum(r["correct"] for r in res[k]) / max(1, len(res[k])))
    names = {k: _model_name(res[k], k) for k in order}
    lines = ["| Question family | " + " | ".join(names[k] for k in order) + " |", "|---" * (len(order) + 1) + "|"]
    for fam in ["standard"] + list(FAMILIES):
        cells = []
        for k in order:
            rows = [r for r in res[k] if family(tasks[r["id"]]) == fam]
            cells.append(acc_cell(sum(r["correct"] for r in rows), len(rows)))
        label = "Standard (original question types, all levels)" if fam == "standard" else fam.capitalize()
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines.append("| **Overall** | " + " | ".join(acc_cell(sum(r["correct"] for r in res[k]), len(res[k]), True) for k in order) + " |")
    return "\n".join(lines)


def paired_table(data: Path) -> str:
    res = load_results(data)
    lines = ["| Comparison (shared tasks) | n | only first right | only second right | exact McNemar p |", "|---|---|---|---|---|"]
    for a, b in combinations(sorted(res), 2):
        A = {r["id"]: r["correct"] for r in res[a]}
        B = {r["id"]: r["correct"] for r in res[b]}
        shared = set(A) & set(B)
        if not shared:
            continue
        # put the stronger model first
        if sum(A[i] for i in shared) < sum(B[i] for i in shared):
            a, b, A, B = b, a, B, A
        b10 = sum(A[i] and not B[i] for i in shared)
        b01 = sum(B[i] and not A[i] for i in shared)
        lines.append(f"| {_model_name(res[a], a)} vs {_model_name(res[b], b)} | {len(shared)} | {b10} | {b01} | "
                     f"{mcnemar_exact(b10, b01):.2g} |")
    return "\n".join(lines)


def sweep_table(sweep_dir: Path) -> str:
    s = json.loads((sweep_dir / "summary.json").read_text())
    keys = []
    for p in s["points"]:
        for k in p["models"]:
            if k not in keys:
                keys.append(k)
    names = {}
    for p in s["points"]:
        for k, m in p["models"].items():
            names.setdefault(k, pretty(m["name"].split(" ")[0]) + (" (step by step)" if k.endswith("-reason") else ""))
    lines = [f"| {s['param']} | " + " | ".join(names[k] for k in keys) + " |", "|---" * (len(keys) + 1) + "|"]
    for p in s["points"]:
        lines.append(f"| {p['value']} | " + " | ".join(
            (f"{p['models'][k]['accuracy']:.0%}" if k in p["models"] else "–") for k in keys) + " |")
    bds = [bd for bd in s.get("boundaries", []) if bd.get("status") == "bracketed"]
    if bds:
        lines.append("")
    for bd in bds:
        lines.append(f"- 50% crossing for {pretty(str(bd['model']).split(' ')[0])}: between {bd['last_at_or_above']} "
                     f"and {bd['first_below']} (adaptive bisection, {bd['n_per']} scenes per point)")
    return "\n".join(lines)


def render_sections(data: Path) -> dict[str, str]:
    out = {"results-families": families_table(data), "results-paired": paired_table(data)}
    sweeps = data.parent / "sweeps"
    for name in ("crowd_n", "crowd_reason", "wires_n"):
        if (sweeps / name / "summary.json").exists():
            out[f"sweep-{name}"] = sweep_table(sweeps / name)
    return out


def update_docs(data_dir: str, files=("README.md", "docs/TECHNICAL.md")) -> list[str]:
    sections = render_sections(Path(data_dir))
    touched = []
    for f in files:
        p = Path(f)
        if not p.exists():
            continue
        text = p.read_text()
        new = text
        for name, body in sections.items():
            pat = re.compile(rf"(<!-- BEGIN:{re.escape(name)} -->\n).*?(\n<!-- END:{re.escape(name)} -->)", re.S)
            new = pat.sub(lambda m, body=body: m.group(1) + body + m.group(2), new)
        if new != text:
            p.write_text(new)
            touched.append(f)
    print(f"updated generated sections in: {', '.join(touched) or 'nothing'}")
    return touched
