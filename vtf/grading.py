"""Prompt construction, model-output parsing and deterministic grading (no LLM judge)."""
from __future__ import annotations

import json
import re
import string
from typing import Any

FORMAT_HINT = {
    "int": "The answer must be a single integer.",
    "float": "The answer must be a single number.",
    "enum": "The answer must be a single name/label exactly as it appears (or the color name).",
    "bool": "The answer must be true or false.",
    "time": 'The answer must be a time in 12-hour H:MM format, e.g. "3:07".',
}


PROMPT_STYLES = ("direct", "reason")


def build_prompt(task: dict, style: str = "direct") -> str:
    """`direct`: answer only (the default used for all headline results).
    `reason`: work step by step first (region by region with a running tally when counting), then the JSON answer."""
    if style == "reason":
        return (f"Look at the image and answer the question.\n\nQuestion: {task['question']}\n\n"
                "First work through it step by step. If you need to count, go region by region "
                "(for example, left to right in vertical strips) and keep a running tally. "
                f"{FORMAT_HINT[task['answer_type']]}\n"
                'End your reply with the final answer as a JSON object of the form {"answer": <your answer>}.')
    if style != "direct":
        raise ValueError(f"unknown prompt style {style!r}; choose from {PROMPT_STYLES}")
    return (f"Look at the image and answer the question.\n\nQuestion: {task['question']}\n\n"
            f"{FORMAT_HINT[task['answer_type']]}\n"
            'Reply with only a JSON object of the form {"answer": <your answer>} and nothing else.')


def extract_answer(text: str) -> Any:
    """Pull the answer out of a model reply: strict JSON first, then the last {...answer...} blob, then raw text."""
    if text is None:
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    for cand in [t] + re.findall(r"\{[^{}]*\"answer\"[^{}]*\}", t)[::-1]:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict) and "answer" in obj:
                return obj["answer"]
        except (json.JSONDecodeError, TypeError):
            continue
    # malformed JSON such as {"answer": I} or {'answer': 'I'}: take the value after the key
    m = re.search(r"""["']answer["']\s*:\s*["']?([^"'}\n]+?)["']?\s*\}""", t)
    if m:
        return m.group(1).strip()
    return t


def time_to_minutes(s: str) -> int:
    m = re.search(r"(\d{1,2})\s*[:.h]\s*(\d{2})", str(s))
    if not m:
        raise ValueError(f"not a time: {s!r}")
    return (int(m.group(1)) % 12) * 60 + int(m.group(2))


def _norm(s: Any) -> str:
    s = str(s).lower().strip()
    s = s.translate(str.maketrans("", "", string.punctuation.replace("-", "")))
    s = re.sub(r"\b(the|a|an|node|row)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _number(x: Any) -> float | None:
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    m = re.search(r"-?\d+(?:,\d{3})*(?:\.\d+)?", str(x))
    return float(m.group(0).replace(",", "")) if m else None


def _bool(x: Any) -> bool | None:
    if isinstance(x, bool):
        return x
    s = _norm(x)
    if s in ("true", "yes", "y"):
        return True
    if s in ("false", "no", "n"):
        return False
    if s.startswith("yes") or s.startswith("true"):
        return True
    if s.startswith("no") or s.startswith("false"):
        return False
    return None


def grade(task: dict, raw: str | None) -> tuple[bool, Any]:
    """Returns (correct, parsed_prediction)."""
    pred = extract_answer(raw)
    if pred is None:
        return False, None
    at, gold, tol = task["answer_type"], task["answer"], task.get("tolerance", 0.0)
    if at in ("int", "float"):
        v = _number(pred)
        return (v is not None and abs(v - float(gold)) <= tol + 1e-9), v
    if at == "bool":
        v = _bool(pred)
        return v is not None and v == gold, v
    if at == "time":
        try:
            pm = time_to_minutes(pred)
        except ValueError:
            return False, pred
        d = abs(pm - time_to_minutes(gold)) % 720
        return min(d, 720 - d) <= tol, pred
    if at == "enum":
        p, g = _norm(pred), _norm(gold)
        if p == g:
            return True, pred
        choices = task.get("choices") or []
        hits = [c for c in choices if re.search(rf"\b{re.escape(_norm(c))}\b", p)]
        return (len(hits) == 1 and _norm(hits[0]) == g), pred
    raise ValueError(at)
