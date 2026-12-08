# Visual Task Factory: technical write-up

**Challenge 02: Visual Task Factory.** Build a pipeline that generates visual tasks with independently verified answers, and use it to show where multimodal models succeed or struggle.

**The visual problem and why it matters.** Businesses increasingly hand vision models the images that carry numbers and structure: charts in reports, tables in scanned documents, gauges and clocks, network and wiring diagrams, crowded scenes to count. A misread value in these images is a silent error that flows into downstream decisions. Teams choosing a model need to know *which* of these readings it can be trusted with, and *at what level of clutter* it starts to fail. Hand-labelled benchmarks are slow to make, contain label errors, and leak into training data. This project's image families are charts, tables, clocks, object crowds, shapes, graphs and wires. For each, it generates fresh tasks with answers that are provably correct, at controlled difficulty, and measures where each model breaks.

## 1. The idea in one paragraph

Every task starts as a set of **scene parameters**, which are the ground truth. The parameters are rendered to a PNG, and a question is generated whose answer is computed from the parameters. A careful human might still be unable to answer it, so **ambiguity filters** reject those candidates. A **second, independent code path** then re-derives the answer *from the rendered pixels*, by measuring bars, counting connected components, reading hand angles, re-reading adjacency, or tracing wires. A task is kept only if both paths agree. The result is a dataset whose labels are correct by construction and checked against the image. It is also byte-reproducible from a seed, and it comes with an evaluation harness that grades models without an LLM judge.

```
seed ─► sample params ─► render PNG ─► question + answer (from params)
                                   └► ambiguity filter ─► pixel re-derivation ─► agree? ─► keep / log rejection
```

## 2. Generators and their independent verification

| Generator | What varies with difficulty (7 levels) | Independent check from the image |
|---|---|---|
| bar_chart | 3 → 24 bars, value gaps 20% → 0.6%, labels removed, horizontal, truncated axis | scan bar-colour pixels from the baseline → lengths → values via axis calibration |
| shapes | 3 → 42 objects, rotation, size spread, grey clutter specks | per-colour connected components and a rotation-invariant compactness classifier |
| clock | numerals → none, ticks → none, near-equal hands, distractor second hand, mirrored | polar ring sampling of dark pixels at two radii → hand angles → time (image is flipped back first if mirrored) |
| graph | 4 → 16 nodes, density, thin low-contrast edges | adjacency re-read from ink along every drawable node pair, then a plain BFS |
| table | 3 → 24 rows, 1 → 4 columns, font 20 → 11 px | recompute from the drawn cell strings, plus a text-overflow check per cell |
| crowd | 5 → 150 objects, 1 → 3 colours, 1 → 3 kinds | per-colour connected components (minimum gap guarantees no merges) |
| wires | 2 → 8 tangled wires, same colour from level 3 | a momentum pixel tracer follows ink from each terminal straight through crossings |

The tests prove the verifiers aren't rubber stamps: every generator's verifier **rejects deliberately corrupted answers** at levels 3 and 7.

## 3. Ambiguity filters (could a careful human answer it?)

The filters work in pixels, not data units. Two bars, or a bar and a threshold, must differ by at least 4 px. Clock hands must be at least 12° apart (25° when hands are nearly equal). Wires must cross at 40° or more and keep 16 px from other terminals. A graph non-edge that looks drawn (50% or more covered by ink) is rejected, and so are ties and equal counts. Every rejection is logged with its stage and reason: 24% of candidates in the reference run.

**Six fixes were made because model failures exposed dataset ambiguity.** Each has a regression test in [`tests/test_factory.py`](../tests/test_factory.py).
- **Hand-swappable clocks.** Opus answered 4:47 for 9:24. With near-equal hands, swapping hour and minute gives another valid time, so both readings fit the image. These clocks are now rejected, with a regression test.
- **Clutter specks.** Opus answered "1 other red shape" where the expected answer was 0. A 4-px red clutter speck was arguably a shape. Clutter is now neutral grey, and the question says to ignore it.

- **Wire junctions.** Several Level 7 wire scenes were missed by *both* models, each with a different answer, which hints at ambiguity. Some had crossings bunched together into what looked like a junction, where it is unclear which wire continues where. Crossings must now be at least 18 px apart.

