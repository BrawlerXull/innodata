# Visual Task Factory: technical write-up

**Challenge 02: Visual Task Factory.** Build a pipeline that generates visual tasks with independently verified answers, and use it to show where multimodal models succeed or struggle.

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

**Two filters were added because model failures exposed dataset ambiguity:**
- **Hand-swappable clocks.** Opus answered 4:47 for 9:24. With near-equal hands, swapping hour and minute gives another valid time, so both readings fit the image. These clocks are now rejected, with a regression test.
- **Clutter specks.** Opus answered "1 other red shape" where the expected answer was 0. A 4-px red clutter speck was arguably a shape. Clutter is now neutral grey, and the question says to ignore it.

- **Wire junctions and "kisses".** Several Level 7 wire scenes were missed by *both* models, each with a different answer, which hints at ambiguity. Looking closer, they had crossings bunched into a junction, a wire bottoming out exactly where it touched another, or two wires running about 10 px apart through a bend. The rule was tightened: wires that pass within 14 px of each other must cross at 40° or more, and both must be nearly straight there (under 30° of turn within 12 px). Crossings must also be at least 18 px apart.

- **Rotated squares read as "diamonds".** Opus's step-by-step replies listed "squares" and "diamonds" separately. Across all runs, questions about squares scored 59% vs 78% for other shapes (Fisher p = 0.002), and the square errors were almost all under-counts (31 under vs 3 over): models were leaving out tilted squares. Square questions now say "squares (including tilted ones)" whenever squares may be rotated. After re-running the affected questions, squares score 86% vs 79% for other shapes (p = 0.19, no longer worse). This fix also *weakened* an earlier finding: Haiku's subset under-count fell from p = 0.0002 to p = 0.01. It is still significant, but part of it had been the naming problem.

Auditing each model failure is therefore part of the pipeline: **a wrong answer is either a model weakness or a dataset bug, and both are worth finding.**

**A caveat about this process.** Tightening a filter after looking at model failures could make the benchmark easier by quietly removing hard-but-fair items. To guard against that, every filter is stated as a visual criterion (pixels, degrees), not as "the models got it wrong". The rejection rates are reported, and the rule is applied to every scene. For transparency: the final wire rule also rejects about 40% of scenes that Haiku answered correctly, so it is not targeted at failures. Opus still misses wire traces on scenes that pass it.

## 4. Variation, without cosmetic duplication

- **Coverage:** 7 generators × 7 levels × 20 tasks, so 980 in the reference run, covering 21 skills and 40 question types.
- **Balance:** question types are chosen least-used-first (normalised entropy ≥ 0.93 per generator), and boolean answers are balanced to about 48% true.
- **Uniqueness:** 0 duplicate images (the factory rejects exact duplicates); the perceptual-hash near-duplicate rate is 0.2%.
- **Difficulty is real, not cosmetic:** levels 6–7 ask only question types that stay hard as scenes get busier. A separate set of **weak-spot families** probes known vision-language-model gaps: dense counting, line tracing, mirror reasoning, misleading (truncated) axes, and multi-step questions.

## 5. Reproducibility

Each slot's seed is `sha256(seed, generator, slot, attempt)`. Fonts come bundled with matplotlib, and PNGs are written without metadata. `validate` regenerates a sample of slots and compares image bytes and parameters, with 0 failures. `manifest.json` stores the SHA-256 of every image and of `tasks.jsonl`.

## 6. Evaluation method

- **Grading is rule-based:** integers, numbers with a tolerance, booleans, enums (whole-word match against the known choices), and 12-hour times with circular tolerance. It tolerates malformed JSON. An oracle run through the grader must score 100%.
- **Models:** Claude via the local **Claude Code CLI**, which uses the Claude Code plan rather than API keys. The Claude API, OpenAI, Gemini and Ollama adapters are included too.
- **Isolation:** each image is copied alone into an empty temp folder, only the `Read` tool is allowed, and every tool call is logged and audited. Any read other than the image counts as an error.
- **Statistics:** 95% Wilson intervals for every accuracy, and exact McNemar tests for paired model comparisons on shared tasks.

