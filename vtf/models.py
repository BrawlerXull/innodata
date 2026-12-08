"""Model adapters. Every adapter takes (image_path, prompt, task) and returns the raw reply text.

Offline baselines (``oracle``, ``random``) need no keys and let the whole pipeline run anywhere.
API adapters read their credentials from the environment and import their SDK lazily, so only
the SDKs you actually use need to be installed.
"""
from __future__ import annotations

import base64
import json
import os
import random
import re
import urllib.request

from vtf.util import derive_seed


def _b64(path: str) -> str:
    with open(path, "rb") as f:
        return base64.standard_b64encode(f.read()).decode()


class Model:
    name = "base"

    prompt_style = "direct"

    def __init__(self, model_id: str | None = None, effort: str | None = None):
        self.model_id = model_id
        self.effort = effort

    @property
    def key(self) -> str:
        style = self.prompt_style if self.prompt_style != "direct" else None
        parts = [self.name] + [p for p in (self.model_id, self.effort, style) if p]
        return re.sub(r"[^A-Za-z0-9_.-]+", "_", "-".join(parts))

    def answer(self, image_path: str, prompt: str, task: dict) -> str:
        raise NotImplementedError


class Oracle(Model):
    """Returns the ground truth. Accuracy must be 100%; anything lower is a grader bug."""
    name = "oracle"

    def answer(self, image_path, prompt, task):
        return json.dumps({"answer": task["answer"]})


class RandomGuess(Model):
    """Chance baseline: guesses using only the answer type (never looks at the gold answer)."""
    name = "random"

    def answer(self, image_path, prompt, task):
        rng = random.Random(derive_seed("random-baseline", task["id"]))
        at = task["answer_type"]
        if at == "bool":
            a = rng.random() < 0.5
        elif at == "enum":
            a = rng.choice(task["choices"])
        elif at == "time":
            a = f"{rng.randint(1, 12)}:{rng.randrange(60):02d}"
        elif at == "int":
            a = rng.randint(0, 12)
        else:
            hi = task.get("render_meta", {}).get("axis_max", 100)
            a = round(rng.uniform(0, hi), 1)
        return json.dumps({"answer": a})


class Claude(Model):
    name = "claude"

    def __init__(self, model_id=None, effort=None):
        super().__init__(model_id or "claude-opus-5-5", effort)
        import anthropic

        self.client = anthropic.Anthropic(max_retries=4)

    def answer(self, image_path, prompt, task):
        kwargs = {}
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        content = [{"type": "text", "text": prompt}]
        if image_path:
            content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                           "data": _b64(image_path)}})
        resp = self.client.beta.messages.create(
            model=self.model_id,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
            **kwargs,
        )
        if resp.stop_reason == "refusal":
            return "[refusal]"
        return "".join(b.text for b in resp.content if b.type == "text")


class OpenAIChat(Model):
    name = "openai"

    def __init__(self, model_id=None, effort=None):
        if not model_id:
            raise SystemExit("--model-id is required for openai (e.g. the vision model you have access to)")
        super().__init__(model_id, effort)
        from openai import OpenAI

        self.client = OpenAI()

    def answer(self, image_path, prompt, task):
        content = [{"type": "text", "text": prompt}]
        if image_path:
            content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_b64(image_path)}"}})
        resp = self.client.chat.completions.create(model=self.model_id, messages=[{"role": "user", "content": content}])
        return resp.choices[0].message.content or ""


class Gemini(Model):
    name = "gemini"

    def __init__(self, model_id=None, effort=None):
        if not model_id:
            raise SystemExit("--model-id is required for gemini")
        super().__init__(model_id, effort)
        from google import genai

        self.client = genai.Client()

    def answer(self, image_path, prompt, task):
        from google.genai import types

        contents = [prompt]
        if image_path:
            with open(image_path, "rb") as f:
                contents.insert(0, types.Part.from_bytes(data=f.read(), mime_type="image/png"))
        resp = self.client.models.generate_content(model=self.model_id, contents=contents)
        return resp.text or ""


class Ollama(Model):
    """Local open-weight VLMs (e.g. qwen2.5vl, llava) via an Ollama server."""
    name = "ollama"

    def __init__(self, model_id=None, effort=None):
        if not model_id:
            raise SystemExit("--model-id is required for ollama (e.g. qwen2.5vl:7b)")
        super().__init__(model_id, effort)
        self.host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")

    def answer(self, image_path, prompt, task):
        body = json.dumps({"model": self.model_id, "prompt": prompt, "images": [_b64(image_path)] if image_path else [],
                           "stream": False, "options": {"temperature": 0}}).encode()
        req = urllib.request.Request(f"{self.host}/api/generate", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read())["response"]


