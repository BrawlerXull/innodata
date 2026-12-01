"""Export a small, self-contained sample of a run (for sharing / submission) without the full image set."""
from __future__ import annotations

import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

from vtf.report import BASELINES
from vtf.util import read_jsonl, write_jsonl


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

    results = {p.stem: read_jsonl(p) for p in sorted((data / "results").glob("*.jsonl"))}
    for key, rows in results.items():  # every task a real model was evaluated on
        if key.split("-")[0] not in BASELINES:
            keep.update(r["id"] for r in rows)
    html = (data / "report" / "index.html").read_text() if (data / "report" / "index.html").exists() else ""
    keep.update(Path(m).stem for m in re.findall(r"\.\./images/([^'\"]+)", html))

    sub = [t for t in tasks if t["id"] in keep]
    write_jsonl(out / "tasks.jsonl", sub)
    for t in sub:
        shutil.copy2(data / t["image"], out / t["image"])

    (out / "results").mkdir()
    for key, rows in results.items():
        if key.split("-")[0] in BASELINES:
            rows = [r for r in rows if r["id"] in keep]
        write_jsonl(out / "results" / f"{key}.jsonl", rows)

    for name in ("manifest.json", "validation.json", "rejected.jsonl"):
        if (data / name).exists():
            shutil.copy2(data / name, out / name)
    if (data / "report").exists():
        shutil.copytree(data / "report", out / "report")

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
| `report/index.html` | HTML report for the **full run**: model results, accuracy by difficulty, validation evidence, variation metrics, failure galleries |
| `tasks.jsonl` + `images/` | {len(sub)} tasks: {per_cell} per generator per level, plus every task a model was evaluated on and every image the report shows ({', '.join(f'{g} {n}' for g, n in sorted(by_gen.items()))}) |
| `results/*.jsonl` | Per-task model results: gold answer, raw reply, parsed answer, correct, tool-call audit. Baselines are trimmed to the sampled tasks |
| `validation.json` | Full-run validation: pixel re-verification, image hashes, determinism check, rejection counts |
| `manifest.json` | Full-run manifest: config, environment, SHA-256 of `tasks.jsonl` and of every image |
| `rejected.jsonl` | Every rejected candidate in the full run, with its stage and reason |

Each task record holds the question, answer, answer type and tolerance, the scene parameters (the ground truth),
the render calibration, and the independent verification result (`verification.derived`, `verification.detail`).
""")
    print(f"exported {len(sub)} tasks to {out}")
    return out
