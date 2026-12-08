# Evidence by judging criterion

Each criterion of the Innodata AI Hackathon rubric, with the evidence that addresses it. All links are relative to the repository root. The results can also be browsed without cloning at https://visual-task-factory.vercel.app, and the [3-minute demo video](https://youtu.be/eDwBUAnHsMU) walks through each criterion.

## Working Implementation (25%)

| Claim | Evidence |
|---|---|
| Installs and runs with one command | `pip install -e .`, then `vtf demo --quick`: 98 tasks generated, validated and scored in ~16 s with a PASS/FAIL summary, no API key ([README › Quick start](../README.md#quick-start)) |
| Runs in Docker, as judges will | Pre-built image `ghcr.io/brawlerxull/innodata`, published by CI from `main`; the `docker` job builds it and runs the tests, the default quick run and the sample re-validation inside it on every push. Library versions pinned to the reference run ([`requirements-lock.txt`](../requirements-lock.txt)) |
| Runs from a fresh clone | Every push: lint, 109 tests, a quick end-to-end run, re-verification of the shipped sample, mutation testing, the playground in headless Chromium, the keyless reproduction of the published scores, and the tests on Linux (Python 3.10, 3.12, 3.13), macOS and Windows ([`.github/workflows/tests.yml`](../.github/workflows/tests.yml)). Or open it in [Codespaces](https://codespaces.new/BrawlerXull/innodata?quickstart=1) with nothing to install |
| Try it without installing | [Playground](https://visual-task-factory.vercel.app/play.html): run any vision model (or the no-key oracle) on the sample tasks from the browser, graded by the same rules and compared with Claude on the same tasks |
| Full pipeline | `generate → validate → eval → report → export`, plus `sweep`, `boundary`, `audit`, `diagnose`, `rescore` ([`vtf/cli.py`](../vtf/cli.py)) |
| Real model evaluation | Claude Opus 5.5 and Haiku 5.5 on all 980 tasks, Sonnet 5.5 on 272, via the Claude Code CLI, with API, OpenAI, Gemini and Ollama adapters ([`vtf/models.py`](../vtf/models.py)) |
| Outputs you can look at without running anything | [`samples/`](../samples/): report, gallery, per-task results, 317 tasks with images, `public_tasks.jsonl` (what a model sees), `failure_modes.json` |

## Accuracy & Validation (25%)

| Claim | Evidence |
|---|---|
| Ground truth by construction | Answers are computed from scene parameters; models are never asked for them ([`vtf/generators/`](../vtf/generators/)) |
| Independent verification from pixels | A second code path per generator re-derives every answer from the PNG ([README › Generators](../README.md#generators)); 980/980 pass ([`samples/validation.json`](../samples/validation.json)) |
| The verifier isn't a rubber stamp | Tests corrupt answers and require the verifier to reject every one, for every generator, at levels 3 and 7 ([`tests/test_factory.py`](../tests/test_factory.py), `test_verifier_catches_wrong_answers`) |
| Mutation testing of the code | 35 seeded defects in verifiers, filters, grader, statistics, pipeline and replay, all killed; CI fails if one survives ([`docs/evidence/mutants.md`](evidence/mutants.md), [`scripts/mutate.py`](../scripts/mutate.py)) |
| Mutation testing of the data | Wrong labels, wrong images and a broken verifier introduced on purpose: 99.7% of wrong labels caught, with the 5 misses and the table verifier's blind spot explained ([`docs/evidence/mutation.txt`](evidence/mutation.txt), [TECHNICAL §11](TECHNICAL.md#11-validation-evidence-index)) |
| The image is needed | Blind control: the same models with the image withheld score 12% on all 980 tasks, below the 15% random guesser; yes/no at 51% ([README › Results](../README.md#results)) |
| Test and validation logs | [`docs/evidence/pytest.txt`](evidence/pytest.txt) (109 passed), [`docs/evidence/validate.txt`](evidence/validate.txt) (980/980 re-verified, 0 determinism failures) |
| Ambiguous items removed | 316 candidates rejected, each with its stage and reason ([`samples/rejected.jsonl`](../samples/rejected.jsonl)); filters listed in [README › Ambiguity filters](../README.md#ambiguity-filters) |
| Failures audited | Six apparent model failures traced to dataset ambiguities, each now filtered with a regression test ([TECHNICAL §3](TECHNICAL.md#3-ambiguity-filters-could-a-careful-human-answer-it)) |
| Reproducible | Byte-identical regeneration from the seed on one machine; on another OS the same scenes, questions and answers for 980/980 tasks ([cross-platform evidence](evidence/cross-platform.md)). `vtf reproduce` re-grades every recorded Claude reply with no key and matches every published verdict; image hashes in [`samples/manifest.json`](../samples/manifest.json) |
| Grading without an LLM judge | Rule-based grader with tolerances; an oracle run must score 100% ([`vtf/grading.py`](../vtf/grading.py)) |
| Human check available | Label-audit page that lists first the tasks several models missed, then a random sample, with a summary command ([`samples/audit/`](../samples/audit/)) |

## Meaningful Variation (20%)

| Claim | Evidence |
|---|---|
| Breadth | 7 generators, 40 question types, 21 skills, 7 difficulty levels |
| Difficulty that is real | Real settings (counts, separations, clutter, hand lengths, wire crossings), and levels 6–7 ask only question types that stay hard as scenes get busier; accuracy-by-difficulty chart in the report |
| No cosmetic duplication | 0 duplicate images (rejected at generation), a 0.22% near-duplicate rate, question-type entropy ≥ 0.93, booleans 48% true ([`samples/report/variation.json`](../samples/report/variation.json)) |
| Probes of known model weak spots | Dense counting, line tracing, mirror reasoning, misleading axes, multi-step questions |

## Originality & Engineering (15%)

| Claim | Evidence |
|---|---|
| Controlled experiments | `vtf sweep` holds everything fixed but one setting ([`vtf/sweep.py`](../vtf/sweep.py)) |
| Adaptive failure-boundary search | `vtf boundary` bisects to each model's 50% point: Haiku at 142–150 objects (confirmed with 36 scenes per point), Sonnet and Opus at about 215 |
| Leak-proof model isolation | One image per empty temp folder, `Read` only, every tool call audited ([`vtf/models.py`](../vtf/models.py), `ClaudeCode`) |
| Failure modes computed, not eyeballed | `vtf diagnose` gives every wrong answer one cause from the scene (hands swapped, runner-up, switched at a crossing…); Haiku's 14 of 14 wrong wire traces end on a crossing wire against 10.7 expected by chance, exact p = 0.01 ([`vtf/diagnose.py`](../vtf/diagnose.py)) |
| Statistics | Wilson intervals, exact McNemar, Fisher, sign and Poisson-binomial tests ([`vtf/stats.py`](../vtf/stats.py)) |
| Engineering hygiene | Plugin generators, `pyproject` packaging, pinned Dockerfile published to GHCR, `ruff` lint, 109 tests, mutation testing, 6 CI jobs across Linux, macOS and Windows, Codespaces devcontainer, MIT licence |

## Practical Impact & Clarity (15%)

| Claim | Evidence |
|---|---|
| Actionable findings | [README › What we found](../README.md#what-we-found): where each model's counting breaks down, how it fails (Haiku under-counts subsets), and what doesn't fool it (truncated axes) |
| Honest negative results | Truncated axes have no effect over 100 charts per arm; wire count barely matters once ambiguity is filtered; step-by-step counting prompts do not significantly help |
| Clear write-up | [docs/TECHNICAL.md](TECHNICAL.md), with a limitations section |
| Demo | Videos: [3-minute demo](https://youtu.be/eDwBUAnHsMU) · [full walkthrough, 8½ min](https://youtu.be/qGHS2aA8a7Y); live-demo script with verified commands: [docs/DEMO.md](DEMO.md) |
| Reusable by others | Write a new generator by implementing five methods; every experiment reproduces with one command |
