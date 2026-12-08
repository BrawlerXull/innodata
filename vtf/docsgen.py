"""Generate the results tables in README.md / docs/TECHNICAL.md straight from the data.

Sections live between markers such as `<!-- BEGIN:results-families -->` and `<!-- END:results-families -->`,
so the numbers in the docs can never drift from the results files.
"""
from __future__ import annotations

import json
import re
from itertools import combinations
from pathlib import Path

from vtf.report import is_control
from vtf.stats import FAMILIES, family, mcnemar_exact, wilson
from vtf.util import read_jsonl, read_results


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
    from vtf.stats import primary_model

    m = primary_model(rows)
    return pretty(m) if m else key


def load_results(data: Path) -> dict[str, list[dict]]:
    return {p.stem: read_results(p) for p in sorted((data / "results").glob("*.jsonl"))
            if not is_control(p.stem) and not p.stem.endswith("-reason")}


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
    wide = s.get("n_per", 0) >= 20  # enough scenes per value for intervals to be informative
    for p in s["points"]:
        cells = []
        for k in keys:
            m = p["models"].get(k)
            cells.append("–" if not m else (acc_cell(m["correct"], m["n"]) if wide else f"{m['accuracy']:.0%}"))
        lines.append(f"| {p['value']} | " + " | ".join(cells) + " |")
    bds = [bd for bd in s.get("boundaries", []) if bd.get("status") == "bracketed"]
    if bds:
        lines.append("")
    for bd in bds:
        lines.append(f"- 50% crossing for {pretty(str(bd['model']).split(' ')[0])}: between {bd['last_at_or_above']} "
                     f"and {bd['first_below']} (adaptive bisection, {bd['n_per']} scenes per point)")
    return "\n".join(lines)


def _sweep_rows(sweep_dir: Path, value, key: str) -> dict[str, dict]:
    f = sweep_dir / f"n={value}" / "results" / f"{key}.jsonl"
    return {r["id"]: r for r in read_results(f)} if f.exists() else {}


def prompt_style_table(sweep_dir: Path) -> str:
    """direct vs step-by-step on identical scenes: accuracy, answers fixed/broken, paired McNemar p."""
    s = json.loads((sweep_dir / "summary.json").read_text())
    vals = [p["value"] for p in s["points"]]
    keys = sorted({k for p in s["points"] for k in p["models"] if not k.endswith("-reason")})
    lines = ["| Model | Direct | Step by step | Fixed / broken by step-by-step | McNemar p |", "|---|---|---|---|---|"]
    for k in keys:
        d, r, name = {}, {}, k
        for v in vals:
            dv, rv = _sweep_rows(sweep_dir, v, k), _sweep_rows(sweep_dir, v, k + "-reason")
            d.update({f"{v}/{i}": x["correct"] for i, x in dv.items()})
            r.update({f"{v}/{i}": x["correct"] for i, x in rv.items()})
            name = _model_name(list(dv.values()), k) if dv else name
        shared = set(d) & set(r)
        if not shared:
            continue
        fixed = sum(r[i] and not d[i] for i in shared)
        broken = sum(d[i] and not r[i] for i in shared)
        lines.append(f"| {name} | {acc_cell(sum(d[i] for i in shared), len(shared))} | "
                     f"{acc_cell(sum(r[i] for i in shared), len(shared))} | {fixed} / {broken} | {mcnemar_exact(fixed, broken):.2g} |")
    return "\n".join(lines)


def count_stats_table(sweep_dir: Path, split: int = 100) -> str:
    """Accuracy below vs at/above `split` objects, and the direction of wrong counts (sign tests)."""
    from vtf.stats import fisher_exact

    s = json.loads((sweep_dir / "summary.json").read_text())
    vals = [p["value"] for p in s["points"]]
    keys = sorted({k for p in s["points"] for k in p["models"]})
    lines = [f"| Model | < {split} objects | ≥ {split} objects | Fisher p | totals over / under | subsets over / under |",
             "|---|---|---|---|---|---|"]
    for k in keys:
        lo, hi, name = [], [], k
        tot_o = tot_u = sub_o = sub_u = 0
        for v in vals:
            rows = _sweep_rows(sweep_dir, v, k)
            tasks = {t["id"]: t for t in read_jsonl(sweep_dir / f"n={v}" / "tasks.jsonl")}
            name = _model_name(list(rows.values()), k) if rows else name
            (lo if v < split else hi).extend(x["correct"] for x in rows.values())
            if v >= split:
                for i, x in rows.items():
                    if x["correct"] or not isinstance(x["pred"], (int, float)):
                        continue
                    over = x["pred"] > x["gold"]
                    if tasks[i]["qtype"] == "total":
                        tot_o, tot_u = tot_o + over, tot_u + (not over)
                    else:
                        sub_o, sub_u = sub_o + over, sub_u + (not over)
        p_split = fisher_exact(sum(lo), len(lo), sum(hi), len(hi))
        lines.append(f"| {name} | {acc_cell(sum(lo), len(lo))} | {acc_cell(sum(hi), len(hi))} | {p_split:.1g} | "
                     f"{tot_o} / {tot_u} (p = {mcnemar_exact(tot_o, tot_u):.2g}) | "
                     f"{sub_o} / {sub_u} (p = {mcnemar_exact(sub_o, sub_u):.2g}) |")
    return "\n".join(lines)