## 7. Results

Reference run: **980 tasks** (7 generators × 7 levels × 20, seed 7).

- **Pixel re-verification:** 980/980.
- **Determinism:** 0 failures in 50 regenerated slots.
- **Rejected candidates:** 316 (24% of all candidates).
- **Baselines:** oracle 100%; random 14.9%.

**Models.** Both are Claude, run through the Claude Code CLI on the Claude Code plan. Accuracy is shown with 95% Wilson intervals.

| Question family | Claude Opus 5.5 | Claude Haiku 5.5 |
|---|---|---|
| Standard (original question types, all levels) | 100% [94–100] (n=60) | 93% [89–96] (n=180) |
| Dense counting | 100% [91–100] (n=38) | **86% [75–93] (n=59)** |
| Line tracing | 97% [84–99] (n=32) | 91% [80–96] (n=55) |
| Mirror reasoning | 100% [84–100] (n=20) | 100% [84–100] (n=20) |
| Misleading axis | 100% [72–100] (n=10) | 91% [62–98] (n=11) |
| Multi-step | 100% [86–100] (n=24) | 94% [81–98] (n=35) |
| **Overall** | **99% [97–100] (n=184)** | **92% [89–95] (n=360)** |

**Paired comparison on the 184 shared tasks.** Opus is right where Haiku is wrong 17 times; Haiku is right where Opus is wrong 0 times. Exact McNemar p = 2×10⁻⁵. Dense counting alone is 5 to 0 (p = 0.06).

**What the results show:**

1. The original question types are **saturated for Opus 5.5** at every difficulty level, even 24-bar charts at 0.6% separation and sums over 24 table rows.
2. **Dense counting is the clearest weakness for the smaller model.** Haiku gave 22 for 32 orange objects, 33 for 7 red dots, and 22 for 10 blue dots. Its accuracy falls from 96% at levels 1–4 to 75–89% at levels 5–7. Opus counted all 38 correctly, up to 149 objects.
3. **Opus's only miss is a level-7 line-tracing item** that passes every filter. Haiku missed it too, with a different answer, so it is flagged for a human check rather than filtered again. Line tracing is also Haiku's second-weakest family, though the difference from Opus isn't significant on this sample (p = 0.25).
4. **Mirror reasoning was not a weakness for either model** (20/20 each). Nor was the misleading axis: the targeted experiment in §7.1 (100 charts per arm) found no effect.
5. **Auditing failures found five dataset ambiguities:** hand-swappable clocks, coloured clutter, wire junctions, wire near-touches, and rotated squares read as diamonds. The filters for each are described in section 3.

Total model usage for these runs was about $18 at list price (about $33 including answers superseded by the ambiguity fixes), billed against the Claude Code plan rather than API credits.

### 7.1 Controlled experiments and failure boundaries

`vtf sweep` pins one generator setting (through `Generator.with_overrides`), can force one question type, and evaluates models on identical scenes at each value. `vtf boundary` bisects a numeric setting to find where a model's accuracy crosses 50%. If the model is still above target at the top of the range, it widens the range first. Every point is cached and shared with sweeps.

**Counting (crowd, level 7, 12 scenes per value, 16 values from 10 to 225 objects):**

