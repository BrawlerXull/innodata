<div align="center">

# Visual Task Factory

### Synthetic visual reasoning tasks whose answers are proved twice, and a map of where vision models stop seeing

[![tests](https://github.com/BrawlerXull/innodata/actions/workflows/tests.yml/badge.svg)](https://github.com/BrawlerXull/innodata/actions/workflows/tests.yml)
![python](https://img.shields.io/badge/python-3.10%2B-1b2f6b)
![tests](https://img.shields.io/badge/tests-109%20passing-1b2f6b)
![mutants](https://img.shields.io/badge/mutants%20killed-35%2F35-1b2f6b)
![labels](https://img.shields.io/badge/labels%20re--verified-980%2F980-1b2f6b)
![licence](https://img.shields.io/badge/licence-MIT%20%2B%20CC%20BY%204.0-5b6678)
[![docker](https://img.shields.io/badge/docker-ghcr.io%2Fbrawlerxull%2Finnodata-0d1117?logo=docker)](https://github.com/BrawlerXull/innodata/pkgs/container/innodata)
[![Open in GitHub Codespaces](https://img.shields.io/badge/Open%20in-Codespaces-0d1117?logo=github)](https://codespaces.new/BrawlerXull/innodata?quickstart=1)

**[▶ 3-minute demo](https://youtu.be/eDwBUAnHsMU)** · **[Full walkthrough (8½ min)](https://youtu.be/qGHS2aA8a7Y)** · **[Test your own model in the browser](https://visual-task-factory.vercel.app/play.html)** · **[Live results](https://visual-task-factory.vercel.app)** · **[Full report](https://visual-task-factory.vercel.app/report/)**
<br>**[Technical write-up](docs/TECHNICAL.md)** · **[Evidence by judging criterion](docs/JUDGING.md)** · **[Dataset format](docs/DATASET.md)** · **[Solution deck (PDF)](docs/Visual-Task-Factory-Solution-Deck.pdf)**

*Innodata AI Hackathon 2026 · Challenge 02: Visual Task Factory*

</div>

---

Visual Task Factory **generates images from parameters** (bar charts, tables, clocks, crowds of objects, shapes, graphs and
tangled wires) and asks questions about them. Every answer is computed from the parameters **and** re-derived from the
rendered pixels by a second, independent code path; a task is kept only when the two agree. Candidates a careful human
could not answer reliably are rejected with a logged reason. The verified tasks are then used to measure where
multimodal models succeed, where they break, and **why** they fail.

**The problem it solves:** businesses hand vision models charts, tables, gauges and diagrams, and a misread number is a
silent error. Visual Task Factory tells a team which of these readings a model can be trusted with, and at what level of
clutter it starts to fail, using fresh tasks whose answers are provably correct.

## 60-second tour for judges

| You want to… | Do this | Takes |
|---|---|---|
| Skip installing anything | **[Open in Codespaces](https://codespaces.new/BrawlerXull/innodata?quickstart=1)**: everything below is ready in the terminal | ~2 min to start |
| See it work end to end, no API key | `pip install -e ".[dev,tui]" && vtf demo --quick` → generate, validate, baselines, report, then a **PASS** summary | ~16 s |
| Check our Claude numbers, no API key | `vtf reproduce` → regenerates all 980 tasks from the seed, re-grades all **4,192** recorded Claude replies on them, and every verdict equals the published one. A reply is graded only where the scene and prompt match exactly | ~2 min |
| Browse every task and every answer | `vtf tui --data samples` → terminal dashboard: the image, each model's reply, its failure mode, the evidence ([screenshot](#terminal-dashboard)) | – |
| See the results without installing anything | open the **[live results](https://visual-task-factory.vercel.app)**, or [`samples/report/index.html`](samples/report/index.html) | – |
| Try a model of your own | the **[playground](https://visual-task-factory.vercel.app/play.html)**: pick Oracle (no key), or paste an Anthropic, OpenAI, Gemini or local-endpoint key; graded and compared with Claude on the same tasks | 1 min |
| Check the shipped sample is valid | `vtf validate --data samples --out /tmp/v.json` → **317/317** re-verified from pixels, **50/50** regenerated from the seed with the same scene (on another CPU a few anti-aliased edge pixels may differ, and are counted) | ~20 s |
| Check the tests catch real bugs | `python scripts/mutate.py` → **35/35** seeded defects killed | ~30 s |
| Run it in a clean box | `docker run --rm -v "$PWD/out:/app/data" ghcr.io/brawlerxull/innodata` → `out/demo/report/index.html` | ~20 s after the pull |
| Read why it is built this way | [docs/TECHNICAL.md](docs/TECHNICAL.md), and [docs/JUDGING.md](docs/JUDGING.md) for evidence per criterion | – |

```mermaid
flowchart LR
    A["Codespaces, Docker,<br/>or pip install"] --> B["vtf demo --quick<br/>factory works: PASS"]
    B --> C["vtf reproduce<br/>our scores, no key"]
    C --> D["vtf tui / live site<br/>every task and answer"]
    D --> E["playground<br/>your own model"]
```

## What we found

<table>
<tr>
<td width="25%" align="center"><h2>99% vs 95%</h2><b>Opus 5.5 vs Haiku 5.5</b> on 980 verified tasks</td>
<td width="25%" align="center"><h2>12%</h2>with the <b>image withheld</b>, below the 15% random guesser</td>
<td width="25%" align="center"><h2>142–150</h2>objects where <b>Haiku's counting</b> drops below 50%</td>
<td width="25%" align="center"><h2>14 / 14</h2>Haiku wire mistakes that <b>switched tracks at a crossing</b></td>
</tr>
</table>

Opus beats Haiku on 47 tasks and loses on 3 (exact McNemar p = 4×10⁻¹¹). Without the image both models fall below chance,
so the answers come from the pixels, not the question text. Opus and Sonnet keep counting past 50% up to 209–225 objects.
On wires, 10.7 of Haiku's 14 wrong traces would land on a crossing wire by chance; all 14 did (exact p = 0.01).

- **Labels you can trust.** 980/980 tasks re-derived from pixels by a second code path, 0 determinism failures, 316
  ambiguous candidates rejected with logged reasons. The grader is checked by an oracle (100%), a random guesser (15%) and a
  blind control (12%).
- **Where models fail: counting large scenes.** Haiku declines steadily from about 60 objects and falls below 50% at
  142–150 (confirmed with 36 scenes per point); Sonnet and Opus both hold out to 209–225.
- **How they fail, attributed by code.** Every wrong answer gets one cause computed from the scene: Haiku over-counts
  totals but under-counts colour subsets (p = 6×10⁻⁶), reads the hour hand as the minute hand on 4 clocks, picks the
  runner-up bar or row on 4 rankings, and on every wrong wire trace ends on a wire that crosses the asked one.
- **What matters less than expected.** Wire count: 3 vs 9 tangled wires barely changes accuracy once ambiguous crossings
  are filtered. Step-by-step counting prompts: no significant gain for any model. Truncated chart axes that exaggerate
  ratios up to 11.7×: Haiku 99% vs 100%, so the models read the axis labels.
- **Failures audited.** Six apparent model failures were really dataset ambiguities (swappable clock hands, coloured
  clutter, wire junctions, wire near-touches, tilted squares read as "diamonds", "dots" read as any small mark). Each is
  fixed and has a regression test.

### Leaderboard (reference run, 980 tasks = 7 generators × 7 levels × 20, seed 7)

<!-- BEGIN:results-leaderboard -->
| Model | What it is | Accuracy [95% CI] (n) |
|---|---|---|
| Claude Opus 5.5 | model (Claude Code) | **99% [99–100] (n=980)** |
| Claude Haiku 5.5 | model (Claude Code) | **95% [93–96] (n=980)** |
| Claude Sonnet 5.5 | model (Claude Code) | **95% [92–97] (n=272)** |
| Oracle | control: the verified answer, through the grader | 100% [100–100] (n=980) |
| Random guesser | control: guesses from the answer type only | 15% [13–17] (n=980) |
| Claude Opus 5.5, no image | control: same model, image withheld | 12% [10–14] (n=980) |
| Claude Haiku 5.5, no image | control: same model, image withheld | 12% [10–14] (n=980) |
<!-- END:results-leaderboard -->

Claude models were run through Claude Code (`--model claude-code`), with only the Read tool and the image in an empty
folder. Sonnet ran on a stratified 272-task subset. Every number is generated from the results files by `vtf docs`.

## Why this matters

| | Typical visual benchmark | Visual Task Factory |
|---|---|---|
| Where the answer comes from | human or model labels | the scene parameters, confirmed from the pixels by a second code path |
| Ambiguous items | stay in, and count as model errors | rejected before release, with the reason logged |
| Can the question text give the answer away? | rarely measured | blind control: same model, no image, scores 12% (below chance) |
| Training-data leakage | public images may have been seen | generated fresh from a seed |
| Where the model breaks | one overall score | accuracy curves per knob, and bisection for the 50% point |
| Why the model is wrong | read the replies by hand | one failure mode per wrong answer, computed from the scene |
| Checking the published scores | trust the paper, or pay to rerun the models | `vtf reproduce`: rebuild every task from the seed and re-grade every recorded reply, no key, ~2 min |
| Does it run on my machine? | often one author's setup | CI on Linux, macOS and Windows; Docker image; Codespaces; cross-platform drift measured and published |

## How it works

```mermaid
flowchart LR
    A[seed + level] --> B[sample scene<br/>parameters]
    B --> C[render PNG<br/>deterministic]
    C --> D[question +<br/>answer from params]
    D --> E{ambiguity<br/>filters}
    E -- reject + log --> R[(rejected.jsonl)]
    E --> F{independent verify<br/>from pixels}
    F -- disagree --> R
    F --> T[(tasks.jsonl<br/>public_tasks.jsonl)]
    T --> M[models + controls<br/>oracle · random · blind]
    M --> G[rule-based grader]
    G --> S[report · diagnose ·<br/>sweeps · boundary]
    M --> P[(replay/<br/>recorded replies)]
    P --> X[vtf reproduce<br/>no key]
    S --> U[site · playground ·<br/>vtf tui]
```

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

<details>
<summary><b>Ambiguity filters: what gets rejected, and why</b></summary>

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

</details>

## Validation evidence

| Check | Result | Evidence |
|---|---|---|
| Pixel re-verification | **980/980** tasks re-derived from the image by a second code path | [`samples/validation.json`](samples/validation.json) |
| Determinism, same machine | **0 failures**: regenerated images byte-identical, in every CI run on Linux, macOS and Windows (versions pinned in [`requirements-lock.txt`](requirements-lock.txt)) | `vtf validate` |
| Determinism, across machines | Linux regenerating the macOS run: scenes, questions and answers identical for **980/980**; pixels identical for 946, the rest differ only at anti-aliased edges (at most 36 pixels, 0.013% of an image) | [`docs/evidence/cross-platform.md`](docs/evidence/cross-platform.md) |
| Published scores, re-graded with no key | all 4,192 recorded Claude replies re-graded on a dataset regenerated from the seed; every published verdict equal, on macOS and in Linux CI | `vtf reproduce` |
| Shipped sample, re-checked from disk | **317/317** re-verified, **50/50** regenerated with the same scene on every CI run (on Linux runners a few of the 50 can differ at anti-aliased edges; each is counted) | `vtf validate --data samples` |
| Rejected candidates | 316 (24%), each with a stage and reason | [`samples/rejected.jsonl`](samples/rejected.jsonl) |
| Harness sanity | oracle **100%**, random guesser **15%**, blind controls **12%** | [Leaderboard](#leaderboard-reference-run-980-tasks--7-generators--7-levels--20-seed-7) |
| Test suite | **109 tests** | [`docs/evidence/pytest.txt`](docs/evidence/pytest.txt) |
| Source mutation testing | **35/35** seeded defects in verifiers, filters, grader, statistics, pipeline and replay killed; CI fails if one survives | [`docs/evidence/mutants.md`](docs/evidence/mutants.md) |
| Data mutation testing | wrong labels caught **99.7%**; a stubbed verifier catches 0% | [`docs/evidence/mutation.txt`](docs/evidence/mutation.txt) |
| Browser grader parity | the playground's JS grader agrees with the Python grader on every stored reply | `tests/test_grade_parity.py` |
| CI | lint, tests, quick run, sample re-validation, mutation testing, keyless reproduction on Linux, tests on Linux (Python 3.10–3.13), macOS and Windows, playground in headless Chromium, Docker build + run + publish | [Actions](https://github.com/BrawlerXull/innodata/actions/workflows/tests.yml) |

<details>
<summary><b>Full validation table for the reference run</b></summary>

<!-- BEGIN:results-validation -->
| Check | Result |
|---|---|
| Re-verification from pixels | **980/980 (100%)** |
| Determinism (slots regenerated from `seed`, `slot`) | **0 failures** in 50: identical pixels, 50 also byte-identical |
| Rejected candidates | 316, 24% of all candidates (ambiguity 189, no valid question 60, sample 39, verify 28) |
| Unique images | 980 / 980, near-duplicate rate (dHash ≤ 3 bits) 0.22% |
| Coverage | 7 generators, 21 skills, 40 question types; question-type balance (normalised entropy) ≥ 0.93 |
| Boolean answers that are true | 48.4% |
| Oracle through the grader / random baseline | 100% / 14.9% |
<!-- END:results-validation -->
</details>

<details>
<summary><b>What mutation testing found</b></summary>

`scripts/mutate.py` seeds one single-line defect at a time into a temporary copy of the code (a verifier that accepts
anything, a filter threshold set to zero, a grader that accepts off-by-one, a 90% interval labelled 95%, a blind control
that leaks the image…) and runs the tests that cover it. The first run killed 28 of 31. The three survivors were real
holes, each now closed by a direct test: the crowd re-detector's shape threshold was only exercised by a test that skips
tasks failing verification, the "crossings at least 18 px apart" wire rule had no test of its own, and no grading test
crossed 12 o'clock. Today every mutant is killed, and the CI job fails the build if one survives.
</details>

## Results

<p align="center">
  <img src="samples/gallery.png" width="100%" alt="One example task per question family, with each model's answer; wrong answers in red">
  <br><sub>One task per question family from the reference run, with each model's answer (red = wrong).</sub>
</p>

**Accuracy by question family** (95% Wilson intervals):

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

**Paired comparisons** on the tasks both models answered (stronger model first):

<!-- BEGIN:results-paired -->
| Comparison (shared tasks) | n | only first right | only second right | exact McNemar p |
|---|---|---|---|---|
| Claude Opus 5.5 vs Claude Haiku 5.5 | 980 | 47 | 3 | 3.7e-11 |
| Claude Opus 5.5 vs Claude Sonnet 5.5 | 272 | 13 | 0 | 0.00024 |
| Claude Sonnet 5.5 vs Claude Haiku 5.5 | 272 | 17 | 11 | 0.34 |
<!-- END:results-paired -->

**Blind control: what the question text alone gives away.** The same models with the image withheld, next to the random
guesser. Yes/no questions sit at a coin flip (the factory balances true and false answers), and every other kind of
question falls to near zero, so the tasks cannot be answered without looking.

<!-- BEGIN:results-controls -->
| Answer kind | Claude Opus 5.5, no image | Claude Haiku 5.5, no image | Random guesser |
|---|---|---|---|
| Yes / no | 51% [41–60] (n=95) | 51% [41–60] (n=95) | 51% [41–60] (n=95) |
| Pick a label | 8% [6–12] (n=287) | 10% [7–14] (n=287) | 21% [17–26] (n=287) |
| Count or integer | 9% [7–12] (n=499) | 8% [6–11] (n=499) | 7% [5–9] (n=499) |
| Read a value | 4% [1–14] (n=47) | 0% [0–8] (n=47) | 9% [3–20] (n=47) |
| Clock time | 0% [0–7] (n=52) | 0% [0–7] (n=52) | 0% [0–7] (n=52) |
| **All** | **12% [10–14] (n=980)** | **12% [10–14] (n=980)** | **15% [13–17] (n=980)** |
<!-- END:results-controls -->

**Failure modes, assigned by code** (`vtf diagnose`). Each wrong answer is checked against the scene: "hands swapped"
means the reply is exactly the time read with the hands exchanged, "switched at a crossing" means the reply's terminal
belongs to a wire that really crosses the asked one.

<!-- BEGIN:results-failure-modes -->
| Failure mode (assigned by code) | Claude Opus 5.5 | Claude Haiku 5.5 | Claude Sonnet 5.5 |
|---|---|---|---|
| `jumped_at_crossing`: ended on a wire that crosses the asked wire (switched tracks at a crossing) | 3 | 14 | 4 |
| `off_by_one_over`: count one too high | 2 | 2 | 6 |
| `off_by_one_under`: count one too low | · | 5 | 2 |
| `overcount`: count more than one too high | · | 5 | · |
| `undercount`: count more than one too low | · | 5 | · |
| `hands_swapped`: read the hour hand as the minute hand and vice versa | · | 4 | · |
| `runner_up`: picked the item ranked next to the right one | · | 4 | · |
| `wrong_item`: picked an item far from the right one in the ranking | · | 3 | · |
| `wrong_hour`: minutes right, hour wrong | · | 2 | · |
| `wrong_yes_no`: yes/no flipped | · | 1 | 1 |
| `arithmetic`: sum or lookup wrong | · | 1 | · |
| `mirror_not_undone`: read the reflected clock as if it were a normal one | · | · | 1 |
| `misread_value`: read a numeric value off the chart wrongly | · | 1 | · |
| `path_off_by_one`: shortest path one edge too long or short | · | 1 | · |
| `wrong_time`: hour and minutes both wrong | · | 1 | · |
| **Wrong answers** | **5** of 980 | **49** of 980 | **14** of 272 |

- Claude Haiku 5.5: 14 of 14 wrong wire traces ended on a wire that crosses the asked one, against 10.7 expected if the wrong terminal were random (exact p = 0.01).
<!-- END:results-failure-modes -->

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

<details>
<summary><b>Controlled experiments: counting, line tracing, step-by-step prompts, truncated axes</b></summary>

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

</details>

## Quick start

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e ".[claude,dev,tui]"
.venv/bin/vtf demo --quick          # 98 tasks, ~16 s, no API key: generate, validate, baselines, report
.venv/bin/vtf demo                  # the full 980-task reference run (~2 min)
.venv/bin/vtf reproduce             # the published Claude scores, re-graded from recorded replies, no key (~2 min)
.venv/bin/vtf tui --data samples    # browse it all in the terminal
```

Or open it in **[GitHub Codespaces](https://codespaces.new/BrawlerXull/innodata?quickstart=1)**: the
[devcontainer](.devcontainer/devcontainer.json) installs the pinned versions, the dashboard and Node (for the grader
parity test), so every command in this README runs as is.

`vtf demo` prints a summary box (tasks, re-verification, determinism, oracle and random accuracy, report path, PASS or
FAIL) and writes `data/demo/report/index.html`. `python -m vtf` works the same as `vtf`.

**Docker**: pull the image CI publishes on every push to `main`, or build it yourself:

```bash
docker run --rm -v "$PWD/out:/app/data" ghcr.io/brawlerxull/innodata                     # quick run, report in out/demo/
docker run --rm -v "$PWD/out:/app/data" ghcr.io/brawlerxull/innodata demo --out data/demo  # full reference run
docker run --rm ghcr.io/brawlerxull/innodata validate --data samples --out /tmp/v.json    # re-verify the shipped sample
docker run --rm ghcr.io/brawlerxull/innodata reproduce                                   # published Claude scores, no key
docker run --rm -it ghcr.io/brawlerxull/innodata tui --data samples                      # terminal dashboard
docker run --rm --entrypoint pytest ghcr.io/brawlerxull/innodata -q                       # tests inside the image

docker build -t vtf . && docker run --rm -v "$PWD/out:/app/data" vtf                      # build from source
```

The image pins the exact library versions of the reference run. Scenes, questions and answers regenerate identically on any machine; a few anti-aliased edge pixels can differ between CPUs ([cross-platform evidence](docs/evidence/cross-platform.md)).

### Terminal dashboard

`vtf tui --data samples` (or any dataset folder) opens a read-only dashboard: every task with a ✓/✗ per model, the
image drawn in the terminal, every model's and control's reply with the failure mode code assigned to it, the
verification evidence, and the leaderboard. `w` shows only tasks some model got wrong (then: every model wrong), `g`
and `d` filter by generator and level, `1`–`4` switch views, `?` lists the keys. It works over SSH and in Codespaces;
`--once` prints a single snapshot (CI runs it on Linux, macOS and Windows) and `--svg` saves one.

<p align="center"><img src="docs/img/tui-answers.png" width="100%" alt="vtf tui: the task list with a tick or cross per model on the left; on the right a level-7 wire-tracing task, each model's answer, and the failure mode jumped_at_crossing for Haiku"></p>

<details>
<summary>The image view</summary>
<p align="center"><img src="docs/img/tui-image.png" width="100%" alt="vtf tui image view: the same wire-tracing task drawn in the terminal with half-block characters"></p>
</details>

### What needs a key or the network

| Command | Network | API key | If it is missing |
|---|---|---|---|
| `demo`, `generate`, `validate`, `report`, `diagnose`, `rescore`, `tui`, `docs`, `export`, `audit` | no | no | – |
| `reproduce`, `eval --replay samples/replay` | no | no | a reply is never graded on a task whose scene or prompt differs; `eval --replay` also refuses any pixel difference (exit 2) |
| `eval --model oracle` / `random` | no | no | – |
| `eval --model claude-code` | yes | no (your Claude Code login) | the call is recorded as an error and left out of accuracy |
| `eval --model claude` / `openai` / `gemini` | yes | `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` (+ `OPENAI_BASE_URL` for any compatible server) / `GEMINI_API_KEY` | the SDK refuses before any task runs |
| `eval --model ollama` | local only | no (`OLLAMA_HOST`) | calls fail and are recorded as errors |
| [playground](https://visual-task-factory.vercel.app/play.html) | browser → provider | the provider's, kept in the page | oracle and random need none |

Keys go in the environment or in `.env` (copy [`.env.example`](.env.example); variables already set win; `.env` is
git-ignored). Failed calls are never counted as wrong answers, and `--max-calls N` caps spending.

### Evaluate a model

```bash
# Claude through your local Claude Code login (no API key; the model sees only the image, with the Read tool only)
vtf eval --data data/demo --model claude-code --model-id haiku --per-qtype 4 --difficulties 5,6,7

# Any API model: claude | openai | gemini | ollama (local open-weight VLMs)
ANTHROPIC_API_KEY=... vtf eval --data data/demo --model claude --model-id claude-haiku-5-5 --max-calls 200
vtf eval --data data/demo --model ollama --model-id qwen2.5vl:7b

# Blind control: same model and question, image withheld
vtf eval --data data/demo --model claude-code --model-id haiku --blind

vtf report --data data/demo         # HTML report
vtf diagnose --data data/demo       # failure mode for every wrong answer
vtf rescore --data data/demo        # re-grade stored replies after a grader change, no model calls
vtf docs --data data/demo           # regenerate every results table in this README from the data
```

Replies are cached on disk by prompt and image hash, so re-runs are free and runs can resume; `--max-calls` caps new
calls. `--per-cell N`, `--per-qtype N`, `--generators`, `--difficulties` and `--qtypes` select stratified subsets, and
results from several runs accumulate in one file. Claude Code runs copy each image alone into an empty temp folder with
only the Read tool allowed (no other tools, MCP servers or skills); every tool call is logged and any other file read
turns the answer into an error.

### Test a model in the browser

The [playground](https://visual-task-factory.vercel.app/play.html) (`samples/play.html`) runs a model on the sample tasks
from the page: Anthropic, OpenAI, Gemini, any OpenAI-compatible endpoint (Ollama, vLLM, LM Studio, OpenRouter), or the
no-key oracle and random baselines. The key goes straight from the browser to the provider (static site, no server).
Replies are graded by `assets/grade.js`, a port of `vtf/grading.py` that CI checks against the Python grader on every
stored reply, and compared with Opus, Sonnet and Haiku on exactly the same tasks, overall and per generator, with 95%
intervals. A blind switch withholds the image, and results download as JSONL. Locally:
`cd samples && python -m http.server` then open `http://localhost:8000/play.html`.

<details>
<summary><b>All commands</b></summary>

| Command | What it does |
|---|---|
| `demo [--quick] [--out DIR]` | Offline end-to-end run: generate, validate, oracle and random baselines, report, PASS/FAIL summary |
| `reproduce [--data DIR]` | No key: regenerate the reference run from its seed, re-grade every recorded Claude reply (`samples/replay/`), compare each verdict with the published one |
| `tui [--data DIR] [--once] [--task ID] [--wrong]` | Terminal dashboard: tasks, image, every model's reply and failure mode, evidence, leaderboard |
| `generate --out DIR --n N --seed S [--generators a,b]` | Build a verified dataset: `tasks.jsonl`, `public_tasks.jsonl`, `images/`, `rejected.jsonl`, `manifest.json` |
| `validate --data DIR [--out FILE]` | Re-verify every task from its PNG, check image hashes, regenerate a sample from the seed and compare pixels and bytes |
| `eval --data DIR --model M [--model-id X] [--blind] [--max-calls N] [--replay DIR]` | Run a model or control with an on-disk cache, grade by rule, write `results/<model>.jsonl`; `--replay` grades recorded replies instead of calling the model |
| `rescore --data DIR` | Re-grade every stored reply with the current grader, without calling a model |
| `diagnose --data DIR [--json FILE]` | Assign a failure mode to every wrong answer, computed from the scene |
| `report --data DIR` | Variation metrics and an HTML report: accuracy by generator and level, rejections, failure gallery |
| `export --data DIR --out samples` | Self-contained sample: site, playground, report, evidence, results, tasks with images |
| `sweep --out DIR --generator G --param P --values a,b,… --models …` | Vary one knob with the rest fixed, evaluate models at each value, plot with 95% intervals |
| `boundary --out DIR --generator G --param P --lo A --hi B --model M` | Bisection for the value where a model's accuracy crosses 50% |
| `audit --data DIR` / `audit-summary --file audit.json` | Page for checking labels by eye; summarise the marks as a label-accuracy estimate |
| `docs --data DIR` | Regenerate the results tables in README.md and docs/TECHNICAL.md from the data |
</details>

## Repository

| Path | Contents |
|---|---|
| [`vtf/`](vtf/) | the factory (`factory.py`, `generators/`), validation, model adapters and blind control (`models.py`), evaluation and replay (`evaluate.py`), grader, statistics, `diagnose.py`, sweeps, report, site and playground, terminal dashboard (`tui.py`) |
| [`samples/`](samples/) | the results site and playground (served at the live URL), 317 sample tasks with images, `public_tasks.jsonl`, every model reply (and `replay/`, every reply on the full run for `vtf reproduce`), full-run `validation.json`, `manifest.json`, `rejected.jsonl`, `failure_modes.json`, sweeps |
| [`docs/`](docs/) | [TECHNICAL.md](docs/TECHNICAL.md) (design, assumptions, limits, reused components), [JUDGING.md](docs/JUDGING.md), [DATASET.md](docs/DATASET.md), [DEMO.md](docs/DEMO.md), [evidence/](docs/evidence/) (test log, mutants, cross-platform), the solution deck |
| [`tests/`](tests/) | 109 tests: determinism, pixel re-verification, every guard, grader cases, statistics, keyless replay, the terminal dashboard in a real pseudo-terminal, JS/Python grader parity, playground end to end |
| [`scripts/`](scripts/) | `mutate.py` (source mutation testing), `mutation_report.py` (data mutation testing) |
| [`.devcontainer/`](.devcontainer/), [`Dockerfile`](Dockerfile), [`.env.example`](.env.example) | Codespaces setup, the pinned image CI publishes to GHCR, and the keys the model adapters read |
| [`demo/`](demo/) | the scripts that recorded the demo videos |

## Engineering notes

- **Deterministic:** each slot's seed is `sha256(seed, generator, slot, attempt)`; fonts come from matplotlib's bundled
  DejaVu, text uses Pillow's basic layout engine wherever it runs, and PNGs are saved without timestamps: the same seed
  gives the same bytes on one machine, and the same scenes, questions and answers on any machine.
- **Grading is rule-based:** integer, numeric with tolerance, boolean, enum (whole-word match against the known choices,
  hedged answers rejected) and time (12-hour, circular tolerance). No LLM judge.
- **Bias controls:** question types are picked least-used-first, and boolean answers are balanced per generator (the blind
  control confirms it: 51% on yes/no).
- **Plugins:** a new generator implements `sample / render / questions / ambiguity / verify` (`vtf/generators/base.py`)
  and is registered in `vtf/generators/__init__.py`.
- **What a model sees:** `public_tasks.jsonl` holds the question, answer type, choices and image, never the answer or
  the scene parameters ([docs/DATASET.md](docs/DATASET.md)).
- **Replay that cannot be fooled:** every recorded reply carries hashes of its scene, prompt and decoded pixels.
  `vtf eval --replay` refuses any difference (exit 2); `vtf reproduce` grades a reply only where the scene and prompt
  match, and counts edge pixels that moved on another CPU
  ([cross-platform evidence](docs/evidence/cross-platform.md)).
- **Tests that are tested:** 35 single-line bugs are planted one at a time in verifiers, filters, grader, statistics,
  pipeline and replay; CI fails unless every one is caught ([`scripts/mutate.py`](scripts/mutate.py)).
- **Configuration:** keys come from the environment or `.env` ([`.env.example`](.env.example)); nothing else is needed
  for the offline commands. Failed model calls are recorded as errors, never counted as wrong answers.

## Models and tools

- **Evaluated:** Claude Opus 5.5, Sonnet 5.5 and Haiku 5.5 through Claude Code, plus oracle, random and blind controls.
  Adapters also exist for the Anthropic, OpenAI and Gemini APIs and for Ollama. All model runs together cost about
  $162 at list price on the Claude Code plan, including the blind controls.
- **Libraries:** numpy, matplotlib, Pillow, scipy, networkx; pytest, ruff, Playwright (playground test).
- **AI assistance:** the code was written with Claude Code (Anthropic) as a coding assistant. No model generates tasks or
  answers: every answer comes from the scene parameters and is confirmed from the pixels. The demo narration was
  synthesised with Deepgram text-to-speech.

## Licence

Code: [MIT](LICENSE). Generated data and results in `samples/` and `docs/evidence/`: CC BY 4.0.