- **Wire near-touches ("kisses").** Others had a wire bottoming out exactly where it touched another, or two wires running about 10 px apart through a bend, so a careful reader could follow the wrong one. Wires that pass within 14 px of each other must now cross at 40° or more, and both must be nearly straight there (under 30° of turn within 12 px).

- **Rotated squares read as "diamonds".** Opus's step-by-step replies listed "squares" and "diamonds" separately. Across all runs, questions about squares scored 59% vs 78% for other shapes (Fisher p = 0.002), and the square errors were almost all under-counts (31 under vs 3 over): models were leaving out tilted squares. Square questions now say "squares (including tilted ones)" whenever squares may be rotated. After re-running the affected questions, squares score 86% vs 79% for other shapes (p = 0.19, no longer worse). This fix also *weakened* an earlier finding: Haiku's subset under-count fell from p = 0.0002 to p = 0.01. It is still significant, but part of it had been the naming problem.

- **"Dots" read as any small mark.** Adding Sonnet showed an odd dip on *sparse* counting scenes: 33% at 10 objects. Its errors there were mostly questions about "dots": it answered 8 for 1 orange dot and 5 for 1 green dot, counting every small object of that colour. "Dot" is a reasonable word for any small mark, so the generator now says "circles". After re-running, Sonnet's small-scene accuracy rose (50% at 10 objects, 83% at 20), and an Opus error previously attributed to shape perception at about 12 px also disappeared: it had been this naming problem.

Auditing each model failure is therefore part of the pipeline: **a wrong answer is either a model weakness or a dataset bug, and both are worth finding.**

**A caveat about this process.** Tightening a filter after looking at model failures could make the benchmark easier by quietly removing hard-but-fair items. To guard against that, every filter is stated as a visual criterion (pixels, degrees), not as "the models got it wrong". The rejection rates are reported, and the rule is applied to every scene. For transparency: the final wire rule also rejects about 40% of scenes that Haiku answered correctly, so it is not targeted at failures. Opus still misses wire traces on scenes that pass it.

## 4. Variation, without cosmetic duplication

- **Coverage:** 7 generators × 7 levels × 20 tasks, so 980 in the reference run, covering 21 skills and 40 question types.
- **Balance:** question types are chosen least-used-first (normalised entropy ≥ 0.93 per generator), and boolean answers are balanced to about 48% true.
- **Uniqueness:** 0 duplicate images (the factory rejects exact duplicates); the perceptual-hash near-duplicate rate is 0.2%.
- **Difficulty is real, not cosmetic:** levels 6–7 ask only question types that stay hard as scenes get busier. A separate set of **weak-spot families** probes known vision-language-model gaps: dense counting, line tracing, mirror reasoning, misleading (truncated) axes, and multi-step questions.

## 5. Reproducibility

Each slot's seed is `sha256(seed, generator, slot, attempt)`. Fonts come bundled with matplotlib, text always uses Pillow's basic layout engine, and PNGs are written without metadata. `validate` regenerates a sample of slots and compares parameters and pixels, and reports how many are also byte-identical: 0 failures, and 50/50 byte-identical on the same machine. `manifest.json` stores the SHA-256 of every image and of `tasks.jsonl`, and the library versions that produced them. [`requirements-lock.txt`](../requirements-lock.txt) pins those versions; the Docker image and CI install them, and CI re-verifies the shipped sample on every push (`vtf validate --data samples`: 317/317 from pixels, 50/50 regenerated with the same scene; `validate` reports scene differences, edge-pixel drift and compression-only differences separately).

Across machines, CI regenerates the whole macOS reference run on Linux and re-grades every recorded Claude reply on it with no key (`vtf reproduce`). Scenes, questions and answers are identical for 980/980 tasks and every published verdict reproduces. Pixels are identical for most tasks; the rest differ only at a few anti-aliased edge pixels (at most 36, 0.013% of an image) that move with the CPU's floating point. Making it this close took one fix: Pillow silently switches to the Raqm text layout wherever libraqm is installed, which moved glyphs in 473 tasks on Linux, so the basic engine is now pinned. Details: [`docs/evidence/cross-platform.md`](evidence/cross-platform.md).

## 6. Evaluation method

