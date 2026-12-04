# Visual Task Factory

A reusable pipeline that **generates synthetic images and visual questions with independently verified answers**, then uses them to measure where multimodal AI models succeed or struggle. Built for Challenge 02 of the Innodata AI Hackathon 2026.

```
sample params ─► render PNG ─► ask question ─► ambiguity filter ─► verify answer from pixels ─► keep
 (seeded RNG)                 (answer comes    (could a human      (2nd, independent code path;
                               from params)     answer it?)         must agree with the params)
```

**Contents:** [Key findings](#key-findings) · [Sample outputs](#sample-outputs) · [Quick start](#quick-start) · [Generators](#generators) · [Ambiguity filters](#ambiguity-filters) · [Results](#results-reference-run-980-tasks--7-generators--7-levels--20-seed-7) · [Experiments](#controlled-experiments-vtf-sweep-vtf-boundary) · [Engineering](#engineering-notes) · [Write-up](docs/TECHNICAL.md) · [Evidence by judging criterion](docs/JUDGING.md) · [Demo script](docs/DEMO.md)

## Key findings

| | |
|---|---|
| **Labels you can trust** | 980/980 tasks re-derived from pixels by a second, independent code path; 0 determinism failures; 316 ambiguous candidates rejected with logged reasons |
| **Where models fail** | Counting is the clearest weak spot. Claude Haiku 5.5 degrades from **about 100 objects** and falls below 50% by **about 150**; Claude Opus 5.5 holds out to **about 215** |
| **How they fail** | In large scenes Opus misses by only a few (relative error ≤ 2.5% from 100 objects up). Haiku over-counts totals but **under-counts colour/kind subsets** (23 under vs 8 over, sign test p = 0.01): it drops members of the set it is filtering for |
| **What matters less than expected** | Number of tangled wires: 3 vs 9 wires barely changes accuracy once ambiguous crossings are filtered. Failures cluster at sharp bends next to another wire |
| **What does not help** | Asking for step-by-step, region-by-region counting: Haiku 38% → 40%, Opus 69% → 75% at 100–225 objects, neither significant |
| **What does not fool them** | Truncated chart axes that exaggerate ratios up to 11.7×: Haiku 99% (normal axis) vs 100% (truncated) over 100 charts per arm; Opus 20/20 on both in a smaller run |
| **Overall** | Opus 99% [97–100] vs Haiku 92% [89–95]; on shared tasks Opus right/Haiku wrong 17 times, never the reverse (p = 2×10⁻⁵) |
| **Failures audited** | Five apparent model failures were really dataset ambiguities (swappable clock hands, coloured clutter, wire junctions, wire near-touches, and rotated squares that read as "diamonds"). Each is now filtered and covered by a regression test |

## Sample outputs

[`samples/`](samples/) holds outputs from the full 980-task run, so nothing needs to be run to see them. [`samples/gallery.png`](samples/gallery.png) shows one example per question family with each model's answer, and [docs/TECHNICAL.md](docs/TECHNICAL.md) is the technical write-up. [docs/DEMO.md](docs/DEMO.md) is a 3-minute demo script with commands.

- [`samples/report/index.html`](samples/report/index.html): the report, with model results, accuracy by difficulty, validation evidence, variation metrics and failure galleries.
- `validation.json`, `manifest.json` and `rejected.jsonl`: the full-run evidence.
- `results/`: per-task model answers.
- `tasks.jsonl` and `images/`: 367 tasks, which is every evaluated task plus 2 per generator per level.
- `audit/index.html`: a human label audit. Open it from a local server (`python -m http.server` inside `samples/`), mark 50 tasks, download `audit.json`, and run `vtf audit-summary`. See [`samples/README.md`](samples/README.md).

## Quick start

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e ".[claude,dev]"
```

```bash
.venv/bin/vtf demo --out data/demo --n 980
```

The package installs a `vtf` command, and `python -m vtf` works the same way. Docker is also supported; the Dockerfile wasn't built on the development machine:

```bash
docker build -t vtf . && docker run -v "$PWD/data:/app/data" vtf
```

On every push, CI runs `ruff` lint, the test suite, and a 70-task smoke run that must re-verify 100% with no determinism failures (`.github/workflows/tests.yml`).

`demo` runs offline (no API keys). It generates 980 tasks (7 generators × 7 levels × 20), validates them, runs the oracle and random baselines, and writes `data/demo/report/index.html`.

To evaluate Claude **without an API key**, using your local Claude Code login:

```bash
.venv/bin/python -m vtf eval --data data/demo --model claude-code --per-qtype 4 --difficulties 5,6,7 --workers 6
```

`--per-cell N` evaluates the first N tasks of each generator × level cell, and `--per-qtype N` the N hardest tasks of each question type. `--qtypes`, `--generators` and `--difficulties` filter further. Summaries include 95% Wilson intervals. Results from several filtered runs accumulate in one results file.

Each image is copied alone into an empty temp folder, which is where `claude -p` runs, and only the `Read` tool is allowed, so the model cannot see the answers. Every tool call is logged, and any file read other than the image turns the answer into an error, so a leak can't pass silently. Add `--model-id haiku` or `--model-id sonnet` to pick a model. These answers come from Claude inside the Claude Code harness, not from a bare API call.

Or with an API key:

```bash
export ANTHROPIC_API_KEY=...
.venv/bin/python -m vtf eval --data data/demo --model claude --effort low --limit 100
.venv/bin/python -m vtf report --data data/demo
```

| Command | What it does |
|---|---|
| `generate --out DIR --n N --seed S [--generators a,b]` | Build a verified dataset: `tasks.jsonl`, `images/`, `rejected.jsonl`, `manifest.json` |
| `validate --data DIR` | Re-verify every task from its PNG, check image hashes, and regenerate a sample to prove byte-level determinism |
| `eval --data DIR --model {oracle,random,claude-code,claude,openai,gemini,ollama} [--model-id X]` | Run a model with an on-disk response cache, grade deterministically, write `results/<model>.jsonl` |
| `report --data DIR` | Variation metrics plus an HTML report: accuracy by generator and difficulty, rejection reasons, failure gallery |
| `export --data DIR --out samples` | Copy a self-contained sample (report, gallery, validation evidence, model results, sampled tasks with images) |
| `boundary --out DIR --generator G --param P --lo A --hi B --model M` | Adaptive bisection for the value where a model's accuracy crosses 50%; widens the range up to `--max-value` if needed |
| `sweep --out DIR --generator G --param P --values a,b,... --models ...` | Controlled experiment: vary one setting (e.g. `n` objects, `truncated` axis), hold the rest fixed, evaluate models at each value, plot accuracy with 95% intervals |
| `audit --data DIR` / `audit-summary --file audit.json` | Write a page for checking 50 random labels by eye; summarise the downloaded marks as a label-accuracy estimate with a 95% interval |

## Generators

Each generator has **7 difficulty levels**, controlled by real knobs: element count, value separation, labels removed, rotation, clutter, missing numerals and ticks, near-equal hand lengths, distractor hands, thin low-contrast edges, font size. Levels 6–7 push every knob (24 bars at 0.6% separation, 32–42 small shapes among 60–120 clutter dots, 15–16-node graphs, 21–24-row tables at 11 px) and ask only question types that stay hard as scenes get busier: exact values, differences, large counts, shortest paths, sums.

| Generator | Question types | Independent verification (second code path) |
|---|---|---|
| `bar_chart` | argmax/argmin, 2nd highest, read a value, compare, difference, count above a threshold | Bar lengths are **measured from the PNG** by scanning bar-colour pixels from the baseline, then converted to values with the axis calibration |
| `shapes` | total count, count by shape, colour, or both; largest shape's colour; more X than Y; left-of | Objects are **re-detected**: per-colour masks, connected components, and a rotation-invariant compactness classifier (circle 1.0, square 0.64, triangle 0.41) |
| `clock` | read the time, minutes past the hour, hour | Hand angles are **read from pixels** by polar sampling on two rings (only the minute hand reaches the outer ring) |
| `graph` | path exists, shortest path, degree, edge count, components, max-degree node | The **adjacency matrix is re-read from pixels** along every node pair, then the answer is recomputed with a plain BFS (not networkx) |
| `table` | lookup, argmax/argmin, compare, sum, count above a threshold, argmax of a column sum | Recomputed from the drawn cell strings, plus a **text-overflow check** on every cell |
| `crowd` | count all objects, by colour, or by colour and kind (5 up to 150 objects) | **Recounted from pixels** with per-colour connected components; a minimum gap guarantees objects never merge |
| `wires` | follow wire A to its terminal, or terminal 6 back to its letter (2 up to 8 same-colour tangled wires) | A **pixel tracer** follows the ink from each left terminal, going straight through crossings, and must land on the scene's terminal |

**Questions aimed at known VLM weak spots** (levels 5–7):

- **Dense counting** (`crowd`): up to 150 small stars, dots and squares in 3 colours.
- **Line tracing** (`wires`): 8 identical tangled wires.
- **Mirror reasoning** (`clock`): the image is a mirror reflection; give the *real* time. Verified by flipping the pixels back and reading the hands.
- **Misleading axis** (`bar_chart`): "how many times larger is A than B?" on charts whose value axis doesn't start at zero. Verified from the measured bar lengths plus the axis offset.
- **Two-step questions:** bars above the average; shapes sharing the colour of the largest shape.

A task is kept only when the answer from the generator's parameters and the answer derived from the image agree.

## Ambiguity filters

Candidates are rejected, with the reason logged to `rejected.jsonl`, when a careful human could not answer them reliably:

- **Bar charts:** the bars being compared, or a bar and the threshold, are less than 4 px apart.
- **Clocks:** the two hands are within 12° (25° at levels 6–7) of each other; the hour question falls at :55 or later; or, at levels 6–7 where the hands are nearly the same length, **swapping the hands gives another valid time** (e.g. 9:24 and 4:47).
- **Wires:** any two wires closer than 14 px must cross at 40° or more and both be nearly straight there; crossings must be at least 18 px apart; no wire may pass within 16 px of another terminal or kink more than 90° within 15 px.
- **Crowd:** a count question whose answer is 0.
- **Shapes clutter** is neutral grey, and the question says to ignore it.
- **Graphs:** a *non-edge* looks drawn (it is more than 50% covered by other lines, for example when nodes are collinear).
- **Shapes:** a tie in a count, the largest shape is not at least 25% bigger than the runner-up, or a left/right pair is less than 25 px apart.
- **Tables:** ties in a ranked column, or overflowing text.
- **Exact duplicate images** within a dataset.

## Results (reference run: 980 tasks = 7 generators × 7 levels × 20, seed 7)

![Example tasks with each model's answer (red = wrong)](samples/gallery.png)

| Check | Result |
|---|---|
| Re-verification from pixels | **980/980 (100%)** |
| Determinism (50 slots regenerated from `seed`, `slot`) | **0 failures**, byte-identical PNGs |
| Rejected candidates | 316, 24% of all candidates (ambiguity 189, no valid question 60, unplaceable scene 39, pixel check disagreed 28) |
| Unique images | 980 / 980, near-duplicate rate (dHash ≤ 3 bits) 0.22% |
| Coverage | 21 skills, 40 question types; question-type balance (normalised entropy) ≥ 0.93 per generator |
| Boolean answers that are true | 48.4% |
| Oracle through the grader / random baseline | 100% / 14.9% |

**Claude via Claude Code** (`--model claude-code`; uses the Claude Code plan, not API credits). Accuracy with 95% Wilson intervals:

| Question family | Claude Opus 5.5 | Claude Haiku 5.5 |
|---|---|---|
| Standard (original question types, all levels) | 100% [94–100] (n=60) | 93% [89–96] (n=180) |
| Dense counting | 100% [91–100] (n=38) | **86% [75–93] (n=59)** |
| Line tracing | 97% [84–99] (n=32) | 91% [80–96] (n=55) |
| Mirror reasoning | 100% [84–100] (n=20) | 100% [84–100] (n=20) |
| Misleading axis | 100% [72–100] (n=10) | 91% [62–98] (n=11) |
| Multi-step | 100% [86–100] (n=24) | 94% [81–98] (n=35) |
| **Overall** | **99% [97–100] (n=184)** | **92% [89–95] (n=360)** |

On the 184 tasks both models answered, Opus was right where Haiku was wrong 17 times; never the reverse. Exact McNemar p = 2×10⁻⁵.

**What the results show:**

1. **The original question types are saturated for Opus 5.5 at every level.** Haiku still makes scattered errors: a 7,113 table sum read as 4,949, and a clock read as 11:20 instead of 3:57.
2. **Dense counting is the clearest weak spot.** Haiku falls from 96% at levels 1–4 to 75–89% at levels 5–7, with answers like 33 for 7 red dots and 22 for 10 blue dots. Opus counted all 38 scenes correctly, up to 149 objects.
3. **Line tracing is the only family where Opus failed** on a scene that passes every filter.
4. **Auditing failures is part of the pipeline.** Five model "failures" turned out to be dataset ambiguities, and each now has a fix and a regression test: hand-swappable clocks, coloured clutter specks, wire junctions, wire near-touches, and rotated squares that read as "diamonds" (square questions scored 59% vs 78% for other shapes, with errors almost all under-counts; after the questions said "including tilted ones", 86% vs 79%). See [docs/TECHNICAL.md](docs/TECHNICAL.md) §3, including the guard against overfitting filters to model failures.

### Controlled experiments (`vtf sweep`, `vtf boundary`)

Each experiment varies one setting, holds everything else fixed, and runs both models on the same scenes. `vtf boundary` then searches adaptively, by bisection, for the value where a model's accuracy crosses 50%. It reuses every cached point, so it only pays for new values.

![Accuracy vs number of objects](samples/sweeps/crowd_n/sweep.png)

**Counting vs number of objects** (crowd, level 7, 12 scenes per value; questions count all objects, one colour, or one colour and kind):

| Objects | 10–80 | 97–141 | 150 | 187 | 206 | 225 |
|---|---|---|---|---|---|---|
| Claude Opus 5.5 | 98% | 99% | 92% | 67% | 50% | 17% |
| Claude Haiku 5.5 | 83% | 50–83% | 25% | 25% | 17% | 8% |

- **Where each model breaks:** Haiku starts slipping at about 100 objects and hovers between 50% and 83% up to 141, before falling to 25% at 150; the adaptive search puts its 50% crossing between **141 and 150 objects**. Opus's crossing is between **206 and 225**. Each point rests on 12 scenes, so these are estimates with wide intervals; Haiku's curve in particular is noisy.
- **Accuracy drops for both** past 100 objects: Haiku goes from 83% at 80 objects or fewer to 45% at 100 or more (Fisher p < 10⁻⁶); Opus goes from 98% to 82% (p < 0.001).
- **They fail differently.** Opus's wrong counts are near-misses, with an average relative error of 2.5% or less even at 225 objects. Haiku's are gross misestimates: 18–46% off on average from 150 objects up.
- **Same scenes, head to head:** Opus beats Haiku 8 to 0 at 150 objects (McNemar p = 0.008) and 5 to 0 at 187 (p = 0.06).
- **Error direction:** from 100 objects up, Haiku over-counts the *total* (24 over vs 11 under, sign test p = 0.04) but under-counts colour or colour-and-kind *subsets* (23 under vs 8 over, p = 0.01). It loses track of which objects belong to the set it is filtering for. Opus shows no significant bias.
- **An oddity:** Haiku answered 11 for scenes of exactly 10 well-separated objects in 4 of 12 cases.

**Line tracing vs number of wires: little effect once ambiguity is filtered** (wires, level 7 layout, trace questions, 12 scenes per value, 3–9 wires):

| Wires | 3 | 5 | 7 | 8 | 9 |
|---|---|---|---|---|---|
| Claude Opus 5.5 | 100% | 92% | 100% | 100% | 92% |
| Claude Haiku 5.5 | 100% | 92% | 92% | 92% | 83% |

- **Wire count barely matters.** Opus scored 96% at 3–5 wires and 96% at 8–9. Haiku went from 96% to 88%, which isn't significant (p = 0.61).
- **The difficulty is local geometry, not how many wires there are.** Both scenes that both models missed have a wire making a sharp V-shaped bend right next to another wire. In one, both models gave the same wrong answer. That matches every earlier wire item both models missed.
- **Why this isn't filtered:** the filter has already been tightened twice after looking at failures, so rather than tune it to model failures a third time, these items are flagged for the human audit. Above 9 wires, steep-crossing layouts become rare on the 480 px canvas, so the generator caps at 9.

![Accuracy vs number of wires](samples/sweeps/wires_n/sweep.png)

**Does asking for step-by-step counting help? Not significantly** (crowd, the same 72 scenes at 100–225 objects, `direct` vs `reason` prompt; the reason prompt asks the model to count region by region with a running tally before answering):

| | Direct | Step by step | Fixed / broken by step-by-step | McNemar p |
|---|---|---|---|---|
| Claude Haiku 5.5 | 38% [27–49] | 40% [30–52] | 10 / 8 | 0.82 |
| Claude Opus 5.5 | 69% [58–79] | 75% [64–84] | 9 / 5 | 0.42 |

The effect swings both ways by object count. For example, Haiku improves at 150 objects (25% → 50%) but gets worse at 187 (25% → 0%). So a reasoning prompt is not a reliable fix for dense counting. Both models already think adaptively before answering, which may explain why spelling out a counting procedure adds little.

![Direct vs step-by-step counting](samples/sweeps/crowd_reason/sweep.png)

**Truncated vs zero-based axis: no effect** (bar_chart, ratio questions only, values 55–100% of scale in both arms). On truncated charts the bar-length ratio exaggerates the true ratio 1.4–11.7× (median 2.5×). Yet Haiku scored **99% [95–100] zero-based vs 100% [96–100] truncated** over 100 charts per arm (Fisher p = 1.0). An earlier 20-per-arm run had suggested a dip (17/20, p = 0.23); the larger run shows that was noise. Opus scored 20/20 on both arms in the smaller run. **This is consistent with the models reading values off the axis labels rather than comparing bar lengths: a truncated axis doesn't mislead them.**

![Truncated vs zero-based axis](samples/sweeps/bar_truncation/sweep.png)

Reproduce:

```bash
vtf sweep --out data/sweeps/crowd_n --generator crowd --param n --values 10,20,40,60,80,100,125,150 --n-per 12 --models claude-code:haiku,claude-code
```

```bash
vtf boundary --out data/sweeps/crowd_n --generator crowd --param n --lo 100 --hi 150 --max-value 400 --tol 25 --model claude-code
```

```bash
vtf sweep --out data/sweeps/wires_n --generator wires --param n --values 3,5,7,8,9 --n-per 12 --qtypes trace,trace_reverse --models claude-code:haiku,claude-code
```

```bash
vtf sweep --out data/sweeps/crowd_reason --generator crowd --param n --values 100,125,150,187,206,225 --n-per 12 --models claude-code:haiku,claude-code:haiku+reason,claude-code,claude-code+reason
```

```bash
vtf sweep --out data/sweeps/bar_truncation --generator bar_chart --param truncated --values false,true --fixed high_band=true --qtypes ratio --n-per 100 --models claude-code:haiku
```

Total usage for the main evaluation was about $18 at list price, and about $51 more for the experiments, on the Claude Code plan (about $88 in all, including answers later superseded when ambiguous questions were fixed). The full per-task results are in [`samples/results/`](samples/results/), and the write-up is in [docs/TECHNICAL.md](docs/TECHNICAL.md).

## Engineering notes

- **Deterministic:** each slot's seed is `sha256(seed, generator, slot, attempt)`. Fonts are loaded from matplotlib's bundled DejaVu, and PNGs are saved without timestamps, so the same seed gives the same bytes.
- **Grading is rule-based:** integer, numeric with tolerance, boolean, enum (whole-word match against the known choices), and time (12-hour, circular tolerance). No LLM judge.
- **Bias controls:** question types are picked least-used-first, and boolean answers are balanced per generator.
- **Plugins:** a new generator implements `sample / render / questions / ambiguity / verify` (see `vtf/generators/base.py`) and is registered in `vtf/generators/__init__.py`.
- **Cache:** model responses are cached under `responses/<model>/`, keyed by prompt plus image hash, so re-runs are free and reproducible.
- **Tests:** `pytest` (59 tests) covers determinism, pixel re-verification, duplicates, grader cases, the ambiguity filters, and that **the verifier rejects deliberately corrupted answers for every generator**.
