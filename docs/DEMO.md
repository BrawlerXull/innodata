# 3-minute demo script

A shot list for the demo video. Each step has what to **show**, what to **say**, and the command to run. Commands assume the repo root with the virtual environment set up (`pip install -e ".[claude,dev]"`). The data has been generated beforehand, so nothing waits on the network.

---

### 0:00–0:20 · The problem

**Show:** [`samples/gallery.png`](../samples/gallery.png) (one example per question family, with each model's answer in green or red).

**Say:** "Vision models describe pictures fluently. But how accurately do they *see*? To measure that you need questions whose answers are **guaranteed correct**. We built a factory that makes them."

### 0:20–0:50 · How a task is born

**Show:** the pipeline diagram at the top of the README, then run:

```bash
vtf generate --out data/live --n 14 --seed 3
```

**Say:** "Every image starts as parameters: that's the ground truth. We render it, ask a question, then a second, independent code path **re-derives the answer from the pixels**: measuring bars, counting connected components, reading clock hands, tracing wires. Only if both agree is the task kept. Anything a careful human couldn't answer is rejected, and the reason is logged."

**Show:** open `data/live/rejected.jsonl` and point at one reason, e.g. "hour and minute hands overlap".

### 0:50–1:20 · Proof the labels are right

```bash
vtf validate --data data/live
```

**Say:** "Validation re-verifies every task from its PNG and regenerates a sample from the seed. The PNGs come out **byte-identical**. On the full 980-task run that's 980 out of 980, with zero determinism failures. The tests even feed the verifier deliberately wrong answers, and it rejects every one."

### 1:20–2:10 · Where models fail

**Show:** [`samples/sweeps/crowd_n/sweep.png`](../samples/sweeps/crowd_n/sweep.png).

**Say:** "Then we ask Claude, through the local Claude Code CLI. Each image sits alone in an empty folder, and every tool call is audited, so the model can't peek at the answers. We vary one setting at a time. Here it's the number of objects. An adaptive search finds where each model breaks: **Haiku starts slipping at about 100 objects and falls below 50% by about 150; Sonnet and Opus hold out to about 215**. They also fail differently. Opus misses by one or two. Haiku over-counts totals but *under-counts* subsets like 'blue dots': it loses track of what it's filtering for."

**Show:** [`samples/sweeps/bar_truncation/sweep.png`](../samples/sweeps/bar_truncation/sweep.png).

**Say:** "And a negative result: charts whose truncated axis exaggerates ratios up to 11× **don't** fool them. 99% versus 100% over 200 charts."

### 2:10–2:40 · Failures are audited, not just counted

**Show:** the "What we found" section in the README, last bullet.

**Say:** "When a model 'fails', we check *why*. Six failures were really ambiguity in our own data. For example, a clock where swapping the near-identical hands gives another valid time. Each became a filter and a regression test. A wrong answer is either a model weakness or a dataset bug, and both are worth finding."

### 2:40–3:00 · Reuse it

```bash
vtf sweep --out data/sweeps/demo --generator crowd --param n --values 20,120 --n-per 4 --models oracle,random
```

**Say:** "Everything is a plugin: seven generators, seven difficulty levels, a CLI, a report, CI on every push. A new generator implements five methods. All of it is open, deterministic, and reproducible from a seed."

---

**Before recording:**
- Have https://visual-task-factory.vercel.app open in a tab: the summary page, report, gallery and experiment charts are all there.
- Pre-run `vtf demo --out data/demo --n 980` so the report and samples exist.
- Make the terminal font large.
- Open `samples/report/index.html` from a local server (`python -m http.server` in `samples/`) so its images load.
