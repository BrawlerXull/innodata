# Innodata AI Hackathon 2026: Solution Strategy

**Deadline:** 6 Dec 2026, 11:59 PM IST (about 5.5 days from 1 Dec). Finale on 20 Dec in New Delhi.
**Submit:** a working solution, source code, setup instructions, sample outputs, validation evidence, and a short technical write-up.

**Judging weights**

| Criterion | Weight | What it means in practice |
|---|---|---|
| Working Implementation | 25% | Runs end to end with one command. Live demo. |
| Accuracy & Validation | 25% | Every ground-truth answer or test is *provably* correct. |
| Meaningful Variation | 20% | Tasks really differ (skills, difficulty), not just cosmetically. Show diversity metrics. |
| Originality & Engineering | 15% | Clean architecture, plugin generators, reproducibility, smart ideas. |
| Practical Impact & Clarity | 15% | Real model-eval findings, a clear report and dashboard. |

Both challenges are *evaluation-data factories*. That is Innodata's actual business: they sell AI training and eval data. Judges will reward something that looks like a production data pipeline: deterministic, verified, diverse, and with QA built in. A flashy app will count for less.

---

## Recommendation: Challenge 02, Visual Task Factory

Choose it unless the team is strongly backend- or DevOps-heavy.

- **Ground truth comes free.** We generate the image from known parameters, so the answer is known exactly. Accuracy and Validation (25%) becomes something we can prove.
- **Variation is easy to control and measure.** Every generator has difficulty knobs.
- **It is cheap and fast to run.** No sandboxed code execution, no Docker per task.
- **It demos well.** A gallery of where GPT, Claude, Gemini, and Qwen get things wrong, and difficulty curves, tells a strong story.

Challenge 01 is more impressive if it is done well, but it carries more risk in 5 days. Its plan is in the section after this one, in case you prefer it.

### Architecture

```
generators/ (plugins) ──► Task spec (JSON) ──► Validator ──► Dataset (JSONL + images, hashed)
     │ seed + params           │                   │                    │
     │                         │                   └─ rejects ambiguous / broken tasks
     ▼                         ▼
 render image          question templates            Eval harness ──► models (API/local)
                       + paraphrases                      │
                                                     Grader (exact / tolerance / enum)
                                                          ▼
                                             Report + Streamlit dashboard
```

**Task spec (one record per task)**
```json
{ "id": "bar_00042", "generator": "bar_chart", "seed": 42,
  "params": {"n_bars": 9, "value_gap": 0.03, "labels": true, "style": "dark"},
  "skill": ["chart_reading","comparison"], "difficulty": 3,
  "image": "images/bar_00042.png",
  "question": "Which category has the second-highest value?",
  "answer": "Delta", "answer_type": "enum", "tolerance": null,
  "verification": {"method": "svg_reparse", "passed": true} }
```

### Generators (aim for 6 to 8, each with 3 or more difficulty knobs)

1. **Charts** (bar, line, pie, scatter) with matplotlib or plotly. Questions: max/min, second-largest, value at X, trend, sums and differences, count of points above a threshold. Knobs: number of series, how close the values are, labels removed (so values must be read off the axis), log scale, legends that distract.
2. **Shape scenes** in PIL or SVG. Questions: count, colour, spatial relations (left of, inside), and odd-one-out. Knobs: object count, overlap, similar colours, rotation, clutter.
3. **Tables and documents rendered as images**: cell lookup, row filters, arithmetic across cells. Knobs: font size, skew, row count, merged cells.
4. **Clocks and gauges**: read the time or the dial value. Knobs: hands without numerals, similar hand lengths.
5. **Graphs, mazes, and grids**: is A connected to B, shortest path length, count the cells. Answers are computed with networkx.
6. **Text in the wild**: OCR on styled, rotated, or noisy text.
7. Stretch goal: **multi-hop composition**, for example "What is the difference between the tallest blue bar and the shortest red bar?"

### Validation: the 25% section and our main point of difference

1. **Ground truth by construction.** Answers come from the generator's parameters, never from an LLM.
2. **Independent re-verification.** A second code path re-derives the answer from the rendered artifact: parse the SVG, or analyse pixels and colour masks to count shapes. Both paths must agree, or the task is dropped. This is exactly what the problem means by "independently verified".
3. **Ambiguity filters.** Reject a task when values are too close to tell apart visually, labels overlap (check matplotlib text bounding boxes), objects are occluded beyond a threshold, or there is a tie for the maximum.
4. **Solvability check.** Run a strong model on a sample. Where it fails, a human spot-checks a small audit set, say 50 tasks, and we report the measured label error rate (target 0%).
5. **Determinism.** The same seed gives a byte-identical image and answer. Ship a dataset manifest with SHA256 hashes and a `verify.py` that regenerates and diffs it.

