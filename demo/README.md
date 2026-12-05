# Demo video

Two cuts. The hackathon's FAQ and problem statement list no video or length requirement (submission is: working
solution, source code, setup instructions, sample outputs, validation evidence, brief technical explanation), so:

- **`visual-task-factory-demo-3min.mp4` (2:55, [YouTube](https://youtu.be/eDwBUAnHsMU))**: the submission cut, under the common 3-minute cap. Same five-criteria
  structure, one scene per criterion. Built from `short/script.json` and `short/record.py`
  (copy `tts.py` and `assemble.py` into `short/` and run them there); captions in `visual-task-factory-demo-3min.srt`.
- **`visual-task-factory-demo.mp4` (8:31, [YouTube](https://youtu.be/qGHS2aA8a7Y))**: the full walkthrough, described below.

`visual-task-factory-demo.mp4` (about 8½ minutes, 1920×1200, not committed: upload it to YouTube or Drive) is a real
recording of the CLI, the source and the results site. It is narrated by Deepgram Flux TTS (voice `flux-naveen-en`) and
has burned-in captions. The same captions are in `visual-task-factory-demo.srt` for players that take a subtitle file.

The video follows the hackathon's five judging criteria in order. Each chapter opens with a title card, and a badge in
the corner shows the current criterion.

| Chapter | Weight | What is shown |
|---|---|---|
| Intro | | The problem, and what Visual Task Factory does |
| 1 Working Implementation | 25% | README setup, `vtf --help`, `pytest` (64 passed); source of the pipeline, the generator interface and a pixel verifier; a live `vtf generate` + `vtf validate` run |
| 2 Accuracy & Validation | 25% | Certificate figures, a specimen task (reference vs pixel measurement), the verification chain, rejected candidates, the human label audit |
| 3 Meaningful Variation | 20% | The explorer filtered by generator and level (clock level 1 vs level 7, wires); the report's variation metrics |
| 4 Originality & Engineering | 15% | Two answer paths, ambiguity filters, determinism, plugin generators, isolated evaluation, sweeps and boundary search, statistics, CI |
| 5 Practical Impact & Clarity | 15% | Model results with intervals, weak-spot families, breaking points, negative results, the full report |
| Close | | Checklist of every required deliverable (working solution, source, setup, sample outputs, validation evidence, write-up) and where it lives |

| File | Role |
|---|---|
| `script.json` | narration, one entry per scene; the first scene of each chapter carries `chapter: [n, title, weight]` |
| `tts.py` | calls `POST https://api.deepgram.com/v2/speak?model=flux-naveen-en` per scene and measures each clip (`DEEPGRAM_API_KEY` env var) |
| `build_pages.py` | builds the demo-only pages from the real repo: `setup.html` (README commands, real `vtf --help` and pytest output), `code.html` (source excerpts read from `vtf/`), `engineering.html`, `checklist.html` |
| `terminal.html` | the live-run scene: replays the real output of `vtf generate --out data/live --n 14 --seed 3` and `vtf validate` |
| `record.py` | Playwright drives the pages scene by scene, timed to the narration (cursor, smooth scrolling, highlights, captions, chapter cards) and captures frames with the Chrome DevTools screencast |
| `assemble.py` | places each narration clip at its scene's start, writes the `.srt`, and encodes the MP4 with ffmpeg |

Regenerate: `pip install playwright imageio-ffmpeg && playwright install chromium`. Put a copy of `samples/` plus
`terminal.html` and the live run's `live/` folder in `site/` next to these scripts, run `build_pages.py` (it reads the repo
it sits in, or `VTF_REPO`), serve `site/` on `127.0.0.1:8766`, then run `tts.py`, `record.py` and `assemble.py`.
