# Visual Task Factory

A reusable pipeline that **generates synthetic images and visual questions with independently verified answers**, then uses them to measure where multimodal AI models succeed or struggle. Built for Challenge 02 of the Innodata AI Hackathon 2026.

```
sample params ─► render PNG ─► ask question ─► ambiguity filter ─► verify answer from pixels ─► keep
 (seeded RNG)                 (answer comes    (could a human      (2nd, independent code path;
                               from params)     answer it?)         must agree with the params)
```

## Sample outputs

[`samples/`](samples/) holds outputs from the full 980-task run, so nothing needs to be run to see them:

- [`samples/report/index.html`](samples/report/index.html): the report, with model results, accuracy by difficulty, validation evidence, variation metrics and failure galleries.
- `validation.json`, `manifest.json` and `rejected.jsonl`: the full-run evidence.
- `results/`: per-task model answers.
- `tasks.jsonl` and `images/`: 148 example tasks. See [`samples/README.md`](samples/README.md).

## Quick start

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/python -m vtf demo --out data/demo --n 980
```

`demo` runs offline (no API keys). It generates 980 tasks (7 generators × 7 levels × 20), validates them, runs the oracle and random baselines, and writes `data/demo/report/index.html`.

To evaluate Claude **without an API key**, using your local Claude Code login:

```bash
.venv/bin/python -m vtf eval --data data/demo --model claude-code --per-qtype 4 --difficulties 5,6,7 --workers 6
```

`--per-qtype N` evaluates the N hardest tasks of each question type. `--qtypes`, `--generators` and `--difficulties` filter further. Results from several filtered runs accumulate in one results file.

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
| `export --data DIR --out samples` | Copy a small self-contained sample (report, validation evidence, model results, about 150 tasks with images) |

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
- **Clocks:** the two hands are within 12° (25° at levels 6–7) of each other; the hour question falls at :55 or later; or, at levels 6–7 where the hands are nearly the same length, **swapping the hands gives another valid time** (e.g. 9:24 and 4:47). A model failure exposed this last one; see below.
- **Wires:** two wires cross at less than 40°, a wire passes within 16 px of another terminal, or a wire has a kink (more than 90° of turn within 15 px).
- **Crowd:** a count question whose answer is 0.
- **Graphs:** a *non-edge* looks drawn (it is more than 50% covered by other lines, for example when nodes are collinear).
- **Shapes:** a tie in a count, the largest shape is not at least 25% bigger than the runner-up, or a left/right pair is less than 25 px apart.
- **Tables:** ties in a ranked column, or overflowing text.
- **Exact duplicate images** within a dataset.

## Results on the offline run (980 tasks = 7 generators × 7 levels × 20, seed 7)

| Check | Result |
|---|---|
| Re-verification from pixels | **980/980 (100%)** |
| Determinism (50 slots regenerated from `seed`, `slot`) | **0 failures**, byte-identical PNGs |
| Rejected candidates | 336 (question/scene ambiguity 180, no valid question 76, pixel verification disagreed 60, unplaceable scene 20) |
| Unique images | 980 / 980, near-duplicate rate (dHash ≤ 3 bits) 0.22% |
| Question-type balance (normalised entropy per generator) | ≥ 0.93 |
| Difficulty balance | 1.0 (100 tasks per level) |
| Boolean answers that are true | 47.9% (balanced, so "always yes" scores about 50%) |
| Oracle through the grader | 100% (grader sanity check) |
| Random baseline | 14.7% (chance floor) |

**Claude via Claude Code** (`--model claude-code`, on the Claude Code plan's usage, not API credits). Small samples, so treat these as indicative:

| Model | Original question types, levels 1–7 (earlier dataset versions) | Weak-spot question types (4 hardest per type, levels 5–7) |
|---|---|---|
| Claude Opus 5.5 | 55/55 | **39/40**: missed a wire trace with 8 tangled wires |
| Claude Haiku 5.5 | 29/30 | **32/40**: misses below |

Haiku's misses on the weak-spot questions:

| Task | Question | Expected | Haiku |
|---|---|---|---|
| crowd L7 | How many purple squares? (107 objects) | 9 | 4 |
| crowd L7 | How many red dots? (117 objects) | 7 | 33 |
| crowd L7 | How many orange objects? (120 objects) | 32 | 22 |
| crowd L7 | Count every object (129 objects) | 129 | 130 |
| bar_chart L7 | How many times larger is Lemon than Lychee? | 2.89 | 2.0 |
| bar_chart L7 | How many bars are above the average? | 12 | 11 |
| shapes L5 | How many other shapes have the same colour as the largest shape? (19 shapes) | 2 | 4 |
| wires L7 | Which letter connects to terminal 5? | G | H |

**What the failures say:**

1. The original question types are saturated for current Claude models, even at maximum clutter.
2. Questions aimed at known weak spots separate the two models: dense counting, line tracing, truncated axes and two-step questions. Haiku drops to 80%; Opus stays near the ceiling but does miss.
3. **Checking each failure is part of the pipeline.** Opus's first miss was a mirrored clock: it answered 4:47 where the stored answer was 9:24. Looking closer, both readings fit the image, because the level 6–7 hands are nearly the same length and swapping them gives another valid time. That was a dataset ambiguity, not a model error, so the generator now rejects hand-swappable times (with a regression test). Opus's remaining miss, the wire trace, was confirmed by hand and by the pixel tracer.

All of this is small-sample (40 questions per model) and runs inside the Claude Code harness. Larger runs give tighter numbers.

## Engineering notes

- **Deterministic:** each slot's seed is `sha256(seed, generator, slot, attempt)`. Fonts are loaded from matplotlib's bundled DejaVu, and PNGs are saved without timestamps, so the same seed gives the same bytes.
- **Grading is rule-based:** integer, numeric with tolerance, boolean, enum (whole-word match against the known choices), and time (12-hour, circular tolerance). No LLM judge.
- **Bias controls:** question types are picked least-used-first, and boolean answers are balanced per generator.
- **Plugins:** a new generator implements `sample / render / questions / ambiguity / verify` (see `vtf/generators/base.py`) and is registered in `vtf/generators/__init__.py`.
- **Cache:** model responses are cached under `responses/<model>/`, keyed by prompt plus image hash, so re-runs are free and reproducible.
- **Tests:** `pytest` (42 tests) covers determinism, pixel re-verification, duplicates, grader cases, the ambiguity filters, and that **the verifier rejects deliberately corrupted answers for every generator**.