### Showing variation (20%)

- A **coverage matrix** of skill × difficulty × generator, shown as a heatmap.
- **Perceptual-hash dedup** of images and embedding-similarity dedup of questions. Report the near-duplicate rate.
- **Paraphrased question templates**, written by an LLM, then checked so each one still maps to the same answer type.
- **Difficulty calibration.** Show that model accuracy falls steadily as each knob rises. That proves the knobs measure real difficulty and are not cosmetic.

### Eval harness and impact (15%)

- Adapters for 3 or 4 models, for example Claude, GPT-4-class, Gemini, and an open model such as Qwen2-VL via Ollama or HF. Use the AI credits if they are provided.
- Ask for structured JSON output, then grade it: exact match, numeric tolerance, or normalised enum. An LLM judge is used only as a logged fallback.
- Cache every response to disk, so a re-run is free and reproducible.
- **Headline findings**, for example: "All models fail when bar labels are removed and values differ by under 5%" or "Counting accuracy collapses above 7 objects". Put these at the top of the README.
- Stretch goal: **adaptive hard-case mining.** Automatically search the parameter space for the settings where models fail, and generate a "hard set" from them.

### Tech stack
Python, PIL/matplotlib/svgwrite, networkx, pydantic for specs, Typer CLI (`factory generate --n 1000 --seed 7`, `factory eval --model claude`), Streamlit dashboard, pytest. Optional Docker for one-command setup.

---

## Alternative: Challenge 01, Coding Task Factory

**Core idea: SWE-style "fail-to-pass" tasks mined from a real repo.**

1. **Pick 1 or 2 small, well-tested Python repos**, or a demo shopping app we build ourselves to match their example.
2. **Generate tasks in two modes.**
   - *Reverse (more reliable):* take an existing function or feature, delete or mutate it, and have an LLM write a requirement from the diff and docstrings. The reference solution is the original code. The tests are the existing tests that cover it.
   - *Forward:* an LLM proposes a feature (for example, discount codes), then writes the requirements, the implementation, and new tests.
3. **Validate every task in a Docker sandbox.**
   - The tests **fail** on the base repo and **pass** with the reference solution (fail-to-pass).
   - The rest of the suite still passes (pass-to-pass).
   - **Mutation testing** (mutmut) on the reference: the tests must catch the mutants, which proves the tests are strong.
   - Run 3 times to reject flaky tests. The requirement text must not leak the solution, checked by LLM review and n-gram overlap.
4. **Variation:** task type (bug fix, feature, refactor), number of files touched, and difficulty, with embedding dedup.
5. **Eval:** run 2 or 3 models or agents on the tasks and report pass@1 by type and difficulty.

Risks: Docker and environment setup, slow test runs, and LLM-written tests that are weak. Mutation testing addresses the last one.

---

## 5-day plan (Visual Task Factory)

| Day | Goal |
|---|---|
| **1 Dec (today)** | Register the team. Set up the repo skeleton, task schema, and CLI. Build the bar-chart generator end to end: generate, validate, then eval with one model. |
| **2 Dec** | Add 3 more generators (shapes, tables, clocks). Build the independent verifier and ambiguity filters. Add determinism and the hash manifest. |
| **3 Dec** | Add generators 5 and 6. Add paraphrased questions. Build the multi-model harness with a cache. Generate about 1,000 to 2,000 tasks. |
| **4 Dec** | Run the full eval. Build the coverage, dedup, and difficulty-calibration analysis, and the Streamlit dashboard. |
| **5 Dec** | Human audit sample, README, technical write-up, sample outputs, 3-minute demo video. Hard-case mining if there is time. |
| **6 Dec** | Buffer and polish. Test the install on a clean machine. **Submit before evening, not at 11:59 PM.** |

**Team split (if 4 people):** (1) generators, (2) validator and QA, (3) eval harness and models, (4) dashboard, docs, and video.

## Submission checklist
- [ ] Repo with `README.md`: problem, architecture diagram, one-command setup, headline findings
- [ ] `factory generate` / `factory validate` / `factory eval` CLI
- [ ] Sample dataset (about 200 tasks plus images) and a full-run manifest with hashes
- [ ] Validation evidence: re-verification agreement rate, rejected-task stats, human audit results
- [ ] Variation evidence: coverage heatmap, dedup rate, difficulty-vs-accuracy curves
- [ ] Model results table and failure gallery
- [ ] 2-page technical explanation, plus a demo video