def validation_table(data: Path) -> str:
    v = json.loads((data / "validation.json").read_text())
    m = json.loads((data / "manifest.json").read_text())
    var_p = data / "report" / "variation.json"
    var = json.loads(var_p.read_text()) if var_p.exists() else {}
    tasks = read_jsonl(data / "tasks.jsonl")
    rnd = read_jsonl(data / "results" / "random.jsonl") if (data / "results" / "random.jsonl").exists() else []
    orc = read_jsonl(data / "results" / "oracle.jsonl") if (data / "results" / "oracle.jsonl").exists() else []
    n, rej = v["tasks"], v["rejected_candidates"]
    stages = ", ".join(f"{k.replace('_', ' ')} {c}" for k, c in sorted(v["rejected_by_stage"].items(), key=lambda kv: -kv[1]))
    rows = [
        ("Re-verification from pixels", f"**{round(v['reverification_pass_rate'] * n)}/{n} ({v['reverification_pass_rate']:.0%})**"),
        ("Determinism (slots regenerated from `seed`, `slot`)",
         f"**{len(v['determinism_failures'])} failures** in {v['determinism_checked']}: identical pixels, "
         f"{v.get('determinism_byte_identical', v['determinism_checked'] - len(v['determinism_failures']))} also byte-identical"),
        ("Rejected candidates", f"{rej}, {rej / (n + rej):.0%} of all candidates ({stages})"),
        ("Unique images", f"{len({t['image_sha256'] for t in tasks})} / {n}"
         + (f", near-duplicate rate (dHash ≤ 3 bits) {var['near_duplicate_rate']:.2%}" if var else "")),
        ("Coverage", f"{len(m['config']['generators'])} generators, {len(var.get('skills_covered', []))} skills, "
                     f"{len({(t['generator'], t['qtype']) for t in tasks})} question types"
         + (f"; question-type balance (normalised entropy) ≥ {min(var['qtype_balance_entropy'].values()):.2f}" if var else "")),
    ]
    if var.get("bool_true_fraction") is not None:
        rows.append(("Boolean answers that are true", f"{var['bool_true_fraction']:.1%}"))
    if orc and rnd:
        rows.append(("Oracle through the grader / random baseline",
                     f"{sum(r['correct'] for r in orc) / len(orc):.0%} / {sum(r['correct'] for r in rnd) / len(rnd):.1%}"))
    return "| Check | Result |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in rows)


ANSWER_KINDS = [("bool", "Yes / no"), ("enum", "Pick a label"), ("int", "Count or integer"), ("float", "Read a value"),
                ("time", "Clock time")]


def leaderboard_table(data: Path) -> str:
    """Every model and control on the main set, best first: real models, then controls (blind, random, oracle)."""
    tasks = {t["id"]: t for t in read_jsonl(data / "tasks.jsonl")}
    rows = []
    for p in sorted((data / "results").glob("*.jsonl")):
        if p.stem.endswith("-reason"):
            continue
        rs = [r for r in read_results(p) if r["id"] in tasks]
        if not rs:
            continue
        k, n = sum(r["correct"] for r in rs), len(rs)
        name = _model_name(rs, p.stem) if not p.stem.startswith(("oracle", "random")) else p.stem
        if p.stem.endswith("-blind"):
            kind, name = "control: same model, image withheld", name + ", no image"
        elif p.stem == "oracle":
            kind, name = "control: the verified answer, through the grader", "Oracle"
        elif p.stem == "random":
            kind, name = "control: guesses from the answer type only", "Random guesser"
        else:
            kind = "model (Claude Code)"
        rows.append((is_control(p.stem), -k / n, name, kind, acc_cell(k, n, not is_control(p.stem))))
    rows.sort()
    return ("| Model | What it is | Accuracy [95% CI] (n) |\n|---|---|---|\n"
            + "\n".join(f"| {name} | {kind} | {cell} |" for _, _, name, kind, cell in rows))