- **Grading is rule-based:** integers, numbers with a tolerance, booleans, enums (whole-word match against the known choices), and 12-hour times with circular tolerance. It tolerates malformed JSON. An oracle run through the grader must score 100%.
- **Models:** Claude via the local **Claude Code CLI**, which uses the Claude Code plan rather than API keys. The Claude API, OpenAI, Gemini and Ollama adapters are included too.
- **Isolation:** each image is copied alone into an empty temp folder. `Read` is the only tool that exists for the call (`--tools Read`), no MCP servers are loaded (`--strict-mcp-config`), and skills and slash commands are disabled. Every tool call is logged and audited, and any read other than the image counts as an error. The audit earned its keep: in the full Opus run, two calls tried to load tools from the user's own MCP connectors (Figma, Claude Docs), which the CLI inherits by default. Both were rejected, and the flags above now prevent it. Neither attempt could have exposed answers.
- **Controls:** an oracle (the verified answer through the grader, must score 100%), a random guesser that sees only the answer type, and a **blind control** (`vtf eval --blind`): the same model and question with the image withheld, and a note asking for a best guess. The blind control measures how much of a score the question text alone explains. Opus and Haiku both score 12% blind on all 980 tasks, below the random guesser's 15%; yes/no questions sit at 51%, so boolean balancing leaves nothing to exploit.
- **Failure-mode attribution** (`vtf diagnose`, [`vtf/diagnose.py`](../vtf/diagnose.py)): every wrong answer is given one cause computed from the scene, not from the reply's wording. "Hands swapped" means the reply equals the time read with the hands exchanged; "mirror not undone" that it equals the reflected reading; "runner-up" that the reply is the next item in the true ranking; "switched at a crossing" that the reply's terminal belongs to a wire that crosses the asked wire in the scene geometry. Because many wires cross, the last one is tested against chance: for each wrong trace, the share of other wires that cross the asked one is the probability a random wrong terminal would be classed this way, and an exact Poisson-binomial tail gives the p-value.
- **Statistics:** 95% Wilson intervals for every accuracy, and exact McNemar tests for paired model comparisons on shared tasks.
- **Same grader in the browser:** the playground (`samples/play.html`) grades with `vtf/site_assets/grade.js`, a port of `vtf/grading.py`. `tests/test_grade_parity.py` runs it under Node on every stored reply (over a thousand, including malformed ones) and requires identical verdicts and prompts.

## 7. Results

Reference run: **980 tasks** (7 generators × 7 levels × 20, seed 7). All tables in this section are generated from the results files by `vtf docs`.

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

**Models.** Three Claude models, run through the Claude Code CLI on the Claude Code plan:
- **Haiku 5.5** on all 980 tasks.
- **Opus 5.5** on all 980 tasks.
- **Sonnet 5.5** on a stratified 272: 4 tasks per generator × level cell, plus the 10 hardest tasks of each weak-spot question type.

Calls that failed, such as rate-limited ones, are not answers: they are excluded from every figure (`read_results`) rather than counted wrong.

Accuracy is shown with 95% Wilson intervals.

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

**Paired comparisons on shared tasks** (exact McNemar; stronger model first):

<!-- BEGIN:results-paired -->
| Comparison (shared tasks) | n | only first right | only second right | exact McNemar p |
|---|---|---|---|---|
| Claude Opus 5.5 vs Claude Haiku 5.5 | 980 | 47 | 3 | 3.7e-11 |
| Claude Opus 5.5 vs Claude Sonnet 5.5 | 272 | 13 | 0 | 0.00024 |
| Claude Sonnet 5.5 vs Claude Haiku 5.5 | 272 | 17 | 11 | 0.34 |
<!-- END:results-paired -->

**Blind control** (same model, image withheld) next to the random guesser, by answer kind:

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

**Failure modes, assigned by code** (`vtf diagnose`):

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

