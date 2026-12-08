"""End-to-end test of the browser playground (samples/play.html) in a real headless Chromium.

The oracle must score 100% through the JS grader, the random guesser must not, and a mocked Anthropic endpoint
checks the request a real run would send (key header, browser-access header, image attached unless blind).
Skipped when Playwright is not installed: pip install playwright && python -m playwright install chromium
"""
import functools
import http.server
import json
import threading
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


@pytest.fixture(scope="module")
def site():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SAMPLES))
    handler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/play.html"
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:  # noqa: BLE001 - browser binary not installed
            pytest.skip(f"chromium not available: {e}")
        yield b
        b.close()


def _run(page, provider, size="49"):
    page.check(f'input[name="provider"][value="{provider}"]', force=True)
    page.check(f'input[name="size"][value="{size}"]', force=True)
    page.click("#run")
    page.wait_for_function("() => /^(Done|Stopped)/.test(document.querySelector('#status').textContent)", timeout=60000)
    return page.text_content("#status")


def test_oracle_scores_100_and_random_does_not(site, browser):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(site)
    page.wait_for_function("() => !document.querySelector('#run').disabled")
    assert page.text_content("#c-49") == "49"
    status = _run(page, "oracle")
    assert "49 answered, 49 correct (100%)" in status, status
    assert page.text_content("#c-hard") == "7"
    assert page.locator("#cards .card").count() == 49
    assert page.locator("#cmp tbody tr").count() >= 2  # your model + the reference models on the same tasks
    status = _run(page, "random")
    k = int(status.split(" correct")[0].split(", ")[-1])
    assert k < 25, status
    assert not errors, errors


def test_anthropic_request_shape_and_blind_mode(site, browser):
    page = browser.new_page()
    seen = []
    import base64

    answers = {base64.b64encode((SAMPLES / t["image"]).read_bytes()).decode(): t["answer"]
               for t in json.loads((SAMPLES / "data" / "tasks.json").read_text())["tasks"]}

    def handle(route):
        req = route.request
        body = json.loads(req.post_data)
        seen.append((req.headers, body))
        img = next((c["source"]["data"] for c in body["messages"][0]["content"] if c["type"] == "image"), None)
        reply = json.dumps({"answer": answers[img]}) if img else '{"answer": "no idea"}'
        route.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"},
                      body=json.dumps({"content": [{"type": "text", "text": reply}]}))

    page.route("https://api.anthropic.com/v1/messages", handle)
    page.goto(site)
    page.wait_for_function("() => !document.querySelector('#run').disabled")
    page.check('input[name="provider"][value="anthropic"]', force=True)
    page.fill("#key", "sk-test")
    page.fill("#model", "claude-haiku-5-5")
    status = _run(page, "anthropic", "98")
    assert "98 answered, 98 correct" in status, status
    headers, body = seen[0]
    assert headers["x-api-key"] == "sk-test" and headers["anthropic-dangerous-direct-browser-access"] == "true"
    assert body["model"] == "claude-haiku-5-5"
    assert [c["type"] for c in body["messages"][0]["content"]] == ["image", "text"]
    assert len(body["messages"][0]["content"][0]["source"]["data"]) > 1000

    seen.clear()
    page.evaluate("document.getElementById('blind').click()")
    assert page.is_checked("#blind")
    _run(page, "anthropic", "hard")
    assert all([c["type"] for c in b["messages"][0]["content"]] == ["text"] for _, b in seen)
    assert "No image is attached" in seen[0][1]["messages"][0]["content"][0]["text"]
