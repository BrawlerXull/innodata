# Sample outputs

A self-contained sample of a full run (seed 7, 980 verified tasks).
Regenerate the full run with:

```bash
python -m vtf demo --out data/demo --n 980 --seed 7
```

| Path | Contents |
|---|---|
| `index.html`, `explore.html` | Results site: certificate-style summary and a task explorer with every model's answer (`assets/`, `data/tasks.json`); serve this folder as a static site (`vercel deploy samples`) |
| `report/index.html` | HTML report for the **full run**: model results, accuracy by difficulty, validation evidence, variation metrics, failure galleries |
| `tasks.jsonl` + `images/` | 317 tasks: 2 per generator per level, every task all models answered, every task any model got wrong, and every image the report shows (bar_chart 45, clock 52, crowd 54, graph 33, shapes 42, table 35, wires 56) |
| `results/*.jsonl` | Per-task model results: gold answer, raw reply, parsed answer, correct, tool-call audit. Baselines are trimmed to the sampled tasks |
| `validation.json` | Full-run validation: pixel re-verification, image hashes, determinism check, rejection counts |
| `manifest.json` | Full-run manifest: config, environment, SHA-256 of `tasks.jsonl` and of every image |
| `rejected.jsonl` | Every rejected candidate in the full run, with its stage and reason |
| `sweeps/*/` | Controlled experiments (`vtf sweep`): one knob varied, everything else fixed; `summary.json` and `sweep.png` |
| `gallery.png` | One example per generator and question family, with each model's answer (red = wrong) |
| `audit/index.html` | Human label audit: 50 random sampled tasks to mark Correct / Wrong / Ambiguous; download `audit.json`, then run `vtf audit-summary --file audit.json` |

Each task record holds the question, answer, answer type and tolerance, the scene parameters (the ground truth),
the render calibration, and the independent verification result (`verification.derived`, `verification.detail`).