1. The original question types are **saturated for Opus 5.5** at every difficulty level (591/591), even 24-bar charts at 0.6% separation and sums over 24 table rows. Opus missed 5 of 980 tasks: three level 6–7 wire traces, all with a sharp bend next to another wire (on one, Haiku gave the same wrong answer, so it is flagged for the human audit), and two off-by-one counts on 9- and 10-object scenes. Those two were labelled correctly (checked by eye), and Opus answered one correctly when re-asked.
2. **Sonnet and Haiku are statistically tied on the main set** (17 vs 11 discordant answers, p = 0.34), and both trail Opus (13–0 and 47–3).
3. **On the main set, line tracing is the smaller models' weakest family** (Haiku 90%, Sonnet 91%). Dense counting averages 95% for Haiku across levels, but drops at the high end (85% at level 7). The counting sweep in §7.1 shows how sharply.
4. **Mirror reasoning was not a weakness** for any model. Nor was the misleading axis: the targeted experiment in §7.1 (100 charts per arm) found no effect.
5. **Auditing failures found six dataset ambiguities:** hand-swappable clocks, coloured clutter, wire junctions, wire near-touches, rotated squares read as diamonds, and "dots" read as any small mark. The fixes are described in section 3.

### 7.1 Controlled experiments and failure boundaries

`vtf sweep` pins one generator setting (through `Generator.with_overrides`), can force one question type, and evaluates models on identical scenes at each value. `vtf boundary` bisects a numeric setting to find where a model's accuracy crosses 50%. If the model is still above target at the top of the range, it widens the range first. Every point is cached and shared with sweeps.

**Counting (crowd, level 7, 12 scenes per value, 19 values from 10 to 225 objects; Haiku, Sonnet and Opus on identical scenes):**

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

<!-- BEGIN:sweep-crowd_n-stats -->
| Model | < 100 objects | ≥ 100 objects | Fisher p | totals over / under | subsets over / under |
|---|---|---|---|---|---|
| Claude Opus 5.5 | 100% [95–100] (n=72) | 78% [70–83] (n=156) | 6e-07 | 11 / 8 (p = 0.65) | 5 / 11 (p = 0.21) |
| Claude Haiku 5.5 | 86% [76–92] (n=72) | 40% [32–48] (n=156) | 2e-11 | 36 / 11 (p = 0.00035) | 8 / 39 (p = 5.5e-06) |
| Claude Sonnet 5.5 | 88% [78–93] (n=72) | 81% [74–86] (n=156) | 0.3 | 3 / 12 (p = 0.035) | 9 / 6 (p = 0.61) |
<!-- END:sweep-crowd_n-stats -->

- **Failure points:** Haiku starts slipping at about 100 objects, hovers around 50–83% up to 141, and falls away from 150 (bisection: 141–150). **Sonnet and Opus both cross 50% between 209 and 225**, so on counting Sonnet tracks Opus, not Haiku.
- **Failure modes differ.**
  - Opus's large-scene errors are near-misses (mean relative error ≤ 2.5%; e.g. 45 for 46, 163 for 162).
  - Haiku misestimates grossly, by 16–35% on average from 150 objects up.
  - Error direction (sign tests on wrong answers at 100 objects or more): Haiku over-counts totals but under-counts colour or colour-and-kind subsets. That is a filtering failure, dropping members of the target subset, rather than estimation noise. Sonnet leans towards under-counting totals. Opus shows no significant bias.
- **Oddities on sparse scenes:**
  - Haiku answered 11 for exactly 10 well-separated objects in 4 of 12 scenes.
  - Sonnet tends to come up one short on small counts (9 for 10, 2 for 3, 5 for 6). Neither the smallest object's size nor its distance from the edge distinguishes these scenes from the ones it gets right.
- **Caveat:** with 12 scenes per point, each boundary is uncertain by roughly ±1 bisection step.
- **Confirmation for Haiku** (36 scenes per value, independent seed 23): accuracy falls monotonically from 97% at 60 objects to 14% at 180, with the 50% crossing at 142–150, matching the 12-scene estimate.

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

**Line tracing (wires, level 7 layout, trace questions, 12 scenes per value, 3–9 wires):**

- Opus scored 96% at both 3–5 and 8–9 wires; Sonnet 96% → 92%; Haiku 96% → 88% (Fisher p = 0.61). With ambiguous geometry filtered out, the number of wires barely matters.
- The two scenes both models missed each contain a sharp V-shaped bend next to another wire. In one, both models gave the same wrong answer. That matches every earlier wire item both models missed, so local bend geometry, not wire count, is what makes tracing hard.
- The filter is deliberately not tightened a third time; these items are flagged for the human audit.
- The generator caps at 9 wires, because beyond that the layout search rarely finds steep crossings on a 480 px canvas.

