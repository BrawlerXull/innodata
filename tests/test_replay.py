"""Keyless replay of recorded model replies, pixel-level determinism, and .env loading."""
import json
import os
import shutil

import pytest
from PIL import Image

from vtf.evaluate import ReplayMismatch, build_replay, run_eval
from vtf.models import Model, make_model
from vtf.util import read_jsonl, sha256_file, write_jsonl


@pytest.fixture(scope="module")
def recorded(tmp_path_factory):
    """A small dataset, a 'claude-code-haiku' run on it (one wrong answer), and the replay set built from it."""
    from vtf.factory import generate

    d = tmp_path_factory.mktemp("rec")
    generate(str(d), 14, seed=9, generators=["bar_chart", "table"], quiet=True)
    wrong = read_jsonl(d / "tasks.jsonl")[0]["id"]

    class Fake(Model):
        name = "claude-code"

        def answer(self, image_path, prompt, task):
            return json.dumps({"answer": "nonsense" if task["id"] == wrong else task["answer"]})

    run_eval(str(d), Fake("haiku"), workers=1)
    counts = build_replay(str(d), str(d / "replay"))
    return d, counts


def _fresh_copy(src, dst):
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("results", "responses"))
    return dst


def test_replay_reproduces_every_verdict_without_calling_a_model(recorded, tmp_path):
    d, counts = recorded
    assert counts == {"claude-code-haiku": 14}
    rows = read_jsonl(d / "replay" / "claude-code-haiku.jsonl")
    assert not {"meta", "tool_calls"} & set(rows[0])  # small enough to ship
    c = _fresh_copy(d, tmp_path / "c")
    model = make_model("claude-code", "haiku", recorded=True)
    with pytest.raises(RuntimeError):
        model.answer("x.png", "prompt", {})  # the stand-in can never reach a model
    s = run_eval(str(c), model, workers=1, replay=str(d / "replay"))
    assert s["n"] == 14
    before = {r["id"]: r["correct"] for r in read_jsonl(d / "results" / "claude-code-haiku.jsonl")}
    after = {r["id"]: r["correct"] for r in read_jsonl(c / "results" / "claude-code-haiku.jsonl")}
    assert before == after and sum(after.values()) == 13
    assert not (c / "responses").exists()  # nothing was cached because nothing was called


def test_replay_fails_closed_when_one_pixel_changes(recorded, tmp_path):
    d, _ = recorded
    c = _fresh_copy(d, tmp_path / "c")
    t = read_jsonl(c / "tasks.jsonl")[3]
    im = Image.open(c / t["image"]).convert("RGB")
    x, y = im.width // 2, im.height // 2
    r, g, b = im.getpixel((x, y))
    im.putpixel((x, y), (r ^ 1, g, b))
    im.save(c / t["image"])
    with pytest.raises(ReplayMismatch) as e:
        run_eval(str(c), make_model("claude-code", "haiku", recorded=True), workers=1, replay=str(d / "replay"))
    assert e.value.code == 2 and t["id"] in e.value.msg
    assert not (c / "results" / "claude-code-haiku.jsonl").exists()  # nothing half-written


def test_replay_fails_closed_when_the_prompt_changes(recorded, tmp_path):
    d, _ = recorded
    with pytest.raises(ReplayMismatch):  # the reasoning prompt is a different prompt
        run_eval(str(_fresh_copy(d, tmp_path / "c")), make_model("claude-code", "haiku", prompt_style="reason",
                 recorded=True), workers=1, replay=str(d / "replay"))


def test_replay_fails_closed_for_an_unrecorded_model(recorded, tmp_path):
    d, _ = recorded
    with pytest.raises(ReplayMismatch) as e:
        run_eval(str(_fresh_copy(d, tmp_path / "c")), make_model("claude-code", "sonnet", recorded=True),
                 workers=1, replay=str(d / "replay"))
    assert "claude-code-haiku" in e.value.msg  # says what is recorded


def test_replay_accepts_the_same_pixels_compressed_differently(recorded, tmp_path):
    """Another OS may compress identical pixels into different PNG bytes; that is not a different task."""
    d, _ = recorded
    c = _fresh_copy(d, tmp_path / "c")
    t = read_jsonl(c / "tasks.jsonl")[2]
    before = sha256_file(c / t["image"])
    Image.open(c / t["image"]).save(c / t["image"], compress_level=1)
    assert sha256_file(c / t["image"]) != before
    run_eval(str(c), make_model("claude-code", "haiku", recorded=True), workers=1, replay=str(d / "replay"))


