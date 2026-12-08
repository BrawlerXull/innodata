"""Terminal dashboard: snapshot output, key handling, and a real interactive session in a pseudo-terminal."""
import io
import os
import subprocess
import sys
import threading
import time
from contextlib import redirect_stdout
from pathlib import Path

import pytest

pytest.importorskip("rich")

from vtf.tui import TABS, VIEWS, Run, State, handle, tui  # noqa: E402

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


@pytest.fixture(scope="module")
def run():
    return Run.load(str(SAMPLES))


def _snapshot(**kw) -> str:
    buf = io.StringIO()
    with redirect_stdout(buf):
        tui(str(SAMPLES), once=True, width=150, height=44, **kw)
    return buf.getvalue()


def test_snapshot_shows_the_task_its_answer_and_the_validation(run):
    out = _snapshot(task="wires-00195")
    assert f"{len(run.tasks)} tasks" in out and "re-verified from pixels 100%" in out
    assert "wires-00195" in out and "Which letter on the left" in out and "▀" in out


def test_answers_view_attributes_failure_modes(run):
    out = _snapshot(task="wires-00195", tab="answers")
    assert "Haiku" in out and "crosses the asked" in out  # Haiku switched tracks at a crossing on this task


def test_run_view_has_leaderboard_and_crossing_test():
    out = _snapshot(tab="run")
    assert "leaderboard" in out and "oracle" in out and "expected by chance" in out


def test_keys_move_filter_and_switch_views(run):
    st = State(run)
    assert handle(st, "j", 10) and st.sel == 1
    handle(st, "end", 10)
    assert st.sel == len(run.tasks) - 1
    handle(st, "home", 10)
    handle(st, "w", 10)
    assert VIEWS[st.view] == "some model wrong"
    for t in st.visible():  # every listed task has at least one real model wrong
        assert any(not run.results[m][t["id"]]["correct"] for m in run.real if t["id"] in run.results[m])
    handle(st, "w", 10)
    for t in st.visible():
        assert all(not run.results[m][t["id"]]["correct"] for m in run.real if t["id"] in run.results[m])
    handle(st, "g", 10)
    assert st.gen and all(t["generator"] == st.gen for t in st.visible())
    handle(st, "4", 10)
    assert st.tab == "run"
    handle(st, "right", 10)
    assert st.tab == TABS[0]
    handle(st, "?", 10)
    assert st.help
    assert handle(st, "q", 10) is False


def test_select_clears_a_filter_that_hides_the_task(run):
    st = State(run, view=2)
    st.select("bar_chart-00000")
    assert st.current()["id"] == "bar_chart-00000" and st.view == 0


@pytest.mark.skipif(os.name == "nt", reason="pseudo-terminals are POSIX only; Windows is covered by --once in CI")
def test_interactive_session_in_a_pseudo_terminal():
    import fcntl
    import pty
    import struct
    import termios

    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 140, 0, 0))
    env = {**os.environ, "COLUMNS": "140", "LINES": "40", "TERM": "xterm-256color"}  # CI runners report no size
    p = subprocess.Popen([sys.executable, "-m", "vtf", "tui", "--data", str(SAMPLES)],
                         stdin=slave, stdout=slave, stderr=slave, close_fds=True, env=env)
    os.close(slave)
    out = bytearray()

    def drain():
        while True:
            try:
                chunk = os.read(master, 65536)
            except OSError:
                return
            if not chunk:
                return
            out.extend(chunk)

    threading.Thread(target=drain, daemon=True).start()

    import re

    def screen() -> str:  # what the terminal shows, escape codes removed (rich redraws only what changed)
        return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", bytes(out).decode(errors="ignore"))

    def wait_for(text: str, timeout: float = 30) -> None:
        deadline = time.time() + timeout
        while text not in screen() and time.time() < deadline:
            time.sleep(0.05)
        if text not in screen():
            raise AssertionError(f"{text!r} never appeared on screen; last frame:\n{screen()[-2500:]}")

    n_wrong = len(State(Run.load(str(SAMPLES)), view=1).visible())
    try:
        wait_for("tasks 1/")
        for key, shown in ((b"j", "tasks 2/"), (b"j", "tasks 3/"), (b"\x1b[B", "tasks 4/"), (b"2", "failure mode"),
                           (b"w", f"tasks 1/{n_wrong}"), (b"4", "leaderboard"), (b"?", "j k")):
            os.write(master, key)
            wait_for(shown)
        os.write(master, b"q")
        assert p.wait(timeout=20) == 0
    finally:
        p.kill()
        os.close(master)