**Prompting (crowd, the same 72 scenes at 100–225 objects, `direct` vs `reason` prompt):**

- The `reason` prompt asks the model to work step by step, counting region by region with a running tally, before the final JSON.

<!-- BEGIN:sweep-crowd_reason-summary -->
| Model | Direct | Step by step | Fixed / broken by step-by-step | McNemar p |
|---|---|---|---|---|
| Claude Opus 5.5 | 69% [58–79] (n=72) | 76% [65–85] (n=72) | 9 / 4 | 0.27 |
| Claude Haiku 5.5 | 39% [28–50] (n=72) | 42% [31–53] (n=72) | 9 / 7 | 0.8 |
| Claude Sonnet 5.5 | 74% [62–82] (n=72) | 71% [59–80] (n=72) | 4 / 6 | 0.75 |
<!-- END:sweep-crowd_reason-summary -->

- The effect changes sign across object counts (Haiku: 42% → 50% at 150 objects, but 17% → 8% at 187).
- All 144 reasoning replies parsed.
- Sonnet slightly worsened (74% → 71%).
- **Conclusion:** prompting for an explicit counting procedure is not a reliable fix for dense counting with these models, which already think adaptively.

**Truncated axis (bar_chart, ratio questions, values from 55–100% of scale in both arms):**

- On truncated charts, the bar-length ratio exaggerates the true ratio 1.4–11.7× (median 2.5×).
- With 100 charts per arm, Haiku scored 99% [95–100] zero-based and 100% [96–100] truncated (p = 1.0). An earlier 20-per-arm run's 17/20 dip (p = 0.23) was noise. Opus and Sonnet both scored 20/20 in each arm of the small run.
- **Conclusion:** truncation is *not* a weakness for them. That is consistent with reading values from the axis labels rather than comparing bar lengths. That is a useful negative result for anyone designing chart tests.

All model runs together cost about $141 at list price (including answers superseded by the ambiguity fixes), on the Claude Code plan.

## 8. Limitations and next steps

- Results are from Claude models running inside the Claude Code harness, not bare API calls. Samples are 980 questions for Opus and Haiku and 272 for Sonnet on the main set, and 12–36 scenes per sweep point.
- The table generator is verified from the drawn strings, not from pixels. Adding OCR would make it as independent as the others. The mutation report shows this directly: swapping in another table's image is never caught (0 of 335).
- Bar-chart value questions at levels 1–2, where values are printed on the bars, are checked from bar length to within 3 px. On tall scales that is several units, so a wrong label smaller than that would pass the pixel check: 5 of 388 deliberately wrong bar-chart labels were missed this way. Reading the printed label by OCR would close the gap.
- The wire tracer's rejections might skew toward tracer-friendly scenes; worth measuring.
- Next steps:
  - more question phrasings, checked so the answer stays the same;
  - run `vtf boundary` on more settings (bar separation, table rows) and with more scenes per point, for tighter boundaries;
  - a wire generator that deliberately varies bend sharpness near crossings, to test the V-bend hypothesis directly (it would need a larger canvas);
  - open-weight models through Ollama;
  - complete the human label audit (`vtf audit`, page included in `samples/audit/`).

## 9. Assumptions

- **Scene parameters are the ground truth.** The renderer is assumed to draw them faithfully. The pixel re-derivation exists to check exactly this assumption for every issued task.
- **A fair task is one a careful human could answer unambiguously** from the image at its rendered resolution. The ambiguity filters (section 3) encode this as pixel and angle thresholds, not as "a model got it wrong".
- **Grading tolerances match what the image shows.** Exact answers where values are printed (bar labels, table cells, counts). Otherwise a tolerance tied to the scale: 4% of the axis maximum for unlabelled bars (2% at levels 6–7), and 0–2 minutes for clocks (exact up to level 3, ±1 at levels 4–6, ±2 at level 7).
- **Rule-based grading is sufficient.** Every answer is an integer, number, boolean, choice or time, so no LLM judge is needed. The grader accepts slightly malformed JSON, so formatting slips are not counted as vision errors.
- **The Claude Code harness is representative.** Models were run through the Claude Code CLI with a single file-reading tool. Results may differ slightly from bare API calls (section 8).
- **Synthetic images transfer.** The scenes are clean and synthetic. A model failing here will fail on the messier real version too, but passing here does not prove it handles scans, photos or unusual chart styles.

