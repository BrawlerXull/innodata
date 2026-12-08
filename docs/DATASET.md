# Dataset format

A dataset is a folder written by `vtf generate` (or `vtf demo`). [`samples/`](../samples/) is a self-contained excerpt
of the reference run in the same format. Every file is plain JSON or JSON Lines (one object per line).

```
<dataset>/
  tasks.jsonl          full task records: question, answer, scene parameters, verification
  public_tasks.jsonl   the same tasks as a model under test sees them: no answer, no parameters
  images/<id>.png      one image per task
  rejected.jsonl       every candidate that was rejected, with its stage and reason
  manifest.json        config, library versions, SHA-256 of tasks.jsonl and of every image
  validation.json      written by `vtf validate`: re-verification, hashes, determinism
  responses/<model>/   on-disk reply cache, keyed by task id + hash(prompt + image)
  replay/<model>.jsonl recorded replies for keyless re-grading (shipped in samples/)
  results/<model>.jsonl  graded replies, one file per model or control
  report/              written by `vtf report`
```

## Task record (`tasks.jsonl`)

```json
{"id": "bar_chart-00000", "generator": "bar_chart", "difficulty": 1, "seed": 7, "attempt": 0,
 "image": "images/bar_chart-00000.png", "image_sha256": "51549c81…",
 "qtype": "value_of", "question": "What is the value of Mumbai?",
 "answer": 30, "answer_type": "float", "tolerance": 0.5, "choices": null,
 "skills": ["chart_reading", "value_reading"], "qa_meta": {"args": {"a": "Mumbai"}},
 "params": {"categories": ["Nagpur", "Mumbai", "Tezpur"], "values": [87, 30, 63], "axis_min": 0, "…": "…"},
 "render_meta": {"baseline": 440.94, "px_per_unit": 4.04, "centers": [137.9, 338.4, 538.8], "…": "…"},
 "verification": {"method": "pixel-measured bar lengths -> recomputed answer", "derived": 29.92,
                  "detail": "max bar err 0.3px", "passed": true}}
```

| Field | Meaning |
|---|---|
| `id` | `<generator>-<slot>`; the slot number and `seed` regenerate the same scene, question and answer on any machine |
| `difficulty` | level 1–7; each generator's knobs scale with it |
| `qtype`, `question` | question type and its wording |
| `answer`, `answer_type` | the ground truth, computed from `params`. Types: `int`, `float`, `bool`, `enum` (one of `choices`), `time` (12-hour `H:MM`) |
| `tolerance` | accepted absolute error for `int`/`float`, minutes for `time` |
| `choices` | the valid labels for `enum` answers (bar names, wire terminals, colours…) |
| `skills` | what the question exercises: `counting`, `line_tracing`, `mirror_reasoning`, `multi_hop`, … |
| `params` | the scene, i.e. the ground truth the image was drawn from |
| `render_meta` | calibration recorded while drawing (axis scale, centres, cell text) used by the verifier |
| `verification` | the independent second code path: how the answer was re-derived from the pixels, and what it found |

## Public task record (`public_tasks.jsonl`)

What a model may see: `id`, `generator`, `difficulty`, `qtype`, `question`, `answer_type`, `choices`, `tolerance`,
`skills`, `image`, `image_sha256`. The answer, scene parameters and verification are left out, so this file can be
handed to an evaluation harness as is.

## Result record (`results/<model>.jsonl`)

```json
{"id": "crowd-00488", "generator": "crowd", "difficulty": 7, "qtype": "count_color", "skills": ["counting", "…"],
 "gold": 32, "raw": "{\"answer\": 22}", "pred": 22.0, "correct": false, "error": null, "latency_s": 7.35,
 "meta": {"cost_usd": 0.0022, "models": ["claude-haiku-5-5"], "tool_calls": [{"name": "Read", "input": {"file_path": ".../image.png"}}]}}
```

`raw` is the model's full reply, so `vtf rescore` can re-grade it after a grader change without calling the model.
`error` is set when the call failed; failed calls are excluded from accuracy, never counted as wrong. Controls use the
same format: `oracle`, `random`, and `<model>-blind` (the same model with the image withheld).

## Recorded replies (`samples/replay/<model>.jsonl`)

```json
{"id": "wires-00195", "scene": "06116ecc387976e1", "prompt": "82a313d34c1d2f48", "pixels": "449a2afc160ad2b2",
 "key": "85a87337ebf1", "raw": "{\"answer\": \"H\"}", "latency_s": 11.434, "cost_usd": 0.00304}
```

Every reply a Claude model gave on the full reference run, without tool traces (760 KB for 4,192 replies). `prompt` is
a hash of the exact prompt, `scene` of the scene parameters (and so of the answer), and `pixels` of the decoded image
pixels (size + RGBA), which does not depend on how a PNG compressor packed them; `key` is the on-disk cache key the
reply was stored under. `vtf eval --replay` refuses any difference (exit code 2, nothing graded). `vtf reproduce` never
grades a reply on a task whose scene or prompt differs, and lists tasks whose pixels differ at anti-aliased edges on
another CPU ([cross-platform evidence](evidence/cross-platform.md)).

## Rejected candidate (`rejected.jsonl`)

```json
{"slot": 29, "generator": "shapes", "difficulty": 5, "attempt": 0, "stage": "ambiguity", "qtype": "largest_color",
 "reason": "largest shape is not >=25% bigger than the runner-up"}
```

`stage` is one of `sample` (no valid layout), `duplicate`, `scene_ambiguity`, `ambiguity`, `verify` (the pixel path
disagreed; `derived` and `stored` are recorded) or `no_valid_question`.

## Failure modes (`samples/failure_modes.json`, `vtf diagnose --json`)

For every model: the number of answered and wrong tasks, the count per failure mode, up to five examples per mode, and
`crossing_test` (wrong wire traces that ended on a crossing wire, the number expected by chance, and the exact p-value).
`modes` maps each failure-mode name to its definition.

## Playground download

The browser playground's "Download results" gives one JSON object per task: `model`, `blind`, `id`, `generator`,
`difficulty`, `qtype`, `gold`, `raw`, `pred`, `correct`, `error`, `ms`.

## Licence

The generated data and results are released under CC BY 4.0; the code under MIT ([LICENSE](../LICENSE)).
