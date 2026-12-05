# Visual Task Factory

A reusable pipeline that **generates synthetic images and visual questions with independently verified answers**, then uses them to measure where multimodal AI models succeed or struggle. Built for Challenge 02 of the Innodata AI Hackathon 2026.

**The problem:** businesses hand vision models charts, tables, gauges and diagrams, and a misread number is a silent error. Visual Task Factory tells a team which of these readings a model can be trusted with, and at what level of clutter it starts to fail, using fresh tasks whose answers are provably correct.

**Live results:** https://visual-task-factory.vercel.app (certificate-style summary, [task explorer](https://visual-task-factory.vercel.app/explore.html), [full report](https://visual-task-factory.vercel.app/report/), [label audit](https://visual-task-factory.vercel.app/audit/)). It serves the [`samples/`](samples/) folder as a static site; redeploy with `vercel deploy samples --prod` (if Vercel rejects the git commit author, deploy a copy of the folder from outside the repo).

**Demo video:** [3-minute demo](https://youtu.be/eDwBUAnHsMU) · [full walkthrough, 8½ min](https://youtu.be/qGHS2aA8a7Y). Both follow the five judging criteria in order. **Solution deck:** [docs/Visual-Task-Factory-Solution-Deck.pdf](docs/Visual-Task-Factory-Solution-Deck.pdf).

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
| **Three-model ladder** | Claude Opus 5.5 975/980 (99%), Claude Haiku 5.5 95% [93–96] (all 980), Claude Sonnet 5.5 95% [92–97] (272 tasks). Opus beats both on shared tasks (47–3 vs Haiku, p = 4×10⁻¹¹; 13–0 vs Sonnet); Sonnet and Haiku are statistically tied on the main set (p = 0.34) |
| **Where models fail** | Counting large scenes. Haiku declines steadily from about 60 objects and falls below 50% at **142–150** (confirmed with 36 scenes per point); Sonnet and Opus both hold out to **209–225**. So on counting, Sonnet behaves like Opus, not Haiku |
| **How they fail** | Opus has no directional bias. From 100 objects up, Haiku **over-counts totals** (36 over vs 11 under, p = 0.0004) but **under-counts colour/kind subsets** (39 under vs 8 over, p = 6×10⁻⁶): it drops members of the set it is filtering for. Sonnet leans the other way on totals (12 under vs 3 over, p = 0.04) |
| **What matters less than expected** | Number of tangled wires: 3 vs 9 wires barely changes accuracy once ambiguous crossings are filtered. Failures cluster at sharp bends next to another wire |
| **What does not help** | Asking for step-by-step, region-by-region counting: Opus 69% → 76%, Sonnet 74% → 71%, Haiku 39% → 42% on the same 72 scenes at 100–225 objects; none significant |
| **What does not fool them** | Truncated chart axes that exaggerate ratios up to 11.7×: Haiku 99% (normal axis) vs 100% (truncated) over 100 charts per arm; Opus and Sonnet 20/20 on both in a smaller run |
| **Failures audited** | Six apparent model failures were really dataset ambiguities: swappable clock hands, coloured clutter, wire junctions, wire near-touches, rotated squares read as "diamonds", and "dots" read as any small mark. Each is fixed and covered by a regression test |

## Sample outputs

[`samples/`](samples/) holds outputs from the full 980-task run, so nothing needs to be run to see them. [`samples/gallery.png`](samples/gallery.png) shows one example per question family with each model's answer, and [docs/TECHNICAL.md](docs/TECHNICAL.md) is the technical write-up. [docs/DEMO.md](docs/DEMO.md) is a 3-minute demo script with commands.

- [`samples/report/index.html`](samples/report/index.html): the report, with model results, accuracy by difficulty, validation evidence, variation metrics and failure galleries.
- `validation.json`, `manifest.json` and `rejected.jsonl`: the full-run evidence.
- `results/`: per-task model answers.
- `tasks.jsonl` and `images/`: 314 tasks: every task all three models answered, every task any model got wrong, and 2 per generator per level.
- `audit/index.html`: a human label audit. It lists first the "suspect" tasks that two or more models got wrong (`audit/suspects.jsonl`), the signature every dataset ambiguity so far has had, then 50 random tasks. Open it from a local server (`python -m http.server` inside `samples/`), mark the tasks, download `audit.json`, and run `vtf audit-summary`. See [`samples/README.md`](samples/README.md).

## Quick start

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e ".[claude,dev]"
```

```bash
.venv/bin/vtf demo --out data/demo --n 980
```

The package installs a `vtf` command, and `python -m vtf` works the same way. Docker is also supported (built and tested in CI on every push):

```bash
docker build -t vtf . && docker run -v "$PWD/data:/app/data" vtf
```

On every push, CI runs `ruff` lint, the test suite, and a 70-task smoke run that must re-verify 100% with no determinism failures. A second CI job builds the Docker image and runs the tests and the smoke run inside it (`.github/workflows/tests.yml`). To run the tests in the image yourself: `docker run --rm --entrypoint pytest vtf -q`.

Validation evidence (test log, full-run validation, mutation testing) is indexed in [docs/TECHNICAL.md § 11](docs/TECHNICAL.md#11-validation-evidence-index).

`demo` runs offline (no API keys). It generates 980 tasks (7 generators × 7 levels × 20), validates them, runs the oracle and random baselines, and writes `data/demo/report/index.html`.

To evaluate Claude **without an API key**, using your local Claude Code login:

```bash
.venv/bin/python -m vtf eval --data data/demo --model claude-code --per-qtype 4 --difficulties 5,6,7 --workers 6
```

`--per-cell N` evaluates the first N tasks of each generator × level cell, and `--per-qtype N` the N hardest tasks of each question type. `--qtypes`, `--generators` and `--difficulties` filter further. Summaries include 95% Wilson intervals. Results from several filtered runs accumulate in one results file.

Each image is copied alone into an empty temp folder, which is where `claude -p` runs, and `Read` is the only tool available: no other built-in tools, no MCP servers, and no skills. So the model cannot see the answers or reach your connected services. Every tool call is logged, and any file read other than the image turns the answer into an error, so a leak can't pass silently. Add `--model-id haiku` or `--model-id sonnet` to pick a model. These answers come from Claude inside the Claude Code harness, not from a bare API call.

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

<!-- BEGIN:results-validation -->
| Check | Result |
|---|---|
| Re-verification from pixels | **980/980 (100%)** |
| Determinism (slots regenerated from `seed`, `slot`) | **0 failures** in 50, byte-identical PNGs |
| Rejected candidates | 316, 24% of all candidates (ambiguity 189, no valid question 60, sample 39, verify 28) |
| Unique images | 980 / 980, near-duplicate rate (dHash ≤ 3 bits) 0.22% |
| Coverage | 7 generators, 21 skills, 40 question types; question-type balance (normalised entropy) ≥ 0.93 |
| Boolean answers that are true | 48.4% |
| Oracle through the grader / random baseline | 100% / 14.9% |
<!-- END:results-validation -->

**Claude via Claude Code** (`--model claude-code`; uses the Claude Code plan, not API credits). Accuracy with 95% Wilson intervals. Every table in this section is generated from the results files by `vtf docs`:

<!-- BEGIN:results-families -->
| Question family | Claude Opus 5.5 | Claude Haiku 5.5 | Claude Sonnet 5.5 |
|---|---|---|---|
| Standard (original question types, all levels) | 100% [99–100] (n=591) | 96% [94–97] (n=591) | 95% [90–98] (n=121) |
| Dense counting | 99% [95–100] (n=140) | 95% [90–98] (n=140) | 96% [86–99] (n=47) |
| Line tracing | 98% [94–99] (n=140) | 90% [84–94] (n=140) | 91% [79–96] (n=44) |
| Mirror reasoning | 100% [87–100] (n=25) | 100% [87–100] (n=25) | 95% [76–99] (n=20) |
| Misleading axis | 100% [80–100] (n=15) | 93% [70–99] (n=15) | 100% [72–100] (n=10) |
| Multi-step | 100% [95–100] (n=69) | 96% [88–99] (n=69) | 97% [83–99] (n=30) |
| **Overall** | **99% [99–100] (n=980)** | **95% [93–96] (n=980)** | **95% [92–97] (n=272)** |
<!-- END:results-families -->

Paired comparisons on the tasks both models answered (the stronger model listed first):

<!-- BEGIN:results-paired -->
| Comparison (shared tasks) | n | only first right | only second right | exact McNemar p |
|---|---|---|---|---|
| Claude Opus 5.5 vs Claude Haiku 5.5 | 980 | 47 | 3 | 3.7e-11 |
| Claude Opus 5.5 vs Claude Sonnet 5.5 | 272 | 13 | 0 | 0.00024 |
| Claude Sonnet 5.5 vs Claude Haiku 5.5 | 272 | 17 | 11 | 0.34 |
<!-- END:results-paired -->

**What the results show:**

1. **The original question types are saturated for Opus 5.5 at every level** (591/591). Sonnet and Haiku make scattered errors: Haiku read a 7,113 table sum as 4,949 and a clock as 11:20 instead of 3:57; Sonnet miscounted a 6-shape scene as 5.
2. **On the main set, line tracing is the smaller models' weakest family** (Haiku 90%, Sonnet 91%). Three of Opus's 5 misses in 980 tasks are level 6–7 wire traces. On one of them Haiku gave the *same* wrong answer, and all three feature a sharp bend next to another wire. The other two are off-by-one counts on 9- and 10-object scenes, which Opus got right when re-asked, so they are run-to-run variation rather than a labelling problem (both labels checked by eye).
3. **Dense counting only hurts at scale.** Averaged over all levels, Haiku scores 95% on counting. Its weakness shows in large scenes (85% at level 7, and far lower in the counting sweep below), with answers like 22 for 32 orange objects. Opus counted all 47 of its main-set counting scenes correctly, up to 149 objects.
4. **Auditing failures is part of the pipeline.** Six model "failures" turned out to be dataset ambiguities, and each now has a fix and a regression test:
   - hand-swappable clocks;
   - coloured clutter specks;
   - wire junctions;
   - wire near-touches;
   - rotated squares read as "diamonds": square questions scored 59% vs 78% for other shapes, with almost all errors under-counts, and 86% vs 79% once the questions said "including tilted ones";
   - "dots" read as any small mark: Sonnet answered 8 for 1 orange dot. These are now called "circles".

   See [docs/TECHNICAL.md](docs/TECHNICAL.md) §3, including the guard against overfitting filters to model failures.

### Controlled experiments (`vtf sweep`, `vtf boundary`)

Each experiment varies one setting, holds everything else fixed, and runs the models on the same scenes. `vtf boundary` then searches adaptively, by bisection, for the value where a model's accuracy crosses 50%. It reuses every cached point, so it only pays for new values.

![Accuracy vs number of objects](samples/sweeps/crowd_n/sweep.png)

**Counting vs number of objects** (crowd, level 7, 12 scenes per value, 19 values from 10 to 225; questions count all objects, one colour, or one colour and kind):

<!-- BEGIN:sweep-crowd_n -->
| n | Claude Haiku 5.5 | Claude Sonnet 5.5 | Claude Opus 5.5 |
|---|---|---|---|
| 10 | 67% | 50% | 100% |
| 20 | 100% | 83% | 100% |
| 40 | 83% | 100% | 100% |
| 60 | 92% | 92% | 100% |
| 80 | 92% | 100% | 100% |
| 97 | 83% | 100% | 100% |
| 100 | 75% | 100% | 100% |
| 106 | 67% | 100% | 100% |
| 115 | 50% | 83% | 100% |
| 125 | 83% | 92% | 92% |
| 132 | 50% | 92% | 100% |
| 141 | 58% | 100% | 100% |
| 150 | 42% | 92% | 92% |
| 162 | 17% | 92% | 83% |
| 187 | 25% | 92% | 67% |
| 193 | 8% | 50% | 58% |
| 206 | 17% | 67% | 50% |
| 209 | 17% | 58% | 50% |
| 225 | 8% | 33% | 17% |

- 50% crossing for Claude Haiku 5.5: between 141 and 150 (adaptive bisection, 12 scenes per point)
- 50% crossing for Claude Sonnet 5.5: between 209 and 225 (adaptive bisection, 12 scenes per point)
- 50% crossing for Claude Opus 5.5: between 209 and 225 (adaptive bisection, 12 scenes per point)
<!-- END:sweep-crowd_n -->

Accuracy below vs from 100 objects, and the direction of wrong counts from 100 objects up (sign tests):

<!-- BEGIN:sweep-crowd_n-stats -->
| Model | < 100 objects | ≥ 100 objects | Fisher p | totals over / under | subsets over / under |
|---|---|---|---|---|---|
| Claude Opus 5.5 | 100% [95–100] (n=72) | 78% [70–83] (n=156) | 6e-07 | 11 / 8 (p = 0.65) | 5 / 11 (p = 0.21) |
| Claude Haiku 5.5 | 86% [76–92] (n=72) | 40% [32–48] (n=156) | 2e-11 | 36 / 11 (p = 0.00035) | 8 / 39 (p = 5.5e-06) |
| Claude Sonnet 5.5 | 88% [78–93] (n=72) | 81% [74–86] (n=156) | 0.3 | 3 / 12 (p = 0.035) | 9 / 6 (p = 0.61) |
<!-- END:sweep-crowd_n-stats -->

- **Where each model breaks:** Haiku starts slipping at about 100 objects, hovers around 50–83% up to 141, and falls away from 150; bisection puts its 50% crossing at **141–150**. Sonnet and Opus both cross between **209 and 225**. Each point rests on 12 scenes, so these are estimates with wide intervals.
- **They fail differently.** Opus's wrong counts in large scenes are near-misses (mean relative error ≤ 2.5%). Haiku's are gross misestimates. The error-direction columns above show Haiku over-counting totals but under-counting subsets (it loses track of which objects belong to the set it is filtering for), while Sonnet tends to under-count totals.
- **Two oddities on *sparse* scenes:**
  - Haiku answered 11 for exactly 10 well-separated objects in 4 of 12 scenes.
  - Sonnet tends to come up exactly one short on small counts (9 for 10, 2 for 3, 5 for 6). Neither object size nor distance from the edge explains it.

**A denser check on Haiku's breaking point** (36 scenes per value, an independent random seed). The curve is smooth: accuracy falls steadily from 97% at 60 objects to 14% at 180, and bisection puts the 50% crossing at **142–150**, confirming the 12-scene estimate above:

<!-- BEGIN:sweep-crowd_dense_haiku -->
| n | Claude Haiku 5.5 |
|---|---|
| 60 | 97% [86–100] (n=36) |
| 80 | 92% [78–97] (n=36) |
| 100 | 86% [71–94] (n=36) |
| 120 | 83% [68–92] (n=36) |
| 135 | 69% [53–82] (n=36) |
| 140 | 58% [42–73] (n=36) |
| 142 | 53% [37–68] (n=36) |
| 150 | 39% [25–55] (n=36) |
| 160 | 39% [25–55] (n=36) |
| 180 | 14% [6–29] (n=36) |

- 50% crossing for Claude Haiku 5.5: between 142 and 150 (adaptive bisection, 36 scenes per point)
<!-- END:sweep-crowd_dense_haiku -->

![Haiku counting, 36 scenes per value](samples/sweeps/crowd_dense_haiku/sweep.png)

**Line tracing vs number of wires: little effect once ambiguity is filtered** (wires, level 7 layout, trace questions, 12 scenes per value, 3–9 wires):

<!-- BEGIN:sweep-wires_n -->
| n | Claude Haiku 5.5 | Claude Sonnet 5.5 | Claude Opus 5.5 |
|---|---|---|---|
| 3 | 100% | 100% | 100% |
| 5 | 92% | 92% | 92% |
| 7 | 92% | 92% | 100% |
| 8 | 92% | 92% | 100% |
| 9 | 83% | 92% | 92% |
<!-- END:sweep-wires_n -->

- **Wire count barely matters.** Opus scored 96% at 3–5 wires and 96% at 8–9; Sonnet 96% and 92%; Haiku 96% and 88% (not significant, p = 0.61).
- **The difficulty is local geometry, not how many wires there are.** Both scenes that both models missed have a wire making a sharp V-shaped bend right next to another wire. In one, both models gave the same wrong answer. That matches every earlier wire item both models missed.
- **Why this isn't filtered:** the filter has already been tightened twice after looking at failures, so rather than tune it to model failures a third time, these items are flagged for the human audit. Above 9 wires, steep-crossing layouts become rare on the 480 px canvas, so the generator caps at 9.

![Accuracy vs number of wires](samples/sweeps/wires_n/sweep.png)

**Does asking for step-by-step counting help? Not significantly** (crowd, the same 72 scenes at 100–225 objects, `direct` vs `reason` prompt; the reason prompt asks the model to count region by region with a running tally before answering):

<!-- BEGIN:sweep-crowd_reason -->
| n | Claude Haiku 5.5 | Claude Haiku 5.5 (step by step) | Claude Sonnet 5.5 | Claude Sonnet 5.5 (step by step) | Claude Opus 5.5 | Claude Opus 5.5 (step by step) |
|---|---|---|---|---|---|---|
| 100 | 75% | 92% | 100% | 100% | 100% | 100% |
| 125 | 83% | 75% | 83% | 92% | 92% | 100% |
| 150 | 42% | 50% | 92% | 83% | 92% | 75% |
| 187 | 17% | 8% | 67% | 75% | 67% | 83% |
| 206 | 8% | 17% | 75% | 50% | 50% | 67% |
| 225 | 8% | 8% | 25% | 25% | 17% | 33% |
<!-- END:sweep-crowd_reason -->

Summed over the same scenes:

<!-- BEGIN:sweep-crowd_reason-summary -->
| Model | Direct | Step by step | Fixed / broken by step-by-step | McNemar p |
|---|---|---|---|---|
| Claude Opus 5.5 | 69% [58–79] (n=72) | 76% [65–85] (n=72) | 9 / 4 | 0.27 |
| Claude Haiku 5.5 | 39% [28–50] (n=72) | 42% [31–53] (n=72) | 9 / 7 | 0.8 |
| Claude Sonnet 5.5 | 74% [62–82] (n=72) | 71% [59–80] (n=72) | 4 / 6 | 0.75 |
<!-- END:sweep-crowd_reason-summary -->

The effect swings both ways by object count. For example, Haiku improves at 150 objects (42% → 50%) but gets worse at 187 (17% → 8%). Sonnet even got slightly worse (74% → 71%). So a reasoning prompt is not a reliable fix for dense counting. All three models already think adaptively before answering, which may explain why spelling out a counting procedure adds little.

![Direct vs step-by-step counting](samples/sweeps/crowd_reason/sweep.png)

**Truncated vs zero-based axis: no effect** (bar_chart, ratio questions only, values 55–100% of scale in both arms). On truncated charts the bar-length ratio exaggerates the true ratio 1.4–11.7× (median 2.5×). Yet Haiku scored **99% [95–100] zero-based vs 100% [96–100] truncated** over 100 charts per arm (Fisher p = 1.0). An earlier 20-per-arm run had suggested a dip (17/20, p = 0.23); the larger run shows that was noise. In a smaller run (20 per arm), Opus and Sonnet both scored 20/20 on each arm. **This is consistent with the models reading values off the axis labels rather than comparing bar lengths: a truncated axis doesn't mislead them.**

![Truncated vs zero-based axis](samples/sweeps/bar_truncation/sweep.png)

Reproduce:

```bash
vtf sweep --out data/sweeps/crowd_n --generator crowd --param n --values 10,20,40,60,80,100,125,150 --n-per 12 --models claude-code:haiku,claude-code:sonnet,claude-code
```

```bash
vtf boundary --out data/sweeps/crowd_n --generator crowd --param n --lo 100 --hi 225 --max-value 400 --tol 20 --model claude-code
```

```bash
vtf sweep --out data/sweeps/crowd_dense_haiku --generator crowd --param n --values 60,80,100,120,140,160,180 --n-per 36 --seed 23 --models claude-code:haiku
```

```bash
vtf sweep --out data/sweeps/wires_n --generator wires --param n --values 3,5,7,8,9 --n-per 12 --qtypes trace,trace_reverse --models claude-code:haiku,claude-code:sonnet,claude-code
```

```bash
vtf sweep --out data/sweeps/crowd_reason --generator crowd --param n --values 100,125,150,187,206,225 --n-per 12 --models claude-code:haiku,claude-code:haiku+reason,claude-code:sonnet,claude-code:sonnet+reason,claude-code,claude-code+reason
```

```bash
vtf sweep --out data/sweeps/bar_truncation --generator bar_chart --param truncated --values false,true --fixed high_band=true --qtypes ratio --n-per 100 --models claude-code:haiku
```

All model runs together cost about $141 at list price, on the Claude Code plan, including answers superseded when ambiguous questions were fixed. The full per-task results are in [`samples/results/`](samples/results/), and the write-up is in [docs/TECHNICAL.md](docs/TECHNICAL.md).

## Engineering notes

- **Deterministic:** each slot's seed is `sha256(seed, generator, slot, attempt)`. Fonts are loaded from matplotlib's bundled DejaVu, and PNGs are saved without timestamps, so the same seed gives the same bytes.
- **Grading is rule-based:** integer, numeric with tolerance, boolean, enum (whole-word match against the known choices), and time (12-hour, circular tolerance). No LLM judge.
- **Bias controls:** question types are picked least-used-first, and boolean answers are balanced per generator.
- **Plugins:** a new generator implements `sample / render / questions / ambiguity / verify` (see `vtf/generators/base.py`) and is registered in `vtf/generators/__init__.py`.
- **Cache:** model responses are cached under `responses/<model>/`, keyed by prompt plus image hash, so re-runs are free and reproducible.
- **Tests:** `pytest` (65 tests) covers determinism, pixel re-verification, duplicates, grader cases, the ambiguity filters, and that **the verifier rejects deliberately corrupted answers for every generator**.