## 10. Reused components, tools and models

**Libraries used by the pipeline** (all open source, installed from `pyproject.toml`):

| Component | Used for |
|---|---|
| numpy | pixel arrays, measurements in the verifiers |
| matplotlib | rendering bar charts; report and sweep figures |
| Pillow | rendering clocks, crowds, shapes, graphs, wires and tables; reading PNGs back |
| scipy (`ndimage`) | connected-component counting in the crowd and shapes verifiers |
| networkx | path, connectivity and component answers for the graph generator |
| pytest, ruff | tests and lint |
| anthropic, openai, google-genai (optional) | model adapters; the reported runs used the Claude Code CLI instead |

No dataset, benchmark or pretrained model is reused. Every image and label is generated by this code.

**Models evaluated:** Claude Opus 5.5, Claude Sonnet 5.5 and Claude Haiku 5.5, through the Claude Code CLI (`claude -p`). Why these: they form a size ladder within one model family, so differences reflect scale rather than vendor; and they were available without per-call API cost through the Claude Code plan. Adapters for the Claude API, OpenAI, Gemini and Ollama are included for anyone who wants to compare other models.

**Tools used to build and present the project** (declared as the participant guide asks):
- Claude Code (Claude Opus) as an AI coding assistant during development.
- Node.js (grader parity test) and Playwright with headless Chromium (playground end-to-end test) in CI.
- Deepgram text-to-speech (Flux, voice `flux-naveen-en`) for the demo video narration; Playwright and ffmpeg to record and encode it (`demo/`).
- Vercel to host the static results site (`samples/`).

## 11. Validation evidence index

| Evidence | Where |
|---|---|
| Pixel re-verification of all 980 tasks, image hashes, determinism check, rejection counts | [`samples/validation.json`](../samples/validation.json), log in [`docs/evidence/validate.txt`](evidence/validate.txt) |
| Every rejected candidate with its stage and reason | [`samples/rejected.jsonl`](../samples/rejected.jsonl) |
| Test log: 109 tests, including determinism, re-verification, grading, every verifier check and ambiguity filter, keyless replay (and that it fails closed), the terminal dashboard in a pseudo-terminal, JS/Python grader parity and the playground end to end | [`docs/evidence/pytest.txt`](evidence/pytest.txt) |
| **Source mutation testing**: 35 single-line defects seeded one at a time into verifiers, ambiguity filters, grader, statistics, pipeline and replay; all 35 killed, and CI fails if any survives | [`docs/evidence/mutants.md`](evidence/mutants.md), produced by [`scripts/mutate.py`](../scripts/mutate.py) |
| **Data mutation testing**: wrong labels, wrong images and a broken verifier, introduced on purpose | [`docs/evidence/mutation.txt`](evidence/mutation.txt), produced by [`scripts/mutation_report.py`](../scripts/mutation_report.py); the wrong-label check also runs on every push as `test_verifier_catches_wrong_answers` |
| Failure cases | report galleries ([`samples/report/`](../samples/report/index.html)), per-task replies in [`samples/results/`](../samples/results/) |
| Documented manual fixes | section 3: dataset ambiguities found by auditing model failures, each turned into a rule and a regression test |
| Execution in Docker | CI job `docker` builds the image, runs the tests, the default quick run and the sample re-validation inside it, and publishes it to `ghcr.io/brawlerxull/innodata` from `main` ([`.github/workflows/tests.yml`](../.github/workflows/tests.yml)) |
| Blind control and failure modes | full-run blind results in the README leaderboard; every wrong answer with its cause in [`samples/failure_modes.json`](../samples/failure_modes.json) |
| Human label audit | [`samples/audit/`](../samples/audit/index.html) page; summarise with `vtf audit-summary` |

**Mutation results** (8 scenes × 7 levels per generator, 1,707 issued tasks): 1,702 of 1,707 wrong labels were caught (99.7%). The 5 misses are the bar-chart case in section 8. A verifier that accepts everything catches none, which is how the CI test would fail. Swapping in another scene's image is caught 79% of the time overall. Some swaps legitimately keep the same answer (yes/no questions, equal counts), and the table verifier never notices because it reads the drawn strings (section 8).