def test_determinism_tells_png_encoding_from_pixel_changes(recorded, tmp_path):
    from vtf.validate import validate

    c = _fresh_copy(recorded[0], tmp_path / "c")
    tasks = read_jsonl(c / "tasks.jsonl")
    for t in tasks:  # same pixels, different bytes, stored hash updated so the integrity check still passes
        Image.open(c / t["image"]).save(c / t["image"], compress_level=1)
        t["image_sha256"] = sha256_file(c / t["image"])
    write_jsonl(c / "tasks.jsonl", tasks)
    rep = validate(str(c), regen=len(tasks), out=str(tmp_path / "v.json"))
    assert not rep["determinism_failures"] and not rep["image_hash_mismatches"]
    assert len(rep["determinism_png_encoding_only"]) == len(tasks) and rep["determinism_byte_identical"] == 0

    t = tasks[0]  # now change a pixel for real: that is a determinism failure, not an encoding difference
    im = Image.open(c / t["image"]).convert("RGB")
    im.putpixel((5, 5), (0, 0, 0) if im.getpixel((5, 5)) != (0, 0, 0) else (255, 255, 255))
    im.save(c / t["image"])
    t["image_sha256"] = sha256_file(c / t["image"])
    write_jsonl(c / "tasks.jsonl", tasks)
    rep = validate(str(c), regen=len(tasks), out=str(tmp_path / "v.json"))
    assert rep["determinism_pixel_drift"] == {t["id"]: 1} and not rep["determinism_failures"]

    t["params"] = {**t["params"], "tampered": True}  # a different scene is a determinism failure, whatever the pixels
    write_jsonl(c / "tasks.jsonl", tasks)
    rep = validate(str(c), regen=len(tasks), out=str(tmp_path / "v.json"))
    assert rep["determinism_failures"] == [t["id"]]


def test_dotenv_fills_missing_variables_only(tmp_path, monkeypatch):
    from vtf.cli import load_dotenv

    (tmp_path / ".env").write_text("# keys\nVTF_TEST_A=from-file\nexport VTF_TEST_B='quoted'\nVTF_TEST_C=\n")
    monkeypatch.setenv("VTF_TEST_A", "from-shell")
    monkeypatch.delenv("VTF_TEST_B", raising=False)
    loaded = load_dotenv(str(tmp_path / ".env"))
    assert os.environ["VTF_TEST_A"] == "from-shell" and os.environ["VTF_TEST_B"] == "quoted"
    assert loaded == ["VTF_TEST_B"] and "VTF_TEST_C" not in os.environ
    monkeypatch.delenv("VTF_TEST_B")


def test_text_layout_does_not_depend_on_installed_libraries(monkeypatch):
    """Pillow switches to Raqm wherever libraqm is installed (most Linux systems), which moves glyphs; pinning the
    basic engine is what lets Linux regenerate the pixels macOS rendered (checked end to end by `vtf reproduce` in CI).
    Simulate a machine with Raqm, so the test means the same everywhere."""
    from PIL import ImageFont

    from vtf.util import font

    monkeypatch.setattr(ImageFont.core, "HAVE_RAQM", True, raising=False)
    font.cache_clear()
    try:
        assert font(14).layout_engine == ImageFont.Layout.BASIC
        assert font(20, bold=True).layout_engine == ImageFont.Layout.BASIC
    finally:
        font.cache_clear()


def test_reproduce_grades_edge_pixel_drift_but_never_a_different_scene(recorded, tmp_path):
    from vtf.evaluate import reproduce

    d, _ = recorded
    c = _fresh_copy(d, tmp_path / "c")
    tasks = read_jsonl(c / "tasks.jsonl")
    t = tasks[4]
    im = Image.open(c / t["image"]).convert("RGB")
    im.putpixel((3, 3), (1, 2, 3) if im.getpixel((3, 3)) != (1, 2, 3) else (4, 5, 6))
    im.save(c / t["image"])
    rep = reproduce(str(c), str(d / "replay"), str(d / "results"), "unused", max_drift=0.1)
    assert rep["pass"] and rep["pixels_differ"] == [t["id"]] and not rep["scene_or_prompt_differs"]
    assert rep["models"][0]["replayed"] == 14 and rep["models"][0]["equal"] == 14  # same scene: same answer key
    assert json.loads((c / "reproduce.json").read_text())["pixels_differ"] == [t["id"]]
    with pytest.raises(SystemExit) as e:  # more pixel drift than allowed fails the run
        reproduce(str(c), str(d / "replay"), str(d / "results"), "unused", max_drift=0.0)
    assert e.value.code == 1

    c2 = _fresh_copy(d, tmp_path / "c2")  # a different scene is never graded, and fails the run
    tasks = read_jsonl(c2 / "tasks.jsonl")
    other = tasks[5]
    other["params"] = {**other["params"], "tampered": True}
    write_jsonl(c2 / "tasks.jsonl", tasks)
    with pytest.raises(SystemExit):
        reproduce(str(c2), str(d / "replay"), str(d / "results"), "unused", max_drift=0.1)
    rep = json.loads((c2 / "reproduce.json").read_text())
    assert rep["scene_or_prompt_differs"] == {other["id"]: "scene"}
    assert other["id"] not in {r["id"] for r in read_jsonl(c2 / "results" / "claude-code-haiku.jsonl")}