- **Failure points:** Haiku starts slipping at about 100 objects, hovers at 50–83% up to 141, and drops to 25% at 150; bisection puts its 50% crossing at 141–150. Opus crosses between 206 and 225.
- **Before and after:** Haiku goes from 83% [72–91] at 80 or fewer objects to 45% [36–54] at 100 or more (Fisher p < 10⁻⁶). Opus goes from 98% [91–100] to 82% [74–88] (p < 0.001).
- **Failure modes differ.** Opus's errors are near-misses, with a mean relative error of 2.5% or less even at 225 objects; in the 46-object cases it answered 45. Haiku misestimates grossly: 18–46% on average from 150 objects up.
- **Error direction (sign tests on wrong answers at n ≥ 100):** Haiku over-counts totals (24 over vs 11 under, p = 0.04) but under-counts colour or colour-and-kind subsets (23 under vs 8 over, p = 0.01). That points to a filtering failure, dropping members of the target subset, rather than simple estimation noise. Opus shows no significant bias (totals 6 over vs 4 under, subsets 3 vs 9).
- **Head to head on the same scenes:** Opus beats Haiku 8 to 0 at 150 objects (McNemar p = 0.008) and 5 to 0 at 187 (p = 0.06).
- **Other observations:**
  - Haiku answered 11 for exactly 10 well-separated objects in 4 of 12 scenes.
  - One Opus error counted small rotated orange squares as "dots". Telling shapes apart at about 12 px is a real perceptual factor that this generator does not filter.
- **Caveat:** with 12 scenes per point, each boundary is uncertain by roughly ±1 bisection step.

**Line tracing (wires, level 7 layout, trace questions, 12 scenes per value, 3–9 wires):**

- Opus scored 96% at both 3–5 and 8–9 wires; Haiku 96% → 88% (Fisher p = 0.61). With ambiguous geometry filtered out, the number of wires barely matters.
- The two scenes both models missed each contain a sharp V-shaped bend next to another wire. In one, both models gave the same wrong answer. That matches every earlier wire item both models missed, so local bend geometry, not wire count, is what makes tracing hard.
- The filter is deliberately not tightened a third time; these items are flagged for the human audit.
- The generator caps at 9 wires, because beyond that the layout search rarely finds steep crossings on a 480 px canvas.

**Prompting (crowd, the same 72 scenes at 100–225 objects, `direct` vs `reason` prompt):**

- The `reason` prompt asks the model to work step by step, counting region by region with a running tally, before the final JSON.
- Haiku went from 38% [27–49] to 40% [30–52], with 10 answers fixed and 8 broken (McNemar p = 0.82). Opus went from 69% [58–79] to 75% [64–84], 9 fixed and 5 broken (p = 0.42).
- The effect changes sign across object counts (Haiku: 25% → 50% at 150 objects, but 25% → 0% at 187).
- All 144 reasoning replies parsed.
- **Conclusion:** prompting for an explicit counting procedure is not a reliable fix for dense counting with these models, which already think adaptively.

**Truncated axis (bar_chart, ratio questions, values from 55–100% of scale in both arms):**

- On truncated charts, the bar-length ratio exaggerates the true ratio 1.4–11.7× (median 2.5×).
- With 100 charts per arm, Haiku scored 99% [95–100] zero-based and 100% [96–100] truncated (p = 1.0). An earlier 20-per-arm run's 17/20 dip (p = 0.23) was noise. Opus scored 20/20 in both arms of the small run.
- **Conclusion:** truncation is *not* a weakness for them. That is consistent with reading values from the axis labels rather than comparing bar lengths. That is a useful negative result for anyone designing chart tests.

The experiments used about $51 at list price for the answers reported here (about $55 including superseded answers), on the Claude Code plan.

## 8. Limitations and next steps

- Results are from Claude models running inside the Claude Code harness, not bare API calls. Samples are a few hundred questions per model.
- The table generator is verified from the drawn strings, not from pixels. Adding OCR would make it as independent as the others.
- The wire tracer's rejections might skew toward tracer-friendly scenes; worth measuring.
- Next steps:
  - more question phrasings, checked so the answer stays the same;
  - run `vtf boundary` on more settings (bar separation, table rows) and with more scenes per point, for tighter boundaries;
  - a wire generator that deliberately varies bend sharpness near crossings, to test the V-bend hypothesis directly (it would need a larger canvas);
  - open-weight models through Ollama;
  - complete the human label audit (`vtf audit`, page included in `samples/audit/`).
