# Cross-platform regeneration

The reference run was generated and answered on macOS (arm64). CI regenerates all 980 tasks from the same seed on
GitHub's Ubuntu x86_64 runners (`vtf reproduce`, job *reproduce* in [`tests.yml`](../../.github/workflows/tests.yml))
and compares every task with the hashes recorded next to each model reply ([`samples/replay/`](../../samples/replay/)).

| What | Same machine | Linux x86_64 regenerating the macOS run |
|---|---|---|
| Scene parameters (the ground truth) | identical | **identical for 980/980** |
| Question and prompt | identical | **identical for 980/980** |
| Answer | identical | **identical for 980/980** (computed from the scene) |
| Pixels | identical | identical for 946/980; 34 differ only at anti-aliased edges, at most 36 pixels (0.013% of an image) |
| PNG bytes | identical (50/50 in every CI run) | differ even where pixels match: Pillow's bundled compressor packs the same pixels differently on another CPU |
| Published verdicts reproduced from the recorded replies | every one (2,866 compared) | every one (2,866 compared) |

Edge differences by generator: `clock` 5 tasks (20, 20, 20, 32, 32 pixels); `graph` 3 tasks (1, 1, 1 pixels); `wires` 26 tasks (3, 3, 4, 5, 5, 9, 9, 9, 9, 10, 11, 11, 11, 11, 12, 12, 12, 13, 13, 13, 13, 14, 14, 15, 30, 36 pixels).

**Why.** Wires and clocks are drawn with anti-aliased curves and lines from floating-point coordinates, and graph
layouts go through floating-point maths. A last-bit difference between the macOS and Linux maths libraries, or a
different SIMD path on the runner's CPU, can move an edge pixel: two Ubuntu runners gave 8 and 34 such tasks. Text was
the larger effect. Pillow switches to the Raqm layout engine wherever libraqm is installed, which moved glyphs in 473
tasks until [`vtf/util.py`](../../vtf/util.py) pinned the basic engine. macOS already used it, so no reference image
changed, and `tests/test_replay.py` simulates a machine with Raqm to keep it that way.

**What `vtf reproduce` does about it.** A recorded reply is graded only on a task whose scene and prompt hashes match
(the answer depends on nothing else). Tasks whose pixels differ are listed and measured against the sample's own
images where it has them, and up to `--max-drift` (10% of tasks) are allowed. `vtf eval --replay` stays strict and
refuses any difference. Pinning library versions (the lock file, the Docker image) is not enough for pixel identity
across machines: the two Ubuntu runners above had the same versions and still differed, so edge pixels depend on the
CPU. Scenes, questions and answers do not.
