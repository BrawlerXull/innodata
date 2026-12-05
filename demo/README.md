# Demo video

`visual-task-factory-demo.mp4` (5:24, 1920×1200, not committed: upload it to YouTube or Drive) is a real recording of the
results site, narrated by Deepgram Flux TTS (voice `flux-naveen-en`), with burned-in captions. The same captions are in
`visual-task-factory-demo.srt` for players that take a subtitle file.

| File | Role |
|---|---|
| `script.json` | narration, one entry per scene, written to the judging criteria |
| `tts.py` | calls `POST https://api.deepgram.com/v2/speak?model=flux-naveen-en` per scene and measures each clip (`DEEPGRAM_API_KEY` env var) |
| `terminal.html` | the terminal scene: replays the real output of `vtf generate --out data/live --n 14 --seed 3` and `vtf validate` (put it, with the run's `live/` folder, in a copy of `samples/`) |
| `record.py` | Playwright drives the site scene by scene, timed to the narration (cursor, smooth scrolling, highlights, captions) and captures frames with the Chrome DevTools screencast |
| `assemble.py` | places each narration clip at its scene's start, writes the `.srt`, and encodes the MP4 with ffmpeg |

Regenerate: `pip install playwright imageio-ffmpeg && playwright install chromium`, serve the site copy on `127.0.0.1:8766`,
then run `tts.py`, `record.py`, `assemble.py` from one folder.