def controls_table(data: Path) -> str:
    """Accuracy by answer kind for the blind controls next to the random guesser: what the text alone gives away."""
    tasks = {t["id"]: t for t in read_jsonl(data / "tasks.jsonl")}
    keys = [p.stem for p in sorted((data / "results").glob("*-blind.jsonl"))] + ["random"]
    res = {k: [r for r in read_results(data / "results" / f"{k}.jsonl") if r["id"] in tasks and r.get("error") is None]
           for k in keys if (data / "results" / f"{k}.jsonl").exists()}
    if not any(k.endswith("-blind") for k in res):
        return "_No blind control has been run yet: `vtf eval --blind ...`._"
    names = {k: (_model_name(res[k], k) + ", no image") if k.endswith("-blind") else "Random guesser" for k in res}
    head = "| Answer kind | " + " | ".join(names[k] for k in res) + " |\n" + "|---" * (len(res) + 1) + "|"
    lines = [head]
    for at, label in ANSWER_KINDS:
        cells = []
        for k in res:
            rs = [r for r in res[k] if tasks[r["id"]]["answer_type"] == at]
            cells.append(acc_cell(sum(r["correct"] for r in rs), len(rs)))
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines.append("| **All** | " + " | ".join(acc_cell(sum(r["correct"] for r in res[k]), len(res[k]), True) for k in res) + " |")
    return "\n".join(lines)


def failure_modes_table(data: Path) -> str:
    from vtf.diagnose import MODES, diagnose

    d = diagnose(str(data), quiet=True)
    keys = sorted(d, key=lambda k: d[k]["wrong"] / max(1, d[k]["answered"]))
    keys = [k for k in keys if not k.endswith("-blind") and not k.endswith("-reason")]
    names = {k: _model_name(read_results(data / "results" / f"{k}.jsonl"), k) for k in keys}
    modes = sorted({m for k in keys for m in d[k]["modes"]}, key=lambda m: (-sum(d[k]["modes"].get(m, 0) for k in keys), m))
    lines = ["| Failure mode (assigned by code) | " + " | ".join(names[k] for k in keys) + " |",
             "|---" * (len(keys) + 1) + "|"]
    for m in modes:
        lines.append(f"| `{m}`: {MODES[m]} | " + " | ".join(str(d[k]["modes"].get(m, 0) or "·") for k in keys) + " |")
    lines.append("| **Wrong answers** | " + " | ".join(f"**{d[k]['wrong']}** of {d[k]['answered']}" for k in keys) + " |")
    notes = []
    for k in keys:
        c = d[k].get("crossing_test")
        if c and c["wrong_traces"] >= 5:
            notes.append(f"- {names[k]}: {c['jumped_at_crossing']} of {c['wrong_traces']} wrong wire traces ended on a wire that "
                         f"crosses the asked one, against {c['expected_by_chance']} expected if the wrong terminal were random "
                         f"(exact p = {c['p_value']:.2g}).")
    return "\n".join(lines) + ("\n\n" + "\n".join(notes) if notes else "")


def render_sections(data: Path) -> dict[str, str]:
    out = {"results-families": families_table(data), "results-paired": paired_table(data),
           "results-leaderboard": leaderboard_table(data), "results-controls": controls_table(data),
           "results-failure-modes": failure_modes_table(data)}
    if (data / "validation.json").exists() and (data / "manifest.json").exists():  # only after `vtf validate`
        out["results-validation"] = validation_table(data)
    sweeps = data.parent / "sweeps"
    for sd in sorted(sweeps.iterdir()) if sweeps.exists() else []:  # every sweep folder gets a table
        if (sd / "summary.json").exists():
            out[f"sweep-{sd.name}"] = sweep_table(sd)
    if (sweeps / "crowd_n" / "summary.json").exists():
        out["sweep-crowd_n-stats"] = count_stats_table(sweeps / "crowd_n")
    if (sweeps / "crowd_reason" / "summary.json").exists():
        out["sweep-crowd_reason-summary"] = prompt_style_table(sweeps / "crowd_reason")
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
            # the body between the markers may be empty (a freshly added section) or any number of lines
            pat = re.compile(rf"(<!-- BEGIN:{re.escape(name)} -->\n)(?:.*?\n)?(<!-- END:{re.escape(name)} -->)", re.S)
            new = pat.sub(lambda m, body=body: m.group(1) + body + "\n" + m.group(2), new)
        if new != text:
            p.write_text(new)
            touched.append(f)
    print(f"updated generated sections in: {', '.join(touched) or 'nothing'}")
    return touched
