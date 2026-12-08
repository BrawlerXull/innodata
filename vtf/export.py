"""Export a small, self-contained sample of a run (for sharing / submission) without the full image set."""
from __future__ import annotations

import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

from vtf.report import is_control
from vtf.util import read_jsonl, read_results, write_jsonl


def make_gallery(data: Path, tasks: list[dict], results: dict, path: Path, cols: int = 4) -> None:
    """One captioned tile per generator/question family (hardest level first), with model answers if any."""
    import textwrap

    from PIL import Image, ImageDraw

    from vtf.stats import family
    from vtf.util import font

    real = {k: {r["id"]: r for r in v} for k, v in results.items() if not is_control(k)}
    picks, seen = [], set()
    evaluated = {i for m in real.values() for i in m}
    wrong = {i for m in real.values() for i, r in m.items() if not r["correct"]}
    # prefer: a model got it wrong > a model answered it > hardest level
    for t in sorted(tasks, key=lambda t: (t["id"] not in wrong, t["id"] not in evaluated, -t["difficulty"], t["id"])):
        key = (t["generator"], family(t))
        if key not in seen:
            seen.add(key)
            picks.append(t)
    picks.sort(key=lambda t: (t["generator"], family(t)))
    tile, cap = 330, 150
    rows = -(-len(picks) // cols)
    sheet = Image.new("RGB", (cols * tile, rows * (tile + cap)), (255, 255, 255))
    dr = ImageDraw.Draw(sheet)
    f, fb = font(12), font(12, bold=True)
    for i, t in enumerate(picks):
        x, y = (i % cols) * tile, (i // cols) * (tile + cap)
        im = Image.open(data / t["image"]).convert("RGB")
        im.thumbnail((tile - 10, tile - 10))
        sheet.paste(im, (x + (tile - im.width) // 2, y + 5))
        ty = y + tile
        dr.text((x + 8, ty), f"{t['generator']} · L{t['difficulty']} · {family(t)}", font=fb, fill=(40, 60, 140))
        ty += 17
        for line in textwrap.wrap(t["question"], 48)[:4]:
            dr.text((x + 8, ty), line, font=f, fill=(20, 20, 20))
            ty += 15
        dr.text((x + 8, ty), f"answer: {t['answer']}", font=fb, fill=(20, 120, 50))
        ty += 15
        for k, m in sorted(real.items()):
            if t["id"] in m:
                r = m[t["id"]]
                dr.text((x + 8, ty), f"{k}: {r['pred']}", font=f, fill=(20, 120, 50) if r["correct"] else (190, 40, 40))
                ty += 15
    sheet.save(path, optimize=True)


def export_samples(data_dir: str, out_dir: str, per_cell: int = 2) -> Path:
    data, out = Path(data_dir), Path(out_dir)
    if out.exists():
        shutil.rmtree(out)
    (out / "images").mkdir(parents=True)
    tasks = read_jsonl(data / "tasks.jsonl")

    keep: set[str] = set()
    cells = defaultdict(list)
    for t in tasks:
        cells[(t["generator"], t["difficulty"])].append(t["id"])
    for ids in cells.values():
        keep.update(sorted(ids)[:per_cell])

    results = {p.stem: read_results(p) for p in sorted((data / "results").glob("*.jsonl"))}
    real = {k: v for k, v in results.items() if not is_control(k)}
    if real:  # tasks every real model answered (the paired-comparison set), plus every task any model got wrong
        shared = set.intersection(*({r["id"] for r in rows} for rows in real.values()))
        keep.update(shared)
        keep.update(r["id"] for rows in real.values() for r in rows if not r["correct"])
    html = (data / "report" / "index.html").read_text() if (data / "report" / "index.html").exists() else ""
    keep.update(Path(m).stem for m in re.findall(r"\.\./images/([^'\"]+)", html))

    sub = [t for t in tasks if t["id"] in keep]
    write_jsonl(out / "tasks.jsonl", sub)
    from vtf.factory import public_view

    write_jsonl(out / "public_tasks.jsonl", [public_view(t) for t in sub])
    for t in sub:
        shutil.copy2(data / t["image"], out / t["image"])

    (out / "results").mkdir()
    for key, rows in results.items():
        if is_control(key):
            rows = [r for r in rows if r["id"] in keep]
        write_jsonl(out / "results" / f"{key}.jsonl", rows)

    from vtf.evaluate import build_replay

    build_replay(str(data), str(out / "replay"))  # every real reply on the full run, for keyless `vtf eval --replay`

    for name in ("manifest.json", "validation.json", "rejected.jsonl"):
        if (data / name).exists():
            shutil.copy2(data / name, out / name)
    if (data / "report").exists():
        shutil.copytree(data / "report", out / "report")
    sweeps = data.parent / "sweeps"  # controlled experiments run with `vtf sweep` next to the dataset
    if sweeps.exists():
        for sw in sorted(p for p in sweeps.iterdir() if (p / "summary.json").exists()):
            (out / "sweeps" / sw.name).mkdir(parents=True, exist_ok=True)
            for f in ("summary.json", "sweep.png"):
                if (sw / f).exists():
                    shutil.copy2(sw / f, out / "sweeps" / sw.name / f)

    from vtf.diagnose import diagnose

    diagnose(str(data), str(out / "failure_modes.json"), quiet=True)  # full run: every wrong answer, attributed
    make_gallery(data, sub, results, out / "gallery.png")
    from vtf.audit import build_audit

    build_audit(str(out), n=50, seed=0)
    from vtf.site import write_site

    write_site(out)
    manifest = json.loads((data / "manifest.json").read_text())
    by_gen = defaultdict(int)
    for t in sub:
        by_gen[t["generator"]] += 1
    (out / "README.md").write_text(f"""# Sample outputs

A self-contained sample of a full run (seed {manifest['config']['seed']}, {manifest['counts']['tasks']} verified tasks).
Regenerate the full run with:

```bash
python -m vtf demo --out data/demo --n {manifest['config']['n']} --seed {manifest['config']['seed']}
```

| Path | Contents |
|---|---|
| `index.html`, `explore.html` | Results site: certificate-style summary and a task explorer with every model's answer (`assets/`, `data/tasks.json`); serve this folder as a static site (`vercel deploy samples`) |
| `play.html` | Playground: run any vision model (Anthropic, OpenAI, Gemini, any OpenAI-compatible endpoint, or the no-key oracle and random baselines) on these tasks from the browser, graded by `assets/grade.js` (a port of `vtf/grading.py`, checked against it in CI) and compared with the reference models on the same tasks |
| `public_tasks.jsonl` | The same tasks as a model sees them: question, answer type, choices and image, without the answer or scene parameters |
| `replay/<model>.jsonl` | Every reply the Claude models gave on the **full run** (raw text, hashes of the prompt and of the image's pixels, latency, cost). `vtf eval --replay samples/replay` re-grades them on a freshly regenerated dataset with no key and no model call, and exits 2 if any image or prompt differs |
| `failure_modes.json` | Every wrong answer in the full run with one cause assigned by code (`vtf diagnose`), plus the wire-crossing chance test |
| `report/index.html` | HTML report for the **full run**: model results, accuracy by difficulty, validation evidence, variation metrics, failure galleries |
| `tasks.jsonl` + `images/` | {len(sub)} tasks: {per_cell} per generator per level, every task all models answered, every task any model got wrong, and every image the report shows ({', '.join(f'{g} {n}' for g, n in sorted(by_gen.items()))}) |
| `results/*.jsonl` | Per-task model results: gold answer, raw reply, parsed answer, correct, tool-call audit. Controls (oracle, random, and `*-blind`: the same model with the image withheld) are trimmed to the sampled tasks |
| `validation.json` | Full-run validation: pixel re-verification, image hashes, determinism check, rejection counts |
| `manifest.json` | Full-run manifest: config, environment, SHA-256 of `tasks.jsonl` and of every image |
| `rejected.jsonl` | Every rejected candidate in the full run, with its stage and reason |
| `sweeps/*/` | Controlled experiments (`vtf sweep`): one knob varied, everything else fixed; `summary.json` and `sweep.png` |
| `gallery.png` | One example per generator and question family, with each model's answer (red = wrong) |
| `audit/index.html` | Human label audit: 50 random sampled tasks to mark Correct / Wrong / Ambiguous; download `audit.json`, then run `vtf audit-summary --file audit.json` |

Each task record holds the question, answer, answer type and tolerance, the scene parameters (the ground truth),
the render calibration, and the independent verification result (`verification.derived`, `verification.detail`).
""")
    print(f"exported {len(sub)} tasks to {out}")
    return out
