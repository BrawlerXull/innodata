# Evidence by judging criterion

Each criterion of the Innodata AI Hackathon rubric, with the evidence that addresses it. All links are relative to the repository root. The results can also be browsed without cloning at https://visual-task-factory.vercel.app, and the [3-minute demo video](https://youtu.be/eDwBUAnHsMU) walks through each criterion.

## Working Implementation (25%)

| Claim | Evidence |
|---|---|
| Installs and runs with one command | `pip install -e ".[claude,dev]"`, then `vtf demo` ([README › Quick start](../README.md#quick-start)) |
| Runs in Docker, as judges will | CI job `docker` builds the image and runs the tests and a 70-task smoke run inside it on every push ([`.github/workflows/tests.yml`](../.github/workflows/tests.yml)) |
| Runs from a fresh clone | Every push: lint, 65 tests, and a 70-task end-to-end smoke run in CI ([`.github/workflows/tests.yml`](../.github/workflows/tests.yml)) |
| Full pipeline | `generate → validate → eval → report → export`, plus `sweep`, `boundary`, `audit` ([`vtf/cli.py`](../vtf/cli.py)) |
| Real model evaluation | Claude Opus 5.5 and Haiku 5.5 on all 980 tasks, Sonnet 5.5 on 272, via the Claude Code CLI, with API, OpenAI, Gemini and Ollama adapters ([`vtf/models.py`](../vtf/models.py)) |
| Outputs you can look at without running anything | [`samples/`](../samples/): report, gallery, per-task results, 314 tasks with images |

## Accuracy & Validation (25%)

| Claim | Evidence |
|---|---|
| Ground truth by construction | Answers are computed from scene parameters; models are never asked for them ([`vtf/generators/`](../vtf/generators/)) |
| Independent verification from pixels | A second code path per generator re-derives every answer from the PNG ([README › Generators](../README.md#generators)); 980/980 pass ([`samples/validation.json`](../samples/validation.json)) |
| The verifier isn't a rubber stamp | Tests corrupt answers and require the verifier to reject every one, for every generator, at levels 3 and 7 ([`tests/test_factory.py`](../tests/test_factory.py), `test_verifier_catches_wrong_answers`) |
| Mutation testing | Wrong labels, wrong images and a broken verifier introduced on purpose: 99.7% of wrong labels caught, with the 5 misses and the table verifier's blind spot explained ([`docs/evidence/mutation.txt`](evidence/mutation.txt), [TECHNICAL §11](TECHNICAL.md#11-validation-evidence-index)) |
| Test and validation logs | [`docs/evidence/pytest.txt`](evidence/pytest.txt) (65 passed), [`docs/evidence/validate.txt`](evidence/validate.txt) (980/980 re-verified, 0 determinism failures) |
| Ambiguous items removed | 316 candidates rejected, each with its stage and reason ([`samples/rejected.jsonl`](../samples/rejected.jsonl)); filters listed in [README › Ambiguity filters](../README.md#ambiguity-filters) |
| Failures audited | Six apparent model failures traced to dataset ambiguities, each now filtered with a regression test ([TECHNICAL §3](TECHNICAL.md#3-ambiguity-filters-could-a-careful-human-answer-it)) |
| Reproducible | Byte-identical regeneration from the seed; image hashes in [`samples/manifest.json`](../samples/manifest.json) |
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
| Statistics | Wilson intervals, exact McNemar, Fisher and sign tests ([`vtf/stats.py`](../vtf/stats.py)) |
| Engineering hygiene | Plugin generators, `pyproject` packaging, Dockerfile, `ruff` lint, 65 tests, CI |

## Practical Impact & Clarity (15%)

| Claim | Evidence |
|---|---|
| Actionable findings | [README › Key findings](../README.md#key-findings): where each model's counting breaks down, how it fails (Haiku under-counts subsets), and what doesn't fool it (truncated axes) |
| Honest negative results | Truncated axes have no effect over 100 charts per arm; wire count barely matters once ambiguity is filtered; step-by-step counting prompts do not significantly help |
| Clear write-up | [docs/TECHNICAL.md](TECHNICAL.md), with a limitations section |
| Demo | Videos: [3-minute demo](https://youtu.be/eDwBUAnHsMU) · [full walkthrough, 8½ min](https://youtu.be/qGHS2aA8a7Y); live-demo script with verified commands: [docs/DEMO.md](DEMO.md) |
| Reusable by others | Write a new generator by implementing five methods; every experiment reproduces with one command |
