# Sample outputs

A self-contained sample of a full run (seed 7, 980 verified tasks).
Regenerate the full run with:

```bash
python -m vtf demo --out data/demo --n 980 --seed 7
```

| Path | Contents |
|---|---|
| `index.html`, `explore.html` | Results site: certificate-style summary and a task explorer with every model's answer (`assets/`, `data/tasks.json`); serve this folder as a static site (`vercel deploy samples`) |
| `play.html` | Playground: run any vision model (Anthropic, OpenAI, Gemini, any OpenAI-compatible endpoint, or the no-key oracle and random baselines) on these tasks from the browser, graded by `assets/grade.js` (a port of `vtf/grading.py`, checked against it in CI) and compared with the reference models on the same tasks |
| `public_tasks.jsonl` | The same tasks as a model sees them: question, answer type, choices and image, without the answer or scene parameters |
| `replay/<model>.jsonl` | Every reply the Claude models gave on the **full run** (raw text, hashes of the prompt and of the image's pixels, latency, cost). `vtf eval --replay samples/replay` re-grades them on a freshly regenerated dataset with no key and no model call, and exits 2 if any image or prompt differs |
| `failure_modes.json` | Every wrong answer in the full run with one cause assigned by code (`vtf diagnose`), plus the wire-crossing chance test |
| `report/index.html` | HTML report for the **full run**: model results, accuracy by difficulty, validation evidence, variation metrics, failure galleries |
| `tasks.jsonl` + `images/` | 317 tasks: 2 per generator per level, every task all models answered, every task any model got wrong, and every image the report shows (bar_chart 45, clock 52, crowd 54, graph 33, shapes 42, table 35, wires 56) |
| `results/*.jsonl` | Per-task model results: gold answer, raw reply, parsed answer, correct, tool-call audit. Controls (oracle, random, and `*-blind`: the same model with the image withheld) are trimmed to the sampled tasks |
| `validation.json` | Full-run validation: pixel re-verification, image hashes, determinism check, rejection counts |
| `manifest.json` | Full-run manifest: config, environment, SHA-256 of `tasks.jsonl` and of every image |
| `rejected.jsonl` | Every rejected candidate in the full run, with its stage and reason |
| `sweeps/*/` | Controlled experiments (`vtf sweep`): one knob varied, everything else fixed; `summary.json` and `sweep.png` |
| `gallery.png` | One example per generator and question family, with each model's answer (red = wrong) |
| `audit/index.html` | Human label audit: 50 random sampled tasks to mark Correct / Wrong / Ambiguous; download `audit.json`, then run `vtf audit-summary --file audit.json` |

Each task record holds the question, answer, answer type and tolerance, the scene parameters (the ground truth),
the render calibration, and the independent verification result (`verification.derived`, `verification.detail`).
