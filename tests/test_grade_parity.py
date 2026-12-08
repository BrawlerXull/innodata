"""The browser playground grades with vtf/site_assets/grade.js. It must agree with vtf/grading.py on every reply.

Runs the JS grader under Node on every stored model reply in samples/ (thousands of real replies, including
malformed ones) plus hand-written edge cases, and compares verdicts and prompts. Skipped if Node is missing.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from vtf.grading import build_prompt, grade
from vtf.util import read_jsonl

ROOT = Path(__file__).resolve().parent.parent
GRADE_JS = ROOT / "vtf" / "site_assets" / "grade.js"

RUNNER = """
const g = require(process.argv[1]);
const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(cases.map(c => ({ok: g.grade(c.task, c.raw)[0], prompt: g.buildPrompt(c.task)}))));
"""

EDGE = [
    ("int", 7, 0, None, ['{"answer": 7}', '{"answer": "7 shapes"}', "{'answer': 7}", "about 1,234", "", "none", "{\"answer\": I}"]),
    ("float", 120.0, 5.0, None, ['{"answer": 124}', '{"answer": 126}', '{"answer": "-3.5"}', '```json\n{"answer": 121}\n```']),
    ("bool", True, 0, None, ['{"answer": "Yes"}', '{"answer": true}', '{"answer": "No, it is not"}', "TRUE.", "maybe"]),
    ("time", "11:58", 4, None, ['{"answer": "12:02"}', '{"answer": "11.58"}', '{"answer": "11h58"}', '{"answer": "3:00 PM"}', "noon"]),
    ("enum", "Kiwi", 0, ["Kiwi", "Mango"], ['{"answer": "kiwi."}', '{"answer": "The Kiwi bar"}', '{"answer": "Kiwi or Mango"}',
                                           'First {"answer": "Mango"} then {"answer": "Kiwi"}']),
    ("enum", "3", 0, ["1", "2", "3"], ['{"answer": 3}', '{"answer": "terminal 3"}', '{"answer": "3 or 2"}']),
]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_grader_matches_python_on_every_stored_reply():
    tasks = {t["id"]: t for t in read_jsonl(ROOT / "samples" / "tasks.jsonl")}
    cases = []
    for f in sorted((ROOT / "samples" / "results").glob("*.jsonl")):
        for r in read_jsonl(f):
            t = tasks.get(r["id"])
            if t is not None and r.get("raw") is not None:
                cases.append({"task": t, "raw": r["raw"]})
    for at, ans, tol, choices, raws in EDGE:
        t = {"question": "Q?", "answer": ans, "answer_type": at, "tolerance": tol, "choices": choices}
        cases += [{"task": t, "raw": raw} for raw in raws]
    assert len(cases) > 1000
    out = subprocess.run(["node", "-e", RUNNER, str(GRADE_JS)], input=json.dumps(cases), capture_output=True,
                         text=True, check=True).stdout
    js = json.loads(out)
    mismatches = [(c["task"].get("id"), c["raw"][:80], v["ok"]) for c, v in zip(cases, js)
                  if v["ok"] != grade(c["task"], c["raw"])[0]]
    assert not mismatches, mismatches[:10]
    prompts = [(c["task"].get("id"), v["prompt"]) for c, v in zip(cases, js) if v["prompt"] != build_prompt(c["task"])]
    assert not prompts, prompts[:3]