class ClaudeCode(Model):
    """Claude via the local Claude Code CLI (`claude -p`), using your Claude Code login: no API key.

    Isolation: each image is copied alone into a fresh temp directory, which is the CLI's working
    directory, and only the Read tool is allowed, so the model cannot see tasks.jsonl or answers.
    Note: answers come from Claude *inside the Claude Code harness* (its system prompt and tools),
    not from a bare API call.
    """
    name = "claude-code"

    DENY = "Bash Edit Write Glob Grep WebFetch WebSearch Agent NotebookEdit Skill ToolSearch"

    def answer(self, image_path, prompt, task):
        import shutil
        import subprocess
        import tempfile

        if not shutil.which("claude"):
            raise RuntimeError("`claude` CLI not found on PATH")
        with tempfile.TemporaryDirectory(prefix="vtf-cc-") as d:
            if image_path:
                shutil.copy(image_path, os.path.join(d, "image.png"))
                full = ("Use the Read tool to view the image file image.png in the current directory, "
                        "then answer. Do not use any other files.\n\n" + prompt)
            else:  # blind control: an empty folder, so there is nothing to read
                full = prompt
            # Only the Read tool exists for this call: no other built-in tools, no MCP servers (the user's
            # connectors would otherwise be inherited), no skills or slash commands.
            cmd = ["claude", "-p", full, "--tools", "Read", "--allowedTools", "Read", "--disallowedTools", self.DENY,
                   "--strict-mcp-config", "--disable-slash-commands",
                   "--output-format", "stream-json", "--verbose", "--no-session-persistence"]
            if self.model_id:
                cmd += ["--model", self.model_id]
            proc = subprocess.run(cmd, cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  timeout=600)
        if proc.returncode != 0:
            raise RuntimeError(f"claude exited {proc.returncode}: {proc.stderr[-400:] or proc.stdout[-400:]}")
        tools, out = [], None
        for line in proc.stdout.splitlines():
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "assistant":
                tools += [{"name": b["name"], "input": b.get("input", {})}
                          for b in ev["message"]["content"] if b.get("type") == "tool_use"]
            elif ev.get("type") == "result":
                out = ev
        if out is None or out.get("is_error"):
            raise RuntimeError(f"claude error: {str((out or {}).get('result'))[:400]}")
        # integrity audit: the only file the model may open is its own copy of the image
        def own_image(fp: str) -> bool:  # relative "image.png" resolves inside the temp dir (the CLI's cwd)
            return fp in ("image.png", "./image.png") or (
                fp.endswith("/image.png") and os.path.basename(os.path.dirname(fp)).startswith("vtf-cc-"))

        leaks = [t for t in tools if not (t["name"] == "Read" and own_image(str(t["input"].get("file_path", ""))))]
        if leaks:
            raise RuntimeError(f"isolation breach, unexpected tool use: {leaks}")
        usage = out.get("modelUsage", {})
        # Claude Code may also use a small model for background work: list models by cost, main model first
        meta = {"cost_usd": out.get("total_cost_usd"),
                "models": sorted(usage, key=lambda m: -(usage[m].get("costUSD") or 0)),
                "tool_calls": tools, "permission_denials": out.get("permission_denials", [])}
        return out.get("result", ""), meta


BLIND_NOTE = ("\n\nNo image is attached to this message. Answer anyway with your best guess, "
              "in exactly the format asked for above.")


class Blind(Model):
    """Blind control: the same model and question with the image withheld.

    It measures how much of a model's score comes from the image at all. A task family that a model answers
    well blind is leaking its answer through the question text or through priors (e.g. "is 30 > 20?").
    """

    def __init__(self, inner: Model):
        self.inner = inner
        self.name, self.model_id, self.effort = inner.name, inner.model_id, inner.effort

    @property
    def key(self) -> str:
        self.inner.prompt_style = self.prompt_style
        return self.inner.key + "-blind"

    def answer(self, image_path, prompt, task):
        return self.inner.answer(None, prompt + BLIND_NOTE, task)


MODELS = {m.name: m for m in (Oracle, RandomGuess, Claude, ClaudeCode, OpenAIChat, Gemini, Ollama)}


class Recorded(Model):
    """Stands in for a model during `vtf eval --replay`: same key, no SDK, no credentials, never called."""

    def __init__(self, name: str, model_id=None, effort=None):
        super().__init__(model_id, effort)
        self.name = name

    def answer(self, image_path, prompt, task):
        raise RuntimeError("replay mode never calls a model")


def make_model(name: str, model_id: str | None = None, effort: str | None = None,
               prompt_style: str = "direct", blind: bool = False, recorded: bool = False) -> Model:
    if name not in MODELS:
        raise SystemExit(f"unknown model {name!r}; choose from {sorted(MODELS)}")
    m = Recorded(name, model_id, effort) if recorded else MODELS[name](model_id, effort)
    m.prompt_style = prompt_style
    if blind:
        m = Blind(m)
        m.prompt_style = prompt_style
    return m


def parse_model_spec(spec: str) -> tuple[str, str | None, str]:
    """'claude-code:haiku+reason' -> ('claude-code', 'haiku', 'reason')."""
    spec, _, style = spec.partition("+")
    name, _, mid = spec.partition(":")
    return name, mid or None, style or "direct"
