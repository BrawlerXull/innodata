# Source mutation testing

`python scripts/mutate.py` seeds 35 single-line defects, one at a time, into a temporary copy of the code and runs the tests that cover it. A mutant is **killed** when a test fails.

**Result: 35/35 killed.**

| id | file | defect | result |
|---|---|---|---|
| V1 | `vtf/generators/base.py` | numeric answer check accepts answers 5 off | killed |
| V2 | `vtf/generators/base.py` | time answer check accepts an hour off | killed |
| V3 | `vtf/generators/bar_chart.py` | bar verifier tolerates bars drawn at the wrong length | killed |
| V4 | `vtf/generators/crowd.py` | crowd re-detector calls squares circles | killed |
| V5 | `vtf/generators/shapes.py` | shape re-detector calls squares circles | killed |
| V6 | `vtf/generators/graph.py` | graph verifier sees an edge between every pair | killed |
| V7 | `vtf/generators/wires.py` | wire verifier accepts any answer | killed |
| V8 | `vtf/generators/table.py` | table verifier ignores text that overflows its cell | killed |
| V9 | `vtf/generators/crowd.py` | crowd verifier skips the recount of all objects | killed |
| A1 | `vtf/generators/clock.py` | clock filter allows overlapping hands | killed |
| A2 | `vtf/generators/clock.py` | clock filter allows hand-swappable times | killed |
| A3 | `vtf/generators/clock.py` | hour question allowed at :55 and later | killed |
| A4 | `vtf/generators/bar_chart.py` | bar filter allows a near-tie for the top bar | killed |
| A5 | `vtf/generators/crowd.py` | crowd filter allows zero-count questions | killed |
| A6 | `vtf/generators/shapes.py` | shapes filter allows a near-tie for the largest shape | killed |
| A7 | `vtf/generators/shapes.py` | shapes filter allows left/right questions on vertically aligned shapes | killed |
| A8 | `vtf/generators/table.py` | table filter allows ties in a combined score | killed |
| A9 | `vtf/generators/graph.py` | graph filter allows non-edges that look drawn | killed |
| A10 | `vtf/generators/wires.py` | wire filter allows bunched crossings | killed |
| G1 | `vtf/grading.py` | enum grader accepts hedged answers ("A or B") | killed |
| G2 | `vtf/grading.py` | time grader forgets that 11:58 and 12:02 are 4 minutes apart | killed |
| G3 | `vtf/grading.py` | numeric grader accepts off-by-one | killed |
| G4 | `vtf/grading.py` | "no ..." graded as true | killed |
| G5 | `vtf/grading.py` | parser takes the first JSON answer in a reasoned reply instead of the final one | killed |
| S1 | `vtf/stats.py` | Wilson interval at 90% instead of 95% | killed |
| S2 | `vtf/stats.py` | Fisher test drops the observed table | killed |
| P1 | `vtf/evaluate.py` | failed API calls counted as wrong answers | killed |
| P2 | `vtf/models.py` | random baseline peeks at the gold answer | killed |
| P3 | `vtf/factory.py` | duplicate images allowed into a dataset | killed |
| P4 | `vtf/validate.py` | validator ignores an image that changed on disk | killed |
| P5 | `vtf/models.py` | blind control leaks the image to the model | killed |
| R1 | `vtf/evaluate.py` | replay ignores a changed image | killed |
| R2 | `vtf/evaluate.py` | replay mode calls the model instead of the recorded replies | killed |
| R3 | `vtf/validate.py` | determinism check calls changed pixels a compression difference | killed |
| R4 | `vtf/util.py` | text layout depends on whether libraqm is installed | killed |
